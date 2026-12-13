"""Kayan pencere hız sınırlayıcı.

`REDIS_URL` tanımlıysa sayaçlar Redis'te tutulur (birden çok API kopyasında ortak, yeniden başlatmada kalır).
Geliştirmede Redis kesintisinde süreç içi sayaç kullanılabilir. Üretimde ortak sayaç zorunludur.
"""
from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from collections import OrderedDict, deque

log = logging.getLogger("dermaai.ratelimit")


class SayacKullanilamiyor(RuntimeError):
    """Dağıtık kota doğrulanamadı."""


class HizSiniri:
    arka_uc = "bellek"

    def __init__(self):
        self._kayit: OrderedDict[str, deque] = OrderedDict()
        self._azami_pencere = 0.0
        self._kilit = threading.Lock()

    def izin_ver(self, anahtar: str, limit: int, pencere_sn: float) -> tuple[bool, int]:
        """(izin, kaç saniye sonra tekrar denenebilir)"""
        simdi = time.monotonic()
        with self._kilit:
            self._azami_pencere = max(self._azami_pencere, pencere_sn)
            while self._kayit and simdi - next(iter(self._kayit.values()))[-1] > self._azami_pencere:
                self._kayit.popitem(last=False)
            if anahtar not in self._kayit and len(self._kayit) >= 50_000:
                return False, max(1, int(self._azami_pencere))
            q = self._kayit.setdefault(anahtar, deque())
            while q and simdi - q[0] > pencere_sn:
                q.popleft()
            if len(q) >= limit:
                return False, max(1, int(pencere_sn - (simdi - q[0])) + 1)
            q.append(simdi)
            self._kayit.move_to_end(anahtar)
            return True, 0

    def sifirla(self):
        with self._kilit:
            self._kayit.clear()

    def saglik(self) -> bool:
        return True


# Atomik kayan pencere: saat Redis'ten okunur (kopyalar arası saat farkı etkilemez).
_LUA = """#!lua
local t = redis.call('TIME')
local simdi = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
local pencere = tonumber(ARGV[2])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', simdi - pencere)
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[1]) then
  local ilk = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
  local kalan = pencere
  if ilk[2] then kalan = tonumber(ilk[2]) + pencere - simdi end
  return {0, math.max(1, math.ceil(kalan / 1000))}
end
redis.call('ZADD', KEYS[1], simdi, ARGV[3])
redis.call('PEXPIRE', KEYS[1], pencere)
return {1, 0}
"""


class RedisHizSiniri:
    arka_uc = "redis"
    ONEK = "dermaai:hiz:"

    def __init__(self, url: str):
        import redis

        self._hata = redis.exceptions.RedisError
        self.r = redis.Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5)
        self._betik = self.r.register_script(_LUA)
        self._yedek = HizSiniri()

    def izin_ver(self, anahtar: str, limit: int, pencere_sn: float) -> tuple[bool, int]:
        try:
            izin, sonra = self._betik(keys=[self.ONEK + anahtar], args=[limit, int(pencere_sn * 1000), uuid.uuid4().hex])
            return bool(izin), int(sonra)
        except self._hata as e:
            log.warning("redis_erisilemiyor", extra={"hata_turu": type(e).__name__})
            if os.getenv("DERMAAI_ENV") == "production":
                raise SayacKullanilamiyor from e
            return self._yedek.izin_ver(anahtar, limit, pencere_sn)

    def sifirla(self):
        self._yedek.sifirla()
        for k in self.r.scan_iter(self.ONEK + "*"):
            self.r.delete(k)

    def saglik(self) -> bool:
        try:
            return bool(self.r.set("dermaai:hazir:hiz", "1", ex=30))
        except self._hata:
            return False


def olustur():
    url = os.getenv("REDIS_URL", "").strip()
    if os.getenv("DERMAAI_ENV") == "production" and (
        not url or os.getenv("RATE_LIMIT_ENABLED", "true").lower() != "true"
    ):
        raise RuntimeError("Üretim API'si için REDIS_URL ve etkin hız sınırı gereklidir.")
    return RedisHizSiniri(url) if url else HizSiniri()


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
    ("/veri/aktarim", lambda: _int("RATE_LIMIT_IMPORT_PER_MIN", 6)),
    ("/", lambda: _int("RATE_LIMIT_DEFAULT_PER_MIN", 240)),
]
MUAF = ("/saglik", "/hazir")


def kural(yol: str) -> tuple[str, int]:
    for onek, limit in KURALLAR:
        if yol.startswith(onek):
            return onek, limit()
    return "/", KURALLAR[-1][1]()
