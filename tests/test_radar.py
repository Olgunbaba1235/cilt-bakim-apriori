from __future__ import annotations

import pandas as pd
import pytest

from dermaai.analytics.radar import radar

T1, T2, T3 = (pd.Timestamp(f"2026-11-{d}", tz="UTC") for d in (10, 17, 24))


def _s(uid, zaman, fiyat, marka="A", kat="Serum", kampanya=None, ad=None):
    return {"urun_id": uid, "zaman": zaman, "fiyat": fiyat, "marka": marka, "yaprak_kategori": kat, "ad": ad or f"Ürün {uid}",
            "kampanyalar": kampanya or []}


def test_tek_gozlemde_degisim_uydurulmaz():
    r = radar(pd.DataFrame([_s(1, T1, 100)]))
    assert r["yeterli"] is False and "iki gözlem" in r["mesaj"] and r["bildirimler"] == []
    assert radar(pd.DataFrame())["yeterli"] is False


def test_fiyat_yeni_kalkan_kampanya_ve_onem_sirasi():
    g = pd.DataFrame([
        _s(1, T1, 100), _s(1, T2, 70),                         # -%30 büyük düşüş
        _s(2, T1, 100), _s(2, T2, 103),                        # eşik altı → bildirim yok
        _s(3, T1, 100), _s(3, T2, 112),                        # +%12 artış
        _s(4, T1, 50, kampanya=["Sepette %10"]), _s(4, T2, 50),  # kampanya bitti
        _s(5, T1, 80), _s(5, T2, 80, kampanya=["2 al 1 öde"]),   # kampanya başladı
        _s(6, T2, 90, marka="Rakip"),                           # yeni ürün
        _s(7, T1, 60),                                         # kalktı
    ])
    r = radar(g, izlenen_markalar=["rakip"])
    tur = {(b["urun_id"], b["tur"]) for b in r["bildirimler"]}
    assert tur == {(1, "buyuk_fiyat_dususu"), (3, "fiyat_artisi"), (4, "kampanya_bitti"), (5, "kampanya_basladi"),
                   (6, "yeni_urun"), (7, "urun_kalkti")}
    assert r["bildirimler"][0]["urun_id"] == 1 and r["bildirimler"][0]["onem"] == 60 + 18   # 60 + 0.6*30
    yeni = [b for b in r["bildirimler"] if b["tur"] == "yeni_urun"][0]
    assert yeni["izlenen_marka"] and yeni["onem"] == 45 + 20
    assert r["ortak_urun"] == 5 and r["sayim"]["fiyat_artisi"] == 1


def test_gecici_olarak_kaybolup_donen_urun_yeni_sayilmaz():
    g = pd.DataFrame([_s(1, T1, 100), _s(2, T1, 50), _s(1, T2, 100), _s(2, T3, 50), _s(1, T3, 100)])
    r = radar(g)
    assert "yeni_urun" not in r["sayim"]          # 2 numara T1'de vardı


def test_konumlandirma_endeksi():
    satirlar = []
    for z in (T1, T2):
        satirlar += [_s(i, z, f) for i, f in enumerate([100, 100, 100], 1)]                       # marka A: medyan 100
        satirlar += [_s(10 + i, z, f, marka="B") for i, f in enumerate([200, 200, 200], 1)]       # marka B: medyan 200
    k = {x["marka"]: x for x in radar(pd.DataFrame(satirlar))["konumlandirma"]}
    assert k["B"]["fiyat_endeksi"] == pytest.approx(200 / 150 * 100, abs=0.1) and k["A"]["fiyat_endeksi"] < 100
