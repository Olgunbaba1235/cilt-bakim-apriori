"""Toplama orkestrasyonu: kamu taraması, eski veri aktarımı, satıcı API senkronu, günlük güncelleme."""
from __future__ import annotations

import datetime as dt

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..collectors import trendyol_public
from ..collectors.trendyol_public import TaramaHatasi, TaramaSonucu
from ..collectors.trendyol_seller import SaticiApiHatasi, SaticiKimligi, TrendyolSaticiIstemcisi
from ..config import Ayarlar, ayarlar
from ..db.models import SaticiBaglantisi, SaticiSiparisSatiri, Tarama, TaramaHatasiKaydi
from .commercial import alarmlari_degerlendir
from .ingestion import taramayi_kaydet
from .security import sifre_coz, sifrele


class ToplamaDevreDisi(Exception):
    pass


def kamu_taramasi(s: Session, cfg: Ayarlar | None = None, sayfa: int | None = None, kategoriler=None,
                  gunluk=print, oturum=None) -> Tarama:
    cfg = cfg or ayarlar()
    if not cfg.kamu_toplama_acik:
        raise ToplamaDevreDisi(
            "Kamu sayfası toplama kapalı (TRENDYOL_PUBLIC_COLLECTION_ENABLED=false). Trendyol kullanım koşullarını "
            "inceleyip izin verdiğinizden emin olduktan sonra açın; yetkili satıcı verisi için satıcı API bağlantısını kullanın.")
    with (oturum or requests.Session()) as o:
        sonuc, kayitlar = trendyol_public.topla(o, sayfa or cfg.kamu_sayfa_sayisi, kategoriler, ajan=cfg.kullanici_ajani,
                                               bekleme=(cfg.istek_bekleme_min, cfg.istek_bekleme_max),
                                               ham_klasor=cfg.ham_klasor, gunluk=gunluk)
    tarama = taramayi_kaydet(s, sonuc, kayitlar, cfg=cfg)
    if tarama.terfi:
        alarmlari_degerlendir(s, tarama)
    gunluk(f"Tarama #{tarama.id}: {tarama.durum}, kapsama %{tarama.kapsama*100:.0f}, "
           f"{'aktif veri setine alındı' if tarama.terfi else 'aktif veri seti DEĞİŞMEDİ: ' + '; '.join(tarama.terfi_gerekceleri or [])}")
    return tarama


def satici_baglantisi_kaydet(s: Session, organizasyon_id: int, satici_id: str, api_anahtari: str, api_sirri: str) -> SaticiBaglantisi:
    b = s.scalar(select(SaticiBaglantisi).where(SaticiBaglantisi.organizasyon_id == organizasyon_id))
    if b is None:
        b = SaticiBaglantisi(organizasyon_id=organizasyon_id, satici_id=satici_id, api_anahtari_sifreli="", api_sirri_sifreli="")
        s.add(b)
    b.satici_id = satici_id.strip()
    b.api_anahtari_sifreli = sifrele(api_anahtari.strip())
    b.api_sirri_sifreli = sifrele(api_sirri.strip())
    s.flush()
    return b


def satici_senkron(s: Session, organizasyon_id: int, gun: int = 30, oturum=None, istemci=None) -> Tarama:
    b = s.scalar(select(SaticiBaglantisi).where(SaticiBaglantisi.organizasyon_id == organizasyon_id))
    if b is None:
        raise ToplamaDevreDisi("Bu organizasyon için Trendyol satıcı API bağlantısı yok.")
    bitis = dt.datetime.now(dt.timezone.utc)
    baslangic = bitis - dt.timedelta(days=min(gun, 90))
    sonuc = TaramaSonucu(kaynak="trendyol_seller_api", baslangic=bitis.isoformat(), planlanan_sayfa=1,
                         parametreler={"gun": gun, "organizasyon_id": organizasyon_id})
    tarama = Tarama(kaynak=sonuc.kaynak, baslangic=bitis, durum="running", robots_uyumlu=True, planlanan_sayfa=1,
                    parametreler=sonuc.parametreler)
    s.add(tarama)
    s.flush()
    satir_sayisi = 0
    try:
        istemci = istemci or TrendyolSaticiIstemcisi(
            SaticiKimligi(b.satici_id, sifre_coz(b.api_anahtari_sifreli), sifre_coz(b.api_sirri_sifreli)),
            oturum or requests.Session())
        for satir in istemci.siparis_satirlari(baslangic, bitis):
            mevcut = s.scalar(select(SaticiSiparisSatiri).where(
                SaticiSiparisSatiri.organizasyon_id == organizasyon_id,
                SaticiSiparisSatiri.paket_id == (str(satir["paket_id"]) if satir["paket_id"] is not None else None),
                SaticiSiparisSatiri.barkod == satir["barkod"]))
            veri = {**satir, "paket_id": str(satir["paket_id"]) if satir["paket_id"] is not None else None}
            if mevcut is None:
                s.add(SaticiSiparisSatiri(organizasyon_id=organizasyon_id, tarama_id=tarama.id, **veri))
            else:
                for k, v in veri.items():
                    setattr(mevcut, k, v)
            satir_sayisi += 1
        tarama.durum, tarama.basarili_sayfa, tarama.kapsama = "success", 1, 1.0
        b.son_senkron = bitis
    except (SaticiApiHatasi, requests.RequestException) as e:
        tarama.durum = "failed"
        tarama.hatalar.append(TaramaHatasiKaydi(url="trendyol satici api", asama="istek", tur=type(e).__name__, mesaj=str(e)[:500]))
    tarama.kayit_sayisi = satir_sayisi
    tarama.bitis = dt.datetime.now(dt.timezone.utc)
    tarama.terfi = False  # satıcı verisi kamu veri setinin yerine geçmez; ayrı tablodadır
    s.flush()
    return tarama


def gunluk_guncelleme(s: Session, cfg: Ayarlar | None = None, gunluk=print) -> list[Tarama]:
    """Yetkilendirilmiş kaynaklar için günlük iş. Hiçbir kaynak yetkili değilse hiçbir şey yapmaz."""
    cfg = cfg or ayarlar()
    sonuc = []
    if cfg.kamu_toplama_acik:
        sonuc.append(kamu_taramasi(s, cfg, gunluk=gunluk))
    else:
        gunluk("Kamu toplama kapalı; atlandı.")
    for b in s.scalars(select(SaticiBaglantisi)):
        try:
            sonuc.append(satici_senkron(s, b.organizasyon_id))
        except Exception as e:  # bir satıcının hatası diğerlerini durdurmasın
            gunluk(f"Satıcı senkronu hatası (org {b.organizasyon_id}): {type(e).__name__}")
    if not sonuc:
        gunluk("Yetkili veri kaynağı yok; günlük güncelleme bir şey toplamadı.")
    return sonuc


__all__ = ["kamu_taramasi", "satici_baglantisi_kaydet", "satici_senkron", "gunluk_guncelleme", "ToplamaDevreDisi",
           "TaramaHatasi"]
