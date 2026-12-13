"""Single-use invitations linked to a specific organization, address and role."""

import datetime as dt
import secrets

import jwt
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import EkipDaveti, Kullanici, Organizasyon, simdi
from ..db.session import tenant_bagla
from . import accounts, plans, sessions
from .security import amac_anahtari, sifre_ozeti


def olustur(s: Session, k: Kullanici, eposta: str, rol: str) -> str:
    plans.limit_kontrol(k.organizasyon, "kullanici", _uyeler(s, k.organizasyon_id))
    d = EkipDaveti(id=secrets.token_hex(16), organizasyon_id=k.organizasyon_id, eposta=accounts._eposta(eposta),
                   rol=rol, bitis=simdi() + dt.timedelta(hours=24))
    s.add(d)
    sessions.olay(s, k, "ekip_daveti_olusturuldu")
    return jwt.encode({"jti": d.id, "org": d.organizasyon_id, "exp": d.bitis}, amac_anahtari(b"team-invite-v1"), algorithm="HS256")


def kabul(s: Session, kod: str, eposta: str, sifre: str) -> Kullanici:
    try:
        veri = jwt.decode(kod, amac_anahtari(b"team-invite-v1"), algorithms=["HS256"],
                          options={"require": ["jti", "org", "exp"]})
    except jwt.PyJWTError:
        raise ValueError("Davet geçersiz veya süresi dolmuş.") from None
    tenant_bagla(s, veri["org"])
    org = s.scalar(select(Organizasyon).where(Organizasyon.id == veri["org"]).with_for_update())
    davet = s.scalar(select(EkipDaveti).where(EkipDaveti.id == veri["jti"],
                     EkipDaveti.organizasyon_id == veri["org"]).with_for_update())
    if (not org or not davet or davet.kullanildi or plans._tz(davet.bitis) <= simdi()
            or davet.eposta != eposta.strip().lower()):
        raise ValueError("Davet geçersiz veya süresi dolmuş.")
    if s.scalar(select(Kullanici.id).where(Kullanici.eposta == davet.eposta)):
        raise ValueError("Bu e-posta zaten kayıtlı.")
    plans.limit_kontrol(org, "kullanici", _uyeler(s, org.id))
    k = Kullanici(organizasyon_id=org.id, eposta=davet.eposta, sifre_ozeti=sifre_ozeti(sifre), rol=davet.rol)
    davet.kullanildi = simdi()
    s.add(k)
    s.flush()
    sessions.olay(s, k, "ekip_daveti_kabul_edildi")
    return k


def _uyeler(s: Session, org_id: int) -> int:
    return s.scalar(select(func.count()).select_from(Kullanici).where(Kullanici.organizasyon_id == org_id, Kullanici.aktif.is_(True)))
