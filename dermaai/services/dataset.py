"""Veritabanından analiz için DataFrame okuma (aktif veri seti, geçmiş, taramalar)."""
from __future__ import annotations

import pandas as pd
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from .. import governance
from ..db.models import SATICI_TARAMA_KAYNAKLARI, Tarama, TaramaHatasiKaydi, Urun, UrunAnlik

URUN_KOLONLARI = [Urun.ad, Urun.marka, Urun.yaprak_kategori, Urun.bolge, Urun.url, Urun.birim, Urun.birim_miktar,
                  Urun.paket_adedi, Urun.icerikler, Urun.grup_id]
ANLIK_KOLONLARI = [UrunAnlik.urun_id, UrunAnlik.tarama_id, UrunAnlik.liste_sirasi, UrunAnlik.siralama, UrunAnlik.fiyat,
                   UrunAnlik.liste_fiyati, UrunAnlik.indirim_orani, UrunAnlik.puan, UrunAnlik.puan_sayisi,
                   UrunAnlik.favori_sayisi, UrunAnlik.siparis_rozeti_min, UrunAnlik.siparis_rozeti_metin,
                   UrunAnlik.reklam, UrunAnlik.kampanyalar, UrunAnlik.ozellikler, UrunAnlik.resmi_satici,
                   UrunAnlik.kargo_bedava, UrunAnlik.birim_fiyat_100, UrunAnlik.nav_kategori_id]


VERI_MODLARI = ("gercek", "demo")


def _mod_kosulu(mod: str):
    if mod not in VERI_MODLARI:
        raise ValueError("Veri modu 'gercek' ya da 'demo' olmalı.")
    if mod == "demo":
        return Tarama.karantina.is_(True)
    # Ticari gösterim yalnız kaynak kaydının şu an izin verdiği kaynaklardan (durdurulan kaynak anında düşer).
    return and_(Tarama.karantina.is_(False), Tarama.kaynak.in_(governance.gosterilebilir_tarama_kodlari()))


def gosterilemeyen_veri_var(s: Session) -> bool:
    """Veritabanında, kaynağı şu an ticari gösterime kapalı (durdurulmuş ya da hakkı değişmiş) ortak katalog verisi var mı?
    Kayıtlı raporlar hangi kaynaktan üretildiğini saklamaz; böyle bir durumda indirilmeleri kapatılır (fail-closed)."""
    acik = [*governance.gosterilebilir_tarama_kodlari(), *SATICI_TARAMA_KAYNAKLARI]
    return s.scalar(select(Tarama.id).where(Tarama.terfi.is_(True), Tarama.karantina.is_(False), Tarama.kaynak.notin_(acik)).limit(1)) is not None


def aktif_tarama(s: Session, mod: str = "gercek") -> Tarama | None:
    """gercek: terfi etmiş, karantinada olmayan en son tarama. demo: karantinadaki (eski) veri."""
    return s.scalar(select(Tarama).where(Tarama.terfi.is_(True), _mod_kosulu(mod))
                    .order_by(Tarama.baslangic.desc(), Tarama.id.desc()).limit(1))


def _sorgu_df(s: Session, sorgu) -> pd.DataFrame:
    sonuc = s.execute(sorgu)
    return pd.DataFrame(sonuc.fetchall(), columns=list(sonuc.keys()))


def _urun_bilgisi(df: pd.DataFrame) -> pd.DataFrame:
    bilgiler = df.pop("urun_bilgisi")
    for kolon in (alan.key for alan in URUN_KOLONLARI if alan.key in df.columns):
        df[kolon] = [veri.get(kolon, eski) if isinstance(veri, dict) else eski
                     for veri, eski in zip(bilgiler, df[kolon])]
    return df


def aktif_veri(s: Session, reklam_dahil: bool = False, mod: str = "gercek") -> pd.DataFrame:
    t = aktif_tarama(s, mod)
    if t is None:
        return pd.DataFrame()
    q = (select(*ANLIK_KOLONLARI, *URUN_KOLONLARI, UrunAnlik.urun_bilgisi).join(Urun, Urun.id == UrunAnlik.urun_id)
         .where(UrunAnlik.tarama_id == t.id))
    if not reklam_dahil:
        q = q.where(UrunAnlik.reklam.is_(False))
    df = _urun_bilgisi(_sorgu_df(s, q))
    return tipleri_duzelt(df)


def zengin_alanlar(s: Session, mod: str = "gercek") -> pd.DataFrame:
    """Aktif taramanın ürün başına zengin alanları (kategori yolu, satıcı, teklifler, yorum özeti) — `urun_bilgisi` JSON'undan. Yoksa boş."""
    t = aktif_tarama(s, mod)
    if t is None:
        return pd.DataFrame()
    satirlar = []
    for uid, bilgi, sid in s.execute(select(UrunAnlik.urun_id, UrunAnlik.urun_bilgisi, UrunAnlik.satici_id).where(UrunAnlik.tarama_id == t.id, UrunAnlik.reklam.is_(False))):
        b = bilgi if isinstance(bilgi, dict) else {}
        satirlar.append({"urun_id": uid, "satici_id": sid, **{a: b.get(a) for a in ("kategori_yolu", "satici", "teklifler", "yorum_ozeti")}})
    return pd.DataFrame(satirlar)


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


def fiyat_gecmisi(s: Session, urun_idler: list[int] | None = None, mod: str = "gercek") -> pd.DataFrame:
    gozlemler = (select(func.max(Tarama.id)).where(Tarama.terfi.is_(True), _mod_kosulu(mod))
                  .group_by(Tarama.baslangic))
    q = (select(UrunAnlik.urun_id, UrunAnlik.tarama_id, Tarama.baslangic.label("zaman"), UrunAnlik.fiyat,
                UrunAnlik.liste_fiyati, UrunAnlik.indirim_orani, UrunAnlik.puan, UrunAnlik.puan_sayisi,
                UrunAnlik.favori_sayisi, UrunAnlik.liste_sirasi, UrunAnlik.kampanyalar, Urun.ad, Urun.marka,
                Urun.bolge, Urun.yaprak_kategori, Urun.icerikler, UrunAnlik.urun_bilgisi,
                Tarama.kaynak, Tarama.parametreler["kaynak_adi"].as_string().label("kaynak_adi"),
                UrunAnlik.urun_bilgisi["inci_beyan"].label("inci_beyan"))
         .join(Tarama, Tarama.id == UrunAnlik.tarama_id).join(Urun, Urun.id == UrunAnlik.urun_id)
         .where(Tarama.id.in_(gozlemler), UrunAnlik.reklam.is_(False)))
    if urun_idler:
        q = q.where(UrunAnlik.urun_id.in_(urun_idler))
    df = tipleri_duzelt(_urun_bilgisi(_sorgu_df(s, q)))
    if not df.empty:
        df["zaman"] = pd.to_datetime(df["zaman"], utc=True)
    return df


def taramalar(s: Session, organizasyon_id: int | None = None, *, mod: str | None = None,
              limit: int | None = None, offset: int = 0) -> pd.DataFrame:
    """Tarama geçmişi. Satıcı API senkronları yalnız sahibi organizasyona gösterilir."""
    q = select(Tarama.id, Tarama.kaynak, Tarama.baslangic, Tarama.bitis, Tarama.durum, Tarama.robots_uyumlu,
               Tarama.planlanan_sayfa, Tarama.basarili_sayfa, Tarama.kapsama, Tarama.kayit_sayisi, Tarama.tekil_urun,
               Tarama.terfi, Tarama.karantina, Tarama.terfi_gerekceleri, Tarama.notlar
               ).order_by(Tarama.baslangic.desc(), Tarama.id.desc())
    karsilastirma = Tarama.kaynak.not_in(SATICI_TARAMA_KAYNAKLARI)
    if organizasyon_id is not None:
        karsilastirma = or_(karsilastirma, Tarama.parametreler["organizasyon_id"].as_integer() == organizasyon_id)
    q = q.where(karsilastirma)
    if mod is not None:
        q = q.where(_mod_kosulu(mod))
    return _sorgu_df(s, q.limit(limit).offset(offset))


def tarama_detay(s: Session, tarama_id: int) -> dict | None:
    t = s.get(Tarama, tarama_id)
    if t is None:
        return None
    hatalar = _sorgu_df(s, select(TaramaHatasiKaydi.zaman, TaramaHatasiKaydi.url, TaramaHatasiKaydi.asama,
                                  TaramaHatasiKaydi.tur, TaramaHatasiKaydi.mesaj)
                        .where(TaramaHatasiKaydi.tarama_id == tarama_id))
    return {"tarama": t, "kalite": t.kalite or {}, "hatalar": hatalar}
