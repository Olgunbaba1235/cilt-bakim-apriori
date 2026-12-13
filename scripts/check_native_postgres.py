"""Windows QA: create a private synthetic cluster, verify roles and restore a cold physical backup."""
import argparse
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
from time import perf_counter

from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from dermaai.db.runtime_roles import ACCESS, check_access, provision
from dermaai.db.models import HaftalikRaporAyari, Tarama, UrunAnlik, simdi
from dermaai.db.session import tenant_bagla
from dermaai.services import accounts, weekly_reports


def manifest(folder):
    checksums = {}
    for path in folder.rglob("*"):
        if path.is_file():
            with path.open("rb") as file:
                checksums[path.relative_to(folder)] = hashlib.file_digest(file, "sha256").digest()
    return checksums


def check_spend_match_isolation(owner_url, api_url):
    """seller_ad_spend and market_api_matches RLS on real PostgreSQL."""
    owner, api = create_engine(owner_url), create_engine(api_url)
    with owner.begin() as conn:
        conn.exec_driver_sql("INSERT INTO seller_ad_spend (organizasyon_id,barkod,tur,bas,bit,harcama,guncelleme) VALUES "
                             "(1,'qa-s1','reklam','2026-11-01','2026-11-30',10,now()),(2,'qa-s2','reklam','2026-11-01','2026-11-30',20,now())")
        conn.exec_driver_sql("INSERT INTO market_api_matches (organizasyon_id,barkod,kaynak,urun_anahtari,guven,tur,onayli,olusturma) VALUES "
                             "(1,'qa-m1','roketfy','gtin:1',1,'kesin',true,now()),(2,'qa-m2','roketfy','gtin:2',1,'kesin',true,now())")
    def blocked(conn, sql):
        try:
            with conn.begin_nested():
                return conn.execute(text(sql)).rowcount
        except ProgrammingError as exc:
            assert exc.orig.sqlstate == "42501", exc.orig.sqlstate
            return "denied"
    with api.begin() as conn:
        for tablo, kolon, mine in (("seller_ad_spend", "barkod", "qa-s1"), ("market_api_matches", "barkod", "qa-m1")):
            assert conn.scalar(text(f"SELECT count(*) FROM {tablo}")) == 0
        conn.execute(text("SELECT set_config('dermaai.tenant', '1', true)"))
        assert conn.execute(text("SELECT barkod FROM seller_ad_spend")).scalars().all() == ["qa-s1"]
        assert conn.execute(text("SELECT barkod FROM market_api_matches")).scalars().all() == ["qa-m1"]
        assert blocked(conn, "INSERT INTO seller_ad_spend (organizasyon_id,barkod,tur,bas,bit,harcama,guncelleme) "
                             "VALUES (2,'qa-x','reklam','2026-11-01','2026-11-30',1,now())") == "denied"
        assert blocked(conn, "INSERT INTO market_api_matches (organizasyon_id,barkod,kaynak,urun_anahtari,guven,tur,onayli,olusturma) "
                             "VALUES (2,'qa-x','roketfy','gtin:9',1,'kesin',true,now())") == "denied"
        assert blocked(conn, "UPDATE seller_ad_spend SET harcama=999 WHERE organizasyon_id=2") == 0
        assert blocked(conn, "DELETE FROM market_api_matches WHERE organizasyon_id=2") == 0
    with owner.begin() as conn:    # aksiyon yaşam döngüsü tabloları
        for oid, ad in ((1, "qa-a1"), (2, "qa-a2")):
            conn.exec_driver_sql("INSERT INTO seller_actions (organizasyon_id,anahtar,tur,barkod,baslik,durum,versiyon,olusturma,guncelleme) "
                                 f"VALUES ({oid},'zarar:{ad}','zarar','{ad}','t','reddedildi',1,now(),now())")
            conn.exec_driver_sql("INSERT INTO seller_action_events (organizasyon_id,kayit_id,olay,zaman) "
                                 f"SELECT {oid}, id, 'durum', now() FROM seller_actions WHERE organizasyon_id={oid}")
    with api.begin() as conn:
        for tablo in ("seller_actions", "seller_action_events"):
            assert conn.scalar(text(f"SELECT count(*) FROM {tablo}")) == 0           # bağlam yokken hiçbir satır görünmez
        conn.execute(text("SELECT set_config('dermaai.tenant', '1', true)"))
        assert conn.execute(text("SELECT barkod FROM seller_actions")).scalars().all() == ["qa-a1"]
        assert conn.scalar(text("SELECT count(*) FROM seller_action_events")) == 1
        assert blocked(conn, "INSERT INTO seller_actions (organizasyon_id,anahtar,tur,barkod,baslik,durum,versiyon,olusturma,guncelleme) "
                             "VALUES (2,'x:y','x','y','t','reddedildi',1,now(),now())") == "denied"
        assert blocked(conn, "UPDATE seller_actions SET durum='tamamlandi' WHERE organizasyon_id=2") == 0
        assert blocked(conn, "DELETE FROM seller_action_events WHERE organizasyon_id=1") == "denied"     # olay günlüğü silinemez
        assert blocked(conn, "UPDATE seller_action_events SET olay='x' WHERE organizasyon_id=1") == "denied"   # ve değiştirilemez
    with api.connect() as c1, api.connect() as c2:        # eşzamanlı ilk yazma: ikinci ekleme tekil kısıtla reddedilir (servis bunu yakalayıp okur)
        t1, t2 = c1.begin(), c2.begin()
        for c in (c1, c2):
            c.execute(text("SELECT set_config('dermaai.tenant', '1', true)"))
        ekle = ("INSERT INTO seller_actions (organizasyon_id,anahtar,tur,barkod,baslik,durum,versiyon,olusturma,guncelleme) "
                "VALUES (1,'esz:1','esz','1','t','inceleniyor',1,now(),now())")
        c1.execute(text(ekle)); t1.commit()
        try:
            c2.execute(text(ekle)); raise AssertionError("tekil kısıt çalışmadı")
        except Exception as exc:
            assert getattr(getattr(exc, "orig", None), "sqlstate", "") == "23505", exc
        t2.rollback()
    owner.dispose(); api.dispose()
    print("seller_ad_spend / market_api_matches / seller_actions tenant isolation verified on PostgreSQL")


def check_import_write_isolation(owner_url, api_url):
    """CSV/Excel içe aktarma yolu: API rolü kendi kiracısının sipariş satırını ekleyip durumunu güncelleyebilir; başka kiracıya yazamaz/güncelleyemez."""
    owner, api = create_engine(owner_url), create_engine(api_url)
    with owner.begin() as conn:
        conn.exec_driver_sql("INSERT INTO seller_order_lines (organizasyon_id,siparis_no,paket_id,barkod,durum,adet) VALUES (2,'qa-o2','qa-p2','qa-b','delivered',1)")
    def blocked(conn, sql):
        try:
            with conn.begin_nested():
                return conn.execute(text(sql)).rowcount
        except ProgrammingError as exc:
            assert exc.orig.sqlstate == "42501", exc.orig.sqlstate
            return "denied"
    with api.begin() as conn:
        conn.execute(text("SELECT set_config('dermaai.tenant', '1', true)"))
        assert conn.execute(text("INSERT INTO seller_order_lines (organizasyon_id,siparis_no,paket_id,barkod,durum,adet) VALUES (1,'qa-o1','qa-p1','qa-b','delivered',1)")).rowcount == 1
        assert conn.execute(text("UPDATE seller_order_lines SET durum='returned' WHERE paket_id='qa-p1'")).rowcount == 1
        assert conn.execute(text("SELECT siparis_no FROM seller_order_lines")).scalars().all() == ["qa-o1"]
        assert blocked(conn, "UPDATE seller_order_lines SET durum='returned' WHERE organizasyon_id=2") == 0
        assert blocked(conn, "INSERT INTO seller_order_lines (organizasyon_id,siparis_no,paket_id,barkod,durum,adet) VALUES (2,'qa-x','qa-px','qa-b','delivered',1)") == "denied"
    owner.dispose(); api.dispose()
    print("seller_order_lines import write path tenant isolation verified on PostgreSQL")


def check_motor_write_path(owner_url, api_url, worker_url):
    """Bağımsız Trendyol motoru aktarımı gerçek PostgreSQL'de (SENTETİK veri, izole DB): worker yazar, API yalnız okur; idempotans, varyant, fiyat geçmişi."""
    import copy, json
    from dermaai.services import motor_aktarim as ma, teklif_analiz as ta
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/motor/tur_ornek/products.json").read_text("utf-8"))
    worker, api, owner = create_engine(worker_url), create_engine(api_url), create_engine(owner_url)
    with Session(worker) as s, s.begin():
        r = ma.aktar(s, rows, kaynak="synthetic", tur_id="a" * 32, ozet="a" * 64, sentetik_izinli=True)
        assert r["durum"] == "aktarildi" and r["yeni_teklif"] == 13 and r["yeni_fiyat_satiri"] == 13, r
    with Session(worker) as s, s.begin():
        assert ma.aktar(s, rows, kaynak="synthetic", tur_id="a" * 32, ozet="a" * 64, sentetik_izinli=True)["durum"] == "atlandi_tekrar"
        yeni = copy.deepcopy(rows)
        yeni[0].update(fiyat=119.9, zaman="2026-12-14T09:00:00+00:00")
        r = ma.aktar(s, yeni, kaynak="synthetic", tur_id="b" * 32, ozet="b" * 64, sentetik_izinli=True)
        assert r["yeni_fiyat_satiri"] == 1 and r["eski_atlanan"] == 12 and r["guncellenen"] == 1, r
    with owner.begin() as conn:
        assert conn.scalar(text("SELECT count(*) FROM market_offers WHERE platform_urun_id LIKE '98002:%'")) == 2   # iki SKU ezilmedi
        assert conn.scalar(text("SELECT count(*) FROM market_offer_prices")) == 14
        assert conn.scalar(text("SELECT count(*) FROM market_import_batches")) == 2
    with Session(api) as s:
        assert ta.teklif_listesi(s, "demo")["toplam_teklif"] == 13 and ta.teklif_listesi(s, "gercek")["toplam_teklif"] == 0
        assert ta.fiyat_degisimleri(s, "demo", gun=3650, simdi=__import__("datetime").datetime(2026, 12, 15, tzinfo=__import__("datetime").timezone.utc))["degisim_sayisi"] == 1
    with Session(api) as s2:
        try:
            with s2.begin():
                ma.aktar(s2, rows, kaynak="synthetic", tur_id="c" * 32, ozet="c" * 64, sentetik_izinli=True)
        except Exception as exc:
            assert "42501" in str(getattr(exc, "orig", exc)) or "permission denied" in str(exc).lower(), exc
        else:
            raise AssertionError("API rolü motor aktarımı yazabildi")
    worker.dispose(); api.dispose(); owner.dispose()
    print("motor import write path verified on PostgreSQL (worker writes, API reads, idempotent, SKUs kept apart)")


def check_motor_v2_autosync(owner_url, worker_url):
    """Motor V2 paketleri gerçek PostgreSQL'de: manifest zorunlu otomatik aktarım, iki eşzamanlı aktarıcı, commit sonrası onay.
    Kendi satırlarını siler; sonraki denetimler boş pazar tablolarıyla başlar."""
    import json
    import sqlite3
    from dermaai.services import motor_aktarim as ma
    kaynak = Path(__file__).resolve().parents[1] / "tests/fixtures/motor/v2"
    jobs = json.loads((kaynak / "jobs.json").read_text("utf-8"))
    worker, owner = create_engine(worker_url), create_engine(owner_url)
    with tempfile.TemporaryDirectory() as klasor:
        state = Path(klasor) / "state" / "fixture"
        state.mkdir(parents=True)
        for job in jobs:
            shutil.copytree(kaynak / job[0], state / job[0])
        con = sqlite3.connect(state / "catalog.sqlite3")
        con.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY, started TEXT, finished TEXT, status TEXT, pages INTEGER, records INTEGER, detail TEXT)")
        con.executemany("INSERT INTO jobs VALUES(?,?,?,?,?,?,NULL)", jobs)
        con.commit()
        con.close()
        env = {"DERMAAI_MOTOR_KLASOR": klasor, "DERMAAI_MOTOR_AUTOSYNC": "true", "DERMAAI_MOTOR_SENTETIK_IZIN": "true"}

        def aktar(_=None):
            with Session(worker) as s, s.begin():
                return ma.klasorden_aktar(s, env)["turlar"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            sonuclar = [t for turlar in pool.map(aktar, range(2)) for t in turlar]
        durumlar = sorted(t["durum"] for t in sonuclar)
        assert durumlar.count("aktarildi") == 2 and "reddedildi" not in durumlar, sonuclar
        assert aktar() == [] and len(list((state / "acks").glob("*.json"))) == 2
    with owner.begin() as conn:
        assert conn.scalar(text("SELECT count(*) FROM market_offers")) == 13
        assert conn.scalar(text("SELECT count(*) FROM market_offer_prices")) == 14
        assert conn.scalar(text("SELECT count(*) FROM market_import_batches")) == 2
        conn.exec_driver_sql("DELETE FROM market_offer_prices")
        conn.exec_driver_sql("DELETE FROM market_offers")
        conn.exec_driver_sql("DELETE FROM market_import_batches")
    worker.dispose(); owner.dispose()
    print("motor V2 autosync verified on PostgreSQL (manifest, two concurrent importers, ack, no duplicates)")


def check_cost_isolation(owner_url, api_url):
    """seller_costs RLS on real PostgreSQL: no context -> 0 rows; cross-tenant read/write/delete blocked."""
    owner, api = create_engine(owner_url), create_engine(api_url)
    with owner.begin() as conn:  # superuser fixture insert (bypasses RLS by design)
        conn.exec_driver_sql("INSERT INTO seller_costs (organizasyon_id,barkod,maliyet,guncelleme) VALUES "
                             "(1,'qa-cost-1',10,now()),(2,'qa-cost-2',20,now())")
    def blocked(conn, sql):
        try:
            with conn.begin_nested():
                return conn.execute(text(sql)).rowcount
        except ProgrammingError as exc:
            assert exc.orig.sqlstate == "42501", exc.orig.sqlstate
            return "denied"
    with api.begin() as conn:
        assert conn.scalar(text("SELECT count(*) FROM seller_costs")) == 0
        assert blocked(conn, "INSERT INTO seller_costs (organizasyon_id,barkod,maliyet,guncelleme) "
                             "VALUES (1,'qa-nocontext',1,now())") == "denied"
        conn.execute(text("SELECT set_config('dermaai.tenant', '1', true)"))
        assert conn.execute(text("SELECT barkod FROM seller_costs")).scalars().all() == ["qa-cost-1"]
        assert blocked(conn, "INSERT INTO seller_costs (organizasyon_id,barkod,maliyet,guncelleme) "
                             "VALUES (2,'qa-cross',1,now())") == "denied"
        assert blocked(conn, "UPDATE seller_costs SET maliyet=999 WHERE organizasyon_id=2") == 0
        assert blocked(conn, "DELETE FROM seller_costs WHERE organizasyon_id=2") == 0
        assert blocked(conn, "UPDATE seller_costs SET organizasyon_id=2 WHERE organizasyon_id=1") == "denied"
    with owner.begin() as conn:
        assert conn.scalar(text("SELECT maliyet FROM seller_costs WHERE barkod='qa-cost-2'")) == 20
    owner.dispose(); api.dispose()
    print("seller_costs tenant isolation verified on PostgreSQL")


def drill(bin_dir):
    root = Path(tempfile.mkdtemp(prefix="pg-acceptance-", dir="backups")).resolve()
    data = root / "source"
    passwords = {name: secrets.token_hex(24) for name in ("qa_owner", *ACCESS)}
    pwdfile = root / "init-pass"
    pwdfile.write_text(passwords["qa_owner"])
    subprocess.run([bin_dir / "initdb", "-D", data, "-U", "qa_owner", "-A", "scram-sha-256",
                    "--pwfile", pwdfile, "--no-locale", "--encoding=UTF8"], check=True, stdout=subprocess.DEVNULL)

    @contextmanager
    def running(directory):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        ctl = [bin_dir / "pg_ctl", "-D", directory, "-w"]
        subprocess.run([*ctl, "-l", root / "postgres.log", "-o",
                        f"-h 127.0.0.1 -p {port} -c shared_buffers=16MB", "start"], check=True)
        try:
            yield {r: f"postgresql+psycopg://{r}:{pw}@127.0.0.1:{port}/postgres" for r, pw in passwords.items()}
        finally:
            subprocess.run([*ctl, "-m", "fast", "stop"], check=True)

    def command(url, *args, success=True):
        env = dict(os.environ, DATABASE_URL=url, DERMAAI_ENV="production",
                   TRENDYOL_PUBLIC_COLLECTION_ENABLED="false")
        proc = subprocess.run([sys.executable, "-m", *args], env=env, capture_output=True)
        if (proc.returncode == 0) != success:
            raise RuntimeError(f"Unexpected exit {proc.returncode} for {args}")

    def verify(urls):
        for role in ACCESS:
            engine = create_engine(urls[role])
            with engine.begin() as conn:
                check_access(conn, role)
                assert conn.scalar(text("SELECT version_num FROM alembic_version")) == "0016"
                assert conn.scalar(text("SELECT count(*) FROM organizations")) == 2
                assert conn.scalar(text("SELECT count(*) FROM products")) == 100000
                assert conn.scalar(text("SELECT count(*) FROM weekly_reports")) == 0
                conn.execute(text("SELECT set_config('dermaai.tenant', '1', true)"))
                assert conn.scalar(text("SELECT govde FROM weekly_reports")).startswith(b"PK")
                if role == "dermaai_worker":      # worker kredi defterine yazar; API yalnız okur
                    conn.execute(text("INSERT INTO market_api_credit_ledger (kaynak,zaman,kredi,durum) VALUES ('qa',now(),1,'ok')"))
                else:
                    try:
                        with conn.begin_nested():
                            conn.execute(text("INSERT INTO market_api_credit_ledger (kaynak,zaman,kredi,durum) VALUES ('qa',now(),1,'ok')"))
                    except ProgrammingError as exc:
                        assert exc.orig.sqlstate == "42501"
                    else:
                        raise AssertionError("API kredi defterine yazabildi")
                assert conn.scalar(text("SELECT count(*) FROM market_api_observations")) == 0
                for tablo in ("market_offers", "market_scrape_runs", "market_source_state", "market_scrape_categories", "market_import_batches"):
                    assert conn.scalar(text(f"SELECT count(*) FROM {tablo}")) >= 0      # platform tabloları: iki rol de okuyabilir
                run_sql = ("INSERT INTO market_scrape_runs (platform,baslangic,bitis,durum,yeni_urun,guncellenen,hata_sayisi,istek,onbellek_isabeti) "
                           "VALUES ('trendyol',now(),now(),'tamamlandi',0,0,0,0,0)")
                if role == "dermaai_worker":      # yalnız worker toplama kaydı yazar
                    conn.execute(text(run_sql))
                else:
                    try:
                        with conn.begin_nested():
                            conn.execute(text(run_sql))
                    except ProgrammingError as exc:
                        assert exc.orig.sqlstate == "42501"
                    else:
                        raise AssertionError("API toplama turu kaydı yazabildi")
                imp_sql = ("INSERT INTO market_import_batches (platform,kaynak_etiketi,tur_id,dosya_ozeti,sema_surumu,zaman,satir,yeni_teklif,guncellenen,"
                           "yeni_fiyat_satiri,degismeyen,eski_atlanan) VALUES ('trendyol','synthetic','qa','qa',1,now(),0,0,0,0,0,0)")
                if role == "dermaai_worker":
                    conn.execute(text(imp_sql))
                    try:                              # aynı (kaynak, tur, özet) ikinci kez yazılamaz
                        with conn.begin_nested():
                            conn.execute(text(imp_sql))
                    except Exception as exc:
                        assert getattr(exc.orig, "sqlstate", None) == "23505"
                    else:
                        raise AssertionError("Aynı içe aktarım partisi iki kez yazıldı")
                else:
                    try:
                        with conn.begin_nested():
                            conn.execute(text(imp_sql))
                    except ProgrammingError as exc:
                        assert exc.orig.sqlstate == "42501"
                    else:
                        raise AssertionError("API içe aktarım defterine yazabildi")
                forbidden = "SELECT id FROM users" if role == "dermaai_worker" else "DELETE FROM weekly_reports WHERE false"
                try:
                    conn.execute(text(forbidden))
                except ProgrammingError as exc:
                    assert exc.orig.sqlstate == "42501"
                else:
                    raise AssertionError(f"Unexpected access: {role}")
            engine.dispose()

    with running(data) as urls:
        owner = create_engine(urls["qa_owner"])
        command(urls["qa_owner"], "alembic", "upgrade", "head")
        PAZAR = ("market_products", "market_offers", "market_offer_prices", "market_source_state", "market_scrape_categories", "market_scrape_runs", "market_import_batches")
        command(urls["qa_owner"], "alembic", "downgrade", "0013")                       # geri alma gerçek PostgreSQL'de çalışır, veri yokken
        with owner.begin() as conn:
            assert conn.scalar(text("SELECT count(*) FROM information_schema.tables WHERE table_name = ANY(:t)"), {"t": list(PAZAR)}) == 0
            assert conn.scalar(text("SELECT version_num FROM alembic_version")) == "0013"
        command(urls["qa_owner"], "alembic", "upgrade", "head")
        with owner.begin() as conn:
            assert conn.scalar(text("SELECT count(*) FROM information_schema.tables WHERE table_name = ANY(:t)"), {"t": list(PAZAR)}) == len(PAZAR)
            for r in ACCESS:
                conn.exec_driver_sql(f"CREATE ROLE {r} LOGIN PASSWORD '{passwords[r]}'")
            provision(conn)
            conn.exec_driver_sql("INSERT INTO products (id,ad,marka,bolge,yaprak_kategori) "
                                 "SELECT i,'QA '||i,'qa-'||mod(i,50),'QA','QA' FROM generate_series(1,100000) i")
            conn.exec_driver_sql("ANALYZE products")
        api = create_engine(urls["dermaai_api"])
        with Session(api) as session, session.begin():
            for idx in range(2):
                accounts.kayit(session, "Sentetik QA", f"qa{idx}@example.invalid", secrets.token_hex(16))
            tenant_bagla(session, 1)
            scan = Tarama(kaynak="qa_fixture", baslangic=simdi(), durum="success", robots_uyumlu=True,
                          terfi=True, karantina=True, notlar="Sentetik test verisi")
            session.add(scan)
            session.flush()
            session.add_all(UrunAnlik(tarama_id=scan.id, urun_id=i, fiyat=100+i, reklam=False)
                            for i in range(1, 11))
            session.add(HaftalikRaporAyari(organizasyon_id=1, etkin=True))
        check_cost_isolation(urls["qa_owner"], urls["dermaai_api"])
        check_spend_match_isolation(urls["qa_owner"], urls["dermaai_api"])
        check_import_write_isolation(urls["qa_owner"], urls["dermaai_api"])
        check_motor_v2_autosync(urls["qa_owner"], urls["dermaai_worker"])
        check_motor_write_path(urls["qa_owner"], urls["dermaai_api"], urls["dermaai_worker"])
        def catalog_read(i):
            started = perf_counter()
            with api.connect() as conn:
                rows = conn.execute(text("SELECT id FROM products WHERE marka=:brand ORDER BY id LIMIT 25"),
                                    {"brand": f"qa-{i % 50}"}).all()
                assert len(rows) == 25
            return (perf_counter() - started) * 1000
        catalog_read(0)
        with ThreadPoolExecutor(max_workers=4) as pool:
            samples = sorted(pool.map(catalog_read, range(100)))
        print(f"100000 synthetic products, 100 queries, 4 readers, p95 {samples[94]:.1f} ms")
        api.dispose()
        worker = create_engine(urls["dermaai_worker"])
        with Session(worker) as session, session.begin():
            tenant_bagla(session, 1)
            assert not weekly_reports.hazirla(session, 1)
            assert weekly_reports.hazirla(session, 1, mod="demo")
            assert not weekly_reports.hazirla(session, 1, mod="demo")
        worker.dispose()
        command(urls["dermaai_worker"], "dermaai.cli", "daily")
        for wrong in ("qa_owner", "dermaai_api"):
            command(urls[wrong], "dermaai.cli", "daily", success=False)
        for login, url in urls.items():
            env = dict(os.environ, DATABASE_URL=url, DERMAAI_ENV="production", REDIS_URL="redis://127.0.0.1:1",
                       RATE_LIMIT_ENABLED="true")
            probe = ("from dermaai.api.main import app\nfrom fastapi.testclient import TestClient\n"
                     "with TestClient(app) as client: assert client.get('/saglik').status_code == 200")
            result = subprocess.run([sys.executable, "-c", probe], env=env, capture_output=True)
            assert (result.returncode == 0) == (login == "dermaai_api"), login
        verify(urls)
        owner.dispose()
    archive = root / "cold-backup"
    restored = root / "restored"
    shutil.copytree(data, archive)
    shutil.copytree(archive, restored)
    original = manifest(data)
    assert original == manifest(archive) == manifest(restored)
    with running(restored) as urls:
        verify(urls)
    print(f"Cold restore verified: {len(original)} files, two roles, two tenants, schema 0016")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("bin_dir", type=Path)
    drill(parser.parse_args().bin_dir.resolve())
