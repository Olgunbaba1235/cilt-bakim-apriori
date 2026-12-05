"""Analiz servisleri: aktif veri setini okuyup analiz/ML katmanına verir. API ve arayüz bunu çağırır.

Veri modu:
  * "gercek" (varsayılan): terfi etmiş, karantinada olmayan taramalar. Ticari analizler bunu kullanır.
  * "demo": karantinadaki eski veri. Her çıktı `mod="demo"` olarak işaretlenir ve arayüz DEMO etiketi gösterir.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..analytics import advisor, market, pricing
from ..config import ayarlar
from ..db.models import Organizasyon, SaticiSiparisSatiri
from ..ml import anomaly, apriori, regression, segmentation, timeseries
from ..reports import builder
from . import dataset, llm_usage, plans

log = logging.getLogger(__name__)


@dataclass
class Filtre:
    bolgeler: list[str] | None = None
    kategoriler: list[str] | None = None
    markalar: list[str] | None = None
    fiyat_min: float | None = None
    fiyat_max: float | None = None
    min_degerlendirme: int | None = None

    def uygula(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return df
        m = pd.Series(True, index=df.index)
        if self.bolgeler:
            m &= df["bolge"].isin(self.bolgeler)
        if self.kategoriler:
            m &= df["yaprak_kategori"].isin(self.kategoriler)
        if self.markalar:
            m &= df["marka"].isin(self.markalar)
        if self.fiyat_min is not None:
            m &= df["fiyat"] >= self.fiyat_min
        if self.fiyat_max is not None:
            m &= df["fiyat"] <= self.fiyat_max
        if self.min_degerlendirme:
            m &= df["puan_sayisi"] >= self.min_degerlendirme
        return df[m]


def kaynak_bilgisi(s: Session, mod: str = "gercek") -> dict | None:
    t = dataset.aktif_tarama(s, mod)
    if t is None:
        return None
    return {"tarama_id": t.id, "kaynak": t.kaynak, "tarih": t.baslangic.strftime("%Y-%m-%d %H:%M") if t.baslangic else None,
            "robots_uyumlu": t.robots_uyumlu, "karantina": t.karantina, "mod": mod, "kapsama": t.kapsama,
            "tekil_urun": t.tekil_urun, "notlar": t.notlar, "siralama": (t.parametreler or {}).get("siralama")}


def veri(s: Session, f: Filtre | None = None, organizasyon_id: int | None = None, mod: str = "gercek") -> pd.DataFrame:
    f = f or Filtre()
    org = s.get(Organizasyon, organizasyon_id) if organizasyon_id is not None else None
    p = plans.etkin(org) if org is not None else None  # deneme bittiyse AbonelikGerekli
    df = dataset.aktif_veri(s, mod=mod)
    if p is not None and not df.empty and not p.bolge_tumu:
        secim = f.bolgeler or sorted(df["bolge"].dropna().unique())
        f.bolgeler = list(secim)[: plans.BASLANGIC_BOLGE_LIMITI]
    if not df.empty:
        df = df.assign(fiyat_bandi=market.fiyat_bandi(df))
    return f.uygula(df)


def genel_bakis(df: pd.DataFrame) -> dict:
    return {
        "urun": len(df), "marka": int(df["marka"].nunique()) if len(df) else 0,
        "alt_kategori": int(df["yaprak_kategori"].nunique()) if len(df) else 0,
        "toplam_degerlendirme": float(df["puan_sayisi"].sum(min_count=1)) if len(df) else None,
        "medyan_fiyat": float(df["fiyat"].median()) if len(df) else None,
        "agirlikli_puan": market.agirlikli_puan(df) if len(df) else None,
        "bolge_ozeti": market.kategori_ozeti(df, "bolge") if len(df) else pd.DataFrame(),
    }


def kategori_analizi(df: pd.DataFrame, grup: str = "yaprak_kategori") -> dict:
    oz = market.kategori_ozeti(df, grup)
    return {"ozet": oz, "firsat": market.kategori_firsat_skoru(oz) if grup == "yaprak_kategori" else pd.DataFrame(),
            "icerik": market.icerik_yayginligi(df, "bolge"), "kampanya": pricing.kampanya_ozeti(df, "bolge")}


def urun_analizi(df: pd.DataFrame) -> dict:
    return {"firsat": market.urun_firsat_skoru(df), "anomali": anomaly.fiyat_anomalileri(df)}


def marka_analizi(df: pd.DataFrame, rakipler: list[str] | None = None) -> dict:
    return {"ozet": market.marka_ozeti(df), "rakip": market.rakip_karsilastir(df, rakipler) if rakipler else None}


def yz_analizi(s: Session, df: pd.DataFrame, organizasyon_id: int | None = None, favori_dahil: bool = False,
               min_support: float = 0.01, min_confidence: float = 0.2, k: int | None = None, mod: str = "gercek") -> dict:
    kur, kmeta = apriori.ozellik_birlikteligi(df, min_support=min_support, min_confidence=min_confidence)
    seg, smeta = segmentation.segmentle(df, k=k)
    sonuc = {
        "apriori": kur, "apriori_meta": kmeta, "segment": seg, "segment_meta": smeta,
        "regresyon": regression.degerlendir(df, favori_dahil=favori_dahil),
        "anomali": anomaly.fiyat_anomalileri(df), "cok_degiskenli_anomali": anomaly.cok_degiskenli(df),
        "zaman_serisi": timeseries.fiyat_endeksi(dataset.fiyat_gecmisi(s, mod=mod)),
    }
    if organizasyon_id is not None and mod == "gercek":
        satirlar = satici_satirlari(s, organizasyon_id)
        if not satirlar.empty:
            sonuc["sepet"], sonuc["sepet_meta"] = apriori.sepet_birlikteligi(satirlar, min_support=min_support,
                                                                               min_confidence=min_confidence)
    return sonuc


def danisman(s: Session, df: pd.DataFrame, organizasyon_id: int, kullanici_id: int | None = None, bolge: str | None = None,
             llm: bool = False, soru: str | None = None, mod: str = "gercek", oturum_http=None) -> dict:
    """Yalnız (a) ortak pazar verisi ve (b) çağıran organizasyonun KENDİ satıcı verisi kullanılır."""
    kb = kaynak_bilgisi(s, mod) or {}
    kaynak = f"Tarama #{kb.get('tarama_id')} · {kb.get('tarih')}" + (" · DEMO" if mod == "demo" else "")
    liste = advisor.icgoruler(df, kaynak, bolge) if not df.empty else []
    if mod == "gercek":
        liste += advisor.satis_icgoruleri(satici_ozeti(s, organizasyon_id), "Bağlı Trendyol satıcı hesabınız")
    sonuc = {"icgoruler": liste, "llm": None, "llm_hata": None, "mod": mod, "veri_yok": not liste}
    if not llm:
        return sonuc
    if not liste:
        sonuc["llm_hata"] = "Analiz edilecek veri yok; dil modeli çağrılmadı."
        return sonuc
    cfg = ayarlar()
    org = s.get(Organizasyon, organizasyon_id)
    llm_usage.kota_kontrol(s, org)  # plan + aylık kota; aşılırsa PlanLimitiAsildi
    if not cfg.llm_api_anahtari:
        sonuc["llm_hata"] = "Dil modeli yapılandırılmamış; yalnız kural tabanlı içgörüler gösteriliyor."
        llm_usage.kaydet(s, organizasyon_id, kullanici_id, cfg.llm_model, "reddedildi", hata="api anahtarı yok")
        return sonuc
    bas = time.monotonic()
    try:
        metin, kullanim = advisor.llm_ozeti(liste, cfg.llm_api_anahtari, cfg.llm_model, oturum=oturum_http, soru=soru)
        llm_usage.kaydet(s, organizasyon_id, kullanici_id, cfg.llm_model, "basarili", kullanim.get("giris"),
                         kullanim.get("cikis"), int((time.monotonic() - bas) * 1000))
        sonuc["llm"] = metin
    except Exception as e:  # yalnız hata türü kaydedilir; mesaj anahtar/müşteri verisi içerebilir
        log.warning("llm_hatasi", extra={"organizasyon_id": organizasyon_id, "hata_turu": type(e).__name__})
        llm_usage.kaydet(s, organizasyon_id, kullanici_id, cfg.llm_model, "hata",
                         sure_ms=int((time.monotonic() - bas) * 1000), hata=type(e).__name__)
        sonuc["llm_hata"] = "Dil modeli şu an yanıt vermiyor; kural tabanlı içgörüler gösteriliyor."
    return sonuc


def fiyat_takibi(s: Session, f: Filtre | None = None, mod: str = "gercek") -> dict:
    g = dataset.fiyat_gecmisi(s, mod=mod)
    if f is not None and not g.empty:
        g = f.uygula(g)
    degisim = pricing.fiyat_degisimleri(g)
    return {"gecmis": g, "degisim": degisim,
            "degisim_anomalisi": anomaly.degisim_anomalileri(degisim) if not degisim.empty else pd.DataFrame(),
            "tarama_sayisi": int(g["tarama_id"].nunique()) if not g.empty else 0}


def satici_satirlari(s: Session, organizasyon_id: int) -> pd.DataFrame:
    r = s.execute(select(SaticiSiparisSatiri.siparis_no, SaticiSiparisSatiri.siparis_tarihi, SaticiSiparisSatiri.durum,
                         SaticiSiparisSatiri.urun_icerik_id, SaticiSiparisSatiri.barkod, SaticiSiparisSatiri.urun_adi,
                         SaticiSiparisSatiri.adet, SaticiSiparisSatiri.birim_fiyat, SaticiSiparisSatiri.satir_tutari)
                  .where(SaticiSiparisSatiri.organizasyon_id == organizasyon_id))
    return pd.DataFrame(r.fetchall(), columns=list(r.keys()))


IPTAL_DURUMLARI = {"cancelled", "unsupplied", "returned", "undelivered"}


def satici_ozeti(s: Session, organizasyon_id: int) -> pd.DataFrame:
    """GERÇEK satış: yalnız bu organizasyonun kendi sipariş satırları. İptal/iade hariç."""
    d = satici_satirlari(s, organizasyon_id)
    if d.empty:
        return d
    d = d[~d["durum"].fillna("").str.lower().isin(IPTAL_DURUMLARI)]
    return (d.groupby(["urun_icerik_id", "urun_adi"], dropna=False)
            .agg(siparis=("siparis_no", "nunique"), adet=("adet", "sum"), ciro=("satir_tutari", "sum"))
            .reset_index().sort_values("ciro", ascending=False))


def satis_zaman_serisi(s: Session, organizasyon_id: int) -> pd.DataFrame:
    d = satici_satirlari(s, organizasyon_id)
    if d.empty or d["siparis_tarihi"].isna().all():
        return pd.DataFrame(columns=["gun", "siparis", "adet", "ciro"])
    d = d[~d["durum"].fillna("").str.lower().isin(IPTAL_DURUMLARI)].dropna(subset=["siparis_tarihi"])
    d["gun"] = pd.to_datetime(d["siparis_tarihi"], utc=True).dt.date
    return d.groupby("gun").agg(siparis=("siparis_no", "nunique"), adet=("adet", "sum"), ciro=("satir_tutari", "sum")).reset_index()


def rapor(s: Session, df: pd.DataFrame, bicim: str, kapsam: str, organizasyon_id: int | None = None, mod: str = "gercek") -> bytes:
    kb = kaynak_bilgisi(s, mod) or {}
    if mod == "demo":
        kapsam = f"DEMO VERİ · {kapsam}"
    if bicim == "xlsx":
        return builder.excel_raporu(df, kb, kapsam)
    if bicim == "pdf":
        if organizasyon_id is not None:
            plans.ozellik_gerekli(s.get(Organizasyon, organizasyon_id), "pdf_rapor",
                                  "PDF rapor Professional ve Enterprise planlarda vardır.")
        return builder.pdf_raporu(df, kb, kapsam, icgoruler=advisor.icgoruler(df, f"Tarama #{kb.get('tarama_id')}"))
    raise ValueError("Biçim xlsx ya da pdf olmalı.")
