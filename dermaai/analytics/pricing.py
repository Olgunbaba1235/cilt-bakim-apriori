"""Fiyat ve kampanya takibi; fiyat alarmı değerlendirmesi."""
from __future__ import annotations

import pandas as pd


def fiyat_degisimleri(gecmis: pd.DataFrame) -> pd.DataFrame:
    """Son iki terfi etmiş tarama arasında her iki taramada da bulunan ürünlerin değişimi."""
    if gecmis.empty:
        return pd.DataFrame()
    zamanlar = sorted(gecmis["zaman"].unique())
    if len(zamanlar) < 2:
        return pd.DataFrame()
    a = gecmis[gecmis["zaman"] == zamanlar[-2]].set_index("urun_id")
    b = gecmis[gecmis["zaman"] == zamanlar[-1]].set_index("urun_id")
    ortak = a.index.intersection(b.index)
    d = b.loc[ortak, ["ad", "marka", "bolge", "yaprak_kategori", "fiyat", "puan_sayisi", "kampanyalar"]].copy()
    d["onceki_fiyat"] = a.loc[ortak, "fiyat"]
    d["fiyat_degisim_yuzde"] = ((d["fiyat"] / d["onceki_fiyat"] - 1) * 100).round(2)
    d["yeni_degerlendirme"] = d["puan_sayisi"] - a.loc[ortak, "puan_sayisi"]
    d["onceki_kampanyalar"] = a.loc[ortak, "kampanyalar"]
    d["kampanya_degisti"] = [set(x or []) != set(y or []) for x, y in zip(d["kampanyalar"], d["onceki_kampanyalar"])]
    d.attrs["donem"] = (zamanlar[-2], zamanlar[-1])
    return d.reset_index().sort_values("fiyat_degisim_yuzde")


def kampanya_ozeti(df: pd.DataFrame, grup: str = "bolge") -> pd.DataFrame:
    d = df.assign(kampanya=df["kampanyalar"]).explode("kampanya")
    toplam = df.groupby(grup)["urun_id"].count()
    k = d.dropna(subset=["kampanya"]).groupby([grup, "kampanya"])["urun_id"].nunique().rename("urun").reset_index()
    k["oran"] = k.apply(lambda r: r["urun"] / toplam[r[grup]], axis=1)
    return k.sort_values([grup, "urun"], ascending=[True, False])


KURALLAR = {
    "altina_duserse": "Fiyat eşiğin altına düşerse",
    "yuzde_dusus": "Fiyat önceki taramaya göre en az % eşik kadar düşerse",
    "yuzde_artis": "Fiyat önceki taramaya göre en az % eşik kadar artarsa",
}


def alarm_tetiklendi_mi(kural: str, esik: float, onceki: float | None, yeni: float | None) -> bool:
    if yeni is None:
        return False
    if kural == "altina_duserse":
        return yeni < esik and (onceki is None or onceki >= esik)
    if onceki is None or onceki <= 0:
        return False
    degisim = round((yeni / onceki - 1) * 100, 6)  # kayan nokta: %10 düşüş -9.999999 çıkmasın
    if kural == "yuzde_dusus":
        return degisim <= -abs(esik)
    if kural == "yuzde_artis":
        return degisim >= abs(esik)
    raise ValueError(f"Bilinmeyen alarm kuralı: {kural}")
