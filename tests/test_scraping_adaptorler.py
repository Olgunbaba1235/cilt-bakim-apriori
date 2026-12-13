"""Üç adaptörün kayıtlı (SENTETİK) HTML örnekleriyle doğrulanması. Gerçek sayfa kaydı değildir; canlı istek yoktur."""
from __future__ import annotations

from pathlib import Path

import pytest

from dermaai.scraping import ADAPTORLER
from dermaai.scraping.adaptor import SayfaYapisiHatasi, engel_nedeni
from dermaai.scraping.model import gtin_gecerli, kalite_skoru, tr_sayi

F = Path(__file__).parent / "fixtures" / "scraping"
ZAMAN = "2026-12-11T10:00:00+00:00"


def oku(ad: str) -> str:
    return (F / ad).read_text(encoding="utf-8")


def test_tr_sayi_bicimleri():
    assert tr_sayi("1.299,90 TL") == 1299.9 and tr_sayi("₺689,00") == 689.0 and tr_sayi("1299.90") == 1299.9
    assert tr_sayi("1,299.90") == 1299.9 and tr_sayi("2.113 değerlendirme") == 2113.0 and tr_sayi("9,2") == 9.2
    assert tr_sayi("yok") is None and tr_sayi(None) is None


def test_gtin_saglama_basamagi():
    assert gtin_gecerli("3337875764315") and gtin_gecerli("8690001000011")
    assert gtin_gecerli("1234567890123") is None and gtin_gecerli("0000000000000") is None and gtin_gecerli("123") is None


def test_trendyol_urun_alanlari():
    g = ADAPTORLER["trendyol"].urun_ayikla(oku("trendyol_urun.html"), "https://www.trendyol.com/la-roche-posay/anthelios-p-111222333?boutiqueId=1", ZAMAN)
    assert (g.platform, g.platform_urun_id) == ("trendyol", "111222333")
    assert g.url == "https://www.trendyol.com/la-roche-posay/anthelios-p-111222333"        # sorgu parametresi atıldı
    assert g.marka == "La Roche-Posay" and g.barkod == "3337875764315" and g.fiyat == 649.9 and g.onceki_fiyat == 799.9
    assert g.indirim_orani == 18.8 and g.stok_durumu == "stokta" and g.satici_adi == "Dermoeczane Mağazası" and g.satici_puani == 4.6
    assert g.puan == 4.7 and g.degerlendirme_sayisi == 1834 and g.kategori_yolu == ["Kozmetik", "Güneş Ürünü", "Yüz Güneş Kremi"]
    assert g.miktar_metni == "50 ml" and g.inci and g.inci.startswith("Aqua, Homosalate") and g.kaynak_ozet and not g.uyarilar
    assert g.kalite == 100.0


def test_amazon_urun_alanlari_domdan():
    g = ADAPTORLER["amazon_tr"].urun_ayikla(oku("amazon_tr_urun.html"), "https://www.amazon.com.tr/La-Roche/dp/B0AAAAAAA1/ref=sr_1_1", ZAMAN)
    assert g.platform_urun_id == "B0AAAAAAA1" and g.marka == "La Roche-Posay" and g.ad.startswith("La Roche-Posay Anthelios")
    assert g.fiyat == 689.0 and g.onceki_fiyat == 799.9 and g.indirim_orani == 13.9      # çizili fiyat ayrı sınıfta okunur
    assert g.puan == 4.6 and g.degerlendirme_sayisi == 2113 and g.stok_durumu == "stokta" and g.satici_adi == "Amazon.com.tr"
    assert g.barkod == "3337875764315" and g.kategori_yolu == ["Güzellik", "Cilt Bakımı", "Güneş Kremi"] and g.inci.startswith("Aqua")


def test_hepsiburada_urun_alanlari_ve_gecersiz_barkod_reddi():
    g = ADAPTORLER["hepsiburada"].urun_ayikla(oku("hepsiburada_urun.html"), "https://www.hepsiburada.com/la-roche-posay-anthelios-p-HBCV00001ABCD", ZAMAN)
    assert g.platform_urun_id == "HBCV00001ABCD" and g.marka == "La Roche-Posay" and g.fiyat == 709.0 and g.onceki_fiyat == 799.9
    assert g.barkod is None                                   # sayfadaki "1234567890123" sağlama basamağını geçmez: uydurma barkod kullanılmaz
    assert g.satici_adi == "Eczanem Online" and g.satici_puani == 4.4 and g.degerlendirme_sayisi == 412 and g.kategori_yolu == ["Kozmetik", "Güneş Kremi"]
    assert g.inci is None and g.kalite == kalite_skoru(g) and g.kalite < 100


@pytest.mark.parametrize("kod,dosya,beklenen", [
    ("trendyol", "trendyol_liste.html", ["111222333", "444555666"]),              # sponsorlu (ADS) kart dışlanır
    ("amazon_tr", "amazon_tr_liste.html", ["B0AAAAAAA1", "B0BBBBBBB2"]),
    ("hepsiburada", "hepsiburada_liste.html", ["HBCV00001ABCD", "HBC00002WXYZ"]),
])
def test_liste_sayfalari(kod, dosya, beklenen):
    kartlar = ADAPTORLER[kod].liste_ayikla(oku(dosya))
    assert [k.platform_urun_id for k in kartlar] == beklenen
    assert all(k.url.startswith("https://") and "?" not in k.url for k in kartlar)


def test_yapi_degisirse_sessiz_bos_kayit_uretilmez():
    for a in ADAPTORLER.values():
        with pytest.raises(SayfaYapisiHatasi):
            a.urun_ayikla("<html><body><p>Bakımdayız</p></body></html>", f"{a.taban_url}/x", ZAMAN)
        with pytest.raises(SayfaYapisiHatasi):
            a.liste_ayikla("<html><body>boş</body></html>")


def test_bozuk_html_ve_json_ld_cokmez():
    html = '<html><script type="application/ld+json">{bozuk</script><div><span id="productTitle">Ürün X<p>kapanmamış'
    with pytest.raises(SayfaYapisiHatasi):                    # kimlik yok → reddedilir ama çökmez
        ADAPTORLER["amazon_tr"].urun_ayikla(html, "https://www.amazon.com.tr/x", ZAMAN)
    g = ADAPTORLER["amazon_tr"].urun_ayikla(html, "https://www.amazon.com.tr/x/dp/B0CCCCCCC3", ZAMAN)
    assert g.ad.startswith("Ürün X") and g.fiyat is None and g.kalite < 30      # eksik veri uydurulmaz, kalite düşer


def test_makul_olmayan_fiyat_bos_birakilir():
    html = oku("trendyol_urun.html").replace('"price":"649.90"', '"price":"0.01"')
    g = ADAPTORLER["trendyol"].urun_ayikla(html.replace("prc-dsc", "x").replace("prc-org", "y"), "https://www.trendyol.com/a-p-111222333", ZAMAN)
    assert g.fiyat is None and g.indirim_orani is None and any("makul aralık" in u for u in g.uyarilar)


def test_onceki_fiyat_guncelden_dusukse_indirim_uydurulmaz():
    html = oku("trendyol_urun.html").replace("799,90 TL", "500,00 TL")
    g = ADAPTORLER["trendyol"].urun_ayikla(html, "https://www.trendyol.com/a-p-111222333", ZAMAN)
    assert g.onceki_fiyat is None and g.indirim_orani is None


def test_engel_sayfalari_taninir_gercek_sayfa_yanlis_isaretlenmez():
    assert engel_nedeni(oku("amazon_tr_captcha.html")) and engel_nedeni(oku("hepsiburada_guvenlik.html"))
    assert engel_nedeni("", 403) == "HTTP 403"
    assert engel_nedeni(oku("amazon_tr_urun.html")) is None and engel_nedeni(oku("trendyol_urun.html")) is None


def test_satis_adedi_ve_ciro_alani_yok():
    from dermaai.scraping.model import UrunGozlemi
    assert not {"satis_adedi", "ciro", "adet"} & set(UrunGozlemi("x", "1", "u", "z").sozluk())
