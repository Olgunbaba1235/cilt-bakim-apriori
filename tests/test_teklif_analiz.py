"""Teklif katmanı analizi ve API uçları (motor çıktısı; yalnız sentetik): ürün/varyant/satıcı, kategori-marka, fiyat değişimleri, demo/gerçek ayrımı."""
from __future__ import annotations

import datetime as dt

from fastapi.testclient import TestClient

from dermaai.services import motor_aktarim as ma
from dermaai.services import teklif_analiz as ta
from tests.test_motor_aktarim import IZINLI, aktar, satirlar


def _kur(s):
    aktar(s, satirlar())                                                  # sentetik → yalnız demo modunda
    yeni = satirlar()
    yeni[0].update(fiyat=119.9, zaman="2026-12-14T09:00:00+00:00")
    aktar(s, yeni, tur="d" * 32)


def test_mod_ayrimi_sentetik_yalniz_demoda(db_ortami):
    with db_ortami.oturum() as s:
        _kur(s)
        assert ta.teklif_listesi(s, "gercek")["toplam_teklif"] == 0
        assert ta.teklif_listesi(s, "demo")["toplam_teklif"] == 13
        assert ta.kategori_marka_ozeti(s, "gercek")["teklif_sayisi"] == 0 and ta.icgoruler(s, "gercek") == []


def test_urun_varyant_satici_gruplama_ve_alan_ayrimi(db_ortami):
    with db_ortami.oturum() as s:
        _kur(s)
        l = ta.teklif_listesi(s, "demo", limit=200)
        assert l["toplam_urun"] == 12 and l["toplam_teklif"] == 13
        u = next(x for x in l["urunler"] if x["urun_id"] == "98002")
        assert u["varyant_sayisi"] == 2 and {v["varyant_id"] for v in u["varyantlar"]} == {"F2", "F2-L"}
        f1 = next(x for x in l["urunler"] if x["urun_id"] == "98001")["varyantlar"][0]
        assert f1["fiyat"] is None and f1["satici_sayisi"] == 2 and (f1["satici_en_dusuk"], f1["satici_en_yuksek"]) == (129.9, 155.0)
        f0 = next(x for x in l["urunler"] if x["urun_id"] == "98000")["varyantlar"][0]
        assert f0["yorum_sayisi"] == 2 and f0["degerlendirme_sayisi"] is None       # reviewCount ≠ ratingCount
        d = ta.urun_ayrintisi(s, "98000", "demo")
        assert [h["fiyat"] for h in d["varyantlar"][0]["fiyat_gecmisi"]] == [129.9, 119.9]


def test_kategori_marka_ve_fiyat_degisimleri_ve_icgoruler(db_ortami):
    with db_ortami.oturum() as s:
        _kur(s)
        o = ta.kategori_marka_ozeti(s, "demo")
        assert o["teklif_sayisi"] == 13 and any(k["yol"] == "serum" for k in o["kategoriler"])
        m = o["markalar"][0]
        assert m["marka"] == "Fixture" and m["teklif"] == 13 and m["teklif_payi_yuzde"] == 100.0
        d = ta.fiyat_degisimleri(s, "demo", gun=3650, simdi=dt.datetime(2026, 12, 15, tzinfo=dt.timezone.utc))
        assert d["degisim_sayisi"] == 1 and d["degisimler"][0]["yon"] == "dusus" and d["degisimler"][0]["fark_tl"] == -10.0
        assert d["degisimler"][0]["fark_yuzde"] == -7.7
        assert ta.fiyat_degisimleri(s, "demo", gun=1, simdi=dt.datetime(2027, 6, 1, tzinfo=dt.timezone.utc))["degisim_sayisi"] == 0
        assert {k["anahtar"] for k in ta.icgoruler(s, "demo", simdi=dt.datetime(2026, 12, 15, tzinfo=dt.timezone.utc))} >= {"varyant", "satici", "degisim", "kalite"}


def test_canli_etiketli_teklifler_gercek_modda_gorunur(db_ortami):
    live = [dict(r, source="authorized_live") for r in satirlar()]
    with db_ortami.oturum() as s:
        ma.aktar(s, live, kaynak="authorized_live", tur_id="1" * 32, ozet="1", env=IZINLI)
        assert ta.teklif_listesi(s, "gercek")["toplam_teklif"] == 13 and ta.teklif_listesi(s, "demo")["toplam_teklif"] == 0


def test_api_teklif_uclari(db_ortami):
    from dermaai.api.main import app
    with db_ortami.oturum() as s:
        _kur(s)
    c = TestClient(app)
    assert c.post("/auth/kayit", json={"organizasyon": "Teklif Org", "eposta": "teklif@ornek.com", "sifre": "Guv3nli!Sifre"}).status_code == 201
    h = {"Authorization": "Bearer " + c.post("/auth/giris", json={"eposta": "teklif@ornek.com", "sifre": "Guv3nli!Sifre"}).json()["access_token"]}
    assert c.get("/pazar/teklifler", headers=h).json()["toplam_teklif"] == 0
    r = c.get("/pazar/teklifler?mod=demo&arama=Sentetik", headers=h).json()
    assert r["toplam_urun"] == 12 and r["tablo_hazir"] is True
    assert c.get("/pazar/teklifler/98002?mod=demo", headers=h).json()["varyantlar"][1]["varyant_id"] in ("F2", "F2-L")
    assert c.get("/pazar/teklifler/98002", headers=h).status_code == 404
    assert c.get("/pazar/teklifler/abc?mod=demo", headers=h).status_code == 422
    a = c.get("/pazar/teklif-analizi?mod=demo", headers=h).json()
    assert a["teklif_sayisi"] == 13 and a["fiyat_degisimleri"]["degisim_sayisi"] >= 0 and a["icgoruler"]
    assert c.get("/pazar/teklifler").status_code in (401, 403)
