"""Ücretli/üçüncü taraf pazar veri sağlayıcıları için güvenli altyapı (Roketfy, MaviAPI, ...).

ÖNEMLİ: Bu modül GERÇEK bir bağlantı kurmaz. Yetkili anahtar, açık etkinleştirme bayrağı ve pozitif günlük/aylık
kredi sınırı yoksa adaptör `hazir=False` bildirir ve hiçbir ağ çağrısı yapılmaz. Sağlayıcının yanıt şeması
doğrulanana kadar `esleme_dogrulandi=False` kalır; bu durumda yönetici gözlem yazmaz ("başarılı" gösterilmez).
Sağlayıcı koşulları (saklama, yeniden dağıtım, ticari kullanım) yazılı olarak doğrulanmadıkça üretimde açılmamalıdır.

Parçalar: kredi bütçesi, dinamik yenileme planı, kalite kontrolü + tekilleştirme + artımlı yazım, kaynak izi.
"""
from __future__ import annotations

from .. import governance

import datetime as dt
import hashlib
import math
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Callable, Protocol


class ButceAsildi(RuntimeError):
    pass


class SaglayiciHazirDegil(RuntimeError):
    pass


# ------------------------------------------------------------------ kredi bütçesi
@dataclass
class KrediBudcesi:
    """Günlük ve aylık sert üst sınır. Sınır 0/negatifse sağlayıcı kapalıdır (sınırsız kullanım yok)."""
    gunluk: int
    aylik: int
    harcamalar: list[tuple[dt.datetime, int]] = field(default_factory=list)   # (UTC zaman, kredi) — depo sözleşmesi

    def gecerli(self) -> bool:
        return self.gunluk > 0 and self.aylik > 0 and self.gunluk <= self.aylik

    def kullanim(self, simdi: dt.datetime) -> tuple[int, int]:
        gun = sum(k for z, k in self.harcamalar if z.date() == simdi.date())
        ay = sum(k for z, k in self.harcamalar if (z.year, z.month) == (simdi.year, simdi.month))
        return gun, ay

    def kalan(self, simdi: dt.datetime) -> int:
        gun, ay = self.kullanim(simdi)
        return max(min(self.gunluk - gun, self.aylik - ay), 0)

    def harca(self, kredi: int, simdi: dt.datetime) -> None:
        if not self.gecerli():
            raise ButceAsildi("Kredi sınırı tanımlı değil; sağlayıcı kapalı.")
        if kredi <= 0 or kredi > self.kalan(simdi):
            raise ButceAsildi("Günlük veya aylık kredi sınırı aşılır.")
        self.harcamalar.append((simdi, kredi))


# ------------------------------------------------------------------ dinamik yenileme
@dataclass
class Hedef:
    anahtar: str                       # tekil ürün anahtarı
    oncelik: float = 1.0               # 0-3: takip listesi/rakip marka/çok satan ürün daha yüksek
    son_cekim: dt.datetime | None = None
    son_degisim: dt.datetime | None = None
    degisim_sayisi_30g: int = 0
    ardisik_degismeyen: int = 0
    url: str | None = None             # sağlayıcıya gönderilecek ürün adresi (kayıtlı hedeften)
    hata_sayisi: int = 0
    sonraki_deneme: dt.datetime | None = None    # başarısız istek sonrası üstel geri çekilme


def yenileme_araligi_saat(h: Hedef, alt_sinir: float = 6.0) -> float:
    """Sık değişen ve öncelikli ürünler sık, durağan ürünler seyrek çekilir (`alt_sinir` saat – 14 gün; alt sınır politikadan gelir)."""
    taban = 24.0
    taban /= 1 + min(h.degisim_sayisi_30g, 12) / 3          # çok değişen: 24 → 4.8 saat
    taban *= 1 + min(h.ardisik_degismeyen, 10) / 2          # hep aynı kalan: 24 → 144 saat
    taban /= max(h.oncelik, 0.25)
    return float(min(max(taban, alt_sinir), 14 * 24.0))


def geri_cekilme(hata_sayisi: int, simdi: dt.datetime, azami_deneme: int = 5) -> tuple[dt.datetime | None, bool]:
    """Üstel geri çekilme: 1, 2, 4, 8, 16 saat (en çok 24). `azami_deneme` hatadan sonra hedef pasifleştirilir."""
    if hata_sayisi >= azami_deneme:
        return None, True
    return simdi + dt.timedelta(hours=min(2 ** max(hata_sayisi - 1, 0), 24)), False


def vadesi_gelenler(hedefler: list[Hedef], simdi: dt.datetime, kredi_siniri: int, kredi_basina: int = 1) -> list[Hedef]:
    """Vadesi gelen hedefleri gecikme/öncelik oranına göre sıralar ve kalan krediye sığanları döndürür."""
    adaylar = []
    for h in hedefler:
        if h.sonraki_deneme is not None and h.sonraki_deneme > simdi:
            continue                                       # başarısız istek için geri çekilme süresi dolmadı
        aralik = yenileme_araligi_saat(h)
        gecen = float("inf") if h.son_cekim is None else (simdi - h.son_cekim).total_seconds() / 3600
        if gecen >= aralik:
            adaylar.append((0 if h.son_cekim is None else 1, -(gecen / aralik) * max(h.oncelik, 0.25), h.anahtar, h))
    adaylar.sort(key=lambda x: x[:3])
    return [x[3] for x in adaylar][: max(kredi_siniri // max(kredi_basina, 1), 0)]


# ------------------------------------------------------------------ gözlem, kalite, tekilleştirme
@dataclass(frozen=True)
class Gozlem:
    kaynak: str                  # sağlayıcı kodu
    urun_anahtari: str
    zaman: dt.datetime
    fiyat: float | None
    ad: str | None = None
    marka: str | None = None
    kategori: str | None = None
    satici: str | None = None
    stokta: bool | None = None
    puan: float | None = None
    degerlendirme_sayisi: int | None = None
    kampanyalar: tuple[str, ...] = ()
    istek_kimligi: str | None = None
    kredi: int = 0
    ham_ozet: str | None = None  # ham yanıtın SHA-256 özeti (izlenebilirlik; ham veri saklanmaz)


def _ascii(s: str) -> str:
    s = s.replace("İ", "i").replace("I", "ı").lower()
    return re.sub(r"[^a-z0-9ğüşıöç ]+", " ", unicodedata.normalize("NFC", s)).strip()


def urun_anahtari(barkod: str | None = None, url: str | None = None, marka: str | None = None, ad: str | None = None) -> str:
    """Tekilleştirme: barkod > Trendyol ürün kimliği (URL'den) > marka+normalize ad."""
    if barkod and re.fullmatch(r"\d{8,14}", barkod.strip()):
        return f"gtin:{barkod.strip()}"
    if url and (m := re.search(r"-p-(\d+)", url)):
        return f"ty:{m.group(1)}"
    if ad:
        govde = _ascii(marka or "") + "|" + re.sub(r"\s+", " ", _ascii(ad))
        return "ad:" + hashlib.sha1(govde.encode()).hexdigest()[:16]
    raise ValueError("Tekilleştirme için barkod, URL ya da ad gerekir.")


@dataclass
class KaliteRaporu:
    gecerli: list[Gozlem] = field(default_factory=list)
    reddedilen: list[tuple[str, str]] = field(default_factory=list)    # (anahtar, neden)
    supheli: list[tuple[str, str]] = field(default_factory=list)       # yazılır ama işaretlenir


def kalite_kontrolu(gozlemler: list[Gozlem], simdi: dt.datetime, onceki_fiyat: Callable[[str], float | None] | None = None,
                    ani_degisim: float = 0.7) -> KaliteRaporu:
    r = KaliteRaporu()
    for g in gozlemler:
        if g.fiyat is None or not isinstance(g.fiyat, (int, float)) or not math.isfinite(g.fiyat) or g.fiyat <= 0:
            r.reddedilen.append((g.urun_anahtari, "fiyat yok/geçersiz")); continue
        if g.zaman > simdi + dt.timedelta(minutes=5):
            r.reddedilen.append((g.urun_anahtari, "gelecek tarihli gözlem")); continue
        if not g.kaynak or not g.istek_kimligi:
            r.reddedilen.append((g.urun_anahtari, "kaynak izi eksik")); continue
        onceki = onceki_fiyat(g.urun_anahtari) if onceki_fiyat else None
        if onceki and abs(g.fiyat / onceki - 1) >= ani_degisim:
            r.supheli.append((g.urun_anahtari, f"ani fiyat değişimi ({onceki:.2f} → {g.fiyat:.2f})"))
        r.gecerli.append(g)
    return r


def artimli_filtre(gozlemler: list[Gozlem], onceki: Callable[[str], Gozlem | None], kalp_atisi_gun: int = 7) -> list[Gozlem]:
    """Aynı anahtar için fiyat/stok/kampanya değişmediyse yazma; en çok `kalp_atisi_gun` günde bir 'hâlâ aynı' kaydı yaz.
    Aynı partide tekrar eden anahtar için yalnız en yeni gözlem tutulur."""
    son: dict[str, Gozlem] = {}
    for g in sorted(gozlemler, key=lambda x: x.zaman):
        son[g.urun_anahtari] = g
    yazilacak = []
    for k, g in son.items():
        o = onceki(k)
        degisti = (o is None or o.fiyat != g.fiyat or o.stokta != g.stokta or set(o.kampanyalar) != set(g.kampanyalar)
                   or (g.zaman - o.zaman) >= dt.timedelta(days=kalp_atisi_gun))
        if degisti:
            yazilacak.append(g)
    return yazilacak


# ------------------------------------------------------------------ adaptörler
class Taşıma(Protocol):
    def __call__(self, yontem: str, url: str, basliklar: dict, parametreler: dict) -> tuple[int, dict]: ...


class PazarSaglayici:
    kod = ad = ""
    kredi_basina = 1
    esleme_dogrulandi = False
    ticari_haklar_dogrulandi = False

    def __init__(self, anahtar: str | None, butce: KrediBudcesi, etkin: bool = False, tasima: Taşıma | None = None,
                 sema_dogrulandi: bool = False, haklar_dogrulandi: bool = False):
        self._anahtar, self.butce, self.etkin, self._tasima = anahtar, butce, etkin, tasima
        # Doğrulama bayrakları YALNIZ operatörün açık beyanıyla (env) açılır: gerçek yanıtla şema kontrolü ve yazılı hak teyidi sonrası.
        if sema_dogrulandi:
            self.esleme_dogrulandi = True
        if haklar_dogrulandi:
            self.ticari_haklar_dogrulandi = True

    def eksikler(self) -> list[str]:
        e = []
        if not self._anahtar:
            e.append("API anahtarı yok.")
        if not self.etkin:
            e.append("Sağlayıcı açıkça etkinleştirilmedi.")
        e += governance.karar(self.kod, "aktarim")[1]           # kaynak kaydı: durdurma ve durum
        if not self.butce.gecerli():
            e.append("Pozitif günlük ve aylık kredi sınırı tanımlı değil.")
        if not self.ticari_haklar_dogrulandi:
            e.append("Saklama/ticari kullanım hakları yazılı olarak doğrulanmadı.")
        if not self.esleme_dogrulandi:
            e.append("Yanıt şeması gerçek yanıtla doğrulanmadı.")
        if self._tasima is None:
            e.append("Ağ taşıması bağlı değil.")
        return e

    @property
    def hazir(self) -> bool:
        return not self.eksikler()

    def getir(self, hedef: Hedef, simdi: dt.datetime) -> Gozlem:
        e = self.eksikler()
        if e:
            raise SaglayiciHazirDegil("; ".join(e))
        self.butce.harca(self.kredi_basina, simdi)      # önce bütçe: başarısız istek de sayılmış varsayılır (güvenli taraf)
        durum, govde = self._tasima("GET", self.uc_nokta(hedef), self.basliklar(), self.parametreler(hedef))
        if durum != 200:
            raise RuntimeError(f"{self.kod}: HTTP {durum}")
        return self.normalize(hedef, govde, simdi)

    def uc_nokta(self, hedef: Hedef) -> str: raise NotImplementedError
    def basliklar(self) -> dict: return {"Authorization": f"Bearer {self._anahtar}"}
    def parametreler(self, hedef: Hedef) -> dict: return {}
    def normalize(self, hedef: Hedef, govde: dict, simdi: dt.datetime) -> Gozlem: raise NotImplementedError


class RoketfySaglayici(PazarSaglayici):
    """Roketfy Data Engine. Uç nokta ve kimlik doğrulama kamu sayfasından (10 Aralık 2026); yanıt alanları DOĞRULANMADI.

    `ALAN_ESLEME` gerçek bir yanıtla doğrulanıp `esleme_dogrulandi = True` yapılana kadar sağlayıcı hazır olmaz."""
    kod, ad = "roketfy", "Roketfy Data Engine"
    BASE = "https://data-api.roketfy.com/v1/trendyol/product-detail"
    ALAN_ESLEME = {"fiyat": "price", "ad": "name", "marka": "brand", "satici": "seller"}   # VARSAYIM — doğrulanmadı

    def uc_nokta(self, hedef): return self.BASE

    def parametreler(self, hedef):
        # Yalnız Trendyol ürün URL'si; hedef anahtarı "ty:<id>" ise URL kayıtlı hedeften gelmelidir.
        return {"url": hedef.url or ""}

    def normalize(self, hedef, govde, simdi):
        a = self.ALAN_ESLEME
        ozet = hashlib.sha256(repr(sorted(govde.items(), key=lambda x: str(x[0]))).encode()).hexdigest()
        fiyat = govde.get(a["fiyat"])
        return Gozlem(self.kod, hedef.anahtar, simdi, float(fiyat) if isinstance(fiyat, (int, float)) else None, ad=govde.get(a["ad"]),
                      marka=govde.get(a["marka"]), satici=govde.get(a["satici"]), istek_kimligi=f"{self.kod}-{ozet[:12]}",
                      kredi=self.kredi_basina, ham_ozet=ozet)


class MaviApiSaglayici(PazarSaglayici):
    """MaviAPI Trendyol (RESMİ OLMAYAN üçüncü taraf API). Şema 11 Aralık 2026'da kamu dokümanından okundu (maviapi.com/tr/apis/trendyol):
    Taban `https://api.maviapi.com/v1/sites/trendyol`, `Authorization: Bearer <anahtar>`, her uç nokta 5 kredi (başarısız çağrı ücretsiz),
    ücretsiz plan 1.000 kredi/ay. Yanıt alanları örneklerden alınmıştır ve gerçek yanıtla DOĞRULANMADI: sağlayıcı, operatör
    `MAVIAPI_SCHEMA_VERIFIED=true` (scripts.provider_probe sonrası) ve `MAVIAPI_RIGHTS_VERIFIED=true` (yazılı hak teyidi) demeden hazır olmaz."""
    kod, ad = "maviapi", "MaviAPI (resmi olmayan Trendyol veri API'si)"
    kredi_basina = 5
    TABAN = "https://api.maviapi.com/v1/sites/trendyol"
    URUN = TABAN + "/get_product"
    ARAMA = TABAN + "/search_products"
    BEKLENEN_URUN_ALANLARI = ("id", "name", "brand", "category", "price", "rating", "rating_count", "seller", "url", "promotions")

    def uc_nokta(self, hedef): return self.URUN

    def parametreler(self, hedef):
        m = re.fullmatch(r"ty:(\d{1,19})", hedef.anahtar or "")
        if m:
            return {"product_id": m.group(1)}
        if hedef.url and (m := re.search(r"-p-(\d+)", hedef.url)):
            return {"product_id": m.group(1)}
        raise ValueError("MaviAPI için 'ty:<ürün kimliği>' anahtarlı hedef gerekir.")

    @staticmethod
    def _sayi(v):
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None

    def normalize(self, hedef, govde, simdi):
        d = govde.get("product") if isinstance(govde.get("product"), dict) else govde
        ozet = hashlib.sha256(repr(sorted(d.items(), key=lambda x: str(x[0]))).encode()).hexdigest()
        satici = d.get("seller")
        kat = d.get("category_path") or d.get("category")
        # Güncel fiyat: `selling_price` varsa o, yoksa `price`. İkisinin farkı doğrulanmadı; probe raporunda iki alan da görünür.
        fiyat = self._sayi(d.get("selling_price")) or self._sayi(d.get("price"))
        puan_sayisi = d.get("rating_count")
        return Gozlem(self.kod, hedef.anahtar, simdi, fiyat, ad=d.get("name") if isinstance(d.get("name"), str) else None,
                      marka=d.get("brand") if isinstance(d.get("brand"), str) else None, kategori=kat if isinstance(kat, str) else None,
                      satici=(satici.get("name") if isinstance(satici, dict) else satici) if isinstance(satici, (dict, str)) else None,
                      stokta=d.get("in_stock") if isinstance(d.get("in_stock"), bool) else None, puan=self._sayi(d.get("rating")),
                      degerlendirme_sayisi=int(puan_sayisi) if isinstance(puan_sayisi, int) and not isinstance(puan_sayisi, bool) else None,
                      kampanyalar=tuple(str(x) for x in d.get("promotions") or [] if isinstance(x, str))[:10],
                      istek_kimligi=f"{self.kod}-{ozet[:12]}", kredi=self.kredi_basina, ham_ozet=ozet)


def sema_raporu(govde: dict, beklenen: tuple[str, ...]) -> dict:
    """Gerçek bir yanıtın YAPISINI (alan adı ve tür; DEĞER YOK) çıkarır ve beklenen alanlarla karşılaştırır. Anahtar veya içerik saklanmaz."""
    d = govde.get("product") if isinstance(govde.get("product"), dict) else govde
    turler = {k: type(v).__name__ for k, v in d.items()} if isinstance(d, dict) else {}
    return {"alanlar": turler, "bulunan": [a for a in beklenen if a in turler], "eksik": [a for a in beklenen if a not in turler],
            "ek_alanlar": sorted(set(turler) - set(beklenen))}


def saglayici_durumlari(ayar: dict) -> list[dict]:
    """Arayüz/yönetim için dürüst durum: hazır mı, ne eksik. `ayar` env'den okunmuş basit sözlüktür."""
    cikti = []
    for sinif in (RoketfySaglayici, MaviApiSaglayici):
        b = KrediBudcesi(int(ayar.get(f"{sinif.kod}_gunluk", 0) or 0), int(ayar.get(f"{sinif.kod}_aylik", 0) or 0))
        s = sinif(ayar.get(f"{sinif.kod}_anahtar"), b, bool(ayar.get(f"{sinif.kod}_etkin")), None,
                  sema_dogrulandi=bool(ayar.get(f"{sinif.kod}_sema")), haklar_dogrulandi=bool(ayar.get(f"{sinif.kod}_haklar")))
        cikti.append({"kod": s.kod, "ad": s.ad, "hazir": s.hazir, "eksikler": s.eksikler(), "kredi_basina": s.kredi_basina, "aylik_kredi": b.aylik, "gunluk_kredi": b.gunluk})
    return cikti


# ------------------------------------------------------------------ yönetici
@dataclass
class CalismaSonucu:
    istenen: int = 0
    cekilen: int = 0
    yazilan: list[Gozlem] = field(default_factory=list)
    kalite: KaliteRaporu = field(default_factory=KaliteRaporu)
    hatalar: list[tuple[str, str]] = field(default_factory=list)
    butce_nedeniyle_atlanan: int = 0
    kullanilan_kredi: int = 0


def calistir(saglayici: PazarSaglayici, hedefler: list[Hedef], simdi: dt.datetime,
             onceki: Callable[[str], Gozlem | None] = lambda k: None) -> CalismaSonucu:
    """Vadesi gelen hedefleri bütçe dahilinde çeker; kalite, tekilleştirme ve artımlı filtreden geçirir."""
    s = CalismaSonucu()
    e = saglayici.eksikler()
    if e:
        raise SaglayiciHazirDegil("; ".join(e))
    sira = vadesi_gelenler(hedefler, simdi, saglayici.butce.kalan(simdi), saglayici.kredi_basina)
    s.istenen = len(sira)
    once_gun = saglayici.butce.kullanim(simdi)[0]
    ham = []
    for h in sira:
        try:
            ham.append(saglayici.getir(h, simdi))
            s.cekilen += 1
        except ButceAsildi:
            s.butce_nedeniyle_atlanan += 1
            break
        except Exception as exc:                # tek ürün hatası partiyi durdurmaz; kredi harcanmış sayılır
            s.hatalar.append((h.anahtar, type(exc).__name__))
    s.kullanilan_kredi = (saglayici.butce.kullanim(simdi)[0] - once_gun) if once_gun is not None else 0
    s.kalite = kalite_kontrolu(ham, simdi, lambda k: (o.fiyat if (o := onceki(k)) else None))
    s.yazilan = artimli_filtre(s.kalite.gecerli, onceki)
    return s


def httpx_tasima(zaman_asimi: float = 15.0) -> Taşıma:
    """Gerçek HTTP taşıması (yönlendirme yok, kısa zaman aşımı, ortam vekili yok). Yalnız hazır sağlayıcıda kullanılır."""
    import httpx

    def _istek(yontem: str, url: str, basliklar: dict, parametreler: dict) -> tuple[int, dict]:
        if not url.startswith("https://"):
            raise ValueError("Yalnız HTTPS adresleri çağrılabilir.")
        with httpx.Client(timeout=zaman_asimi, follow_redirects=False, trust_env=False) as c:
            r = c.request(yontem, url, headers=basliklar, params=parametreler)
        try:
            return r.status_code, r.json() if r.status_code == 200 else {}
        except ValueError:
            return r.status_code, {}
    return _istek


def saglayici_olustur(kaynak: str, butce, env=None, tasima=None):
    """Ortam değişkenlerinden sağlayıcı kurar. Bayraklar yoksa KAPALI kalır; hiçbir şey otomatik açılmaz."""
    import os
    env = os.environ if env is None else env
    sinif = {"roketfy": RoketfySaglayici, "maviapi": MaviApiSaglayici}[kaynak]
    pre = kaynak.upper()
    acik = lambda ad: str(env.get(f"{pre}_{ad}", "")).lower() in {"1", "true", "evet"}
    return sinif(env.get(f"{pre}_API_KEY"), butce, acik("ENABLED"), tasima if tasima is not None else httpx_tasima(),
                 sema_dogrulandi=acik("SCHEMA_VERIFIED"), haklar_dogrulandi=acik("RIGHTS_VERIFIED"))


def guncelleme_politikasi(env=None) -> dict:
    """Güncelleme sıklıkları (saat), ortamdan ayarlanabilir. Varsayılanlar: takip 6, popüler 12, kategori listesi 24, yeni ürün keşfi 24, yorum 60 (48–72), içerik 168."""
    import os
    env = os.environ if env is None else env
    varsayilan = {"takip": 6, "populer": 12, "kategori": 24, "yeni_urun": 24, "yorum": 60, "icerik": 168}
    sonuc = {}
    for ad, v in varsayilan.items():
        ham = str(env.get(f"DERMAAI_REFRESH_{ad.upper()}_H", "")).strip()
        try:
            x = float(ham) if ham else float(v)
        except ValueError:
            x = float(v)
        sonuc[ad] = min(max(x, 1.0), 24 * 30.0)
    return sonuc
