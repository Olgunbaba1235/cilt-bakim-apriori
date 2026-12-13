"""Platformlar arası ürün eşleştirme (açıklanabilir, güven skorlu, yanlış eşleşmeye karşı muhafazakâr).

Değerlendirilen alternatif: RapidFuzz. Eklenmedi — ek bağımlılık gerektirir ve burada belirleyici olan benzerlik değil KURALLARDIR
(ölçü, varyant, derişim, barkod). Benzerlik için jeton Jaccard + `difflib` yeterlidir; marka bloklamasıyla 10 bin ürün ölçeğinde hızlıdır.

Sıra: (1) iki taraf da geçerli ve FARKLI GTIN → kesin farklı ürün. (2) GTIN eşit → 1,0 (ölçü çelişirse veri hatası: eşleşmez).
(3) Aksi halde marka uyumu + ölçü/varyant/derişim sertlikleri + ad benzerliği. Ölçü, varyant (SPF, ton, gece/gündüz, cilt tipi,
kullanıcı grubu) ya da derişim (%) iki tarafta da yazıp farklıysa ASLA eşleşmez. Eşikler: ≥0,85 otomatik, 0,70–0,85 onay bekler."""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from itertools import combinations

from ..providers.matching import miktar, miktar_uyumu
from .model import gtin_gecerli

ESIK_OTOMATIK, ESIK_ONAY = 0.85, 0.70
_TR = str.maketrans({"ı": "i", "İ": "i", "ğ": "g", "Ğ": "g", "ş": "s", "Ş": "s", "ç": "c", "Ç": "c", "ö": "o", "Ö": "o", "ü": "u", "Ü": "u"})
DURAK = {"ml", "gr", "g", "adet", "ve", "ile", "icin", "the", "by", "yeni", "orijinal", "original", "set"}
_VARYANT = {
    "kullanici": {"erkek": "erkek", "men": "erkek", "kadin": "kadin", "women": "kadin", "bebek": "bebek", "baby": "bebek", "cocuk": "cocuk", "kids": "cocuk"},
    "zaman": {"gece": "gece", "night": "gece", "gunduz": "gunduz", "day": "gunduz"},
    "cilt": {"yagli": "yagli", "kuru": "kuru", "karma": "karma", "hassas": "hassas", "normal": "normal", "akneli": "akneli"},
    "ozellik": {"parfumsuz": "parfumsuz", "renkli": "renkli", "tonlu": "renkli", "mat": "mat", "sprey": "sprey", "stick": "stick", "yedek": "yedek", "refill": "yedek"},
}


@lru_cache(maxsize=200_000)
def normalize(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", (s or "").translate(_TR).lower())
    s = "".join(c for c in s if not unicodedata.combining(c)).replace("'", "").replace("’", "")
    s = re.sub(r"[^a-z0-9%.# ]+", " ", s)                 # '+' atılır: 'SPF50+' ile 'SPF 50' aynı etiketi taşır
    s = re.sub(r"\b(spf|pa)\s*(\d)", r"\1 \2", s)
    return re.sub(r"\s+", " ", s).strip()


@lru_cache(maxsize=200_000)
def _jetonlar(s: str) -> tuple[str, ...]:
    return tuple(t for t in normalize(s).split() if t not in DURAK and not re.fullmatch(r"[.#]+", t))


@dataclass
class Aday:
    anahtar: tuple[str, str]               # (platform, platform_urun_id)
    ad: str | None
    marka: str | None = None
    barkod: str | None = None
    miktar_metni: str | None = None
    kategori_yolu: list[str] = field(default_factory=list)
    kalite: float = 0.0

    @property
    def platform(self) -> str:
        return self.anahtar[0]


_OLCU = re.compile(r"(?:\b\d+\s*x\s*)?\b\d+(?:\.\d+)?\s*(?:ml|cl|lt|l|mg|gr|gram|kg|g|adet)\b")


@lru_cache(maxsize=200_000)
def _varyantlar(ad: str | None) -> tuple:
    t = normalize(ad)
    v: dict[str, str] = {}
    if m := re.search(r"spf\s*(\d+)", t):
        v["spf"] = m.group(1)
    if m := re.search(r"(?:ton|renk|no|#)\s*(\d{1,3})\b", t):
        v["ton"] = m.group(1)
    for boyut, sozluk in _VARYANT.items():
        for j in t.split():
            if j in sozluk:
                v[boyut] = sozluk[j]
                break
    return tuple(v.items())


@lru_cache(maxsize=200_000)
def derisimler(ad: str | None) -> frozenset[str]:
    """Ad içindeki yüzde derişimleri ('%2', '0,5%', '%0.3') — formülasyon farkı göstergesi."""
    bulunan = re.findall(r"%\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*%", (ad or "").replace(",", "."))
    return frozenset(str(float(on or arka)) for on, arka in bulunan)


def varyantlar(ad: str | None) -> dict[str, str]:
    return dict(_varyantlar(ad))


def marka_uyumu(a: str | None, b: str | None) -> tuple[bool, float, str]:
    ja, jb = set(_jetonlar(a or "")), set(_jetonlar(b or ""))
    if not ja or not jb:
        return True, 0.85, "marka yalnız bir tarafta var"
    if ja <= jb or jb <= ja:
        return True, 1.0, "marka eşit"
    return False, 0.0, f"marka farklı ({a} ≠ {b})"


@dataclass
class Sonuc:
    guven: float
    yontem: str                            # barkod | ad | red
    gerekce: list[str]
    uyarilar: list[str] = field(default_factory=list)


def _red(neden: str) -> Sonuc:
    return Sonuc(0.0, "red", [neden])


def skorla(a: Aday, b: Aday) -> Sonuc:
    ga, gb = gtin_gecerli(a.barkod), gtin_gecerli(b.barkod)
    ma, mb = a.miktar_metni or a.ad, b.miktar_metni or b.ad
    m_ok, m_k, m_uyari = miktar_uyumu(ma, mb)
    if ga and gb:
        if ga != gb:
            return _red("barkodlar farklı: farklı ürün/varyant")
        if not m_ok:
            return _red(f"barkod eşit ama ölçü çelişiyor ({m_uyari}); veri hatası şüphesi")
        return Sonuc(1.0, "barkod", [f"barkod eşit ({ga})"])

    mk_ok, mk_k, mk_not = marka_uyumu(a.marka, b.marka)
    if not mk_ok:
        return _red(mk_not)
    if not m_ok:
        return _red(m_uyari or "ölçü uyumsuz")
    va, vb = varyantlar(a.ad), varyantlar(b.ad)
    for boyut in va.keys() & vb.keys():
        if va[boyut] != vb[boyut]:
            return _red(f"varyant farklı: {boyut} {va[boyut]} ≠ {vb[boyut]}")
    da, db = derisimler(a.ad), derisimler(b.ad)
    if da and db and da != db:
        return _red(f"derişim farklı: {sorted(da)} ≠ {sorted(db)}")

    marka_j = set(_jetonlar(a.marka or "")) | set(_jetonlar(b.marka or ""))
    def ol(ad: str | None) -> list[str]:                  # ölçü ve SPF ayrıca doğrulandı; ad benzerliğine girmez ("400" gibi model numaraları girer)
        metin = _OLCU.sub(" ", re.sub(r"\bspf \d+", " ", normalize(ad)))
        return [t for t in metin.split() if t not in DURAK and t not in marka_j]
    ja, jb = ol(a.ad), ol(b.ad)
    if not ja or not jb:
        return _red("ad bilgisi yetersiz")
    sa, sb = set(ja), set(jb)
    sim = 0.5 * len(sa & sb) / len(sa | sb) + 0.5 * SequenceMatcher(None, " ".join(sorted(sa)), " ".join(sorted(sb))).ratio()

    uyari, carpan = [], 1.0
    gerekce = [f"ad benzerliği {sim:.2f}", mk_not]
    if m_uyari:
        uyari.append(m_uyari)
    if miktar(ma) is None and miktar(mb) is None:
        carpan *= 0.9
        uyari.append("iki üründe de ölçü yok; paket boyutu doğrulanamadı")
    else:
        carpan *= m_k
    carpan *= mk_k
    asimetrik = [x for x in va.keys() ^ vb.keys()]
    if asimetrik:
        carpan *= 0.85
        uyari.append(f"varyant yalnız bir tarafta belirtilmiş: {', '.join(sorted(asimetrik))}")
    if bool(da) != bool(db):
        carpan *= 0.85
        uyari.append("derişim yalnız bir tarafta belirtilmiş")
    if a.kategori_yolu and b.kategori_yolu:
        ta = {t for k in a.kategori_yolu for t in _jetonlar(k)}
        tb = {t for k in b.kategori_yolu for t in _jetonlar(k)}
        if ta and tb and not ta & tb:
            carpan *= 0.9
            uyari.append("kategori adları farklı")
    if ga or gb:
        uyari.append("barkod yalnız bir tarafta; ad ile eşleştirildi")
    guven = round(sim * carpan, 3)
    if miktar(ma) is None or miktar(mb) is None:           # paket boyutu doğrulanamıyorsa asla otomatik eşleşmez
        guven = min(guven, ESIK_OTOMATIK - 0.01)
    return Sonuc(guven, "ad", gerekce, uyari)


def durum(guven: float, yontem: str) -> str | None:
    if yontem == "barkod" or guven >= ESIK_OTOMATIK:
        return "otomatik"
    return "onay_bekler" if guven >= ESIK_ONAY else None


def _blok(a: Aday) -> str:
    j = _jetonlar(a.marka or "")
    return j[0] if j else ""


def kumele(adaylar: list[Aday]) -> list[dict]:
    """Birden çok platformdan en az iki teklif içeren eşleşme kümeleri. Bir kümede platform başına en çok BİR teklif bulunur ve
    kümeye katılan her çift birbirine ≥ onay eşiğinde uyumludur (geçişli yanlış birleşme engellenir)."""
    bloklar: dict[str, list[Aday]] = {}
    for a in adaylar:
        bloklar.setdefault(_blok(a), []).append(a)
    bos = bloklar.get("", [])
    bos_idler = {id(x) for x in bos}
    kenarlar: list[tuple[float, str, Aday, Aday, Sonuc]] = []
    onbellek: dict[tuple, Sonuc] = {}

    def s(a: Aday, b: Aday) -> Sonuc:
        k = (a.anahtar, b.anahtar) if a.anahtar < b.anahtar else (b.anahtar, a.anahtar)
        if k not in onbellek:
            onbellek[k] = skorla(a, b)
        return onbellek[k]

    for ad, uyeler in bloklar.items():
        havuz = uyeler if ad == "" else uyeler + bos
        for a, b in combinations(havuz, 2):
            if a.platform != b.platform and (ad == "" or not (id(a) in bos_idler and id(b) in bos_idler)):
                r = s(a, b)
                if durum(r.guven, r.yontem):
                    kenarlar.append((r.guven, r.yontem, a, b, r))
    kenarlar.sort(key=lambda k: (-k[0], k[2].anahtar, k[3].anahtar))
    kume = {a.anahtar: [a] for a in adaylar}
    kenar_kayit: dict[int, list[Sonuc]] = {id(v): [] for v in kume.values()}
    for _, _, a, b, r in kenarlar:
        x, y = kume[a.anahtar], kume[b.anahtar]
        if x is y or {m.platform for m in x} & {m.platform for m in y}:
            continue
        if any(durum((rr := s(m, n)).guven, rr.yontem) is None for m in x for n in y):
            continue
        birlesik = x + y
        kenar_kayit[id(birlesik)] = kenar_kayit.pop(id(x)) + kenar_kayit.pop(id(y)) + [r]
        for m in birlesik:
            kume[m.anahtar] = birlesik
    sonuc, gorulen = [], set()
    for liste in kume.values():
        if id(liste) in gorulen or len(liste) < 2:
            continue
        gorulen.add(id(liste))
        rs = kenar_kayit[id(liste)]
        g = min(r.guven for r in rs)
        yontem = "barkod" if all(r.yontem == "barkod" for r in rs) else "ad"
        sonuc.append({"uyeler": sorted(m.anahtar for m in liste), "guven": g, "yontem": yontem, "durum": durum(g, yontem) if yontem != "barkod" else "otomatik",
                      "gerekce": sorted({x for r in rs for x in r.gerekce}), "uyarilar": sorted({x for r in rs for x in r.uyarilar})})
    return sorted(sonuc, key=lambda k: k["uyeler"])
