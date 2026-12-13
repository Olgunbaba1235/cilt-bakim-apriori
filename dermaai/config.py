"""Ortam değişkenlerinden okunan yapılandırma. Gizli anahtarlar yalnız ortamdan gelir."""
from __future__ import annotations

import os
import secrets
import warnings
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

PROJE_KOKU = Path(__file__).resolve().parent.parent


def _bool(ad: str, varsayilan: bool = False) -> bool:
    deger = os.getenv(ad)
    if deger is None:
        return varsayilan
    return deger.strip().lower() in {"1", "true", "evet", "yes", "on"}


@dataclass(frozen=True)
class Ayarlar:
    ortam: str = field(default_factory=lambda: os.getenv("DERMAAI_ENV", "development"))
    veritabani_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL", f"sqlite:///{PROJE_KOKU / 'dermaai.db'}"))
    gizli_anahtar: str = field(default_factory=lambda: os.getenv("SECRET_KEY", ""))
    token_suresi_dk: int = field(default_factory=lambda: int(os.getenv("ACCESS_TOKEN_MINUTES", "480")))
    sifreleme_anahtari: str = field(default_factory=lambda: os.getenv("FERNET_KEY", ""))

    # Kamu sayfası toplama: varsayılan KAPALI. Açıkça izin verilmedikçe hiçbir istek atılmaz.
    kamu_toplama_acik: bool = field(default_factory=lambda: _bool("TRENDYOL_PUBLIC_COLLECTION_ENABLED", False))
    kamu_sayfa_sayisi: int = field(default_factory=lambda: int(os.getenv("TRENDYOL_PUBLIC_PAGES", "3")))
    istek_bekleme_min: float = field(default_factory=lambda: float(os.getenv("TRENDYOL_DELAY_MIN", "3")))
    istek_bekleme_max: float = field(default_factory=lambda: float(os.getenv("TRENDYOL_DELAY_MAX", "6")))
    kullanici_ajani: str = field(default_factory=lambda: os.getenv(
        "TRENDYOL_USER_AGENT", "DermaAI-MarketResearch/0.3 (+iletisim icin DERMAAI_CONTACT_EMAIL)"))

    # Terfi kapıları: bu eşikleri geçmeyen tarama aktif veri setine alınmaz
    min_kapsama: float = field(default_factory=lambda: float(os.getenv("SCAN_MIN_COVERAGE", "0.8")))
    min_urun: int = field(default_factory=lambda: int(os.getenv("SCAN_MIN_PRODUCTS", "100")))
    max_eksik_fiyat_orani: float = field(default_factory=lambda: float(os.getenv("SCAN_MAX_MISSING_PRICE", "0.05")))
    dosya_aktarim_modu: str = field(default_factory=lambda: os.getenv("DERMAAI_FILE_IMPORT_MODE", "kapali"))

    ham_klasor: Path = field(default_factory=lambda: Path(os.getenv("RAW_DATA_DIR", PROJE_KOKU / "data" / "raw")))
    api_url: str = field(default_factory=lambda: os.getenv("DERMAAI_API_URL", ""))
    iletisim_eposta: str = field(default_factory=lambda: os.getenv("DERMAAI_CONTACT_EMAIL", ""))

    # İsteğe bağlı LLM (AI danışman metinleştirme). Anahtar yoksa kural tabanlı danışman çalışır.
    llm_api_anahtari: str = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))
    harici_llm_acik: bool = field(default_factory=lambda: _bool("DERMAAI_EXTERNAL_AI_ENABLED"))
    llm_model: str = field(default_factory=lambda: os.getenv("DERMAAI_LLM_MODEL", "claude-sonnet-5-5"))

    def jwt_anahtari(self) -> str:
        if self.gizli_anahtar:
            if self.ortam == "production" and len(self.gizli_anahtar) < 32:
                raise RuntimeError("SECRET_KEY production ortamında en az 32 karakter olmalı.")
            return self.gizli_anahtar
        if self.ortam == "production":
            raise RuntimeError("SECRET_KEY production ortamında zorunludur.")
        warnings.warn("SECRET_KEY tanımlı değil; geliştirme için geçici anahtar üretildi (yeniden başlatınca oturumlar düşer).")
        return _gecici_anahtar()


@lru_cache
def _gecici_anahtar() -> str:
    return secrets.token_urlsafe(48)


@lru_cache
def ayarlar() -> Ayarlar:
    return Ayarlar()
