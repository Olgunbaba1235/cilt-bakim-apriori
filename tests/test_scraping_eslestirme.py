"""Platformlar arası eşleştirme: doğru eşleşmeler ve (daha önemlisi) yanlış eşleşmenin engellenmesi."""
from __future__ import annotations

from dermaai.scraping.eslestirme import Aday, kumele, normalize, skorla

GT = "3337875764315"


def a(platform, pid, ad, marka="La Roche-Posay", barkod=None, miktar=None, yol=None):
    return Aday((platform, pid), ad, marka, barkod, miktar, yol or [])


def test_normalize_turkce_ve_aksan():
    assert normalize("L'Oréal Paris") == "loreal paris" and normalize("ŞAMPUAN İÇİN") == "sampuan icin"


def test_barkod_esit_kesin_eslesme():
    r = skorla(a("trendyol", "1", "Anthelios UVMune 400 50 ml", barkod=GT), a("amazon_tr", "B0AAAAAAA1", "Farklı yazılmış ad 50 ml", barkod=GT))
    assert (r.guven, r.yontem) == (1.0, "barkod")


def test_farkli_gecerli_barkod_ayni_ad_olsa_da_eslesmez():
    r = skorla(a("trendyol", "1", "Anthelios SPF50 50 ml", barkod=GT), a("amazon_tr", "2", "Anthelios SPF50 50 ml", barkod="8690001000011"))
    assert r.yontem == "red" and "barkod" in r.gerekce[0]


def test_barkod_esit_ama_olcu_celisirse_veri_hatasi_eslesmez():
    r = skorla(a("trendyol", "1", "Anthelios 50 ml", barkod=GT), a("amazon_tr", "2", "Anthelios 100 ml", barkod=GT))
    assert r.yontem == "red" and "veri hatası" in r.gerekce[0]


def test_ad_ile_eslesme_guven_ve_aciklama():
    r = skorla(a("trendyol", "1", "La Roche-Posay Anthelios UVMune 400 SPF50+ Yüz Güneş Kremi 50 ml"),
               a("hepsiburada", "H1", "Anthelios UVMune 400 SPF 50+ Yüz Güneş Kremi 50 ml"))
    assert r.yontem == "ad" and 0.85 <= r.guven <= 1.0 and any("marka eşit" in g for g in r.gerekce)


def test_farkli_boyut_varyant_ve_derisim_asla_eslesmez():
    taban = a("trendyol", "1", "La Roche-Posay Anthelios SPF50 Güneş Kremi 50 ml")
    for ad, neden in [("La Roche-Posay Anthelios SPF50 Güneş Kremi 100 ml", "Paket boyutu"),
                      ("La Roche-Posay Anthelios SPF30 Güneş Kremi 50 ml", "varyant farklı: spf"),
                      ("La Roche-Posay Anthelios SPF50 Güneş Kremi 50 g", "Ölçü birimi")]:
        r = skorla(taban, a("amazon_tr", "2", ad))
        assert r.yontem == "red" and neden in r.gerekce[0], (ad, r)
    assert skorla(a("trendyol", "1", "The Ordinary Salisilik Asit %2 Serum 30 ml", "The Ordinary"),
                  a("amazon_tr", "2", "The Ordinary Salisilik Asit %0,5 Serum 30 ml", "The Ordinary")).yontem == "red"
    assert skorla(a("trendyol", "1", "CeraVe Nemlendirici Gece Kremi 50 ml", "CeraVe"),
                  a("amazon_tr", "2", "CeraVe Nemlendirici Gündüz Kremi 50 ml", "CeraVe")).yontem == "red"


def test_farkli_marka_eslesmez_marka_alt_kumesi_eslesir():
    assert skorla(a("trendyol", "1", "Nemlendirici Krem 50 ml", "CeraVe"), a("amazon_tr", "2", "Nemlendirici Krem 50 ml", "Nivea")).yontem == "red"
    assert skorla(a("trendyol", "1", "Revitalift Serum 30 ml", "L'Oréal Paris"), a("amazon_tr", "2", "Revitalift Serum 30 ml", "L'Oreal")).yontem == "ad"


def test_olcu_yoksa_ve_marka_yoksa_guven_duser_onay_gerekir():
    r = skorla(a("trendyol", "1", "Anthelios UVMune Güneş Kremi"), a("amazon_tr", "2", "Anthelios UVMune Güneş Kremi"))
    assert r.guven < 0.85 and any("ölçü yok" in u for u in r.uyarilar)
    r2 = skorla(a("trendyol", "1", "Anthelios UVMune Güneş Kremi 50 ml"), a("amazon_tr", "2", "Anthelios UVMune Güneş Kremi 50 ml", marka=None))
    assert r2.guven < 0.9 and any("marka" in g for g in r2.gerekce)


def test_kumeleme_uc_platform_tek_teklif_ve_karisik_urunler_ayri():
    adaylar = [
        a("trendyol", "T1", "La Roche-Posay Anthelios SPF50 Güneş Kremi 50 ml", barkod=GT),
        a("amazon_tr", "A1", "La Roche-Posay Anthelios SPF 50 Güneş Kremi 50 ml", barkod=GT),
        a("hepsiburada", "H1", "Anthelios SPF50 Güneş Kremi 50 ml"),
        a("trendyol", "T2", "La Roche-Posay Anthelios SPF50 Güneş Kremi 100 ml"),         # farklı boyut: ayrı ürün
        a("trendyol", "T3", "CeraVe Nemlendirici Krem 340 g", "CeraVe"),                  # tek platformda: küme yok
    ]
    k = kumele(adaylar)
    assert len(k) == 1 and k[0]["uyeler"] == [("amazon_tr", "A1"), ("hepsiburada", "H1"), ("trendyol", "T1")]
    assert k[0]["durum"] == "otomatik" and k[0]["gerekce"]


def test_gecisli_yanlis_birlesme_engellenir():
    # T(50 ml) ~ A(ölçüsüz) ~ H(100 ml) ama T ve H birbiriyle uyumsuz → üçü aynı kümede olamaz
    adaylar = [a("trendyol", "T", "Anthelios Güneş Kremi SPF50 50 ml"), a("amazon_tr", "A", "Anthelios Güneş Kremi SPF50"),
               a("hepsiburada", "H", "Anthelios Güneş Kremi SPF50 100 ml")]
    for k in kumele(adaylar):
        assert not ({("trendyol", "T"), ("hepsiburada", "H")} <= set(k["uyeler"]))
    assert all(len(k["uyeler"]) == len({p for p, _ in k["uyeler"]}) for k in kumele(adaylar))


def test_deterministik_ve_olcek():
    import time
    adaylar = [a(p, f"{p}{i}", f"Marka{i % 200} Ürün{i} Serum 30 ml", f"Marka{i % 200}") for i in range(1200) for p in ("trendyol", "amazon_tr", "hepsiburada")]
    t0 = time.perf_counter()
    k = kumele(adaylar)
    assert time.perf_counter() - t0 < 30 and k == kumele(list(reversed(adaylar)))
    assert len(k) == 1200 and all(len(x["uyeler"]) == 3 for x in k)
