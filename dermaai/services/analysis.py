"""Analiz servisleri: aktif veri setini okuyup analiz/ML katmanına verir. API ve arayüz bunu çağırır."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..analytics import advisor, market, pricing
from ..config import ayarlar
from ..db.models import Organizasyon, SaticiSiparisSatiri
from ..ml import anomaly, apriori, regression, segmentation, timeseries
from ..reports import builder
from . import dataset, plans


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


def kaynak_bilgisi(s: Session) -> dict | None:
    t = dataset.aktif_tarama(s)
    if t is None:
        return None
    return {"tarama_id": t.id, "kaynak": t.kaynak, "tarih": t.baslangic.strftime("%Y-%m-%d %H:%M") if t.baslangic else None,
            "robots_uyumlu": t.robots_uyumlu, "kapsama": t.kapsama, "tekil_urun": t.tekil_urun, "notlar": t.notlar,
            "siralama": (t.parametreler or {}).get("siralama")}


def veri(s: Session, f: Filtre | None = None, organizasyon_id: int | None = None) -> pd.DataFrame:
    df = dataset.aktif_veri(s)
    f = f or Filtre()
    if organizasyon_id is not None and not df.empty:
        org = s.get(Organizasyon, organizasyon_id)
        if org and not plans.plan(org.plan_kodu).bolge_tumu:
            secim = f.bolgeler or sorted(df["bolge"].dropna().unique())
            f.bolgeler = list(secim)[: plans.BASLANGIC_BOLGE_LIMITI]
    if not df.empty:
        df = df.assign(fiyat_bandi=market.fiyat_bandi(df))
    return f.uygula(df)


def genel_bakis(df: pd.DataFrame) -> dict:
    return {
        "urun": len(df), "marka": int(df["marka"].nunique()), "alt_kategori": int(df["yaprak_kategori"].nunique()),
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
               min_support: float = 0.01, min_confidence: float = 0.2, k: int | None = None) -> dict:
    kur, kmeta = apriori.ozellik_birlikteligi(df, min_support=min_support, min_confidence=min_confidence)
    seg, smeta = segmentation.segmentle(df, k=k)
    sonuc = {
        "apriori": kur, "apriori_meta": kmeta, "segment": seg, "segment_meta": smeta,
        "regresyon": regression.degerlendir(df, favori_dahil=favori_dahil),
        "anomali": anomaly.fiyat_anomalileri(df), "cok_degiskenli_anomali": anomaly.cok_degiskenli(df),
        "zaman_serisi": timeseries.fiyat_endeksi(dataset.fiyat_gecmisi(s)),
    }
    if organizasyon_id is not None:
        satirlar = satici_satirlari(s, organizasyon_id)
        if not satirlar.empty:
            sonuc["sepet"], sonuc["sepet_meta"] = apriori.sepet_birlikteligi(satirlar, min_support=min_support,
                                                                               min_confidence=min_confidence)
    return sonuc


def danisman(s: Session, df: pd.DataFrame, bolge: str | None = None, llm: bool = False, soru: str | None = None) -> dict:
    kb = kaynak_bilgisi(s) or {}
    kaynak = f"Tarama #{kb.get('tarama_id')} · {kb.get('kaynak')} · {kb.get('tarih')}"
    liste = advisor.icgoruler(df, kaynak, bolge)
    sonuc = {"icgoruler": liste, "llm": None, "llm_hata": None}
    cfg = ayarlar()
    if llm and cfg.llm_api_anahtari and liste:
        try:
            sonuc["llm"] = advisor.llm_ozeti(liste, cfg.llm_api_anahtari, cfg.llm_model, soru=soru)
        except Exception as e:
            sonuc["llm_hata"] = f"{type(e).__name__}: {str(e)[:200]}"
    elif llm:
        sonuc["llm_hata"] = "ANTHROPIC_API_KEY tanımlı değil; yalnız kural tabanlı içgörüler gösteriliyor."
    return sonuc


def fiyat_takibi(s: Session, f: Filtre | None = None) -> dict:
    g = dataset.fiyat_gecmisi(s)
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


def satici_ozeti(s: Session, organizasyon_id: int) -> pd.DataFrame:
    """GERÇEK satış: yalnız yetkili satıcının kendi sipariş satırlarından. İptal edilenler hariç."""
    d = satici_satirlari(s, organizasyon_id)
    if d.empty:
        return d
    d = d[~d["durum"].fillna("").str.lower().isin({"cancelled", "unsupplied", "returned"})]
    return (d.groupby(["urun_icerik_id", "urun_adi"], dropna=False)
            .agg(siparis=("siparis_no", "nunique"), adet=("adet", "sum"), ciro=("satir_tutari", "sum"))
            .reset_index().sort_values("ciro", ascending=False))


def rapor(s: Session, df: pd.DataFrame, bicim: str, kapsam: str, organizasyon_id: int | None = None) -> bytes:
    kb = kaynak_bilgisi(s) or {}
    if bicim == "xlsx":
        return builder.excel_raporu(df, kb, kapsam)
    if bicim == "pdf":
        if organizasyon_id is not None:
            org = s.get(Organizasyon, organizasyon_id)
            if org and not plans.ozellik_var_mi(org.plan_kodu, "pdf_rapor"):
                raise plans.PlanLimitiAsildi("PDF rapor Profesyonel ve Kurumsal planlarda vardır.")
        kaynak = f"Tarama #{kb.get('tarama_id')}"
        return builder.pdf_raporu(df, kb, kapsam, icgoruler=advisor.icgoruler(df, kaynak))
    raise ValueError("Biçim xlsx ya da pdf olmalı.")
