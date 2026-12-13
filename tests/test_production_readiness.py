import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import text

from dermaai.api import main, ratelimit
from dermaai.config import Ayarlar
from dermaai.db import runtime_roles


@pytest.mark.parametrize("role", ["dermaai_api", "dermaai_worker"])
def test_production_role_requires_postgres_without_local_fallback(monkeypatch, role):
    from sqlalchemy import create_engine
    monkeypatch.setenv("DERMAAI_ENV", "production")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(runtime_roles, "ayarlar", Ayarlar)
    monkeypatch.setattr(runtime_roles, "motor", lambda: create_engine(Ayarlar().veritabani_url))
    with pytest.raises(RuntimeError, match=role):
        runtime_roles.require_runtime(role)


@pytest.mark.parametrize("url,enabled", [("", "true"), ("redis://localhost", "false")])
def test_production_requires_shared_limits(monkeypatch, url, enabled):
    monkeypatch.setenv("DERMAAI_ENV", "production")
    monkeypatch.setenv("REDIS_URL", url)
    monkeypatch.setenv("RATE_LIMIT_ENABLED", enabled)
    with pytest.raises(RuntimeError, match="REDIS_URL"):
        ratelimit.olustur()


def test_production_dependency_checks(db_ortami, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setattr(main, "ayarlar", Ayarlar)
    limiter = ratelimit.RedisHizSiniri("redis://localhost")
    monkeypatch.setattr(main, "hiz", limiter)
    def offline(**kwargs):
        raise RedisConnectionError()

    monkeypatch.setattr(limiter, "_betik", offline)
    monkeypatch.setattr(limiter, "saglik", lambda: True)
    with TestClient(main.app) as client:
        monkeypatch.setenv("DERMAAI_ENV", "production")
        assert client.get("/saglik").status_code == 200
        assert client.get("/hazir").status_code == 503
        with db_ortami.motor().begin() as conn:
            conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32))"))
            conn.execute(text("INSERT INTO alembic_version VALUES ('0008')"))
        assert client.get("/hazir").status_code == 503
        with db_ortami.motor().begin() as conn:
            conn.execute(text("UPDATE alembic_version SET version_num=:head"), {"head": main._sema_hedefi()})
        assert client.get("/hazir").status_code == 200
        monkeypatch.setattr(limiter, "saglik", lambda: False)
        assert client.get("/hazir").status_code == 503
        result = client.get("/planlar")
        assert result.status_code == 503 and result.headers["Retry-After"] == "5"
