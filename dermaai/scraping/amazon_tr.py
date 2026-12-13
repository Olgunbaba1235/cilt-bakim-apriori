"""Amazon Türkiye adaptörü (amazon.com.tr). Amazon ürün sayfalarında genelde JSON-LD yoktur; belirgin kimlikli öğeler okunur.

CANLI ERİŞİM KAPALIDIR: `robots.txt` `Scrapy` ajanını tümden yasaklar ve `/gp/offer-listing` yolunu kapatır; kullanım koşulları
otomatik veri çıkarmayı kısıtlar. Yazılı izin yok. Diğer satıcı teklifleri (offer-listing) bilerek ayrıştırılmaz."""
from __future__ import annotations

import re

from .adaptor import KaynakAdaptoru, tablo_ciftleri
from .model import gtin_gecerli, kucuk, tr_sayi


class AmazonTrAdaptoru(KaynakAdaptoru):
    kod, ad, taban_url = "amazon_tr", "Amazon Türkiye", "https://www.amazon.com.tr"
    urun_yolu = re.compile(r"/dp/(?P<id>[A-Z0-9]{10})(?:/|$)")

    def kategori_url(self, yol: str, sayfa: int = 1) -> str:
        return f"{self.taban_url}{yol}" + (f"&page={sayfa}" if sayfa > 1 and "?" in yol else (f"?page={sayfa}" if sayfa > 1 else ""))

    @staticmethod
    def _fiyat(kok, ana: bool) -> float | None:
        for p in kok.bul_hepsi(sinif="a-price"):
            eski = "a-text-price" in p.ozellik.get("class", "").split()
            if eski != ana and (o := p.bul(sinif="a-offscreen")):
                if (v := tr_sayi(o.metin())) is not None:
                    return v
        return None

    def dom_tamamla(self, kok, g):
        if g.ad is None and (o := kok.bul(id="productTitle")):
            g.ad = o.metin() or None
        if g.marka is None and (o := kok.bul(id="bylineInfo")):
            m = re.sub(r"^(Marka|Brand)\s*:\s*|\s*(Mağazasını ziyaret edin|Mağazası)$", "", o.metin(), flags=re.I).strip()
            g.marka = m or None
        if g.fiyat is None:
            g.fiyat, g.para_birimi = self._fiyat(kok, ana=True), "TRY"
        g.onceki_fiyat = self._fiyat(kok, ana=False) or g.onceki_fiyat
        if g.puan is None and (o := kok.bul(id="acrPopover")):
            g.puan = tr_sayi((o.ozellik.get("title") or o.metin()).split("üzerinden")[-1].split("yıldız")[0])
        if g.degerlendirme_sayisi is None and (o := kok.bul(id="acrCustomerReviewText")):
            n = tr_sayi(re.sub(r"[^\d.,]", "", o.metin()))
            g.degerlendirme_sayisi = int(n) if n is not None else None
        if g.stok_durumu is None and (o := kok.bul(id="availability")):
            t = kucuk(o.metin())
            g.stok_durumu = "tukendi" if re.search(r"stokta yok|mevcut değil|şu anda mevcut değil", t) else ("stokta" if "stokta" in t else None)
        if not g.kategori_yolu and (kap := kok.bul(id="wayfinding-breadcrumbs_feature_div")):
            g.kategori_yolu = self._yol([a.metin() for a in kap.bul_hepsi("a")], g.ad)
        if g.satici_adi is None and (o := kok.bul(id="sellerProfileTriggerId")):
            g.satici_adi = o.metin() or None
        for kosul in ({"id": "productDetails_techSpec_section_1"}, {"id": "productDetails_detailBullets_sections1"}, {"id": "detailBullets_feature_div"}):
            g.ozellikler.update({k: v for k, v in tablo_ciftleri(kok, kosul).items() if k not in g.ozellikler})
        if (o := kok.bul(id="important-information")):
            m = re.search(r"(?:İçindekiler|Ingredients)\s*:?\s*(.+)", o.metin(), re.I)
            if m:
                g.ozellikler.setdefault("İçindekiler", m.group(1).strip())
        if g.barkod is None:
            for k, v in g.ozellikler.items():
                if re.search(r"\b(ean|gtin|barkod)\b", kucuk(k)) and (b := gtin_gecerli(v)):
                    g.barkod = b
