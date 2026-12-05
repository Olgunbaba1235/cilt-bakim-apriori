"""Trendyol kamu kategori sayfası toplayıcısı (robots.txt uyumlu).

Yöntem
  1. Tarama başında https://www.trendyol.com/robots.txt indirilir. Alınamazsa tarama BAŞLAMAZ.
  2. Her kategori için `https://www.trendyol.com/<slug>-x-c<ID>` ve sonraki sayfalar için `?pi=<n>`
     adresi oluşturulur. `sst` (sıralama) parametresi robots.txt'de yasak olduğu için KULLANILMAZ;
     Trendyol'un varsayılan "önerilen" sıralaması alınır. Bu sıra satış sırası DEĞİLDİR.
  3. Her URL istekten önce robots kurallarıyla denetlenir. Yasaksa o URL istenmez, hata kaydedilir ve
     tarama durdurulur.
  4. Sayfa HTML'ine gömülü `window["__single-search-result__PROPS"]` JSON'u ayıklanır.
  5. Sponsorlu kartlar (`cardType == "ADS"`) ham kayda `reklam=True` ile yazılır, analizde dışlanır.
  6. HTTP 403/429 gibi erişim engellerinde tarama durur; engel aşılmaya çalışılmaz.

Bu modül veritabanı bilmez; ham kayıtları ve tarama özetini döner.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import random
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ..categories import KATEGORILER, Kategori
from .robots import RobotsDenetcisi

TABAN_URL = "https://www.trendyol.com"
PROPS_ANAHTARI = 'window["__single-search-result__PROPS"]='
SAKLANAN_ALANLAR = [
    "id", "groupId", "name", "brand", "brandId", "category", "price", "ratingScore", "socialProof",
    "productCardAttributes", "promotions", "merchantId", "cardType", "hasOfficialSellerBadge",
    "freeCargo", "url", "variantValue",
]
ENGEL_KODLARI = {401, 403, 407, 429, 451, 503}


class SayfaYapisiHatasi(Exception):
    pass


@dataclass
class TaramaHatasi:
    url: str
    asama: str
    tur: str
    mesaj: str
    zaman: str = field(default_factory=lambda: dt.datetime.now(dt.timezone.utc).isoformat())


@dataclass
class TaramaSonucu:
    kaynak: str
    baslangic: str
    bitis: str | None = None
    durum: str = "running"          # success | partial | failed | blocked
    robots_uyumlu: bool = True
    planlanan_sayfa: int = 0
    basarili_sayfa: int = 0
    kayit_sayisi: int = 0
    hatalar: list[TaramaHatasi] = field(default_factory=list)
    ham_dosya: str | None = None
    ham_sha256: str | None = None
    parametreler: dict = field(default_factory=dict)

    @property
    def kapsama(self) -> float:
        return self.basarili_sayfa / self.planlanan_sayfa if self.planlanan_sayfa else 0.0

    def sozluk(self) -> dict:
        d = asdict(self)
        d["kapsama"] = self.kapsama
        return d


def props_ayikla(html: str) -> dict | None:
    """HTML içindeki PROPS JSON nesnesini parantez eşleştirerek çıkarır (dize içindeki `}` güvenli)."""
    bas = html.find(PROPS_ANAHTARI)
    if bas < 0:
        return None
    bas += len(PROPS_ANAHTARI)
    derinlik, tirnak, kacis = 0, False, False
    for i in range(bas, len(html)):
        c = html[i]
        if tirnak:
            if kacis:
                kacis = False
            elif c == "\\":
                kacis = True
            elif c == '"':
                tirnak = False
            continue
        if c == '"':
            tirnak = True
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
        raise SayfaYapisiHatasi("Sayfada ürün verisi (PROPS) bulunamadı.")
    veri = props.get("data") or {}
    if "products" not in veri:
        raise SayfaYapisiHatasi("PROPS içinde 'products' alanı yok (boş sonuç ya da sayfa yapısı değişti).")
    urunler = [{k: u[k] for k in SAKLANAN_ALANLAR if k in u} for u in veri["products"]]
    return urunler, {"toplam": veri.get("total"), "sayfa": veri.get("pageIndex")}


def sayfa_url(kat: Kategori, sayfa: int) -> str:
    return f"{TABAN_URL}{kat.yol}" + (f"?pi={sayfa}" if sayfa > 1 else "")


def topla(oturum, sayfa_sayisi: int, kategoriler: list[Kategori] | None = None, ajan: str = "DermaAI",
          bekleme: tuple[float, float] = (3.0, 6.0), ham_klasor: Path | None = None, gunluk=print,
          uyku=time.sleep) -> tuple[TaramaSonucu, list[dict]]:
    kategoriler = kategoriler or KATEGORILER
    zaman = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    sonuc = TaramaSonucu(kaynak="trendyol_public", baslangic=zaman,
                         planlanan_sayfa=sayfa_sayisi * len(kategoriler),
                         parametreler={"sayfa_sayisi": sayfa_sayisi, "siralama": "varsayilan (onerilen)",
                                       "kategoriler": [k.id for k in kategoriler]})
    kayitlar: list[dict] = []

    robots = RobotsDenetcisi(oturum, TABAN_URL, ajan)
    if robots.kurallar is None:
        sonuc.durum = "blocked"
        sonuc.hatalar.append(TaramaHatasi(f"{TABAN_URL}/robots.txt", "robots", "robots_yok", robots.hata or "bilinmiyor"))
        gunluk(f"✗ {robots.hata}. İzin doğrulanamadığı için tarama başlatılmadı.")
        sonuc.bitis = dt.datetime.now(dt.timezone.utc).isoformat()
        return sonuc, kayitlar

    durdur = engellendi = False
    for kat in kategoriler:
        if durdur:
            break
        gunluk(f"→ {kat.ad}")
        for sayfa in range(1, sayfa_sayisi + 1):
            url = sayfa_url(kat, sayfa)
            if not robots.izinli_mi(url):
                sonuc.hatalar.append(TaramaHatasi(url, "robots", "yasak_url", "robots.txt bu URL'ye izin vermiyor; istenmedi."))
                gunluk(f"  ✗ robots.txt izin vermiyor: {url}. Tarama durduruldu.")
                durdur = engellendi = True
                break
            try:
                yanit = oturum.get(url, headers={"User-Agent": ajan, "Accept-Language": "tr-TR,tr;q=0.9"}, timeout=25)
            except Exception as e:
                sonuc.hatalar.append(TaramaHatasi(url, "istek", type(e).__name__, str(e)[:300]))
                gunluk(f"  ✗ {kat.ad} s{sayfa}: bağlantı hatası")
                break
            if yanit.status_code in ENGEL_KODLARI:
                sonuc.hatalar.append(TaramaHatasi(url, "istek", f"HTTP {yanit.status_code}", "Erişim engellendi; aşılmaya çalışılmadı."))
                gunluk(f"  ✗ HTTP {yanit.status_code}: erişim engeli. Tarama durduruldu.")
                durdur = engellendi = True
                break
            if yanit.status_code != 200:
                sonuc.hatalar.append(TaramaHatasi(url, "istek", f"HTTP {yanit.status_code}", ""))
                break
            try:
                urunler, meta = sayfa_urunleri(yanit.text)
            except (SayfaYapisiHatasi, json.JSONDecodeError) as e:
                sonuc.hatalar.append(TaramaHatasi(url, "ayiklama", type(e).__name__, str(e)[:300]))
                gunluk(f"  ✗ {kat.ad} s{sayfa}: {e}")
                break
            if not urunler:
                break
            for sira, urun in enumerate(urunler, start=1):
                kayitlar.append({
                    "zaman": zaman, "kaynak_url": url, "siralama": "varsayilan",
                    "kategori_id": kat.id, "kategori": kat.ad, "sayfa": sayfa,
                    "sira": (sayfa - 1) * len(urunler) + sira, "kategori_toplam_urun": meta["toplam"],
                    "reklam": urun.get("cardType") == "ADS", "urun": urun,
                })
            sonuc.basarili_sayfa += 1
            gunluk(f"  ✓ {kat.ad} s{sayfa}: {len(urunler)} kart")
            uyku(random.uniform(*bekleme))

    sonuc.kayit_sayisi = len(kayitlar)
    if sonuc.basarili_sayfa == 0:
        sonuc.durum = "blocked" if engellendi else "failed"
    elif sonuc.basarili_sayfa < sonuc.planlanan_sayfa:
        sonuc.durum = "partial"
    else:
        sonuc.durum = "success"
    sonuc.bitis = dt.datetime.now(dt.timezone.utc).isoformat()
    if ham_klasor is not None and kayitlar:
        sonuc.ham_dosya, sonuc.ham_sha256 = ham_yaz(kayitlar, ham_klasor, "trendyol_public", zaman)
    return sonuc, kayitlar


def ham_yaz(kayitlar: list[dict], klasor: Path, kaynak: str, zaman: str) -> tuple[str, str]:
    klasor.mkdir(parents=True, exist_ok=True)
    yol = klasor / f"{zaman[:16].replace(':', '-')}_{kaynak}.jsonl"
    govde = "".join(json.dumps(k, ensure_ascii=False) + "\n" for k in kayitlar).encode("utf-8")
    yol.write_bytes(govde)
    return str(yol), hashlib.sha256(govde).hexdigest()
