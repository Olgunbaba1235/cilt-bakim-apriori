"""Anomali tespiti.

1) Fiyat anomalisi (tek tarama): Ürünün birim fiyatı (yoksa fiyatı) kendi yaprak kategorisinin
   medyanından robust z-skoruna (MAD) göre çok uzaksa işaretlenir. Açıklanabilir olduğu için birincil yöntem.
2) Çok değişkenli anomali: IsolationForest (Pipeline içinde ölçekleme) fiyat, puan, ilgi ve indirim
   birlikte değerlendirilir. Yardımcı sinyaldir.
3) Değişim anomalisi (iki tarama): fiyat değişimi tüm değişimlerin dağılımına göre aşırıysa işaretlenir.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


def _robust_z(s: pd.Series) -> pd.Series:
    med = s.median()
    mad = (s - med).abs().median()
    if not mad or np.isnan(mad):
        return pd.Series(np.nan, index=s.index)
    return 0.6745 * (s - med) / mad


def fiyat_anomalileri(df: pd.DataFrame, esik: float = 3.5, min_grup: int = 8) -> pd.DataFrame:
    d = df.dropna(subset=["fiyat"]).copy()
    birimli = d["birim"].isin(["ml", "g"]) & (d["birim_fiyat_100"] > 0)
    d["olcu"] = d["birim_fiyat_100"].where(birimli, d["fiyat"])
    d["olcu_turu"] = np.where(birimli, "100 " + d["birim"].fillna("") + " fiyatı", "paket fiyatı")
    d = d[np.isfinite(d["olcu"]) & (d["olcu"] > 0)].copy()
    d["z"] = np.nan
    for (_, _tur), g in d.groupby(["yaprak_kategori", "olcu_turu"]):
        if len(g) >= min_grup:
            d.loc[g.index, "z"] = _robust_z(np.log(g["olcu"]))
            d.loc[g.index, "emsal_urun"] = len(g) - 1
            d.loc[g.index, "grup_medyan"] = g["olcu"].median()
    d = d[d["z"].abs() >= esik]
    d["yon"] = np.where(d["z"] > 0, "kategoriye göre çok pahalı", "kategoriye göre çok ucuz")
    return d.sort_values("z", key=np.abs, ascending=False)


def cok_degiskenli(df: pd.DataFrame, oran: float = 0.03, seed: int = 42) -> pd.DataFrame:
    ilgi = "puan_sayisi" in df and df["puan_sayisi"].notna().any()          # ratingCount kaynakta hiç yoksa bu boyut kullanılmaz (reviewCount ile ikame yok)
    d = df.dropna(subset=["fiyat", "puan", "indirim_orani"] + (["puan_sayisi"] if ilgi else []))
    d = d[d["fiyat"] > 0]
    if len(d) < 50:
        return d.iloc[0:0]
    X = np.column_stack([np.log(d["fiyat"]), d["puan"], d["indirim_orani"]] + ([np.log1p(d["puan_sayisi"])] if ilgi else []))
    boru = Pipeline([("olcek", StandardScaler()), ("if", IsolationForest(contamination=oran, random_state=seed))]).fit(X)
    skor = -boru.decision_function(X)
    return d.assign(anomali_skoru=skor)[boru.predict(X) == -1].sort_values("anomali_skoru", ascending=False)


def degisim_anomalileri(degisimler: pd.DataFrame, esik: float = 3.5) -> pd.DataFrame:
    d = degisimler[np.isfinite(degisimler["fiyat_degisim_yuzde"])].copy()
    if len(d) < 20:
        return d.iloc[0:0]
    d["z"] = _robust_z(d["fiyat_degisim_yuzde"])
    d["grup_medyan"] = d["fiyat_degisim_yuzde"].median()
    d["emsal_urun"] = len(d) - 1
    d["sapma_puan"] = (d["fiyat_degisim_yuzde"] - d["grup_medyan"]).abs()
    if d["z"].isna().all():
        return d[d["sapma_puan"] >= 10].assign(yontem="Medyan farkı ≥ 10 puan").sort_values("sapma_puan", ascending=False)
    return d[d["z"].abs() >= esik].assign(yontem="Medyan mutlak sapma").sort_values("z", key=np.abs, ascending=False)
