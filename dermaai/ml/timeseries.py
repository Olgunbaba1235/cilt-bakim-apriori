"""Zaman serisi analizi: yeterli tarihsel tarama birikince fiyat endeksi ve eğilim.

En az `MIN_TARAMA` farklı terfi etmiş tarama yoksa analiz yapılmaz ve bu açıkça raporlanır.
Endeks, her iki taramada da bulunan ürünlerin fiyat oranlarının medyanıyla zincirlenir; böylece
ürün karışımındaki değişim fiyat değişimi gibi görünmez.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_TARAMA = 4


def fiyat_endeksi(gecmis: pd.DataFrame, grup: str = "bolge") -> dict:
    zamanlar = sorted(gecmis["zaman"].dropna().unique()) if not gecmis.empty else []
    if len(zamanlar) < MIN_TARAMA:
        return {"yeterli": False, "mevcut_tarama": len(zamanlar), "gerekli_tarama": MIN_TARAMA}
    d = gecmis.dropna(subset=["fiyat"])
    satirlar = []
    for g_ad, g in d.groupby(grup):
        endeks = 100.0
        satirlar.append({grup: g_ad, "zaman": zamanlar[0], "endeks": endeks, "eslesen_urun": g[g["zaman"] == zamanlar[0]]["urun_id"].nunique()})
        for once, simdi in zip(zamanlar, zamanlar[1:]):
            a = g[g["zaman"] == once].set_index("urun_id")["fiyat"]
            b = g[g["zaman"] == simdi].set_index("urun_id")["fiyat"]
            ortak = a.index.intersection(b.index)
            if len(ortak) >= 5:
                endeks *= float(np.median(b[ortak] / a[ortak]))
            satirlar.append({grup: g_ad, "zaman": simdi, "endeks": round(endeks, 2), "eslesen_urun": len(ortak)})
    e = pd.DataFrame(satirlar)
    egilim = []
    for g_ad, g in e.groupby(grup):
        gun = (pd.to_datetime(g["zaman"]) - pd.to_datetime(g["zaman"]).min()).dt.total_seconds() / 86400
        if gun.max() > 0:
            egim = np.polyfit(gun, g["endeks"], 1)[0]
            egilim.append({grup: g_ad, "gunluk_degisim_puan": round(float(egim), 3), "son_endeks": float(g["endeks"].iloc[-1])})
    return {"yeterli": True, "endeks": e, "egilim": pd.DataFrame(egilim), "tarama": len(zamanlar)}
