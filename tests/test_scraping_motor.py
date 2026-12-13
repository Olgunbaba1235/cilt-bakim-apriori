"""Toplayıcı: izin kapısı, robots, hız sınırı, üstel geri çekilme, CAPTCHA'da durdurma, önbellek. Ağ yok: sahte oturum."""
from __future__ import annotations

from pathlib import Path

import pytest

from dermaai.scraping import ADAPTORLER
from dermaai.scraping.izin import izin_durumu
from dermaai.scraping.motor import CanliTaramaKapali, KaynakDurduruldu, KaynakDurumu, Toplayici

from .conftest import YONETISIM

F = Path(__file__).parent / "fixtures" / "scraping"
ROBOTS = "User-agent: *\nDisallow: /gizli/\nDisallow: /*?sst=\n"
ACIK = {"DERMAAI_SCRAPE_LIVE": "true", "DERMAAI_SCRAPE_TRENDYOL_ETKIN": "true", "DERMAAI_SCRAPE_TRENDYOL_IZIN_REFERANSI": "TEST-IZIN-1", **YONETISIM}
URUN = "https://www.trendyol.com/la-roche-posay/anthelios-p-111222333"


class Yanit:
    def __init__(self, kod=200, metin="", basliklar=None):
        self.status_code, self.text, self.headers = kod, metin, basliklar or {}


class Oturum:
    def __init__(self, yanitlar, robots=ROBOTS, robots_kodu=200):
        self.yanitlar, self.robots, self.robots_kodu, self.istekler = list(yanitlar), robots, robots_kodu, []

    def get(self, url, **kw):
        if url.endswith("/robots.txt"):
            return Yanit(self.robots_kodu, self.robots)
        self.istekler.append(url)
        y = self.yanitlar.pop(0) if len(self.yanitlar) > 1 else self.yanitlar[0]
        if isinstance(y, Exception):
            raise y
        return y


class Saat:
    def __init__(self):
        self.t, self.uykular = 1000.0, []

    def __call__(self):
        return self.t

    def uyku(self, s):
        self.uykular.append(round(s, 2))
        self.t += s


def toplayici(oturum, env=ACIK, **kw):
    saat = Saat()
    return Toplayici(ADAPTORLER["trendyol"], oturum, env, uyku=saat.uyku, saat=saat, **kw), saat


HTML = (F / "trendyol_urun.html").read_text(encoding="utf-8")


def test_varsayilan_kapali_hicbir_istek_atilmaz():
    o = Oturum([Yanit(200, HTML)])
    t, _ = toplayici(o, env={})
    with pytest.raises(CanliTaramaKapali) as e:
        t.getir(URUN)
    assert "DERMAAI_SCRAPE_LIVE" in str(e.value) and "IZIN_REFERANSI" in str(e.value)
    assert o.istekler == []


def test_izin_referansi_bos_ya_da_tek_anahtar_yetmez():
    assert not izin_durumu("trendyol", {"DERMAAI_SCRAPE_LIVE": "true", "DERMAAI_SCRAPE_TRENDYOL_ETKIN": "true"}).canli_izinli
    assert not izin_durumu("trendyol", {"DERMAAI_SCRAPE_TRENDYOL_ETKIN": "true", "DERMAAI_SCRAPE_TRENDYOL_IZIN_REFERANSI": "x"}).canli_izinli
    assert izin_durumu("trendyol", ACIK).canli_izinli
    assert not izin_durumu("hepsiburada", ACIK).canli_izinli                      # başka kaynağın izni geçmez
    assert "403" in izin_durumu("hepsiburada", {}).robots_notu


def test_robots_okunamazsa_fail_closed_ve_kaynak_durur():
    o = Oturum([Yanit(200, HTML)], robots_kodu=403)
    t, _ = toplayici(o)
    with pytest.raises(KaynakDurduruldu):
        t.getir(URUN)
    assert t.durum.durduruldu and "robots" in t.durum.neden and o.istekler == []


def test_robots_yasak_url_istenmez():
    o = Oturum([Yanit(200, HTML)])
    t, _ = toplayici(o)
    with pytest.raises(KaynakDurduruldu):
        t.getir("https://www.trendyol.com/x-c1?sst=PRICE_BY_ASC")
    assert o.istekler == []


def test_basarili_istek_ve_hiz_siniri():
    o = Oturum([Yanit(200, HTML)])
    t, saat = toplayici(o, min_aralik=4.0)
    t.getir(URUN)
    t.getir(URUN + "2")
    assert len(o.istekler) == 2 and len(saat.uykular) == 1 and saat.uykular[0] >= 4.0 - 0.01 - 0.0


def test_ustel_geri_cekilme_ve_retry_after():
    o = Oturum([Yanit(503), Yanit(429, "", {"Retry-After": "30"}), Yanit(200, HTML)])
    t, saat = toplayici(o, min_aralik=0, taban_bekleme=5.0, azami_deneme=3)
    assert t.getir(URUN) == HTML
    assert 30.0 in saat.uykular and any(4.0 <= u <= 6.0 for u in saat.uykular)      # 503 → 5·2⁰ (±%20); 429 → Retry-After
    assert t.durum.ardisik_hata == 0 and t.durum.son_basarili


def test_art_arda_hata_esigi_kaynagi_durdurur():
    o = Oturum([Yanit(503)])
    t, _ = toplayici(o, min_aralik=0, azami_deneme=3)
    t.durum.ardisik_hata = 3
    with pytest.raises(KaynakDurduruldu):
        t.getir(URUN)
    assert t.durum.durduruldu
    with pytest.raises(KaynakDurduruldu):                # durdurulan kaynak yeni istek atmaz
        t.getir(URUN + "9")
    assert len(o.istekler) <= 2


@pytest.mark.parametrize("yanit", [Yanit(403, "Forbidden"), Yanit(200, (F / "hepsiburada_guvenlik.html").read_text(encoding="utf-8")),
                                   Yanit(200, (F / "amazon_tr_captcha.html").read_text(encoding="utf-8"))])
def test_captcha_ve_engelde_durur_yeniden_denemez(yanit):
    o = Oturum([yanit])
    t, saat = toplayici(o, min_aralik=0)
    with pytest.raises(KaynakDurduruldu):
        t.getir(URUN)
    assert len(o.istekler) == 1 and saat.uykular == [] and t.durum.durduruldu          # aşma/yeniden deneme YOK


def test_onbellek_tazeyse_ag_istegi_yok(tmp_path):
    o = Oturum([Yanit(200, HTML)])
    t, _ = toplayici(o, onbellek=tmp_path, min_aralik=0)
    t.getir(URUN)
    t.getir(URUN)
    assert len(o.istekler) == 1 and t.onbellek_isabeti == 1


def test_urunleri_topla_hata_ayirir_ve_kategori_tarama_sayfalari_birlestirir():
    liste = (F / "trendyol_liste.html").read_text(encoding="utf-8")
    o = Oturum([Yanit(200, liste), Yanit(200, liste)])
    t, _ = toplayici(o, min_aralik=0)
    kartlar = t.kategori_tara("/yuz-bakim-x-c143992", 3)
    assert [k.platform_urun_id for k in kartlar] == ["111222333", "444555666"] and len(o.istekler) == 2     # 2. sayfa yeni ürün getirmedi → durur
    o2 = Oturum([Yanit(200, HTML), Yanit(200, "<html>bozuk</html>")])
    t2, _ = toplayici(o2, min_aralik=0)
    gozlemler, hatalar = t2.urunleri_topla([URUN, "https://www.trendyol.com/a-p-5"])
    assert len(gozlemler) == 1 and len(hatalar) == 1
