"""Organizasyon, kullanıcı ve abonelik yönetimi."""
from __future__ import annotations

import datetime as dt
import secrets
from functools import lru_cache

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import DemoTalebi, Kullanici, Organizasyon
from . import plans
from .security import sifre_dogrula, sifre_ozeti, token_uret

ROLLER = ("sahip", "yonetici", "analist", "izleyici")
YONETIM_ROLLERI = ("sahip", "yonetici")


class YetkiHatasi(Exception):
    pass


def _eposta(e: str) -> str:
    e = (e or "").strip().lower()
    if "@" not in e or "." not in e.split("@")[-1] or len(e) > 254:
        raise ValueError("Geçerli bir e-posta adresi girin.")
    return e


def kayit(s: Session, organizasyon_adi: str, eposta: str, sifre: str, ad_soyad: str | None = None,
          deneme_gun: int = 14) -> Kullanici:
    """Yeni organizasyon her zaman Starter denemesiyle başlar. Ücretli plan yalnız onaylı ödemeyle açılır."""
    eposta = _eposta(eposta)
    if s.scalar(select(Kullanici.id).where(Kullanici.eposta == eposta)):
        raise ValueError("Bu e-posta ile kayıtlı kullanıcı var.")
    if not (organizasyon_adi or "").strip():
        raise ValueError("Organizasyon adı gerekli.")
    org = Organizasyon(ad=organizasyon_adi.strip()[:200], plan_kodu="baslangic", abonelik_durumu="deneme",
                       abonelik_bitis=dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=deneme_gun))
    s.add(org)
    s.flush()
    k = Kullanici(organizasyon_id=org.id, eposta=eposta, sifre_ozeti=sifre_ozeti(sifre), ad_soyad=ad_soyad, rol="sahip")
    s.add(k)
    s.flush()
    return k


@lru_cache
def _sahte_ozet() -> str:
    return sifre_ozeti(secrets.token_urlsafe(24))


def yazma_yetkisi(k: Kullanici) -> None:
    if k.rol == "izleyici":
        raise YetkiHatasi("İzleyici rolü yalnız görüntüleyebilir.")


def kimlik_dogrula(s: Session, eposta: str, sifre: str) -> Kullanici:
    k = s.scalar(select(Kullanici).where(Kullanici.eposta == _eposta(eposta)))
    gecerli = sifre_dogrula(sifre, k.sifre_ozeti if k else _sahte_ozet())  # kullanıcı yoksa da aynı süre
    if k is None or not k.aktif or not gecerli:
        raise YetkiHatasi("E-posta ya da parola hatalı.")
    return k


def giris(s: Session, eposta: str, sifre: str, kod: str | None = None) -> tuple[Kullanici, str]:
    from .sessions import mfa_dogrula

    k = kimlik_dogrula(s, eposta, sifre)
    mfa_dogrula(s, k, kod)
    return k, token_uret(k.id, k.organizasyon_id, k.rol)


def kullanici_ekle(s: Session, yonetici: Kullanici, eposta: str, sifre: str, rol: str = "analist",
                   ad_soyad: str | None = None) -> Kullanici:
    if yonetici.rol not in YONETIM_ROLLERI:
        raise YetkiHatasi("Kullanıcı eklemek için yönetici yetkisi gerekir.")
    if rol not in ROLLER or rol == "sahip":
        raise ValueError("Geçersiz rol.")
    org = s.scalar(select(Organizasyon).where(Organizasyon.id == yonetici.organizasyon_id).with_for_update())
    sayi = s.scalar(select(func.count()).select_from(Kullanici).where(Kullanici.organizasyon_id == org.id, Kullanici.aktif.is_(True)))
    plans.limit_kontrol(org, "kullanici", sayi)
    eposta = _eposta(eposta)
    if s.scalar(select(Kullanici.id).where(Kullanici.eposta == eposta)):
        raise ValueError("Bu e-posta ile kayıtlı kullanıcı var.")
    k = Kullanici(organizasyon_id=org.id, eposta=eposta, sifre_ozeti=sifre_ozeti(sifre), rol=rol, ad_soyad=ad_soyad)
    s.add(k)
    s.flush()
    return k


def kullanicilar(s: Session, organizasyon_id: int) -> list[Kullanici]:
    return list(s.scalars(select(Kullanici).where(Kullanici.organizasyon_id == organizasyon_id).order_by(Kullanici.id)))


def kullanici_durumu(s: Session, yonetici: Kullanici, kullanici_id: int, aktif: bool) -> None:
    if yonetici.rol not in YONETIM_ROLLERI:
        raise YetkiHatasi("Yönetici yetkisi gerekir.")
    org = s.scalar(select(Organizasyon).where(Organizasyon.id == yonetici.organizasyon_id).with_for_update())
    k = s.get(Kullanici, kullanici_id)
    if k is None or k.organizasyon_id != yonetici.organizasyon_id:
        raise YetkiHatasi("Kullanıcı bulunamadı.")
    if k.rol == "sahip":
        raise YetkiHatasi("Hesap sahibi pasifleştirilemez.")
    if aktif and not k.aktif:  # yeniden etkinleştirme de plan limitine tabidir
        sayi = s.scalar(select(func.count()).select_from(Kullanici).where(Kullanici.organizasyon_id == org.id,
                                                                          Kullanici.aktif.is_(True)))
        plans.limit_kontrol(org, "kullanici", sayi)
    k.aktif = aktif


def demo_talebi(s: Session, ad_soyad: str, eposta: str, sirket: str | None = None, mesaj: str | None = None) -> DemoTalebi:
    if not ad_soyad.strip():
        raise ValueError("Ad soyad gerekli.")
    t = DemoTalebi(ad_soyad=ad_soyad.strip()[:200], eposta=_eposta(eposta), sirket=(sirket or "")[:200] or None,
                   mesaj=(mesaj or "")[:4000] or None)
    s.add(t)
    s.flush()
    return t
