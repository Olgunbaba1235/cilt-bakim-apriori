"""Ortak test fikstürleri.

Gerçek veri: data/legacy altındaki 4 Aralık 2026 Trendyol taraması (salt okunur kullanılır).
Küçük el yapımı tablolar yalnız birim testlerde davranış doğrulamak içindir; ürüne veri olarak girmez.
"""
from __future__ import annotations

import json
import os
import secrets
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parent.parent
ESKI = KOK / "data" / "legacy" / "2026-12-04T20-10_trendyol_sst_bestseller.jsonl"
FIKSTUR = Path(__file__).parent / "fixtures"

# Canlı toplama için yönetişim beyanları (yalnız TEST): güncel koşul onayı ve sentetik iznin kapsadığı alanlar.
YONETISIM = {"DERMAAI_KAYNAK_TRENDYOL_WEB_SURUM": "2026-12-13",
             "DERMAAI_KAYNAK_TRENDYOL_WEB_ALANLAR": "urun_adi,marka,kategori,barkod,varyant,baglanti,fiyat,puan,degerlendirme_sayisi,ozellikler,icerik,satici,stok,gorsel,yorum_ozeti"}

os.environ.setdefault("RATE_LIMIT_ENABLED", "false")  # hız sınırı kendi testinde açılır
os.environ.setdefault("SECRET_KEY", secrets.token_urlsafe(48))
try:
    from cryptography.fernet import Fernet
    os.environ.setdefault("FERNET_KEY", Fernet.generate_key().decode())
except ImportError:  # pragma: no cover
    pass


@pytest.fixture(scope="session")
def ham_kayitlar() -> list[dict]:
    return [json.loads(l) for l in ESKI.read_text(encoding="utf-8").splitlines() if l.strip()]


@pytest.fixture(scope="session")
def gercek_df(ham_kayitlar):
    from dermaai.processing.normalize import cerceve, kayitlari_normalize
    u, a, _ = kayitlari_normalize(ham_kayitlar)
    return cerceve(u, a)


@pytest.fixture(scope="session")
def robots_metni() -> str:
    return (FIKSTUR / "trendyol_robots_subset.txt").read_text(encoding="utf-8")


def props_html(urunler: list[dict], toplam: int = 1000, sayfa: int = 1) -> str:
    """Trendyol kategori sayfasındaki PROPS yapısını taklit eden HTML (dize içinde '}' dahil)."""
    govde = json.dumps({"context": {"x": "a}b"}, "data": {"products": urunler, "total": toplam, "pageIndex": sayfa}},
                       ensure_ascii=False)
    return f'<html><script>var a="}}";</script><script>window["__single-search-result__PROPS"]={govde}</script></html>'


@pytest.fixture(autouse=True)
def kaynak_durumu_izole(tmp_path, monkeypatch):
    """Testler geliştiricinin gerçek durdurma dosyasını okumaz/yazmaz."""
    monkeypatch.setenv("DERMAAI_KAYNAK_DURUM_DOSYASI", str(tmp_path / "kaynak_durumu.json"))
    monkeypatch.delenv("DERMAAI_KAYNAK_DURDUR", raising=False)


@pytest.fixture
def db_ortami(tmp_path, monkeypatch):
    """Geçici SQLite veritabanıyla temiz bir servis ortamı (sqlalchemy kurulu değilse atlanır).

    TEST_DATABASE_URL tanımlıysa aynı testler gerçek PostgreSQL'de koşar. O veritabanındaki TÜM tablolar
    her testte silinir; bu yüzden yalnız adı `_test` ile biten bir veritabanı kabul edilir."""
    pytest.importorskip("sqlalchemy")
    from dermaai import config
    from dermaai.db import session as dbs

    pg = os.getenv("TEST_DATABASE_URL", "")
    if pg and not pg.rsplit("/", 1)[-1].endswith("_test"):
        raise RuntimeError("TEST_DATABASE_URL yalnız adı '_test' ile biten bir veritabanını gösterebilir.")
    monkeypatch.setenv("DATABASE_URL", pg or f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("SCAN_MIN_PRODUCTS", "100")
    config.ayarlar.cache_clear()
    dbs.motor.cache_clear()
    dbs._fabrika.cache_clear()
    if pg:
        from dermaai.db.models import Base
        Base.metadata.drop_all(dbs.motor())
    dbs.tablolari_olustur()
    yield dbs
    dbs.motor().dispose()
    config.ayarlar.cache_clear()
    dbs.motor.cache_clear()
    dbs._fabrika.cache_clear()


def plana_gecir(s, kullanici, plan_kodu: str = "profesyonel"):
    """Testlerde ücretli planı GERÇEK akışla etkinleştirir: talep → ödeme onayı."""
    from dermaai.services import billing
    r = billing.plan_talebi(s, kullanici, plan_kodu)
    billing.odeme_onayla(s, r["referans"])
    s.refresh(kullanici.organizasyon)


# Dış servisi (Trendyol HTTP, satıcı API, LLM) sahte nesneyle taklit eden testler. Bunlar "gerçek bağımlılık" sayılmaz.
_SAHTE = ("test_collectors.py::", "test_kamu_taramasi_uctan_uca_sahte_http", "test_satici_senkron", "satis_verisi",
          "baska_musterinin_satisini", "test_llm_", "test_danisman_llm_yalniz_kanit")


def pytest_collection_modifyitems(config, items):
    for item in items:
        isim = {m.name for m in item.iter_markers()}
        if not isim & {"entegrasyon", "guvenlik", "postgres"}:
            item.add_marker(pytest.mark.birim)
        if any(p in item.nodeid for p in _SAHTE):
            item.add_marker(pytest.mark.sahte_dis_servis)


@pytest.fixture(autouse=True)
def _aksiyon_onbellegi_temiz():
    """Her test kendi veritabanıyla başlar; aynı organizasyon_id'yi kullanan testler arasında süreç içi önbellek sızmasın."""
    from dermaai.services import sales_actions
    sales_actions.onbellegi_temizle()
    yield
    sales_actions.onbellegi_temizle()
