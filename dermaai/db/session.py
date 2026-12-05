"""Veritabanı motoru ve oturum fabrikası."""
from __future__ import annotations

from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from ..config import ayarlar


def motor_olustur(url: str) -> Engine:
    kw = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kw["connect_args"] = {"check_same_thread": False}
    motor = create_engine(url, **kw)
    if url.startswith("sqlite"):
        @event.listens_for(motor, "connect")
        def _fk(dbapi_conn, _):  # SQLite'ta yabancı anahtarları zorla
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
    return motor


@lru_cache
def motor() -> Engine:
    return motor_olustur(ayarlar().veritabani_url)


@lru_cache
def _fabrika() -> sessionmaker:
    return sessionmaker(bind=motor(), expire_on_commit=False)


@contextmanager
def oturum(fabrika: sessionmaker | None = None):
    s: Session = (fabrika or _fabrika())()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def tablolari_olustur(m: Engine | None = None) -> None:
    """Geliştirme/test kolaylığı. Üretimde `alembic upgrade head` kullanın."""
    from .models import Base
    Base.metadata.create_all(m or motor())
