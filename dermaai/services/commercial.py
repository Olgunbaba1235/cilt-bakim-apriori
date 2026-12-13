"""Ticari özellikler: rakip/ürün takip listesi ve fiyat alarmları."""
from __future__ import annotations

import math

import pandas as pd
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, aliased

from ..analytics.pricing import KURALLAR, alarm_tetiklendi_mi
from ..db.models import AlarmOlayi, FiyatAlarmi, Organizasyon, Tarama, TakipOgesi, Urun, UrunAnlik
from . import plans

TAKIP_TURLERI = ("urun", "marka", "kategori")


def takip_ekle(s: Session, organizasyon_id: int, tur: str, referans: str, etiket: str | None = None) -> TakipOgesi:
    if tur not in TAKIP_TURLERI:
        raise ValueError("Takip türü urun, marka ya da kategori olmalı.")
    org = s.scalar(select(Organizasyon).where(Organizasyon.id == organizasyon_id).with_for_update())
    mevcut = s.scalar(select(TakipOgesi).where(TakipOgesi.organizasyon_id == organizasyon_id, TakipOgesi.tur == tur,
                                               TakipOgesi.referans == str(referans)))
    if mevcut:  # zaten takipteyse limit sayılmaz
        return mevcut
    sayi = s.scalar(select(func.count()).select_from(TakipOgesi).where(TakipOgesi.organizasyon_id == organizasyon_id))
    plans.limit_kontrol(org, "takip", sayi)
    o = TakipOgesi(organizasyon_id=organizasyon_id, tur=tur, referans=str(referans), etiket=etiket)
    s.add(o)
    s.flush()
    return o


def takip_sil(s: Session, organizasyon_id: int, oge_id: int) -> bool:
    """Yalnız kendi organizasyonunun öğesini siler. Başkasınınkine dokunmaz ve False döner."""
    o = s.get(TakipOgesi, oge_id)
    if o is None or o.organizasyon_id != organizasyon_id:
        return False
    s.delete(o)
    return True


def takip_listesi(s: Session, organizasyon_id: int) -> pd.DataFrame:
    r = s.execute(select(TakipOgesi.id, TakipOgesi.tur, TakipOgesi.referans, TakipOgesi.etiket, TakipOgesi.olusturma)
                  .where(TakipOgesi.organizasyon_id == organizasyon_id).order_by(TakipOgesi.tur, TakipOgesi.id))
    return pd.DataFrame(r.fetchall(), columns=list(r.keys()))


def alarm_ekle(s: Session, organizasyon_id: int, urun_id: int, kural: str, esik: float) -> FiyatAlarmi:
    if kural not in KURALLAR:
        raise ValueError(f"Kural şunlardan biri olmalı: {', '.join(KURALLAR)}")
    if not math.isfinite(esik) or esik <= 0:
        raise ValueError("Eşik pozitif olmalı.")
    if s.get(Urun, urun_id) is None:
        raise ValueError("Ürün bulunamadı.")
    org = s.scalar(select(Organizasyon).where(Organizasyon.id == organizasyon_id).with_for_update())
    sayi = s.scalar(select(func.count()).select_from(FiyatAlarmi).where(FiyatAlarmi.organizasyon_id == organizasyon_id,
                                                                         FiyatAlarmi.aktif.is_(True)))
    plans.limit_kontrol(org, "alarm", sayi)
    a = FiyatAlarmi(organizasyon_id=organizasyon_id, urun_id=urun_id, kural=kural, esik=esik)
    s.add(a)
    s.flush()
    return a


def alarm_sil(s: Session, organizasyon_id: int, alarm_id: int) -> bool:
    a = s.get(FiyatAlarmi, alarm_id)
    if a is None or a.organizasyon_id != organizasyon_id:
        return False
    a.aktif = False
    return True


def alarmlar(s: Session, organizasyon_id: int) -> pd.DataFrame:
    r = s.execute(select(FiyatAlarmi.id, FiyatAlarmi.urun_id, Urun.ad, Urun.marka, FiyatAlarmi.kural, FiyatAlarmi.esik,
                         FiyatAlarmi.aktif, FiyatAlarmi.olusturma)
                  .join(Urun, Urun.id == FiyatAlarmi.urun_id)
                  .where(FiyatAlarmi.organizasyon_id == organizasyon_id, FiyatAlarmi.aktif.is_(True)))
    return pd.DataFrame(r.fetchall(), columns=list(r.keys()))


def alarmlari_degerlendir(s: Session, tarama: Tarama) -> int:
    """Yeni terfi etmiş tarama için tüm aktif alarmları değerlendirir; tetiklenenleri olay olarak yazar."""
    if not tarama.terfi or tarama.karantina:
        return 0
    onceki = s.scalar(select(Tarama.id).where(Tarama.terfi.is_(True), Tarama.karantina.is_(False),
                                              Tarama.baslangic < tarama.baslangic)
                      .order_by(Tarama.baslangic.desc()).limit(1))
    yeni, eski = aliased(UrunAnlik), aliased(UrunAnlik)
    adaylar = (select(FiyatAlarmi.id, FiyatAlarmi.kural, FiyatAlarmi.esik, eski.fiyat, yeni.fiyat)
               .join(yeni, and_(yeni.tarama_id == tarama.id, yeni.urun_id == FiyatAlarmi.urun_id))
               .outerjoin(eski, and_(eski.tarama_id == onceki, eski.urun_id == FiyatAlarmi.urun_id))
               .where(FiyatAlarmi.aktif.is_(True), ~select(AlarmOlayi.id).where(
                   AlarmOlayi.alarm_id == FiyatAlarmi.id, AlarmOlayi.tarama_id == tarama.id).exists()))
    sayi = 0
    for aid, kural, esik, eski_fiyat, yeni_fiyat in s.execute(adaylar):
        if alarm_tetiklendi_mi(kural, esik, eski_fiyat, yeni_fiyat):
            s.add(AlarmOlayi(alarm_id=aid, tarama_id=tarama.id, onceki_fiyat=eski_fiyat, yeni_fiyat=yeni_fiyat))
            sayi += 1
    s.flush()
    return sayi


def alarm_olaylari(s: Session, organizasyon_id: int, okunmamis: bool = False) -> pd.DataFrame:
    q = (select(AlarmOlayi.id, AlarmOlayi.zaman, AlarmOlayi.onceki_fiyat, AlarmOlayi.yeni_fiyat, AlarmOlayi.okundu,
                FiyatAlarmi.kural, FiyatAlarmi.esik, Urun.ad, Urun.marka, Urun.url)
         .join(FiyatAlarmi, FiyatAlarmi.id == AlarmOlayi.alarm_id).join(Urun, Urun.id == FiyatAlarmi.urun_id)
         .where(FiyatAlarmi.organizasyon_id == organizasyon_id).order_by(AlarmOlayi.zaman.desc()))
    if okunmamis:
        q = q.where(AlarmOlayi.okundu.is_(False))
    r = s.execute(q)
    return pd.DataFrame(r.fetchall(), columns=list(r.keys()))
