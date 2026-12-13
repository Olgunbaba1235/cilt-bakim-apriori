"""Trendyol cari hesap ekstresi (settlements) okuma istemcisi ve mutabakat eşlemesi: SAHTE oturum, gerçek hesap yok."""
from __future__ import annotations

import datetime as dt

import pandas as pd
import pytest

from dermaai.analytics import reconciliation
from dermaai.collectors.trendyol_seller import SaticiApiHatasi, SaticiKimligi, TrendyolSaticiIstemcisi, hakedis_satirlari

T1 = dt.datetime(2026, 12, 10, tzinfo=dt.timezone.utc)


class Yanit:
    def __init__(self, govde, kod=200):
        self._g, self.status_code, self.headers = govde, kod, {}

    def json(self):
        return self._g


class Oturum:
    def __init__(self, yanitlar):
        self.yanitlar, self.istekler = list(yanitlar), []

    def get(self, url, **kw):
        self.istekler.append((url, kw))
        return self.yanitlar.pop(0) if self.yanitlar else Yanit({"content": [], "totalPages": 1})


def _istemci(o):
    return TrendyolSaticiIstemcisi(SaticiKimligi("42", "anahtar", "sir"), o, taban="https://apigw.example.test", siparis_araligi=0, urun_araligi=0, uyku=lambda s: None)


SALE = {"transactionType": "Sale", "orderNumber": "100", "barcode": "B1", "credit": 449.99, "debt": 0, "commissionRate": 15.0, "commissionAmount": -67.4985, "sellerRevenue": 382.4915}


def test_finans_istegi_salt_okunur_15_gunu_asmaz_ve_kimlik_dogru():
    o = Oturum([Yanit({"content": [SALE], "totalPages": 1})] * 3)
    kayit = list(_istemci(o).finans_kayitlari(T1 - dt.timedelta(days=30), T1))
    assert len(o.istekler) >= 2 and all(i[0].endswith("/integration/finance/che/sellers/42/settlements") for i in o.istekler)
    for url, kw in o.istekler:
        p = kw["params"]
        assert (p["endDate"] - p["startDate"]) / 86_400_000 <= 15 and p["size"] == 500 and p["page"] == 0
        assert "Sale" in p["transactionTypes"].split(",") and kw["auth"] == ("anahtar", "sir") and kw["headers"]["User-Agent"] == "42 - SelfIntegration"
    assert kayit[0]["orderNumber"] == "100"


def test_sayfalama_ve_bozuk_yanit():
    tam = [dict(SALE, orderNumber=str(i)) for i in range(500)]
    o = Oturum([Yanit({"content": tam, "totalPages": 2}), Yanit({"content": [SALE], "totalPages": 2})])
    assert len(list(_istemci(o).finans_kayitlari(T1 - dt.timedelta(days=5), T1))) == 501
    assert [i[1]["params"]["page"] for i in o.istekler][:2] == [0, 1]
    with pytest.raises(SaticiApiHatasi, match="content"):
        list(_istemci(Oturum([Yanit({"baska": 1})])).finans_kayitlari(T1 - dt.timedelta(days=5), T1))
    with pytest.raises(SaticiApiHatasi, match="403"):
        list(_istemci(Oturum([Yanit({}, 403)])).finans_kayitlari(T1 - dt.timedelta(days=5), T1))


def test_hakedis_eslemesi_temsil_edilemeyeni_sayar_ve_mutabakata_beslenir():
    kayit = [SALE, {"transactionType": "Return", "orderNumber": "101", "debt": 200.0, "commissionAmount": 30.0},
             {"transactionType": "Discount", "orderNumber": "100", "debt": 20.0}, {"transactionType": "DeliveryFee", "orderNumber": "100", "debt": 10.0},
             {"transactionType": "CouponCancel", "orderNumber": "100", "credit": 5.0}, {"transactionType": "Sale"}]
    h, atlanan = hakedis_satirlari(kayit)
    assert {(x["tur"], x["tutar"]) for x in h if x["siparis_no"] == "100"} == {("hakedis", 449.99), ("komisyon", 67.4985), ("kampanya", 20.0), ("kargo", 10.0)}
    assert [x for x in h if x["siparis_no"] == "101"] == [{"siparis_no": "101", "tur": "iade", "tutar": 200.0}]
    assert atlanan == {"iade_komisyon_iadesi": 1, "CouponCancel": 1, "siparis_no_yok": 1}               # sessizce atılan yok
    satir = pd.DataFrame([{"siparis_no": "100", "barkod": "B1", "urun_adi": "X", "durum": "delivered", "adet": 1, "satir_tutari": 449.99, "indirim": 0.0,
                           "siparis_tarihi": pd.Timestamp("2026-12-01", tz="UTC")}])
    r = reconciliation.mutabakat(satir, pd.DataFrame([{"barkod": "B1", "maliyet": 100, "komisyon": 0.15, "kargo": 10}]), pd.DataFrame(h))
    assert r["yapildi"] and r["hakedis_toplam"]["komisyon"] == pytest.approx(67.4985, abs=0.01)


def test_hakedis_mutabakat_servisi_salt_okunur_ve_dogrulanmamis_etiketli(db_ortami):
    from dermaai.services import accounts, collection, sales_actions
    from .conftest import plana_gecir

    class Satici:
        def __init__(self, simdi):
            self.simdi, self.finans_cagrisi = simdi, 0

        def urunler(self):
            return []

        def siparis_satirlari(self, bas, bit):
            yield {"siparis_no": "100", "paket_id": 1, "siparis_tarihi": self.simdi - dt.timedelta(days=3), "durum": "Delivered", "urun_icerik_id": 1,
                   "barkod": "B1", "urun_adi": "Krem", "adet": 1, "birim_fiyat": 449.99, "satir_tutari": 449.99}

        def finans_kayitlari(self, bas, bit):
            self.finans_cagrisi += 1
            yield SALE
            yield {"transactionType": "CouponCancel", "orderNumber": "100", "credit": 5.0}

    simdi = dt.datetime.now(dt.timezone.utc)
    with db_ortami.oturum() as s:
        k = accounts.kayit(s, "Finans A", "finans@ornek.com", "cok-guclu-parola-1")
        plana_gecir(s, k)
        oid = k.organizasyon_id
        with pytest.raises(Exception, match="API bağlantısı yok"):
            collection.hakedis_mutabakat(s, oid, 14, istemci=Satici(simdi))                   # bağlantı yoksa çağrı yok
        collection.satici_baglantisi_kaydet(s, oid, "42", "anahtar", "sir")
        st = Satici(simdi)
        collection.satici_senkron(s, oid, gun=30, istemci=st)
        sales_actions.maliyetleri_kaydet(s, oid, [{"barkod": "B1", "maliyet": 100, "komisyon": 0.15, "kargo": 10}])
        with pytest.raises(ValueError):
            collection.hakedis_mutabakat(s, oid, 99, istemci=st)
        r = collection.hakedis_mutabakat(s, oid, 14, istemci=st)
        assert st.finans_cagrisi == 1 and r["yapildi"] and "DOĞRULANMAMIŞ" in r["dogrulama"] and r["atlanan"] == {"CouponCancel": 1}
        assert r["hakedis_toplam"]["komisyon"] == pytest.approx(67.5, abs=0.01)


def test_baglanti_merkezi_gercek_olmayan_veriyi_gercek_saymaz_ve_eksikleri_soyler(db_ortami, monkeypatch):
    from dataclasses import asdict
    from dermaai import providers
    from dermaai.services import accounts, veri_merkezi
    monkeypatch.setenv("MAVIAPI_MONTHLY_CREDITS", "1000")
    monkeypatch.setenv("MAVIAPI_DAILY_CREDITS", "100")
    with db_ortami.oturum() as s:
        k = accounts.kayit(s, "Merkez A", "merkez@ornek.com", "cok-guclu-parola-1")
        o = veri_merkezi.ozet(s, k.organizasyon_id, [asdict(d) for d in providers.durumlar(s, k.organizasyon_id)])
        assert o["katalog"]["var"] is False and o["katalog"]["urun"] == 0 and o["satici"]["bagli"] is False
        assert not any(a["kullanilabilir"] for a in o["analizler"]) and all(a["eksik"] for a in o["analizler"])
        assert o["satici"]["eksik_veri"]["satilan_barkod"] == 0
        mavi = next(x for x in o["kaynaklar"] if x["kod"] == "maviapi")
        assert mavi["hazir"] is False and mavi["kredi"]["aylik_sinir"] == 1000 and mavi["kredi"]["bu_ay_kullanilan"] == 0 and mavi["kredi"]["bu_ay_kalan"] == 100


def test_trendyol_sir_dosyasi_okuma_eksikte_durur_ve_degeri_yazmaz(tmp_path, capsys):
    from scripts import pilot_env
    yol = tmp_path / "t.env"
    yol.write_text("TRENDYOL_SELLER_ID=123\nTRENDYOL_API_KEY=ANAHTAR-GIZLI\n", encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        pilot_env.trendyol_oku(yol)
    assert "TRENDYOL_API_SECRET" in str(e.value) and "ANAHTAR-GIZLI" not in str(e.value)
    yol.write_text("# yorum\nTRENDYOL_SELLER_ID=123\nTRENDYOL_API_KEY=\"k\"\nTRENDYOL_API_SECRET=s\nTRENDYOL_ENABLED=false\n", encoding="utf-8")
    assert pilot_env.trendyol_oku(yol)["TRENDYOL_API_KEY"] == "k"
    assert capsys.readouterr().out == ""


CLAIM = {"claimId": "c1", "orderNumber": "100", "claimDate": 1_765_000_000_000, "customerFirstName": "ADSOYAD-GIZLI", "customerLastName": "X",
         "rejectedPackageInfo": {"shipmentAddress": {"address1": "ADRES-GIZLI"}},
         "items": [{"orderLine": {"barcode": "B1", "price": 200.0, "productName": "Krem"},
                    "claimItems": [{"claimItemStatus": {"name": "Created"}, "trendyolClaimItemReason": {"name": "Beğenmedim"}, "customerNote": "NOT-GIZLI", "resolved": False}]}]}


def test_iade_istemcisi_salt_okunur_kisisel_veri_dondurmez():
    o = Oturum([Yanit({"content": [CLAIM], "totalPages": 1}), Yanit({"content": [], "totalPages": 1})])
    satirlar = list(_istemci(o).iade_talepleri(T1 - dt.timedelta(days=20), T1))
    assert o.istekler[0][0].endswith("/integration/order/sellers/42/claims") and satirlar[0]["barkod"] == "B1" and satirlar[0]["neden"] == "Beğenmedim"
    assert "GIZLI" not in repr(satirlar) and satirlar[0]["satir_fiyati"] == 200.0
    with pytest.raises(SaticiApiHatasi, match="content"):
        list(_istemci(Oturum([Yanit({"x": 1})])).iade_talepleri(T1 - dt.timedelta(days=5), T1))


def test_iade_ozeti_servisi_ozetler_ve_baglanti_olmadan_istek_atmaz(db_ortami):
    from dermaai.services import accounts, collection
    from .conftest import plana_gecir

    class Ist:
        def iade_talepleri(self, b, s):
            from dermaai.collectors.trendyol_seller import iade_satirlari
            yield from iade_satirlari(CLAIM)
    with db_ortami.oturum() as s:
        k = accounts.kayit(s, "Iade A", "iade@ornek.com", "cok-guclu-parola-1")
        plana_gecir(s, k)
        with pytest.raises(Exception, match="API bağlantısı yok"):
            collection.iade_ozeti(s, k.organizasyon_id, 30, istemci=Ist())
        collection.satici_baglantisi_kaydet(s, k.organizasyon_id, "42", "a", "s")
        r = collection.iade_ozeti(s, k.organizasyon_id, 30, istemci=Ist())
        assert r["yapildi"] and r["talep_sayisi"] == 1 and r["nedenler"] == {"Beğenmedim": 1} and "DOĞRULANMAMIŞ" in r["dogrulama"]
        assert "GIZLI" not in repr(r)


def test_iade_content_null_bos_liste_sayilir_anahtar_yoksa_hata():
    assert list(_istemci(Oturum([Yanit({"content": None, "totalPages": 0})])).iade_talepleri(T1 - dt.timedelta(days=5), T1)) == []


def test_pilot_parola_sifirlama_yalniz_hedef_kullaniciyi_degistirir(db_ortami):
    from scripts import pilot_env
    from dermaai.services import accounts
    with db_ortami.oturum() as s:
        a = accounts.kayit(s, "Sifir A", "a@sifirla.com", "eski-parola-12345")
        b = accounts.kayit(s, "Sifir B", "b@sifirla.com", "baska-parola-12345")
        pilot_env.reset_parola(s, "A@sifirla.com", "yeni-parola-12345")
        assert accounts.kimlik_dogrula(s, "a@sifirla.com", "yeni-parola-12345").id == a.id
        with pytest.raises(Exception):
            accounts.kimlik_dogrula(s, "a@sifirla.com", "eski-parola-12345")
        assert accounts.kimlik_dogrula(s, "b@sifirla.com", "baska-parola-12345").id == b.id
        with pytest.raises(SystemExit):
            pilot_env.reset_parola(s, "yok@sifirla.com", "yeni-parola-12345")


def test_magaza_durumu_ve_bos_magaza_teshisi(db_ortami):
    from dermaai import providers
    from dermaai.services import accounts, collection, veri_merkezi
    from dataclasses import asdict
    from .conftest import plana_gecir

    class Bos:
        def baglanti_testi(self): pass
        def magaza_durumu(self): return {"onayli": 0, "onay_bekleyen": 16, "reddedilen": 0}
        def urunler(self): return iter(())
        def siparis_satirlari(self, b, s): return iter(())

    with db_ortami.oturum() as s:
        k = accounts.kayit(s, "Bos Magaza", "bos@ornek.com", "cok-guclu-parola-1")
        plana_gecir(s, k)
        collection.satici_baglantisi_kaydet(s, k.organizasyon_id, "42", "a", "s")
        r = collection.satici_baglanti_testi(s, k.organizasyon_id, istemci=Bos())
        assert r["basarili"] and "16 onay bekleyen" in r["mesaj"] and r["magaza"]["onayli"] == 0
        t = collection.satici_senkron(s, k.organizasyon_id, 30, istemci=Bos())
        assert t.durum == "success" and t.kayit_sayisi == 0 and t.parametreler["magaza"]["onay_bekleyen"] == 16
        o = veri_merkezi.ozet(s, k.organizasyon_id, [asdict(d) for d in providers.durumlar(s, k.organizasyon_id)])
        assert o["satici"]["bagli"] and o["satici"]["son_senkron_ozet"]["magaza"]["onay_bekleyen"] == 16
        assert "Veri uydurulmaz" in o["satici"]["teshis"] and "onay bekleyen" in o["satici"]["teshis"]
        assert o["katalog"]["var"] is False                                                  # satıcı verisi genel pazar kataloğuna karışmaz
        assert collection.magaza_aciklamasi(None) == "" and "henüz ürün görünmüyor" in collection.magaza_aciklamasi({"onayli": 0, "onay_bekleyen": 0, "reddedilen": 0})


def test_magaza_durumu_istemcisi_yalniz_sayi_okur_v2_uclariyla():
    o = Oturum([Yanit({"totalElements": 0, "content": []}), Yanit({"totalElements": 16, "content": [{"x": 1}]}), Yanit({"totalElements": 0})])
    r = _istemci(o).magaza_durumu()
    assert r == {"onayli": 0, "onay_bekleyen": 16, "reddedilen": 0}
    yollar = [i[0].rsplit("/products", 1)[1] for i in o.istekler]
    assert yollar == ["/approved", "/unapproved", "/unapproved"] and [i[1]["params"].get("status") for i in o.istekler] == [None, "pendingApproval", "rejected"]
    assert all(i[1]["params"]["size"] == 1 for i in o.istekler)
