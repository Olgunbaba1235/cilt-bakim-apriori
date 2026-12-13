"""Exercise two production limiters against a private, restartable Redis 7.4 instance."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import urlopen

from dermaai.api.ratelimit import RedisHizSiniri, SayacKullanilamiyor


def check(executable):
    folder = Path(tempfile.mkdtemp(prefix="redis-recovery-", dir="backups")).resolve()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    password = secrets.token_hex(24)
    (folder / "qa.conf").write_text(
        f"bind 127.0.0.1\nport {port}\nrequirepass {password}\nsave \"\"\nappendonly yes\n"
        "appendfsync everysec\nmaxmemory 128mb\nmaxmemory-policy noeviction\n"
    )
    os.environ["DERMAAI_ENV"] = "production"
    redis_url = f"redis://:{password}@127.0.0.1:{port}/0"
    clients = [RedisHizSiniri(redis_url) for _ in range(2)]
    first, second = clients

    @contextmanager
    def server():
        with (folder / "qa.log").open("ab") as log:
            proc = subprocess.Popen([executable, "qa.conf"], cwd=folder, stdout=log, stderr=log)
            try:
                for _ in range(50):
                    if proc.poll() is not None:
                        raise RuntimeError("Redis test server failed to start")
                    if first.saglik():
                        break
                    time.sleep(.1)
                else:
                    raise RuntimeError("Redis test server never became ready")
                yield
            finally:
                if proc.poll() is None:
                    try:
                        first.r.shutdown()
                    finally:
                        proc.wait(timeout=10)

    def refused(client):
        assert not client.saglik()
        try:
            client.izin_ver("quota", 2, 180)
        except SayacKullanilamiyor:
            return
        raise AssertionError("Distributed quota unavailable but request continued")

    with api_replicas(os.getenv("DERMAAI_QA_API_DATABASE_URL"), redis_url) as replicas:
        with server():
            assert first.r.info("server")["redis_version"].startswith("7.4.")
            assert all(client.izin_ver("quota", 2, 180)[0] for client in clients)
            assert not first.izin_ver("quota", 2, 180)[0]
            for replica in replicas:
                assert status(replica, "/hazir") == status(replica, "/planlar") == 200
            if replicas:
                assert status(replicas[0], "/planlar") == 429
            first.r.config_set("maxmemory", "1")
            for client in clients:
                refused(client)
            for replica in replicas:
                assert status(replica, "/hazir") == status(replica, "/planlar") == 503
            first.r.config_set("maxmemory", "128mb")
        for client in clients:
            refused(client)
        for replica in replicas:
            assert status(replica, "/saglik") == 200 and status(replica, "/planlar") == 503
        with server():
            assert all(client.saglik() and not client.izin_ver("quota", 2, 180)[0] for client in clients)
            assert second.izin_ver("fresh", 2, 180)[0]
            for replica in replicas:
                assert status(replica, "/hazir") == 200 and status(replica, "/planlar") == 429
        print(f"Verified HTTP replicas: {len(replicas)}")
    print("Redis 7.4: shared quota, memory pressure, outage, AOF restart and new requests passed")


def status(port, path):
    try:
        with urlopen(f"http://127.0.0.1:{port}{path}", timeout=6) as response:
            return response.status
    except HTTPError as exc:
        exc.close()
        return exc.code


@contextmanager
def api_replicas(database, redis_url):
    if not database:
        yield []
        return
    from sqlalchemy.engine import make_url
    target = make_url(database)
    if target.host != "127.0.0.1" or target.username != "dermaai_api" or not target.database.endswith("_test"):
        raise ValueError("A restricted local QA database is required")
    env = dict(os.environ, DATABASE_URL=database, REDIS_URL=redis_url, RATE_LIMIT_ENABLED="true",
               SECRET_KEY=secrets.token_hex(32), RATE_LIMIT_DEFAULT_PER_MIN="2")
    workers, ports = [], []
    try:
        for _ in range(2):
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "dermaai.api.main:app",
                                     "--host", "127.0.0.1", "--port", str(port)], env=env,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            workers.append(proc)
            for _ in range(120):
                if proc.poll() is not None:
                    raise RuntimeError("QA API failed to start")
                try:
                    if status(port, "/saglik") == 200:
                        break
                except OSError:
                    time.sleep(.2)
            else:
                raise RuntimeError("QA API startup timed out")
            ports.append(port)
        yield ports
    finally:
        for proc in workers:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("redis_server", type=Path)
    check(parser.parse_args().redis_server.resolve())
