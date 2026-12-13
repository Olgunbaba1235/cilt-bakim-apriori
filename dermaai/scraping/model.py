"""Platformlardan bağımsız ortak ürün gözlemi, sayı/fiyat ayrıştırma ve veri kalite skoru.

Kural: kaynakta olmayan alan None kalır (uydurulmaz, tahmin edilmez). Satış adedi/ciro alanı bilerek YOKTUR."""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field

FIYAT_ALT, FIYAT_UST = 1.0, 100_000.0      # TL; bunun dışı veri hatası sayılır, fiyat boş bırakılır


@dataclass
class UrunGozlemi:
    platform: str
    platform_urun_id: str
    url: str
    zaman: str                                   # ISO-8601 UTC, toplama anı
    ad: str | None = None
    marka: str | None = None
    kategori_yolu: list[str] = field(default_factory=list)
    fiyat: float | None = None
    onceki_fiyat: float | None = None
    indirim_orani: float | None = None           # yüzde; yalnız önceki fiyat > güncel fiyat ise
    para_birimi: str | None = None
    stok_durumu: str | None = None               # stokta | tukendi | None (bilinmiyor)
    barkod: str | None = None                    # yalnız geçerli GTIN (sağlama basamağı doğrulanmış)
    miktar_metni: str | None = None
    ozellikler: dict[str, str] = field(default_factory=dict)
    inci: str | None = None
    puan: float | None = None
    degerlendirme_sayisi: int | None = None
    satici_adi: str | None = None
    satici_puani: float | None = None
    satici_teklifleri: list[dict] = field(default_factory=list)
    yorum_ozeti: dict | None = None              # yalnız toplu tema/duygu özeti; ham yorum metni ve yazar SAKLANMAZ
    kaynak_ozet: str | None = None               # ham HTML SHA-256 (ham sayfa saklanmaz)
    uyarilar: list[str] = field(default_factory=list)
    kalite: float = 0.0

    def sozluk(self) -> dict:
        return asdict(self)


def kucuk(s: str) -> str:
    """Python'un 'İ'.lower() sonucu ('i' + birleştirici nokta) anahtar eşleşmelerini bozar; 'İ' önce 'i' yapılır."""
    return s.replace("İ", "i").lower()


def tr_sayi(metin: str | float | int | None) -> float | None:
    """'1.299,90 TL' → 1299.9; '1299.90' → 1299.9; '1,299.90' → 1299.9; '₺49' → 49. Belirsizse None."""
    if metin is None or isinstance(metin, bool):
        return None
    if isinstance(metin, (int, float)):
        return float(metin)
    t = re.sub(r"[^\d.,]", "", str(metin))
    if not t or not re.search(r"\d", t):
        return None
    if "," in t and "." in t:
        ondalik = "," if t.rfind(",") > t.rfind(".") else "."
        t = t.replace("." if ondalik == "," else ",", "").replace(ondalik, ".")
    elif "," in t:
        t = t.replace(",", ".") if re.fullmatch(r"\d+,\d{1,2}", t) else t.replace(",", "")
    elif t.count(".") > 1 or re.fullmatch(r"\d{1,3}\.\d{3}", t):
        t = t.replace(".", "")                   # '1.299' → binlik ayıracı (TL fiyatlarında 3 haneli ondalık yok)
    try:
        return float(t)
    except ValueError:
        return None


def fiyat_dogrula(v: float | None, uyarilar: list[str], alan: str = "fiyat") -> float | None:
    if v is None:
        return None
    if not (FIYAT_ALT <= v <= FIYAT_UST):
        uyarilar.append(f"{alan} makul aralık dışında ({v:g}); boş bırakıldı")
        return None
    return round(v, 2)


def gtin_gecerli(deger: str | None) -> str | None:
    """GTIN-8/12/13/14 sağlama basamağı doğruysa rakamları döndürür, yoksa None (hatalı barkod eşleştirmeyi bozar)."""
    if not deger:
        return None
    d = re.sub(r"\D", "", str(deger))
    if len(d) not in (8, 12, 13, 14) or len(set(d)) == 1:
        return None
    toplam = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(d[:-1])))
    return d if (10 - toplam % 10) % 10 == int(d[-1]) else None


def indirim(fiyat: float | None, onceki: float | None) -> tuple[float | None, float | None]:
    """(önceki, indirim %) — önceki fiyat güncelden büyük değilse ikisi de None (sahte indirim üretilmez)."""
    if fiyat and onceki and onceki > fiyat:
        return onceki, round((onceki - fiyat) / onceki * 100, 1)
    return None, None


def ozet(html: str) -> str:
    return hashlib.sha256(html.encode("utf-8", "replace")).hexdigest()


# Alan ağırlıkları (toplam 100): fiyat ve kimlik alanları ağır basar. Eksik alan puan düşürür, değer uydurulmaz.
AGIRLIK = {"ad": 15, "marka": 10, "fiyat": 25, "kategori_yolu": 10, "barkod": 10, "puan": 5, "degerlendirme_sayisi": 5,
           "stok_durumu": 5, "satici_adi": 5, "miktar_metni": 5, "inci": 5}


def kalite_skoru(g: UrunGozlemi) -> float:
    puan = sum(a for alan, a in AGIRLIK.items() if getattr(g, alan))
    return float(max(0, puan - 5 * len(g.uyarilar)))


def doluluk(g: UrunGozlemi) -> dict[str, bool]:
    return {alan: bool(getattr(g, alan)) for alan in AGIRLIK}
