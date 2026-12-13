"""Reklam kalibrasyonu: bilinen gerçek etkili sentetik veri, reddetme koşulları, zaman sıralı doğrulama, optimizasyona bağlanma."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from dermaai.analytics import ad_budget as ab, ad_calibration as kal, sku_actions as sa
from .test_sku_actions import BITIS, V


def _seri(n=20, mu=3.0, taban=2000.0, gurultu=80.0, tohum=7, harcama=None):
    r = np.random.default_rng(tohum)
    s = harcama if harcama is not None else r.uniform(200, 1200, n)
    y = taban + mu * np.asarray(s) + 4.0 * np.arange(len(s)) + r.normal(0, gurultu, len(s))
    return pd.DataFrame({"hafta": range(len(s) - 1, -1, -1), "harcama": s, "gelir": y})


def test_t_kritik_bilinen_degerler():
    assert kal._t_kritik(10) == pytest.approx(2.228, abs=0.02) and kal._t_kritik(30) == pytest.approx(2.042, abs=0.01) and kal._t_kritik(200) == pytest.approx(1.972, abs=0.01)


def test_bilinen_etkiyi_bulur_ve_gecerli_dogrulama_yapar():
    r = kal.kalibre_et(_seri(mu=3.0))
    assert r["durum"] == "kalibre" and r["mu_aralik"][0] < 3.0 < r["mu_aralik"][1] and r["mu"] == pytest.approx(3.0, abs=0.35)
    d = r["dogrulama"]
    assert d["mae_model"] < d["mae_naif"] and d["iyilesme"] >= kal.MIN_IYILESME and d["adim"] >= 3 and len(d["satirlar"]) >= 3
    assert {"hafta", "gerceklesen", "tahmin", "naif"} <= set(d["satirlar"][0])          # tahmin ↔ gerçekleşen karşılaştırması
    assert r["beta_kaynak"] == "varsayim" or r["beta"] in kal.BETA_ADAYLARI


def test_yetersiz_veride_kalibre_edilmis_gibi_gostermez():
    assert kal.kalibre_et(_seri(n=8))["durum"] == "varsayim" and "En az 10" in kal.kalibre_et(_seri(n=8))["neden"]
    sabit = kal.kalibre_et(_seri(harcama=np.full(16, 500.0) + np.arange(16) * 0.5))
    assert sabit["durum"] == "varsayim" and "sabit" in sabit["neden"]
    gurultu = kal.kalibre_et(_seri(mu=0.0, gurultu=400.0, tohum=3))                      # reklamın etkisi yok
    assert gurultu["durum"] == "varsayim"
    assert kal.kalibre_et(_seri(mu=3.0, gurultu=12000.0, tohum=5))["durum"] == "varsayim"   # gürültü etkiyi bastırıyor


def test_aykiri_hafta_temizlenir_cok_aykiri_reddedilir():
    s = _seri(n=20, mu=3.0)
    s.loc[5, "gelir"] += 20000                                                          # tek aykırı hafta
    r = kal.kalibre_et(s)
    assert r["aykiri"] == 1 and r["durum"] == "kalibre" and r["mu"] == pytest.approx(3.0, abs=0.5)
    cok = _seri(n=12, mu=3.0)
    cok.loc[[1, 4, 7, 10], "gelir"] += [30000, -2500, 40000, 25000]                     # > %20 aykırı
    assert kal.kalibre_et(cok)["durum"] == "varsayim"


def _siparis_ve_harcama(haftalik_harcama):
    """Her 50 TL reklam +1 sipariş (120 TL KDV dahil = 100 TL net) ⇒ gerçek μ = 2,0 TL net gelir / TL."""
    satir, no = [], 0
    n = len(haftalik_harcama)
    for k, s in enumerate(haftalik_harcama):                                           # k=0 en eski hafta
        yeni_hafta = n - 1 - k
        for j in range(10 + round(s / 50)):
            no += 1
            satir.append({"siparis_no": str(no), "barkod": "A", "urun_adi": "Krem", "durum": "delivered", "adet": 1, "satir_tutari": 120.0, "indirim": 0.0,
                          "siparis_tarihi": BITIS - pd.Timedelta(days=7 * yeni_hafta + j % 6, hours=1)})
    harcama = [{"barkod": "A", "tur": "reklam", "bas": (BITIS - pd.Timedelta(days=7 * (n - 1 - k) + 6)).normalize(),
                "bit": (BITIS - pd.Timedelta(days=7 * (n - 1 - k))).normalize(), "harcama": float(s)} for k, s in enumerate(haftalik_harcama)]
    return pd.DataFrame(satir), pd.DataFrame(harcama)


def test_haftalik_seriler_elle_hesap():
    sip, har = _siparis_ve_harcama([200, 600, 300, 800, 250, 700, 400, 900, 350, 650, 450, 850])
    seri = kal.haftalik_seriler(sip, har, BITIS)["A"]
    assert len(seri) == 12 and list(seri["harcama"][:2].round(1)) == [200.0, 600.0]      # en eski önce
    # hafta 0 (en eski): 200 TL → 10+4 = 14 sipariş × 100 TL net
    assert seri.loc[0, "gelir"] == pytest.approx(14 * 100, abs=0.01) and seri.loc[1, "gelir"] == pytest.approx((10 + 12) * 100, abs=0.01)
    assert kal.haftalik_seriler(sip, pd.DataFrame(), BITIS) == {}


def test_kalibre_sku_optimizasyonda_kalibre_kaynakla_kullanilir_ve_belirsizlik_gosterir():
    sip, har = _siparis_ve_harcama([200, 600, 300, 800, 250, 700, 400, 900, 350, 650, 450, 850])
    m = pd.DataFrame([{"barkod": "A", "maliyet": 20, "stok": 5000}])
    r = sa.hesapla(sip, m, BITIS, 28, V, harcamalar=har)
    opt = r["reklam_optimizasyonu"]
    assert opt["yeterli"] and opt["kalibrasyon_ozeti"]["kalibre"] == 1
    o = opt["oneriler"][0]
    assert o["kaynak"] == "kalibre" and o["kalibrasyon"]["mu"] == pytest.approx(2.0, abs=0.15) and o["kalibrasyon"]["mu_aralik"][0] > 0
    # kalibre μ marjinal getiriyi sabitler: mevcut harcamada marjinal = m·μ − 1 (m = reklam öncesi marj)
    sku = ab.uygun([{**r["urunler"][0]}], {"A": o["kalibrasyon"]})[0][0]
    assert ab.marjinal(sku["S0"], sku) == pytest.approx(sku["m"] * o["kalibrasyon"]["mu"] - 1, abs=0.02)
    # kalibrasyonsuz (harcama geçmişi kısa) aynı SKU varsayım olarak etiketlenir
    kisa = har.iloc[-4:]
    r2 = sa.hesapla(sip, m, BITIS, 28, V, harcamalar=kisa)
    assert r2["reklam_optimizasyonu"]["oneriler"][0]["kaynak"] == "varsayim" and "varsayımlı" in r2["reklam_optimizasyonu"]["kalibrasyon_ozeti"]["not"]


def test_kalibrasyon_ham_a_birden_buyukse_kirpilir_ve_isaretlenir():
    # μ=10 TL gelir/TL ama SKU toplam geliri harcamanın yalnız 3 katı → a > 1 imkânsız; kırpılır
    sku_satir = {"barkod": "B", "urun_adi": "B", "maliyet_var": True, "reklam_verisi": True, "reklam_harcama": 1000.0, "net_gelir": 3000.0, "reklam_oncesi_marj": 0.4,
                 "stok": None, "birim_net_gelir": 100.0, "adet": 40, "roas": 3.0}
    k = {"B": {"durum": "kalibre", "mu": 10.0, "mu_aralik": [6.0, 14.0], "beta": None}}
    s = ab.uygun([sku_satir], k)[0][0]
    assert s["kirpildi"] is True and all(a <= 1.0 for _, a in s["izgara"]) and len(s["izgara"]) == 9
    assert ab.optimize([sku_satir], kalibrasyon=k)["oneriler"][0]["reklam_payi_kirpildi"] is True


def test_etkisiz_serilerde_yanlis_kalibrasyon_orani_dusuk():
    yanlis = 0
    for tohum in range(150):
        r = np.random.default_rng(tohum)
        s = r.uniform(200, 1200, 20)
        y = 2000 + r.normal(0, 400, 20) + 4 * np.arange(20)                              # reklamın gerçek etkisi YOK
        yanlis += kal.kalibre_et(pd.DataFrame({"harcama": s, "gelir": y}))["durum"] == "kalibre"
    assert yanlis <= 5                                                                  # beklenen < %3,3
