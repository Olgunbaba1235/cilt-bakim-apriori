"""Trendyol kategori kayıtları ve bakım bölgesi eşlemesi.

Kategori ID'leri Trendyol "Cilt Bakımı" (c85) ağacından alınmıştır (4 Aralık 2026).
Trendyol bazı bölgeleri birleşik listeler (El & Ayak, Banyo & Duş). Bu bölgeler, ürünün
yaprak kategorisine bakılarak ayrıştırılır.
"""
from __future__ import annotations

from dataclasses import dataclass

BOLGELER = ["Yüz", "Göz Çevresi", "Dudak", "Vücut", "Güneş Koruma", "El", "Ayak", "Banyo", "Duş",
            "Bakım Yağları", "Bakım Setleri"]


@dataclass(frozen=True)
class Kategori:
    id: int
    ad: str
    varsayilan_bolge: str
    yol: str


KATEGORILER: list[Kategori] = [
    Kategori(143992, "Yüz Bakım", "Yüz", "/yuz-bakim-x-c143992"),
    Kategori(101380, "Göz Bakımı", "Göz Çevresi", "/goz-bakimi-x-c101380"),
    Kategori(143835, "Güneş Ürünü", "Güneş Koruma", "/gunes-urunu-x-c143835"),
    Kategori(1204, "Vücut Bakım", "Vücut", "/vucut-bakimi-x-c1204"),
    Kategori(104064, "El & Ayak Bakımı", "El", "/el-ve-ayak-bakimi-x-c104064"),
    Kategori(103107, "Banyo & Duş Ürünleri", "Duş", "/banyo-dus-urunleri-x-c103107"),
    Kategori(143755, "Cilt Bakım Yağları", "Bakım Yağları", "/cilt-bakim-yaglari-x-c143755"),
    Kategori(101383, "Cilt Bakım Seti", "Bakım Setleri", "/cilt-bakim-seti-x-c101383"),
]
KATEGORI_ID = {k.id: k for k in KATEGORILER}

# (yaprak kategori adında geçen ifade, bölge): sıra önemlidir, ilk eşleşen kazanır
_YAPRAK_KURALLARI: list[tuple[str, str]] = [
    ("dudak", "Dudak"),
    ("göz", "Göz Çevresi"),
    ("kirpik", "Göz Çevresi"),
    ("kaş", "Göz Çevresi"),
    ("güneş", "Güneş Koruma"),
    ("bronzlaştırıcı", "Güneş Koruma"),
    ("bronzlaştırıcı", "Güneş Koruma"),
    ("ayak", "Ayak"),
    ("topuk", "Ayak"),
    ("pedikür", "Ayak"),
    ("el kremi", "El"),
    ("el bakım", "El"),
    ("tırnak", "El"),
    ("manikür", "El"),
    ("duş", "Duş"),
    ("banyo", "Banyo"),
    ("sabun", "Banyo"),
    ("kese", "Banyo"),
    ("lif", "Banyo"),
    ("vücut", "Vücut"),
    ("selülit", "Vücut"),
    ("çatlak", "Vücut"),
    ("bakım yağı", "Bakım Yağları"),
    ("cilt bakım seti", "Bakım Setleri"),
]


def bolge_bul(nav_kategori_id: int | None, yaprak_kategori: str | None) -> str:
    ad = (yaprak_kategori or "").lower()
    for anahtar, bolge in _YAPRAK_KURALLARI:
        if anahtar in ad:
            return bolge
    kat = KATEGORI_ID.get(nav_kategori_id) if nav_kategori_id is not None else None
    return kat.varsayilan_bolge if kat else "Diğer"
