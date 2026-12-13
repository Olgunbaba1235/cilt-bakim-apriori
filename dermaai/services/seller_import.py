"""Satıcı verisini CSV/Excel ile aktarma (Trendyol API bağlantısı olmadan pilot). Mevcut güvenli dosya okuyucu (`providers.licensed_file._satirlar`:
CSV/XLSX, formül hücreleri reddedilir, boyut sınırı) yeniden kullanılır; yeni ayrıştırıcı yazılmadı.

Akış: oku → sütun eşleştir (otomatik + kullanıcı düzeltmesi) → doğrula (satır satır hata) → önizle → uygula (idempotent, tekrar kayıt engellenir).
Türler: siparis, maliyet, stok, harcama (yazar) · hakedis (yazmaz; mutabakat hesaplar). Eksik değer sıfır sayılmaz; hatalı satır atlanır ve raporlanır."""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import itertools
import re
import unicodedata

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..analytics import reconciliation
from ..db.models import SaticiHarcamasi, SaticiMaliyeti, SaticiSiparisSatiri, Tarama
from ..providers import licensed_file
from . import analysis, sales_actions

MAKS_OKUMA = 20_002   # başlık + en çok 20.000 satır + 1 (aşım tespiti); bellek koruması
LIMIT = {"siparis": 20000, "hakedis": 20000}
VARSAYILAN_LIMIT = sales_actions.MAKS_SATIR
HATA_LIMITI = 50

# alan: (görünen ad, zorunlu, takma adlar)
SEMA: dict[str, dict[str, tuple[str, bool, tuple[str, ...]]]] = {
    "siparis": {
        "siparis_no": ("Sipariş no", True, ("siparisno", "siparisnumarasi", "ordernumber", "siparis")),
        "paket_no": ("Paket no", False, ("paketno", "paketid", "packageid", "paketnumarasi")),
        "tarih": ("Sipariş tarihi", True, ("tarih", "siparistarihi", "orderdate", "olusturmatarihi")),
        "barkod": ("Barkod", True, ("barkod", "barcode", "urunbarkodu")),
        "urun_adi": ("Ürün adı", False, ("urunadi", "urun", "productname", "ad")),
        "adet": ("Adet", True, ("adet", "miktar", "quantity")),
        "birim_fiyat": ("Birim fiyat (KDV dahil)", False, ("birimfiyat", "fiyat", "satisfiyati", "unitprice")),
        "satir_tutari": ("Satır tutarı (KDV dahil)", False, ("satirtutari", "tutar", "toplamtutar", "faturatutari", "amount")),
        "durum": ("Durum", False, ("durum", "siparisdurumu", "status")),
        "indirim": ("Kampanya indirimi (TL)", False, ("indirim", "kampanyaindirimi", "discount")),
    },
    "maliyet": {
        "barkod": ("Barkod", True, ("barkod", "barcode")),
        "maliyet": ("Birim maliyet (KDV hariç, TL)", True, ("maliyet", "birimmaliyet", "cost", "alisfiyati")),
        "komisyon": ("Komisyon (%)", False, ("komisyon", "komisyonorani", "commission")),
        "kargo": ("Kargo (TL/adet)", False, ("kargo", "kargomaliyeti", "shipping")),
        "kdv": ("KDV (%)", False, ("kdv", "kdvorani", "vat")),
        "stok": ("Stok (adet)", False, ("stok", "stokadedi", "stock")),
    },
    "stok": {
        "barkod": ("Barkod", True, ("barkod", "barcode")),
        "stok": ("Stok (adet)", True, ("stok", "stokadedi", "stock", "adet")),
    },
    "harcama": {
        "barkod": ("Barkod", True, ("barkod", "barcode")),
        "tur": ("Tür (reklam/kampanya)", True, ("tur", "harcamaturu", "type")),
        "bas": ("Başlangıç tarihi", True, ("bas", "baslangic", "baslangictarihi", "start")),
        "bit": ("Bitiş tarihi", True, ("bit", "bitis", "bitistarihi", "end")),
        "harcama": ("Harcama (TL, KDV hariç)", True, ("harcama", "tutar", "spend", "maliyet")),
    },
    "hakedis": {
        "siparis_no": ("Sipariş no", True, ("siparisno", "siparisnumarasi", "ordernumber", "siparis")),
        "tur": ("Tür (hakedis/komisyon/kargo/kampanya/reklam/iade)", True, ("tur", "islemturu", "kalem", "type")),
        "tutar": ("Tutar (TL)", True, ("tutar", "amount", "bakiye")),
    },
}
TURLER = tuple(SEMA)

SABLONLAR = {
    "siparis": "siparis_no;paket_no;tarih;barkod;urun_adi;adet;birim_fiyat;satir_tutari;durum;indirim\n1001;P1001;2026-11-05 14:30;8690000000011;Örnek Nemlendirici 50 ml;2;149,90;299,80;Teslim Edildi;0\n",
    "maliyet": "barkod;maliyet;komisyon;kargo;kdv;stok\n8690000000011;42,50;15;18;20;120\n",
    "stok": "barkod;stok\n8690000000011;120\n",
    "harcama": "barkod;tur;bas;bit;harcama\n8690000000011;reklam;2026-11-02;2026-11-08;350,00\n",
    "hakedis": "siparis_no;tur;tutar\n1001;hakedis;299,80\n1001;komisyon;44,97\n1001;kargo;36,00\n",
}

DURUM = {"returned": ("iade", "iadeedildi", "iadeedilen", "iadealindi"), "cancelled": ("cancelled", "iptal", "iptaledildi"),
         "delivered": ("delivered", "teslimedildi", "teslim", "tamamlandi")}


def _norm(x) -> str:
    t = unicodedata.normalize("NFKD", str(x).strip().lower().replace("ı", "i"))
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in t if not unicodedata.combining(c)))


def _bos(x) -> bool:
    return x is None or (isinstance(x, float) and x != x) or str(x).strip() == ""


def _sayi(x):
    if _bos(x):
        return None
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return float(x)
    t = re.sub(r"[^\d,.\-]", "", str(x))
    if not t or t in {"-", ".", ","}:
        return None
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".")
    elif t.count(".") > 1:
        t = t.replace(".", "")
    try:
        v = float(t)
    except ValueError:
        return None
    return v if v == v and abs(v) != float("inf") else None


def _tarih(x):
    if _bos(x):
        return None
    try:
        v = pd.to_datetime(x, dayfirst=not re.match(r"^\s*\d{4}-", str(x)), utc=True, errors="coerce")
    except (ValueError, TypeError):
        return None
    return None if pd.isna(v) else v.to_pydatetime()


def sablon(tur: str) -> str:
    if tur not in SABLONLAR:
        raise ValueError("Bilinmeyen tür.")
    return "﻿" + SABLONLAR[tur]


def oku(govde: bytes, dosya: str) -> tuple[list[str], list[list]]:
    ad = dosya.lower()
    bicim = "csv" if ad.endswith(".csv") else "xlsx" if ad.endswith(".xlsx") else None
    if bicim is None:
        raise ValueError("Yalnız .csv veya .xlsx dosyası yüklenebilir.")
    if bicim == "csv":
        govde = _ayirac_noktalivirgul(govde)
    try:
        satirlar = [list(r) for r in itertools.islice(licensed_file._satirlar(govde, bicim), MAKS_OKUMA + 1)]   # dev dosyada tümünü belleğe alma
    except Exception as e:
        raise ValueError(f"Dosya okunamadı: {type(e).__name__}. UTF-8 CSV veya geçerli XLSX olmalı.") from None
    if len(satirlar) > MAKS_OKUMA:
        raise ValueError("Dosya en fazla 20.000 veri satırı içerebilir; bölerek yükleyin.")
    satirlar = [r for r in satirlar if any(not _bos(c) for c in r)]
    if len(satirlar) < 2:
        raise ValueError("Dosyada başlık satırı ve en az bir veri satırı olmalı.")
    for r in satirlar[:1]:
        if any(not isinstance(c, (str, type(None))) for c in r):
            raise ValueError("Formül veya geçersiz hücre içeren başlık satırı reddedildi.")
    return [str(c).strip() for c in satirlar[0]], satirlar[1:]


def _ayirac_noktalivirgul(govde: bytes) -> bytes:
    """Excel (TR) noktalı virgülle kaydeder: ilk satırda `;` çoksa virgüle çevirmek yerine csv okuyucuya `,` bırakmak için dönüştür."""
    metin = govde.decode("utf-8-sig", errors="replace")
    ilk = metin.split("\n", 1)[0]
    if ilk.count(";") > ilk.count(",") and ilk.count(";") > 0:
        okuyucu = csv.reader(io.StringIO(metin, newline=""), delimiter=";")
        cikti = io.StringIO()
        w = csv.writer(cikti)
        for r in okuyucu:
            w.writerow(r)
        return cikti.getvalue().encode("utf-8")
    return govde


def esle(basliklar: list[str], tur: str, secim: dict | None = None) -> dict[str, str | None]:
    """alan → dosya başlığı. Kullanıcının seçimi (geçerli bir başlıksa) otomatik eşleşmenin önüne geçer."""
    if tur not in SEMA:
        raise ValueError("Bilinmeyen tür.")
    secim = secim or {}
    sonuc, kullanilan = {}, set()
    for alan, (_ad, _z, takma) in SEMA[tur].items():
        s = secim.get(alan)
        if s in basliklar:
            sonuc[alan] = s
            kullanilan.add(s)
            continue
        if s == "":
            sonuc[alan] = None
            continue
        sonuc[alan] = next((b for b in basliklar if b not in kullanilan and _norm(b) in takma), None)
        if sonuc[alan]:
            kullanilan.add(sonuc[alan])
    return sonuc


def _durum(x):
    k = _norm(x) if not _bos(x) else ""
    for ad, anahtarlar in DURUM.items():
        if k in anahtarlar:
            return ad
    return None if k else "delivered"


def _satir(tur: str, ham: dict):
    """Ham eşlenmiş satır → (temiz sözlük, hata listesi)."""
    h, t = [], {}

    def zorunlu_metin(a, n=64):
        v = ham.get(a)
        if _bos(v):
            h.append((a, "boş")); return None
        v = str(v).strip()
        if len(v) > n or any(c in v for c in "\r\n\x00") or v[:1] in "=+@":
            h.append((a, "geçersiz metin")); return None
        return v

    def say(a, alt=None, ust=None, zorunlu=True, tamsayi=False):
        if isinstance(ham.get(a), str) and re.fullmatch(r"\s*-?\d{1,3}\.\d{3}\s*", ham[a]):
            h.append((a, "belirsiz sayı (1.234: bin mi, ondalık mı?); ondalık için virgül kullanın, binlik ayırıcı yazmayın")); return None
        v = _sayi(ham.get(a))
        if v is None:
            if zorunlu or not _bos(ham.get(a)):
                h.append((a, "sayı değil" if not _bos(ham.get(a)) else "boş"))
            return None
        if (alt is not None and v < alt) or (ust is not None and v > ust):
            h.append((a, f"sınır dışı ({alt}–{ust})")); return None
        return int(round(v)) if tamsayi else v

    if tur == "siparis":
        t["siparis_no"] = zorunlu_metin("siparis_no")
        t["barkod"] = zorunlu_metin("barkod")
        t["paket_acik"] = not _bos(ham.get("paket_no"))
        t["paket_id"] = str(ham["paket_no"]).strip()[:64] if t["paket_acik"] else t["siparis_no"]
        t["tarih"] = _tarih(ham.get("tarih"))
        if t["tarih"] is None:
            h.append(("tarih", "tarih okunamadı"))
        t["adet"] = say("adet", 1, 100000, tamsayi=True)
        bf, st = say("birim_fiyat", 0, 10_000_000, zorunlu=False), say("satir_tutari", 0, 100_000_000, zorunlu=False)
        if bf is None and st is None and not any(a in {x[0] for x in h} for a in ("birim_fiyat", "satir_tutari")):
            h.append(("satir_tutari", "birim fiyat veya satır tutarı gerekli"))
        t["birim_fiyat"] = bf if bf is not None else (st / t["adet"] if st is not None and t["adet"] else None)
        t["satir_tutari"] = st if st is not None else (bf * t["adet"] if bf is not None and t["adet"] else None)
        t["durum"] = _durum(ham.get("durum"))
        if t["durum"] is None:
            h.append(("durum", "durum tanınmadı (Teslim Edildi / İade / İptal)"))
        t["indirim"] = say("indirim", 0, 100_000_000, zorunlu=False) or 0.0
        t["urun_adi"] = None if _bos(ham.get("urun_adi")) else str(ham["urun_adi"]).strip()[:600]
    elif tur in {"maliyet", "stok"}:
        t["barkod"] = zorunlu_metin("barkod")
        if tur == "maliyet":
            t["maliyet"] = say("maliyet", 0.0001, 1_000_000)
            k = say("komisyon", 0, 60, zorunlu=False)
            if k is not None and 0 < k < 1:
                h.append(("komisyon", "yüzde olarak yazın (örn. 15); 0,15 yüzde 0,15 olurdu")); k = None
            t["komisyon"] = None if k is None else k / 100
            t["kargo"] = say("kargo", 0, 100_000, zorunlu=False)
            kd = say("kdv", 0, 50, zorunlu=False)
            if kd is not None and 0 < kd < 1:
                h.append(("kdv", "yüzde olarak yazın (örn. 20)")); kd = None
            t["kdv"] = None if kd is None else kd / 100
            t["stok"] = say("stok", 0, 10_000_000, zorunlu=False, tamsayi=True)
        else:
            t["stok"] = say("stok", 0, 10_000_000, tamsayi=True)
    elif tur == "harcama":
        t["barkod"] = zorunlu_metin("barkod")
        tr = "" if _bos(ham.get("tur")) else _norm(ham["tur"])
        t["tur"] = "reklam" if tr == "reklam" else "kampanya" if tr == "kampanya" else None
        if t["tur"] is None:
            h.append(("tur", "reklam veya kampanya olmalı"))
        b, e = _tarih(ham.get("bas")), _tarih(ham.get("bit"))
        if b is None: h.append(("bas", "tarih okunamadı"))
        if e is None: h.append(("bit", "tarih okunamadı"))
        if b and e and e < b: h.append(("bit", "bitiş başlangıçtan önce"))
        if b and e and (e - b).days > 366: h.append(("bit", "aralık 1 yıldan uzun"))
        t["bas"], t["bit"] = (b.date() if b else None), (e.date() if e else None)
        t["harcama"] = say("harcama", 0, 100_000_000)
    elif tur == "hakedis":
        t["siparis_no"] = zorunlu_metin("siparis_no")
        tr = "" if _bos(ham.get("tur")) else _norm(ham["tur"])
        t["tur"] = tr if tr in reconciliation.TURLER else None
        if t["tur"] is None:
            h.append(("tur", "hakedis/komisyon/kargo/kampanya/reklam/iade olmalı"))
        t["tutar"] = say("tutar", None, None)
    return t, h


def dogrula(tur: str, basliklar: list[str], satirlar: list[list], eslesme: dict[str, str | None]) -> dict:
    sema = SEMA[tur]
    eksik = [sema[a][0] for a, (_n, z, _t) in sema.items() if z and not eslesme.get(a)]
    sinir = LIMIT.get(tur, VARSAYILAN_LIMIT)
    sonuc = {"tur": tur, "eslesme": eslesme, "eksik_sutun": eksik, "toplam_satir": len(satirlar), "gecerli": [], "hatalar": [], "tekrar_dosyada": 0,
             "hatali_satir": 0, "limit": sinir}
    if eksik:
        return sonuc
    if len(satirlar) > sinir:
        raise ValueError(f"Tek dosyada en fazla {sinir} satır yüklenir.")
    idx = {b: i for i, b in enumerate(basliklar)}
    gor: dict[tuple, int] = {}
    for n, r in enumerate(satirlar, start=2):               # 1. satır başlık
        if any(not (c is None or isinstance(c, (str, int, float, dt.date, dt.datetime))) for c in r):     # formül/hata hücresi (güvenli okuyucu nesne döndürür)
            sonuc["hatali_satir"] += 1
            if len(sonuc["hatalar"]) < HATA_LIMITI:
                sonuc["hatalar"].append({"satir": n, "alan": "—", "mesaj": "Formül veya geçersiz hücre içeriyor; yalnız değer yazın."})
            continue
        ham = {a: (r[idx[b]] if b in idx and idx[b] < len(r) else None) for a, b in eslesme.items() if b}
        t, h = _satir(tur, ham)
        if h:
            sonuc["hatali_satir"] += 1
            if len(sonuc["hatalar"]) < HATA_LIMITI:
                sonuc["hatalar"].append({"satir": n, "alan": sema[h[0][0]][0], "mesaj": "; ".join(f"{sema[a][0]}: {m}" for a, m in h)})
            continue
        anahtar = {"siparis": (t.get("paket_id"), t.get("barkod")), "maliyet": (t.get("barkod"),), "stok": (t.get("barkod"),),
                   "harcama": (t.get("barkod"), t.get("tur"), t.get("bas"), t.get("bit")), "hakedis": None}[tur]
        if anahtar is not None:
            if anahtar in gor:
                sonuc["tekrar_dosyada"] += 1
                sonuc["gecerli"][gor[anahtar]] = t            # son satır geçerli
                continue
            gor[anahtar] = len(sonuc["gecerli"])
        sonuc["gecerli"].append(t)
    return sonuc


def _onizleme(d: dict) -> dict:
    d = {k: v for k, v in d.items() if k != "gecerli"} | {"gecerli_satir": len(d["gecerli"]),
         "ornek": [{k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in x.items()} for x in d["gecerli"][:5]]}
    return d


def _siparis_yaz(s: Session, oid: int, tarama_id: int, gecerli: list[dict]) -> dict:
    mevcut = {(x.paket_id, x.barkod): x for x in s.scalars(select(SaticiSiparisSatiri).where(
        SaticiSiparisSatiri.organizasyon_id == oid, SaticiSiparisSatiri.paket_id.in_({g["paket_id"] for g in gecerli})))}
    # Paket no verilmediyse aynı (sipariş no, barkod) başka kaynaktan (ör. API senkronu) geldiyse tekrar sayılmaz: ciro iki kez yazılmasın
    siparis_idx = {(x.siparis_no, x.barkod): x for x in s.scalars(select(SaticiSiparisSatiri).where(
        SaticiSiparisSatiri.organizasyon_id == oid, SaticiSiparisSatiri.siparis_no.in_({g["siparis_no"] for g in gecerli if not g["paket_acik"]})))}
    yeni = guncel = atlanan = 0
    for g in gecerli:
        m = mevcut.get((g["paket_id"], g["barkod"])) or (None if g["paket_acik"] else siparis_idx.get((g["siparis_no"], g["barkod"])))
        if m is None:
            s.add(SaticiSiparisSatiri(organizasyon_id=oid, tarama_id=tarama_id, siparis_no=g["siparis_no"], paket_id=g["paket_id"], siparis_tarihi=g["tarih"],
                                      durum=g["durum"], barkod=g["barkod"], urun_adi=g["urun_adi"], adet=g["adet"], birim_fiyat=g["birim_fiyat"],
                                      satir_tutari=g["satir_tutari"], indirim=g["indirim"]))
            yeni += 1
        elif (m.durum or "").lower() != g["durum"]:      # örn. sonradan iade oldu: yalnız durum ve tutar güncellenir
            m.durum, m.adet, m.satir_tutari = g["durum"], g["adet"], g["satir_tutari"]
            guncel += 1
        else:
            atlanan += 1
    return {"eklenen": yeni, "guncellenen": guncel, "zaten_var": atlanan}


def _stok_yaz(s: Session, oid: int, gecerli: list[dict]) -> dict:
    mevcut = {m.barkod: m for m in s.scalars(select(SaticiMaliyeti).where(SaticiMaliyeti.organizasyon_id == oid,
                                                                          SaticiMaliyeti.barkod.in_([g["barkod"] for g in gecerli])))}
    guncel, maliyetsiz = 0, []
    for g in gecerli:
        m = mevcut.get(g["barkod"])
        if m is None:
            maliyetsiz.append(g["barkod"]); continue          # maliyeti olmayan ürüne stok yazılmaz: maliyet sıfır sayılmaz
        m.stok = g["stok"]
        guncel += 1
    return {"guncellenen": guncel, "maliyeti_olmayan_barkod": maliyetsiz[:50], "maliyeti_olmayan_sayi": len(maliyetsiz)}


def isle(s: Session, oid: int, tur: str, govde: bytes, dosya: str, islem: str, secim: dict | None = None, *,
         komisyon_tabani: str = "kdv_haric", komisyona_kdv_ekle: bool = False) -> dict:
    """islem='onizle': hiçbir şey yazmaz. 'uygula': geçerli satırları yazar (hatalı satırlar atlanır ve raporlanır)."""
    if tur not in TURLER:
        raise ValueError("Bilinmeyen tür.")
    sales_actions._yetki(s, oid)
    basliklar, satirlar = oku(govde, dosya)
    eslesme = esle(basliklar, tur, secim)
    d = dogrula(tur, basliklar, satirlar, eslesme)
    sonuc = {**_onizleme(d), "basliklar": basliklar, "alanlar": {a: {"ad": v[0], "zorunlu": v[1]} for a, v in SEMA[tur].items()}, "islem": islem, "yazildi": False}
    if tur == "hakedis":
        if d["eksik_sutun"] or not d["gecerli"]:
            return sonuc
        if islem == "uygula":                               # hakediş saklanmaz: mutabakat o anda hesaplanır
            h = pd.DataFrame(d["gecerli"])
            sonuc["mutabakat"] = reconciliation.mutabakat(analysis.satici_satirlari(s, oid), sales_actions.maliyetleri_getir(s, oid), h,
                                                       komisyon_tabani=komisyon_tabani, komisyona_kdv_ekle=komisyona_kdv_ekle)
        return sonuc
    if islem != "uygula" or d["eksik_sutun"] or not d["gecerli"]:
        return sonuc
    sha = hashlib.sha256(govde).hexdigest()
    simdi = dt.datetime.now(dt.timezone.utc)
    tarama = Tarama(kaynak="seller_file", baslangic=simdi, bitis=simdi, durum="success", robots_uyumlu=True, planlanan_sayfa=1, basarili_sayfa=1, kapsama=1.0,
                    kayit_sayisi=len(d["gecerli"]), terfi=False,
                    parametreler={"organizasyon_id": oid, "tur": tur, "dosya": dosya[:200], "sha256": f"{tur}:{sha}", "hatali_satir": d["hatali_satir"]})
    s.add(tarama)
    s.flush()
    if tur == "siparis":
        sonuc["sonuc"] = _siparis_yaz(s, oid, tarama.id, d["gecerli"])
    elif tur == "maliyet":
        sonuc["sonuc"] = sales_actions.maliyetleri_kaydet(s, oid, d["gecerli"])
    elif tur == "stok":
        sonuc["sonuc"] = _stok_yaz(s, oid, d["gecerli"])
    elif tur == "harcama":
        sonuc["sonuc"] = sales_actions.harcamalari_kaydet(s, oid, [{**g, "bas": g["bas"], "bit": g["bit"]} for g in d["gecerli"]])
    sales_actions.onbellegi_temizle(oid)
    sonuc["yazildi"], sonuc["tarama_id"] = True, tarama.id
    return sonuc
