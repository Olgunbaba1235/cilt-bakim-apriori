"""İstemci IP'si: X-Forwarded-For yalnız GÜVENİLEN ters vekilden gelirse okunur.

TRUST_PROXY_HEADERS=true ve TRUSTED_PROXY_HOSTS="landing,ui" (ad, IP ya da bilinçli olarak "*").
Liste boşsa başlığa güvenilmez; aksi hâlde API'ye doğrudan erişen biri başlığı uydurup hız sınırını aşardı.
"""
from __future__ import annotations

import os
import socket
import time

_ONBELLEK: dict[str, tuple[float, frozenset[str]]] = {}


def _coz(ad: str, omur: float = 30.0) -> frozenset[str]:
    kayit = _ONBELLEK.get(ad)
    if kayit and time.monotonic() - kayit[0] < omur:
        return kayit[1]
    try:
        ipler = frozenset(b[4][0] for b in socket.getaddrinfo(ad, None))
    except OSError:
        ipler = frozenset()
    _ONBELLEK[ad] = (time.monotonic(), ipler)
    return ipler


def guvenilen_mi(es_ip: str) -> bool:
    adlar = [a.strip() for a in os.getenv("TRUSTED_PROXY_HOSTS", "").split(",") if a.strip()]
    return "*" in adlar or any(es_ip == a or es_ip in _coz(a) for a in adlar)


def istemci_ip(es_ip: str | None, xff: str | None) -> str:
    es_ip = es_ip or "bilinmiyor"
    if xff and os.getenv("TRUST_PROXY_HEADERS", "false").lower() == "true" and guvenilen_mi(es_ip):
        return xff.split(",")[-1].strip()[:64] or es_ip  # en sağdaki: güvenilen vekilin eklediği
    return es_ip
