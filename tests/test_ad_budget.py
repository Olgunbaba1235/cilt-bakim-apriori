"""Reklam bütçesi dağılımı ve portföy: elle hesaplanmış değerler, stok sınırı, belirsizlik, dürüst reddetme."""
from __future__ import annotations

import pandas as pd
import pytest

from dermaai.analytics import ad_budget as ab, sku_actions as sa
from .test_sku_actions import BITIS, V, _satir


def _kayit(barkod, S0, R0, m, stok=None, birim_gelir=100.0, adet=50):
    return {"barkod": barkod, "urun_adi": barkod, "maliyet_var": True, "reklam_verisi": True, "reklam_harcama": S0, "net_gelir": R0,
            "reklam_oncesi_marj": m, "stok": stok, "birim_net_gelir": birim_gelir, "adet": adet, "roas": round(R0 / S0, 2)}


def test_marjinal_getiri_ve_optimum_elle_hesap():
    x = ab.uygun([_kayit("X", 1000, 5000, 0.30)])[0][0]
    # k = m·β·a·ROAS = 0,3·0,6·0,5·5 = 0,45 → marjinal = −0,55 ; optimum = 1000·0,45^2,5 ≈ 135,8
    assert ab.marjinal(1000, x) == pytest.approx(-0.55, abs=1e-9)
    assert ab._optimum(x, ab.BETA, ab.PAY) == pytest.approx(1000 * 0.45 ** 2.5, abs=0.01)
    y = ab.uygun([_kayit("Y", 1000, 12000, 0.40)])[0][0]
    assert ab.marjinal(1000, y) == pytest.approx(0.44, abs=1e-9) and ab._optimum(y, ab.BETA, ab.PAY) > 2000
    assert ab.marjinal(500, y) > ab.marjinal(1000, y) > ab.marjinal(2000, y)             # azalan getiri


def test_dagitim_ayni_butcede_katkiyi_artirir_ve_sinirlara_uyar():
    r = ab.optimize([_kayit("X", 1000, 5000, 0.30), _kayit("Y", 1000, 12000, 0.40)])
    o = {x["barkod"]: x for x in r["oneriler"]}
    assert r["yeterli"] and o["X"]["onerilen_harcama"] == 500 and o["Y"]["onerilen_harcama"] == pytest.approx(1500, abs=6)   # alt sınır 0,5×; kalan Y'ye
    assert o["X"]["eylem"] == "azalt" and o["Y"]["eylem"] == "artir" and r["onerilen_toplam"] == pytest.approx(2000, abs=6)
    # C(1500)−C(1000) = 0,4·0,5·12000·(1,5^0,6−1) − 500 ≈ 161,1 ; X: 0,3·0,5·5000·(0,5^0,6−1) + 500 ≈ 244,8 → ≈ 405,9
    assert r["fark_orta"] == pytest.approx(405.9, abs=3)
    assert o["X"]["yon_net"] is True and o["Y"]["yon_net"] is False                        # Y: ızgarada yön tutarsız → "belirsiz"
    assert o["Y"]["marjinal_getiri"] > 0 > o["X"]["marjinal_getiri"]


def test_butce_tamami_harcanmaz_marjinal_getiri_bitince():
    r = ab.optimize([_kayit("X", 1000, 5000, 0.30), _kayit("Y", 1000, 12000, 0.40)], butce=100000)
    assert r["onerilen_toplam"] <= 2500 + 1 and r["harcanmasi_onerilmeyen"] > 97000            # X 500 (alt), Y en çok 2×
    kucuk = ab.optimize([_kayit("X", 1000, 5000, 0.30), _kayit("Y", 1000, 12000, 0.40)], butce=300)
    assert kucuk["onerilen_toplam"] <= 300 + 1                                               # bütçe alt sınırlara yetmiyorsa alt sınırlar kalkar
    for s in r["senaryolar"]:
        assert s["harcanan"] <= s["butce"] + 1 and s["fark_min"] <= s["fark_orta"] <= s["fark_max"]
    assert [s["carpan"] for s in r["senaryolar"]][:2] == sorted([s["carpan"] for s in r["senaryolar"]])[:2]


def test_stok_kapasitesi_ve_stok_girilmedi_uyarisi():
    # birim gelir 100, stok 130: (130·100 − 0,5·12000)/6000 = 1,1667 → s_cap = 1000·1,1667^(1/0,6) ≈ 1293
    y = ab.uygun([_kayit("Y", 1000, 12000, 0.40, stok=130)])[0][0]
    assert ab.stok_siniri(y) == pytest.approx(1000 * (7000 / 6000) ** (1 / 0.6), abs=0.5)
    r = ab.optimize([_kayit("Y", 1000, 12000, 0.40, stok=130), _kayit("Z", 1000, 8000, 0.35)])
    o = {x["barkod"]: x for x in r["oneriler"]}
    assert o["Y"]["onerilen_harcama"] <= 1293.5 and "Stok kapasitesi" in o["Y"]["neden"] and o["Z"]["stok_girilmedi"] is True
    az = ab.uygun([_kayit("Y", 1000, 12000, 0.40, stok=50)])[0][0]                           # stok organik talebi bile karşılamıyor
    assert ab.stok_siniri(az) == 0.0


def test_zarar_eden_ve_yetersiz_veri():
    r = ab.optimize([_kayit("Z", 400, 900, -0.05), _kayit("Y", 1000, 12000, 0.40)])
    z = [x for x in r["oneriler"] if x["barkod"] == "Z"][0]
    assert z["eylem"] == "durdur" and z["onerilen_harcama"] == 0 and "zararı büyütür" in z["neden"]
    yok = ab.optimize([_kayit("A", 50, 500, 0.3), _kayit("B", 500, 5000, 0.3, adet=2)])      # harcama < 100 ve örneklem < 5
    assert yok["yeterli"] is False and {d["barkod"] for d in yok["disarida"]} == {"A", "B"}
    assert ab.optimize([{"barkod": "M", "maliyet_var": False}])["yeterli"] is False


def test_portfoy_ozeti():
    sat = [{"maliyet_var": True, "katki_kari": k, "katki_marji_yuzde": m, "ciro": c, "marj_degisimi_puan": d}
           for k, m, c, d in [(1000, 40, 2500, 0), (500, 30, 1600, 0), (100, 8, 1200, 0), (50, 20, 250, -8), (-200, -10, 2000, None)]]
    p = ab.portfoy(sat)
    assert p["yeterli"] and p["zarar_toplam"] == -200 and p["katki_toplam"] == 1450
    s = {x["sinif"]: x for x in p["siniflar"]}
    assert s["Yıldız (marj hedefte)"]["urun"] == 2 and s["Zarar ediyor"]["urun"] == 1 and s["Düzelt (düşük/düşen marj)"]["urun"] == 2
    assert p["kar_yogunlasmasi"]["urun"] == 2                                              # 1500/1650 ≥ %80 ilk 2 üründe
    assert ab.portfoy(sat[:2])["yeterli"] is False


def test_hesapla_icinde_reklam_durdur_ve_butce_aksiyonlari():
    s = [_satir(i, "Z", i % 25, 1, 90) for i in range(40)]                                    # fiyat 90 < maliyet 100 → reklam öncesi marj < 0
    s += [_satir(1000 + i, "Y", i % 25, 1, 240) for i in range(40)]
    s += [_satir(2000 + i, "X", i % 25, 1, 150) for i in range(40)]
    m = pd.DataFrame([{"barkod": "Z", "maliyet": 100}, {"barkod": "Y", "maliyet": 40, "stok": 1000}, {"barkod": "X", "maliyet": 100, "stok": 1000}])
    h = pd.DataFrame([{"barkod": b, "tur": "reklam", "bas": pd.Timestamp("2026-11-04", tz="UTC"), "bit": pd.Timestamp("2026-11-30", tz="UTC"), "harcama": v}
                      for b, v in (("Z", 300), ("Y", 400), ("X", 600))])
    r = sa.hesapla(pd.DataFrame(s), m, BITIS, 28, V, harcamalar=h)
    tur = {a["tur"] for a in r["aksiyonlar"]}
    assert "reklam_durdur" in tur and r["reklam_optimizasyonu"]["yeterli"] and r["portfoy"]["yeterli"]
    a = [x for x in r["aksiyonlar"] if x["tur"] == "reklam_durdur"][0]
    assert a["barkod"] == "Z" and a["etki_turu"] == "varsayimsal" and "reklam öncesi marj" in a["detay"] and a["haftalik_etki_tl"] > 0
    assert any("garantisi değildir" in x["belirsizlik"] for x in r["aksiyonlar"] if x["tur"] == "reklam_butcesi") or "reklam_butcesi" not in tur
    ozel = sa.hesapla(pd.DataFrame(s), m, BITIS, 28, V, harcamalar=h, butce=5000)
    assert ozel["reklam_optimizasyonu"]["butce"] == 5000
