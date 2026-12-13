"""Sağlayıcı ürünlerini satıcı SKU'larına ve platform kategorilerine eşleştirme (açıklanabilir, güven puanlı)."""
from __future__ import annotations

import re

from .market_data import _ascii

STOP = {"ml", "gr", "g", "adet", "ve", "ile", "için", "the", "cilt", "bakım", "krem"}


def _jeton(s: str, cikar: set[str] | None = None) -> set[str]:
    metin = re.sub(r"(\d)([a-zğüşıöç])", r"\1 \2", _ascii(s or ""))   # "50ml" -> "50 ml"
    metin = re.sub(r"\b\d+\s*[x*]\s*\d+(?:[.,]\d+)?\s*[a-z]+\b|\b\d+(?:[.,]\d+)?\s*(?:ml|cl|lt|mg|gr|gram|kg|g|adet)\b", " ", metin)   # ölçü ayrıca doğrulanır
    return {t for t in re.split(r"\s+", metin) if len(t) > 1 and t not in STOP and t not in (cikar or set())}


# Ölçü birimleri: yalnız AYNI sınıftaki birimler birbirine dönüştürülür. ml ile g (hacim/ağırlık) ASLA eşdeğer sayılmaz.
_BIRIM = {"ml": ("hacim", 1.0), "cl": ("hacim", 10.0), "lt": ("hacim", 1000.0), "l": ("hacim", 1000.0),
          "g": ("agirlik", 1.0), "gr": ("agirlik", 1.0), "gram": ("agirlik", 1.0), "kg": ("agirlik", 1000.0), "mg": ("agirlik", 0.001),
          "adet": ("adet", 1.0), "li": ("adet", 1.0), "lu": ("adet", 1.0)}
_MIKTAR = re.compile(r"(?:(\d+)\s*[x*]\s*)?(\d+(?:[.,]\d+)?)\s*(ml|cl|lt|l|mg|gr|gram|kg|g|adet)\b")


def miktar(ad: str | None) -> tuple[str, float] | None:
    """Ürün adındaki ilk ölçüyü (sınıf, taban birimde toplam miktar) döndürür. '2x50 ml' → ('hacim', 100). Bulunamazsa None."""
    m = _MIKTAR.search((ad or "").lower().replace(",", "."))
    if not m:
        return None
    sinif, carpan = _BIRIM[m.group(3)]
    return sinif, round(float(m.group(2)) * carpan * (int(m.group(1)) if m.group(1) else 1), 4)


def miktar_uyumu(a: str | None, b: str | None) -> tuple[bool, float, str | None]:
    """(uyumlu_mu, güven_çarpanı, uyarı). Bilinen ölçüler farklı sınıf veya değerdeyse uyumsuz; biri bilinmiyorsa güven düşer."""
    ma, mb = miktar(a), miktar(b)
    if ma is None and mb is None:
        return True, 1.0, None
    if ma is None or mb is None:
        return True, 0.85, "Ölçü yalnız bir üründe yazıyor; paket boyutu doğrulanamadı"
    if ma[0] != mb[0]:
        return False, 0.0, f"Ölçü birimi uyumsuz ({ma[0]} ≠ {mb[0]}); dönüştürülemez"
    if abs(ma[1] - mb[1]) > 0.01 * max(ma[1], mb[1]):
        return False, 0.0, f"Paket boyutu farklı ({ma[1]:g} ≠ {mb[1]:g})"
    return True, 1.0, None


def _kategori_uyumu(a: str | None, b: str | None) -> tuple[bool, float, str | None]:
    """Yaprak kategori jetonları hiç kesişmiyorsa farklı ürün grubudur. Biri yoksa güven hafif düşer."""
    if not a or not b:
        return True, 0.95, None if not (a or b) else "Kategori yalnız bir tarafta var"
    ya, yb = (_jeton(re.split(r"[>/|,]", x)[-1]) for x in (a, b))
    tum_a, tum_b = _jeton(a), _jeton(b)
    if ya & yb or tum_a & tum_b:
        return True, 1.0, None
    return False, 0.0, "Kategori farklı"


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def sku_eslestir(gozlem_anahtarlari: dict[str, dict], satici_urunleri: list[dict], min_guven: float = 0.75) -> list[dict]:
    """`gozlem_anahtarlari`: {urun_anahtari: {ad, marka}}; `satici_urunleri`: [{barkod, urun_adi, marka}].

    Kural sırası: 1) `gtin:` anahtarı barkodla birebir → güven 1.0 (kesin). 2) Aynı marka + ad jeton benzerliği ≥ eşik
    (güven = benzerlik; 'olasi' etiketi, otomatik kullanılmaz, onay gerektirir). Eşik altı eşleşme döndürülmez."""
    # Not: gtin eşitliği kesindir; ölçü/kategori kontrolü yalnız ad benzerliği yoluna uygulanır.
    barkodlar = {str(u["barkod"]): u for u in satici_urunleri if u.get("barkod")}
    sonuc = []
    for anahtar, g in gozlem_anahtarlari.items():
        if anahtar.startswith("gtin:") and anahtar[5:] in barkodlar:
            sonuc.append({"urun_anahtari": anahtar, "barkod": anahtar[5:], "guven": 1.0, "tur": "kesin", "neden": "barkod eşit"})
            continue
        marka_j = _jeton(g.get("marka") or "")
        ja = _jeton(g.get("ad") or "", marka_j)
        en = None
        for u in satici_urunleri:
            if g.get("marka") and u.get("marka") and _ascii(g["marka"]) != _ascii(u["marka"]):
                continue
            b = _jaccard(ja, _jeton(u.get("urun_adi") or "", marka_j | _jeton(u.get("marka") or "")))
            if b < min_guven:
                continue
            m_ok, m_k, m_uyari = miktar_uyumu(g.get("ad"), u.get("urun_adi"))
            k_ok, k_k, k_uyari = _kategori_uyumu(g.get("kategori"), u.get("kategori"))
            if not (m_ok and k_ok):
                continue
            skor = b * m_k * k_k
            if skor >= min_guven and (en is None or skor > en[0] or (skor == en[0] and str(u["barkod"]) < en[1])):
                en = (skor, str(u["barkod"]), [x for x in (m_uyari, k_uyari) if x])
        if en:
            sonuc.append({"urun_anahtari": anahtar, "barkod": en[1], "guven": round(en[0], 2), "tur": "olasi", "uyarilar": en[2],
                          "neden": "marka eşit, ad benzerliği" + (", ölçü ve kategori kontrolü" if not en[2] else "")})
    return sonuc


def kategori_esle(saglayici_kategorisi: str | None, bilinen: list[str], min_guven: float = 0.5) -> dict:
    """Sağlayıcı kategori yolunu ('Kozmetik > Cilt Bakımı > Serum') bilinen yaprak kategorilerden birine eşler."""
    if not saglayici_kategorisi:
        return {"kategori": None, "guven": 0.0, "neden": "kategori yok"}
    parcalar = [p for p in re.split(r"[>/|,]", saglayici_kategorisi) if p.strip()]
    yaprak = _jeton(parcalar[-1]) if parcalar else set()
    tum = _jeton(saglayici_kategorisi)
    en = (0.0, None)
    for k in sorted(bilinen):
        kj = _jeton(k)
        skor = max(_jaccard(yaprak, kj), 0.8 * _jaccard(tum, kj)) if kj else 0.0
        if skor > en[0]:
            en = (skor, k)
    return ({"kategori": en[1], "guven": round(en[0], 2), "neden": "yaprak kategori jeton benzerliği"} if en[0] >= min_guven
            else {"kategori": None, "guven": round(en[0], 2), "neden": "yeterli benzerlik yok"})
