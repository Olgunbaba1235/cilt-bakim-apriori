"""Lisanslı CSV/XLSX dosya sağlayıcısı. Ağ isteği atmaz, veritabanı bilmez.

Zorunlu kolonlar: urun_id (Trendyol contentId), ad, marka, kategori, fiyat
İsteğe bağlı:     liste_fiyati, puan, puan_sayisi, url, inci (noktalı virgülle ayrılmış tam INCI listesi)
Sayılar nokta ondalıklı yazılır (ör. 249.90). Boş hücre = bilinmiyor (0 değil).

Dosyanın tedarikçisi, lisans/sözleşme referansı ve verinin toplandığı tarih zorunludur ve taramayla saklanır.
Bu modül verinin gerçekliğini kanıtlayamaz; beyan içe aktaranın sorumluluğundadır. Sentetik ya da elle
üretilmiş veri bu yolla aktarılmamalıdır.
"""
from __future__ import annotations

import csv
import json
import datetime as dt
import hashlib
import io
import zipfile
from pathlib import Path
from xml.etree.ElementTree import ParseError

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from ..collectors.trendyol_public import TABAN_URL, TaramaHatasi, TaramaSonucu

KAYNAK = "licensed_file"
ZORUNLU = ("urun_id", "ad", "marka", "kategori", "fiyat")
_HATA_LIMITI = 50
DOSYA_LIMITI = 5 * 1024 * 1024
_SATIR_LIMITI = 20000
_KOLON_LIMITI = 64


def _metin(deger, sinir: int) -> str:
    sonuc = str(deger).strip() if deger is not None else ""
    if len(sonuc) > sinir or "\x00" in sonuc:
        raise ValueError("Metin alanı sınırı aşıyor ya da geçersiz karakter içeriyor.")
    return sonuc


def _sayi(satir: dict, alan: str) -> float | None:
    v = _metin(satir.get(alan), 32)
    if not v:
        return None
    try:
        x = float(v)
    except ValueError:
        raise ValueError(f"{alan} geçersiz") from None
    if not (0 <= x < 1e12) or alan == "puan" and x > 5 or alan == "puan_sayisi" and (not x.is_integer() or x > 2147483647):
        raise ValueError(f"{alan} geçersiz")
    return x


def _satirlar(govde: bytes, bicim: str):
    if bicim == "csv":
        yield from csv.reader(io.StringIO(govde.decode("utf-8-sig"), newline=""), strict=True)
        return
    with zipfile.ZipFile(io.BytesIO(govde)) as arsiv:
        dosyalar = arsiv.infolist()
        if len(dosyalar) > 200 or sum(item.file_size for item in dosyalar) > 32 * 1024 * 1024:
            raise ValueError("Excel arşivi açılmış boyut sınırını aşıyor.")
    kitap = load_workbook(io.BytesIO(govde), read_only=True, data_only=False, keep_links=False)
    try:
        sayfa = kitap.worksheets[0]
        if (sayfa.max_column or 0) > _KOLON_LIMITI:
            raise ValueError("Excel kolon sınırı aşıldı.")
        for satir in sayfa.iter_rows(max_col=_KOLON_LIMITI):
            yield [None if hucre.value is None else hucre if hucre.data_type in {"f", "e"} else hucre.value for hucre in satir]
    finally:
        kitap.close()


def oku_icerik(govde: bytes, ad: str, kaynak_adi: str, lisans: str, veri_tarihi: str) -> tuple[TaramaSonucu, list[dict]]:
    kaynak_adi, lisans = _metin(kaynak_adi, 200), _metin(lisans, 200)
    if not kaynak_adi or not lisans:
        raise ValueError("Veri tedarikçisi ve lisans/sözleşme referansı zorunludur.")
    zaman = dt.datetime.fromisoformat(veri_tarihi)
    zaman = (zaman if zaman.tzinfo else zaman.replace(tzinfo=dt.timezone.utc)).astimezone(dt.timezone.utc)
    if zaman > dt.datetime.now(dt.timezone.utc):
        raise ValueError("Veri tarihi gelecekte olamaz.")
    bicim = Path(ad).suffix.lower().lstrip(".")
    if bicim not in {"csv", "xlsx"} or len(govde) > DOSYA_LIMITI:
        raise ValueError("5 MiB sınırı içinde CSV veya XLSX dosyası gerekir.")
    kayitlar, hatalar, toplam = [], [], 0
    bozuk = False
    satirlar = _satirlar(govde, bicim)
    try:
        baslik = [_metin(v, 100).lower() for v in next(satirlar, [])]
        dolu = [alan for alan in baslik if alan]
        if len(baslik) > _KOLON_LIMITI or len(dolu) != len(set(dolu)):
            raise ValueError("Dosya başlığı tekrarlı veya kolon sınırını aşıyor.")
        if eksik := [k for k in ZORUNLU if k not in baslik]:
            raise ValueError(f"Eksik kolon: {', '.join(eksik)}")
        for no, satir in enumerate(satirlar, start=2):
            if no > _SATIR_LIMITI + 1:
                raise ValueError("Dosya satır sınırını aşıyor.")
            if all(v in (None, "") for v in satir):
                continue
            toplam += 1
            try:
                if len(satir) > len(baslik) or any(getattr(v, "data_type", None) in {"f", "e"} for v in satir):
                    raise ValueError("Beklenmeyen kolon, formül veya hata hücresi.")
                urun = _urun(dict(zip(baslik, satir)))
            except ValueError as e:
                if len(hatalar) < _HATA_LIMITI:
                    hatalar.append(TaramaHatasi(f"Satır {no}", "ayiklama", "gecersiz_satir", str(e)))
                continue
            kayitlar.append({"zaman": zaman.isoformat(), "sira": None, "siralama": "lisansli dosya", "reklam": False,
                             "inci_beyan": urun.pop("inci_beyan"), "urun": urun})
    except (ValueError, csv.Error, zipfile.BadZipFile, InvalidFileException, ParseError, KeyError, IndexError) as e:
        bozuk = True
        mesaj = str(e) if type(e) is ValueError else "Dosya yapısı okunamadı."
        hatalar.append(TaramaHatasi("Dosya", "dosya", "gecersiz_dosya", mesaj))
    finally:
        satirlar.close()
    if bozuk:
        kayitlar.clear()
    sonuc = TaramaSonucu(
        kaynak=KAYNAK, baslangic=zaman.isoformat(), bitis=zaman.isoformat(), robots_uyumlu=True,
        planlanan_sayfa=toplam, basarili_sayfa=len(kayitlar), hatalar=hatalar,
        durum="failed" if not kayitlar else ("success" if len(kayitlar) == toplam else "partial"),
        ham_dosya=Path(ad).name[:200], ham_sha256=hashlib.sha256(govde).hexdigest(),
        parametreler={"kaynak_adi": kaynak_adi, "lisans": lisans, "bicim": bicim, "siralama": "lisansli dosya"})
    return sonuc, kayitlar


def _urun(r: dict) -> dict:
    ham_id = r.get("urun_id")
    metin_id = _metin(ham_id, 19)
    if not (metin_id.isascii() and metin_id.isdecimal()) or (isinstance(ham_id, int) and len(metin_id) > 15):
        raise ValueError("Ürün kimliği geçersiz; Excel’de uzun kimlikleri metin olarak girin.")
    urun_id = int(metin_id)
    ad, marka, kategori = (_metin(r.get(alan), adet) for alan, adet in (("ad", 600), ("marka", 200), ("kategori", 200)))
    fiyat, liste = _sayi(r, "fiyat"), _sayi(r, "liste_fiyati")
    puan, adet = _sayi(r, "puan"), _sayi(r, "puan_sayisi")
    if not (0 < urun_id <= 9223372036854775807) or not all((ad, marka, kategori)) or fiyat == 0 or liste == 0:
        raise ValueError("Kimlik, ad, marka, kategori veya fiyat geçersiz.")
    url = _metin(r.get("url"), 1000)
    inci = sorted({" ".join(parca.split()).casefold() for parca in _metin(r.get("inci"), 3000).split(";") if parca.strip()})
    if len(inci) > 80 or any(len(parca) > 100 for parca in inci):
        raise ValueError("INCI listesi alan sınırını aşıyor.")
    ek = _ek_alanlar(r)
    return {**ek, "id": urun_id, "name": ad, "brand": marka, "category": {"name": kategori},
            "price": {"current": fiyat, "originalPrice": liste},
            "ratingScore": None if adet is None else {"totalCount": int(adet), "averageRating": puan},
            "url": url[len(TABAN_URL):] if url.startswith(TABAN_URL + "/") else None, "inci_beyan": inci or None}


def _json_alan(r: dict, alan: str, tur: type, sinir: int):
    ham = _metin(r.get(alan), 20000)
    if not ham:
        return None
    try:
        v = json.loads(ham)
    except ValueError:
        raise ValueError(f"'{alan}' geçerli JSON değil.") from None
    if not isinstance(v, tur) or len(v) > sinir:
        raise ValueError(f"'{alan}' biçimi veya boyutu geçersiz.")
    return v


def _ek_alanlar(r: dict) -> dict:
    """İsteğe bağlı zengin alanlar (hepsi doğrulanır; geçersizse satır reddedilir, uydurma yok):
    kategori_yolu ("Üst > Alt > Yaprak"), satici_id, satici, teklifler (JSON: [{satici, fiyat, stokta}]), yorum_ozeti (JSON: yalnız sayılar/temalar; ham yorum/yazar yok)."""
    ek: dict = {}
    if yol := _metin(r.get("kategori_yolu"), 600):
        parcalar = [" ".join(p.split()) for p in yol.split(">") if p.strip()]
        if not 1 <= len(parcalar) <= 8 or any(len(p) > 100 for p in parcalar):
            raise ValueError("Kategori yolu geçersiz (1–8 düzey, düzey başına en çok 100 karakter).")
        ek["kategori_yolu"] = parcalar
    if sid := _metin(r.get("satici_id"), 20):
        if not (sid.isascii() and sid.isdecimal()):
            raise ValueError("Satıcı kimliği sayısal olmalıdır.")
        ek["merchantId"] = int(sid)
    if satici := _metin(r.get("satici"), 200):
        ek["satici"] = satici
    if (teklifler := _json_alan(r, "teklifler", list, 20)) is not None:
        temiz = []
        for x in teklifler:
            fiyat = x.get("fiyat") if isinstance(x, dict) else None
            if not isinstance(x, dict) or not isinstance(x.get("satici"), str) or not x["satici"].strip() or isinstance(fiyat, bool) or not isinstance(fiyat, (int, float)) or not 0 < fiyat < 1e9:
                raise ValueError("Teklif kaydı geçersiz (satici, fiyat zorunlu).")
            stok = x.get("stokta")
            temiz.append({"satici": x["satici"].strip()[:200], "fiyat": round(float(fiyat), 2), "stokta": stok if isinstance(stok, bool) else None})
        ek["teklifler"] = temiz
    if (oz := _json_alan(r, "yorum_ozeti", dict, 12)) is not None:
        try:
            temalar = [{"tema": str(x["tema"])[:40], "etiket": str(x.get("etiket", x["tema"]))[:80], "adet": int(x["adet"])} for x in (oz.get("temalar") or [])[:20]]
            ek["yorum_ozeti"] = {"yorum": int(oz["yorum"]), "olumsuz_yorum": int(oz.get("olumsuz_yorum", 0)),
                                 "ortalama_puan": None if oz.get("ortalama_puan") is None else round(float(oz["ortalama_puan"]), 2), "temalar": temalar}
        except (KeyError, TypeError, ValueError):
            raise ValueError("Yorum özeti geçersiz.") from None
        if ek["yorum_ozeti"]["yorum"] < 0 or ek["yorum_ozeti"]["olumsuz_yorum"] > ek["yorum_ozeti"]["yorum"]:
            raise ValueError("Yorum özeti sayıları tutarsız.")
    return ek


def oku(yol: Path, kaynak_adi: str, lisans: str, veri_tarihi: str) -> tuple[TaramaSonucu, list[dict]]:
    yol = Path(yol)
    with yol.open("rb") as dosya:
        return oku_icerik(dosya.read(DOSYA_LIMITI + 1), yol.name, kaynak_adi, lisans, veri_tarihi)
