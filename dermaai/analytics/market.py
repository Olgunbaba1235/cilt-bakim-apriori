"""Pazar analizleri: kategori, marka/rakip, fırsat skorları, karşılaştırma.

Terminoloji (zorunlu): Trendyol satış adedi yayımlamaz.
  * "Değerlendirme sayısı" ve "favori sayısı" → İLGİ GÖSTERGESİ (satış değildir)
  * "Değerlendirme payı" → bir markanın toplam değerlendirmeler içindeki payı (pazar payı değildir)
  * "Liste sırası" → Trendyol önerilen sıralamasındaki yer (satış sırası değildir)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

FIRSAT_AGIRLIKLARI = {"ilgi": 0.5, "memnuniyet_acigi": 0.3, "rekabet_azligi": 0.2}
URUN_FIRSAT_AGIRLIKLARI = {"puan": 0.4, "ilgi": 0.3, "deger": 0.3}


def agirlikli_puan(g: pd.DataFrame) -> float:
    m = g["puan"].notna() & g["puan_sayisi"].notna()
    if not m.any():
        return np.nan
    return float(np.average(g.loc[m, "puan"], weights=g.loc[m, "puan_sayisi"] + 1))


def hhi(degerler: pd.Series) -> float:
    toplam = degerler.sum()
    if not toplam:
        return np.nan
    return float(((degerler / toplam * 100) ** 2).sum())


def _birim_medyan(d: pd.DataFrame) -> float:
    olculen = d[d["birim_fiyat_100"].notna()]
    birimler = olculen["birim"].unique()
    return float(olculen["birim_fiyat_100"].median()) if len(birimler) == 1 and birimler[0] in ("ml", "g") else np.nan


def kategori_ozeti(df: pd.DataFrame, grup: str = "yaprak_kategori") -> pd.DataFrame:
    satirlar = []
    for ad, g in df.groupby(grup):
        mdeg = g.groupby("marka")["puan_sayisi"].sum(min_count=1).dropna().sort_values(ascending=False)
        bilinen = int((g["marka"].notna() & g["puan_sayisi"].notna()).sum())
        yogunluk_yeterli = bilinen >= 5 and bilinen / len(g) >= 0.5
        satirlar.append({
            grup: ad,
            "urun": len(g),
            "marka": g["marka"].nunique(),
            "medyan_fiyat": g["fiyat"].median(),
            "medyan_birim_fiyat_100": _birim_medyan(g),
            "agirlikli_puan": agirlikli_puan(g),
            "toplam_degerlendirme": g["puan_sayisi"].sum(min_count=1),
            "degerlendirme_bilinen_urun": int(g["puan_sayisi"].notna().sum()),
            "toplam_favori": g["favori_sayisi"].sum(min_count=1),
            "indirimli_urun_orani": float((g["indirim_orani"] > 0).sum() / g["indirim_orani"].notna().sum()) if g["indirim_orani"].notna().any() else np.nan,
            "kampanyali_urun_orani": float(g["kampanyalar"].map(bool).mean()),
            "resmi_satici_orani": float(g["resmi_satici"].dropna().astype(bool).mean()) if g["resmi_satici"].notna().any() else np.nan,
            "lider_marka": mdeg.index[0] if len(mdeg) else None,
            "lider_marka_degerlendirme_payi": float(mdeg.iloc[0] / mdeg.sum()) if len(mdeg) and mdeg.sum() else np.nan,
            "rekabet_kapsami": bilinen / len(g),
            "degerlendirme_yogunlasmasi_hhi": hhi(mdeg) if yogunluk_yeterli and len(mdeg) else np.nan,
        })
    return pd.DataFrame(satirlar).sort_values("toplam_degerlendirme", ascending=False, na_position="last").reset_index(drop=True)


def kategori_firsat_skoru(ozet: pd.DataFrame, agirliklar: dict | None = None, min_urun: int = 5) -> pd.DataFrame:
    """Sezgisel skor: ilgi yüksek, memnuniyet düşük, marka sayısı az olan alt kategoriler öne çıkar."""
    a = agirliklar or FIRSAT_AGIRLIKLARI
    o = ozet[(ozet["urun"] >= min_urun) & (ozet["toplam_degerlendirme"] > 0) & ozet["agirlikli_puan"].notna()
             & (ozet["degerlendirme_bilinen_urun"] >= ozet["urun"] * 0.5)].copy()
    if len(o) < 2:
        return o.iloc[0:0].assign(firsat_skoru=pd.Series(dtype=float))
    o["bilesen_ilgi"] = o["toplam_degerlendirme"].rank(pct=True)
    o["bilesen_memnuniyet_acigi"] = 1 - o["agirlikli_puan"].rank(pct=True)
    o["bilesen_rekabet_azligi"] = 1 - o["marka"].rank(pct=True)
    o["firsat_skoru"] = (a["ilgi"] * o["bilesen_ilgi"] + a["memnuniyet_acigi"] * o["bilesen_memnuniyet_acigi"]
                         + a["rekabet_azligi"] * o["bilesen_rekabet_azligi"]).round(3)
    return o.sort_values("firsat_skoru", ascending=False)


def urun_firsat_skoru(df: pd.DataFrame, agirliklar: dict | None = None, min_grup: int = 5) -> pd.DataFrame:
    """Kendi yaprak kategorisi içinde: yüksek puan + yüksek ilgi + düşük birim fiyat (değer) = fırsat.

    Birim fiyatı olmayan üründe değer bileşeni fiyattan hesaplanır ve `deger_olcusu` kolonunda belirtilir.
    """
    a = agirliklar or URUN_FIRSAT_AGIRLIKLARI
    d = df.dropna(subset=["puan", "puan_sayisi", "fiyat"]).copy()
    d = d[(d["fiyat"] > 0) & (d["puan_sayisi"] > 0)].copy()
    birimli = d["birim"].isin(["ml", "g"]) & (d["birim_fiyat_100"] > 0)
    d["deger_olcusu"] = np.where(birimli, "100 " + d["birim"].fillna("") + " fiyatı", "paket fiyatı")
    d["_olcu"] = d["birim_fiyat_100"].where(birimli, d["fiyat"])
    parcalar = []
    for _, g in d.groupby(["yaprak_kategori", "deger_olcusu"]):
        if len(g) < min_grup:
            continue
        g = g.copy()
        g["emsal_urun"] = len(g) - 1
        g["bilesen_puan"] = g["puan"].rank(pct=True)
        g["bilesen_ilgi"] = g["puan_sayisi"].rank(pct=True)
        g["bilesen_deger"] = 1 - g["_olcu"].rank(pct=True)
        parcalar.append(g)
    if not parcalar:
        return d.drop(columns="_olcu").iloc[0:0]
    d = pd.concat(parcalar)
    d["urun_firsat_skoru"] = (a["puan"] * d["bilesen_puan"] + a["ilgi"] * d["bilesen_ilgi"] + a["deger"] * d["bilesen_deger"]).round(3)
    return d.drop(columns="_olcu").sort_values("urun_firsat_skoru", ascending=False)


def marka_ozeti(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby("marka").agg(
        urun=("urun_id", "count"), bolge_sayisi=("bolge", "nunique"), kategori_sayisi=("yaprak_kategori", "nunique"),
        toplam_degerlendirme=("puan_sayisi", lambda s: s.sum(min_count=1)), toplam_favori=("favori_sayisi", lambda s: s.sum(min_count=1)),
        medyan_fiyat=("fiyat", "median"),
        ort_indirim=("indirim_orani", "mean"), kampanyali_oran=("kampanyalar", lambda s: s.map(bool).mean()),
    )
    gruplar = df.groupby("marka")
    g["agirlikli_puan"] = gruplar.apply(agirlikli_puan, include_groups=False)
    g["medyan_birim_fiyat_100"] = gruplar.apply(_birim_medyan, include_groups=False)
    toplam = g["toplam_degerlendirme"].sum()
    g["degerlendirme_payi"] = g["toplam_degerlendirme"] / toplam if toplam else np.nan
    return g.sort_values("toplam_degerlendirme", ascending=False, na_position="last").reset_index()


def rakip_karsilastir(df: pd.DataFrame, markalar: list[str]) -> dict:
    d = df[df["marka"].isin(markalar)]
    ozet = marka_ozeti(d)
    kat = (d.groupby(["marka", "yaprak_kategori"]).agg(urun=("urun_id", "count"), medyan_fiyat=("fiyat", "median"),
                                                        degerlendirme=("puan_sayisi", lambda s: s.sum(min_count=1)))
           .reset_index())
    ortak = kat.groupby("yaprak_kategori")["marka"].nunique()
    kat = kat[kat["yaprak_kategori"].isin(ortak[ortak >= 2].index)]
    return {"ozet": ozet, "ortak_kategoriler": kat}


def kategori_karsilastir(df: pd.DataFrame, kategoriler: list[str], grup: str = "yaprak_kategori") -> pd.DataFrame:
    return kategori_ozeti(df[df[grup].isin(kategoriler)], grup)


def icerik_yayginligi(df: pd.DataFrame, grup: str = "bolge") -> pd.DataFrame:
    d = df.assign(icerik=df["icerikler"]).explode("icerik").dropna(subset=["icerik"])
    toplam = df.groupby(grup)["urun_id"].count()
    satirlar = []
    for (g, ic), x in d.groupby([grup, "icerik"]):
        satirlar.append({grup: g, "icerik": ic, "urun": len(x), "oran": len(x) / toplam[g],
                         "medyan_fiyat": x["fiyat"].median(), "medyan_birim_fiyat_100": _birim_medyan(x),
                         "agirlikli_puan": agirlikli_puan(x)})
    return pd.DataFrame(satirlar)


def fiyat_bandi(df: pd.DataFrame, grup: str = "yaprak_kategori") -> pd.Series:
    """Fiyat bandı kategori İÇİNDE çeyreklere göre belirlenir."""
    def _bant(s):
        if s.notna().sum() < 8:
            return pd.Series([None] * len(s), index=s.index, dtype=object)
        bantlar = pd.qcut(s, 4, labels=False, duplicates="drop")
        mevcut = sorted(bantlar.dropna().unique())
        etiketler = {1: ["Orta"], 2: ["Ekonomik", "Premium"], 3: ["Ekonomik", "Orta", "Premium"],
                     4: ["Ekonomik", "Orta", "Üst-orta", "Premium"]}
        return bantlar.map(dict(zip(mevcut, etiketler.get(len(mevcut), [])))).astype(object)
    return df.groupby(grup, group_keys=False)["fiyat"].apply(_bant)
