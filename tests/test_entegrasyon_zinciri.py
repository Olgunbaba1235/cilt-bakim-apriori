"""Uçtan uca zincir: satıcı senkronu → sipariş satırları → maliyet/stok/reklam girişi → kârlılık, talep tahmini, reklam kalibrasyonu ve bütçe
→ aksiyonlar → haftalık yönetici raporu (katalog taraması OLMADAN). Her halka bir öncekinin çıktısını gerçekten kullanır."""
from __future__ import annotations

import datetime as dt
import io

import pandas as pd
import pytest

from dermaai.db.models import HaftalikRaporAyari, HaftalikRapor
from dermaai.services import accounts, analysis, collection, sales_actions, weekly_reports
from .conftest import plana_gecir

HARCAMALAR = [200, 600, 300, 800, 250, 700, 400, 900, 350, 650, 450, 850]       # haftalık reklam (en eski önce); her 50 TL ≈ +1 sipariş


class _Satici:
    """12 haftalık sentetik sipariş akışı. İlk SKU reklamla büyür (gerçek μ≈2), ikincisi zarar eder."""
    def __init__(self, simdi):
        self.simdi = simdi

    def urunler(self):
        return []

    def siparis_satirlari(self, bas, bit):
        no = 0
        for k, h in enumerate(HARCAMALAR):
            yeni = len(HARCAMALAR) - 1 - k
            for j in range(10 + round(h / 50)):
                no += 1
                yield {"siparis_no": f"A{no}", "paket_id": 1000 + no, "siparis_tarihi": self.simdi - dt.timedelta(days=7 * yeni + j % 6, hours=2), "durum": "Delivered",
                       "urun_icerik_id": 1, "barkod": "KREM", "urun_adi": "Entegrasyon Krem", "adet": 1, "birim_fiyat": 120.0, "satir_tutari": 120.0}
        for j in range(30):
            no += 1
            yield {"siparis_no": f"Z{no}", "paket_id": 5000 + no, "siparis_tarihi": self.simdi - dt.timedelta(days=j % 25, hours=3), "durum": "Delivered",
                   "urun_icerik_id": 2, "barkod": "ZARAR", "urun_adi": "Entegrasyon Zararlı", "adet": 1, "birim_fiyat": 90.0, "satir_tutari": 90.0}


def test_veri_toplamadan_yonetici_raporuna_zincir(db_ortami, monkeypatch):
    simdi = dt.datetime.now(dt.timezone.utc)
    with db_ortami.oturum() as s:
        k = accounts.kayit(s, "Zincir Marka", "zincir@ornek.com", "cok-guclu-parola-1")
        plana_gecir(s, k)
        oid = k.organizasyon_id
        collection.satici_baglantisi_kaydet(s, oid, "123", "anahtar-degeri", "sir-degeri")
        t = collection.satici_senkron(s, oid, gun=90, istemci=_Satici(simdi))
        assert t.durum == "success" and t.kayit_sayisi > 100                                   # 1) toplama
        satirlar = analysis.satici_satirlari(s, oid)
        assert satirlar["barkod"].nunique() == 2 and len(satirlar) == t.kayit_sayisi            # 2) işleme: satırlar kuruluşa yazıldı
        sales_actions.maliyetleri_kaydet(s, oid, [{"barkod": "KREM", "maliyet": 20, "stok": 4000, "komisyon": 0.10}, {"barkod": "ZARAR", "maliyet": 100, "stok": 500, "komisyon": 0.10}])
        bugun = simdi.date()
        sales_actions.harcamalari_kaydet(s, oid, [{"barkod": "KREM", "tur": "reklam", "bas": bugun - dt.timedelta(days=7 * (len(HARCAMALAR) - 1 - i) + 6),
                                                   "bit": bugun - dt.timedelta(days=7 * (len(HARCAMALAR) - 1 - i)), "harcama": float(h)} for i, h in enumerate(HARCAMALAR)]
                                         + [{"barkod": "ZARAR", "tur": "reklam", "bas": bugun - dt.timedelta(days=27), "bit": bugun, "harcama": 400.0}])
        rapor = sales_actions.haftalik_aksiyon(s, oid)
        assert rapor["yeterli"]
        u = {x["barkod"]: x for x in rapor["urunler"]}
        assert u["ZARAR"]["katki_kari"] < 0 and u["KREM"]["katki_kari"] > 0                      # 3) kârlılık (maliyet + komisyon + reklam)
        assert u["KREM"].get("talep_tahmini") and u["KREM"]["stok_kapsama_gun"] > 100             # 4) talep tahmini → stok kapsama (4000 adet bol)
        opt = rapor["reklam_optimizasyonu"]
        o = {x["barkod"]: x for x in opt["oneriler"]}
        assert o["KREM"]["kaynak"] == "kalibre" and o["ZARAR"]["kaynak"] == "varsayim"            # 5) kalibrasyon yalnız yeterli veriye
        assert o["ZARAR"]["eylem"] == "durdur"                                                    # 6) reklam optimizasyonu: zararlı SKU'da durdur
        tur = {a["tur"] for a in rapor["aksiyonlar"]}
        assert {"zarar", "reklam_durdur"} <= tur                                                  # 7) aksiyon motoru
        assert all(a["kaynak"] and a["veri_tarihi"] and a["belirsizlik"] for a in rapor["aksiyonlar"])   # her aksiyon kaynak/tarih/belirsizlik taşır
        # 8) yönetici raporu: katalog taraması YOK, yine de satıcı raporu üretilir ve aynı sayıları taşır
        s.add(HaftalikRaporAyari(organizasyon_id=oid, etkin=True))
        s.flush()
        assert weekly_reports.hazirla(s, oid, now=simdi)
        govde = s.get(HaftalikRapor, (oid, weekly_reports.hafta(simdi))).govde
    x = pd.ExcelFile(io.BytesIO(govde))
    assert x.sheet_names == ["Kapak", "Bugün ne yapmalı", "Ürünler", "Reklam bütçesi"]
    urunler = x.parse("Ürünler").set_index("Ürün")
    assert urunler.loc["Entegrasyon Krem", "Ciro (TL)"] == pytest.approx(u["KREM"]["ciro"], abs=0.01)
    assert urunler.loc["Entegrasyon Zararlı", "Katkı kârı (TL)"] == pytest.approx(u["ZARAR"]["katki_kari"], abs=0.01)
    ak = x.parse("Bugün ne yapmalı")
    assert ak.iloc[0]["Öncelik"] in ("Kritik", "Yüksek") and ak["Kaynak"].notna().all() and ak["Belirsizlik"].notna().all()
    assert set(x.parse("Reklam bütçesi")["Model"]) == {"kalibre", "varsayim"}
    assert "Entegrasyon" in str(x.parse("Kapak")["Değer"].tolist()) or "Zincir Marka" in x.parse("Kapak")["Değer"].tolist()


def test_haftalik_rapor_veri_yoksa_uretilmez(db_ortami):
    simdi = dt.datetime.now(dt.timezone.utc)
    with db_ortami.oturum() as s:
        k = accounts.kayit(s, "Bos Marka", "bos@ornek.com", "cok-guclu-parola-1")
        plana_gecir(s, k)
        s.add(HaftalikRaporAyari(organizasyon_id=k.organizasyon_id, etkin=True))
        s.flush()
        assert not weekly_reports.hazirla(s, k.organizasyon_id, now=simdi)                       # ne katalog ne satıcı verisi: uydurma rapor yok



def test_danisman_aksiyon_motoru_sonuclarini_kullanir_ve_veri_yoksa_eksik_der(db_ortami):
    """Danışman TL/oran üretmez: motorun rapor sayılarını aynen taşır; veri yoksa 'eksik' içgörüsü verir; özel veri dış modele gitmez."""
    from dermaai.analytics import advisor
    simdi = dt.datetime.now(dt.timezone.utc)
    with db_ortami.oturum() as s:
        k = accounts.kayit(s, "Danisman Marka", "dan@ornek.com", "cok-guclu-parola-1")
        plana_gecir(s, k)
        oid = k.organizasyon_id
        bos = analysis.danisman(s, pd.DataFrame(), oid, k.id)
        assert [i.tur for i in bos["icgoruler"]] == ["veri_eksik"] and bos["veri_yok"] is True   # eksik-veri uyarısı içgörü sayılmaz
        collection.satici_baglantisi_kaydet(s, oid, "123", "anahtar-degeri", "sir-degeri")
        collection.satici_senkron(s, oid, gun=90, istemci=_Satici(simdi))
        sales_actions.maliyetleri_kaydet(s, oid, [{"barkod": "KREM", "maliyet": 20, "stok": 4000, "komisyon": 0.10}, {"barkod": "ZARAR", "maliyet": 100, "stok": 500, "komisyon": 0.10}])
        rapor = sales_actions.haftalik_aksiyon(s, oid)
        d = analysis.danisman(s, pd.DataFrame(), oid, k.id)
        ic = d["icgoruler"]
        kar = next(i for i in ic if i.baslik == "Dönem katkı kârı")
        assert kar.kanit["katki_kari"] == rapor["ozet"]["katki_kari"]                      # sayı motordan, danışmandan değil
        ak = [i for i in ic if i.tur == "aksiyon" and i.kanit.get("aksiyon")]
        assert ak and all(i.kanit["kanit_turu"] and i.kaynak for i in ak)
        assert any(i.tur == "veri_eksik" and "Reklam harcaması" in i.baslik for i in ic)  # reklam girilmedi → açıkça söyler
        assert any("Rakip fiyat verisi yok" == i.baslik for i in ic)
        llm = analysis.danisman(s, pd.DataFrame(), oid, k.id, llm=True)
        assert "dış modele" in (llm["llm_hata"] or "") or "Özel satış" in (llm["llm_hata"] or "") or "kapalı" in (llm["llm_hata"] or "")
    assert advisor.aksiyon_icgoruleri(None, "k")[0].tur == "veri_eksik"


def test_danisman_onbellegi_kurulus_anahtarli_ve_yazmada_gecersiz(db_ortami, monkeypatch):
    """Önbellek: aynı kuruluşta tekrar hesap yok; başka kuruluş kendi sonucunu alır; yazma önbelleği siler; plan yetkisi önbellekle atlanamaz."""
    from dermaai.services import plans
    sayac = {"n": 0}
    gercek = sales_actions.haftalik_aksiyon

    def sayan(s, oid, *a, **k):
        sayac["n"] += 1
        r = dict(gercek(s, oid, *a, **k))
        r["oid"] = oid
        return r
    monkeypatch.setattr(sales_actions, "haftalik_aksiyon", sayan)
    sales_actions.onbellegi_temizle()
    with db_ortami.oturum() as s:
        a = accounts.kayit(s, "Onbellek A", "oa@ornek.com", "cok-guclu-parola-1"); plana_gecir(s, a)
        b = accounts.kayit(s, "Onbellek B", "ob@ornek.com", "cok-guclu-parola-1"); plana_gecir(s, b)
        ra = sales_actions.haftalik_aksiyon_onbellekli(s, a.organizasyon_id)
        assert sales_actions.haftalik_aksiyon_onbellekli(s, a.organizasyon_id) is ra and sayac["n"] == 1      # ikinci çağrı hesaplamaz
        rb = sales_actions.haftalik_aksiyon_onbellekli(s, b.organizasyon_id)
        assert rb["oid"] == b.organizasyon_id != ra["oid"] and sayac["n"] == 2                                # kuruluşlar karışmaz
        sales_actions.maliyetleri_kaydet(s, a.organizasyon_id, [{"barkod": "X", "maliyet": 5}])
        assert sales_actions.haftalik_aksiyon_onbellekli(s, a.organizasyon_id) is not ra and sayac["n"] == 3  # yazma A'yı geçersiz kıldı
        assert sales_actions.haftalik_aksiyon_onbellekli(s, b.organizasyon_id) is rb and sayac["n"] == 3      # B etkilenmedi
        org = s.get(sales_actions.Organizasyon, b.organizasyon_id)
        org.abonelik_bitis = dt.datetime(2020, 1, 1, tzinfo=dt.timezone.utc)                                   # B'nin planı bitti
        s.flush()
        with pytest.raises(plans.PlanLimitiAsildi if hasattr(plans, "PlanLimitiAsildi") else Exception):
            sales_actions.haftalik_aksiyon_onbellekli(s, b.organizasyon_id)                                    # önbellekte olsa da yetki denetlenir
    sales_actions.onbellegi_temizle()
