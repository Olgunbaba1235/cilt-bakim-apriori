"""MaviAPI arama sonuçlarından KONTROLLÜ katalog örneği (pilot): sayfa başına 5 kredi, sert kredi sınırı, defterli bütçe.

Hiçbir alan uydurulmaz: yanıtta olmayan alan boş kalır. INCI/içerik, satış adedi ve stok MaviAPI aramasında doğrulanmadığından yazılmaz.
Çıktı, `licensed_file` şemasına uyan CSV baytlarıdır; mevcut kalite kapıları ve kaynak izi (`ingestion.dosya_etl`) aynen kullanılır.
Bu modül ağ çağrısını yalnız hazır bir `MaviApiSaglayici` ve verilen taşıma ile yapar."""
from __future__ import annotations

import csv
import datetime as dt
import io
import re

from . import market_data as md

LISTE_ANAHTARLARI = ("products", "items", "results", "data")
CSV_KOLONLARI = ("urun_id", "ad", "marka", "kategori", "fiyat", "liste_fiyati", "puan", "puan_sayisi", "url", "satici_id")


def _liste(govde: dict) -> list[dict]:
    for k in LISTE_ANAHTARLARI:
        if isinstance(govde.get(k), list):
            return [x for x in govde[k] if isinstance(x, dict)]
    return []


# Öncelikli kozmetik kategorileri: yazım/çoğul farklarını tek etikette birleştirir (Türkçe i/İ güvenli). Tanınmayan etiket yalnız temizlenir.
KATEGORI_ESLEME = (("güneş", "Güneş Kremi"), ("serum", "Yüz Serumu"), ("nemlendirici", "Nemlendirici"), ("temizle", "Yüz Temizleyici"),
                   ("yüz yıka", "Yüz Temizleyici"), ("şampuan", "Saç Bakım"), ("saç", "Saç Bakım"), ("vücut", "Vücut Bakım"), ("el krem", "El ve Ayak Bakım"),
                   ("ayak", "El ve Ayak Bakım"), ("dudak", "Dudak Bakım"))


def kategori_normalize(ad: str) -> str:
    temiz = " ".join(ad.split())
    kucuk = temiz.translate(str.maketrans("Iİ", "ıi")).casefold()
    for parca, etiket in KATEGORI_ESLEME:
        if parca in kucuk:
            return etiket
    return temiz


def kart_satiri(k: dict) -> dict | None:
    """Arama kartı → licensed_file satırı. Kimlik/ad/marka/kategori/geçerli fiyat yoksa None (uydurma yok)."""
    uid = k.get("id")
    uid = str(uid) if isinstance(uid, (int, str)) and not isinstance(uid, bool) else ""
    fiyat = k.get("price")
    if not re.fullmatch(r"\d{1,15}", uid) or not isinstance(fiyat, (int, float)) or isinstance(fiyat, bool) or not (0 < fiyat < 1e9):
        return None
    ad, marka, kat = (k.get(a) if isinstance(k.get(a), str) else "" for a in ("name", "brand", "category"))
    if not (ad.strip() and marka.strip() and kat.strip()):
        return None
    liste = k.get("original_price")
    liste = liste if isinstance(liste, (int, float)) and not isinstance(liste, bool) and liste >= fiyat else None
    puan, adet = k.get("rating"), k.get("rating_count")
    puan = puan if isinstance(puan, (int, float)) and not isinstance(puan, bool) and 0 <= puan <= 5 else None
    adet = adet if isinstance(adet, int) and not isinstance(adet, bool) and 0 <= adet < 2_000_000_000 else None
    url = k.get("url") if isinstance(k.get("url"), str) and k["url"].startswith("https://www.trendyol.com/") else ""
    return {"urun_id": uid, "ad": ad.strip()[:600], "marka": marka.strip()[:200], "kategori": kategori_normalize(kat)[:200], "fiyat": f"{fiyat:.2f}",
            "liste_fiyati": "" if liste is None else f"{liste:.2f}", "puan": "" if puan is None or adet is None else f"{puan:.2f}",
            "puan_sayisi": "" if adet is None else str(adet), "url": url,
            "satici_id": str(k["merchant_id"]) if isinstance(k.get("merchant_id"), int) and not isinstance(k.get("merchant_id"), bool) and k["merchant_id"] > 0 else ""}


def csv_bayt(satirlar: list[dict]) -> bytes:
    cikti = io.StringIO(newline="")
    w = csv.DictWriter(cikti, fieldnames=CSV_KOLONLARI, lineterminator="\n")
    w.writeheader()
    w.writerows(satirlar)
    return cikti.getvalue().encode("utf-8")


class KatalogSonucu:
    def __init__(self):
        self.satirlar: dict[str, dict] = {}
        self.atlanan = 0           # doğrulanamayan kart (alan eksik/geçersiz)
        self.varyant_tekrari = 0   # aynı ürün grubunun (group_id) ek varyantı: tekilleştirilir
        self._gruplar: set[str] = set()
        self.cagri = 0
        self.kredi = 0
        self.hatalar: list[str] = []
        self.sema_uyarilari: list[str] = []


def katalog_cek(saglayici: md.MaviApiSaglayici, sorgular: list[str], sayfa_basina_sorgu: int, simdi: dt.datetime,
                hedef_urun: int = 300) -> KatalogSonucu:
    """Her sorgu için en çok `sayfa_basina_sorgu` sayfa çeker; bütçe/hedef dolunca durur. Hazır değilse hiçbir istek atılmaz."""
    e = saglayici.eksikler()
    if e:
        raise md.SaglayiciHazirDegil("; ".join(e))
    if not (1 <= sayfa_basina_sorgu <= 10) or not 1 <= len(sorgular) <= 12 or not 1 <= hedef_urun <= 1000:
        raise ValueError("Sorgu sayısı 1–12, sorgu başına sayfa 1–10, hedef 1–1000 olmalıdır.")
    s = KatalogSonucu()
    for q in sorgular:
        q = q.strip()[:80]
        for sayfa in range(1, sayfa_basina_sorgu + 1):
            if len(s.satirlar) >= hedef_urun:
                return s
            try:
                saglayici.butce.harca(saglayici.kredi_basina, simdi)
            except md.ButceAsildi:
                s.hatalar.append("kredi sınırı doldu")
                return s
            s.cagri += 1
            s.kredi += saglayici.kredi_basina
            satir_defter = getattr(saglayici.butce, "son_satir", None)
            try:
                durum, govde = saglayici._tasima("GET", saglayici.ARAMA, saglayici.basliklar(), {"q": q, "page": sayfa})
            except Exception as exc:
                s.hatalar.append(f"{type(exc).__name__}")
                if satir_defter is not None:
                    satir_defter.durum = "hata"
                break
            if satir_defter is not None:
                satir_defter.durum = "ok" if durum == 200 else "hata"
            if durum != 200:
                s.hatalar.append(f"HTTP {durum}")
                break
            kartlar = _liste(govde)
            if not kartlar:
                s.sema_uyarilari.append("yanıtta ürün listesi bulunamadı (şema doğrulanmalı)")
                break
            for k in kartlar:
                if k.get("sponsored") is True:
                    continue                                   # reklam kartı organik katalog sayılmaz
                satir = kart_satiri(k)
                if satir is None:
                    s.atlanan += 1
                elif satir["urun_id"] in s.satirlar:
                    continue
                else:
                    grup = k.get("group_id")
                    grup = str(grup) if isinstance(grup, (int, str)) and not isinstance(grup, bool) and str(grup) else None
                    if grup and grup in s._gruplar:
                        s.varyant_tekrari += 1
                        continue
                    if grup:
                        s._gruplar.add(grup)
                    s.satirlar[satir["urun_id"]] = satir
            if govde.get("has_next") is False:
                break
    return s


def katalog_aktar(s, saglayici: md.MaviApiSaglayici, sorgular: list[str], sayfa_basina_sorgu: int, simdi: dt.datetime, hedef_urun: int = 300):
    """Katalog çek → doğrula → lisanslı dosya hattından (kalite kapıları, kaynak izi, idempotans) aktar. (KatalogSonucu, Tarama|None) döner."""
    from ..services import ingestion
    from . import licensed_file
    r = katalog_cek(saglayici, sorgular, sayfa_basina_sorgu, simdi, hedef_urun)
    if not r.satirlar:
        return r, None
    sonuc, kayitlar = licensed_file.oku_icerik(csv_bayt(list(r.satirlar.values())), "maviapi.csv", "MaviAPI (resmi olmayan Trendyol veri API'si)",
                                               "MaviAPI hesap koşulları; kaynak site izinleri kullanıcı beyanıyla doğrulandı", simdi.isoformat())
    return r, ingestion.dosya_etl(s, sonuc, kayitlar)
