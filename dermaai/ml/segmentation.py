"""K-Means ürün segmentasyonu (Pipeline + siluet skoru)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import davies_bouldin_score, silhouette_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

OZELLIKLER = ["fiyat", "puan", "puan_sayisi"]


def _ozellikler(df: pd.DataFrame) -> list[str]:
    """ratingCount kaynakta HİÇ yoksa (sütun boş) ilgi boyutu kullanılmaz; reviewCount ile ikame edilmez."""
    return OZELLIKLER if ("puan_sayisi" in df and df["puan_sayisi"].notna().any()) else ["fiyat", "puan"]


def _hazirla(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    oz = _ozellikler(df)
    d = df.dropna(subset=oz)
    d = d[np.isfinite(d[oz]).all(axis=1) & (d["fiyat"] > 0) & d["puan"].between(0, 5)]
    if "puan_sayisi" in oz:
        d = d[d["puan_sayisi"] >= 0]
    return d, len(df) - len(d)


def _boru(k: int, seed: int, ilgi: bool = True) -> Pipeline:
    if ilgi:
        log = FunctionTransformer(lambda X: np.column_stack([np.log(X[:, 0]), X[:, 1], np.log1p(X[:, 2])]))
    else:
        log = FunctionTransformer(lambda X: np.column_stack([np.log(X[:, 0]), X[:, 1]]))
    return Pipeline([("log", log), ("olcek", StandardScaler()), ("kmeans", KMeans(n_clusters=k, n_init=10, random_state=seed))])


def k_secimi(df: pd.DataFrame, k_araligi=range(2, 9), seed: int = 42) -> pd.DataFrame:
    d, _ = _hazirla(df)
    oz = _ozellikler(df)
    X = d[oz].to_numpy(float)
    benzersiz = len(d[oz].drop_duplicates())
    satirlar = []
    for k in k_araligi:
        if len(d) <= k * 5:
            break
        if k > benzersiz:
            continue
        boru = _boru(k, seed, "puan_sayisi" in oz).fit(X)
        etiketler = boru[-1].labels_
        kucuk = int(np.bincount(etiketler, minlength=k).min())
        if kucuk < 5:
            continue
        Z = boru[:-1].transform(X)
        ornek = min(len(Z), 1000)
        try:
            siluet = silhouette_score(Z, etiketler, sample_size=ornek, random_state=seed)
        except ValueError:
            continue
        satirlar.append({"k": k, "siluet": float(siluet), "atalet": float(boru[-1].inertia_),
                         "davies_bouldin": float(davies_bouldin_score(Z, etiketler)),
                         "en_kucuk_kume": kucuk, "siluet_ornek": ornek})
    return pd.DataFrame(satirlar)


def segmentle(df: pd.DataFrame, k: int | None = None, seed: int = 42) -> tuple[pd.DataFrame, dict]:
    d, disarida = _hazirla(df)
    secim = k_secimi(df, seed=seed)
    if secim.empty or (k is not None and k not in set(secim["k"])):
        return d.iloc[0:0].assign(segment=pd.Series(dtype=str)), {
            "yeterli": False, "n": len(d), "disarida": disarida,
            "gerekce": "Her bölümde en az beş ürün içeren uygun bir küme düzeni bulunamadı."}
    k = k or int(secim.loc[secim["siluet"].idxmax(), "k"])
    oz = _ozellikler(df)
    ilgi_var = "puan_sayisi" in oz
    X = d[oz].to_numpy(float)
    boru = _boru(k, seed, ilgi_var).fit(X)
    d = d.assign(kume=boru[-1].labels_)
    o = d.groupby("kume").agg(fiyat=("fiyat", "median"), puan=("puan", "mean"), **({"ilgi": ("puan_sayisi", "median")} if ilgi_var else {}))
    f_med = d["fiyat"].median()
    i_med = d["puan_sayisi"].median() if ilgi_var else None
    adlar, sayac = {}, {}
    for kume in o.sort_values("ilgi" if ilgi_var else "fiyat", ascending=False).index:
        r = o.loc[kume]
        ad = "Premium" if r["fiyat"] > f_med else "Uygun fiyatlı"
        if ilgi_var:
            ad += " · yüksek ilgi" if r["ilgi"] > i_med else " · düşük ilgi"
        if r["puan"] < 4.0:
            ad += " · düşük puan"
        sayac[ad] = sayac.get(ad, 0) + 1
        adlar[kume] = ad if sayac[ad] == 1 else f"{ad} ({sayac[ad]})"
    d["segment"] = d["kume"].map(adlar)
    kalite = secim.set_index("k").loc[k].to_dict()
    meta = {"yeterli": True, "k": k, "n": len(d), "disarida": disarida, **kalite, "k_secimi": secim,
            "ayrisma": "zayıf" if kalite["siluet"] < 0.25 else "yorumlanabilir", "ozellikler": oz,
            "not": None if ilgi_var else "ratingCount kaynakta yok: segmentler yalnız fiyat ve puanla kuruldu (ilgi boyutu yok)."}
    return d, meta
