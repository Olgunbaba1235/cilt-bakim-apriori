"""Organizasyon, kullanıcı ve abonelik yönetimi."""
from __future__ import annotations

import datetime as dt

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
          plan_kodu: str = "baslangic", deneme_gun: int = 14) -> Kullanici:
    eposta = _eposta(eposta)
    if s.scalar(select(Kullanici.id).where(Kullanici.eposta == eposta)):
        raise ValueError("Bu e-posta ile kayıtlı kullanıcı var.")
    org = Organizasyon(ad=organizasyon_adi.strip(), plan_kodu=plans.plan(plan_kodu).kod, abonelik_durumu="deneme",
                       abonelik_bitis=dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=deneme_gun))
    s.add(org)
    s.flush()
    k = Kullanici(organizasyon_id=org.id, eposta=eposta, sifre_ozeti=sifre_ozeti(sifre), ad_soyad=ad_soyad, rol="sahip")
    s.add(k)
    s.flush()
    return k


def giris(s: Session, eposta: str, sifre: str) -> tuple[Kullanici, str]:
    k = s.scalar(select(Kullanici).where(Kullanici.eposta == _eposta(eposta)))
    if k is None or not k.aktif or not sifre_dogrula(sifre, k.sifre_ozeti):
        raise YetkiHatasi("E-posta ya da parola hatalı.")
    return k, token_uret(k.id, k.organizasyon_id, k.rol)


def kullanici_ekle(s: Session, yonetici: Kullanici, eposta: str, sifre: str, rol: str = "analist",
                   ad_soyad: str | None = None) -> Kullanici:
    if yonetici.rol not in YONETIM_ROLLERI:
        raise YetkiHatasi("Kullanıcı eklemek için yönetici yetkisi gerekir.")
    if rol not in ROLLER or rol == "sahip":
        raise ValueError("Geçersiz rol.")
    org = s.get(Organizasyon, yonetici.organizasyon_id)
    sayi = s.scalar(select(func.count()).select_from(Kullanici).where(Kullanici.organizasyon_id == org.id, Kullanici.aktif.is_(True)))
    plans.limit_kontrol(org.plan_kodu, "kullanici", sayi)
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
    k = s.get(Kullanici, kullanici_id)
    if k is None or k.organizasyon_id != yonetici.organizasyon_id:
        raise YetkiHatasi("Kullanıcı bulunamadı.")
    if k.rol == "sahip":
        raise YetkiHatasi("Hesap sahibi pasifleştirilemez.")
    k.aktif = aktif


def plan_degistir(s: Session, yonetici: Kullanici, plan_kodu: str) -> Organizasyon:
    """Ödeme entegrasyonu yoktur; bu işlem yalnız sahip tarafından ve kayıt amaçlı yapılır."""
    if yonetici.rol != "sahip":
        raise YetkiHatasi("Planı yalnız hesap sahibi değiştirebilir.")
    if plan_kodu not in plans.PLANLAR:
        raise ValueError("Geçersiz plan.")
    org = s.get(Organizasyon, yonetici.organizasyon_id)
    org.plan_kodu = plan_kodu
    return org


def demo_talebi(s: Session, ad_soyad: str, eposta: str, sirket: str | None = None, mesaj: str | None = None) -> DemoTalebi:
    if not ad_soyad.strip():
        raise ValueError("Ad soyad gerekli.")
    t = DemoTalebi(ad_soyad=ad_soyad.strip()[:200], eposta=_eposta(eposta), sirket=(sirket or "")[:200] or None,
                   mesaj=(mesaj or "")[:4000] or None)
    s.add(t)
    s.flush()
    return t
