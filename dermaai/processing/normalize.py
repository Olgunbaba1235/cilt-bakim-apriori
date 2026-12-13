"""Ham Trendyol kart kaydını ürün ve anlık görüntü (snapshot) satırlarına çevirir.

Kural: bilinmeyen değer None kalır, asla 0'a çevrilmez. Yalnız kaynak açıkça 0 diyorsa 0 yazılır
(ör. `ratingScore.totalCount == 0`).
"""
from __future__ import annotations

import re

from ..categories import bolge_bul
from .ingredients import icerikleri_bul
from .units import birim_fiyat_100, olcu_bul

TABAN = "https://www.trendyol.com"


def sosyal_kanit_sayisi(deger) -> int | None:
    """'302K' → 302000, '1,2M' → 1200000, '400+' → 400, '1.500' → 1500. Okunamazsa None."""
    if deger is None:
        return None
    m = re.match(r"\s*([\d.,]+)\s*([KkMmBb]?)", str(deger))
    if not m:
        return None
    metin, ek = m.group(1), m.group(2)
    try:
        if ek:
            sayi = float(metin.replace(",", "."))
            carpan = {"k": 1e3, "b": 1e3, "m": 1e6}[ek.lower()]
            return int(round(sayi * carpan))
        return int(metin.replace(".", "").replace(",", ""))
    except ValueError:
        return None


def _sayi(x) -> float | None:
    try:
        return float(x) if x is not None else None
    except (TypeError, ValueError):
        return None


def kayit_normalize(kayit: dict) -> tuple[dict, dict] | None:
    """(urun, anlik) döner. Ürün kimliği yoksa None."""
    u = kayit.get("urun") or {}
    urun_id = u.get("id")
    if urun_id is None:
        return None
    fiyat = u.get("price") or {}
    guncel = _sayi(fiyat.get("discountedPrice")) or _sayi(fiyat.get("current"))
    liste = _sayi(fiyat.get("originalPrice"))
    eski = _sayi(fiyat.get("old"))
    if eski and (liste is None or eski > liste):
        liste = eski
    if liste is None:
        liste = guncel
    indirim = None
    if guncel is not None and liste:
        indirim = round(max(0.0, 1 - guncel / liste), 4)

    puan_k = u.get("ratingScore")
    puan_sayisi = None
    puan = None
    if isinstance(puan_k, dict):
        if puan_k.get("totalCount") is not None:
            puan_sayisi = int(puan_k["totalCount"])
        # Değerlendirme sayısı bilinmiyorsa (ör. yalnız reviewCount veren kaynak) ortalama puan yine alınır; sayı 0 ise puan anlamsızdır.
        if (puan_sayisi is None or puan_sayisi > 0) and puan_k.get("averageRating") is not None:
            puan = round(float(puan_k["averageRating"]), 3)

    sosyal = {k.get("key"): k.get("value") for k in (u.get("socialProof") or []) if isinstance(k, dict)}
    ozellik: dict[str, list[str]] = {}
    for a in (u.get("productCardAttributes") or {}).get("attributes") or []:
        if a.get("attributeName") and a.get("attributeValueName"):
            ozellik.setdefault(a["attributeName"], []).append(a["attributeValueName"])

    yaprak = (u.get("category") or {}).get("name")
    ad = u.get("name")
    olcu = olcu_bul(ad)
    urun = {
        "id": int(urun_id),
        "grup_id": u.get("groupId"),
        "ad": ad,
        "marka": u.get("brand"),
        "marka_id": u.get("brandId"),
        "yaprak_kategori_id": (u.get("category") or {}).get("id"),
        "yaprak_kategori": yaprak,
        "bolge": bolge_bul(kayit.get("kategori_id"), yaprak),
        "url": TABAN + (u.get("url") or "").split("?")[0] if u.get("url") else None,
        "birim_miktar": olcu.birim_miktar if olcu else None,
        "birim": olcu.birim if olcu else None,
        "paket_adedi": olcu.paket_adedi if olcu else None,
        "icerikler": icerikleri_bul(ad),
    }
    for alan in ("kategori_yolu", "satici", "teklifler", "yorum_ozeti"):      # lisanslı kaynaktan doğrulanmış zengin alanlar (urun_bilgisi JSON'unda saklanır)
        if u.get(alan):
            urun[alan] = u[alan]
    if inci := kayit.get("inci_beyan"):
        urun["inci_beyan"] = inci
    anlik = {
        "urun_id": int(urun_id),
        "nav_kategori_id": kayit.get("kategori_id"),
        "liste_sirasi": kayit.get("sira"),
        "siralama": kayit.get("siralama", "bilinmiyor"),
        "fiyat": guncel,
        "liste_fiyati": liste,
        "indirim_orani": indirim,
        "puan": puan,
        "puan_sayisi": puan_sayisi,
        "favori_sayisi": sosyal_kanit_sayisi(sosyal.get("favoriteCount")),
        "siparis_rozeti_min": sosyal_kanit_sayisi(sosyal.get("orderCount")),
        "siparis_rozeti_metin": sosyal.get("orderCount"),
        "reklam": bool(kayit.get("reklam", u.get("cardType") == "ADS")),
        "kampanyalar": [p.get("shortName") or p.get("name") for p in (u.get("promotions") or []) if p.get("shortName") or p.get("name")],
        "ozellikler": ozellik,
        "resmi_satici": u.get("hasOfficialSellerBadge"),
        "kargo_bedava": u.get("freeCargo"),
        "satici_id": u.get("merchantId"),
        "birim_fiyat_100": birim_fiyat_100(guncel, olcu),
    }
    return urun, anlik


def kayitlari_normalize(kayitlar: list[dict]) -> tuple[dict[int, dict], list[dict], int]:
    """Ürünleri ID'ye göre tekilleştirir. Aynı ürün birden çok kategoride çıkarsa en üst sıradaki tutulur.

    Dönüş: (ürünler, anlık görüntüler, atlanan kayıt sayısı)
    """
    urunler: dict[int, dict] = {}
    anliklar: dict[int, dict] = {}
    atlanan = 0
    for k in kayitlar:
        sonuc = kayit_normalize(k)
        if sonuc is None:
            atlanan += 1
            continue
        urun, anlik = sonuc
        mevcut = anliklar.get(urun["id"])
        if mevcut is None or (anlik["liste_sirasi"] or 10**9) < (mevcut["liste_sirasi"] or 10**9):
            anliklar[urun["id"]] = anlik
            urunler[urun["id"]] = urun
    return urunler, list(anliklar.values()), atlanan


def cerceve(urunler: dict[int, dict], anliklar: list[dict], reklam_dahil: bool = False):
    """Normalize edilmiş kayıtları, `services.dataset.aktif_veri` ile aynı kolonlarda DataFrame'e çevirir."""
    import pandas as pd

    A = pd.DataFrame(anliklar)
    U = pd.DataFrame(list(urunler.values())).rename(columns={"id": "urun_id"})
    df = A.merge(U[["urun_id", "ad", "marka", "yaprak_kategori", "bolge", "url", "birim", "birim_miktar", "paket_adedi",
                    "icerikler", "grup_id"]], on="urun_id", how="left")
    if not reklam_dahil:
        df = df[~df["reklam"]]
    for k in ["fiyat", "liste_fiyati", "indirim_orani", "puan", "puan_sayisi", "favori_sayisi", "siparis_rozeti_min",
              "birim_fiyat_100", "liste_sirasi", "birim_miktar"]:
        df[k] = pd.to_numeric(df[k], errors="coerce").astype("float64")
    return df.reset_index(drop=True)
