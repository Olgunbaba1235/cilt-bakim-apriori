"""Toplama katmanı: robots.txt uyumu, fail-closed davranışı, engel ve kısmi tarama."""
from __future__ import annotations

from dermaai.categories import KATEGORILER
from dermaai.collectors import trendyol_public as tp
from dermaai.collectors.robots import RobotsKurallari
from dermaai.collectors.trendyol_seller import SaticiKimligi, paket_satirlari

from .conftest import props_html


class Yanit:
    def __init__(self, kod: int, metin: str = ""):
        self.status_code, self.text = kod, metin


class SahteOturum:
    """URL'ye göre yanıt veren sahte HTTP oturumu; istenen her URL'yi kaydeder."""

    def __init__(self, robots: str | None, sayfa_yaniti):
        self.robots, self.sayfa_yaniti, self.istenenler = robots, sayfa_yaniti, []

    def get(self, url, **kw):
        self.istenenler.append(url)
        if url.endswith("/robots.txt"):
            return Yanit(200, self.robots) if self.robots is not None else Yanit(404)
        return self.sayfa_yaniti(url)


def _urunler(ham_kayitlar, n=36, reklam=0):
    u = [dict(k["urun"]) for k in ham_kayitlar[:n]]
    for x in u[:reklam]:
        x["cardType"] = "ADS"
    return u


# ------------------------------------------------------------------ robots
def test_sst_parametresi_robots_tarafindan_yasak(robots_metni):
    r = RobotsKurallari(robots_metni)
    assert not r.izinli_mi("https://www.trendyol.com/yuz-bakim-x-c143992?sst=BEST_SELLER&pi=2", "DermaAI")
    assert not r.izinli_mi("https://www.trendyol.com/yuz-bakim-x-c143992?pi=2&sst=BEST_SELLER", "DermaAI")


def test_sade_kategori_ve_sayfalama_izinli(robots_metni):
    r = RobotsKurallari(robots_metni)
    for k in KATEGORILER:
        assert r.izinli_mi(tp.sayfa_url(k, 1), "DermaAI"), k
        assert r.izinli_mi(tp.sayfa_url(k, 3), "DermaAI"), k


def test_arama_ve_filtreli_sayfalama_yasak(robots_metni):
    r = RobotsKurallari(robots_metni)
    assert not r.izinli_mi("https://www.trendyol.com/sr?q=krem", "DermaAI")
    assert not r.izinli_mi("https://www.trendyol.com/krem-x-c615-a12-v34?pi=2", "DermaAI")
    assert r.izinli_mi("https://www.trendyol.com/marka-x-b1-c2-a3-v4", "DermaAI")  # Allow daha uzun


def test_ozel_ajan_grubu_secilir(robots_metni):
    r = RobotsKurallari(robots_metni)
    assert not r.izinli_mi("https://www.trendyol.com/yuz-bakim-x-c143992", "AhrefsBot/7.0")


def test_bos_robots_her_seye_izin_verir():
    assert RobotsKurallari("User-agent: *\nDisallow:\n").izinli_mi("https://x.com/a?sst=1", "b")


# ------------------------------------------------------------------ toplayıcı
def test_toplayici_hicbir_istekte_sst_kullanmaz(robots_metni, ham_kayitlar):
    o = SahteOturum(robots_metni, lambda url: Yanit(200, props_html(_urunler(ham_kayitlar))))
    sonuc, kayitlar = tp.topla(o, 2, KATEGORILER[:2], uyku=lambda s: None, gunluk=lambda m: None)
    assert sonuc.durum == "success" and sonuc.kapsama == 1.0
    assert all("sst" not in u for u in o.istenenler)
    assert len(kayitlar) == 2 * 2 * 36


def test_robots_alinamazsa_tarama_baslamaz(ham_kayitlar):
    o = SahteOturum(None, lambda url: Yanit(200, props_html(_urunler(ham_kayitlar))))
    sonuc, kayitlar = tp.topla(o, 2, KATEGORILER[:2], uyku=lambda s: None, gunluk=lambda m: None)
    assert sonuc.durum == "blocked" and kayitlar == []
    assert o.istenenler == ["https://www.trendyol.com/robots.txt"]


def test_yasak_url_istenmez_ve_tarama_durur(ham_kayitlar):
    yasakli = "User-agent: *\nDisallow: /*?pi=\n"
    o = SahteOturum(yasakli, lambda url: Yanit(200, props_html(_urunler(ham_kayitlar))))
    sonuc, _ = tp.topla(o, 3, KATEGORILER[:2], uyku=lambda s: None, gunluk=lambda m: None)
    assert not any("pi=" in u for u in o.istenenler)
    assert sonuc.durum == "partial" and sonuc.basarili_sayfa == 1
    assert sonuc.hatalar[-1].tur == "yasak_url"


def test_403_engelinde_durur_ve_asmaya_calismaz(robots_metni):
    o = SahteOturum(robots_metni, lambda url: Yanit(403, "erişim engellendi"))
    sonuc, kayitlar = tp.topla(o, 3, KATEGORILER[:3], uyku=lambda s: None, gunluk=lambda m: None)
    assert sonuc.durum == "blocked" and not kayitlar
    assert len(o.istenenler) == 2  # robots + ilk sayfa; sonra durur


def test_reklam_kartlari_isaretlenir(robots_metni, ham_kayitlar):
    o = SahteOturum(robots_metni, lambda url: Yanit(200, props_html(_urunler(ham_kayitlar, reklam=4))))
    _, kayitlar = tp.topla(o, 1, KATEGORILER[:1], uyku=lambda s: None, gunluk=lambda m: None)
    assert sum(k["reklam"] for k in kayitlar) == 4


def test_sayfa_yapisi_degisirse_hata_kaydi(robots_metni):
    o = SahteOturum(robots_metni, lambda url: Yanit(200, "<html>yeni tasarım</html>"))
    sonuc, _ = tp.topla(o, 2, KATEGORILER[:1], uyku=lambda s: None, gunluk=lambda m: None)
    assert sonuc.durum == "failed" and sonuc.hatalar[0].asama == "ayiklama"


def test_props_ayiklayici_dize_icindeki_parantezi_atlar(ham_kayitlar):
    u, meta = tp.sayfa_urunleri(props_html(_urunler(ham_kayitlar, 3), toplam=77))
    assert len(u) == 3 and meta["toplam"] == 77


def test_ham_dosya_yazilir_ve_ozeti_dogru(tmp_path, robots_metni, ham_kayitlar):
    import hashlib
    o = SahteOturum(robots_metni, lambda url: Yanit(200, props_html(_urunler(ham_kayitlar, 5))))
    sonuc, _ = tp.topla(o, 1, KATEGORILER[:1], ham_klasor=tmp_path, uyku=lambda s: None, gunluk=lambda m: None)
    govde = open(sonuc.ham_dosya, "rb").read()
    assert hashlib.sha256(govde).hexdigest() == sonuc.ham_sha256


# ------------------------------------------------------------------ satıcı API
def test_satici_kimligi_gizli_bilgiyi_gostermez():
    assert "gizli" not in repr(SaticiKimligi("123", "gizli-anahtar", "gizli-sir"))


def test_paket_satirlari_eksik_alanlari_none_birakir():
    satirlar = list(paket_satirlari({"orderNumber": 1, "id": 9, "orderDate": 1733300000000,
                                     "lines": [{"barcode": "B1", "quantity": 2, "price": 100.0}]}))
    assert satirlar[0]["adet"] == 2 and satirlar[0]["satir_tutari"] == 200.0 and satirlar[0]["siparis_tarihi"] is not None
    (eksik,) = paket_satirlari({"orderNumber": 1, "id": 9, "lines": [{"barcode": "B2", "quantity": 2}]})
    assert eksik["satir_tutari"] is None and eksik["birim_fiyat"] is None
