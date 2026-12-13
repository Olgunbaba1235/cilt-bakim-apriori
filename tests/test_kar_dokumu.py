"""Gelir-gider dökümü, kâr köprüsü ve genel gider dağıtımı: elle (bağımsız) hesaplanmış değerlerle."""
from __future__ import annotations

import datetime as dt

import pandas as pd
import pytest

from dermaai.analytics import sku_actions as sa
from .test_sku_actions import BITIS, V, _satir

C = [{"barkod": "A", "maliyet": 20, "komisyon": 0.10, "kargo": 5}]


def _hesapla(satirlar, maliyetler=C, harcamalar=None):
    return sa.hesapla(pd.DataFrame(satirlar), pd.DataFrame(maliyetler), BITIS, 28, V, harcamalar=harcamalar)["kar_dokumu"]


def _reklam(tl, barkod="A"):
    g = BITIS.date()
    return pd.DataFrame([{"barkod": barkod, "tur": "reklam", "bas": g - dt.timedelta(days=10), "bit": g - dt.timedelta(days=3), "harcama": tl}])


def _donem(adet, iade, gun, no0, barkod="A", fiyat=120):
    return ([_satir(no0 + i, barkod, gun, 1, fiyat) for i in range(adet - iade)]
            + [_satir(no0 + 500 + i, barkod, gun, 1, fiyat, durum="returned") for i in range(iade)])


def test_dokum_ve_kopru_elle_hesap():
    # Şimdiki dönem: 10 sipariş (2 iade), 120 TL KDV dahil, reklam 100 TL.
    # brüt 1000, iade düşümü 200, net 800, komisyon 1000*.1*.8=80, maliyet 20*10*.8=160, kargo 5*10*1.2=60, reklam 100 → katkı 400
    # Önceki dönem: 10 sipariş, iade yok, reklam yok: net 1000, komisyon 100, maliyet 200, kargo 50 → katkı 650
    d = _hesapla(_donem(10, 2, 3, 0) + _donem(10, 0, 40, 1000), harcamalar=_reklam(100))
    t = d["donem"]
    assert (t["ciro_kdv_dahil"], t["kdv"], t["ciro_kdv_haric"], t["iade_dusumu"], t["net_ciro"]) == (1200, 200, 1000, 200, 800)
    assert (t["komisyon"], t["urun_maliyeti"], t["kargo"], t["reklam"], t["kampanya"], t["katki_kari"]) == (80, 160, 60, 100, 0, 400)
    assert t["net_ciro"] - sum(t[k] for k in sa.KALEMLER) == t["katki_kari"]                     # kimlik: gelir − giderler = katkı
    assert d["onceki"]["katki_kari"] == 650
    k = d["kopru"]
    assert k["katki_degisimi_tl"] == -250 and k["net_ciro_degisimi_tl"] == -200
    etki = {x["kalem"]: x["etki_tl"] for x in k["kalemler"]}
    assert etki == {"net_ciro": -200, "komisyon": 20, "urun_maliyeti": 40, "kargo": -10, "reklam": -100, "kampanya": 0, "diger": 0}
    assert sum(etki.values()) == k["katki_degisimi_tl"]                                           # kalem ayrıştırması tam toplamlı
    h = k["hacim_birim"]
    assert h["hacim_etkisi_tl"] == 0 and h["birim_katki_etkisi_tl"] == -250 and h["yeni_urun_tl"] == 0
    assert h["hacim_etkisi_tl"] + h["birim_katki_etkisi_tl"] + h["yeni_urun_tl"] + h["birakilan_urun_tl"] == k["katki_degisimi_tl"]


def test_satis_artarken_kar_dusuyor_ve_en_cok_artan_gider():
    # Şimdi 12 sipariş, reklam 300: brüt 1200, komisyon 120, maliyet 240, kargo 60, reklam 300 → 480. Önce 10 sipariş, reklamsız: 650.
    d = _hesapla(_donem(12, 0, 3, 0) + _donem(10, 0, 40, 1000), harcamalar=_reklam(300))
    assert d["donem"]["katki_kari"] == 480 and d["onceki"]["katki_kari"] == 650
    assert d["kopru"]["net_ciro_degisimi_yuzde"] == 20.0
    kd = d["kar_dusuyor"]
    assert kd["en_cok_artan_kalem"]["kalem"] == "Reklam" and kd["en_cok_artan_kalem"]["oran_sonra"] == 25.0 and "nedensel" in kd["not"]
    # hacim + birim ayrıştırması tam toplamlı: hacim (12−10)*65 = 130; birim (40−65)*12 = −300 → −170 = 480 − 650
    h = d["kopru"]["hacim_birim"]
    assert h["hacim_etkisi_tl"] == 130 and h["birim_katki_etkisi_tl"] == -300


def test_maliyetsiz_urun_dokume_girmez_ve_kar_olarak_sayilmaz():
    s = _donem(10, 0, 3, 0) + _donem(5, 0, 3, 2000, barkod="B")
    d = _hesapla(s)
    assert d["maliyetsiz_ciro_kdv_dahil"] == 600 and d["donem"]["ciro_kdv_dahil"] == 1200 and [u["barkod"] for u in d["urunler"]] == ["A"]
    assert "kopru" not in d and d["onceki"] is None and "karşılaştırma yapılamaz" in d["kopru_mesaji"]
    yok = _hesapla(_donem(5, 0, 3, 0, barkod="B"))
    assert yok["yeterli"] is False and yok["maliyetsiz_ciro"] == 600


def test_genel_gider_dagitimi_dogrudan_maliyetten_ayri():
    c = C + [{"barkod": "B", "maliyet": 40, "komisyon": 0.10, "kargo": 5}]
    d = _hesapla(_donem(10, 0, 3, 0) + _donem(5, 0, 3, 2000, barkod="B"), c)
    kat = {u["barkod"]: u["katki_kari"] for u in d["urunler"]}
    a = sa.genel_gider_dagit(d, 300, "ciro")                    # net ciro: A 1000, B 500 → 200 / 100
    pay = {u["barkod"]: u["genel_gider_payi"] for u in a["urunler"]}
    assert pay == {"A": 200, "B": 100} and a["genel_gider"]["tam_maliyetli_kar"] == d["donem"]["katki_kari"] - 300
    assert {u["barkod"]: u["katki_kari"] for u in a["urunler"]} == kat and a["donem"]["katki_kari"] == d["donem"]["katki_kari"]   # katkı kârı değişmez
    assert all(u["tam_maliyetli_kar"] == round(u["katki_kari"] - u["genel_gider_payi"], 2) for u in a["urunler"])
    e = sa.genel_gider_dagit(d, 100.01, "esit")                  # kuruş farkı: toplam tam tutar
    assert sum(u["genel_gider_payi"] for u in e["urunler"]) == pytest.approx(100.01, abs=1e-9)
    assert "varsayım" in a["genel_gider"]["uyari"]
    for kotu in ((-1, "ciro"), (float("nan"), "ciro"), (10, "rastgele"), (2e9, "adet")):
        with pytest.raises(ValueError):
            sa.genel_gider_dagit(d, *kotu)
