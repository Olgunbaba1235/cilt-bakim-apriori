"""Yapılandırılmış (JSON) loglama ve gizli bilgi redaksiyonu.

Hiçbir log satırına parola, API anahtarı/sırrı, JWT, Authorization başlığı, Fernet anahtarı ya da
müşteri e-postası yazılmamalıdır. `GizliFiltre` hem mesajı hem `extra` alanlarını tarar ve maskeler.
"""
from __future__ import annotations

import contextvars
import datetime as dt
import json
import logging
import os
import re
import sys

istek_kimligi: contextvars.ContextVar[str | None] = contextvars.ContextVar("istek_kimligi", default=None)

_GIZLI_ANAHTARLAR = re.compile(r"(sifre|parola|password|secret|sirri|api_?key|anahtar|token|authorization|fernet|cookie)", re.I)
_DESENLER = [
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9\-_\.=]+"), "Bearer ***"),
    (re.compile(r"eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+"), "***jwt***"),
    (re.compile(r"sk-ant-[A-Za-z0-9\-_]+"), "***anthropic***"),
    (re.compile(r"(?i)(api[_-]?key|api[_-]?secret|password|sifre|parola|secret)\s*[=:]\s*\S+"), r"\1=***"),
    (re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"), "***@***"),
    (re.compile(r"(?<!\d)(?:\+?90|0)?\s?5\d{2}\s?\d{3}\s?\d{2}\s?\d{2}(?!\d)"), "***telefon***"),
]
_STANDART = set(vars(logging.LogRecord("", 0, "", 0, "", None, None)).keys()) | {"message", "asctime"}


def maskele(deger):
    if isinstance(deger, str):
        for desen, yerine in _DESENLER:
            deger = desen.sub(yerine, deger)
        return deger
    if isinstance(deger, dict):
        return {k: ("***" if _GIZLI_ANAHTARLAR.search(str(k)) else maskele(v)) for k, v in deger.items()}
    if isinstance(deger, (list, tuple)):
        return [maskele(v) for v in deger]
    return deger


class GizliFiltre(logging.Filter):
    def filter(self, kayit: logging.LogRecord) -> bool:
        try:
            kayit.msg = maskele(kayit.getMessage())
            kayit.args = ()
        except Exception:
            kayit.msg, kayit.args = "<log mesajı biçimlenemedi>", ()
        for k in list(vars(kayit)):
            if k not in _STANDART:
                setattr(kayit, k, "***" if _GIZLI_ANAHTARLAR.search(k) else maskele(getattr(kayit, k)))
        if kayit.exc_info:
            kayit.exc_text = maskele(logging.Formatter().formatException(kayit.exc_info))
            kayit.exc_info = None
        return True


class JsonBicimleyici(logging.Formatter):
    def format(self, kayit: logging.LogRecord) -> str:
        veri = {
            "zaman": dt.datetime.fromtimestamp(kayit.created, dt.timezone.utc).isoformat(),
            "seviye": kayit.levelname, "kaydedici": kayit.name, "mesaj": kayit.getMessage(),
        }
        rid = istek_kimligi.get()
        if rid:
            veri["istek_id"] = rid
        for k, v in vars(kayit).items():
            if k not in _STANDART and not k.startswith("_"):
                veri[k] = v
        if kayit.exc_text:
            veri["istisna"] = kayit.exc_text
        return json.dumps(veri, ensure_ascii=False, default=str)


def kur(seviye: str | None = None) -> None:
    kok = logging.getLogger()
    if any(isinstance(h.formatter, JsonBicimleyici) for h in kok.handlers):
        return
    isleyici = logging.StreamHandler(sys.stdout)
    isleyici.setFormatter(JsonBicimleyici())
    isleyici.addFilter(GizliFiltre())
    kok.handlers = [isleyici]
    kok.setLevel(seviye or os.getenv("LOG_LEVEL", "INFO"))
    for ad in ("uvicorn.access",):  # erişim logunu kendi ara katmanımız (maskeli) yazar
        logging.getLogger(ad).handlers, logging.getLogger(ad).propagate = [], False
    logging.getLogger("uvicorn.error").handlers = []
