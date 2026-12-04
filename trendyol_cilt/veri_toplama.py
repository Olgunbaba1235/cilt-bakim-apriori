"""1) VERİ ÇEKME: Trendyol kategori sayfalarından ürün verisi toplar.

Yöntem
------
Trendyol kategori sayfaları (ör. /vucut-bakimi-x-c1204) sunucu tarafında oluşturulur ve HTML'in
içinde `window["__single-search-result__PROPS"] = {...}` adlı bir JSON nesnesi bulunur. Bu nesnede
sayfadaki 36 ürünün fiyatı, puanı, değerlendirme ve favori sayısı, alt kategorisi, kampanyaları ve
cilt tipi gibi özellikleri yer alır. Toplayıcı şu adımları izler:

  1. `requests` ile kategori sayfasını `?sst=BEST_SELLER&pi=<sayfa>` parametreleriyle ister
     (en çok satan sıralaması reklamsızdır, ürünün listedeki sırası satış sırası olarak kullanılır).
  2. HTML içinde PROPS nesnesini bulur ve parantez eşleştirerek JSON'u ayıklar (BeautifulSoup gerekmez).
  3. Her ürünü zaman damgası, kategori ve sıra bilgisiyle tek satır JSON (JSONL) olarak
     `veri/ham/<zaman>.jsonl` dosyasına yazar. Ham veri hiç değiştirilmez; işleme ayrı adımdır.

Nezaket kuralları: robots.txt kategori sayfalarına izin verir (arama /sr ve ürün detay alt sayfaları
yasaktır, bunlara gidilmez). İstekler arasında 2-4 sn beklenir, varsayılan olarak kategori başına
5 sayfa (180 ürün) çekilir. Kişisel veri (kullanıcı yorumu, isim vb.) toplanmaz.

Kullanım:
    python -m trendyol_cilt.veri_toplama --sayfa 5
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import random
import time
from pathlib import Path

import requests

from . import HAM_KLASOR
from .kategoriler import KATEGORILER

TABAN_URL = "https://www.trendyol.com"
PROPS_ANAHTARI = 'window["__single-search-result__PROPS"]='
BASLIKLAR = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "tr-TR,tr;q=0.9",
}
SAKLANAN_ALANLAR = [
    "id", "groupId", "name", "brand", "brandId", "category", "price", "ratingScore", "socialProof",
    "productCardAttributes", "promotions", "merchantId", "cardType", "hasOfficialSellerBadge",
    "freeCargo", "url", "stripBadge", "tagDetails", "variantValue",
]


class ToplamaHatasi(Exception):
    pass


def props_ayikla(html: str) -> dict | None:
    """HTML içindeki PROPS JSON nesnesini parantez eşleştirerek çıkarır."""
    bas = html.find(PROPS_ANAHTARI)
    if bas < 0:
        return None
    bas += len(PROPS_ANAHTARI)
    derinlik, tirnak_ici, kacis = 0, False, False
    for i in range(bas, len(html)):
        c = html[i]
        if tirnak_ici:
            if kacis:
                kacis = False
            elif c == "\\":
                kacis = True
            elif c == '"':
                tirnak_ici = False
            continue
        if c == '"':
            tirnak_ici = True
        elif c == "{":
            derinlik += 1
        elif c == "}":
            derinlik -= 1
            if derinlik == 0:
                return json.loads(html[bas:i + 1])
    return None


def sayfa_urunleri(html: str) -> tuple[list[dict], dict]:
    props = props_ayikla(html)
    if props is None:
        raise ToplamaHatasi("Sayfada ürün verisi (PROPS) bulunamadı; sayfa yapısı değişmiş ya da istek engellenmiş olabilir.")
    veri = props.get("data", {})
    urunler = [{k: u[k] for k in SAKLANAN_ALANLAR if k in u} for u in veri.get("products", [])]
    meta = {"toplam": veri.get("total"), "sayfa": veri.get("pageIndex"), "siralama": veri.get("sortValue")}
    return urunler, meta


def kategori_topla(oturum: requests.Session, kategori: tuple, sayfa_sayisi: int, zaman: str,
                   bekleme=(2.0, 4.0), gunluk=print) -> list[dict]:
    kat_id, kat_ad, bolge, yol = kategori
    satirlar = []
    for sayfa in range(1, sayfa_sayisi + 1):
        url = f"{TABAN_URL}{yol}?sst=BEST_SELLER&pi={sayfa}"
        try:
            yanit = oturum.get(url, headers=BASLIKLAR, timeout=20)
        except requests.RequestException as e:
            gunluk(f"  ✗ {kat_ad} s{sayfa}: bağlantı hatası ({type(e).__name__})")
            break
        if yanit.status_code != 200:
            gunluk(f"  ✗ {kat_ad} s{sayfa}: HTTP {yanit.status_code}")
            break
        try:
            urunler, meta = sayfa_urunleri(yanit.text)
        except ToplamaHatasi as e:
            gunluk(f"  ✗ {kat_ad} s{sayfa}: {e}")
            break
        if not urunler:
            break
        for sira, urun in enumerate(urunler, start=1):
            satirlar.append({
                "zaman": zaman, "kategori_id": kat_id, "kategori": kat_ad, "bolge": bolge,
                "sayfa": sayfa, "sira": (sayfa - 1) * len(urunler) + sira,
                "kategori_toplam_urun": meta["toplam"], "urun": urun,
            })
        gunluk(f"  ✓ {kat_ad} s{sayfa}: {len(urunler)} ürün")
        time.sleep(random.uniform(*bekleme))
    return satirlar


def topla(sayfa_sayisi: int = 5, kategoriler=None, cikti_klasoru: Path = HAM_KLASOR, gunluk=print) -> Path | None:
    kategoriler = kategoriler or KATEGORILER
    zaman = dt.datetime.now().strftime("%Y-%m-%dT%H:%M")
    cikti_klasoru.mkdir(parents=True, exist_ok=True)
    tum = []
    with requests.Session() as oturum:
        for kat in kategoriler:
            gunluk(f"→ {kat[1]}")
            tum.extend(kategori_topla(oturum, kat, sayfa_sayisi, zaman, gunluk=gunluk))
    if not tum:
        gunluk("Hiç ürün toplanamadı.")
        return None
    yol = cikti_klasoru / f"{zaman.replace(':', '-')}.jsonl"
    with open(yol, "w", encoding="utf-8") as f:
        for s in tum:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    gunluk(f"{len(tum)} satır yazıldı: {yol}")
    return yol


def main():
    ap = argparse.ArgumentParser(description="Trendyol cilt bakımı kategori verisi toplayıcı")
    ap.add_argument("--sayfa", type=int, default=5, help="Kategori başına sayfa sayısı (1 sayfa = 36 ürün)")
    args = ap.parse_args()
    topla(args.sayfa)


if __name__ == "__main__":
    main()
