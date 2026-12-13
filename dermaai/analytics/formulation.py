"""Beyan edilmiş INCI listelerinden formülasyon benzerliği ve kategori profili.

YALNIZ lisanslı kaynakta tedarikçi beyanı olarak gelen sıralı INCI listeleri (`inci_beyan`) kullanılır. Ürün adında
geçen içerik ipuçları buraya girmez. Beyanlı ürün sayısı yetersizse sonuç "yetersiz" olarak döner.
Konsantrasyon bilinmez; yalnız INCI sırası (azalan miktar) ağırlık olarak kullanılır.
"""
from __future__ import annotations

import re
import unicodedata

import pandas as pd

MIN_BEYANLI = 30


def _ad(x: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(x)).strip().lower())


def normalize_inci(liste) -> list[str]:
    """Sıra korunur, tekrarlar atılır, boşlar elenir."""
    if not isinstance(liste, (list, tuple)):
        return []
    gorulen, cikti = set(), []
    for x in liste:
        a = _ad(x)
        if a and a not in gorulen:
            gorulen.add(a)
            cikti.append(a)
    return cikti


def _agirlik(sira: int) -> float:
    return 1.0 / (1 + sira) ** 0.5            # baştaki içerik daha ağır; yumuşak azalma


def benzerlik(a, b) -> float:
    """Sıra ağırlıklı Jaccard (0-1). Ağırlık iki listedeki konumların ortalamasından gelir."""
    a, b = normalize_inci(a), normalize_inci(b)
    if not a or not b:
        return 0.0
    pa, pb = {x: i for i, x in enumerate(a)}, {x: i for i, x in enumerate(b)}
    ortak = set(pa) & set(pb)
    pay = sum(_agirlik((pa[x] + pb[x]) / 2) for x in ortak)
    payda = sum(_agirlik((pa.get(x, pb.get(x)) + pb.get(x, pa.get(x))) / 2) for x in set(pa) | set(pb))
    return round(pay / payda, 4) if payda else 0.0


def beyanli(df: pd.DataFrame) -> pd.DataFrame:
    if "inci_beyan" not in df:
        return df.iloc[0:0]
    d = df.drop_duplicates("urun_id", keep="last")
    return d[d["inci_beyan"].map(lambda x: bool(normalize_inci(x)))]


def benzer_formuller(df: pd.DataFrame, urun_id: int, n: int = 5, min_benzerlik: float = 0.3) -> dict:
    d = beyanli(df)
    if urun_id not in set(d["urun_id"]) if len(d) else True:
        return {"yeterli": False, "gerekce": "Bu ürün için lisanslı beyanlı INCI listesi yok.", "benzerler": []}
    hedef = d[d["urun_id"] == urun_id].iloc[0]
    sat = []
    for _, r in d[d["urun_id"] != urun_id].iterrows():
        b = benzerlik(hedef["inci_beyan"], r["inci_beyan"])
        if b >= min_benzerlik:
            sat.append({"urun_id": int(r["urun_id"]), "ad": r.get("ad"), "marka": r.get("marka"), "fiyat": r.get("fiyat"), "benzerlik": b,
                        "ortak_icerik": len(set(normalize_inci(hedef["inci_beyan"])) & set(normalize_inci(r["inci_beyan"])))})
    sat.sort(key=lambda x: (-x["benzerlik"], x["urun_id"]))
    return {"yeterli": True, "benzerler": sat[:n], "beyanli_urun": int(len(d)),
            "yontem": "Sıra ağırlıklı Jaccard; konsantrasyon bilinmez, yalnız INCI sırası kullanılır."}


def kategori_profili(df: pd.DataFrame, kategori: str, ortak_esik: float = 0.5, nadir_esik: float = 0.1) -> dict:
    """Kategorideki beyanlı ürünlerde içerik yaygınlığı: standart (≥%50), farklılaştırıcı (<%10 ama ≥2 üründe)."""
    d = beyanli(df[df["yaprak_kategori"] == kategori])
    if len(d) < MIN_BEYANLI:
        return {"yeterli": False, "beyanli_urun": int(len(d)), "asgari": MIN_BEYANLI,
                "gerekce": "Kategoride yeterli lisanslı beyanlı INCI listesi yok; profil çıkarılmadı."}
    sayim = pd.Series([x for liste in d["inci_beyan"] for x in set(normalize_inci(liste))]).value_counts()
    n = len(d)
    satir = lambda adlar: [{"icerik": a, "urun": int(sayim[a]), "yaygınlık_yuzde": round(sayim[a] / n * 100, 1)} for a in adlar]  # noqa: E731
    standart = [a for a in sayim.index if sayim[a] / n >= ortak_esik]
    nadir = [a for a in sayim.index if sayim[a] / n < nadir_esik and sayim[a] >= 2]
    return {"yeterli": True, "beyanli_urun": int(n), "standart": satir(standart[:25]), "farklilastirici": satir(nadir[:25])}


def formul_farki(plan_inci, profil: dict) -> dict:
    """Planlanan formülün kategori profiline göre eksik standartları ve farklılaştırıcıları."""
    if not profil.get("yeterli"):
        return {"yeterli": False, "gerekce": profil.get("gerekce")}
    p = set(normalize_inci(plan_inci))
    return {"yeterli": True, "eksik_standart": [x["icerik"] for x in profil["standart"] if x["icerik"] not in p],
            "farklilastirici_iceren": [x["icerik"] for x in profil["farklilastirici"] if x["icerik"] in p]}
