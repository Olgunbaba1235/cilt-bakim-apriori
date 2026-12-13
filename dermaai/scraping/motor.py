"""Kibar toplayıcı: izin kapısı → robots → önbellek → hız sınırı → üstel geri çekilme → kaynak bazlı durdurma.

Değişmezler: CAPTCHA/bot doğrulaması/401/403/451 görülürse kaynak DURDURULUR ve yeniden denenmez (aşılmaya çalışılmaz). 429/5xx/ağ
hatasında Retry-After'a uyulur, yoksa üstel bekleme uygulanır; art arda hata eşiği aşılırsa kaynak durdurulur. Önbellekte taze yanıt
varsa ağ isteği atılmaz. Bu modül veritabanı bilmez; `KaynakDurumu` dışarıdan kalıcılaştırılır."""
from __future__ import annotations

import datetime as dt
import hashlib
import random
import time
from dataclasses import dataclass
from pathlib import Path

from .. import governance
from ..collectors.robots import RobotsDenetcisi
from .adaptor import KategoriAdayi, KaynakAdaptoru, ListeKarti, SayfaYapisiHatasi, engel_nedeni
from .izin import izin_durumu
from .model import UrunGozlemi, kalite_skoru
from .kilit import KilitKaybedildi

GECICI_KODLAR = {408, 425, 429, 500, 502, 503, 504}
ESIK_ARDISIK_HATA = 5


class CanliTaramaKapali(Exception):
    pass


class KaynakDurduruldu(Exception):
    pass


@dataclass
class KaynakDurumu:
    kaynak: str
    durduruldu: bool = False
    neden: str | None = None
    ardisik_hata: int = 0
    son_basarili: dt.datetime | None = None

    def durdur(self, neden: str) -> None:
        self.durduruldu, self.neden = True, neden


class Toplayici:
    def __init__(self, adaptor: KaynakAdaptoru, oturum, env=None, ajan: str = "DermaAI", durum: KaynakDurumu | None = None,
                 onbellek: Path | None = None, onbellek_ttl_saat: float = 24.0, min_aralik: float = 4.0, azami_deneme: int = 3,
                 taban_bekleme: float = 5.0, uyku=time.sleep, saat=time.monotonic, simdi=lambda: dt.datetime.now(dt.timezone.utc)):
        self.a, self.oturum, self.env, self.ajan = adaptor, oturum, env, ajan
        self.durum = durum or KaynakDurumu(adaptor.kod)
        self.onbellek, self.ttl = onbellek, dt.timedelta(hours=onbellek_ttl_saat)
        self.min_aralik, self.azami, self.taban = min_aralik, azami_deneme, taban_bekleme
        self.uyku, self.saat, self.simdi = uyku, saat, simdi
        self._son_istek: float | None = None
        self._robots: RobotsDenetcisi | None = None
        self.istek_sayisi = self.onbellek_isabeti = 0

    # -- kapı
    def _hazirla(self) -> None:
        if self.durum.durduruldu:
            raise KaynakDurduruldu(f"{self.a.ad} durduruldu: {self.durum.neden}")
        izin = izin_durumu(self.a.kod, self.env)
        if not izin.canli_izinli:
            raise CanliTaramaKapali("; ".join(izin.eksikler))
        if self._robots is None:
            self._robots = RobotsDenetcisi(self.oturum, self.a.taban_url, self.ajan)
        if self._robots.kurallar is None:
            self.durum.durdur(f"robots.txt doğrulanamadı ({self._robots.hata})")
            raise KaynakDurduruldu(self.durum.neden)

    # -- önbellek
    def _onb_yol(self, url: str) -> Path | None:
        return self.onbellek / f"{self.a.kod}_{hashlib.sha256(url.encode()).hexdigest()[:24]}.html" if self.onbellek else None

    def _onbellekten(self, url: str) -> str | None:
        y = self._onb_yol(url)
        if y and y.exists() and self.simdi() - dt.datetime.fromtimestamp(y.stat().st_mtime, dt.timezone.utc) < self.ttl:
            return y.read_text(encoding="utf-8")
        return None

    # -- ağ
    def getir(self, url: str) -> str:
        if (h := self._onbellekten(url)) is not None:
            self.onbellek_isabeti += 1
            return h
        self._hazirla()
        if not self._robots.izinli_mi(url):
            raise KaynakDurduruldu(f"robots.txt bu URL'ye izin vermiyor: {url}")
        for deneme in range(self.azami):
            if self._son_istek is not None and (gecen := self.saat() - self._son_istek) < self.min_aralik:
                self.uyku(self.min_aralik - gecen + random.uniform(0, 1))
            self._son_istek = self.saat()
            self.istek_sayisi += 1
            try:
                y = self.oturum.get(url, headers={"User-Agent": self.ajan, "Accept-Language": "tr-TR,tr;q=0.9"}, timeout=25)
            except KilitKaybedildi:
                raise
            except Exception as e:
                self._hata(f"bağlantı hatası: {type(e).__name__}")
                self.uyku(self._bekle(deneme, None))
                continue
            if (neden := engel_nedeni(y.text if y.status_code == 200 else "", y.status_code)):
                self.durum.durdur(neden)
                raise KaynakDurduruldu(f"{self.a.ad}: {neden}. Erişim engeli aşılmaya çalışılmaz; kaynak durduruldu.")
            if y.status_code in GECICI_KODLAR:
                self._hata(f"HTTP {y.status_code}")
                self.uyku(self._bekle(deneme, y.headers.get("Retry-After") if hasattr(y, "headers") else None))
                continue
            if y.status_code != 200:
                self._hata(f"HTTP {y.status_code}")
                raise SayfaYapisiHatasi(f"HTTP {y.status_code}: {url}")
            self.durum.ardisik_hata, self.durum.son_basarili = 0, self.simdi()
            if (yol := self._onb_yol(url)):
                yol.parent.mkdir(parents=True, exist_ok=True)
                yol.write_text(y.text, encoding="utf-8")
            return y.text
        raise SayfaYapisiHatasi(f"{self.azami} denemede alınamadı: {url}")

    def _hata(self, neden: str) -> None:
        self.durum.ardisik_hata += 1
        if self.durum.ardisik_hata >= ESIK_ARDISIK_HATA:
            self.durum.durdur(f"art arda {ESIK_ARDISIK_HATA} hata ({neden})")
            raise KaynakDurduruldu(f"{self.a.ad} durduruldu: {self.durum.neden}")

    def _bekle(self, deneme: int, retry_after) -> float:
        if retry_after and str(retry_after).strip().isdigit():
            return min(float(retry_after), 600.0)
        return min(self.taban * 2 ** deneme, 300.0) * random.uniform(0.8, 1.2)

    # -- yüksek düzey
    def kategorileri_kesfet(self, yol: str) -> list[KategoriAdayi]:
        return self.a.kategorileri_kesfet(self.getir(self.a.kategori_url(yol, 1)))

    def kategori_tara(self, yol: str, sayfa_sayisi: int) -> list[ListeKarti]:
        kartlar: dict[str, ListeKarti] = {}
        for s in range(1, max(1, sayfa_sayisi) + 1):
            try:
                yeni = self.a.liste_ayikla(self.getir(self.a.kategori_url(yol, s)))
            except SayfaYapisiHatasi:
                break
            if not any(k.platform_urun_id not in kartlar for k in yeni):
                break
            kartlar.update({k.platform_urun_id: k for k in yeni})
        return list(kartlar.values())

    def urunleri_topla(self, urller: list[str]) -> tuple[list[UrunGozlemi], list[tuple[str, str]]]:
        sonuc, hatalar = [], []
        for u in urller:
            try:
                g = self.a.urun_ayikla(self.getir(u), u, self.simdi().isoformat())
                governance.alan_suz_gozlem(g, governance.izinli_alanlar(self.a.kod, self.env))   # izin dışı alan saklanmaz
                g.kalite = kalite_skoru(g)
                sonuc.append(g)
            except SayfaYapisiHatasi as e:
                hatalar.append((u, str(e)[:200]))
        return sonuc, hatalar
