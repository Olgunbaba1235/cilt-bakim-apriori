"""Aksiyon yaşam döngüsü: durumlar, tekrar engeli, öncelik, geçmiş, iyimser kilit, önce/sonra gözlemi, tenant izolasyonu (sentetik veri)."""
from __future__ import annotations

import datetime as dt

import pytest

from dermaai.db.models import AksiyonOlayi
from dermaai.services import accounts, aksiyon_yonetimi as ay, collection, sales_actions
from sqlalchemy import func, select
from .conftest import plana_gecir

UYG_GUN = 20          # fiyat değişikliği 20 gün önce uygulandı


class _Satici:
    """ZARAR: 90 TL'den günde 1 adet satılıyordu (maliyet 100 → zarar); 20 gün önce fiyat 150'ye çıktı, günde 0,7 adet.
    KREM: değişmeyen kontrol ürünü (günde 2 adet)."""
    def __init__(self, simdi):
        self.simdi = simdi

    def urunler(self):
        return []

    def siparis_satirlari(self, bas, bit):
        no = 0
        for g in range(80, -1, -1):
            gun = self.simdi - dt.timedelta(days=g, hours=2)
            for _ in range(2):
                no += 1
                yield {"siparis_no": f"K{no}", "paket_id": 100 + no, "siparis_tarihi": gun, "durum": "Delivered", "urun_icerik_id": 1,
                       "barkod": "KREM", "urun_adi": "Kontrol Krem", "adet": 1, "birim_fiyat": 120.0, "satir_tutari": 120.0}
            sonra = g < UYG_GUN
            if not sonra or g % 10 < 7:
                no += 1
                fiyat = 150.0 if sonra else 90.0
                yield {"siparis_no": f"Z{no}", "paket_id": 9000 + no, "siparis_tarihi": gun, "durum": "Delivered", "urun_icerik_id": 2,
                       "barkod": "ZARAR", "urun_adi": "Zarar Serum", "adet": 1, "birim_fiyat": fiyat, "satir_tutari": fiyat}


@pytest.fixture
def kurulum(db_ortami):
    simdi = dt.datetime.now(dt.timezone.utc)
    with db_ortami.oturum() as s:
        k = accounts.kayit(s, "Aksiyon A", "aksiyon@ornek.com", "cok-guclu-parola-1")
        plana_gecir(s, k)
        oid = k.organizasyon_id
        collection.satici_baglantisi_kaydet(s, oid, "1", "anahtar-degeri", "sir-degeri")
        collection.satici_senkron(s, oid, gun=90, istemci=_Satici(simdi))
        sales_actions.maliyetleri_kaydet(s, oid, [{"barkod": "KREM", "maliyet": 20, "stok": 5000, "komisyon": 0.10},
                                                  {"barkod": "ZARAR", "maliyet": 100, "stok": 900, "komisyon": 0.10}])
        s.commit()
        yield db_ortami, k, simdi


def _anahtar(s, oid, tur="zarar"):
    r = sales_actions.haftalik_aksiyon(s, oid, 28)
    a = next(x for x in r["aksiyonlar"] if x["tur"] == tur and x["barkod"] == "ZARAR")
    return ay.anahtar_uret(tur, "ZARAR")


def _olay_sayisi(s, oid):
    return s.scalar(select(func.count()).select_from(AksiyonOlayi).where(AksiyonOlayi.organizasyon_id == oid))


def test_durumlar_tekrar_engeli_ve_idempotency(kurulum):
    db, k, _ = kurulum
    with db.oturum() as s:
        oid = k.organizasyon_id
        a = _anahtar(s, oid)
        ham = sales_actions.haftalik_aksiyon(s, oid, 28)
        assert any(x["barkod"] == "ZARAR" and x["tur"] == "zarar" for x in ham["aksiyonlar"])
        r1 = ay.guncelle(s, k, a, durum="ertelendi", ertele_gun=7, not_metni="  Tedarikçiyle konuşuyorum \x07 ")
        assert r1["degisti"] and r1["kayit"]["durum"] == "ertelendi" and r1["kayit"]["not"] == "Tedarikçiyle konuşuyorum" and r1["kayit"]["versiyon"] == 2
        n = _olay_sayisi(s, oid)
        r2 = ay.guncelle(s, k, a, durum="ertelendi", ertele_gun=7, not_metni="Tedarikçiyle konuşuyorum")      # aynı istek tekrarı
        assert not r2["degisti"] and _olay_sayisi(s, oid) == n and r2["kayit"]["versiyon"] == 2
        gorunen = ay.filtrele(ham, ay.kayitlar(s, oid))
        assert not any(x["anahtar"] == a for x in gorunen["aksiyonlar"]) and gorunen["gizlenen"]["ertelendi"] == 1   # ertelenen tekrar önerilmez
        assert gorunen["yonetilenler"][0]["anahtar"] == a
        ay.guncelle(s, k, a, durum="reddedildi")
        assert ay.filtrele(ham, ay.kayitlar(s, oid))["gizlenen"]["reddedildi"] == 1
        ay.guncelle(s, k, a, durum="inceleniyor", oncelik="dusuk")
        g = ay.filtrele(ham, ay.kayitlar(s, oid))
        z = next(x for x in g["aksiyonlar"] if x["anahtar"] == a)
        assert z["oncelik"] == "dusuk" and z["oncelik_orijinal"] == "kritik" and g["aksiyonlar"][-1]["anahtar"] == a   # öncelik uygulandı, sona sıralandı
        h = ay.gecmis(s, oid, a)
        assert [o["olay"] for o in h["olaylar"]].count("durum") == 3 and any(o["olay"] == "oncelik" for o in h["olaylar"])
        ay.guncelle(s, k, a, oncelik="")                                                                         # öncelik değişikliği kaldırılır
        assert ay.kayitlar(s, oid)[a].oncelik is None


def test_dogrulama_cakisma_ve_bilinmeyen_aksiyon(kurulum):
    db, k, _ = kurulum
    with db.oturum() as s:
        oid = k.organizasyon_id
        a = _anahtar(s, oid)
        with pytest.raises(ay.Bulunamadi):
            ay.guncelle(s, k, "zarar:YOK", durum="reddedildi")
        for kotu in ({"durum": "silindi"}, {"durum": "ertelendi"}, {"durum": "ertelendi", "ertele_gun": 400}, {"oncelik": "acil"},
                     {"not_metni": "x" * 501}, {"durum": "tamamlandi", "uygulama_tarihi": dt.date.today() + dt.timedelta(days=3)},
                     {"durum": "tamamlandi", "uygulama_tarihi": dt.date.today() - dt.timedelta(days=500)}):
            with pytest.raises(ValueError):
                ay.guncelle(s, k, a, **kotu)
        r = ay.guncelle(s, k, a, durum="inceleniyor")
        v = r["kayit"]["versiyon"]
        ay.guncelle(s, k, a, not_metni="a", versiyon=v)
        with pytest.raises(ay.Cakisma):                                            # eski sürümle yazma reddedilir
            ay.guncelle(s, k, a, not_metni="b", versiyon=v)


def test_tamamlandi_sonra_onceki_sonraki_gozlem_ve_nedensellik_uyarisi(kurulum):
    db, k, _ = kurulum
    with db.oturum() as s:
        oid = k.organizasyon_id
        a = _anahtar(s, oid)
        with pytest.raises(ay.Bulunamadi):
            ay.sonuc_degerlendir(s, k, a)                                          # tamamlanmadan sonuç yok
        tarih = dt.date.today() - dt.timedelta(days=UYG_GUN)
        r = ay.guncelle(s, k, a, durum="tamamlandi", uygulama_tarihi=tarih)["kayit"]
        assert r["uygulama_tarihi"] == tarih.isoformat() and r["tahmini_haftalik_etki_tl"] is not None
        out = ay.sonuc_degerlendir(s, k, a, 14)
        assert out["yeterli"] and "kanıtlamaz" in out["uyari"]
        assert out["once"]["katki_kari"] < 0 < out["sonra"]["katki_kari"]          # fiyat artışı sonrası katkı kârı pozitife döndü
        assert out["gozlenen_haftalik_katki_degisimi_tl"] > 0 and out["once"]["net_adet"] > out["sonra"]["net_adet"]
        assert out["tahmini_haftalik_etki_tl"] == r["tahmini_haftalik_etki_tl"]    # tahmin ile gözlem ayrı alanlarda
        assert out["portfoy_ciro"]["once"] and out["portfoy_ciro"]["sonra"]
        assert ay.kayitlar(s, oid)[a].sonuc["yeterli"]
        # uygulama günü yeni: sonrası için veri yok → dürüstçe "yeterli değil"
        ay.guncelle(s, k, a, uygulama_tarihi=dt.date.today() - dt.timedelta(days=3))
        erken = ay.sonuc_degerlendir(s, k, a, 14)
        assert erken["yeterli"] is False and "henüz yok" in erken["mesaj"]


def test_tamamlanan_gizlenir_sonra_suruyorsa_yeniden_gosterilir(kurulum):
    db, k, _ = kurulum
    with db.oturum() as s:
        oid = k.organizasyon_id
        a = _anahtar(s, oid)
        ham = sales_actions.haftalik_aksiyon(s, oid, 28)
        ay.guncelle(s, k, a, durum="tamamlandi", uygulama_tarihi=dt.date.today() - dt.timedelta(days=2))
        assert ay.filtrele(ham, ay.kayitlar(s, oid))["gizlenen"]["tamamlandi"] == 1
        ay.guncelle(s, k, a, uygulama_tarihi=dt.date.today() - dt.timedelta(days=ay.TEKRAR_GOSTER_GUN + 1))
        z = next(x for x in ay.filtrele(ham, ay.kayitlar(s, oid))["aksiyonlar"] if x["anahtar"] == a)
        assert z["tamamlandi_ama_suruyor"] is True


def test_baska_kurulus_kararlari_goremez_ve_degistiremez(kurulum):
    db, k, simdi = kurulum
    with db.oturum() as s:
        a = _anahtar(s, k.organizasyon_id)
        ay.guncelle(s, k, a, durum="reddedildi", not_metni="gizli not")
        s.commit()
    with db.oturum() as s:
        b = accounts.kayit(s, "Aksiyon B", "aksiyon-b@ornek.com", "cok-guclu-parola-1")
        plana_gecir(s, b)
        assert ay.kayitlar(s, b.organizasyon_id) == {}
        with pytest.raises(ay.Bulunamadi):                                          # B'nin kendi raporunda böyle bir aksiyon yok
            ay.guncelle(s, b, a, durum="tamamlandi")
        assert ay.gecmis(s, b.organizasyon_id, a) == {"kayit": None, "olaylar": []}
    with db.oturum() as s:
        assert ay.kayitlar(s, k.organizasyon_id)[a].durum == "reddedildi"


def test_danisman_reddedilen_oneriyi_tekrar_sunmaz(kurulum):
    import pandas as pd
    from dermaai.services import analysis
    db, k, _ = kurulum
    with db.oturum() as s:
        oid = k.organizasyon_id
        a = _anahtar(s, oid)
        once = analysis.danisman(s, pd.DataFrame(), oid, k.id)["icgoruler"]
        assert any("Zarar Serum" in str(getattr(i, "baslik", "")) + str(getattr(i, "metin", "")) for i in once)
        ay.guncelle(s, k, a, durum="reddedildi")
        sonra = analysis.danisman(s, pd.DataFrame(), oid, k.id)["icgoruler"]
        assert not any(i.tur == "aksiyon" and "Zarar Serum" in str(getattr(i, "baslik", "")) + str(getattr(i, "metin", "")) and "Zarar ediyor" in str(getattr(i, "baslik", "")) + str(getattr(i, "metin", "")) for i in sonra)


def test_karar_sorulari_yapilandirilmis_ve_hesapsiz(kurulum):
    from dermaai.analytics import advisor
    db, k, _ = kurulum
    with db.oturum() as s:
        rapor = sales_actions.haftalik_aksiyon(s, k.organizasyon_id, 28)
        q = {x["anahtar"]: x for x in advisor.karar_sorulari(rapor, rapor.get("kar_dokumu"))}
        z = q["zarar"]
        assert z["durum"] == "bulgu" and "Zarar Serum" in z["sonuc"] and z["gerekce"] and z["kaynak"] and z["aksiyon"] and z["belirsizlik"]
        assert z["urunler"][0]["anahtar"] == "zarar:ZARAR"
        assert q["reklam"]["durum"] == "yok" and q["reklam"]["aksiyon"] is None and "girilmedi" in q["reklam"]["gerekce"]    # veri yoksa dürüst boş yanıt
    bos = advisor.karar_sorulari({"yeterli": False, "mesaj": "Veri yok."})
    assert bos[0]["durum"] == "veri_yok" and bos[0]["finansal_etki_tl"] is None


def test_haftalik_rapor_karar_durumunu_uygular(monkeypatch):
    from dermaai.services import aksiyon_yonetimi, sales_actions, weekly_reports
    cagri = []
    monkeypatch.setattr(sales_actions, "haftalik_aksiyon", lambda s, oid: {"yeterli": True, "aksiyonlar": [{"tur": "a", "barkod": "B"}]})
    monkeypatch.setattr(aksiyon_yonetimi, "kayitlar", lambda s, oid: {"k": 1})
    monkeypatch.setattr(aksiyon_yonetimi, "filtrele", lambda r, k: cagri.append(k) or {**r, "aksiyonlar": []})
    assert weekly_reports._aksiyon(None, 1)["aksiyonlar"] == [] and cagri == [{"k": 1}]
