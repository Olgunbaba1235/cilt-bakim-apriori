"""Basit kayan pencere hız sınırlayıcı (süreç içi).

Tek API sürecinde doğrudur. Birden fazla API kopyası çalıştırılacaksa paylaşılan bir depo (ör. Redis)
ile değiştirilmelidir; arayüz (`izin_ver`) aynı kalır. Bkz. docs/DEPLOYMENT.md.
"""
from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque


class HizSiniri:
    def __init__(self):
        self._kayit: dict[str, deque] = defaultdict(deque)
        self._kilit = threading.Lock()

    def izin_ver(self, anahtar: str, limit: int, pencere_sn: float) -> tuple[bool, int]:
        """(izin, kaç saniye sonra tekrar denenebilir)"""
        simdi = time.monotonic()
        with self._kilit:
            q = self._kayit[anahtar]
            while q and simdi - q[0] > pencere_sn:
                q.popleft()
            if len(q) >= limit:
                return False, max(1, int(pencere_sn - (simdi - q[0])) + 1)
            q.append(simdi)
            if len(self._kayit) > 50_000:  # bellek koruması
                for k in [k for k, v in self._kayit.items() if not v][:10_000]:
                    del self._kayit[k]
            return True, 0

    def sifirla(self):
        with self._kilit:
            self._kayit.clear()


def _int(ad: str, v: int) -> int:
    try:
        return int(os.getenv(ad, v))
    except ValueError:
        return v


# (yol öneki, dakika başına istek) — en özel önek önce
KURALLAR = [
    ("/auth/", lambda: _int("RATE_LIMIT_AUTH_PER_MIN", 10)),
    ("/demo-talebi", lambda: _int("RATE_LIMIT_DEMO_PER_MIN", 5)),
    ("/odeme/webhook", lambda: _int("RATE_LIMIT_WEBHOOK_PER_MIN", 120)),
    ("/analiz/danisman", lambda: _int("RATE_LIMIT_LLM_PER_MIN", 10)),
    ("/", lambda: _int("RATE_LIMIT_DEFAULT_PER_MIN", 240)),
]
MUAF = ("/saglik", "/hazir")


def kural(yol: str) -> tuple[str, int]:
    for onek, limit in KURALLAR:
        if yol.startswith(onek):
            return onek, limit()
    return "/", KURALLAR[-1][1]()
