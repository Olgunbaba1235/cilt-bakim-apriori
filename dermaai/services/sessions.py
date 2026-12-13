"""Sunucu oturumları. Erişim ve yenileme jetonlarının anahtarları ayrıdır."""

from __future__ import annotations

import base64
import datetime as dt
import hmac
import logging
import secrets
import struct
from urllib.parse import quote, urlencode

import jwt
from cryptography.fernet import Fernet
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from ..db.models import GuvenlikOlayi, KimlikOturumu, Kullanici, KurtarmaKodu, TotpFaktoru, simdi
from ..db.session import tenant_bagla
from ..logging_config import istek_kimligi
from .security import amac_anahtari, token_uret

log = logging.getLogger(__name__)
ERISIM_DK = 15
OTURUM_GUN = 7


def _utc(zaman: dt.datetime) -> dt.datetime:
    return zaman if zaman.tzinfo else zaman.replace(tzinfo=dt.timezone.utc)


def olay(s: Session, k: Kullanici, olay_adi: str):
    tenant_bagla(s, k.organizasyon_id)
    s.add(GuvenlikOlayi(organizasyon_id=k.organizasyon_id, kullanici_id=k.id, olay=olay_adi,
                       istek=istek_kimligi.get() or None))
    log.info(olay_adi, extra={"organizasyon_id": k.organizasyon_id})


def _jetonlar(o: KimlikOturumu, k: Kullanici) -> dict:
    now = simdi()
    dakika = min(ERISIM_DK, (_utc(o.bitis) - now).total_seconds() / 60)
    refresh = jwt.encode({"sub": str(k.id), "sid": o.id, "kind": "refresh", "rot": o.nesil,
                          "iat": now, "exp": _utc(o.bitis)}, amac_anahtari(b"refresh-v1"), algorithm="HS256")
    return {"access_token": token_uret(k.id, k.organizasyon_id, k.rol, dakika=dakika, oturum_id=o.id),
            "refresh_token": refresh, "token_type": "bearer", "rol": k.rol,
            "expires_in": max(0, int(dakika * 60))}


def baslat(s: Session, k: Kullanici) -> dict:
    now = simdi()
    aktif = select(KimlikOturumu.id).where(KimlikOturumu.kullanici_id == k.id,
        KimlikOturumu.iptal.is_(None), KimlikOturumu.bitis > now).order_by(KimlikOturumu.olusturma.desc(), KimlikOturumu.id).offset(19)
    s.execute(update(KimlikOturumu).where(KimlikOturumu.id.in_(aktif)).values(iptal=now))
    o = KimlikOturumu(id=secrets.token_hex(16), kullanici_id=k.id, bitis=now + dt.timedelta(days=OTURUM_GUN), nesil=0)
    s.add(o)
    olay(s, k, "giris_basarili")
    return _jetonlar(o, k)


def _acik(o: KimlikOturumu | None) -> bool:
    return o is not None and o.iptal is None and _utc(o.bitis) > simdi()


def yetkili(s: Session, kullanici_id: int, sid: str | None) -> bool:
    if not isinstance(sid, str) or len(sid) != 32:
        return False
    o = s.get(KimlikOturumu, sid)
    return _acik(o) and o.kullanici_id == kullanici_id


def yenile(s: Session, refresh: str) -> dict | None:
    try:
        yuk = jwt.decode(refresh, amac_anahtari(b"refresh-v1"), algorithms=["HS256"],
                         options={"require": ["sub", "sid", "kind", "rot", "exp", "iat"]})
        if yuk["kind"] != "refresh" or not isinstance(yuk["rot"], int) or not isinstance(yuk["sid"], str):
            return None
        uid = int(yuk["sub"])
    except (jwt.PyJWTError, ValueError, TypeError):
        return None
    o = s.scalar(select(KimlikOturumu).where(KimlikOturumu.id == yuk["sid"]).with_for_update())
    if not _acik(o) or o.kullanici_id != uid:
        return None
    k = s.get(Kullanici, uid)
    if not k or not k.aktif:
        return None
    if yuk["rot"] != o.nesil:
        if yuk["rot"] < o.nesil:
            o.iptal = simdi()
            olay(s, k, "yenileme_tekrar_kullanildi")
        return None
    o.nesil += 1
    return _jetonlar(o, k)


def iptal_et(s: Session, k: Kullanici, sid: str) -> bool:
    sonuc = s.execute(update(KimlikOturumu).where(KimlikOturumu.id == sid, KimlikOturumu.kullanici_id == k.id,
                      KimlikOturumu.iptal.is_(None)).values(iptal=simdi()))
    if sonuc.rowcount:
        olay(s, k, "oturum_iptal")
    return bool(sonuc.rowcount)


def tumunu_iptal_et(s: Session, kullanici_id: int):
    s.execute(update(KimlikOturumu).where(KimlikOturumu.kullanici_id == kullanici_id,
                                         KimlikOturumu.iptal.is_(None)).values(iptal=simdi()))


class MfaGerekli(Exception):
    pass


def _sifreleyici() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(amac_anahtari(b"totp-v1")))


def totp_kodu(anahtar: str, adim: int) -> str:
    ozet = hmac.digest(base64.b32decode(anahtar), struct.pack(">Q", adim), "sha1")
    konum = ozet[-1] & 15
    deger = int.from_bytes(ozet[konum:konum + 4], "big") & 0x7fffffff
    return f"{deger % 1_000_000:06d}"


def _kod_adimi(faktor: TotpFaktoru, kod: str | None) -> int:
    if not kod:
        raise MfaGerekli()
    anahtar = _sifreleyici().decrypt(faktor.sifreli_anahtar.encode()).decode()
    adim = int(simdi().timestamp()) // 30
    for aday in (adim - 1, adim, adim + 1):
        if (faktor.son_adim is None or aday > faktor.son_adim) and hmac.compare_digest(totp_kodu(anahtar, aday), kod):
            return aday
    raise MfaGerekli()


def mfa_dogrula(s: Session, k: Kullanici, kod: str | None):
    s.scalar(select(Kullanici.id).where(Kullanici.id == k.id).with_for_update())
    faktor = s.scalar(select(TotpFaktoru).where(TotpFaktoru.kullanici_id == k.id).with_for_update())
    if faktor and faktor.etkin:
        if kod and len(kod) == 23:
            sonuc = s.execute(delete(KurtarmaKodu).where(KurtarmaKodu.kullanici_id == k.id,
                              KurtarmaKodu.ozet == _kurtarma_ozeti(k.id, kod)))
            if not sonuc.rowcount:
                raise MfaGerekli()
            tumunu_iptal_et(s, k.id)
            olay(s, k, "mfa_kurtarma_kodu_kullanildi")
        else:
            faktor.son_adim = _kod_adimi(faktor, kod)


def _kurtarma_ozeti(uid: int, kod: str) -> str:
    return hmac.digest(amac_anahtari(b"recovery-v1"), f"{uid}:{kod.upper()}".encode(), "sha256").hex()


def kurtarma_kodlari_yenile(s: Session, k: Kullanici, kod: str) -> list[str]:
    mfa_dogrula(s, k, kod)
    faktor = s.get(TotpFaktoru, k.id)
    if faktor is None or not faktor.etkin:
        raise MfaGerekli()
    return _kurtarma_kodlari_uret(s, k)


def _kurtarma_kodlari_uret(s: Session, k: Kullanici) -> list[str]:
    s.execute(delete(KurtarmaKodu).where(KurtarmaKodu.kullanici_id == k.id))
    kodlar = []
    for _ in range(8):
        ham = secrets.token_hex(10).upper()
        kod = "-".join(ham[i:i + 5] for i in range(0, 20, 5))
        kodlar.append(kod)
        s.add(KurtarmaKodu(kullanici_id=k.id, ozet=_kurtarma_ozeti(k.id, kod)))
    return kodlar


def mfa_kur(s: Session, k: Kullanici) -> str | None:
    s.scalar(select(Kullanici.id).where(Kullanici.id == k.id).with_for_update())
    faktor = s.get(TotpFaktoru, k.id)
    if faktor and faktor.etkin:
        return None
    anahtar = base64.b32encode(secrets.token_bytes(20)).decode()
    if not faktor:
        faktor = TotpFaktoru(kullanici_id=k.id)
        s.add(faktor)
    faktor.sifreli_anahtar = _sifreleyici().encrypt(anahtar.encode()).decode()
    faktor.bekleme_bitis = simdi() + dt.timedelta(minutes=10)
    return "otpauth://totp/" + quote(f"DermaAI:{k.eposta}", safe="") + "?" + urlencode({"secret": anahtar, "issuer": "DermaAI"})


def mfa_etkinlestir(s: Session, k: Kullanici, kod: str):
    s.scalar(select(Kullanici.id).where(Kullanici.id == k.id).with_for_update())
    faktor = s.get(TotpFaktoru, k.id)
    if not faktor or faktor.etkin or _utc(faktor.bekleme_bitis) <= simdi():
        raise MfaGerekli()
    faktor.son_adim = _kod_adimi(faktor, kod)
    faktor.etkin = True
    tumunu_iptal_et(s, k.id)
    olay(s, k, "mfa_etkin")
    return _kurtarma_kodlari_uret(s, k)
