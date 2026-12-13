"""Motor V2 sözleşmesi: manifest doğrulaması, otomatik aktarım, tekrar/onay, durum dosyası, toplayıcı kilidi.

Fikstürler (`fixtures/motor/v2`) bağımsız motorun GERÇEK çıktısıdır; veri SENTETİKTİR, ağ isteği yoktur."""
from __future__ import annotations

import datetime as dt
import json
import shutil
import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import func, select

from dermaai.db.models import PazarAktarimKaydi, PazarFiyatGecmisi, PazarTeklifi
from dermaai.scraping import kilit, zamanlayici
from dermaai.services import motor_aktarim as ma
from dermaai.services import motor_durum

from .conftest import YONETISIM

V2 = Path(__file__).parent / "fixtures" / "motor" / "v2"
JOBS = json.loads((V2 / "jobs.json").read_text("utf-8"))
TAM, DELTA = JOBS[0][0], JOBS[1][0]


def kur(tmp_path: Path, mod: str = "fixture") -> tuple[Path, Path]:
    motor = tmp_path / "motor"
    state = motor / "state" / mod
    state.mkdir(parents=True)
    for tid in (TAM, DELTA):
        shutil.copytree(V2 / tid, state / tid)
    shutil.copy(V2 / "status.json", state / "status.json")
    con = sqlite3.connect(state / "catalog.sqlite3")
    con.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY, started TEXT, finished TEXT, status TEXT, pages INTEGER, records INTEGER, detail TEXT)")
    con.executemany("INSERT INTO jobs VALUES(?,?,?,?,?,?,NULL)", JOBS)
    con.commit()
    con.close()
    return motor, state


def ortam(motor: Path, **ek) -> dict:
    return {"DERMAAI_MOTOR_KLASOR": str(motor), "DERMAAI_MOTOR_AUTOSYNC": "true", "DERMAAI_MOTOR_SENTETIK_IZIN": "true", **ek}


def say(s, model) -> int:
    return s.scalar(select(func.count()).select_from(model))


def test_otomatik_aktarim_manifest_dogrular_delta_fiyatini_isler_ve_commit_sonrasi_onaylar(db_ortami, tmp_path):
    motor, state = kur(tmp_path)
    with db_ortami.oturum() as s:
        r = ma.klasorden_aktar(s, ortam(motor))
        assert [(t["durum"], t["satir"], t["manifest"]) for t in r["turlar"]] == [("aktarildi", 13, "dogrulandi"), ("aktarildi", 1, "dogrulandi")]
    assert not (state / "acks").exists()                              # commit edilmeden onay yazılmaz
    with db_ortami.oturum() as s:
        assert ma.klasorden_aktar(s, ortam(motor))["turlar"] == []     # tekrar aktarım yok
        assert (say(s, PazarTeklifi), say(s, PazarFiyatGecmisi), say(s, PazarAktarimKaydi)) == (13, 14, 2)
    assert {p.stem for p in (state / "acks").glob("*.json")} == {TAM, DELTA}


def _bozuk(state: Path, degistir) -> None:
    yol = state / TAM / "manifest.json"
    m = json.loads(yol.read_text("utf-8"))
    degistir(m)
    yol.write_text(json.dumps(m), "utf-8")


@pytest.mark.parametrize("boz,beklenen", [
    (lambda st: (st / TAM / "manifest.json").unlink(), "manifest.json yok"),
    (lambda st: (st / TAM / "manifest.json").write_text("{yarim", "utf-8"), "okunamadı"),
    (lambda st: (st / TAM / "products.csv").write_bytes((st / TAM / "products.csv").read_bytes() + b"x"), "bütünlüğü"),
    (lambda st: _bozuk(st, lambda m: m.update(batch_id="0" * 32)), "parti kimliği"),
    (lambda st: _bozuk(st, lambda m: m.update(data_mode="live")), "kaynak etiketi"),
    (lambda st: _bozuk(st, lambda m: m.update(variant_count=12)), "sayısı"),
    (lambda st: _bozuk(st, lambda m: m.update(manifest_version=9)), "Desteklenmeyen"),
])
def test_bozuk_paket_reddedilir_ve_sonraki_paket_islenir(db_ortami, tmp_path, boz, beklenen):
    motor, state = kur(tmp_path)
    boz(state)
    with db_ortami.oturum() as s:
        turlar = ma.klasorden_aktar(s, ortam(motor))["turlar"]
        assert turlar[0]["durum"] == "reddedildi" and beklenen in turlar[0]["neden"]
        assert turlar[1]["durum"] == "aktarildi" and say(s, PazarAktarimKaydi) == 1


def test_ayni_tur_farkli_icerik_reddedilir_ayni_icerik_farkli_tur_atlanir(db_ortami):
    rows = json.loads((V2 / TAM / "products.json").read_text("utf-8"))
    kw = {"kaynak": "synthetic", "sentetik_izinli": True}
    with db_ortami.oturum() as s:
        assert ma.aktar(s, rows, tur_id="a" * 32, ozet="1", **kw)["durum"] == "aktarildi"
        assert ma.aktar(s, rows, tur_id="b" * 32, ozet="1", **kw)["durum"] == "atlandi_tekrar"
        with pytest.raises(ma.AktarimHatasi, match="farklı içerikle"):
            ma.aktar(s, rows, tur_id="a" * 32, ozet="2", **kw)
        assert say(s, PazarAktarimKaydi) == 1


def test_sentetik_uretim_ortamina_alinmaz_ve_arsivlenen_tur_sessiz_gecilir(db_ortami, tmp_path):
    motor, state = kur(tmp_path)
    with db_ortami.oturum() as s:
        r = ma.klasorden_aktar(s, ortam(motor, DERMAAI_ENV="production"))
        assert {t["durum"] for t in r["turlar"]} == {"reddedildi"} and say(s, PazarTeklifi) == 0
    (state / "archive").mkdir()
    (state / "archive" / f"{TAM}.zip").write_bytes(b"zip")
    shutil.rmtree(state / TAM)
    with db_ortami.oturum() as s:
        assert [t["tur_id"] for t in ma.klasorden_aktar(s, ortam(motor))["turlar"]] == [DELTA]


# ------------------------------------------------------------------ durum dosyası
def test_durum_dosyasi_suzulur_etiketlenir_ve_yol_sizdirmaz(tmp_path):
    motor, state = kur(tmp_path)
    veri = json.loads((state / "status.json").read_text("utf-8"))
    uretim = dt.datetime.fromisoformat(veri["generated_at"])
    veri["recent_errors"] = [{"at": veri["generated_at"], "kind": "job", "url": None, "message": r"OSError: C:\Users\gizli kisi\state\x bulunamadı"},
                             {"at": veri["generated_at"], "kind": "page", "url": "https://www.trendyol.com/var/a-p-1", "message": "ConnectError: https://www.trendyol.com/a-p-1"}]
    (state / "status.json").write_text(json.dumps(veri), "utf-8")
    env = ortam(motor)
    d = motor_durum.oku(env, simdi=uretim)
    assert (d["durum"], d["veri_turu"], d["urun_sayisi"], d["varyant_sayisi"]) == ("hazir", "sentetik", 12, 13)
    assert d["son_tarama"]["status"] == "completed" and d["sonraki_gorev"] and d["son_rapor"]["price_changes"] == 1
    assert "gizli" not in json.dumps(d) and str(motor) not in json.dumps(d) and d["hatalar"][0]["neden"].startswith("OSError: <yol>")
    assert d["hatalar"][1]["url"] == "https://www.trendyol.com/var/a-p-1" and d["hatalar"][1]["neden"].endswith("https://www.trendyol.com/a-p-1")
    veri["running"] = True
    (state / "status.json").write_text(json.dumps(veri), "utf-8")
    assert motor_durum.oku(env, simdi=uretim)["durum"] == "calisiyor"
    assert motor_durum.oku(env, simdi=uretim + dt.timedelta(hours=3))["durum"] == "yanit_yok"
    (state / "STOP").write_text("x", "utf-8")
    assert motor_durum.oku(env, simdi=uretim)["durum"] == "durduruldu"
    (state / "ACCESS_STOP").write_text("HTTP 403", "utf-8")
    d = motor_durum.oku(env, simdi=uretim)
    assert d["durum"] == "erisim_engeli" and d["erisim_engeli"] == "HTTP 403"


def test_durum_yapilandirilmamis_eksik_bozuk_ve_mod_uyusmazligi(tmp_path):
    assert motor_durum.oku({})["durum"] == "yapilandirilmamis"
    assert motor_durum.oku({"DERMAAI_MOTOR_KLASOR": str(tmp_path)})["durum"] == "henuz_calismadi"
    motor, state = kur(tmp_path, "live")                              # sentetik durum dosyası canlı klasörde
    assert motor_durum.oku(ortam(motor, DERMAAI_MOTOR_MOD="live"))["durum"] == "uyumsuz"
    (state / "status.json").write_text("{", "utf-8")
    assert motor_durum.oku(ortam(motor, DERMAAI_MOTOR_MOD="live"))["durum"] == "okunamadi"


def test_toplayici_durumu_ucu_motor_dosyasini_verir(db_ortami, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from dermaai.api.main import app
    motor, _ = kur(tmp_path)
    monkeypatch.setenv("DERMAAI_MOTOR_KLASOR", str(motor))
    monkeypatch.setenv("DERMAAI_MOTOR_MOD", "fixture")
    with TestClient(app) as c:
        assert c.get("/pazar/toplayici-durumu").status_code == 401
        assert c.post("/auth/kayit", json={"organizasyon": "Motor Testi", "eposta": "motor@ornek.com", "sifre": "Guv3nli!Sifre"}).status_code == 201
        token = c.post("/auth/giris", json={"eposta": "motor@ornek.com", "sifre": "Guv3nli!Sifre"}).json()["access_token"]
        m = c.get("/pazar/toplayici-durumu", headers={"Authorization": f"Bearer {token}"}).json()["motor_dosya"]
        assert m["veri_turu"] == "sentetik" and m["urun_sayisi"] == 12 and str(tmp_path) not in json.dumps(m)


# ------------------------------------------------------------------ iki toplayıcı
IZINLI = {"DERMAAI_SCRAPE_AUTOSYNC": "true", "DERMAAI_SCRAPE_LIVE": "true", "DERMAAI_SCRAPE_TRENDYOL_ETKIN": "true",
          "DERMAAI_SCRAPE_TRENDYOL_IZIN_REFERANSI": "TEST-REF", "DERMAAI_SCRAPE_PLATFORMLAR": "trendyol", **YONETISIM}


def _istek_yasak():
    raise AssertionError("istek oturumu açılmamalı")


def test_kilit_mesgulken_uygulama_toplayicisi_istek_atmaz(db_ortami, tmp_path):
    env = {**IZINLI, "DERMAAI_TRENDYOL_KILIT": str(tmp_path / "kilit")}
    with kilit.trendyol_kilidi(env):
        with pytest.raises(kilit.ToplayiciMesgul):
            with kilit.trendyol_kilidi(env):
                pass
        with db_ortami.oturum() as s:
            r = zamanlayici.tur(s, env, oturum_fabrikasi=_istek_yasak)
            assert "Başka bir Trendyol toplayıcısı" in r["kaynaklar"]["trendyol"]["atlandi"]


def test_motor_canli_kaynakken_ya_da_engel_almisken_uygulama_toplayicisi_calismaz(db_ortami, tmp_path):
    env = {**IZINLI, "DERMAAI_TRENDYOL_KILIT": str(tmp_path / "kilit"), "DERMAAI_MOTOR_KLASOR": str(tmp_path / "m"),
           "DERMAAI_MOTOR_MOD": "live", "DERMAAI_MOTOR_AUTOSYNC": "true"}
    with db_ortami.oturum() as s:
        r = zamanlayici.tur(s, env, oturum_fabrikasi=_istek_yasak)
        assert "bağımsız motor" in r["kaynaklar"]["trendyol"]["atlandi"]
        engel = tmp_path / "m" / "state" / "live"
        engel.mkdir(parents=True)
        (engel / "ACCESS_STOP").write_text("HTTP 403", "utf-8")
        env["DERMAAI_MOTOR_AUTOSYNC"] = "false"
        r = zamanlayici.tur(s, env, oturum_fabrikasi=_istek_yasak)
        assert "ACCESS_STOP" in r["kaynaklar"]["trendyol"]["atlandi"]


def test_kamu_taramasi_kilit_mesgulken_baslamaz(db_ortami, tmp_path, monkeypatch):
    from dataclasses import replace

    from dermaai.config import ayarlar
    from dermaai.services import collection
    monkeypatch.setenv("DERMAAI_TRENDYOL_KILIT", str(tmp_path / "kilit"))
    for ad, deger in IZINLI.items():
        monkeypatch.setenv(ad, deger)
    with kilit.trendyol_kilidi(), db_ortami.oturum() as s:
        with pytest.raises(collection.ToplamaDevreDisi, match="Başka bir Trendyol"):
            collection.kamu_taramasi(s, replace(ayarlar(), kamu_toplama_acik=True))
