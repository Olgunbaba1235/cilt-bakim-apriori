"""Parola özeti (PBKDF2-SHA256), JWT erişim jetonu ve satıcı API anahtarı şifreleme."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import secrets

import jwt

from ..config import ayarlar

_ITERASYON = 310_000


def sifre_ozeti(sifre: str) -> str:
    if len(sifre) < 10:
        raise ValueError("Parola en az 10 karakter olmalı.")
    tuz = secrets.token_bytes(16)
    ozet = hashlib.pbkdf2_hmac("sha256", sifre.encode(), tuz, _ITERASYON)
    return f"pbkdf2_sha256${_ITERASYON}${base64.b64encode(tuz).decode()}${base64.b64encode(ozet).decode()}"


def sifre_dogrula(sifre: str, kayitli: str) -> bool:
    try:
        algo, it, tuz, ozet = kayitli.split("$")
        if algo != "pbkdf2_sha256":
            return False
        yeni = hashlib.pbkdf2_hmac("sha256", sifre.encode(), base64.b64decode(tuz), int(it))
        return hmac.compare_digest(yeni, base64.b64decode(ozet))
    except (ValueError, TypeError):
        return False


def token_uret(kullanici_id: int, organizasyon_id: int, rol: str, dakika: int | None = None,
               oturum_id: str | None = None) -> str:
    cfg = ayarlar()
    simdi = dt.datetime.now(dt.timezone.utc)
    yuk = {"sub": str(kullanici_id), "org": organizasyon_id, "rol": rol, "iat": simdi, "kind": "access",
           "exp": simdi + dt.timedelta(minutes=dakika or cfg.token_suresi_dk)}
    if oturum_id is not None:
        yuk["sid"] = oturum_id
    return jwt.encode(yuk, cfg.jwt_anahtari(), algorithm="HS256")


def token_coz(token: str) -> dict:
    """Geçersiz ya da süresi dolmuş jetonda jwt.PyJWTError fırlatır."""
    yuk = jwt.decode(token, ayarlar().jwt_anahtari(), algorithms=["HS256"],
                     options={"require": ["exp", "iat", "sub", "org", "kind"]})
    if yuk["kind"] != "access":
        raise jwt.InvalidTokenError("Geçersiz erişim türü")
    return yuk


def amac_anahtari(amac: bytes) -> bytes:
    return hmac.digest(ayarlar().jwt_anahtari().encode(), b"dermaai:" + amac, "sha256")


def _fernet():
    from cryptography.fernet import Fernet
    anahtar = ayarlar().sifreleme_anahtari
    if not anahtar:
        raise RuntimeError("FERNET_KEY tanımlı değil; satıcı API anahtarları şifrelenemez. "
                           "Üretmek için: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\"")
    return Fernet(anahtar.encode())


def sifrele(metin: str) -> str:
    return _fernet().encrypt(metin.encode()).decode()


def sifre_coz(metin: str) -> str:
    return _fernet().decrypt(metin.encode()).decode()
