"""Hepsiburada adaptörü. Ürün sayfası: JSON-LD (Product, BreadcrumbList) + `data-test-id` alanları.

CANLI ERİŞİM KAPALIDIR: hepsiburada.com/robots.txt bu oturumda bot doğrulama sayfasıyla (HTTP 403, "Güvenlik") döndü; robots
kuralları okunamadığı için erişim izni doğrulanamaz (fail-closed). Doğrulama sayfası aşılmaya çalışılmaz."""
from __future__ import annotations

import re

from .adaptor import KaynakAdaptoru, tablo_ciftleri
from .model import kucuk, tr_sayi


class HepsiburadaAdaptoru(KaynakAdaptoru):
    kod, ad, taban_url = "hepsiburada", "Hepsiburada", "https://www.hepsiburada.com"
    urun_yolu = re.compile(r"-p(?:m)?-(?P<id>[A-Za-z0-9]{6,})/?$")

    def kategori_url(self, yol: str, sayfa: int = 1) -> str:
        return f"{self.taban_url}{yol}" + (f"?sayfa={sayfa}" if sayfa > 1 else "")

    @staticmethod
    def _tid(kok, deger):
        return kok.bul(ozellik="data-test-id", deger=deger)

    def dom_tamamla(self, kok, g):
        if g.fiyat is None and (o := self._tid(kok, "price-current-price")):
            g.fiyat, g.para_birimi = tr_sayi(o.metin()), "TRY"
        if (o := self._tid(kok, "old-price")) and (v := tr_sayi(o.metin())):
            g.onceki_fiyat = v
        if g.satici_adi is None and (o := self._tid(kok, "merchant-name")):
            g.satici_adi = o.metin() or None
        if (o := self._tid(kok, "merchant-rating")) and (v := tr_sayi(o.metin())):
            g.satici_puani = v / 2 if v > 5 else v
        if g.marka is None and (o := self._tid(kok, "brand")):
            g.marka = o.metin() or None
        if (o := self._tid(kok, "stock-status")):
            g.stok_durumu = "tukendi" if re.search(r"tükendi|stokta yok", kucuk(o.metin())) else "stokta"
        g.ozellikler.update(tablo_ciftleri(kok, {"ozellik": "data-test-id", "deger": "product-properties"}))
