"""Kaggle "Sephora Products and Skincare Reviews" veri setini panel için özetler.

Kaynak: https://www.kaggle.com/datasets/nadyinky/sephora-products-and-skincare-reviews
Kullanım:
    python sephora_hazirla.py <kaggle_klasoru> [--cikti veri/sephora]

Girdi klasöründe product_info.csv ve reviews_*.csv dosyaları bulunmalıdır.
Çıktılar küçük ve sıkıştırılmış dosyalardır; repoya eklenip Streamlit Cloud'da kullanılabilir.
Yorum metinleri çıktıya yazılmaz; yalnızca anahtar kelime işaretleri tutulur.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re

import numpy as np
import pandas as pd
from scipy import sparse

URUN_KOLONLARI = ["product_id", "product_name", "brand_name", "loves_count", "rating", "reviews", "price_usd",
                  "ingredients", "primary_category", "secondary_category", "tertiary_category"]
YORUM_KOLONLARI = ["author_id", "rating", "is_recommended", "submission_time", "review_text", "review_title",
                   "skin_tone", "skin_type", "product_id", "price_usd"]

# İngilizce yorumlarda cilt tepkisi bildirimi
TEPKI_DESENI = re.compile(
    r"\b(?:irritat\w*|burn(?:ed|ing|s)?|sting(?:ing|s)?|rash\w*|itch\w*|allerg\w*|hives|"
    r"broke me out|breaking me out|breakouts?|broke out|redness|red bumps|purg\w*)\b",
    re.IGNORECASE,
)


def urunleri_oku(klasor: str) -> pd.DataFrame:
    df = pd.read_csv(os.path.join(klasor, "product_info.csv"), usecols=lambda c: c in URUN_KOLONLARI)
    df = df[df["primary_category"] == "Skincare"].copy()
    df["Urun"] = df["brand_name"].str.strip() + " | " + df["product_name"].str.strip()
    return df.drop(columns=["primary_category"])


def yorumlari_oku(klasor: str, urun_idler: set) -> pd.DataFrame:
    dosyalar = sorted(glob.glob(os.path.join(klasor, "reviews_*.csv")))
    if not dosyalar:
        raise FileNotFoundError("reviews_*.csv bulunamadı")
    parcalar = []
    for yol in dosyalar:
        print("okunuyor:", os.path.basename(yol))
        for parca in pd.read_csv(yol, usecols=lambda c: c in YORUM_KOLONLARI, dtype={"author_id": str},
                                 chunksize=200_000, low_memory=False):
            parca = parca[parca["product_id"].isin(urun_idler)]
            metin = parca["review_title"].fillna("") + " " + parca["review_text"].fillna("")
            parca = parca.drop(columns=["review_text", "review_title"])
            parca["Tepki"] = metin.str.contains(TEPKI_DESENI).astype("int8")
            parcalar.append(parca)
    df = pd.concat(parcalar, ignore_index=True)
    df["submission_time"] = pd.to_datetime(df["submission_time"], errors="coerce")
    df = df.dropna(subset=["author_id", "product_id", "submission_time"])
    return df.drop_duplicates(["author_id", "product_id", "submission_time"])


def musteri_ozeti(y: pd.DataFrame) -> pd.DataFrame:
    referans = y["submission_time"].max()
    g = y.groupby("author_id")
    m = pd.DataFrame({
        "Yorum_Sayisi": g.size(),
        "Farkli_Urun": g["product_id"].nunique(),
        "Toplam_Urun_Degeri_USD": g["price_usd"].sum().round(2),
        "Ort_Urun_Fiyati_USD": g["price_usd"].mean().round(2),
        "Ort_Puan": g["rating"].mean().round(2),
        "Tavsiye_Orani": g["is_recommended"].mean().round(3),
        "Ilk_Yorum": g["submission_time"].min().dt.date,
        "Son_Yorum": g["submission_time"].max().dt.date,
        "Son_Yorumdan_Gun": (referans - g["submission_time"].max()).dt.days,
        "Tepki_Bildirimi": g["Tepki"].sum(),
    })
    for kaynak, hedef in [("skin_type", "Cilt_Tipi"), ("skin_tone", "Cilt_Tonu")]:
        en_sik = (y.dropna(subset=[kaynak]).groupby(["author_id", kaynak]).size().rename("n").reset_index()
                    .sort_values(["author_id", "n"], ascending=[True, False]).drop_duplicates("author_id")
                    .set_index("author_id")[kaynak])
        m[hedef] = en_sik
    return m.reset_index()


def ciftli_kurallar(y: pd.DataFrame, min_ortak: int = 20) -> tuple[pd.DataFrame, int]:
    """Aynı müşterinin yorumladığı ürünlerden 1→1 birliktelik kuralları (seyrek matris ile)."""
    sep = y[["author_id", "product_id"]].drop_duplicates()
    cok = sep.groupby("author_id")["product_id"].transform("size") >= 2
    sep = sep[cok]
    a_kod, a_idx = np.unique(sep["author_id"].to_numpy(), return_inverse=True)
    p_kod, p_idx = np.unique(sep["product_id"].to_numpy(), return_inverse=True)
    X = sparse.csr_matrix((np.ones(len(sep), dtype=np.int32), (a_idx, p_idx)), shape=(len(a_kod), len(p_kod)))
    n = X.shape[0]
    tekil = np.asarray(X.sum(axis=0)).ravel()
    ortak = (X.T @ X).tocoo()
    maske = (ortak.row != ortak.col) & (ortak.data >= min_ortak)
    r, c, v = ortak.row[maske], ortak.col[maske], ortak.data[maske]
    kurallar = pd.DataFrame({
        "Oncul_ID": p_kod[r], "Sonuc_ID": p_kod[c], "Birlikte_Musteri": v,
        "Support": v / n, "Confidence": v / tekil[r], "Lift": (v / tekil[r]) / (tekil[c] / n),
    })
    kurallar = kurallar[kurallar["Lift"] > 1].sort_values("Lift", ascending=False).head(60_000)
    return kurallar.reset_index(drop=True), n


def urun_ozeti(urunler: pd.DataFrame, y: pd.DataFrame) -> pd.DataFrame:
    g = y.groupby("product_id")
    oz = pd.DataFrame({
        "Yorum_Veri_Sayisi": g.size(),
        "Ort_Puan_Yorum": g["rating"].mean().round(2),
        "Tavsiye_Orani": g["is_recommended"].mean().round(3),
        "Tepki_Orani": g["Tepki"].mean().round(4),
    })
    return urunler.merge(oz, left_on="product_id", right_index=True, how="left")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kaynak")
    ap.add_argument("--cikti", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "veri", "sephora"))
    ap.add_argument("--min-ortak", type=int, default=20, help="Kural için en az ortak müşteri sayısı")
    args = ap.parse_args()
    os.makedirs(args.cikti, exist_ok=True)

    urunler = urunleri_oku(args.kaynak)
    y = yorumlari_oku(args.kaynak, set(urunler["product_id"]))
    print(f"{len(y):,} yorum, {y['author_id'].nunique():,} müşteri, {y['product_id'].nunique():,} ürün")

    musteriler = musteri_ozeti(y)
    kurallar, n_sepet = ciftli_kurallar(y, args.min_ortak)
    ad = urunler.set_index("product_id")["Urun"]
    kurallar["Oncul"] = kurallar["Oncul_ID"].map(ad)
    kurallar["Sonuc"] = kurallar["Sonuc_ID"].map(ad)

    urun_df = urun_ozeti(urunler, y)
    cilt_urun = (y.dropna(subset=["skin_type"])
                  .merge(urunler[["product_id", "secondary_category", "tertiary_category"]], on="product_id")
                  .groupby(["skin_type", "secondary_category", "tertiary_category"], dropna=False)
                  .agg(Yorum=("rating", "size"), Ort_Puan=("rating", "mean"), Tavsiye_Orani=("is_recommended", "mean"),
                       Tepki_Orani=("Tepki", "mean"))
                  .round(4).reset_index())
    aylik = (y.set_index("submission_time").resample("MS")
              .agg({"rating": ["size", "mean"], "author_id": "nunique"}))
    aylik.columns = ["Yorum", "Ort_Puan", "Aktif_Musteri"]
    aylik = aylik.reset_index().rename(columns={"submission_time": "Ay"})

    musteriler.to_csv(os.path.join(args.cikti, "musteriler.csv.gz"), index=False, compression="gzip")
    kurallar.to_csv(os.path.join(args.cikti, "kurallar.csv.gz"), index=False, compression="gzip")
    urun_df.to_csv(os.path.join(args.cikti, "urunler.csv.gz"), index=False, compression="gzip")
    cilt_urun.to_csv(os.path.join(args.cikti, "cilt_tipi_kategori.csv"), index=False)
    aylik.to_csv(os.path.join(args.cikti, "aylik.csv"), index=False)

    ozet = {
        "kaynak": "Kaggle: Sephora Products and Skincare Reviews (nadyinky)",
        "yorum": int(len(y)),
        "musteri": int(y["author_id"].nunique()),
        "urun": int(y["product_id"].nunique()),
        "marka": int(urunler.loc[urunler["product_id"].isin(y["product_id"]), "brand_name"].nunique()),
        "ilk_tarih": str(y["submission_time"].min().date()),
        "son_tarih": str(y["submission_time"].max().date()),
        "ort_puan": round(float(y["rating"].mean()), 2),
        "tavsiye_orani": round(float(y["is_recommended"].mean()), 3),
        "tepki_orani": round(float(y["Tepki"].mean()), 4),
        "coklu_urun_musteri": int(n_sepet),
        "kural": int(len(kurallar)),
        "min_ortak": args.min_ortak,
        "puan_dagilimi": {str(int(k)): int(v) for k, v in y["rating"].value_counts().sort_index().items()},
        "cilt_tipi_dagilimi": {str(k): int(v) for k, v in musteriler["Cilt_Tipi"].value_counts().items()},
    }
    with open(os.path.join(args.cikti, "ozet.json"), "w", encoding="utf-8") as f:
        json.dump(ozet, f, ensure_ascii=False, indent=2)
    print(json.dumps(ozet, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
