"""Docker dağıtımının güvenlik kuralları: ana yığından ayrı proje, canlı kapalı, ortak kilit, sağlık, yedek, arayüz ayrımı."""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]


def _oku(ad):
    return (KOK / ad).read_text(encoding="utf-8-sig")


@pytest.mark.parametrize("dosya,proje", [("compose.motor-konteyner.yml", "dermaai-motor"), ("compose.motor.yml", "dermaai-motor-host")])
def test_motor_katmani_ana_projeye_ve_imaja_dokunmaz(dosya, proje):
    metin = _oku(dosya)
    assert re.search(rf"^name: {proje}$", metin, re.M)          # -p verilmese de cilt-bakim-apriori_pgdata'ya bağlanmaz
    for servis in ("migrate", "api", "worker"):
        assert re.search(rf"^  {servis}:\n    image: dermaai-motor-app:local", metin, re.M)
    assert not re.search(r"^\s*(CATALOG_PERMISSION|DERMAAI_SCRAPE_TRENDYOL_IZIN_REFERANSI)\s*:", metin, re.M)
    assert '"${DERMAAI_MOTOR_AUTOSYNC:-false}"' in metin


def test_kapsayici_motoru_canli_acamaz_ortak_kilit_ve_saglik():
    metin = _oku("compose.motor-konteyner.yml")
    assert "com.dermaai.collector: trendyol-engine" in metin
    assert 'CATALOG_LIVE_SCHEDULER: "false"' in metin
    assert "${DERMAAI_MOTOR_MOD:-fixture}" in metin
    assert "source: ${DERMAAI_KILIT_KLASORU:?" in metin and metin.count("- *kilit-baglama") == 3   # motor, api, işçi
    assert '["CMD", "python", "engine.py", "health"' in metin and "--wait-on-stop" in metin
    assert "restart: unless-stopped" in metin


def test_yerel_arayuz_yalniz_dongu_adresinde():
    yerel = _oku("compose.motor-react-yerel.yml")
    assert '"127.0.0.1:${DERMAAI_REACT_PORT:-5180}:8443"' in yerel and "BIND_ADDR" not in yerel
    assert "http://localhost:" in yerel
    assert "DERMAAI_LOCAL_HTTP" not in _oku("compose.react.yml")            # üretim yapılandırması HTTPS kalır


@pytest.mark.skipif(not shutil.which("node"), reason="node yok")
@pytest.mark.parametrize("ortam", [
    {"DERMAAI_PUBLIC_ORIGIN": "http://localhost:5180"},                                  # açıkça istenmeden düz HTTP yok
    {"DERMAAI_PUBLIC_ORIGIN": "http://example.com", "DERMAAI_LOCAL_HTTP": "true"},       # döngü dışı adres reddedilir
    {"DERMAAI_PUBLIC_ORIGIN": "http://192.168.1.10:5180", "DERMAAI_LOCAL_HTTP": "true"},
])
def test_sunucu_guvensiz_http_ile_baslamaz(ortam):
    r = subprocess.run(["node", "--experimental-strip-types", "server.mjs"], cwd=KOK / "frontend", capture_output=True, text=True, timeout=60,
                       env={**{k: v for k, v in os.environ.items() if not k.startswith("DERMAAI_")}, "DERMAAI_FRONTEND_ENV": "gercek", **ortam})
    assert r.returncode != 0 and "HTTPS origin" in r.stderr


def test_yedek_betigi_canli_veritabanini_silmez():
    ham = (KOK / "scripts/db_yedek.sh").read_bytes()
    assert b"\r\n" not in ham                                      # kapsayıcıdaki sh CRLF okuyamaz
    metin = ham.decode("utf-8")
    assert not re.search(r"dropdb[^\n]*\bdermaai\s*$", metin, re.M) and "drop database" not in metin.lower()
    assert "denetle" in metin.split("yukle)")[1] and "rename to $eski" in metin
    assert "scripts/*.sh text eol=lf" in _oku(".gitattributes")


def test_yonetim_betigi_korumalari():
    betik = _oku("scripts/motor_docker.ps1")
    assert (KOK / "scripts/motor_docker.ps1").read_bytes().startswith(b"\xef\xbb\xbf")   # PS 5.1 için
    assert "'^dermaai-motor[a-z0-9_-]*$'" in betik                  # ana proje adı reddedilir
    assert "DERMAAI_MOTOR_AUTOSYNC = 'false'" in betik and "DERMAAI_MOTOR_MOD = 'fixture'" in betik
    assert "Assert-NoOtherCollector" in betik and "com.dermaai.collector=trendyol-engine" in betik
    assert "!$File -or !$Evet" in betik                             # geri yükleme onaysız çalışmaz
    assert not re.search(r"compose[^\n]*\bdown\b|volume\s+(rm|prune)", betik)              # veri silen komut yok
