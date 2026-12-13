"""Trendyol Partner (satıcı) API istemcisi: yalnız satıcının KENDİ yetkili verisi.

Kaynak: https://developers.trendyol.com (5 Aralık 2026'da okunan sürüm)
  * Sipariş paketleri (akış): GET {taban}/integration/order/sellers/{sellerId}/orders/stream
      → `lastModifiedStartDate` / `lastModifiedEndDate` (ms), pencere en fazla 14 gün, en fazla 3 ay geriye,
        `size` ≤ 200, `hasMore` / `nextCursor` ile sayfalanır; istekler arasında en az 5 sn önerilir.
  * Onaylı ürünler: GET {taban}/integration/product/sellers/{sellerId}/products/approved
      → `size` ≤ 100, page × size ≤ 10.000; sonrası `nextPageToken`.
Kimlik doğrulama: HTTP Basic (API Key : API Secret), satıcı panelinde Hesap Bilgilerim → Entegrasyon
Bilgileri altında bulunur. `User-Agent: "<sellerId> - SelfIntegration"` başlığı zorunludur.

Hız sınırlarına uyulur: 429/5xx yanıtlarında `Retry-After` kadar beklenip sınırlı sayıda tekrar denenir;
401/403 tekrar denenmez.

Bu modül veritabanı bilmez. Kimlik bilgileri çağırana aittir ve hiçbir yere yazılmaz.
Not: Bu istemci gerçek bir satıcı hesabıyla TEST EDİLMEMİŞTİR. Dokümandaki şema ile örnek yanıtlar bazı alan
adlarında ayrıştığından iki biçim de okunur.
"""
from __future__ import annotations

import datetime as dt
import math
import os
import time
from dataclasses import dataclass
from email.utils import parsedate_to_datetime

import requests

PROD_TABAN = "https://apigw.trendyol.com"
STAGE_TABAN = "https://stageapigw.trendyol.com"
PENCERE_GUN = 14
GECMIS_GUN = 90
SIPARIS_SAYFA_MAX = 200
URUN_SAYFA_MAX = 100
URUN_SAYFALAMA_TAVANI = 10_000
TEKRAR_KODLARI = {429, 500, 502, 503, 504}
SETTLEMENT_TIPLERI = ("Sale", "Return", "Discount", "Coupon", "DeliveryFee")   # salt okunur hakediş türleri (mutabakat için gerekenler)
FINANS_ARALIK = 0.7                  # dokümandaki sınır 100 istek/dk
FINANS_SAYFA_TAVANI = 200


class SaticiApiHatasi(Exception):
    pass


def taban_adresi() -> str:
    """TRENDYOL_SELLER_API_ENV=prod|stage. Serbest adres kabul edilmez: anahtarlar yalnız Trendyol'a gider."""
    return STAGE_TABAN if os.getenv("TRENDYOL_SELLER_API_ENV", "prod").strip().lower() == "stage" else PROD_TABAN


def satici_id_dogrula(satici_id: str) -> str:
    """Satıcı ID adres yoluna yazılır; yalnız rakam kabul edilir."""
    s = (satici_id or "").strip()
    if not (s.isascii() and s.isdigit() and len(s) <= 20):
        raise ValueError("Satıcı ID yalnız rakamlardan oluşmalı.")
    return s


@dataclass(frozen=True)
class SaticiKimligi:
    satici_id: str
    api_anahtari: str
    api_sirri: str

    def __repr__(self) -> str:  # gizli bilgiyi loglara sızdırma
        return f"SaticiKimligi(satici_id={self.satici_id!r}, api_anahtari='***', api_sirri='***')"


def zaman_pencereleri(baslangic: dt.datetime, bitis: dt.datetime, gun: int = PENCERE_GUN):
    """[baslangic, bitis] aralığını en fazla `gun` günlük ardışık parçalara böler (eskiden yeniye)."""
    while baslangic < bitis:
        son = min(baslangic + dt.timedelta(days=gun), bitis)
        yield baslangic, son
        baslangic = son


class TrendyolSaticiIstemcisi:
    def __init__(self, kimlik: SaticiKimligi, oturum, taban: str | None = None, siparis_araligi: float = 5.0,
                 urun_araligi: float = 0.2, tekrar: int = 3, uyku=time.sleep):
        self.k = kimlik
        self.oturum = oturum
        self.taban = taban or taban_adresi()
        self.siparis_araligi, self.urun_araligi = siparis_araligi, urun_araligi
        self.tekrar = tekrar
        self.uyku = uyku
        self._son: dict[str, float] = {}

    def _get(self, yol: str, params: dict, aralik: float) -> dict:
        deneme = 0
        while True:
            son = self._son.get(yol)
            if son is not None:
                bekle = aralik - (time.monotonic() - son)
                if bekle > 0:
                    self.uyku(bekle)
            self._son[yol] = time.monotonic()
            try:
                yanit = self.oturum.get(
                    f"{self.taban}{yol}", params=params, timeout=30, allow_redirects=False,
                    auth=(self.k.api_anahtari, self.k.api_sirri),
                    headers={"User-Agent": f"{self.k.satici_id} - SelfIntegration", "Accept": "application/json"},
                )
            except (requests.Timeout, requests.ConnectionError):
                if deneme >= self.tekrar:
                    raise SaticiApiHatasi("Trendyol API bağlantısı veya zaman aşımı sınırı aşıldı.") from None
                deneme += 1
                self.uyku(2.0 ** min(deneme, 5))
                continue
            kod = yanit.status_code
            if kod == 200:
                try:
                    govde = yanit.json()
                    if not isinstance(govde, dict):
                        raise ValueError("Geçersiz yanıt biçimi")
                    return govde
                except ValueError as e:
                    raise SaticiApiHatasi("API geçerli JSON döndürmedi.") from e
            if kod == 401:
                raise SaticiApiHatasi("Kimlik doğrulama başarısız (401). API anahtarı ve sırrını kontrol edin.")
            if kod == 403:
                raise SaticiApiHatasi("Erişim reddedildi (403). Satıcı ID, API yetkisi ya da IP kısıtını kontrol edin.")
            if kod in TEKRAR_KODLARI and deneme < self.tekrar:
                deneme += 1
                sonra = _tekrar_bekleme((getattr(yanit, "headers", None) or {}).get("Retry-After"), deneme)
                if sonra > 60:
                    raise SaticiApiHatasi("Sağlayıcı daha uzun bir bekleme istiyor. Daha sonra tekrar deneyin.")
                self.uyku(max(sonra, 1.0))
                continue
            if kod == 429:
                raise SaticiApiHatasi("İstek sınırı aşıldı (429). Daha sonra tekrar deneyin.")
            raise SaticiApiHatasi(f"Trendyol API HTTP {kod} döndürdü.")

    def baglanti_testi(self) -> None:
        """Tek kayıtlık ürün isteğiyle kimlik bilgisini doğrular; hata varsa SaticiApiHatasi."""
        self._get(f"/integration/product/sellers/{self.k.satici_id}/products/approved", {"page": 0, "size": 1},
                  self.urun_araligi)

    def magaza_durumu(self) -> dict:
        """SALT OKUNUR: mağazadaki ürün sayıları (onaylı / onay bekleyen / reddedilen). Yalnız `totalElements` okunur; ürün içeriği alınmaz.
        Onaysız ürünler satış verisi değildir ve analizlere girmez; yalnızca 'veri yok' durumunu açıklamak için sayılır."""
        taban = f"/integration/product/sellers/{self.k.satici_id}/products"
        def say(yol, ek=None):
            v = self._get(f"{taban}/{yol}", {"page": 0, "size": 1, **(ek or {})}, self.urun_araligi).get("totalElements")
            return int(v) if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None
        return {"onayli": say("approved"), "onay_bekleyen": say("unapproved", {"status": "pendingApproval"}), "reddedilen": say("unapproved", {"status": "rejected"})}

    def siparis_satirlari(self, baslangic: dt.datetime, bitis: dt.datetime, sayfa_boyu: int = SIPARIS_SAYFA_MAX):
        """Son değişiklik tarihi aralıktaki sipariş paketlerini 14 günlük pencerelerle çeker, satır satır döner."""
        baslangic = max(baslangic, bitis - dt.timedelta(days=GECMIS_GUN))
        yol = f"/integration/order/sellers/{self.k.satici_id}/orders/stream"
        for bas, son in zaman_pencereleri(baslangic, bitis):
            params = {"lastModifiedStartDate": int(bas.timestamp() * 1000),
                      "lastModifiedEndDate": int(son.timestamp() * 1000),
                      "size": min(sayfa_boyu, SIPARIS_SAYFA_MAX)}
            gorulen: set[str] = set()
            while True:
                govde = self._get(yol, params, self.siparis_araligi)
                for paket in govde.get("content") or []:
                    yield from paket_satirlari(paket)
                if not govde.get("hasMore"):
                    break
                imlec = govde.get("nextCursor")
                if not imlec or imlec in gorulen:
                    raise SaticiApiHatasi("Sipariş akışı ilerlemiyor (nextCursor eksik ya da tekrar ediyor).")
                gorulen.add(imlec)
                params = {**params, "nextCursor": imlec}

    def finans_kayitlari(self, baslangic: dt.datetime, bitis: dt.datetime, tipler: tuple[str, ...] = SETTLEMENT_TIPLERI, sayfa_boyu: int = 500):
        """SALT OKUNUR: Cari hesap ekstresi `settlements` kayıtları (hakediş). Tarih aralığı en çok 15 gün olduğundan 14 günlük pencerelerle,
        sayfa sayfa çekilir. Yanıt biçimi (`content`/`totalPages`) 11 Aralık 2026 dokümanından okunmuştur ve gerçek hesapla DOĞRULANMADI.
        Not: dokümanın parametre tablosu `supplierId` da listeler, örnek URL'ler yalnız `sellers/{id}` kullanır; ilk gerçek denemede teyit edin."""
        yol = f"/integration/finance/che/sellers/{self.k.satici_id}/settlements"
        for bas, son in zaman_pencereleri(baslangic, bitis):
            sayfa = 0
            while sayfa < FINANS_SAYFA_TAVANI:
                govde = self._get(yol, {"startDate": int(bas.timestamp() * 1000), "endDate": int(son.timestamp() * 1000),
                                        "transactionTypes": ",".join(tipler), "page": sayfa, "size": sayfa_boyu}, FINANS_ARALIK)
                icerik = govde.get("content")
                if not isinstance(icerik, list):
                    raise SaticiApiHatasi("Hakediş yanıtında kayıt listesi (content) bulunamadı; şema doğrulanmalı.")
                yield from (k for k in icerik if isinstance(k, dict))
                sayfa += 1
                toplam = govde.get("totalPages")
                if len(icerik) < sayfa_boyu or (isinstance(toplam, int) and sayfa >= toplam):
                    break
            else:
                raise SaticiApiHatasi("Hakediş sayfa sınırı aşıldı; tarih aralığını daraltın.")

    def iade_talepleri(self, baslangic: dt.datetime, bitis: dt.datetime, sayfa_boyu: int = 200):
        """SALT OKUNUR: iade talepleri (getClaims, 11 Aralık 2026 dokümanı; gerçek hesapla DOĞRULANMADI). startDate/endDate son değişiklik tarihine göre
        süzer (epoch ms varsayımı dokümanda açık değil). KİŞİSEL VERİ DÖNMEZ: müşteri adı/soyadı, adres ve serbest notlar hiç okunmaz."""
        yol = f"/integration/order/sellers/{self.k.satici_id}/claims"
        for bas, son in zaman_pencereleri(baslangic, bitis):
            sayfa = 0
            while sayfa < FINANS_SAYFA_TAVANI:
                govde = self._get(yol, {"startDate": int(bas.timestamp() * 1000), "endDate": int(son.timestamp() * 1000), "page": sayfa,
                                        "size": min(sayfa_boyu, 200)}, FINANS_ARALIK)
                icerik = govde.get("content") if "content" in govde else "yok"
                if icerik is None:                       # gerçek hesapta kayıt yokken `content: null` döner (11 Aralık 2026 gözlemi)
                    icerik = []
                if not isinstance(icerik, list):
                    raise SaticiApiHatasi("İade yanıtında kayıt listesi (content) bulunamadı; şema doğrulanmalı.")
                for talep in icerik:
                    yield from iade_satirlari(talep)
                sayfa += 1
                toplam = govde.get("totalPages")
                if not icerik or (isinstance(toplam, int) and sayfa >= toplam):
                    break
            else:
                raise SaticiApiHatasi("İade sayfa sınırı aşıldı; tarih aralığını daraltın.")

    def urunler(self, sayfa_boyu: int = URUN_SAYFA_MAX):
        """Onaylı ürünlerin varyant satırlarını döner."""
        yol = f"/integration/product/sellers/{self.k.satici_id}/products/approved"
        boy = min(sayfa_boyu, URUN_SAYFA_MAX)
        sayfa, imlec, gorulen = 0, None, set()
        while True:
            params = {"size": boy, **({"nextPageToken": imlec} if imlec else {"page": sayfa})}
            govde = self._get(yol, params, self.urun_araligi)
            icerik = govde.get("content") or []
            for urun in icerik:
                yield from urun_satirlari(urun)
            if not icerik:
                break
            sayfa += 1
            if imlec is None and (sayfa + 1) * boy <= URUN_SAYFALAMA_TAVANI:
                if sayfa >= int(govde.get("totalPages") or 0):
                    break
                continue
            imlec = govde.get("nextPageToken")
            if imlec and imlec in gorulen:
                raise SaticiApiHatasi("Ürün akışı ilerlemiyor (tekrarlanan nextPageToken).")
            if not imlec:
                if sayfa < int(govde.get("totalPages") or 0):
                    raise SaticiApiHatasi("Ürün sayfalaması tamamlanmadı (nextPageToken eksik).")
                break
            gorulen.add(imlec)


def _tekrar_bekleme(deger: str | None, deneme: int) -> float:
    try:
        saniye = float(deger)
    except (ValueError, TypeError):
        try:
            zaman = parsedate_to_datetime(deger)
            saniye = (zaman - dt.datetime.now(dt.timezone.utc)).total_seconds()
        except (ValueError, TypeError, OverflowError):
            saniye = 10.0 * deneme
    return saniye if math.isfinite(saniye) else 10.0 * deneme


def _ilk(d: dict, *adlar):
    for a in adlar:
        if d.get(a) is not None:
            return d[a]
    return None


def paket_satirlari(paket: dict):
    """Bir sipariş paketini düz satırlara çevirir (eksik alanlar None kalır).

    `birim_fiyat` net birim fiyattır; `satir_tutari` = net birim fiyat × adet. (`amount` / `lineGrossAmount`
    indirimsiz BİRİM tutardır, satır toplamı olarak kullanılmaz.) Aynı pakette aynı barkod birden çok satırda
    gelirse tek satırda toplanır.
    """
    tarih = paket.get("orderDate")
    tarih = dt.datetime.fromtimestamp(tarih / 1000, tz=dt.timezone.utc) if isinstance(tarih, (int, float)) else None
    paket_id = _ilk(paket, "shipmentPackageId", "id")
    satirlar: dict = {}
    for sira, s in enumerate(paket.get("lines") or []):
        birim, adet = _ilk(s, "lineUnitPrice", "price"), s.get("quantity")
        tutar = round(birim * adet, 2) if birim is not None and adet is not None else None
        indirim = _ilk(s, "lineTotalDiscount", "discount")
        barkod = s.get("barcode")
        anahtar = barkod if barkod is not None else ("_barkodsuz", sira)
        if anahtar in satirlar:
            m = satirlar[anahtar]
            for alan, yeni in (("adet", adet), ("satir_tutari", tutar), ("indirim", indirim)):
                m[alan] = m[alan] + yeni if m[alan] is not None and yeni is not None else None
            if m["adet"] and m["satir_tutari"] is not None:
                m["birim_fiyat"] = round(m["satir_tutari"] / m["adet"], 2)
            continue
        satirlar[anahtar] = {
            "siparis_no": str(paket.get("orderNumber")),
            "paket_id": paket_id,
            "siparis_tarihi": tarih,
            "durum": _ilk(paket, "status", "shipmentPackageStatus"),
            "urun_icerik_id": _ilk(s, "contentId", "productContentId"),
            "barkod": barkod,
            "urun_adi": s.get("productName"),
            "adet": adet,
            "birim_fiyat": birim,
            "satir_tutari": tutar,
            "indirim": indirim,
        }
    yield from satirlar.values()


def urun_satirlari(urun: dict):
    """Onaylı ürün içeriğini varyant (barkod) satırlarına çevirir."""
    for v in urun.get("variants") or []:
        if not v.get("barcode"):
            continue
        fiyat = v.get("price") or {}
        yield {
            "barkod": str(v["barcode"]),
            "urun_icerik_id": urun.get("contentId"),
            "stok_kodu": v.get("stockCode"),
            "urun_adi": urun.get("title"),
            "marka": (urun.get("brand") or {}).get("name"),
            "kategori": (urun.get("category") or {}).get("name"),
            "satis_fiyati": fiyat.get("salePrice"),
            "liste_fiyati": fiyat.get("listPrice"),
            "satista": v.get("onSale"),
        }


def hakedis_satirlari(kayitlar) -> tuple[list[dict], dict]:
    """Settlements kayıtlarını mutabakat motorunun biçimine (siparis_no, tur, tutar) çevirir. TEMSİL EDİLEMEYENLER sessizce atılmaz: `atlanan` sayar.

    Eşleme (doküman örneğine göre; gerçek hakedişle DOĞRULANMADI): Sale → hakedis (credit) + komisyon (|commissionAmount|);
    Return → iade (|debt|); Discount/Coupon (satıcı finanse) → kampanya; DeliveryFee → kargo. Return'ün komisyon iadesi ve *Cancel türleri
    mutabakat şemasında işaret taşıyamadığından atlanır ve raporlanır; KDV bilgisi settlements yanıtında yoktur (komisyon tabanı doğrulanamaz)."""
    def tutar(k, *alanlar):
        for a in alanlar:
            v = k.get(a)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and v != 0:
                return abs(float(v))
        return None
    cikti, atlanan = [], {}
    for k in kayitlar:
        tur, no = str(k.get("transactionType") or ""), k.get("orderNumber")
        if not no:
            atlanan["siparis_no_yok"] = atlanan.get("siparis_no_yok", 0) + 1
            continue
        no = str(no)
        if tur == "Sale":
            if (v := tutar(k, "credit")) is not None:
                cikti.append({"siparis_no": no, "tur": "hakedis", "tutar": v})
            if (c := tutar(k, "commissionAmount")) is not None:
                cikti.append({"siparis_no": no, "tur": "komisyon", "tutar": c})
        elif tur == "Return":
            if (v := tutar(k, "debt", "credit")) is not None:
                cikti.append({"siparis_no": no, "tur": "iade", "tutar": v})
            atlanan["iade_komisyon_iadesi"] = atlanan.get("iade_komisyon_iadesi", 0) + (1 if tutar(k, "commissionAmount") else 0)
        elif tur in ("Discount", "Coupon"):
            if (v := tutar(k, "debt", "credit")) is not None:
                cikti.append({"siparis_no": no, "tur": "kampanya", "tutar": v})
        elif tur == "DeliveryFee":
            if (v := tutar(k, "debt", "credit")) is not None:
                cikti.append({"siparis_no": no, "tur": "kargo", "tutar": v})
        else:
            atlanan[tur or "tur_yok"] = atlanan.get(tur or "tur_yok", 0) + 1
    return cikti, {k: v for k, v in atlanan.items() if v}


def iade_satirlari(talep) -> list[dict]:
    """Bir iade paketini düz satırlara çevirir. YALNIZ izinli alanlar alınır (kimlik, sipariş no, tarih, barkod, satır fiyatı, durum, neden adı);
    müşteri adı/adresi/notları okunmaz. İade TUTARI dokümanda yoktur: `satir_fiyati` sipariş satırı fiyatıdır, iade tutarı sayılmaz."""
    if not isinstance(talep, dict):
        return []
    def sayi(v):
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None
    cikti = []
    for kalem in talep.get("items") or []:
        ol = kalem.get("orderLine") if isinstance(kalem, dict) else None
        if not isinstance(ol, dict):
            continue
        for ci in kalem.get("claimItems") or []:
            if not isinstance(ci, dict):
                continue
            durum = ci.get("claimItemStatus") if isinstance(ci.get("claimItemStatus"), dict) else {}
            neden = ci.get("trendyolClaimItemReason") if isinstance(ci.get("trendyolClaimItemReason"), dict) else {}
            ms = talep.get("claimDate")
            cikti.append({"talep_id": str(talep.get("claimId") or talep.get("id") or ""), "siparis_no": str(talep.get("orderNumber") or ""),
                          "talep_tarihi": dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc) if isinstance(ms, (int, float)) and ms > 0 else None,
                          "barkod": str(ol.get("barcode") or "") or None, "satir_fiyati": sayi(ol.get("price")), "durum": str(durum.get("name") or "") or None,
                          "neden": str(neden.get("name") or "") or None, "cozuldu": ci.get("resolved") if isinstance(ci.get("resolved"), bool) else None})
    return cikti
