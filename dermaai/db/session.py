"""Veritabanı motoru ve oturum fabrikası."""
from __future__ import annotations

from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from ..config import ayarlar


def tenant_bagla(s: Session, tenant: int):
    onceki = s.info.get("dermaai_tenant")
    if onceki is not None and onceki != tenant:
        raise RuntimeError("Tenant context cannot change within a session")
    if onceki is None:
        s.info["dermaai_tenant"] = tenant
        if s.in_transaction() and s.get_bind().dialect.name == "postgresql":
            s.execute(text("SELECT set_config('dermaai.tenant', :tenant, true)"), {"tenant": str(tenant)})


@event.listens_for(Session, "after_begin")
def _tenant_islemi(s, transaction, connection):
    tenant = s.info.get("dermaai_tenant")
    if tenant is not None and connection.dialect.name == "postgresql":
        connection.execute(text("SELECT set_config('dermaai.tenant', :tenant, true)"), {"tenant": str(tenant)})


def motor_olustur(url: str) -> Engine:
    kw = {"pool_pre_ping": True, "hide_parameters": True}
    if url.startswith("sqlite"):
        kw["connect_args"] = {"check_same_thread": False}
    motor = create_engine(url, **kw)
    if url.startswith("sqlite"):
        @event.listens_for(motor, "connect")
        def _fk(dbapi_conn, _):  # SQLite'ta yabancı anahtarları zorla
            dbapi_conn.isolation_level = None
            dbapi_conn.execute("PRAGMA foreign_keys=ON")

        @event.listens_for(motor, "begin")
        def _begin(conn):
            # SAVEPOINT üst işlemi gerçekten başlatmadan kendi başına commit edilmesin.
            conn.exec_driver_sql("BEGIN")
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
