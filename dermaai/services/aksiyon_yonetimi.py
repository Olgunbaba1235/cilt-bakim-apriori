"""Aksiyon yaşam döngüsü: inceleniyor / tamamlandı / ertelendi / reddedildi, not, öncelik, uygulama tarihi, önce-sonra gözlemi.

Sayıları motor üretir (`sku_actions`); burada yalnız KARAR durumu saklanır. Kurallar:
- Anahtar `tur:barkod`; kuruluş başına tek kayıt (idempotent), eşzamanlı ilk yazma tekil kısıtla çözülür.
- İsteğe bağlı `versiyon` ile iyimser kilit (başkası araya girdiyse 409).
- Her değişiklik eklemeli olay günlüğüne yazılır; aynı istek tekrarlanırsa olay üretilmez.
- Önce/sonra sonucu NEDENSEL kanıt değildir; etiketi ve uyarısı çıktıyla birlikte gider.
"""
from __future__ import annotations

import datetime as dt
import re

import pandas as pd
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..analytics import demand, sku_actions
from ..db.models import AksiyonKaydi, AksiyonOlayi, simdi
from ..db.session import tenant_bagla
from . import analysis, sales_actions

DURUMLAR = ("inceleniyor", "tamamlandi", "ertelendi", "reddedildi")
ONCELIKLER = ("kritik", "yuksek", "orta", "dusuk")
SIRA = {k: i for i, k in enumerate(ONCELIKLER)}
MAKS_ERTELE_GUN = 90
TEKRAR_GOSTER_GUN = 14       # tamamlandı denen aksiyon bu kadar gün sonra hâlâ üretiliyorsa "sorun sürüyor" diye yeniden gösterilir
NEDENSEL_UYARI = ("Bu bir ÖNCE/SONRA gözlemidir; değişimin öneriden kaynaklandığını kanıtlamaz. Sezon, kampanya, stok, rakip fiyatı ve reklam "
                  "harcaması da değişmiş olabilir. Maliyetler her iki dönem için bugünkü girdilerle hesaplanır.")
_KONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


class Cakisma(Exception):
    """Kayıt başka biri tarafından güncellendi (HTTP 409)."""


class Bulunamadi(LookupError):
    pass


def bugun_tr() -> dt.date:
    return demand.yerel_gun(pd.Timestamp.now(tz="UTC")).date()


def anahtar_uret(tur: str, barkod: str) -> str:
    return f"{tur}:{barkod}"[:120]


def _aksiyon_bul(s: Session, oid: int, anahtar: str) -> dict | None:
    rapor = sales_actions.haftalik_aksiyon_onbellekli(s, oid)
    for a in rapor.get("aksiyonlar") or []:
        if anahtar_uret(str(a.get("tur")), str(a.get("barkod") or "")) == anahtar:
            return a
    return None


def _olay(s: Session, k, kayit: AksiyonKaydi, olay: str, ayrinti: dict) -> None:
    s.add(AksiyonOlayi(organizasyon_id=kayit.organizasyon_id, kayit_id=kayit.id, kullanici_id=k.id, olay=olay, ayrinti=ayrinti))


def kayitlar(s: Session, oid: int) -> dict[str, AksiyonKaydi]:
    tenant_bagla(s, oid)
    return {r.anahtar: r for r in s.scalars(select(AksiyonKaydi).where(AksiyonKaydi.organizasyon_id == oid))}


def _ozet(r: AksiyonKaydi) -> dict:
    return {"anahtar": r.anahtar, "tur": r.tur, "barkod": r.barkod, "baslik": r.baslik, "durum": r.durum, "oncelik": r.oncelik,
            "not": r.not_metni, "ertele_bitis": r.ertele_bitis.isoformat() if r.ertele_bitis else None,
            "uygulama_tarihi": r.uygulama_tarihi.isoformat() if r.uygulama_tarihi else None,
            "tahmini_haftalik_etki_tl": r.tahmini_etki_tl, "etki_turu": r.etki_turu, "sonuc": r.sonuc, "versiyon": r.versiyon,
            "guncelleme": r.guncelleme.isoformat() if r.guncelleme else None}


def guncelle(s: Session, k, anahtar: str, *, durum: str | None = None, not_metni: str | None = None, ertele_gun: int | None = None,
             uygulama_tarihi: dt.date | None = None, oncelik: str | None = None, versiyon: int | None = None) -> dict:
    """Kararı kaydeder. `not_metni=""` notu siler; `oncelik=""` öncelik değişikliğini kaldırır."""
    oid = k.organizasyon_id
    sales_actions._yetki(s, oid)
    tenant_bagla(s, oid)
    if durum is not None and durum not in DURUMLAR + ("acik",):
        raise ValueError("Geçersiz durum.")
    if oncelik not in (None, "") and oncelik not in ONCELIKLER:
        raise ValueError("Geçersiz öncelik.")
    if not_metni is not None:
        not_metni = _KONTROL.sub("", not_metni).strip()
        if len(not_metni) > 500:
            raise ValueError("Not en fazla 500 karakter olabilir.")
    bugun = bugun_tr()
    if durum == "ertelendi" and not (ertele_gun and 1 <= ertele_gun <= MAKS_ERTELE_GUN):
        raise ValueError(f"Erteleme 1–{MAKS_ERTELE_GUN} gün olmalıdır.")
    if uygulama_tarihi and not (bugun - dt.timedelta(days=365) <= uygulama_tarihi <= bugun):
        raise ValueError("Uygulama tarihi son 365 gün içinde ve bugünden ileri olmayan bir tarih olmalıdır.")

    r = s.scalar(select(AksiyonKaydi).where(AksiyonKaydi.organizasyon_id == oid, AksiyonKaydi.anahtar == anahtar).with_for_update())
    aksiyon = _aksiyon_bul(s, oid, anahtar)
    if r is None:
        if aksiyon is None:
            raise Bulunamadi("Bu aksiyon güncel öneriler arasında yok.")
        if durum in (None, "acik") and not_metni in (None, "") and oncelik in (None, ""):
            return {"kayit": None, "degisti": False}
        r = AksiyonKaydi(organizasyon_id=oid, anahtar=anahtar, tur=str(aksiyon["tur"])[:24], barkod=str(aksiyon.get("barkod") or "")[:64],
                         baslik=str(aksiyon.get("baslik") or "")[:200], durum="acik", versiyon=1)
        try:
            with s.begin_nested():
                s.add(r)
                s.flush()
        except IntegrityError:                       # eşzamanlı ilk yazma: kazananı oku
            r = s.scalar(select(AksiyonKaydi).where(AksiyonKaydi.organizasyon_id == oid, AksiyonKaydi.anahtar == anahtar).with_for_update())
            if r is None:
                raise
    if versiyon is not None and versiyon != r.versiyon:
        raise Cakisma("Aksiyon başka bir oturumda güncellendi. Sayfayı yenileyin.")

    degisim: dict[str, list] = {}
    if durum is not None and durum != r.durum:
        degisim["durum"] = [r.durum, durum]
        r.durum = durum
        r.ertele_bitis = bugun + dt.timedelta(days=ertele_gun) if durum == "ertelendi" else None
        if durum == "tamamlandi":
            r.uygulama_tarihi = uygulama_tarihi or bugun
            if aksiyon is not None:
                r.tahmini_etki_tl, r.etki_turu = aksiyon.get("haftalik_etki_tl"), aksiyon.get("etki_turu")
            r.sonuc = None
    elif durum == "ertelendi" and r.durum == "ertelendi" and ertele_gun and r.ertele_bitis != bugun + dt.timedelta(days=ertele_gun):
        degisim["ertele_bitis"] = [str(r.ertele_bitis), str(bugun + dt.timedelta(days=ertele_gun))]
        r.ertele_bitis = bugun + dt.timedelta(days=ertele_gun)
    if uygulama_tarihi and r.durum == "tamamlandi" and r.uygulama_tarihi != uygulama_tarihi:
        degisim["uygulama_tarihi"] = [str(r.uygulama_tarihi), str(uygulama_tarihi)]
        r.uygulama_tarihi, r.sonuc = uygulama_tarihi, None
    if oncelik is not None and (oncelik or None) != r.oncelik:
        _olay(s, k, r, "oncelik", {"eski": r.oncelik, "yeni": oncelik or None})
        r.oncelik = oncelik or None
        degisim["oncelik"] = True
    if not_metni is not None and (not_metni or None) != r.not_metni:
        _olay(s, k, r, "not", {"uzunluk": len(not_metni)})
        r.not_metni = not_metni or None
        degisim["not"] = True
    if "durum" in degisim or "ertele_bitis" in degisim or "uygulama_tarihi" in degisim:
        _olay(s, k, r, "durum", {kk: v for kk, v in degisim.items() if isinstance(v, list)})
    if not degisim:
        return {"kayit": _ozet(r), "degisti": False}
    r.versiyon += 1
    r.guncelleme = simdi()
    s.flush()
    return {"kayit": _ozet(r), "degisti": True}


def gecmis(s: Session, oid: int, anahtar: str) -> dict:
    tenant_bagla(s, oid)
    sales_actions._yetki(s, oid)
    r = s.scalar(select(AksiyonKaydi).where(AksiyonKaydi.organizasyon_id == oid, AksiyonKaydi.anahtar == anahtar))
    if r is None:
        return {"kayit": None, "olaylar": []}
    ol = s.scalars(select(AksiyonOlayi).where(AksiyonOlayi.organizasyon_id == oid, AksiyonOlayi.kayit_id == r.id)
                   .order_by(AksiyonOlayi.id.desc()).limit(100))
    return {"kayit": _ozet(r), "olaylar": [{"olay": o.olay, "ayrinti": o.ayrinti, "zaman": o.zaman.isoformat()} for o in ol]}


def filtrele(rapor: dict, kay: dict[str, AksiyonKaydi], bugun: dt.date | None = None) -> dict:
    """Rapora karar durumunu işler: ertelenen/reddedilen/tamamlanan öneriler tekrar gösterilmez (tamamlananlar uzun süre sonra hâlâ
    üretiliyorsa 'sorun sürüyor' diye döner); öncelik değişiklikleri uygulanır; kararlar `yonetilenler` listesinde kalır."""
    bugun = bugun or bugun_tr()
    if not rapor.get("aksiyonlar") and not kay:
        return rapor
    gorunen, gizli = [], {"ertelendi": 0, "reddedildi": 0, "tamamlandi": 0}
    for a in rapor.get("aksiyonlar") or []:
        r = kay.get(anahtar_uret(str(a.get("tur")), str(a.get("barkod") or "")))
        a = {**a, "anahtar": anahtar_uret(str(a.get("tur")), str(a.get("barkod") or ""))}
        if r is not None:
            if r.durum == "reddedildi":
                gizli["reddedildi"] += 1; continue
            if r.durum == "ertelendi" and r.ertele_bitis and r.ertele_bitis > bugun:
                gizli["ertelendi"] += 1; continue
            if r.durum == "tamamlandi":
                if r.uygulama_tarihi and (bugun - r.uygulama_tarihi).days < TEKRAR_GOSTER_GUN:
                    gizli["tamamlandi"] += 1; continue
                a["tamamlandi_ama_suruyor"] = True
            if r.oncelik:
                a["oncelik_orijinal"], a["oncelik"] = a.get("oncelik"), r.oncelik
            a["yonetim"] = _ozet(r)
        gorunen.append(a)
    gorunen.sort(key=lambda a: SIRA.get(str(a.get("oncelik")), 9))        # kararlı sıralama: eşit öncelikte motorun sırası korunur
    return {**rapor, "aksiyonlar": gorunen, "gizlenen": gizli,
            "yonetilenler": [_ozet(r) for r in sorted(kay.values(), key=lambda r: r.guncelleme or simdi(), reverse=True)][:50]}


def _donem(satirlar, maliyet, harcama, bitis: pd.Timestamp, gun: int, barkod: str) -> dict | None:
    r = sku_actions.hesapla(satirlar, maliyet, bitis=bitis, pencere=gun, harcamalar=harcama)
    if not r.get("yeterli"):
        return None
    u = next((x for x in r["urunler"] if x["barkod"] == barkod), None)
    return {"urun": u, "portfoy_ciro": (r.get("ozet") or {}).get("ciro")}


def sonuc_degerlendir(s: Session, k, anahtar: str, gun: int = 14) -> dict:
    """Uygulama gününden önceki/sonraki eşit uzunlukta dönemleri aynı maliyet girdileriyle karşılaştırır."""
    oid = k.organizasyon_id
    sales_actions._yetki(s, oid)
    tenant_bagla(s, oid)
    if not 7 <= gun <= 56:
        raise ValueError("Değerlendirme penceresi 7–56 gün olmalıdır.")
    r = s.scalar(select(AksiyonKaydi).where(AksiyonKaydi.organizasyon_id == oid, AksiyonKaydi.anahtar == anahtar).with_for_update())
    if r is None or r.durum != "tamamlandi" or not r.uygulama_tarihi or not r.barkod:
        raise Bulunamadi("Önce aksiyonu tamamlandı olarak işaretleyin.")
    satirlar = analysis.satici_satirlari(s, oid)
    if satirlar is None or satirlar.empty:
        return {"yeterli": False, "mesaj": "Sipariş verisi yok.", "uyari": NEDENSEL_UYARI}
    sinir = pd.Timestamp(r.uygulama_tarihi + dt.timedelta(days=1), tz="UTC") - pd.Timedelta(hours=3)     # uygulama gününün Türkiye gece yarısı
    son_veri = pd.to_datetime(satirlar["siparis_tarihi"], utc=True).max()
    gerekli = sinir + pd.Timedelta(days=gun)
    if son_veri < gerekli:
        kalan = int((gerekli - son_veri).total_seconds() // 86400) + 1
        return {"yeterli": False, "mesaj": f"Uygulamadan sonra {gun} günlük veri henüz yok (yaklaşık {kalan} gün sonra tekrar bakın).", "uyari": NEDENSEL_UYARI}
    maliyet, harcama = sales_actions.maliyetleri_getir(s, oid), sales_actions.harcamalari_getir(s, oid)
    once = _donem(satirlar, maliyet, harcama, sinir, gun, r.barkod)
    sonra = _donem(satirlar, maliyet, harcama, gerekli, gun, r.barkod)
    u0, u1 = (once or {}).get("urun"), (sonra or {}).get("urun")
    if not u0 or not u1:
        return {"yeterli": False, "mesaj": "Ürün için uygulama öncesi veya sonrası dönemde satış yok; karşılaştırma yapılamaz.", "uyari": NEDENSEL_UYARI}

    def al(u, alan):
        return u.get(alan)
    hafta = gun / 7
    out = {"yeterli": True, "pencere_gun": gun, "uygulama_tarihi": r.uygulama_tarihi.isoformat(), "uyari": NEDENSEL_UYARI,
           "once": {a: al(u0, a) for a in ("net_adet", "net_ciro", "katki_kari", "katki_marji_yuzde")},
           "sonra": {a: al(u1, a) for a in ("net_adet", "net_ciro", "katki_kari", "katki_marji_yuzde")},
           "portfoy_ciro": {"once": once["portfoy_ciro"], "sonra": sonra["portfoy_ciro"]}}
    if u0.get("katki_kari") is not None and u1.get("katki_kari") is not None:
        out["gozlenen_haftalik_katki_degisimi_tl"] = round((u1["katki_kari"] - u0["katki_kari"]) / hafta, 2)
    else:
        out["katki_notu"] = "Bu ürün için maliyet girilmediğinden katkı kârı karşılaştırılamadı; yalnız satış gözlemi gösterilir."
    out["tahmini_haftalik_etki_tl"] = r.tahmini_etki_tl
    out["tahmin_turu"] = r.etki_turu
    r.sonuc = out
    r.versiyon += 1
    _olay(s, k, r, "sonuc", {"gun": gun})
    s.flush()
    return out
