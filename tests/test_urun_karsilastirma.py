"""Ürün karşılaştırma: birim/kategori uyumu açıkça denetlenir, eşdeğerlik varsayılmaz, satış adedi uydurulmaz."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from dermaai.analytics import pricing


def _df():
    satir = lambda i, ad, fiyat, birim, bf, kat="Serum", yorum=100, ic=("niacinamide", "gliserin"): {
        "urun_id": i, "ad": ad, "marka": f"M{i}", "yaprak_kategori": kat, "bolge": "Yüz", "fiyat": fiyat, "liste_fiyati": fiyat * 1.2, "indirim_orani": 20.0,
        "birim": birim, "birim_miktar": 30.0 if birim else np.nan, "paket_adedi": 1.0, "birim_fiyat_100": bf, "puan": 4.5, "puan_sayisi": yorum,
        "favori_sayisi": 10.0, "siparis_rozeti_min": 50.0, "icerikler": list(ic), "kargo_bedava": True, "resmi_satici": False}
    return pd.DataFrame([satir(1, "A", 150, "ml", 500.0), satir(2, "B", 90, "ml", 300.0, ic=("niacinamide", "retinol")),
                         satir(3, "C", 60, "g", 200.0), satir(4, "D", 80, "ml", 400.0, kat="Krem", yorum=5), satir(5, "E", 70, None, np.nan)])


def test_ayni_birim_ve_kategoride_birim_fiyat_kiyaslanir():
    r = pricing.urun_karsilastir(_df(), [1, 2])
    assert r["birim_fiyat_karsilastirilabilir"] and r["ayni_kategori"] and not r["uyarilar"]
    b = r["birim_fiyat"]
    assert b["en_ucuz_urun_id"] == 2 and b["fark_yuzde"] == {1: 66.7, 2: 0.0}                  # 500/300 − 1
    assert r["icerik"]["ortak"] == ["niacinamide"] and r["icerik"]["ayirt_edici"] == {1: ["gliserin"], 2: ["retinol"]}
    assert all("satis" not in k and "ciro" not in k for u in r["urunler"] for k in u)           # satış/ciro uydurulmaz


def test_farkli_olcu_birimi_esdeger_sayilmaz():
    r = pricing.urun_karsilastir(_df(), [1, 3])                                                   # ml ile g
    assert not r["birim_fiyat_karsilastirilabilir"] and "birim_fiyat" not in r and any("ölçü birimi" in u for u in r["uyarilar"])
    bilinmeyen = pricing.urun_karsilastir(_df(), [1, 5])                                          # birim bilinmiyor
    assert not bilinmeyen["birim_fiyat_karsilastirilabilir"]


def test_farkli_kategori_ve_dusuk_yorum_uyarisi():
    r = pricing.urun_karsilastir(_df(), [1, 4])
    assert not r["ayni_kategori"] and any("farklı kategorilerde" in u for u in r["uyarilar"]) and any("puan güvenilir değil" in u for u in r["uyarilar"])
    assert {u["urun_id"]: u["yorum_guveni"] for u in r["urunler"]} == {1: "yeterli", 4: "düşük"}


def test_secim_siniri_eksik_urun_ve_tekrar():
    with pytest.raises(ValueError):
        pricing.urun_karsilastir(_df(), [1])
    with pytest.raises(ValueError):
        pricing.urun_karsilastir(_df(), [1, 1])                                                   # tekrar tek ürün sayılır
    with pytest.raises(ValueError):
        pricing.urun_karsilastir(_df(), [1, 2, 3, 4, 5])
    with pytest.raises(LookupError):
        pricing.urun_karsilastir(_df(), [1, 99])
    r = pricing.urun_karsilastir(_df(), [1, 2, 99])
    assert r["eksik_urunler"] == [99] and [u["urun_id"] for u in r["urunler"]] == [1, 2]
