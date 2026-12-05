"""Trendyol Partner (satıcı) API istemcisi: yalnız satıcının KENDİ yetkili verisi.

Kaynak: https://developers.trendyol.com
  * Sipariş paketleri (akış): GET {taban}/integration/order/sellers/{sellerId}/orders/stream
      → `hasMore` / `nextCursor` ile sayfalanır.
  * Sipariş paketleri (klasik): GET {taban}/integration/order/sellers/{sellerId}/orders
      → en fazla 3 ay geriye; dakikada 1000 istek sınırı.
  * Ürünler: GET {taban}/integration/product/sellers/{sellerId}/products
Kimlik doğrulama: HTTP Basic (API Key : API Secret), satıcı panelinde Hesap Bilgilerim → Entegrasyon
Bilgileri altında bulunur. Trendyol entegrasyonlarında `User-Agent: "<sellerId> - SelfIntegration"`
başlığı beklenir.

Bu modül veritabanı bilmez. Kimlik bilgileri çağırana aittir ve hiçbir yere yazılmaz.
Not: Bu istemci gerçek bir satıcı hesabıyla TEST EDİLMEMİŞTİR; alan adları dokümantasyona göre
savunmacı biçimde okunur.
"""
from __future__ import annotations

import datetime as dt
import time
from dataclasses import dataclass

PROD_TABAN = "https://apigw.trendyol.com"
STAGE_TABAN = "https://stageapigw.trendyol.com"


class SaticiApiHatasi(Exception):
    pass


@dataclass(frozen=True)
class SaticiKimligi:
    satici_id: str
    api_anahtari: str
    api_sirri: str

    def __repr__(self) -> str:  # gizli bilgiyi loglara sızdırma
        return f"SaticiKimligi(satici_id={self.satici_id!r}, api_anahtari='***', api_sirri='***')"


class TrendyolSaticiIstemcisi:
    def __init__(self, kimlik: SaticiKimligi, oturum, taban: str = PROD_TABAN, dakikada_max: int = 600):
        self.k = kimlik
        self.oturum = oturum
        self.taban = taban
        self._aralik = 60.0 / dakikada_max
        self._son = 0.0

    def _get(self, yol: str, params: dict) -> dict:
        bekle = self._aralik - (time.monotonic() - self._son)
        if bekle > 0:
            time.sleep(bekle)
        self._son = time.monotonic()
        yanit = self.oturum.get(
            f"{self.taban}{yol}", params=params, timeout=30,
            auth=(self.k.api_anahtari, self.k.api_sirri),
            headers={"User-Agent": f"{self.k.satici_id} - SelfIntegration", "Accept": "application/json"},
        )
        if yanit.status_code == 401:
            raise SaticiApiHatasi("Kimlik doğrulama başarısız (401). API anahtarı ve sırrını kontrol edin.")
        if yanit.status_code == 429:
            raise SaticiApiHatasi("İstek sınırı aşıldı (429). Daha sonra tekrar deneyin.")
        if yanit.status_code != 200:
            raise SaticiApiHatasi(f"HTTP {yanit.status_code}: {yanit.text[:200]}")
        return yanit.json()

    def siparis_satirlari(self, baslangic: dt.datetime, bitis: dt.datetime, sayfa_boyu: int = 50):
        """Sipariş paketlerini akış servisiyle çeker ve satır satır döner."""
        yol = f"/integration/order/sellers/{self.k.satici_id}/orders/stream"
        params = {"startDate": int(baslangic.timestamp() * 1000), "endDate": int(bitis.timestamp() * 1000),
                  "size": sayfa_boyu}
        while True:
            govde = self._get(yol, params)
            for paket in govde.get("content", []):
                yield from paket_satirlari(paket)
            if not govde.get("hasMore"):
                break
            params = {**params, "nextCursor": govde.get("nextCursor")}

    def urunler(self, sayfa_boyu: int = 100):
        yol = f"/integration/product/sellers/{self.k.satici_id}/products"
        sayfa = 0
        while True:
            govde = self._get(yol, {"page": sayfa, "size": sayfa_boyu})
            icerik = govde.get("content", [])
            yield from icerik
            sayfa += 1
            if not icerik or sayfa >= int(govde.get("totalPages") or 0):
                break


def paket_satirlari(paket: dict):
    """Bir sipariş paketini düz satırlara çevirir (eksik alanlar None kalır)."""
    tarih = paket.get("orderDate")
    tarih = dt.datetime.fromtimestamp(tarih / 1000, tz=dt.timezone.utc) if isinstance(tarih, (int, float)) else None
    for s in paket.get("lines") or []:
        yield {
            "siparis_no": str(paket.get("orderNumber")),
            "paket_id": paket.get("id") or paket.get("shipmentPackageId"),
            "siparis_tarihi": tarih,
            "durum": paket.get("status") or paket.get("shipmentPackageStatus"),
            "urun_icerik_id": s.get("productContentId") or s.get("contentId"),
            "barkod": s.get("barcode"),
            "urun_adi": s.get("productName"),
            "adet": s.get("quantity"),
            "birim_fiyat": s.get("price"),
            "satir_tutari": s.get("amount") if s.get("amount") is not None else s.get("lineGrossAmount"),
            "indirim": s.get("discount"),
        }
