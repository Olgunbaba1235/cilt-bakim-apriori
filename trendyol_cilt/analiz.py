"""3) ANALİZ: İşlenmiş Trendyol verisi üzerinde hesaplamalar (arayüzden bağımsız).

Not: Trendyol satış adedi yayımlamaz. Talep göstergesi olarak değerlendirme sayısı, favori sayısı,
"X+ sipariş" sinyali ve en çok satan listesindeki sıra kullanılır.
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler


def _agirlikli_puan(g: pd.DataFrame) -> float:
    m = g["puan"].notna()
    if not m.any():
        return np.nan
    return float(np.average(g.loc[m, "puan"], weights=g.loc[m, "degerlendirme"] + 1))


def hhi(paylar: pd.Series) -> float:
    """Herfindahl-Hirschman yoğunlaşma endeksi (0-10.000). 2.500 üstü yoğun pazar."""
    p = paylar / paylar.sum() * 100
    return float((p ** 2).sum())


def kategori_ozeti(urunler: pd.DataFrame, grup: str = "alt_kategori") -> pd.DataFrame:
    satirlar = []
    for ad, g in urunler.groupby(grup):
        marka_deg = g.groupby("marka")["degerlendirme"].sum().sort_values(ascending=False)
        satirlar.append({
            grup: ad,
            "urun": len(g),
            "marka": g["marka"].nunique(),
            "medyan_fiyat": g["fiyat"].median(),
            "agirlikli_puan": _agirlikli_puan(g),
            "toplam_degerlendirme": int(g["degerlendirme"].sum()),
            "toplam_favori": float(g["favori"].sum()),
            "indirimli_urun_orani": float((g["indirim_orani"] > 0).mean()),
            "resmi_satici_orani": float(g["resmi_satici"].mean()),
            "lider_marka": marka_deg.index[0] if len(marka_deg) else None,
            "lider_marka_payi": float(marka_deg.iloc[0] / marka_deg.sum()) if marka_deg.sum() > 0 else np.nan,
            "hhi": hhi(marka_deg) if marka_deg.sum() > 0 else np.nan,
        })
    return pd.DataFrame(satirlar).sort_values("toplam_degerlendirme", ascending=False).reset_index(drop=True)


def firsat_skoru(ozet: pd.DataFrame) -> pd.DataFrame:
    """Talebi yüksek ama memnuniyeti düşük ya da rekabeti zayıf alt kategoriler.

    Skor = talep yüzdeliği × (1 − puan yüzdeliği) × (1 − marka yoğunluğu yüzdeliği tersi) bileşimi.
    """
    o = ozet[ozet["urun"] >= 5].copy()
    if o.empty:
        return o
    talep = o["toplam_degerlendirme"].rank(pct=True)
    memnuniyet_acigi = 1 - o["agirlikli_puan"].rank(pct=True)
    rekabet_azligi = 1 - o["marka"].rank(pct=True)
    o["firsat_skoru"] = (0.5 * talep + 0.3 * memnuniyet_acigi + 0.2 * rekabet_azligi).round(3)
    return o.sort_values("firsat_skoru", ascending=False)


def marka_paylari(urunler: pd.DataFrame, olcu: str = "degerlendirme", ilk: int = 15) -> pd.DataFrame:
    p = urunler.groupby("marka").agg(urun=("urun_id", "count"), deger=(olcu, "sum"), puan=("puan", "mean"),
                                    medyan_fiyat=("fiyat", "median")).sort_values("deger", ascending=False)
    p["pay"] = p["deger"] / p["deger"].sum()
    return p.head(ilk).reset_index()


def icerik_yayginligi(urunler: pd.DataFrame, grup: str = "bolge") -> pd.DataFrame:
    satirlar = []
    u = urunler.assign(icerik=urunler["icerikler"].fillna("").str.split(", ")).explode("icerik")
    u = u[u["icerik"] != ""]
    toplam = urunler.groupby(grup)["urun_id"].count()
    for (g, ic), d in u.groupby([grup, "icerik"]):
        satirlar.append({grup: g, "icerik": ic, "urun": len(d), "oran": len(d) / toplam[g],
                         "medyan_fiyat": d["fiyat"].median(), "agirlikli_puan": _agirlikli_puan(d),
                         "toplam_degerlendirme": int(d["degerlendirme"].sum())})
    return pd.DataFrame(satirlar)


# ------------------------------------------------------------------------------
# Apriori: her ürün bir "sepet", kalemleri içerik + amaç + cilt tipi + özellik
# ------------------------------------------------------------------------------
def apriori_kurallari(kalemler: pd.DataFrame, min_support: float = 0.02, min_confidence: float = 0.3,
                      max_oncul: int = 2, sepet_kolonu: str = "urun_id", kalem_kolonu: str = "kalem") -> pd.DataFrame:
    sep = kalemler[[sepet_kolonu, kalem_kolonu]].dropna().drop_duplicates()
    sepetler = sep.groupby(sepet_kolonu)[kalem_kolonu].apply(frozenset)
    n = len(sepetler)
    kolonlar = ["Oncul", "Sonuc", "Birlikte", "Support", "Confidence", "Lift"]
    if n == 0:
        return pd.DataFrame(columns=kolonlar)
    min_adet = max(2, int(np.ceil(min_support * n)))
    sayac = sep[kalem_kolonu].value_counts()
    tum = {frozenset([k]): int(c) for k, c in sayac.items() if c >= min_adet}
    onceki, k = list(tum), 2
    while onceki and k <= max_oncul + 1:
        adaylar = {a | b for a, b in itertools.combinations(onceki, 2) if len(a | b) == k
                   and all(frozenset(x) in tum for x in itertools.combinations(a | b, k - 1))}
        if not adaylar:
            break
        sayim = dict.fromkeys(adaylar, 0)
        for s in sepetler:
            if len(s) >= k:
                for c in adaylar:
                    if c <= s:
                        sayim[c] += 1
        onceki = [c for c, v in sayim.items() if v >= min_adet]
        tum.update({c: sayim[c] for c in onceki})
        k += 1
    satirlar = []
    for kume, adet in tum.items():
        if len(kume) < 2:
            continue
        for sonuc in kume:
            oncul = kume - {sonuc}
            conf = adet / tum[oncul]
            if conf < min_confidence:
                continue
            satirlar.append({"Oncul": " + ".join(sorted(oncul)), "Sonuc": sonuc, "Birlikte": adet,
                             "Support": round(adet / n, 4), "Confidence": round(conf, 4),
                             "Lift": round(conf / (tum[frozenset([sonuc])] / n), 3)})
    if not satirlar:
        return pd.DataFrame(columns=kolonlar)
    return pd.DataFrame(satirlar).sort_values(["Lift", "Confidence"], ascending=False).reset_index(drop=True)


# ------------------------------------------------------------------------------
# Ürün segmentasyonu
# ------------------------------------------------------------------------------
def urun_segmentleri(urunler: pd.DataFrame, k: int = 4, seed: int = 42) -> pd.DataFrame:
    df = urunler.dropna(subset=["fiyat", "puan"]).copy()
    if len(df) < k * 3:
        df["segment"] = "Yetersiz veri"
        return df
    X = np.column_stack([np.log(df["fiyat"]), df["puan"], np.log1p(df["degerlendirme"]), np.log1p(df["favori"].fillna(0))])
    df["kume"] = KMeans(n_clusters=k, random_state=seed, n_init=10).fit_predict(StandardScaler().fit_transform(X))
    o = df.groupby("kume").agg(fiyat=("fiyat", "median"), talep=("degerlendirme", "median"), puan=("puan", "mean"))
    fiyat_med, talep_med = df["fiyat"].median(), df["degerlendirme"].median()
    adlar = {}
    for kume, r in o.iterrows():
        f = "Premium" if r["fiyat"] > fiyat_med else "Uygun fiyatlı"
        t = "çok satan" if r["talep"] > talep_med else "niş / yeni"
        p = "" if r["puan"] >= 4.2 else ", düşük puanlı"
        adlar[kume] = f"{f} {t}{p}"
    # Aynı ada düşen kümeleri ayır
    sayac = {}
    for kume in sorted(adlar, key=lambda x: -o.loc[x, "talep"]):
        ad = adlar[kume]
        sayac[ad] = sayac.get(ad, 0) + 1
        if sayac[ad] > 1:
            adlar[kume] = f"{ad} ({sayac[ad]})"
    df["segment"] = df["kume"].map(adlar)
    return df


# ------------------------------------------------------------------------------
# Talep regresyonu: değerlendirme sayısını ne açıklıyor?
# ------------------------------------------------------------------------------
def talep_regresyonu(urunler: pd.DataFrame, bolge_etkisi: bool = True, favori_dahil: bool = False) -> dict:
    df = urunler.dropna(subset=["fiyat", "puan"]).copy()
    df = df[df["degerlendirme"] > 0]
    X = pd.DataFrame({
        "log(Fiyat)": np.log(df["fiyat"]),
        "Puan": df["puan"],
        "İndirim oranı": df["indirim_orani"].fillna(0),
        "Resmi satıcı": df["resmi_satici"].astype(float),
        "Kargo bedava": df["kargo_bedava"].astype(float),
        "Kampanya var": df["kampanya"].notna().astype(float),
    })
    if favori_dahil:
        X["log(Favori)"] = np.log1p(df["favori"].fillna(0))
    if bolge_etkisi:
        X = pd.concat([X, pd.get_dummies(df["bolge"], prefix="Bölge", drop_first=True, dtype=float)], axis=1)
    y = np.log1p(df["degerlendirme"])
    if len(df) < 30:
        return {"yeterli": False, "n": len(df)}
    olcek = StandardScaler().fit(X)
    Xs = olcek.transform(X)
    X_tr, X_te, y_tr, y_te = train_test_split(Xs, y, test_size=0.25, random_state=42)
    model = LinearRegression().fit(X_tr, y_tr)
    katsayi = pd.DataFrame({"degisken": X.columns, "standart_etki": model.coef_}).sort_values("standart_etki", key=abs, ascending=False)
    return {"yeterli": True, "n": len(df), "r2_test": float(r2_score(y_te, model.predict(X_te))),
            "r2_egitim": float(model.score(X_tr, y_tr)), "katsayilar": katsayi,
            "korelasyon": pd.concat([X.loc[:, ~X.columns.str.startswith("Bölge")], y.rename("log(Değerlendirme)")], axis=1).corr().round(2)}


# ------------------------------------------------------------------------------
# Taramalar arası değişim
# ------------------------------------------------------------------------------
def fiyat_degisimleri(gecmis: pd.DataFrame) -> pd.DataFrame:
    zamanlar = sorted(gecmis["zaman"].unique())
    if len(zamanlar) < 2:
        return pd.DataFrame()
    once, simdi = zamanlar[-2], zamanlar[-1]
    a = gecmis[gecmis["zaman"] == once].set_index("urun_id")
    b = gecmis[gecmis["zaman"] == simdi].set_index("urun_id")
    ortak = a.index.intersection(b.index)
    d = b.loc[ortak, ["urun", "marka", "alt_kategori", "fiyat", "satis_sirasi", "degerlendirme"]].copy()
    d["onceki_fiyat"] = a.loc[ortak, "fiyat"]
    d["fiyat_degisim_%"] = ((d["fiyat"] / d["onceki_fiyat"] - 1) * 100).round(1)
    d["sira_degisimi"] = a.loc[ortak, "satis_sirasi"] - d["satis_sirasi"]
    d["yeni_degerlendirme"] = d["degerlendirme"] - a.loc[ortak, "degerlendirme"]
    return d.reset_index().sort_values("fiyat_degisim_%")
