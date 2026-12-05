"""K-Means ürün segmentasyonu (Pipeline + siluet skoru)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

OZELLIKLER = ["fiyat", "puan", "puan_sayisi"]


def _hazirla(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    d = df.dropna(subset=OZELLIKLER)
    d = d[d["fiyat"] > 0]
    return d, len(df) - len(d)


def _boru(k: int, seed: int) -> Pipeline:
    log = FunctionTransformer(lambda X: np.column_stack([np.log(X[:, 0]), X[:, 1], np.log1p(X[:, 2])]))
    return Pipeline([("log", log), ("olcek", StandardScaler()), ("kmeans", KMeans(n_clusters=k, n_init=10, random_state=seed))])


def k_secimi(df: pd.DataFrame, k_araligi=range(2, 9), seed: int = 42) -> pd.DataFrame:
    d, _ = _hazirla(df)
    X = d[OZELLIKLER].to_numpy(float)
    satirlar = []
    for k in k_araligi:
        if len(d) <= k * 5:
            break
        boru = _boru(k, seed).fit(X)
        Z = boru[:-1].transform(X)
        satirlar.append({"k": k, "siluet": float(silhouette_score(Z, boru[-1].labels_)), "atalet": float(boru[-1].inertia_)})
    return pd.DataFrame(satirlar)


def segmentle(df: pd.DataFrame, k: int | None = None, seed: int = 42) -> tuple[pd.DataFrame, dict]:
    d, disarida = _hazirla(df)
    secim = k_secimi(df, seed=seed)
    if secim.empty:
        return d.assign(segment=pd.Series(dtype=str)), {"yeterli": False, "n": len(d), "disarida": disarida}
    k = k or int(secim.loc[secim["siluet"].idxmax(), "k"])
    X = d[OZELLIKLER].to_numpy(float)
    boru = _boru(k, seed).fit(X)
    d = d.assign(kume=boru[-1].labels_)
    o = d.groupby("kume").agg(fiyat=("fiyat", "median"), ilgi=("puan_sayisi", "median"), puan=("puan", "mean"))
    f_med, i_med = d["fiyat"].median(), d["puan_sayisi"].median()
    adlar, sayac = {}, {}
    for kume in o.sort_values("ilgi", ascending=False).index:
        r = o.loc[kume]
        ad = f"{'Premium' if r['fiyat'] > f_med else 'Uygun fiyatlı'} · {'yüksek ilgi' if r['ilgi'] > i_med else 'düşük ilgi'}"
        if r["puan"] < 4.0:
            ad += " · düşük puan"
        sayac[ad] = sayac.get(ad, 0) + 1
        adlar[kume] = ad if sayac[ad] == 1 else f"{ad} ({sayac[ad]})"
    d["segment"] = d["kume"].map(adlar)
    meta = {"yeterli": True, "k": k, "n": len(d), "disarida": disarida,
            "siluet": float(secim.set_index("k").loc[k, "siluet"]), "k_secimi": secim}
    return d, meta
