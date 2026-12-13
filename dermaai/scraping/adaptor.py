"""Kaynak adaptörü tabanı: schema.org JSON-LD (standart, öncelikli) + adaptöre özgü DOM tamamlayıcıları.

Adaptörler yalnız AYRIŞTIRIR; ağ erişimi, izin ve hız sınırı `motor.py` ile `izin.py`'dedir. Bir sayfada ürün sinyali yoksa
`SayfaYapisiHatasi` fırlatılır (sessizce boş kayıt üretilmez). Kaynakta olmayan alan None kalır."""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

from ..providers.matching import _MIKTAR
from .html import Dugum, ayristir, json_ld, meta, tur_mu
from .model import UrunGozlemi, fiyat_dogrula, gtin_gecerli, indirim, kalite_skoru, kucuk, ozet, tr_sayi


class SayfaYapisiHatasi(Exception):
    pass


@dataclass
class ListeKarti:
    platform_urun_id: str
    url: str
    ad: str | None = None
    fiyat: float | None = None


@dataclass
class KategoriAdayi:
    yol: str
    ad: str
    ust_yol: str | None = None
    grup: str | None = None
    kategori_id: str | None = None


ENGEL_IFADELERI = ("captcha", "robot olmadığınızı", "robot check", "type the characters", "güvenlik doğrulaması",
                   "just a moment", "erişiminiz engellendi", "access denied", "unusual traffic", "olağan dışı trafik")
ANA_SAYFA = {"anasayfa", "ana sayfa", "home", "trendyol", "hepsiburada", "amazon.com.tr", "tüm kategoriler"}
MIKTAR_ANAHTARLARI = ("hacim", "net miktar", "net hacim", "miktar", "ağırlık", "net ağırlık", "boyut", "içerik miktarı")
INCI_ANAHTARLARI = ("içindekiler", "içerik", "ingredients", "inci")


def engel_nedeni(html: str, durum: int = 200) -> str | None:
    """CAPTCHA / bot doğrulaması / erişim engeli işareti. Bulunursa kaynak durdurulur; aşılmaya çalışılmaz.
    Gerçek ürün sayfalarını yanlış işaretlememek için gövde araması yalnız kısa (ara sayfa boyutunda) yanıtlarda yapılır."""
    if durum in (401, 403, 407, 451):
        return f"HTTP {durum}"
    h = (html or "").lower()
    baslik = re.search(r"<title[^>]*>(.*?)</title>", h[:6000], re.S)
    if baslik and any(i in baslik.group(1) for i in ENGEL_IFADELERI + ("güvenlik",)):
        return "bot doğrulama sayfası"
    if len(h) < 4000:
        return next((f"engel işareti: {i}" for i in ENGEL_IFADELERI if i in h), None)
    return None


def makine_sayi(x) -> float | None:
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return float(x)
    try:
        return float(str(x).strip())
    except (TypeError, ValueError):
        return tr_sayi(x)


def _ad(x) -> str | None:
    if isinstance(x, dict):
        x = x.get("name")
    x = re.sub(r"\s+", " ", str(x)).strip() if x else ""
    return x or None


class KaynakAdaptoru:
    kod = ad = taban_url = ""
    urun_yolu: re.Pattern = re.compile(r"$^")

    # ---- URL yardımcıları
    def kimlik(self, url: str) -> str | None:
        m = self.urun_yolu.search(urlsplit(url).path)
        return m.group("id") if m else None

    def mutlak(self, href: str) -> str:
        u = urljoin(self.taban_url + "/", href)
        p = urlsplit(u)
        return f"{p.scheme}://{p.netloc}{p.path}"          # sorgu/parça atılır: izleme parametresi ve robots riskleri taşınmaz

    def kategori_url(self, yol: str, sayfa: int = 1) -> str:
        raise NotImplementedError

    def kategorileri_kesfet(self, html: str) -> list[KategoriAdayi]:
        """Kategori/gezinme HTML'inden alt kategori yollarını keşfeder (sorgu parametreleri atılır)."""
        return []

    # ---- liste sayfası
    def liste_ayikla(self, html: str) -> list[ListeKarti]:
        kok = ayristir(html)
        kartlar: dict[str, ListeKarti] = {}
        for ld in json_ld(kok):                                           # 1) ItemList
            if tur_mu(ld, "ItemList"):
                for e in ld.get("itemListElement") or []:
                    o = e.get("item", e) if isinstance(e, dict) else {}
                    url = o.get("url") if isinstance(o, dict) else None
                    if url and (i := self.kimlik(url)):
                        kartlar.setdefault(i, ListeKarti(i, self.mutlak(url), _ad(o)))
        for a in kok.bul_hepsi("a", ozellik="href"):                      # 2) ürün bağlantıları
            href = a.ozellik["href"]
            if (i := self.kimlik(urlsplit(href).path)) and i not in kartlar:
                kartlar[i] = ListeKarti(i, self.mutlak(href), a.ozellik.get("title") or None)
        if not kartlar:
            raise SayfaYapisiHatasi("Liste sayfasında ürün bağlantısı bulunamadı (boş sonuç ya da sayfa yapısı değişti).")
        return list(kartlar.values())

    # ---- ürün sayfası
    def urun_ayikla(self, html: str, url: str, zaman: str) -> UrunGozlemi:
        kok = ayristir(html)
        graf = json_ld(kok)
        urun = next((x for x in graf if tur_mu(x, "Product")), None)
        g = UrunGozlemi(self.kod, self.kimlik(url) or "", self.mutlak(url), zaman)
        if urun:
            self._jsonld(g, urun, graf)
        self.dom_tamamla(kok, g)
        if not g.platform_urun_id and urun:
            g.platform_urun_id = str(urun.get("sku") or "") or ""
        if not (g.ad and g.platform_urun_id):
            raise SayfaYapisiHatasi(f"{self.ad}: ürün adı/kimliği bulunamadı (sayfa yapısı değişti ya da ürün sayfası değil).")
        self._bitir(g)
        g.kaynak_ozet = ozet(html)
        g.kalite = kalite_skoru(g)
        return g

    def dom_tamamla(self, kok: Dugum, g: UrunGozlemi) -> None:      # adaptöre özgü
        pass

    def _jsonld(self, g: UrunGozlemi, u: dict, graf: list[dict]) -> None:
        g.ad = _ad(u.get("name"))
        g.marka = _ad(u.get("brand"))
        for k in ("gtin13", "gtin", "gtin12", "gtin14", "gtin8"):
            if u.get(k) and (b := gtin_gecerli(str(u[k]))):
                g.barkod = b
                break
        o = u.get("offers")
        teklifler = o if isinstance(o, list) else (o.get("offers") if isinstance(o, dict) and isinstance(o.get("offers"), list) else ([o] if isinstance(o, dict) else []))
        birincil = None
        for tk in teklifler:
            if not isinstance(tk, dict):
                continue
            f = makine_sayi(tk.get("price") if tk.get("price") is not None else tk.get("lowPrice"))
            durum = str(tk.get("availability") or "")
            stok = "stokta" if re.search(r"InStock|LimitedAvailability|PreOrder", durum) else ("tukendi" if re.search(r"OutOfStock|SoldOut|Discontinued", durum) else None)
            satici = _ad(tk.get("seller"))
            if birincil is None:
                birincil = (f, tk.get("priceCurrency") or None, stok, satici)
            if satici or f is not None:
                g.satici_teklifleri.append({"satici": satici, "fiyat": f, "satici_puani": None, "stokta": None if stok is None else stok == "stokta"})
        if birincil is None and isinstance(o, dict):
            f = makine_sayi(o.get("price") if o.get("price") is not None else o.get("lowPrice"))
            durum = str(o.get("availability") or "")
            stok = "stokta" if re.search(r"InStock|LimitedAvailability|PreOrder", durum) else ("tukendi" if re.search(r"OutOfStock|SoldOut|Discontinued", durum) else None)
            birincil = (f, o.get("priceCurrency") or None, stok, _ad(o.get("seller")))
        if birincil is not None:
            g.fiyat, g.para_birimi, g.stok_durumu, g.satici_adi = birincil
        r = u.get("aggregateRating")
        if isinstance(r, dict):
            g.puan = makine_sayi(r.get("ratingValue"))
            n = makine_sayi(r.get("reviewCount") if r.get("reviewCount") is not None else r.get("ratingCount"))
            g.degerlendirme_sayisi = int(n) if n is not None else None
        ham_yorum = u.get("review")
        if isinstance(ham_yorum, dict):
            ham_yorum = [ham_yorum]
        if isinstance(ham_yorum, list) and ham_yorum:
            g.yorum_ozeti = yorum_ozeti_olustur([
                {"metin": y.get("reviewBody") or y.get("description") or "",
                 "puan": makine_sayi((y.get("reviewRating") or {}).get("ratingValue") if isinstance(y.get("reviewRating"), dict) else None)}
                for y in ham_yorum if isinstance(y, dict)
            ])
        for b in graf:
            if tur_mu(b, "BreadcrumbList"):
                ogeler = sorted((e for e in b.get("itemListElement") or [] if isinstance(e, dict)), key=lambda e: e.get("position") or 0)
                g.kategori_yolu = self._yol([_ad(e.get("item", e)) for e in ogeler], g.ad)
                break
        else:
            if isinstance(u.get("category"), str):
                g.kategori_yolu = self._yol(re.split(r"\s*[>/]\s*", u["category"]), g.ad)

    @staticmethod
    def _yol(parcalar: list[str | None], urun_adi: str | None) -> list[str]:
        yol = [p for p in parcalar if p and kucuk(p) not in ANA_SAYFA]
        return yol[:-1] if yol and urun_adi and kucuk(yol[-1]) == kucuk(urun_adi) else yol

    def _bitir(self, g: UrunGozlemi) -> None:
        g.fiyat = fiyat_dogrula(g.fiyat, g.uyarilar)
        g.onceki_fiyat = fiyat_dogrula(g.onceki_fiyat, g.uyarilar, "önceki fiyat")
        g.onceki_fiyat, g.indirim_orani = indirim(g.fiyat, g.onceki_fiyat)
        if g.puan is not None and not 0 <= g.puan <= 5:
            g.uyarilar.append(f"puan 0–5 dışında ({g.puan:g}); boş bırakıldı")
            g.puan = None
        if g.degerlendirme_sayisi is not None and g.degerlendirme_sayisi < 0:
            g.degerlendirme_sayisi = None
        for k, v in g.ozellikler.items():
            kl = kucuk(k)
            if g.inci is None and any(a in kl for a in INCI_ANAHTARLARI) and len(v) > 20:
                g.inci = v
            if g.miktar_metni is None and any(a in kl for a in MIKTAR_ANAHTARLARI) and _MIKTAR.search(kucuk(v).replace(",", ".")):
                g.miktar_metni = v
            if g.barkod is None and any(a in kl for a in ("barkod", "gtin", "ean")):
                g.barkod = gtin_gecerli(v)
        if g.miktar_metni is None and g.ad and (m := _MIKTAR.search(kucuk(g.ad).replace(",", "."))):
            g.miktar_metni = m.group(0)
        if g.marka is None:
            g.uyarilar.append("marka kaynakta bulunamadı")
        g.kategori_yolu = [p for p in g.kategori_yolu if p]
        g.satici_teklifleri = _teklifleri_duzenle(g)


def yorum_ozeti_olustur(yorumlar: list[dict]) -> dict | None:
    """İzinli yorum girdisini yalnız toplu duygu/tema özetine indirger; ham yorum metni ve yazar adı SAKLANMAZ."""
    from ..analytics import reviews
    if not yorumlar:
        return None
    sonuc = reviews.sikayet_analizi(yorumlar, ornek_sayisi=0)
    if not sonuc.get("yorum"):
        return None
    ozet_out = {
        "yorum": sonuc["yorum"],
        "olumsuz_yorum": sonuc["olumsuz_yorum"],
        "olumsuz_oran_yuzde": sonuc["olumsuz_oran_yuzde"],
        "ortalama_puan": sonuc.get("ortalama_puan"),
        "temalar": [{"tema": t["tema"], "etiket": t["etiket"], "taraf": t["taraf"], "adet": t["adet"]} for t in sonuc.get("temalar") or []],
    }
    for k in ("olumlu_yorum", "notr_yorum", "olumlu_oran_yuzde", "notr_oran_yuzde"):
        if k in sonuc:
            ozet_out[k] = sonuc[k]
    return ozet_out


def _teklifleri_duzenle(g: UrunGozlemi) -> list[dict]:
    """Satıcı tekliflerini doğrular, tekilleştirir ve fiyata göre artan sıralar; ürün tekil kalır."""
    from .model import FIYAT_ALT, FIYAT_UST
    adaylar = list(g.satici_teklifleri)
    if g.satici_adi and g.fiyat is not None:
        adaylar.insert(0, {"satici": g.satici_adi, "fiyat": g.fiyat, "satici_puani": g.satici_puani,
                           "stokta": None if g.stok_durumu is None else g.stok_durumu == "stokta"})
    gorulen: dict[tuple[str, float], dict] = {}
    for tk in adaylar:
        f = tk.get("fiyat")
        if f is None or not (FIYAT_ALT <= float(f) <= FIYAT_UST):
            continue
        f_yuvarla = round(float(f), 2)
        satici = _ad(tk.get("satici")) or "Bilinmeyen satıcı"
        anahtar = (kucuk(satici), f_yuvarla)
        puan = tk.get("satici_puani")
        puan = round(float(puan), 2) if isinstance(puan, (int, float)) and 0 <= float(puan) <= 5 else None
        mevcut = gorulen.get(anahtar)
        if mevcut is None:
            gorulen[anahtar] = {"satici": satici, "fiyat": f_yuvarla, "satici_puani": puan, "stokta": tk.get("stokta")}
        else:
            if mevcut["satici_puani"] is None and puan is not None:
                mevcut["satici_puani"] = puan
            if mevcut["stokta"] is None and tk.get("stokta") is not None:
                mevcut["stokta"] = tk.get("stokta")
    return sorted(gorulen.values(), key=lambda x: (x["fiyat"], kucuk(x["satici"])))


def tablo_ciftleri(kok: Dugum, kapsayici_kosulu: dict) -> dict[str, str]:
    """Bir kapsayıcı altındaki <tr><th|td>anahtar</th><td>değer</td></tr> ve <li><span>anahtar</span><span>değer</span></li> çiftleri."""
    sonuc: dict[str, str] = {}
    for kap in kok.bul_hepsi(**kapsayici_kosulu):
        for tr in kap.bul_hepsi("tr"):
            h = [c for c in tr.cocuklar if isinstance(c, Dugum) and c.etiket in ("th", "td")]
            if len(h) >= 2 and h[0].metin() and h[1].metin():
                sonuc.setdefault(h[0].metin().rstrip(":"), h[1].metin())
        for li in kap.bul_hepsi("li"):
            h = [c for c in li.cocuklar if isinstance(c, Dugum) and c.etiket == "span"]
            if len(h) >= 2 and h[0].metin() and h[1].metin():
                sonuc.setdefault(h[0].metin().rstrip(":"), h[1].metin())
    return sonuc
