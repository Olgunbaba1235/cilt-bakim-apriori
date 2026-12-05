"""Veritabanından analiz için DataFrame okuma (aktif veri seti, geçmiş, taramalar)."""
from __future__ import annotations

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Tarama, TaramaHatasiKaydi, Urun, UrunAnlik

URUN_KOLONLARI = [Urun.ad, Urun.marka, Urun.yaprak_kategori, Urun.bolge, Urun.url, Urun.birim, Urun.birim_miktar,
                  Urun.paket_adedi, Urun.icerikler]
ANLIK_KOLONLARI = [UrunAnlik.urun_id, UrunAnlik.tarama_id, UrunAnlik.liste_sirasi, UrunAnlik.siralama, UrunAnlik.fiyat,
                   UrunAnlik.liste_fiyati, UrunAnlik.indirim_orani, UrunAnlik.puan, UrunAnlik.puan_sayisi,
                   UrunAnlik.favori_sayisi, UrunAnlik.siparis_rozeti_min, UrunAnlik.siparis_rozeti_metin,
                   UrunAnlik.reklam, UrunAnlik.kampanyalar, UrunAnlik.ozellikler, UrunAnlik.resmi_satici,
                   UrunAnlik.kargo_bedava, UrunAnlik.birim_fiyat_100, UrunAnlik.nav_kategori_id]


def aktif_tarama(s: Session) -> Tarama | None:
    return s.scalar(select(Tarama).where(Tarama.terfi.is_(True)).order_by(Tarama.baslangic.desc(), Tarama.id.desc()).limit(1))


def _sorgu_df(s: Session, sorgu) -> pd.DataFrame:
    sonuc = s.execute(sorgu)
    return pd.DataFrame(sonuc.fetchall(), columns=list(sonuc.keys()))


def aktif_veri(s: Session, reklam_dahil: bool = False) -> pd.DataFrame:
    t = aktif_tarama(s)
    if t is None:
        return pd.DataFrame()
    q = (select(*ANLIK_KOLONLARI, *URUN_KOLONLARI).join(Urun, Urun.id == UrunAnlik.urun_id)
         .where(UrunAnlik.tarama_id == t.id))
    if not reklam_dahil:
        q = q.where(UrunAnlik.reklam.is_(False))
    df = _sorgu_df(s, q)
    return tipleri_duzelt(df)


def tipleri_duzelt(df: pd.DataFrame) -> pd.DataFrame:
    """Sayısal kolonları float yapar; None → NaN (asla 0 değil)."""
    for k in ["fiyat", "liste_fiyati", "indirim_orani", "puan", "puan_sayisi", "favori_sayisi", "siparis_rozeti_min",
              "birim_fiyat_100", "liste_sirasi", "birim_miktar"]:
        if k in df:
            df[k] = pd.to_numeric(df[k], errors="coerce").astype("float64")
    for k in ["icerikler", "kampanyalar"]:
        if k in df:
            df[k] = df[k].map(lambda v: v if isinstance(v, list) else [])
    if "ozellikler" in df:
        df["ozellikler"] = df["ozellikler"].map(lambda v: v if isinstance(v, dict) else {})
    return df


def fiyat_gecmisi(s: Session, urun_idler: list[int] | None = None) -> pd.DataFrame:
    q = (select(UrunAnlik.urun_id, UrunAnlik.tarama_id, Tarama.baslangic.label("zaman"), UrunAnlik.fiyat,
                UrunAnlik.liste_fiyati, UrunAnlik.indirim_orani, UrunAnlik.puan, UrunAnlik.puan_sayisi,
                UrunAnlik.favori_sayisi, UrunAnlik.liste_sirasi, UrunAnlik.kampanyalar, Urun.ad, Urun.marka,
                Urun.bolge, Urun.yaprak_kategori)
         .join(Tarama, Tarama.id == UrunAnlik.tarama_id).join(Urun, Urun.id == UrunAnlik.urun_id)
         .where(Tarama.terfi.is_(True), UrunAnlik.reklam.is_(False)))
    if urun_idler:
        q = q.where(UrunAnlik.urun_id.in_(urun_idler))
    df = tipleri_duzelt(_sorgu_df(s, q))
    if not df.empty:
        df["zaman"] = pd.to_datetime(df["zaman"], utc=True)
    return df


def taramalar(s: Session) -> pd.DataFrame:
    q = select(Tarama.id, Tarama.kaynak, Tarama.baslangic, Tarama.bitis, Tarama.durum, Tarama.robots_uyumlu,
               Tarama.planlanan_sayfa, Tarama.basarili_sayfa, Tarama.kapsama, Tarama.kayit_sayisi, Tarama.tekil_urun,
               Tarama.terfi, Tarama.terfi_gerekceleri, Tarama.notlar).order_by(Tarama.baslangic.desc())
    return _sorgu_df(s, q)


def tarama_detay(s: Session, tarama_id: int) -> dict | None:
    t = s.get(Tarama, tarama_id)
    if t is None:
        return None
    hatalar = _sorgu_df(s, select(TaramaHatasiKaydi.zaman, TaramaHatasiKaydi.url, TaramaHatasiKaydi.asama,
                                  TaramaHatasiKaydi.tur, TaramaHatasiKaydi.mesaj)
                        .where(TaramaHatasiKaydi.tarama_id == tarama_id))
    return {"tarama": t, "kalite": t.kalite or {}, "hatalar": hatalar}
