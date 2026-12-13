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
from sklearn.model_selection import GroupKFold, cross_validate
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

SAYISAL = ["log_fiyat", "puan", "indirim_orani", "kampanya_sayisi"]
IKILI = ["resmi_satici", "kargo_bedava"]
KATEGORIK = ["bolge"]


def ozellik_tablosu(df: pd.DataFrame, favori_dahil: bool = False) -> tuple[pd.DataFrame, pd.Series, int]:
    gerekli = ["fiyat", "puan", "puan_sayisi", "indirim_orani"] + (["favori_sayisi"] if favori_dahil else [])
    d = df.dropna(subset=gerekli)
    d = d[np.isfinite(d[gerekli]).all(axis=1) & (d["fiyat"] > 0) & (d["puan_sayisi"] > 0) & d["puan"].between(0, 5)]
    if favori_dahil:
        d = d[d["favori_sayisi"] >= 0]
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
    df = df.reset_index(drop=True)
    if "puan_sayisi" not in df or not df["puan_sayisi"].notna().any():
        return {"yeterli": False, "n": 0, "disarida": len(df), "kat": kat, "hedef": "log(1 + değerlendirme sayısı)", "favori_dahil": favori_dahil,
                "gerekce": "Değerlendirme sayısı (ratingCount) bu kaynakta yok; hedef değişken tanımsız. Yorum sayısı (reviewCount) onun yerine kullanılmaz."}
    X, y, disarida = ozellik_tablosu(df, favori_dahil)
    kimlik = df.reindex(columns=["grup_id", "urun_id"]).loc[X.index].astype("string")
    gruplar = ("aile:" + kimlik["grup_id"]).fillna("ürün:" + kimlik["urun_id"]).fillna("satır:" + X.index.to_series().astype(str))
    meta = {"n": len(X), "disarida": disarida, "kat": kat, "grup_sayisi": int(gruplar.nunique()),
            "hedef": "log(1 + değerlendirme sayısı)", "dogrulama": "Ürün ailesine göre gruplu çapraz doğrulama",
            "favori_dahil": favori_dahil}
    if len(X) < kat * 10:
        return {"yeterli": False, **meta, "gerekce": f"Değerlendirme için en az {kat * 10} uygun ürün gerekir."}
    if meta["grup_sayisi"] < kat or y.nunique() < 2:
        return {"yeterli": False, **meta, "gerekce": "Bağımsız ürün grubu veya değerlendirme çeşitliliği yetersiz."}
    cv = list(GroupKFold(n_splits=kat).split(X, y, gruplar))
    if min(len(test) for _, test in cv) < 10:
        return {"yeterli": False, **meta, "gerekce": "Ürün grupları dengeli doğrulama için yetersiz."}
    sayisal = SAYISAL + (["log_favori"] if favori_dahil else [])
    olcutler = {"r2": "r2", "mae": "neg_mean_absolute_error", "rmse": "neg_root_mean_squared_error"}
    modeller = {
        "Taban (ortalama)": _boru(DummyRegressor(), sayisal),
        "Ridge regresyon": _boru(Ridge(alpha=1.0), sayisal),
        "Random Forest": _boru(RandomForestRegressor(n_estimators=300, min_samples_leaf=5, random_state=seed, n_jobs=1), sayisal),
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
    sayisal_x = X[[c for c in sayisal + IKILI if X[c].nunique() > 1]]
    kor = (sayisal_x.corrwith(y, method="spearman").dropna().rename("korelasyon").rename_axis("degisken").reset_index()
           .sort_values("korelasyon", key=np.abs, ascending=False).reset_index(drop=True))
    # Eski Streamlit'teki tam korelasyon matrisi: modele giren sayısal değişkenler + hedef (Spearman; ilişki gösterir, nedensellik kanıtlamaz)
    matris = pd.concat([sayisal_x, y.rename("log(değerlendirme)")], axis=1).corr(method="spearman").round(3)
    uzun = matris.rename_axis("satir").reset_index().melt(id_vars="satir", var_name="sutun", value_name="deger")
    return {"yeterli": True, **meta, "performans": pd.DataFrame(performans), "katsayilar": katsayi, "korelasyon": kor, "korelasyon_matrisi": uzun}


# ------------------------------------------------------------------ alternatif: hedonik fiyat modeli (ratingCount GEREKTİRMEZ)
def hedonik_fiyat(df: pd.DataFrame, kat: int = 5, seed: int = 42) -> dict:
    """Fiyat yapısı (hedonik fiyatlama): log(fiyat) ~ kategori + marka + bölge + puan + ambalaj miktarı.

    `degerlendir` fonksiyonunun YERİNE geçmez ve onun hedefini değiştirmez; ratingCount yokken de geçerli, ayrı bir sorudur: "gözlenen fiyatın ne kadarı
    kategori/marka/miktar/puanla açıklanıyor?". Veri sızıntısı olmaması için indirim oranı ve liste fiyatı (fiyattan türetilir) kullanılmaz.
    Ürün ailesine göre gruplu çapraz doğrulama + taban model karşılaştırması. Nedensellik, fiyat önerisi veya satış tahmini DEĞİLDİR."""
    gerekli = ["fiyat", "puan", "yaprak_kategori"]
    d = df.reset_index(drop=True)
    d = d.dropna(subset=gerekli)
    d = d[(d["fiyat"] > 0) & d["puan"].between(0, 5)]
    miktar = d["birim_miktar"] if "birim_miktar" in d else pd.Series(np.nan, index=d.index)
    X = pd.DataFrame({"puan": d["puan"].astype(float), "log_miktar": np.log(miktar.where(miktar > 0)),
                      "yaprak_kategori": d["yaprak_kategori"].astype(str), "marka": d["marka"].fillna("Bilinmiyor").astype(str),
                      "bolge": d["bolge"].fillna("Diğer").astype(str) if "bolge" in d else "Diğer"}, index=d.index)
    miktar_var = X["log_miktar"].notna().mean() >= 0.5
    if miktar_var:
        X["log_miktar"] = X["log_miktar"].fillna(X["log_miktar"].median())
    else:
        X = X.drop(columns="log_miktar")
    y = np.log(d["fiyat"])
    kimlik = d.reindex(columns=["grup_id", "urun_id"]).astype("string")
    gruplar = ("aile:" + kimlik["grup_id"]).fillna("ürün:" + kimlik["urun_id"]).fillna("satır:" + X.index.to_series().astype(str))
    meta = {"tur": "hedonik_fiyat", "n": len(X), "kat": kat, "grup_sayisi": int(gruplar.nunique()), "hedef": "log(fiyat)",
            "dogrulama": "Ürün ailesine göre gruplu çapraz doğrulama", "ozellikler": list(X.columns),
            "not": "Fiyat yapısını açıklar; ilgi/satış tahmini, nedensellik veya fiyat önerisi değildir. İndirim oranı sızıntı olmasın diye dışarıda."}
    if len(X) < kat * 10 or meta["grup_sayisi"] < kat or y.nunique() < 2:
        return {"yeterli": False, **meta, "gerekce": f"Değerlendirme için en az {kat * 10} uygun ürün ve {kat} bağımsız ürün grubu gerekir."}
    cv = list(GroupKFold(n_splits=kat).split(X, y, gruplar))
    if min(len(test) for _, test in cv) < 10:
        return {"yeterli": False, **meta, "gerekce": "Ürün grupları dengeli doğrulama için yetersiz."}
    sayisal = [c for c in ("puan", "log_miktar") if c in X]
    on = lambda: ColumnTransformer([("sayisal", StandardScaler(), sayisal),
                                    ("kategorik", OneHotEncoder(handle_unknown="ignore"), ["yaprak_kategori", "marka", "bolge"])])
    modeller = {"Taban (ortalama)": Pipeline([("on", on()), ("model", DummyRegressor())]),
                "Ridge regresyon": Pipeline([("on", on()), ("model", Ridge(alpha=1.0))]),
                "Random Forest": Pipeline([("on", on()), ("model", RandomForestRegressor(n_estimators=200, min_samples_leaf=3, random_state=seed, n_jobs=1))])}
    performans = []
    for ad, boru in modeller.items():
        r = cross_validate(boru, X, y, cv=cv, scoring={"r2": "r2", "mae": "neg_mean_absolute_error", "rmse": "neg_root_mean_squared_error"})
        performans.append({"model": ad, "r2_ort": float(np.mean(r["test_r2"])), "r2_std": float(np.std(r["test_r2"])),
                           "mae_ort": float(-np.mean(r["test_mae"])), "rmse_ort": float(-np.mean(r["test_rmse"]))})
    return {"yeterli": True, **meta, "performans": pd.DataFrame(performans)}
