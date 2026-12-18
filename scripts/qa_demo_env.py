"""Bağımsız, tek kullanımlık QA demo ortamı (yalnız yerel döngü adresi, yeni rastgele kimlik bilgisi).

Mevcut Docker veritabanlarına, ana veritabanına ve eski QA kümelerine DOKUNMAZ. Taşınabilir PostgreSQL ikili dosyalarını yalnız okur,
her seferinde YENİ bir veri dizini ve yeni parolayla küme kurar; kimlik doğrulama atlatılmaz.

Kullanım (depo kökünden):
    python -m scripts.qa_demo_env start [pg-bin-dizini]   # küme + migration (head) + karantina demo arşivi + demo API (127.0.0.1:18002)
    python -m scripts.qa_demo_env serve [--dir K] [--port N] [--check]   # var olan demo kümesini açar (göç uygulamaz)
    python -m scripts.qa_demo_env stop                    # API ve kümeyi durdurur
    python -m scripts.qa_demo_env security-final [bin]    # ayrı geçici küme: atlanan PostgreSQL güvenlik testini çalıştırır, kümeyi siler
Durum ve kimlik bilgisi: backups/qa-demo/ (git dışı; parola ekrana yazılmaz). React demo arayüzü ayrıca başlatılır (bkz. HANDOFF.md).
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
DURUM = KOK / "backups" / "qa-demo"
PG_PORT, API_PORT = 15461, 18002
LEGACY = KOK / "data" / "legacy" / "2026-12-04T20-10_trendyol_sst_bestseller.jsonl"


def _env(url: str, anahtar: str) -> dict:
    return dict(os.environ, DATABASE_URL=url, SECRET_KEY=anahtar, FERNET_KEY="", DERMAAI_ENV="development", DERMAAI_FILE_IMPORT_MODE="demo",
                ANTHROPIC_API_KEY="", DERMAAI_EXTERNAL_AI_ENABLED="false", TRENDYOL_PUBLIC_COLLECTION_ENABLED="false", REDIS_URL="",
                TRUST_PROXY_HEADERS="false", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")


def _calisan(pid: int) -> bool:
    out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
    return str(pid) in out


def start(pg_bin: Path) -> None:
    if DURUM.exists():
        raise SystemExit("backups/qa-demo zaten var. Önce `stop`, sonra klasörü elle silin (başka bir oturumun ortamı olabilir).")
    for p in (PG_PORT, API_PORT):
        import socket
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", p)) == 0:
                raise SystemExit(f"{p} portu dolu; başka bir ortama dokunmamak için durduruldu.")
    DURUM.mkdir(parents=True)
    parola, anahtar = secrets.token_hex(24), secrets.token_urlsafe(48)
    pwfile = DURUM / "pw"
    pwfile.write_text(parola)
    veri = DURUM / "data"
    subprocess.run([pg_bin / "initdb", "-D", veri, "-U", "qa_demo", "-A", "scram-sha-256", "--pwfile", pwfile, "--no-locale", "--encoding=UTF8"],
                   check=True, stdout=subprocess.DEVNULL)
    pwfile.unlink()
    subprocess.run([pg_bin / "pg_ctl", "-D", veri, "-w", "-l", DURUM / "postgres.log", "-o", f"-h 127.0.0.1 -p {PG_PORT} -c shared_buffers=32MB", "start"],
                   check=True, stdout=subprocess.DEVNULL)
    kimlik = {"pg_bin": str(pg_bin), "pg_port": PG_PORT, "api_port": API_PORT}
    (DURUM / "creds.json").write_text(json.dumps({**kimlik, "parola": parola, "secret": anahtar}))
    from sqlalchemy import create_engine, text
    kok = f"postgresql+psycopg://qa_demo:{parola}@127.0.0.1:{PG_PORT}"
    e = create_engine(kok + "/postgres", isolation_level="AUTOCOMMIT")
    with e.connect() as c:
        c.execute(text("CREATE DATABASE dermaai_qa"))
    e.dispose()
    url = kok + "/dermaai_qa"
    env = _env(url, anahtar)
    for komut in ([sys.executable, "-m", "alembic", "upgrade", "head"],
                  [sys.executable, "-m", "dermaai.cli", "import-legacy", str(LEGACY)]):
        subprocess.run(komut, env=env, cwd=KOK, check=True)
    log = open(DURUM / "api.log", "ab")
    api = subprocess.Popen([sys.executable, "-m", "uvicorn", "dermaai.api.main:app", "--host", "127.0.0.1", "--port", str(API_PORT), "--no-access-log",
                            "--no-proxy-headers"], env=env, cwd=KOK, stdout=log, stderr=log,
                           creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
    (DURUM / "api.pid").write_text(str(api.pid))
    for _ in range(60):
        time.sleep(1)
        try:
            import urllib.request
            if json.load(urllib.request.urlopen(f"http://127.0.0.1:{API_PORT}/hazir", timeout=3)).get("sema_surumu"):
                print(f"Hazır: API http://127.0.0.1:{API_PORT}, PostgreSQL 127.0.0.1:{PG_PORT} (veritabanı dermaai_qa, şema head, karantina demo arşivi).")
                return
        except Exception:
            continue
    raise SystemExit("API 60 sn içinde hazır olmadı; backups/qa-demo/api.log dosyasına bakın.")


def _dinliyor(port: int) -> bool:
    import socket
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def dogrula(url: str) -> None:
    """Demo veritabanı kodun güncel şema başında olmalı ve karantina arşivi içermeli. Uymuyorsa hiçbir şey değiştirilmez (göç yok)."""
    from alembic.script import ScriptDirectory
    from sqlalchemy import create_engine, text
    bas = ScriptDirectory(str(KOK / "alembic")).get_current_head()
    e = create_engine(url)
    try:
        with e.connect() as c:
            surum = c.execute(text("SELECT version_num FROM alembic_version")).scalar()
            if surum != bas:
                raise SystemExit(f"Demo veritabanı şeması {surum}, kod {bas} bekliyor. Göç uygulanmadı; yeni bir demo kümesi oluşturun.")
            if not c.execute(text("SELECT count(*) FROM scans WHERE karantina IS TRUE")).scalar():
                raise SystemExit("Karantina demo arşivi yok; bu bir demo veritabanı değil.")
    finally:
        e.dispose()


def serve(klasor: Path, port: int | None, yalniz_dogrula: bool = False) -> None:
    """Var olan demo kümesini (start ile oluşturulan yapı: data/ + creds.json) açar ve demo API'sini ön planda çalıştırır."""
    if not (klasor / "creds.json").is_file() or not (klasor / "data").is_dir():
        raise SystemExit(f"{klasor} bir demo kümesi değil. Yeni küme: python -m scripts.qa_demo_env start")
    k = json.loads((klasor / "creds.json").read_text())
    baslatti = False
    if not _dinliyor(k["pg_port"]):
        subprocess.run([Path(k["pg_bin"]) / "pg_ctl", "-D", klasor / "data", "-w", "-l", klasor / "postgres.log",
                        "-o", f"-h 127.0.0.1 -p {k['pg_port']}", "start"], check=True, stdout=subprocess.DEVNULL)
        baslatti = True
    url = f"postgresql+psycopg://qa_demo:{k['parola']}@127.0.0.1:{k['pg_port']}/dermaai_qa"
    try:
        dogrula(url)
        port = port or k["api_port"]
        if yalniz_dogrula:
            print(f"Demo kümesi güncel şemada: {klasor.name}")
            return
    finally:
        if yalniz_dogrula and baslatti:
            subprocess.run([Path(k["pg_bin"]) / "pg_ctl", "-D", klasor / "data", "-m", "fast", "-w", "stop"], capture_output=True)
    if _dinliyor(port):
        raise SystemExit(f"{port} portu dolu; demo API zaten çalışıyor olabilir.")
    for ad in [a for a in os.environ if a.startswith("DERMAAI_")]:      # kabuktan gelen ayarlar demoya sızmaz
        del os.environ[ad]
    os.environ.update(_env(url, k["secret"]))
    os.chdir(KOK)
    import uvicorn
    uvicorn.run("dermaai.api.main:app", host="127.0.0.1", port=port, access_log=False, proxy_headers=False)


def stop() -> None:
    if not DURUM.exists():
        print("Durdurulacak ortam yok.")
        return
    pid = DURUM / "api.pid"
    if pid.exists() and _calisan(int(pid.read_text())):
        subprocess.run(["taskkill", "/PID", pid.read_text(), "/T", "/F"], capture_output=True)
    kimlik = json.loads((DURUM / "creds.json").read_text())
    subprocess.run([Path(kimlik["pg_bin"]) / "pg_ctl", "-D", DURUM / "data", "-m", "fast", "-w", "stop"], capture_output=True)
    print("Durduruldu. Verileri silmek için backups/qa-demo klasörünü elle kaldırın.")


def security_final(pg_bin: Path) -> int:
    """tests/test_security_postgres_final.py için tek kullanımlık küme: veritabanı dermaai_final_security_test, migration head ve API rol profiliyle
    (runtime_roles.ACCESS['dermaai_api']) kısıtlı NOLOGIN rol `dermaai_final_test_app`. Süper kullanıcı RLS'i atladığından test bu role geçer."""
    import socket
    kok_dizin = KOK / "backups" / f"qa-sec-{secrets.token_hex(4)}"
    kok_dizin.mkdir(parents=True)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    parola = secrets.token_hex(24)
    pw = kok_dizin / "pw"
    pw.write_text(parola)
    veri = kok_dizin / "data"
    subprocess.run([pg_bin / "initdb", "-D", veri, "-U", "qa_sec", "-A", "scram-sha-256", "--pwfile", pw, "--no-locale", "--encoding=UTF8"], check=True, stdout=subprocess.DEVNULL)
    pw.unlink()
    ctl = [pg_bin / "pg_ctl", "-D", veri, "-w"]
    subprocess.run([*ctl, "-l", kok_dizin / "pg.log", "-o", f"-h 127.0.0.1 -p {port} -c shared_buffers=32MB", "start"], check=True, stdout=subprocess.DEVNULL)
    kod = 1
    try:
        from sqlalchemy import create_engine, text
        from dermaai.db.runtime_roles import ACCESS
        kok = f"postgresql+psycopg://qa_sec:{parola}@127.0.0.1:{port}"
        e = create_engine(kok + "/postgres", isolation_level="AUTOCOMMIT")
        with e.connect() as c:
            c.execute(text("CREATE DATABASE dermaai_final_security_test"))
        e.dispose()
        url = kok + "/dermaai_final_security_test"
        env = _env(url, secrets.token_urlsafe(48))
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, cwd=KOK, check=True)
        e = create_engine(url, isolation_level="AUTOCOMMIT")
        with e.connect() as c:
            c.execute(text("CREATE ROLE dermaai_final_test_app NOLOGIN NOSUPERUSER NOBYPASSRLS"))
            c.execute(text("GRANT USAGE ON SCHEMA public TO dermaai_final_test_app"))
            for ayrical, tablolar in ACCESS["dermaai_api"].items():
                for tablo in tablolar.split():
                    c.execute(text(f'GRANT {ayrical} ON "{tablo}" TO dermaai_final_test_app'))
            c.execute(text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO dermaai_final_test_app"))
        e.dispose()
        kod = subprocess.run([sys.executable, "-m", "pytest", "tests/test_security_postgres_final.py", "-q", "-p", "no:cacheprovider", "-m", "postgres"],
                             env=dict(env, DERMAAI_FINAL_PG=url), cwd=KOK).returncode
    finally:
        subprocess.run([*ctl, "-m", "fast", "stop"], capture_output=True)
        shutil.rmtree(kok_dizin, ignore_errors=True)
    return kod


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("start", "stop", "serve", "security-final"):
        raise SystemExit(__doc__)
    if sys.argv[1] == "serve":
        import argparse
        ap = argparse.ArgumentParser(prog="qa_demo_env serve")
        ap.add_argument("--dir", type=Path, default=DURUM)
        ap.add_argument("--port", type=int)
        ap.add_argument("--check", action="store_true")
        a = ap.parse_args(sys.argv[2:])
        serve(a.dir.resolve(), a.port, a.check)
        raise SystemExit(0)
    if sys.argv[1] == "security-final":
        raise SystemExit(security_final((Path(sys.argv[2]) if len(sys.argv) > 2 else KOK / "backups" / "faz7-pg16" / "bin").resolve()))
    if sys.argv[1] == "start":
        start((Path(sys.argv[2]) if len(sys.argv) > 2 else KOK / "backups" / "faz7-pg16" / "bin").resolve())
    else:
        stop()
