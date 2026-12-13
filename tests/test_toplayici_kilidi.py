"""Ortak toplayıcı kilidi: devralma, kayıpta istek atmama ve bağımsız motorun uygulamasıyla karşılıklı dışlama."""
import datetime as dt
import importlib.util
import json
import time
from pathlib import Path

import pytest

from dermaai.scraping import kilit
from dermaai.services import motor_durum

HIZLI = dict(beat=0.05, ttl=0.6)
MOTOR = Path(__file__).resolve().parents[2] / "dermaai-trendyol-engine" / "lease.py"


def _al(klasor):
    return kilit.acquire(klasor, **HIZLI)


def test_canli_sahip_devralinmaz_olu_sahip_devralinir_ve_bunu_fark_eder(tmp_path):
    ilk = _al(tmp_path)
    time.sleep(1.0)
    with pytest.raises(kilit.ToplayiciMesgul):
        _al(tmp_path)
    ilk.stop.set()                          # süreç ölmüş gibi: bırakmadan atış kesilir
    ilk.thread.join()
    with _al(tmp_path) as yeni:
        yeni.check()
        with pytest.raises(kilit.KilitKaybedildi):
            ilk.check()


def test_kilit_kaybedilince_istek_gonderilmez(tmp_path):
    istekler = []

    class Oturum:
        headers = {"a": "b"}

        def get(self, url, **kw):
            istekler.append(url)
            return "yanit"

    with _al(tmp_path) as kira:
        o = kilit.korumali_oturum(Oturum(), kira)
        assert o.get("u1") == "yanit" and o.headers == {"a": "b"}
        kira.lost = True
        with pytest.raises(kilit.ToplayiciMesgul):
            o.get("u2")
    assert istekler == ["u1"]
    assert kilit.korumali_oturum("x", None) == "x"


@pytest.mark.skipif(not MOTOR.is_file(), reason="bağımsız motor klasörü yok")
def test_motor_ile_uygulama_birbirini_dislar(tmp_path):
    spec = importlib.util.spec_from_file_location("motor_lease", MOTOR)
    motor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(motor)
    assert (motor.BEAT, motor.TTL) == (kilit.BEAT, kilit.TTL)
    env = {"DERMAAI_TRENDYOL_KILIT": str(tmp_path)}
    assert motor.default_folder(env) == kilit.kilit_yolu(env) and motor.default_folder({}) == kilit.kilit_yolu({})
    with motor.acquire(tmp_path, **HIZLI):
        with pytest.raises(kilit.ToplayiciMesgul):
            _al(tmp_path)
    with _al(tmp_path):
        with pytest.raises(motor.LeaseBusy):
            motor.acquire(tmp_path, **HIZLI)


def test_panel_duran_motor_dongusunu_canli_gostermez(tmp_path):
    klasor = tmp_path / "state" / "fixture"
    klasor.mkdir(parents=True)
    simdi = dt.datetime(2026, 12, 13, 12, tzinfo=dt.timezone.utc)
    (klasor / "status.json").write_text(json.dumps({"status_version": 1, "data_mode": "synthetic", "generated_at": simdi.isoformat(), "running": False}), "utf-8")
    env = {"DERMAAI_MOTOR_KLASOR": str(tmp_path), "DERMAAI_MOTOR_MOD": "fixture"}
    assert motor_durum.oku(env, simdi)["durum"] == "hazir"                       # döngü yok (Windows zamanlayıcısı)
    kalp = klasor / "heartbeat.json"
    kalp.write_text(json.dumps({"expires_at": (simdi + dt.timedelta(minutes=5)).isoformat()}), "utf-8")
    assert motor_durum.oku(env, simdi)["durum"] == "hazir"
    assert motor_durum.oku(env, simdi + dt.timedelta(minutes=6))["durum"] == "calismiyor"
