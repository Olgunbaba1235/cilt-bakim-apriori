"""İlgi göstergesi regresyonu: değerlendirme sayısıyla ilişkili ürün özellikleri.

Hedef: log(1 + değerlendirme sayısı). Bu bir SATIŞ tahmini değildir; Trendyol satış adedi yayımlamaz.
Veri sızıntısını önlemek için tüm ön işleme (ölçekleme, one-hot) bir sklearn Pipeline içinde,
yalnız eğitim katlarında fit edilir. Performans K-katlı çapraz doğrulamayla ölçülür ve basit bir
taban modelle (ortalama tahmini) karşılaştırılır.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.model_selection import KFold, cross_validate
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

SAYISAL = ["log_fiyat", "puan", "indirim_orani", "kampanya_sayisi"]
IKILI = ["resmi_satici", "kargo_bedava"]
KATEGORIK = ["bolge"]


def ozellik_tablosu(df: pd.DataFrame, favori_dahil: bool = False) -> tuple[pd.DataFrame, pd.Series, int]:
    gerekli = ["fiyat", "puan", "puan_sayisi", "indirim_orani"] + (["favori_sayisi"] if favori_dahil else [])
    d = df.dropna(subset=gerekli)
    d = d[(d["fiyat"] > 0) & (d["puan_sayisi"] > 0)]
    X = pd.DataFrame({
        "log_fiyat": np.log(d["fiyat"]),
        "puan": d["puan"],
        "indirim_orani": d["indirim_orani"],
        "kampanya_sayisi": d["kampanyalar"].map(len).astype(float),
        "resmi_satici": d["resmi_satici"].fillna(False).astype(float),
        "kargo_bedava": d["kargo_bedava"].fillna(False).astype(float),
        "bolge": d["bolge"].fillna("Diğer"),
    }, index=d.index)
    if favori_dahil:
        X["log_favori"] = np.log1p(d["favori_sayisi"])
    y = np.log1p(d["puan_sayisi"])
    return X, y, len(df) - len(d)


def _boru(model, sayisal: list[str]) -> Pipeline:
    on = ColumnTransformer([
        ("sayisal", StandardScaler(), sayisal + IKILI),
        ("kategorik", OneHotEncoder(handle_unknown="ignore", drop="first"), KATEGORIK),
    ])
    return Pipeline([("on_isleme", on), ("model", model)])


def degerlendir(df: pd.DataFrame, favori_dahil: bool = False, kat: int = 5, seed: int = 42) -> dict:
    X, y, disarida = ozellik_tablosu(df, favori_dahil)
    if len(X) < kat * 10:
        return {"yeterli": False, "n": len(X), "disarida": disarida}
    sayisal = SAYISAL + (["log_favori"] if favori_dahil else [])
    cv = KFold(n_splits=kat, shuffle=True, random_state=seed)
    olcutler = {"r2": "r2", "mae": "neg_mean_absolute_error", "rmse": "neg_root_mean_squared_error"}
    modeller = {
        "Taban (ortalama)": _boru(DummyRegressor(), sayisal),
        "Ridge regresyon": _boru(Ridge(alpha=1.0), sayisal),
        "Random Forest": _boru(RandomForestRegressor(n_estimators=300, min_samples_leaf=5, random_state=seed, n_jobs=-1), sayisal),
    }
    performans = []
    for ad, boru in modeller.items():
        r = cross_validate(boru, X, y, cv=cv, scoring=olcutler)
        performans.append({
            "model": ad,
            "r2_ort": float(np.mean(r["test_r2"])), "r2_std": float(np.std(r["test_r2"])),
            "mae_ort": float(-np.mean(r["test_mae"])), "rmse_ort": float(-np.mean(r["test_rmse"])),
        })
    ridge = modeller["Ridge regresyon"].fit(X, y)
    adlar = ridge.named_steps["on_isleme"].get_feature_names_out()
    katsayi = (pd.DataFrame({"degisken": [a.split("__", 1)[1] for a in adlar], "standart_etki": ridge.named_steps["model"].coef_})
               .sort_values("standart_etki", key=np.abs, ascending=False).reset_index(drop=True))
    return {"yeterli": True, "n": len(X), "disarida": disarida, "kat": kat, "hedef": "log(1 + değerlendirme sayısı)",
            "performans": pd.DataFrame(performans), "katsayilar": katsayi, "favori_dahil": favori_dahil}
