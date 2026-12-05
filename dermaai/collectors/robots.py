"""robots.txt ayrıştırıcı (RFC 9309 + yaygın `*` ve `$` joker karakterleri).

Python'un `urllib.robotparser` modülü `*` ve `$` desenlerini desteklemez; Trendyol'un
`Disallow: /*?sst=` gibi kuralları onunla yanlış değerlendirilir. Bu modül:
  * kullanıcı ajanı grubunu seçer (en özel eşleşme, yoksa `*`),
  * yol + sorgu dizesini desenlerle eşler,
  * en uzun eşleşen kuralı uygular, eşitlikte Allow kazanır.
robots.txt alınamazsa izin verilmez (fail-closed).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit


@dataclass
class _Grup:
    ajanlar: list[str] = field(default_factory=list)
    kurallar: list[tuple[bool, str]] = field(default_factory=list)  # (izin, desen)


def _desen_regex(desen: str) -> re.Pattern:
    son_sabit = desen.endswith("$")
    if son_sabit:
        desen = desen[:-1]
    parcalar = [re.escape(p) for p in desen.split("*")]
    return re.compile("^" + ".*".join(parcalar) + ("$" if son_sabit else ""), re.DOTALL)


class RobotsKurallari:
    def __init__(self, metin: str):
        self.gruplar: list[_Grup] = []
        mevcut: _Grup | None = None
        kural_goruldu = False
        for ham in metin.splitlines():
            satir = ham.split("#", 1)[0].strip()
            if ":" not in satir:
                continue
            anahtar, deger = (s.strip() for s in satir.split(":", 1))
            anahtar = anahtar.lower()
            if anahtar == "user-agent":
                if mevcut is None or kural_goruldu:
                    mevcut = _Grup()
                    self.gruplar.append(mevcut)
                    kural_goruldu = False
                mevcut.ajanlar.append(deger.lower())
            elif anahtar in ("allow", "disallow") and mevcut is not None:
                kural_goruldu = True
                if deger:  # boş Disallow = her şeye izin
                    mevcut.kurallar.append((anahtar == "allow", deger))

    def _grup(self, ajan: str) -> list[tuple[bool, str]]:
        ajan = ajan.lower()
        en_iyi, en_iyi_uzunluk = None, -1
        for g in self.gruplar:
            for a in g.ajanlar:
                if a != "*" and a in ajan and len(a) > en_iyi_uzunluk:
                    en_iyi, en_iyi_uzunluk = g, len(a)
        if en_iyi is None:
            yildizlar = [g for g in self.gruplar if "*" in g.ajanlar]
            return [k for g in yildizlar for k in g.kurallar]
        return en_iyi.kurallar

    def izinli_mi(self, url: str, ajan: str = "*") -> bool:
        p = urlsplit(url)
        yol = (p.path or "/") + (f"?{p.query}" if p.query else "")
        en_uzun, karar = -1, True
        for izin, desen in self._grup(ajan):
            if _desen_regex(desen).match(yol):
                uzunluk = len(desen)
                if uzunluk > en_uzun or (uzunluk == en_uzun and izin):
                    en_uzun, karar = uzunluk, izin
        return karar


class RobotsDenetcisi:
    """Bir alan adı için robots.txt'yi bir kez indirir ve URL'leri denetler."""

    def __init__(self, oturum, taban_url: str, ajan: str, zaman_asimi: float = 15):
        self.taban_url = taban_url.rstrip("/")
        self.ajan = ajan
        self.kurallar: RobotsKurallari | None = None
        self.hata: str | None = None
        try:
            yanit = oturum.get(f"{self.taban_url}/robots.txt", headers={"User-Agent": ajan}, timeout=zaman_asimi)
            if yanit.status_code == 200:
                self.kurallar = RobotsKurallari(yanit.text)
            else:
                self.hata = f"robots.txt HTTP {yanit.status_code}"
        except Exception as e:  # ağ hatası: fail-closed
            self.hata = f"robots.txt alınamadı: {type(e).__name__}"

    def izinli_mi(self, url: str) -> bool:
        return self.kurallar is not None and self.kurallar.izinli_mi(url, self.ajan)
