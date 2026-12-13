"""Trendyol toplayıcı kilidi: Windows süreçleri ile Linux kapsayıcıları arasında da geçerli.

İşletim sistemi/SQLite dosya kilidi Docker bağlı klasörünü aşmaz; "yalnız yoksa oluştur" (exclusive create) aşar. Sahip, ortak klasördeki
en yüksek numaralı `lease.N` dosyasını kalp atışı olarak yeniler; devralmak `lease.N+1` oluşturmaktır ve bunu yalnız bir yarışan başarır.
Susan sahip TTL sonunda devralınır; sahip, kendi son atışı TTL/2'den eskiyse istek atmayı bırakır. Bağımsız motorun `lease.py` dosyasıyla
AYNI protokoldür: ikisini birlikte değiştirin (tests/test_toplayici_kilidi.py iki uygulamayı birbirine karşı sınar)."""
from __future__ import annotations

import json
import os
import socket
import threading
import time
from pathlib import Path
from uuid import uuid4

BEAT = 2.0   # seconds between heartbeats
TTL = 30.0   # silence after which a holder counts as dead; HTTP timeouts must stay below TTL/2
KEEP = 5     # old lease files kept


class ToplayiciMesgul(RuntimeError):
    """Başka bir Trendyol toplayıcısı çalışıyor."""


class KilitKaybedildi(ToplayiciMesgul):
    """Bu süreç artık yalnız olduğunu varsayamaz; istek gönderilmez."""


def default_folder(env=None):
    env = os.environ if env is None else env
    configured = str(env.get("DERMAAI_TRENDYOL_KILIT", "")).strip()
    if configured:
        return Path(configured)
    base = os.getenv("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "DermaAI" / "trendyol-lease"


def numbers(folder):
    found = []
    for name in os.listdir(folder):
        stem, _, number = name.partition(".")
        if stem == "lease" and number.isdigit():
            found.append(int(number))
    return found


def highest(folder):
    return max(numbers(folder), default=0)


def path_of(folder, number):
    return Path(folder) / f"lease.{number:012d}"


def read(folder, number):
    try:
        return path_of(folder, number).read_bytes()
    except OSError:
        return None


def released(raw):
    try:
        return json.loads(raw)["released"] is True
    except (ValueError, KeyError, TypeError):
        return False  # half written: treat as held


class Lease:
    def __init__(self, folder, number, owner, beat, ttl):
        self.folder, self.number, self.owner = Path(folder), number, owner
        self.beat_seconds, self.ttl = beat, ttl
        self.count = 0
        self.lost = False
        self.last_beat = time.monotonic()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._beats, daemon=True)

    def payload(self, is_released=False):
        return json.dumps({"owner": self.owner, "beat": self.count, "released": is_released,
                           "host": socket.gethostname(), "pid": os.getpid()}).encode()

    def _write(self, is_released=False):
        with open(path_of(self.folder, self.number), "r+b") as handle:
            data = self.payload(is_released)
            handle.write(data)
            handle.truncate()

    def _beats(self):
        while not self.stop.wait(self.beat_seconds):
            try:
                if highest(self.folder) > self.number:
                    self.lost = True
                    return
                self.count += 1
                self._write()
                self.last_beat = time.monotonic()
            except OSError:
                pass  # check() notices when this goes on for too long

    def check(self):
        """Call before every request."""
        try:
            overtaken = highest(self.folder) > self.number
        except OSError:
            overtaken = True
        if self.lost or overtaken or time.monotonic() - self.last_beat > self.ttl / 2:
            self.lost = True
            raise KilitKaybedildi("Toplayıcı kilidi kaybedildi; istek gönderilmedi")

    def close(self):
        self.stop.set()
        if self.thread.is_alive():
            self.thread.join(timeout=10)
        try:
            if not self.lost and highest(self.folder) == self.number:
                self._write(is_released=True)
        except OSError:
            pass  # it expires by itself

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def acquire(folder=None, beat=None, ttl=None):
    """Returns a held Lease or raises ToplayiciMesgul. A dead holder costs one TTL of waiting."""
    folder = Path(folder) if folder else default_folder()
    beat, ttl = beat or BEAT, ttl or TTL
    folder.mkdir(parents=True, exist_ok=True)
    current = highest(folder)
    if current:
        first = read(folder, current)
        if first is None:
            raise ToplayiciMesgul("Toplayıcı kilidi okunamadı")
        if not released(first):
            since = time.monotonic()
            while True:
                time.sleep(beat / 4)
                seen = read(folder, current)
                if highest(folder) != current or seen is None:
                    raise ToplayiciMesgul("Başka bir Trendyol toplayıcısı çalışıyor")
                if released(seen):
                    break
                if seen != first:
                    raise ToplayiciMesgul("Başka bir Trendyol toplayıcısı çalışıyor")
                if time.monotonic() - since >= ttl:
                    break
    lease = Lease(folder, current + 1, uuid4().hex, beat, ttl)
    try:
        with open(path_of(folder, lease.number), "xb") as handle:
            handle.write(lease.payload())
    except FileExistsError as error:
        raise ToplayiciMesgul("Başka bir Trendyol toplayıcısı çalışıyor") from error
    if highest(folder) != lease.number:
        raise ToplayiciMesgul("Başka bir Trendyol toplayıcısı çalışıyor")
    for old in numbers(folder):
        if old <= lease.number - KEEP:
            try:
                path_of(folder, old).unlink()
            except OSError:
                pass
    lease.thread.start()
    return lease


def kilit_yolu(env=None) -> Path:
    """Ortak klasör: `DERMAAI_TRENDYOL_KILIT`, yoksa kullanıcıya özel yerel klasör (motorla aynı kural)."""
    return default_folder(env)


def trendyol_kilidi(env=None, beat=None, ttl=None) -> Lease:
    """`with` ile kullanılır; dolu ise ToplayiciMesgul."""
    return acquire(default_folder(env), beat, ttl)


class _KorumaliOturum:
    def __init__(self, oturum, kira):
        self._oturum, self._kira = oturum, kira

    def get(self, *a, **kw):
        self._kira.check()
        return self._oturum.get(*a, **kw)

    def __getattr__(self, ad):
        return getattr(self._oturum, ad)


def korumali_oturum(oturum, kira):
    """Her istekten önce kilidin hâlâ bizde olduğunu doğrular. Kilit kullanılmıyorsa (kira None) oturum aynen döner."""
    return oturum if kira is None else _KorumaliOturum(oturum, kira)
