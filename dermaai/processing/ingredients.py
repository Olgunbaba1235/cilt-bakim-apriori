"""Ürün adından aktif içerik/bileşen tespiti.

Kaynak yalnız ürün adıdır (Trendyol liste kartında içerik listesi yoktur). Adında geçmeyen içerik
tespit edilemez; bu nedenle sonuçlar "adında belirtilen içerik" olarak sunulmalıdır.
"""
from __future__ import annotations

import re

ICERIKLER: dict[str, str] = {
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
    "Traneksamik Asit": r"tranexam|traneksam",
    "Gliserin": r"gliserin|glycerin",
    "SPF / Güneş Filtresi": r"spf ?\d+|\bspf\b",
}
_DESENLER = {ad: re.compile(d, re.IGNORECASE) for ad, d in ICERIKLER.items()}


def icerikleri_bul(ad: str | None) -> list[str]:
    return [k for k, d in _DESENLER.items() if d.search(ad or "")]
