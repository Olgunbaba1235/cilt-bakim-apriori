"""İzinli veri kaynakları: her sağlayıcı bağımsızdır ve yalnız VERİ TOPLAMA katmanını temsil eder.

Akış: sağlayıcı (providers/collectors) → processing → services.ingestion (db) → analytics/ml → viz/ui.
Sağlayıcılar analiz ya da arayüz bilmez. Her biri durumunu (hazır mı, ne eksik) açıkça bildirir;
eksik yetki ya da anahtar varsa veri üretmez, uydurma/sentetik veriyle boşluk doldurulmaz.

Yeni kaynak eklemek: `Saglayici` alt sınıfı yazıp `SAGLAYICILAR` listesine ekleyin.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Ayarlar, ayarlar
from ..db.models import SaticiBaglantisi, Tarama
from . import licensed_file, market_data


@dataclass
class SaglayiciDurumu:
    kod: str
    ad: str
    kapsam: str                 # organizasyon (yalnız sahibi görür) | platform (ortak pazar verisi)
    veri_turu: str              # gercek | demo
    hazir: bool
    eksikler: list[str] = field(default_factory=list)
    son_veri: str | None = None
    aciklama: str = ""


class Saglayici:
    kod = ad = aciklama = ""
    kapsam = "platform"
    veri_turu = "gercek"

    def eksikler(self, s: Session, organizasyon_id: int | None, cfg: Ayarlar) -> list[str]:
        return []

    def son_veri(self, s: Session, organizasyon_id: int | None):
        return s.scalar(select(Tarama.baslangic).where(Tarama.kaynak == self.kod, Tarama.terfi.is_(True))
                        .order_by(Tarama.baslangic.desc()).limit(1))

    def durum(self, s: Session, organizasyon_id: int | None = None, cfg: Ayarlar | None = None) -> SaglayiciDurumu:
        eksik = self.eksikler(s, organizasyon_id, cfg or ayarlar())
        son = self.son_veri(s, organizasyon_id)
        return SaglayiciDurumu(self.kod, self.ad, self.kapsam, self.veri_turu, not eksik, eksik,
                               son.isoformat() if son else None, self.aciklama)


class TrendyolSaticiSaglayici(Saglayici):
    kod, ad, kapsam = "trendyol_seller_api", "Trendyol Satıcı API", "organizasyon"
    aciklama = "Satıcının kendi siparişleri ve onaylı ürün fiyatları (resmi Partner API)."

    def eksikler(self, s, organizasyon_id, cfg):
        e = []
        if not cfg.sifreleme_anahtari:
            e.append("Sunucuda FERNET_KEY tanımlı değil; API anahtarı şifrelenemez.")
        if s.scalar(select(SaticiBaglantisi.id).where(SaticiBaglantisi.organizasyon_id == organizasyon_id)) is None:
            e.append("API anahtarı yok: Satıcı ID, API Key ve API Secret girilmemiş.")
        return e

    def son_veri(self, s, organizasyon_id):
        return s.scalar(select(SaticiBaglantisi.son_senkron).where(SaticiBaglantisi.organizasyon_id == organizasyon_id))


class LisansliDosyaSaglayici(Saglayici):
    kod, ad = licensed_file.KAYNAK, "Lisanslı pazar verisi (CSV / XLSX)"
    aciklama = "Kullanım hakkı olan bir tedarikçiden alınan dosya; kaynak ve lisans referansı kaydedilir."

    def ayikla(self, govde: bytes, ad: str, kaynak: str, lisans: str, veri_tarihi: str):
        return licensed_file.oku_icerik(govde, ad, kaynak, lisans, veri_tarihi)

    def eksikler(self, s, organizasyon_id, cfg):
        return [] if self.son_veri(s, organizasyon_id) else [
            "Henüz dosya aktarılmadı (platform yöneticisi: python -m dermaai.cli import-file)."]


class TrendyolKamuSaglayici(Saglayici):
    kod, ad = "trendyol_public", "Trendyol kamu kategori sayfaları"
    aciklama = "Varsayılan kapalı. Yazılı izin / koşul incelemesi olmadan açılmamalı; robots.txt her taramada denetlenir."

    def eksikler(self, s, organizasyon_id, cfg):
        return [] if cfg.kamu_toplama_acik else ["Kapalı (TRENDYOL_PUBLIC_COLLECTION_ENABLED=false); izin doğrulanmadı."]


class DemoSaglayici(Saglayici):
    kod, ad, veri_turu = "legacy_browser_import", "Demo veri (karantina)", "demo"
    aciklama = "Eski, robots uyumsuz tarama. Ticari veri değildir; yalnız Demo modunda görünür."

    def eksikler(self, s, organizasyon_id, cfg):
        return [] if self.son_veri(s, organizasyon_id) else ["Yüklenmemiş (python -m dermaai.cli import-legacy)."]


SAGLAYICILAR: list[Saglayici] = [TrendyolSaticiSaglayici(), LisansliDosyaSaglayici(), TrendyolKamuSaglayici(),
                                 DemoSaglayici()]


def _pazar_api_durumlari() -> list[SaglayiciDurumu]:
    """Ücretli pazar API'leri (Roketfy, MaviAPI): yetki, bütçe ve şema doğrulanmadıkça HAZIR DEĞİL gösterilir."""
    import os
    ayar = {}
    for kod in ("roketfy", "maviapi"):
        ayar[f"{kod}_anahtar"] = os.getenv(f"{kod.upper()}_API_KEY")
        ayar[f"{kod}_etkin"] = os.getenv(f"{kod.upper()}_ENABLED", "").lower() in {"1", "true", "evet"}
        ayar[f"{kod}_sema"] = os.getenv(f"{kod.upper()}_SCHEMA_VERIFIED", "").lower() in {"1", "true", "evet"}
        ayar[f"{kod}_haklar"] = os.getenv(f"{kod.upper()}_RIGHTS_VERIFIED", "").lower() in {"1", "true", "evet"}
        for ad, env in (("gunluk", "DAILY_CREDITS"), ("aylik", "MONTHLY_CREDITS")):
            ayar[f"{kod}_{ad}"] = int(os.getenv(f"{kod.upper()}_{env}", "0") or 0) if os.getenv(f"{kod.upper()}_{env}", "0").isdigit() else 0
    return [SaglayiciDurumu(d["kod"], d["ad"], "platform", "gercek", d["hazir"], d["eksikler"], None,
                            "Ücretli üçüncü taraf pazar verisi. Kredi sınırı ve yazılı hak doğrulaması olmadan çağrı yapılmaz.")
            for d in market_data.saglayici_durumlari(ayar)]


def durumlar(s: Session, organizasyon_id: int | None = None, cfg: Ayarlar | None = None) -> list[SaglayiciDurumu]:
    return [p.durum(s, organizasyon_id, cfg) for p in SAGLAYICILAR] + _pazar_api_durumlari()
