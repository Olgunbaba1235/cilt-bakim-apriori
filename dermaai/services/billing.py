"""Sağlayıcıdan bağımsız abonelik/ödeme altyapısı.

Akış:
  1. Hesap sahibi plan seçer → `plan_talebi()` bir OdemeTalebi (durum=bekliyor) oluşturur ve seçili
     sağlayıcıdan ödeme bağlantısı ister. Organizasyonun planı DEĞİŞMEZ.
  2. Ödeme sağlayıcısı, imzalı webhook ile ödemeyi bildirir → `webhook_isle()` imzayı doğrular →
     `odeme_onayla()` planı etkinleştirir. Ya da platform yöneticisi, ödemeyi banka/fatura üzerinden
     doğruladıktan sonra CLI ile `odeme_onayla()` çağırır.
  3. Kullanıcı hiçbir API çağrısıyla kendi planını yükseltemez.

Yeni bir sağlayıcı (iyzico, PayTR, Stripe…) eklemek için `OdemeSaglayici` arayüzünü uygulayan bir
adaptör yazıp `SAGLAYICILAR` sözlüğüne eklemek yeterlidir.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
import os
import secrets
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Kullanici, OdemeTalebi, Organizasyon
from ..config import ayarlar
from . import plans


class OdemeHatasi(Exception):
    pass


class OdemeSaglayici(Protocol):
    ad: str

    def odeme_baslat(self, talep: OdemeTalebi) -> str | None:
        """Kullanıcının yönlendirileceği ödeme adresi; yoksa None (satış ekibi iletişime geçer)."""

    def webhook_dogrula(self, govde: bytes, basliklar: dict[str, str]) -> tuple[str, str]:
        """İmzayı doğrular, (dis_referans, durum) döner. durum: odendi | basarisiz | iptal."""


class ManuelSaglayici:
    """Ödeme entegrasyonu yokken: talep kaydedilir, ödeme fatura/havale ile alınır, yönetici onaylar."""
    ad = "manuel"

    def odeme_baslat(self, talep: OdemeTalebi) -> str | None:
        return None

    def webhook_dogrula(self, govde: bytes, basliklar: dict[str, str]) -> tuple[str, str]:
        raise OdemeHatasi("Manuel sağlayıcının webhook'u yoktur.")


class HmacWebhookSaglayici:
    """Referans adaptör: HMAC-SHA256 imzalı JSON webhook ({"referans": ..., "durum": ...}).

    Gerçek bir sağlayıcı adaptörü yazılırken imza başlığı ve gövde biçimi o sağlayıcınınkine göre uyarlanır.
    """
    ad = "hmac"

    def __init__(self, gizli: str | None = None):
        self.gizli = gizli if gizli is not None else os.getenv("ODEME_WEBHOOK_SECRET", "")

    def odeme_baslat(self, talep: OdemeTalebi) -> str | None:
        return None

    def webhook_dogrula(self, govde: bytes, basliklar: dict[str, str]) -> tuple[str, str]:
        if not self.gizli:
            raise OdemeHatasi("ODEME_WEBHOOK_SECRET tanımlı değil.")
        imza = {k.lower(): v for k, v in basliklar.items()}.get("x-dermaai-imza", "")
        beklenen = hmac.new(self.gizli.encode(), govde, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(imza.encode(), beklenen.encode()):
            raise OdemeHatasi("Geçersiz webhook imzası.")
        try:
            veri = json.loads(govde)
            veri["referans"], veri["durum"]
        except (ValueError, KeyError, TypeError) as e:
            raise OdemeHatasi("Webhook gövdesi geçersiz.") from e
        if veri.get("durum") not in ("odendi", "basarisiz", "iptal"):
            raise OdemeHatasi("Geçersiz durum.")
        return str(veri["referans"]), veri["durum"]


SAGLAYICILAR = {"manuel": ManuelSaglayici, "hmac": HmacWebhookSaglayici}


def saglayici(ad: str | None = None) -> OdemeSaglayici:
    ad = ad or os.getenv("ODEME_SAGLAYICI", "manuel")
    if ad not in SAGLAYICILAR:
        raise OdemeHatasi(f"Bilinmeyen ödeme sağlayıcısı: {ad}")
    if ad == "hmac" and ayarlar().ortam == "production":
        raise OdemeHatasi("Ödeme simülasyonu yalnız test ve geliştirme ortamlarında kullanılabilir.")
    return SAGLAYICILAR[ad]()


def plan_talebi(s: Session, kullanici: Kullanici, plan_kodu: str, donem_gun: int = 30,
                saglayici_adi: str | None = None) -> dict:
    if kullanici.rol != "sahip":
        raise plans.PlanLimitiAsildi("Plan değişikliğini yalnız hesap sahibi talep edebilir.")
    if plan_kodu not in plans.PLANLAR:
        raise ValueError("Geçersiz plan.")
    sg = saglayici(saglayici_adi)
    org = _kurulus_kilitle(s, kullanici.organizasyon_id)
    talep = s.scalar(select(OdemeTalebi).where(OdemeTalebi.organizasyon_id == org.id, OdemeTalebi.plan_kodu == plan_kodu,
                     OdemeTalebi.saglayici == sg.ad, OdemeTalebi.durum == "bekliyor").order_by(OdemeTalebi.id.desc()).limit(1))
    if talep is None:
        talep = OdemeTalebi(organizasyon_id=org.id, plan_kodu=plan_kodu, saglayici=sg.ad,
                        durum="bekliyor", dis_referans=f"dai_{secrets.token_urlsafe(16)}",
                        tutar=plans.plan(plan_kodu).aylik_fiyat, donem_gun=donem_gun, talep_eden_id=kullanici.id)
        s.add(talep)
        s.flush()
    url = sg.odeme_baslat(talep)
    return {"talep_id": talep.id, "referans": talep.dis_referans, "durum": talep.durum, "odeme_url": url, "test": sg.ad == "hmac",
            "mesaj": ("Ödeme sayfasına yönlendiriliyorsunuz." if url else
                      "Talebiniz alındı. Ödeme tamamlanıp onaylandığında planınız etkinleşir; satış ekibimiz sizinle iletişime geçecek.")}


def _kurulus_kilitle(s: Session, org_id: int) -> Organizasyon:
    return s.scalar(select(Organizasyon).where(Organizasyon.id == org_id).with_for_update().execution_options(populate_existing=True))


def abonelik_iptal(s: Session, k: Kullanici) -> Organizasyon:
    org = _kurulus_kilitle(s, k.organizasyon_id)
    if org.abonelik_durumu in {"aktif", "deneme"}:
        bitis = plans._tz(org.abonelik_bitis)
        org.abonelik_durumu = "sonlanacak" if bitis is not None and bitis > plans._simdi() else "iptal"
    for talep in s.scalars(select(OdemeTalebi).where(OdemeTalebi.organizasyon_id == org.id, OdemeTalebi.durum == "bekliyor")):
        talep.durum = "iptal"
        talep.guncelleme = plans._simdi()
    return org


def odeme_onayla(s: Session, dis_referans: str, durum: str = "odendi", *, saglayici_adi: str | None = None) -> OdemeTalebi:
    """Ödemenin GERÇEKTEN alındığı doğrulandıktan sonra çağrılır (webhook ya da yönetici CLI)."""
    t = s.scalar(select(OdemeTalebi).where(OdemeTalebi.dis_referans == dis_referans))
    if t is None or (saglayici_adi is not None and t.saglayici != saglayici_adi):
        raise OdemeHatasi("Ödeme talebi bulunamadı.")
    org = _kurulus_kilitle(s, t.organizasyon_id)
    s.refresh(t)
    if t.durum != "bekliyor":
        return t  # terminal states are idempotent, including rejected or canceled attempts
    t.durum = durum
    t.guncelleme = dt.datetime.now(dt.timezone.utc)
    if durum == "odendi":
        simdi = dt.datetime.now(dt.timezone.utc)
        mevcut_bitis = plans._tz(org.abonelik_bitis)
        baslangic = mevcut_bitis if (org.abonelik_durumu == "aktif" and org.plan_kodu == t.plan_kodu
                                     and mevcut_bitis and mevcut_bitis > simdi) else simdi
        org.plan_kodu = t.plan_kodu
        org.abonelik_durumu = "aktif"
        org.abonelik_bitis = baslangic + dt.timedelta(days=t.donem_gun)
    s.flush()
    return t


def webhook_isle(s: Session, saglayici_adi: str, govde: bytes, basliklar: dict[str, str]) -> OdemeTalebi:
    referans, durum = saglayici(saglayici_adi).webhook_dogrula(govde, basliklar)
    return odeme_onayla(s, referans, durum, saglayici_adi=saglayici_adi)


def talepler(s: Session, organizasyon_id: int) -> list[OdemeTalebi]:
    return list(s.scalars(select(OdemeTalebi).where(OdemeTalebi.organizasyon_id == organizasyon_id)
                          .order_by(OdemeTalebi.id.desc())))
