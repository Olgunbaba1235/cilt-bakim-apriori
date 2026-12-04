"""2) VERİ İŞLEME: Ham JSONL dosyalarını analiz tablolarına çevirir.

Girdi : veri/ham/*.jsonl (veri_toplama.py çıktısı, her dosya bir tarama anı)
Çıktı : veri/islenmis/urunler.csv        → en son taramadaki ürünler (tekilleştirilmiş, özellikli)
        veri/islenmis/fiyat_gecmisi.csv  → tüm taramalardaki fiyat/puan/favori takibi
        veri/islenmis/ozellikler.csv     → ürün × özellik/içerik (Apriori için uzun tablo)
        veri/islenmis/ozet.json          → başlık rakamları

Kullanım:
    python -m trendyol_cilt.veri_isleme
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from . import HAM_KLASOR, ISLENMIS_KLASOR
from .kategoriler import bolge_bul

# Ürün adından aktif içerik / bileşen tespiti (küçük harf, Türkçe ve İngilizce yazımlar)
ICERIKLER = {
    "Niacinamide": r"niacinamid|niasinamid",
    "Hyalüronik Asit": r"hyal[uü]ron|hiyal[uü]ron|sodium hyaluronate",
    "Retinol / Retinal": r"retin(?:ol|al|oid)",
    "C Vitamini": r"c vitamin|vitamin c|\bvit\.? ?c\b|askorbik",
    "Salisilik Asit (BHA)": r"salisilik|salicylic|\bbha\b",
    "AHA / Glikolik": r"\baha\b|glikolik|glycolic|laktik|lactic|mandelik",
    "Seramid": r"seramid|ceramide",
    "Kolajen": r"kolajen|collagen",
    "Peptit": r"peptid|peptit|matrixyl",
    "Panthenol (B5)": r"panthenol|pantenol|\bb5\b",
    "Centella / Cica": r"centella|\bcica\b",
    "Arbutin": r"arbutin",
    "Kojik Asit": r"kojik|kojic",
    "Üre": r"\b[uü]re\b|urea",
    "Shea Yağı": r"shea",
    "Aloe Vera": r"aloe",
    "Argan Yağı": r"argan",
    "Hindistan Cevizi": r"hindistan cevizi|coconut",
    "Kafein": r"kafein|caffeine",
    "Çinko": r"çinko|zinc",
    "Kil": r"\bkil\b|clay",
    "Salyangoz": r"salyangoz|snail",
    "PDRN": r"pdrn",
    "Probiyotik": r"probiyotik|prebiyotik|probiotic",
    "Tranexamic": r"tranexam|traneksam",
    "Gliserin": r"gliserin|glycerin",
    "SPF / Güneş Filtresi": r"spf ?\d+|\bspf\b",
}
ICERIK_DESENLERI = {ad: re.compile(desen, re.IGNORECASE) for ad, desen in ICERIKLER.items()}
HACIM_DESENI = re.compile(r"(\d+(?:[.,]\d+)?)\s*(ml|mL|ML|gr|g|GR|G)\b")


def sosyal_kanit_sayisi(deger: str | None) -> float:
    """'302K' → 302000, '1,2M' → 1200000, '400+' → 400"""
    if not deger:
        return np.nan
    m = re.match(r"([\d.,]+)\s*([KkMB]?)", str(deger).strip())
    if not m:
        return np.nan
    metin = m.group(1)
    if m.group(2):  # "1,2K" / "1.2K": ayraç ondalıktır
        sayi = float(metin.replace(",", "."))
    else:           # "1.500" / "1,500": ayraç binlik ayracıdır
        sayi = float(metin.replace(".", "").replace(",", ""))
    carpan = {"K": 1e3, "k": 1e3, "M": 1e6, "B": 1e3}.get(m.group(2), 1)
    return sayi * carpan


def hacim_bul(ad: str) -> tuple[float, str] | tuple[None, None]:
    eslesmeler = HACIM_DESENI.findall(ad or "")
    if not eslesmeler:
        return None, None
    sayi, birim = eslesmeler[-1]
    birim = "ml" if birim.lower() == "ml" else "gr"
    return float(sayi.replace(",", ".")), birim


def satir_duzlestir(s: dict) -> dict:
    u = s["urun"]
    fiyat = u.get("price") or {}
    puan = u.get("ratingScore") or {}
    sosyal = {k["key"]: k.get("value") for k in u.get("socialProof") or []}
    ozellik = {}
    for a in (u.get("productCardAttributes") or {}).get("attributes") or []:
        ozellik.setdefault(a.get("attributeName"), []).append(a.get("attributeValueName"))
    yaprak = (u.get("category") or {}).get("name")
    guncel = fiyat.get("discountedPrice") or fiyat.get("current")
    eski = fiyat.get("originalPrice") or guncel
    if fiyat.get("old"):
        eski = max(eski or 0, fiyat["old"])
    hacim, birim = hacim_bul(u.get("name", ""))
    return {
        "zaman": s["zaman"],
        "urun_id": u.get("id"),
        "grup_id": u.get("groupId"),
        "urun": u.get("name"),
        "marka": u.get("brand"),
        "nav_kategori": s["kategori"],
        "bolge": bolge_bul(s["bolge"], yaprak),
        "alt_kategori": yaprak,
        "satis_sirasi": s["sira"],
        "fiyat": guncel,
        "liste_fiyati": eski,
        "indirim_orani": round(1 - guncel / eski, 4) if guncel and eski else 0.0,
        "puan": puan.get("averageRating"),
        "degerlendirme": puan.get("totalCount") or 0,
        "favori": sosyal_kanit_sayisi(sosyal.get("favoriteCount")),
        "siparis_sinyali": sosyal_kanit_sayisi(sosyal.get("orderCount")),
        "cilt_tipi": ", ".join(ozellik.get("Cilt Tipi", [])) or None,
        "kullanma_amaci": ", ".join(ozellik.get("Kullanma Amacı", [])) or None,
        "ek_ozellik": ", ".join(ozellik.get("Ek Özellik", [])) or None,
        "kampanya": ", ".join(p.get("shortName") or p.get("name") for p in u.get("promotions") or []) or None,
        "resmi_satici": bool(u.get("hasOfficialSellerBadge")),
        "kargo_bedava": bool(u.get("freeCargo")),
        "hacim": hacim,
        "hacim_birimi": birim,
        "url": "https://www.trendyol.com" + (u.get("url") or "").split("?")[0],
    }


def ham_oku(klasor: Path = HAM_KLASOR) -> pd.DataFrame:
    dosyalar = sorted(Path(klasor).glob("*.jsonl"))
    if not dosyalar:
        raise FileNotFoundError(f"{klasor} içinde ham veri yok. Önce veri_toplama çalıştırın.")
    satirlar = []
    for d in dosyalar:
        with open(d, encoding="utf-8") as f:
            satirlar.extend(satir_duzlestir(json.loads(l)) for l in f if l.strip())
    df = pd.DataFrame(satirlar)
    df["zaman"] = pd.to_datetime(df["zaman"])
    return df


def icerikleri_bul(ad: str) -> list[str]:
    return [k for k, d in ICERIK_DESENLERI.items() if d.search(ad or "")]


def isle(ham: pd.DataFrame) -> dict[str, pd.DataFrame]:
    ham = ham.dropna(subset=["urun_id", "fiyat"]).copy()
    son = ham[ham["zaman"] == ham["zaman"].max()].copy()

    # Aynı ürün birden fazla kategoride çıkabilir: en iyi satış sırasını tut
    son = son.sort_values("satis_sirasi").drop_duplicates("urun_id")
    son["icerikler"] = son["urun"].map(lambda a: ", ".join(icerikleri_bul(a)) or None)
    son["birim_fiyat_100"] = np.where(son["hacim"].gt(0), son["fiyat"] / son["hacim"] * 100, np.nan)
    son["log_degerlendirme"] = np.log1p(son["degerlendirme"])
    # Kategori içinde satış sırası yüzdeliği: 1 = listenin başı
    son["satis_yuzdelik"] = 1 - son.groupby("nav_kategori")["satis_sirasi"].rank(pct=True) + 1 / son.groupby("nav_kategori")["satis_sirasi"].transform("count")
    son["fiyat_bandi"] = pd.qcut(son["fiyat"], 4, labels=["Ekonomik", "Orta", "Üst-Orta", "Premium"], duplicates="drop")

    gecmis = (ham.sort_values("satis_sirasi").drop_duplicates(["zaman", "urun_id"])
                 [["zaman", "urun_id", "urun", "marka", "bolge", "alt_kategori", "fiyat", "puan", "degerlendirme", "favori", "satis_sirasi"]])

    # Uzun tablo: ürün × özellik (Apriori kalemleri)
    kalemler = []
    for _, r in son.iterrows():
        for ic in icerikleri_bul(r["urun"]):
            kalemler.append((r["urun_id"], f"İçerik: {ic}"))
        for kolon, onek in [("kullanma_amaci", "Amaç"), ("cilt_tipi", "Cilt"), ("ek_ozellik", "Özellik")]:
            if pd.notna(r[kolon]):
                for deger in str(r[kolon]).split(", "):
                    kalemler.append((r["urun_id"], f"{onek}: {deger}"))
    ozellikler = pd.DataFrame(kalemler, columns=["urun_id", "kalem"]).drop_duplicates()
    ozellikler = ozellikler.merge(son[["urun_id", "bolge", "alt_kategori"]], on="urun_id")

    ozet = {
        "son_tarama": str(son["zaman"].max()),
        "ilk_tarama": str(ham["zaman"].min()),
        "tarama_sayisi": int(ham["zaman"].nunique()),
        "urun": int(len(son)),
        "marka": int(son["marka"].nunique()),
        "alt_kategori": int(son["alt_kategori"].nunique()),
        "bolge": int(son["bolge"].nunique()),
        "toplam_degerlendirme": int(son["degerlendirme"].sum()),
        "medyan_fiyat": float(son["fiyat"].median()),
        "ortalama_puan": float(np.average(son["puan"].dropna(), weights=son.loc[son["puan"].notna(), "degerlendirme"] + 1)),
    }
    return {"urunler": son.drop(columns=["zaman"]), "fiyat_gecmisi": gecmis, "ozellikler": ozellikler, "ozet": ozet}


def kaydet(sonuc: dict, klasor: Path = ISLENMIS_KLASOR) -> None:
    klasor.mkdir(parents=True, exist_ok=True)
    sonuc["urunler"].to_csv(klasor / "urunler.csv", index=False)
    sonuc["fiyat_gecmisi"].to_csv(klasor / "fiyat_gecmisi.csv", index=False)
    sonuc["ozellikler"].to_csv(klasor / "ozellikler.csv", index=False)
    (klasor / "ozet.json").write_text(json.dumps(sonuc["ozet"], ensure_ascii=False, indent=2), encoding="utf-8")


def oku(klasor: Path = ISLENMIS_KLASOR) -> dict:
    """Streamlit sayfalarının kullandığı işlenmiş veriyi yükler."""
    return {
        "urunler": pd.read_csv(klasor / "urunler.csv"),
        "fiyat_gecmisi": pd.read_csv(klasor / "fiyat_gecmisi.csv", parse_dates=["zaman"]),
        "ozellikler": pd.read_csv(klasor / "ozellikler.csv"),
        "ozet": json.loads((klasor / "ozet.json").read_text(encoding="utf-8")),
    }


def main():
    sonuc = isle(ham_oku())
    kaydet(sonuc)
    print(json.dumps(sonuc["ozet"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
