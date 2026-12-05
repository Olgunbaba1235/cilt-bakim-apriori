"""İşleme katmanı: eksik değer koruma, tekilleştirme, birim fiyat, kalite kapıları."""
from __future__ import annotations

import pandas as pd
import pytest

from dermaai.categories import bolge_bul
from dermaai.processing.normalize import kayit_normalize, kayitlari_normalize, sosyal_kanit_sayisi
from dermaai.processing.quality import kalite_olc, terfi_karari
from dermaai.processing.units import birim_fiyat_100, olcu_bul


@pytest.mark.parametrize("girdi,beklenen", [("302K", 302000), ("1,2M", 1200000), ("400+", 400), ("1.500", 1500),
                                            ("1,5B", 1500), (None, None), ("yok", None)])
def test_sosyal_kanit(girdi, beklenen):
    assert sosyal_kanit_sayisi(girdi) == beklenen


@pytest.mark.parametrize("ad,toplam,birim,adet", [
    ("Nemlendirici Krem 50 ml", 50, "ml", 1), ("2'li El Kremi 75 ml", 150, "ml", 2), ("3 x 50 ml Krem", 150, "ml", 3),
    ("Vücut Losyonu 1 lt", 1000, "ml", 1), ("Sabun 100 gr 4 adet", 400, "g", 4), ("Kil Maskesi 0,5 kg", 500, "g", 1),
])
def test_olcu(ad, toplam, birim, adet):
    o = olcu_bul(ad)
    assert (o.toplam, o.birim, o.paket_adedi) == (toplam, birim, adet)


def test_karma_sette_birim_fiyat_hesaplanmaz():
    assert olcu_bul("Serum 20ml + Krem 5ml Set") is None
    assert birim_fiyat_100(500, None) is None
    assert birim_fiyat_100(200, olcu_bul("Krem 50 ml")) == 400.0


def test_eksik_degerler_sifira_cevrilmez():
    u, a = kayit_normalize({"kategori_id": 1204, "sira": 1, "urun": {"id": 5, "name": "Krem", "price": {"current": 100}}})
    assert a["puan"] is None and a["puan_sayisi"] is None and a["favori_sayisi"] is None and a["siparis_rozeti_min"] is None
    assert a["fiyat"] == 100 and a["indirim_orani"] == 0.0


def test_kaynak_sifir_derse_sifir_yazilir():
    _, a = kayit_normalize({"urun": {"id": 5, "ratingScore": {"averageRating": 0, "totalCount": 0}, "price": {"current": 1}}})
    assert a["puan_sayisi"] == 0 and a["puan"] is None  # değerlendirme yoksa ortalama puan tanımsızdır


def test_kimliksiz_kayit_atlanir():
    assert kayit_normalize({"urun": {"name": "x"}}) is None


def test_id_ile_tekillestirme_en_ust_sirayi_tutar():
    k = [{"kategori_id": 1, "sira": 30, "urun": {"id": 7, "name": "A", "price": {"current": 10}}},
         {"kategori_id": 2, "sira": 3, "urun": {"id": 7, "name": "A", "price": {"current": 10}}},
         {"kategori_id": 2, "sira": 4, "urun": {"name": "kimliksiz"}}]
    urunler, anliklar, atlanan = kayitlari_normalize(k)
    assert len(urunler) == 1 and anliklar[0]["liste_sirasi"] == 3 and atlanan == 1


def test_gercek_veride_bolgeler_ayrisir(gercek_df):
    bolgeler = set(gercek_df["bolge"])
    for b in ["Yüz", "Göz Çevresi", "Dudak", "Vücut", "Güneş Koruma", "El", "Ayak", "Banyo", "Duş", "Bakım Yağları", "Bakım Setleri"]:
        assert b in bolgeler, b


def test_bolge_yaprak_kategoriden(gercek_df):
    assert bolge_bul(104064, "Ayak Kremi") == "Ayak"
    assert bolge_bul(104064, "El Kremi") == "El"
    assert bolge_bul(143992, "Dudak Kremi ve Peelingi") == "Dudak"
    assert bolge_bul(103107, "Duş Jeli") == "Duş"


def test_gercek_veride_eksik_rozet_nan_kalir(gercek_df):
    assert gercek_df["siparis_rozeti_min"].isna().any()
    assert not (gercek_df["siparis_rozeti_min"] == 0).any()


def test_kalite_ve_terfi_kapilari(gercek_df):
    A = gercek_df.copy()
    k = kalite_olc(A)
    assert k.tekil_urun == len(A) and k.eksik_oranlari["fiyat"] == 0
    assert terfi_karari("success", 1.0, True, k, 0.8, 100, 0.05).terfi
    assert not terfi_karari("partial", 0.5, True, k, 0.8, 100, 0.05).terfi
    assert not terfi_karari("failed", 0.0, True, k, 0.8, 100, 0.05).terfi
    assert not terfi_karari("success", 1.0, False, k, 0.8, 100, 0.05).terfi
    assert terfi_karari("success", 1.0, False, k, 0.8, 100, 0.05, eski_aktarim=True).terfi
    az = kalite_olc(A.head(20))
    assert not terfi_karari("success", 1.0, True, az, 0.8, 100, 0.05).terfi


def test_eksik_fiyat_terfiyi_engeller(gercek_df):
    A = gercek_df.copy()
    A.loc[A.index[:100], "fiyat"] = None
    k = kalite_olc(A)
    karar = terfi_karari("success", 1.0, True, k, 0.8, 100, 0.05)
    assert not karar.terfi and any("Eksik fiyat" in g for g in karar.gerekceler)
