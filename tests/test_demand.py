"""Talep tahmini ve stok tükenme günü: elle hesaplanmış değerler, yetersiz veride tahmin yok, SKU aksiyonuna entegrasyon."""
from __future__ import annotations

import pandas as pd
import pytest

from dermaai.analytics import demand, sku_actions as sa

BITIS = pd.Timestamp("2026-12-01", tz="UTC")


def test_haftalik_seri_ve_yetersiz_veri():
    gun = pd.Series(1.0, index=pd.date_range(end=BITIS, periods=49, freq="D"))
    assert demand.haftalik_seri(gun, BITIS) == [7.0] * 7
    assert demand.haftalik_seri(pd.Series(dtype=float), BITIS) == []
    assert demand.tahmin([10] * 5)["yeterli"] is False and "6 tam hafta" in demand.tahmin([10] * 5)["mesaj"]
    assert demand.tahmin([1] * 8)["yeterli"] is False                          # toplam 8 < 20 adet


def test_sabit_ve_egilimli_tahmin():
    sabit = demand.tahmin([10] * 6)
    assert sabit["yeterli"] and sabit["sigma"] == 0 and [h["orta"] for h in sabit["haftalar"]] == [10] * 4
    assert all(h["alt"] == h["orta"] == h["ust"] for h in sabit["haftalar"])    # gürültü yok → aralık dar
    # y = 10 + 2t: son uyum 20, eğim yarıya sönümlenir (1) → 21, 22, 23, 24
    egimli = demand.tahmin([10, 12, 14, 16, 18, 20])
    assert egimli["egilim_haftalik"] == 2 and [h["orta"] for h in egimli["haftalar"]] == [21, 22, 23, 24]
    gurultulu = demand.tahmin([10, 14, 8, 13, 9, 12])
    h1, h4 = gurultulu["haftalar"][0], gurultulu["haftalar"][3]
    assert h1["alt"] <= h1["orta"] <= h1["ust"] and (h4["ust"] - h4["alt"]) > (h1["ust"] - h1["alt"])   # ufuk uzadıkça belirsizlik artar
    assert demand.tahmin([0, 0, 0, 0, 0, 30])["haftalar"][0]["alt"] >= 0       # negatif talep yok


def test_tukenme_gunu():
    hf = [{"orta": 10, "alt": 5, "ust": 15}] * 4
    assert demand.tukenme_gunu(30, hf, "orta") == 21.0                          # 10+10+10 → 3 hafta
    assert demand.tukenme_gunu(30, hf, "ust") == 14.0                           # 15+15 → 2 hafta
    assert demand.tukenme_gunu(30, hf, "alt") == 42.0                           # 5×6 hafta (ufuktan sonra son hız sürer)
    assert demand.tukenme_gunu(0, hf, "orta") == 0.0
    assert demand.tukenme_gunu(10, [{"orta": 0, "alt": 0, "ust": 0}] * 4, "orta") is None   # satış yok → tükenmez


def _siparisler(haftalik):
    satir, no = [], 0
    for hafta, adet in enumerate(reversed(haftalik)):                           # en yeni hafta önce
        for k in range(adet):
            no += 1
            satir.append({"siparis_no": str(no), "barkod": "A", "urun_adi": "Krem", "durum": "delivered", "adet": 1, "satir_tutari": 100.0, "indirim": 0.0,
                          "siparis_tarihi": BITIS - pd.Timedelta(days=7 * hafta + k % 6 + 1) + pd.Timedelta(hours=12)})   # Türkiye gününün ortası (UTC 12:00 = 15:00)
    return pd.DataFrame(satir)


def test_sku_aksiyonu_tahmin_araligini_ve_egilimi_kullanir():
    v = {"komisyon": 0.1, "kargo": 0, "kdv": 0.2, "reklam": 0}
    m = pd.DataFrame([{"barkod": "A", "maliyet": 40, "stok": 40}])
    r = sa.hesapla(_siparisler([10, 12, 14, 16, 18, 20]), m, BITIS, 28, v)
    u = r["urunler"][0]
    tm = u["talep_tahmini"]
    assert tm["aralik"] == "80%" and tm["sonraki_4_hafta"] == [21, 22, 23, 24]
    assert tm["tukenme_gun"]["orta"] == pytest.approx(7 + 7 * 19 / 22, abs=0.1)       # 40-21=19 kalan; 2. hafta 22/hafta
    assert tm["tukenme_gun"]["erken"] <= tm["tukenme_gun"]["orta"] <= tm["tukenme_gun"]["gec"]
    s = [a for a in r["aksiyonlar"] if a["tur"] == "stok_riski"]
    assert s and "Tahmini tükenme" in s[0]["detay"] and u["stok_kapsama_gun"] == tm["tukenme_gun"]["orta"]
    az = sa.hesapla(_siparisler([10, 12, 14]), m, BITIS, 28, v)                  # 3 hafta: tahmin yok, sabit hıza düşer
    assert "talep_tahmini" not in az["urunler"][0]


def test_vektorel_haftalik_seri_tek_seri_fonksiyonuyla_ayni():
    satirlar = _siparisler([10, 12, 14, 16, 18, 20])
    satirlar.loc[::7, "durum"] = "returned"                                     # iadeler net adetten düşer
    satirlar.loc[3, "durum"] = "cancelled"                                     # iptal sayılmaz
    toplu = sa._haftalik_seriler(satirlar, BITIS)["A"]
    d = satirlar[~satirlar["durum"].isin(sa.DISLANAN)].copy()
    d["net"] = d["adet"].where(~d["durum"].isin(sa.IADE), 0)
    tek = demand.haftalik_seri(d.groupby(demand.yerel_gun(d["siparis_tarihi"]))["net"].sum(), BITIS)
    assert toplu == tek and len(toplu) == 6


def test_hafta_siniri_turkiye_gunune_gore():
    """23:30 UTC = 02:30 ertesi gün (Türkiye): sipariş Türkiye gününe yazılır; UTC'ye göre gruplamak onu önceki güne atardı."""
    assert demand.yerel_gun(pd.Timestamp("2026-11-30 23:30", tz="UTC")) == pd.Timestamp("2026-12-01")
    assert demand.yerel_gun(pd.Timestamp("2026-11-30 20:59", tz="UTC")) == pd.Timestamp("2026-11-30")
    assert demand.yerel_gun(pd.Timestamp("2026-12-01"), "yerel") == pd.Timestamp("2026-12-01")      # kullanıcı takvim tarihi kaymaz
    s = pd.Series(pd.to_datetime(["2026-11-30 23:30", "2026-12-01 10:00"], utc=True))
    assert demand.yerel_gun(s).tolist() == [pd.Timestamp("2026-12-01")] * 2
