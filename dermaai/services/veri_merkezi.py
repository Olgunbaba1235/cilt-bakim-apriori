"""Veri bağlantı merkezi özeti: kaynak durumu, kredi, gerçek katalog kapsamı, hangi analizlerin kullanılabildiği ve eksik gereksinimler.
Yalnız okur; hiçbir dış çağrı yapmaz. Demo/karantina veri GERÇEK sayılmaz."""
from __future__ import annotations

import datetime as dt
import os

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import (PazarApiKrediDefteri, SaticiBaglantisi, SaticiHarcamasi, SaticiMaliyeti, SaticiSiparisSatiri, Tarama, TaramaHatasiKaydi)
from ..db.session import tenant_bagla
from . import dataset
from .collection import magaza_aciklamasi


def _utc(x):
    return x if x is None or x.tzinfo else x.replace(tzinfo=dt.timezone.utc)


def kredi_durumu(s: Session, kod: str, simdi: dt.datetime | None = None) -> dict:
    simdi = simdi or dt.datetime.now(dt.timezone.utc)
    pre = kod.upper()
    sayi = lambda ad: int(os.getenv(f"{pre}_{ad}", "0") or 0) if os.getenv(f"{pre}_{ad}", "0").isdigit() else 0
    gunluk, aylik = sayi("DAILY_CREDITS"), sayi("MONTHLY_CREDITS")
    ay_basi = simdi.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    gun_basi = simdi.replace(hour=0, minute=0, second=0, microsecond=0)
    kullan = lambda bas: int(s.scalar(select(func.coalesce(func.sum(PazarApiKrediDefteri.kredi), 0)).where(
        PazarApiKrediDefteri.kaynak == kod, PazarApiKrediDefteri.zaman >= bas)) or 0)
    ay, gun = kullan(ay_basi), kullan(gun_basi)
    son = s.scalar(select(func.max(PazarApiKrediDefteri.zaman)).where(PazarApiKrediDefteri.kaynak == kod, PazarApiKrediDefteri.durum == "ok"))
    return {"gunluk_sinir": gunluk, "aylik_sinir": aylik, "bu_gun_kullanilan": gun, "bu_ay_kullanilan": ay,
            "bu_ay_kalan": max(min(aylik - ay, gunluk - gun if gunluk else 0), 0) if aylik > 0 and gunluk > 0 else 0,
            "sağlayıcıdan_kalan_kredi": "Sağlayıcı kalan krediyi API ile bildirmiyor; sayaç yalnız DermaAI'nin kendi defteridir.",
            "son_basarili_cekim": _utc(son).isoformat() if son else None}


def ozet(s: Session, organizasyon_id: int, saglayicilar: list, simdi: dt.datetime | None = None) -> dict:
    tenant_bagla(s, organizasyon_id)
    t = dataset.aktif_tarama(s, "gercek")
    n_tarama = int(s.scalar(select(func.count()).select_from(Tarama).where(Tarama.terfi.is_(True), Tarama.karantina.is_(False))) or 0)
    hata = int(s.scalar(select(func.count()).select_from(TaramaHatasiKaydi).where(TaramaHatasiKaydi.tarama_id == t.id)) or 0) if t else 0
    katalog = {"var": t is not None, "urun": t.tekil_urun if t else 0, "veri_tarihi": _utc(t.baslangic).isoformat() if t else None,
               "kaynak": ((t.parametreler or {}).get("kaynak_adi") or t.kaynak) if t else None, "hatali_kayit": hata, "terfi_etmis_tarama": n_tarama}
    baglanti = s.scalar(select(SaticiBaglantisi).where(SaticiBaglantisi.organizasyon_id == organizasyon_id))
    sayim = lambda m: int(s.scalar(select(func.count()).select_from(m).where(m.organizasyon_id == organizasyon_id)) or 0)
    satici = {"bagli": baglanti is not None, "son_senkron": _utc(baglanti.son_senkron).isoformat() if baglanti and baglanti.son_senkron else None,
              "siparis_satiri": sayim(SaticiSiparisSatiri), "maliyetli_urun": sayim(SaticiMaliyeti), "harcama_kaydi": sayim(SaticiHarcamasi)}
    son = None
    for tr in s.scalars(select(Tarama).where(Tarama.kaynak == "trendyol_seller_api").order_by(Tarama.id.desc()).limit(30)):
        if (tr.parametreler or {}).get("organizasyon_id") == organizasyon_id:
            son = tr
            break
    if son is not None:
        magaza = (son.parametreler or {}).get("magaza")
        satici["son_senkron_ozet"] = {"durum": son.durum, "tarih": _utc(son.baslangic).isoformat() if son.baslangic else None, "siparis_satiri": son.kayit_sayisi,
                                      "urun": son.tekil_urun, "hata_sayisi": len(son.hatalar), "magaza": magaza}
        if son.durum == "success" and not son.kayit_sayisi and not son.tekil_urun:
            satici["teshis"] = ("Bağlantı ve kimlik doğrulaması çalışıyor; Trendyol bu dönem için sipariş ve satıştaki ürün döndürmedi. "
                                + magaza_aciklamasi(magaza, 0) + " Veri uydurulmaz; ürünler onaylanıp satış başlayınca yeniden senkronlayın.")
    def _barkodlar(m):
        return {b for (b,) in s.execute(select(m.barkod).where(m.organizasyon_id == organizasyon_id).distinct()) if b}
    satilan = _barkodlar(SaticiSiparisSatiri)
    eksik_maliyet, eksik_reklam = sorted(satilan - _barkodlar(SaticiMaliyeti)), sorted(satilan - _barkodlar(SaticiHarcamasi))
    satici["eksik_veri"] = {"satilan_barkod": len(satilan), "maliyeti_olmayan": len(eksik_maliyet), "maliyeti_olmayan_ornek": eksik_maliyet[:20],
                            "reklam_girilmemis": len(eksik_reklam), "not": "Maliyeti olmayan ürünün kârı hesaplanmaz; reklam girilmeyen ürün reklamsız varsayılmaz."}
    k, sp = katalog["var"], satici["siparis_satiri"] > 0
    kat_eksik = "Gerçek katalog yok: yetkili bir kaynaktan (lisanslı dosya veya doğrulanmış API) ürün aktarın."
    analizler = [
        ("Pazar özeti, kategori, rakip analizi, ürün kataloğu", k, kat_eksik),
        ("Ürün karşılaştırma ve fırsat analizi", k, kat_eksik),
        ("Makine öğrenmesi", k and katalog["urun"] >= 100, "En az 100 ürünlük gerçek katalog gerekir."),
        ("Ürün ve fiyat takibi (tarihsel fiyat)", n_tarama >= 2, "Aynı ürünlerin en az iki ayrı tarihte gözlenmesi gerekir."),
        ("Satış analitiği ve Bugün ne yapmalı", sp, "Satıcı API'sini bağlayıp senkronlayın veya sipariş dosyası aktarın."),
        ("Kârlılık ve fiyat önerisi", sp and satici["maliyetli_urun"] > 0, "Ürün maliyetlerini girin; maliyetsiz satış kâr sayılmaz."),
        ("Reklam bütçesi optimizasyonu", sp and satici["harcama_kaydi"] > 0, "SKU reklam harcamasını girin."),
        ("Hakediş mutabakatı", satici["bagli"], "Trendyol satıcı API'sini bağlayın veya hakediş dosyası yükleyin. Komisyon tabanı doğrulanmadı."),
    ]
    return {"katalog": katalog, "satici": satici, "analizler": [{"ad": a, "kullanilabilir": bool(ok), "eksik": None if ok else e} for a, ok, e in analizler],
            "kaynaklar": [{**d, "kredi": kredi_durumu(s, d["kod"], simdi)} if d["kod"] in {"roketfy", "maviapi"} else d for d in saglayicilar]}
