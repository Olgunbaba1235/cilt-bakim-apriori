"""Veri kalitesi ölçümü ve aktif veri setine terfi kapıları."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

IZLENEN_ALANLAR = ["fiyat", "liste_fiyati", "puan", "puan_sayisi", "favori_sayisi", "siparis_rozeti_min", "birim_fiyat_100"]


@dataclass
class KaliteRaporu:
    kayit: int
    tekil_urun: int
    tekrar_eden: int
    reklam_orani: float
    eksik_oranlari: dict[str, float]
    gecersiz: dict[str, int]
    aykiri_fiyat: int
    sorunlar: list[dict] = field(default_factory=list)

    def sozluk(self) -> dict:
        return self.__dict__.copy()


def kalite_olc(anliklar: pd.DataFrame, urunler: pd.DataFrame | None = None) -> KaliteRaporu:
    n = len(anliklar)
    eksik = {a: float(anliklar[a].isna().mean()) if a in anliklar and n else 1.0 for a in IZLENEN_ALANLAR}
    gecersiz = {
        "fiyat<=0": int((anliklar["fiyat"].dropna() <= 0).sum()) if n else 0,
        "puan_aralik_disi": int(((anliklar["puan"].dropna() < 0) | (anliklar["puan"].dropna() > 5)).sum()) if n else 0,
        "liste<guncel": int((anliklar["liste_fiyati"] < anliklar["fiyat"]).sum()) if n else 0,
    }
    aykiri = 0
    if urunler is not None and n:
        d = anliklar.merge(urunler[["id", "yaprak_kategori"]], left_on="urun_id", right_on="id", how="left")
        for _, g in d.dropna(subset=["fiyat"]).groupby("yaprak_kategori"):
            if len(g) < 8:
                continue
            lf = np.log(g["fiyat"].clip(lower=0.01))
            q1, q3 = lf.quantile([0.25, 0.75])
            iqr = q3 - q1
            aykiri += int(((lf < q1 - 3 * iqr) | (lf > q3 + 3 * iqr)).sum())
    rapor = KaliteRaporu(
        kayit=n, tekil_urun=int(anliklar["urun_id"].nunique()) if n else 0,
        tekrar_eden=int(n - anliklar["urun_id"].nunique()) if n else 0,
        reklam_orani=float(anliklar["reklam"].mean()) if n else 0.0,
        eksik_oranlari=eksik, gecersiz=gecersiz, aykiri_fiyat=aykiri,
    )
    if eksik["fiyat"] > 0:
        rapor.sorunlar.append({"seviye": "yüksek" if eksik["fiyat"] > 0.05 else "düşük", "mesaj": f"Fiyatı eksik kayıt oranı %{eksik['fiyat']*100:.1f}"})
    if gecersiz["fiyat<=0"]:
        rapor.sorunlar.append({"seviye": "yüksek", "mesaj": f"{gecersiz['fiyat<=0']} kayıtta fiyat sıfır ya da negatif"})
    if gecersiz["puan_aralik_disi"]:
        rapor.sorunlar.append({"seviye": "yüksek", "mesaj": f"{gecersiz['puan_aralik_disi']} kayıtta puan 0-5 dışında"})
    if eksik["birim_fiyat_100"] > 0.5:
        rapor.sorunlar.append({"seviye": "bilgi", "mesaj": f"Ürünlerin %{eksik['birim_fiyat_100']*100:.0f}'inde ad içinde ölçü bulunamadı; birim fiyat hesaplanamadı"})
    if aykiri:
        rapor.sorunlar.append({"seviye": "orta", "mesaj": f"{aykiri} ürünün fiyatı kendi alt kategorisine göre aşırı uç (log-IQR×3)"})
    return rapor


@dataclass
class TerfiKarari:
    terfi: bool
    gerekceler: list[str]


def terfi_karari(durum: str, kapsama: float, robots_uyumlu: bool, kalite: KaliteRaporu,
                 min_kapsama: float, min_urun: int, max_eksik_fiyat: float, eski_aktarim: bool = False) -> TerfiKarari:
    g: list[str] = []
    if durum not in ("success", "partial"):
        g.append(f"Tarama durumu '{durum}'")
    if kapsama < min_kapsama:
        g.append(f"Kapsama %{kapsama*100:.0f} < eşik %{min_kapsama*100:.0f}")
    if kalite.tekil_urun < min_urun:
        g.append(f"Tekil ürün {kalite.tekil_urun} < eşik {min_urun}")
    if kalite.eksik_oranlari.get("fiyat", 1) > max_eksik_fiyat:
        g.append(f"Eksik fiyat oranı %{kalite.eksik_oranlari['fiyat']*100:.1f} > eşik %{max_eksik_fiyat*100:.0f}")
    if not robots_uyumlu and not eski_aktarim:
        g.append("Tarama robots.txt uyumlu değil")
    return TerfiKarari(terfi=not g, gerekceler=g)
