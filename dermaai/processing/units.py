"""Ürün adından hacim/ağırlık ve paket adedi çıkarımı, birim fiyat hesabı."""
from __future__ import annotations

import re
from dataclasses import dataclass

_SAYI = r"(\d+(?:[.,]\d+)?)"
_BIRIM = r"(ml|mL|ML|Ml|lt|LT|Lt|l|L|gr|GR|Gr|g|G|kg|KG|Kg)"
_COKLU = re.compile(rf"(\d+)\s*[xX×]\s*{_SAYI}\s*{_BIRIM}\b")
_TEK = re.compile(rf"{_SAYI}\s*{_BIRIM}\b")
_PAKET = re.compile(r"\b(\d{1,2})\s*(?:'|’)?\s*(?:li|lı|lu|lü|adet|Lİ|LI|LU|LÜ|ADET)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Olcu:
    birim_miktar: float     # tek ürünün miktarı (ml ya da g)
    birim: str              # "ml" | "g"
    paket_adedi: int
    toplam: float           # paket toplamı (ml ya da g)


def _cevir(sayi: str, birim: str) -> tuple[float, str]:
    deger = float(sayi.replace(",", "."))
    b = birim.lower()
    if b in ("lt", "l"):
        return deger * 1000, "ml"
    if b == "kg":
        return deger * 1000, "g"
    if b == "ml":
        return deger, "ml"
    return deger, "g"


def olcu_bul(ad: str | None) -> Olcu | None:
    """Ürün adından ölçü çıkarır. Belirsizse (farklı ürünlerden oluşan set gibi) None döner."""
    if not ad:
        return None
    m = _COKLU.search(ad)
    if m:
        adet = int(m.group(1))
        miktar, birim = _cevir(m.group(2), m.group(3))
        if 1 <= adet <= 24 and miktar > 0:
            return Olcu(miktar, birim, adet, miktar * adet)
    eslesmeler = [_cevir(s, b) for s, b in _TEK.findall(ad)]
    eslesmeler = [(m_, b) for m_, b in eslesmeler if m_ > 0]
    if not eslesmeler:
        return None
    farkli = {e for e in eslesmeler}
    if len(farkli) > 1 and "+" in ad:
        return None  # "Serum 20ml + Krem 5ml" gibi karma setler: birim fiyat anlamsız
    if len({b for _, b in eslesmeler}) > 1:
        return None
    miktar, birim = eslesmeler[-1]
    adet = 1
    p = _PAKET.search(ad)
    if p and 2 <= int(p.group(1)) <= 12:
        adet = int(p.group(1))
    return Olcu(miktar, birim, adet, miktar * adet)


def birim_fiyat_100(fiyat: float | None, olcu: Olcu | None) -> float | None:
    if fiyat is None or olcu is None or olcu.toplam <= 0:
        return None
    return round(fiyat / olcu.toplam * 100, 2)
