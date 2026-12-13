"""Otomatik güncelleme turu: varsayılan kapalı, kaynak izni, yeni ürün keşfi, artımlı yenileme, kalıcı durdurma. Ağ yok."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from sqlalchemy import func, select

from dermaai.db.models import PazarKategorisi, PazarTeklifi
from dermaai.scraping import zamanlayici
from dermaai.services import pazar_teklif as pt

from .conftest import YONETISIM

F = Path(__file__).parent / "fixtures" / "scraping"
OKU = lambda a: (F / a).read_text(encoding="utf-8")
T0 = dt.datetime(2026, 12, 11, 12, tzinfo=dt.timezone.utc)


class Yanit:
    def __init__(self, kod, metin):
        self.status_code, self.text, self.headers = kod, metin, {}


class Oturum:
    def __init__(self, yonlendir):
        self.yonlendir, self.istekler = yonlendir, []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get(self, url, **kw):
        if url.endswith("/robots.txt"):
            return Yanit(200, "User-agent: *\nDisallow: /gizli/\n")
        self.istekler.append(url)
        return self.yonlendir(url)


def env(**ek):
    return {"DERMAAI_SCRAPE_AUTOSYNC": "true", "DERMAAI_SCRAPE_LIVE": "true", "DERMAAI_SCRAPE_TRENDYOL_ETKIN": "true",
            "DERMAAI_SCRAPE_TRENDYOL_IZIN_REFERANSI": "TEST", **YONETISIM, **ek}


def yonlendir(url):
    if "-x-c" in url:
        return Yanit(200, OKU("trendyol_liste.html"))
    if "111222333" in url:
        return Yanit(200, OKU("trendyol_urun.html"))
    return Yanit(200, OKU("trendyol_urun.html").replace("111222333", "444555666").replace("649.90", "499.00").replace("CeraVe", "CeraVe"))


def test_varsayilan_kapali_ve_izinsiz_kaynak_istek_atmaz(db_ortami):
    from dermaai.db.session import oturum
    o = Oturum(yonlendir)
    with oturum() as s:
        assert zamanlayici.tur(s, {}, lambda: o)["calisti"] is False
        r = zamanlayici.tur(s, {"DERMAAI_SCRAPE_AUTOSYNC": "true"}, lambda: o)             # genel anahtar açık, hiçbir kaynağın izni yok
        assert r["calisti"] and all(v["atlandi"] == "izin yok" for v in r["kaynaklar"].values())
    assert o.istekler == []


def test_yeni_urun_kesfi_ve_artimli_yenileme(db_ortami):
    from dermaai.db.session import oturum
    o = Oturum(yonlendir)
    with oturum() as s:
        pt.kategori_ekle(s, "trendyol", "/yuz-bakim-x-c143992", "Yüz Bakım", "yüz")
        r = zamanlayici.tur(s, env(DERMAAI_SCRAPE_KATEGORI_SAYFA="1"), lambda: o, simdi=T0, uyku=lambda x: None)
        ty = r["kaynaklar"]["trendyol"]
        assert ty["yeni_urun_kesfi"] == 2 and ty["hata"] == 0 and ty["durduruldu"] is False                     # ADS kartı alınmadı
        assert r["kaynaklar"]["amazon_tr"]["atlandi"] == "izin yok" and r["kaynaklar"]["hepsiburada"]["atlandi"] == "izin yok"
        assert s.scalar(select(func.count()).select_from(PazarTeklifi)) == 2 and s.scalar(select(PazarKategorisi.son_tarama)) is not None
        n1 = len(o.istekler)
        # hemen tekrar: kategori vadesi gelmedi, teklifler taze → hiçbir ağ isteği yok
        r2 = zamanlayici.tur(s, env(DERMAAI_SCRAPE_KATEGORI_SAYFA="1"), lambda: o, simdi=T0 + dt.timedelta(hours=1), uyku=lambda x: None)
        assert r2["kaynaklar"]["trendyol"]["yenilenen"] == 0 and r2["kaynaklar"]["trendyol"]["yeni_urun_kesfi"] == 0 and len(o.istekler) == n1
        # 25 saat sonra: teklifler eskidi → yenilenir; fiyat aynı olduğundan geçmişe satır eklenmez
        from dermaai.db.models import PazarFiyatGecmisi
        satir_once = s.scalar(select(func.count()).select_from(PazarFiyatGecmisi))
        r3 = zamanlayici.tur(s, env(DERMAAI_SCRAPE_KATEGORI_SAAT="9999"), lambda: o, simdi=T0 + dt.timedelta(hours=25), uyku=lambda x: None)
        assert r3["kaynaklar"]["trendyol"]["yenilenen"] == 2 and s.scalar(select(func.count()).select_from(PazarFiyatGecmisi)) == satir_once


def test_yenileme_sikligi_yapilandirilabilir(db_ortami):
    assert zamanlayici.yenileme_saati("trendyol", {}) == 24 and zamanlayici.yenileme_saati("trendyol", {"DERMAAI_SCRAPE_YENILEME_SAAT": "6"}) == 6
    assert zamanlayici.yenileme_saati("trendyol", {"DERMAAI_SCRAPE_YENILEME_SAAT": "6", "DERMAAI_SCRAPE_TRENDYOL_YENILEME_SAAT": "48"}) == 48
    assert zamanlayici.yenileme_saati("trendyol", {"DERMAAI_SCRAPE_YENILEME_SAAT": "abc"}) == 24 and zamanlayici.yenileme_saati("trendyol", {"DERMAAI_SCRAPE_YENILEME_SAAT": "0"}) == 1


def test_engelde_kaynak_kalici_durur_ikinci_tur_istek_atmaz(db_ortami):
    from dermaai.db.session import oturum
    o = Oturum(lambda url: Yanit(200, OKU("hepsiburada_guvenlik.html")))
    with oturum() as s:
        pt.kategori_ekle(s, "trendyol", "/yuz-bakim-x-c143992", "Yüz Bakım")
        r = zamanlayici.tur(s, env(), lambda: o, simdi=T0, uyku=lambda x: None)
        assert r["kaynaklar"]["trendyol"]["durduruldu"] is True and len(o.istekler) == 1                  # tek istek, yeniden deneme yok
    with oturum() as s:
        assert pt.kaynak_durumu_yukle(s, "trendyol").durduruldu
        r2 = zamanlayici.tur(s, env(), lambda: o, simdi=T0 + dt.timedelta(days=1), uyku=lambda x: None)
        assert r2["kaynaklar"]["trendyol"]["atlandi"].startswith("durduruldu") and len(o.istekler) == 1


def test_kontrol_merkezi_tur_hata_ve_sayilari_kalici_kaydeder(db_ortami):
    from dermaai.db.session import oturum
    o = Oturum(yonlendir)
    with oturum() as s:
        bos = pt.kontrol_merkezi(s, "trendyol", {}, simdi=T0)
        assert bos["toplam_teklif"] == 0 and bos["turlar"] == [] and bos["zamanlayici"]["acik"] is False and bos["istek_24s"] == 0
        pt.kategori_ekle(s, "trendyol", "/yuz-bakim-x-c143992", "Yüz Bakım", "yüz")
        pt.kategori_ekle(s, "trendyol", "/gunes-urunu-x-c143835", "Güneş Ürünü", "güneş")
        zamanlayici.tur(s, env(DERMAAI_SCRAPE_KATEGORI_SAYFA="1", DERMAAI_SCRAPE_KATEGORI_LIMITI="1"), lambda: o, simdi=T0, uyku=lambda x: None)
        k = pt.kontrol_merkezi(s, "trendyol", env(), simdi=T0 + dt.timedelta(hours=1))
        assert k["toplam_teklif"] == 2 and k["yeni_24s"] == 2 and k["yeni_7g"] == 2 and k["guncellenen_24s"] == 0
        assert k["aktif_kategori"] == 2 and k["taranmamis_kategori"] == 1 and k["zamanlayici"]["acik"] is True
        assert len(k["turlar"]) == 1 and k["turlar"][0]["durum"] == "tamamlandi" and k["turlar"][0]["yeni_urun"] == 2
        assert k["istek_24s"] == k["turlar"][0]["istek"] > 0 and k["hata_gecmisi"] == []
        # 3 gün sonra 24 saatlik pencere dışında kalır; 7 günlük pencerede durur
        eski = pt.kontrol_merkezi(s, "trendyol", env(), simdi=T0 + dt.timedelta(days=3))
        assert eski["yeni_24s"] == 0 and eski["yeni_7g"] == 2 and eski["istek_24s"] == 0


def test_engel_turu_durduruldu_olarak_kaydedilir_ve_izinsiz_tur_yazilmaz(db_ortami):
    from dermaai.db.session import oturum
    with oturum() as s:
        zamanlayici.tur(s, {"DERMAAI_SCRAPE_AUTOSYNC": "true"}, lambda: Oturum(yonlendir), simdi=T0)
        assert pt.kontrol_merkezi(s, "trendyol", {}, simdi=T0)["turlar"] == []                              # izin yok: tur kaydı yok
        pt.kategori_ekle(s, "trendyol", "/yuz-bakim-x-c143992", "Yüz Bakım")
        zamanlayici.tur(s, env(), lambda: Oturum(lambda u: Yanit(200, OKU("hepsiburada_guvenlik.html"))), simdi=T0, uyku=lambda x: None)
        t = pt.kontrol_merkezi(s, "trendyol", env(), simdi=T0)["turlar"]
        assert len(t) == 1 and t[0]["durum"] == "durduruldu" and t[0]["neden"]
