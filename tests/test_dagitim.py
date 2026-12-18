"""Dağıtım sınırları: karantina verisi imaja/pakete girmez, VPS yığını port açmaz, ODbL sunumu, konteyner motor durdurma işareti."""
from __future__ import annotations

import sqlite3
import subprocess

from fastapi.testclient import TestClient

from dermaai import cli, governance
from dermaai.acik_veri import obf

from .conftest import KOK
from .test_yonetisim import _obf_dosya


def _oku(yol: str) -> str:
    return (KOK / yol).read_text(encoding="utf-8")


def test_karantina_verisi_imaja_ve_surum_paketine_girmez():
    assert "COPY data" not in _oku("Dockerfile")
    assert {"data/legacy", "arsiv"} <= set(_oku(".dockerignore").split())
    yollar = ["data/legacy/2026-12-04T20-10_trendyol_sst_bestseller.jsonl", "arsiv/cilt_bakim_kurallari.csv"]
    r = subprocess.run(["git", "check-attr", "export-ignore", "--", *yollar], cwd=KOK, capture_output=True, text=True, check=True)
    assert r.stdout.count("export-ignore: set") == len(yollar)
    assert all((KOK / y).is_file() for y in yollar)          # depoda korunur, silinmez


def test_vps_yigini_port_yayimlamaz_ve_toplayiciyi_acmaz():
    v = _oku("deploy/vps/compose.vps.yml")
    assert "ports: !reset []" in v and v.count("ports:") == 1 and "internal: true" in v and "mem_limit" in v
    assert "TRENDYOL_PUBLIC_COLLECTION_ENABLED=false" in _oku("deploy/vps/kur.sh")
    for betik in ("kur.sh", "guncelle.sh", "geri-don.sh", "yedekle.sh", "ortak.sh"):
        metin = _oku(f"deploy/vps/{betik}")
        for yikici in ("down -v", "volume rm", "system prune", "dropdb", "rm -rf"):
            assert yikici not in metin, (betik, yikici)


def test_odbl_kopyasi_oturumla_sunulur_ve_musteri_verisi_icermez(db_ortami, tmp_path, monkeypatch):
    from dermaai.api.main import app
    monkeypatch.setenv("DERMAAI_ACIK_VERI_DB", str(tmp_path / "obf.sqlite3"))
    obf.ice_aktar(_obf_dosya(tmp_path))
    with TestClient(app) as c:
        assert c.get("/acik-veri/dagitim").status_code == 401
        kimlik = {"eposta": "o@example.invalid", "sifre": "Parola-12345-xyz"}
        assert c.post("/auth/kayit", json={"organizasyon": "Sentetik", **kimlik}).status_code < 300
        h = {"Authorization": f"Bearer {c.post('/auth/giris', json=kimlik).json()['access_token']}"}
        ara = c.get("/acik-veri/ara?q=serum", headers=h).json()
        assert "Open Beauty Facts" in ara["atif"] and ara["lisans_url"].startswith("https://opendatacommons.org/")
        r = c.get("/acik-veri/dagitim", headers=h)
        assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
        kopya = tmp_path / "kopya.sqlite3"
        kopya.write_bytes(r.content)
        with sqlite3.connect(kopya) as db:
            assert {t for (t,) in db.execute("select name from sqlite_master where type='table'")} == {"urun", "meta"}
            meta = dict(db.execute("select * from meta"))
        db.close()
        assert meta["yontem"] == obf.YONTEM and meta["lisans_url"] == obf.LISANS_URL
        monkeypatch.setenv("DERMAAI_KAYNAK_DURDUR", "open_beauty_facts")
        assert c.get("/acik-veri/dagitim", headers=h).status_code == 403


def test_konteyner_durdurma_isareti_ayri_komutla_kaldirilir(tmp_path, monkeypatch, capsys):
    isaret = tmp_path / "yonetisim" / "motor.STOP"
    monkeypatch.delenv("DERMAAI_MOTOR_KLASOR", raising=False)
    monkeypatch.setenv("DERMAAI_MOTOR_STOP_DOSYASI", str(isaret))
    cli.main(["kaynak-durdur", "trendyol_web", "izin sona erdi"])
    assert isaret.is_file() and "STOP yazıldı" in capsys.readouterr().out
    cli.main(["kaynak-ac", "trendyol_web"])
    assert isaret.is_file() and governance.karar("trendyol_web", "ticari_gosterim")[0]     # motor kendiliğinden başlamaz
    cli.main(["motor-durdurma-kaldir"])
    assert not isaret.exists()


def test_imaj_sertlestirme_ve_pilot_demo_baslatma_betikleri(tmp_path, monkeypatch):
    from scripts import pilot_env
    assert "setuptools>=78.1.1" in _oku("Dockerfile") and "apt-get upgrade" in _oku("Dockerfile") and "pip uninstall -y pip" in _oku("Dockerfile")
    web_df = _oku("frontend/Dockerfile")
    assert "apk upgrade --no-cache" in web_df and "/usr/local/lib/node_modules/npm" in web_df
    for ps in ("frontend/run-demo-api.ps1", "frontend/run-pilot-api.ps1"):
        metin = _oku(ps)
        assert "-CheckOnly" in metin and "alembic upgrade" not in metin
    monkeypatch.setattr(pilot_env, "PILOT", tmp_path)
    monkeypatch.setattr(pilot_env, "DB", tmp_path / "pilot.db")
    monkeypatch.setattr(pilot_env, "SIRLAR", tmp_path / "secrets.json")
    monkeypatch.setattr(pilot_env, "ENV_LOCAL", tmp_path / ".env.local")
    monkeypatch.setenv("TRENDYOL_PUBLIC_COLLECTION_ENABLED", "true")
    monkeypatch.setenv("DERMAAI_EXTERNAL_AI_ENABLED", "true")
    monkeypatch.setenv("DERMAAI_FILE_IMPORT_MODE", "demo")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-should-clear")
    pilot_env._ortam()
    import os
    assert os.environ["TRENDYOL_PUBLIC_COLLECTION_ENABLED"] == "false"
    assert os.environ["DERMAAI_EXTERNAL_AI_ENABLED"] == "false"
    assert os.environ["DERMAAI_FILE_IMPORT_MODE"] == "kapali"
    assert "ANTHROPIC_API_KEY" not in os.environ
