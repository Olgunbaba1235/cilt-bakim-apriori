"""Trendyol adaptörü. Ürün sayfası: JSON-LD (Product, BreadcrumbList) + DOM (fiyat, satıcı teklifleri, özellikler, izinli yorum özeti).
Liste/kategori sayfası: gömülü PROPS JSON'u (`collectors.trendyol_public`) ya da ürün/kategori bağlantıları.

CANLI ERİŞİM KAPALIDIR: yazılı izin yok (BLOCKERS B-MI). `sst`, `q`, `pr` parametreleri robots.txt'de yasaktır, kullanılmaz."""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from ..categories import bolge_bul
from ..collectors import trendyol_public as ty
from .adaptor import ANA_SAYFA, KategoriAdayi, KaynakAdaptoru, ListeKarti, SayfaYapisiHatasi, tablo_ciftleri, yorum_ozeti_olustur
from .html import ayristir, json_ld, tur_mu
from .model import kucuk, tr_sayi

_KATEGORI_YOLU = re.compile(r"/(?P<slug>[a-z0-9-]+)-x-c(?P<id>\d+)(?:/|$)")


def _temiz_kategori_yolu(href: str | None) -> tuple[str, str] | None:
    if not href:
        return None
    yol = urlsplit(str(href)).path.rstrip("/")
    m = _KATEGORI_YOLU.search(yol)
    if not m:
        return None
    return f"/{m.group('slug')}-x-c{m.group('id')}", m.group("id")


class TrendyolAdaptoru(KaynakAdaptoru):
    kod, ad, taban_url = "trendyol", "Trendyol", "https://www.trendyol.com"
    urun_yolu = re.compile(r"-p-(?P<id>\d+)(?:/|$)")

    def kategori_url(self, yol: str, sayfa: int = 1) -> str:
        return f"{self.taban_url}{yol}" + (f"?pi={sayfa}" if sayfa > 1 else "")

    def kategorileri_kesfet(self, html: str) -> list[KategoriAdayi]:
        """Trendyol kategori/gezinme sayfasından kategori ve alt kategori yollarını keşfeder.
        Sorgu parametreleri (?sst=, ?q=, ?pr=) atılır; yinelenen yollar tekilleştirilir."""
        bulunan: dict[str, KategoriAdayi] = {}

        def ekle(href: str | None, ad: str | None, ust_yol: str | None = None):
            parca = _temiz_kategori_yolu(href)
            temiz_ad = re.sub(r"\s+", " ", str(ad or "")).strip()
            if not parca or not temiz_ad or kucuk(temiz_ad) in ANA_SAYFA:
                return
            yol, cid = parca
            grup = bolge_bul(int(cid), temiz_ad)
            if grup == "Diğer" and ust_yol and ust_yol in bulunan and bulunan[ust_yol].grup != "Diğer":
                grup = bulunan[ust_yol].grup
            mevcut = bulunan.get(yol)
            if mevcut is None:
                bulunan[yol] = KategoriAdayi(yol=yol, ad=temiz_ad, ust_yol=ust_yol, grup=grup, kategori_id=cid)
            elif mevcut.ust_yol is None and ust_yol:
                mevcut.ust_yol = ust_yol

        props = ty.props_ayikla(html)
        if isinstance(props, dict):
            veri = props.get("data") or {}
            ust = None
            for bc in veri.get("breadcrumb") or veri.get("breadcrumbs") or []:
                if isinstance(bc, dict):
                    ekle(bc.get("url") or bc.get("path"), bc.get("name") or bc.get("text"), ust)
                    p = _temiz_kategori_yolu(bc.get("url") or bc.get("path"))
                    if p:
                        ust = p[0]
            for kat in veri.get("categories") or []:
                if isinstance(kat, dict):
                    ekle(kat.get("url") or kat.get("urlPath"), kat.get("name") or kat.get("text"), ust)
            for agg in veri.get("aggregations") or []:
                if isinstance(agg, dict) and str(agg.get("type") or "").upper() in {"CATEGORY", "WEB_CATEGORY"}:
                    for v in agg.get("values") or []:
                        if isinstance(v, dict):
                            ekle(v.get("url") or v.get("beautifiedName"), v.get("text") or v.get("name"), ust)

        kok = ayristir(html)
        for ld in json_ld(kok):
            if tur_mu(ld, "BreadcrumbList"):
                ust = None
                ogeler = sorted((e for e in ld.get("itemListElement") or [] if isinstance(e, dict)), key=lambda e: e.get("position") or 0)
                for e in ogeler:
                    o = e.get("item", e) if isinstance(e.get("item"), dict) else e
                    href = o.get("@id") or o.get("url") if isinstance(o, dict) else None
                    ad = o.get("name") if isinstance(o, dict) else None
                    ekle(href, ad, ust)
                    p = _temiz_kategori_yolu(href)
                    if p:
                        ust = p[0]

        for a in kok.bul_hepsi("a", ozellik="href"):
            href = a.ozellik.get("href")
            ad = a.metin() or a.ozellik.get("title")
            ekle(href, ad)

        return list(bulunan.values())

    def liste_ayikla(self, html: str) -> list[ListeKarti]:
        try:
            urunler, _ = ty.sayfa_urunleri(html)
        except (ty.SayfaYapisiHatasi, ValueError):
            return super().liste_ayikla(html)
        kartlar = []
        for u in urunler:
            if u.get("cardType") == "ADS" or not u.get("id") or not u.get("url"):      # sponsorlu kartlar pazar verisi sayılmaz
                continue
            fiyat = (u.get("price") or {}).get("sellingPrice") if isinstance(u.get("price"), dict) else None
            kartlar.append(ListeKarti(str(u["id"]), self.mutlak(u["url"]), u.get("name"), tr_sayi(fiyat)))
        if not kartlar:
            raise SayfaYapisiHatasi("Trendyol liste sayfasında (sponsorsuz) ürün yok.")
        return kartlar

    def dom_tamamla(self, kok, g):
        if (o := kok.bul(sinif="prc-org")) and (v := tr_sayi(o.metin())):
            g.onceki_fiyat = v
        if g.fiyat is None and (o := kok.bul(sinif="prc-dsc")):
            g.fiyat, g.para_birimi = tr_sayi(o.metin()), "TRY"
        if g.satici_adi is None and (o := kok.bul(sinif="merchant-name")):
            g.satici_adi = o.metin() or None
        if (o := kok.bul(sinif="merchant-rating")) and (v := tr_sayi(o.metin())):
            g.satici_puani = v / 2 if v > 5 else v        # Trendyol satıcı puanı 10 üzerinden; 5'lik ölçeğe çevrilir
        g.ozellikler.update(tablo_ciftleri(kok, {"sinif": "product-attributes"}))
        if (o := kok.bul(sinif="stock-status")):
            g.stok_durumu = "tukendi" if re.search(r"tükendi|stokta yok", kucuk(o.metin())) else (g.stok_durumu or "stokta")
        if not g.kategori_yolu:
            for sinif in ("breadcrumb", "product-detail-breadcrumb"):
                if (kap := kok.bul(sinif=sinif)):
                    parcalar = [a.metin() for a in kap.bul_hepsi("a") if a.metin()]
                    if parcalar:
                        g.kategori_yolu = self._yol(parcalar, g.ad)
                        break
        if g.puan is None and (o := kok.bul(sinif="rating-score")):
            g.puan = tr_sayi(o.metin())
        if g.degerlendirme_sayisi is None and (o := kok.bul(sinif="total-review-count") or kok.bul(sinif="rnr-com-cnt")):
            if (n := tr_sayi(o.metin())) is not None:
                g.degerlendirme_sayisi = int(n)
        # Diğer satıcı teklifleri: aynı ürünün farklı satıcı teklifleri ayrıştırılır, ürün çoğaltılmaz.
        for sinif in ("other-merchant", "pr-mb-w", "other-seller-item"):
            for kart in kok.bul_hepsi(sinif=sinif):
                ad_d = kart.bul(sinif="merchant-name") or kart.bul(sinif="pr-mb-nm")
                fiyat_d = kart.bul(sinif="prc-dsc") or kart.bul(sinif="prc-box-dscntd")
                puan_d = kart.bul(sinif="merchant-rating") or kart.bul(sinif="sl-pn")
                stok_d = kart.bul(sinif="stock-status")
                f = tr_sayi(fiyat_d.metin()) if fiyat_d else None
                if f is None:
                    continue
                sp = tr_sayi(puan_d.metin()) if puan_d else None
                if sp is not None and sp > 5:
                    sp = round(sp / 2, 2)
                stokta = False if (stok_d and re.search(r"tükendi|stokta yok", kucuk(stok_d.metin()))) else True
                g.satici_teklifleri.append({"satici": ad_d.metin() if ad_d else None, "fiyat": f, "satici_puani": sp, "stokta": stokta})
        # İzinli yorum özeti (DOM fallback): ham yorum metni ve yazar adı SAKLANMAZ, yalnız toplu tema/duygu özeti tutulur.
        if g.yorum_ozeti is None:
            yorum_girdi = []
            for sinif in ("comment", "rnr-com-w"):
                for yk in kok.bul_hepsi(sinif=sinif):
                    metin_d = yk.bul(sinif="comment-text") or yk
                    metin = metin_d.metin()
                    if not metin:
                        continue
                    puan_d = yk.bul(sinif="comment-rating")
                    puan_v = tr_sayi(puan_d.metin()) if puan_d else tr_sayi(yk.ozellik.get("data-rating"))
                    yorum_girdi.append({"metin": metin, "puan": puan_v})
            if yorum_girdi:
                g.yorum_ozeti = yorum_ozeti_olustur(yorum_girdi)
