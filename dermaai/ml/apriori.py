"""Apriori birliktelik kuralları.

İki ayrı kullanım vardır ve sonuçlar asla birbirine karıştırılmaz:
  * ÜRÜN ÖZELLİĞİ BİRLİKTELİĞİ (kamu verisi): her ürün bir işlem, kalemleri ürün adından çıkan
    içerikler ve Trendyol kart etiketleri (kullanım amacı, cilt tipi, ek özellik). "Peptit içeren
    ürünlerin %X'i hyalüronik asit de içeriyor" türünden sonuç verir. MÜŞTERİ SEPETİ DEĞİLDİR.
  * SEPET ANALİZİ (yetkili satıcı verisi): her sipariş bir işlem, kalemleri o siparişteki ürünler.
    Yalnız satıcının kendi siparişleri için geçerlidir.
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

KURAL_KOLONLARI = ["oncul", "sonuc", "birlikte", "support", "confidence", "lift"]


def ozellik_kalemleri(df: pd.DataFrame) -> pd.DataFrame:
    """Aktif veri setinden (urun_id, kalem) uzun tablosu üretir."""
    satirlar = []
    for r in df.itertuples(index=False):
        for ic in r.icerikler or []:
            satirlar.append((r.urun_id, f"İçerik: {ic}"))
        for ad, onek in (("Kullanma Amacı", "Amaç"), ("Cilt Tipi", "Cilt"), ("Ek Özellik", "Özellik")):
            for deger in (r.ozellikler or {}).get(ad, []):
                satirlar.append((r.urun_id, f"{onek}: {deger}"))
    return pd.DataFrame(satirlar, columns=["urun_id", "kalem"]).drop_duplicates()


def kurallar(kalemler: pd.DataFrame, islem_kolonu: str, kalem_kolonu: str = "kalem", min_support: float = 0.01,
             min_confidence: float = 0.2, max_oncul: int = 2, min_adet: int = 3) -> pd.DataFrame:
    sep = kalemler[[islem_kolonu, kalem_kolonu]].dropna().drop_duplicates()
    islemler = sep.groupby(islem_kolonu)[kalem_kolonu].apply(frozenset)
    n = len(islemler)
    if n == 0:
        return pd.DataFrame(columns=KURAL_KOLONLARI)
    esik = max(min_adet, int(np.ceil(min_support * n)))
    tum = {frozenset([k]): int(c) for k, c in sep[kalem_kolonu].value_counts().items() if c >= esik}
    onceki, k = list(tum), 2
    while onceki and k <= max_oncul + 1:
        sayim: dict[frozenset, int] = {}
        sik_kalemler = {next(iter(kalem)) for kalem in tum if len(kalem) == 1}
        for islem in islemler:
            for kombinasyon in itertools.combinations(islem & sik_kalemler, k):
                if k == 2 or all(frozenset(x) in tum for x in itertools.combinations(kombinasyon, k - 1)):
                    aday = frozenset(kombinasyon)
                    sayim[aday] = sayim.get(aday, 0) + 1
        onceki = [c for c, v in sayim.items() if v >= esik]
        tum.update({c: sayim[c] for c in onceki})
        k += 1
    satirlar = []
    for kume, adet in tum.items():
        if len(kume) < 2:
            continue
        for sonuc in kume:
            oncul = kume - {sonuc}
            conf = adet / tum[oncul]
            if conf >= min_confidence:
                satirlar.append({"oncul": " + ".join(sorted(oncul)), "sonuc": sonuc, "birlikte": adet,
                                 "support": round(adet / n, 4), "confidence": round(conf, 4),
                                 "lift": round(conf / (tum[frozenset([sonuc])] / n), 3)})
    if not satirlar:
        return pd.DataFrame(columns=KURAL_KOLONLARI)
    return pd.DataFrame(satirlar).sort_values(["lift", "confidence", "oncul", "sonuc"],
                                             ascending=[False, False, True, True]).reset_index(drop=True)


def ozellik_birlikteligi(df: pd.DataFrame, **kw) -> tuple[pd.DataFrame, dict]:
    k = ozellik_kalemleri(df)
    meta = {"tur": "Ürün özelliği birlikteliği (müşteri sepeti değildir)", "islem": int(k["urun_id"].nunique()),
            "kalem_turu": int(k["kalem"].nunique()), "ozelliksiz_urun": int(df["urun_id"].nunique() - k["urun_id"].nunique()),
            "asgari_destek": kw.get("min_support", 0.01), "asgari_guven": kw.get("min_confidence", 0.2),
            "asgari_ortak_gozlem": kw.get("min_adet", 3)}
    return kurallar(k, "urun_id", **kw), meta


def sepet_birlikteligi(siparis_satirlari: pd.DataFrame, **kw) -> tuple[pd.DataFrame, dict]:
    d = siparis_satirlari.dropna(subset=["siparis_no", "urun_adi"])
    meta = {"tur": "Sepet analizi (yetkili satıcı siparişleri)", "islem": int(d["siparis_no"].nunique()),
            "cok_urunlu_siparis": int((d.groupby("siparis_no")["urun_adi"].nunique() > 1).sum())}
    return kurallar(d.rename(columns={"urun_adi": "kalem"}), "siparis_no", **kw), meta
