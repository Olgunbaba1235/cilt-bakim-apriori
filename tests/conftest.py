"""Ortak test fikstürleri.

Gerçek veri: data/legacy altındaki 4 Aralık 2026 Trendyol taraması (salt okunur kullanılır).
Küçük el yapımı tablolar yalnız birim testlerde davranış doğrulamak içindir; ürüne veri olarak girmez.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parent.parent
ESKI = KOK / "data" / "legacy" / "2026-12-04T20-10_trendyol_sst_bestseller.jsonl"
FIKSTUR = Path(__file__).parent / "fixtures"

os.environ.setdefault("SECRET_KEY", "test-anahtari-yalnizca-testler-icin-0123456789abcdef")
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


@pytest.fixture
def db_ortami(tmp_path, monkeypatch):
    """Geçici SQLite veritabanıyla temiz bir servis ortamı (sqlalchemy kurulu değilse atlanır)."""
    pytest.importorskip("sqlalchemy")
    from dermaai import config
    from dermaai.db import session as dbs

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("SCAN_MIN_PRODUCTS", "100")
    config.ayarlar.cache_clear()
    dbs.motor.cache_clear()
    dbs._fabrika.cache_clear()
    dbs.tablolari_olustur()
    yield dbs
    dbs.motor().dispose()
    config.ayarlar.cache_clear()
    dbs.motor.cache_clear()
    dbs._fabrika.cache_clear()
