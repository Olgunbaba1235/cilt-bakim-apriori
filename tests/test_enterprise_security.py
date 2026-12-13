"""Faz 5 güvenlik regresyonu. Yalnız izole test hesabı ve sahte model taşıması."""

from urllib.parse import parse_qs, urlparse
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.guvenlik
PAROLA = "yalniz-test-parolasi-2026"


@pytest.fixture
def api(db_ortami):
    from dermaai.api.main import app
    with TestClient(app) as client:
        yield client


def _kayit(api, eposta):
    assert api.post("/auth/kayit", json={"organizasyon": eposta.split("@")[0], "eposta": eposta,
                                      "sifre": PAROLA}).status_code == 201
    return api.post("/auth/giris", json={"eposta": eposta, "sifre": PAROLA}).json()


def _auth(jeton, anahtar="access_token"):
    return {"Authorization": "Bearer " + jeton[anahtar]}


def test_ayri_jeton_turu_rotasyon_tekrar_iptal_ve_audit(api):
    ilk = _kayit(api, "tenant-a@example.invalid")
    assert 0 < ilk["expires_in"] <= 900
    assert api.get("/ben", headers=_auth(ilk, "refresh_token")).status_code == 401
    assert api.post("/auth/yenile", json={"refresh_token": ilk["access_token"]}).status_code == 401
    yenilenen = api.post("/auth/yenile", json={"refresh_token": ilk["refresh_token"]}).json()
    assert yenilenen["refresh_token"] != ilk["refresh_token"]
    assert api.post("/auth/yenile", json={"refresh_token": ilk["refresh_token"]}).status_code == 401
    assert api.get("/ben", headers=_auth(yenilenen)).status_code == 401
    ikinci = api.post("/auth/giris", json={"eposta": "tenant-a@example.invalid", "sifre": PAROLA}).json()
    olaylar = api.get("/guvenlik/olaylar", headers=_auth(ikinci)).json()
    assert any(o["olay"] == "yenileme_tekrar_kullanildi" for o in olaylar)
    assert api.post("/auth/cikis", headers=_auth(ikinci)).json()["iptal"]
    assert api.post("/auth/yenile", json={"refresh_token": ikinci["refresh_token"]}).status_code == 401


def test_oturum_ve_disari_aktarim_izolasyonu(api):
    a, b = (_kayit(api, f"tenant-{ad}@example.invalid") for ad in ("a", "b"))
    aa, bb = _auth(a), _auth(b)
    sahip_oturum = api.get("/auth/oturumlar", headers=aa).json()[0]["id"]
    assert api.delete(f"/auth/oturumlar/{sahip_oturum}", headers=bb).status_code == 404
    assert api.post("/takip", headers=aa, json={"tur": "marka", "referans": "A-özel takip"}).status_code == 201
    from dermaai.db import session as dbs
    from dermaai.db.models import Kullanici, SaticiBaglantisi, SaticiMaliyeti
    with dbs.oturum() as s:
        org = {u.eposta: u.organizasyon_id for u in s.query(Kullanici)}
        for ad, barkod in (("a", "A-BARKOD"), ("b", "B-BARKOD")):
            s.add(SaticiMaliyeti(organizasyon_id=org[f"tenant-{ad}@example.invalid"], barkod=barkod, maliyet=12.5))
        s.add(SaticiBaglantisi(organizasyon_id=org["tenant-b@example.invalid"], satici_id="B-SATICI", api_anahtari_sifreli="GIZLI-ANAHTAR",
                               api_sirri_sifreli="GIZLI-SIR"))
        s.commit()
    response = api.get("/hesap/veri-disa-aktar", headers=bb)
    assert "B-BARKOD" in response.text and "A-BARKOD" not in response.text        # müşterinin yüklediği veri, yalnız kendisininki
    assert "B-SATICI" in response.text and "GIZLI" not in response.text           # API anahtarı dışa aktarılmaz
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert "A-özel takip" not in response.text and "tenant-a" not in response.text
    assert api.post("/hesap/silme-talebi", headers=bb, json={"onay": "yanlis"}).status_code == 422
    body = {"onay": "SILME_TALEBI"}
    ilk = api.post("/hesap/silme-talebi", headers=bb, json=body)
    assert ilk.status_code == 202 and api.post("/hesap/silme-talebi", headers=bb, json=body).json() == ilk.json()
    assert api.get("/ben", headers=bb).status_code == 200
    assert not any(o["olay"] == "silme_talebi" for o in api.get("/guvenlik/olaylar", headers=aa).json())


def test_totp_etkinlestirme_onceki_oturumu_ve_ayni_kodu_reddeder(api, monkeypatch):
    from dermaai.services import sessions
    now = sessions.simdi()
    monkeypatch.setattr(sessions, "simdi", lambda: now)
    eposta = "mfa@example.invalid"
    h = _auth(_kayit(api, eposta))
    assert api.post("/auth/mfa/kurulum", headers=h, json={"sifre": "yanlis"}).status_code == 403
    kurulum = api.post("/auth/mfa/kurulum", headers=h, json={"sifre": PAROLA})
    assert kurulum.headers["cache-control"] == "no-store"
    anahtar = parse_qs(urlparse(kurulum.json()["kurulum_uri"]).query)["secret"][0]
    adim = int(sessions.simdi().timestamp()) // 30
    kod = sessions.totp_kodu(anahtar, adim - 1)
    etkin = api.post("/auth/mfa/etkinlestir", headers=h, json={"kod": kod}).json()
    assert etkin["etkin"] and len(set(etkin["kurtarma_kodlari"])) == 8
    assert api.get("/ben", headers=h).status_code == 401
    giris = {"eposta": eposta, "sifre": PAROLA}
    assert api.post("/auth/giris", json=giris).json()["mfa_gerekli"]
    assert api.post("/auth/giris", json={**giris, "kod": kod}).status_code == 401
    totp = api.post("/auth/giris", json={**giris, "kod": sessions.totp_kodu(anahtar, adim)})
    assert totp.status_code == 200
    kurtarma = {**giris, "kod": etkin["kurtarma_kodlari"][0]}
    assert api.post("/auth/giris", json={**kurtarma, "sifre": "yanlis"}).status_code == 401
    assert api.post("/auth/giris", json=kurtarma).status_code == 200
    assert api.post("/auth/giris", json=kurtarma).status_code == 401
    assert api.get("/ben", headers=_auth(totp.json())).status_code == 401


def test_hesap_bazli_sinir_ve_guvenlik_basliklari(api, monkeypatch):
    from dermaai.api import main
    from dermaai.api.ratelimit import HizSiniri
    monkeypatch.setattr(main, "hiz", HizSiniri())
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_AUTH_PER_MIN", "100")
    for _ in range(12):
        response = api.post("/auth/giris", json={"eposta": "bulunmayan@example.invalid", "sifre": PAROLA})
        assert response.status_code == 401
    assert api.post("/auth/giris", json={"eposta": "bulunmayan@example.invalid", "sifre": PAROLA}).status_code == 429
    headers = api.get("/saglik").headers
    assert headers["x-frame-options"] == "DENY" and headers["x-content-type-options"] == "nosniff"


def test_beklenmeyen_hata_mesaji_log_ve_yanita_yazilmaz(monkeypatch):
    from asyncio import run

    from starlette.requests import Request

    from dermaai.api import main

    logger = Mock()
    monkeypatch.setattr(main, "log", logger)
    request = Request({"type": "http", "path": "/auth/giris", "headers": []})
    response = run(main.beklenmeyen_hata(request, RuntimeError("gizli-test-degeri")))
    assert response.status_code == 500 and b"gizli-test-degeri" not in response.body
    logger.error.assert_called_once_with("beklenmeyen_hata", extra={"yol": "/auth/giris", "hata_turu": "RuntimeError"})


def test_model_ham_metin_ve_satis_verisi_almaz_gecersiz_kanit_reddedilir():
    from dermaai.analytics.advisor import Icgoru, llm_ozeti

    class Yanıt:
        def raise_for_status(self): pass
        def json(self): return {"content": [{"text": '{"kanit":[99]}'}], "usage": {"input_tokens": 20, "output_tokens": 8}}

    class İstemci:
        def post(self, url, **kw):
            govde = str(kw["json"])
            assert all(v not in govde for v in ["secret@example.invalid", "özel ciro", "belirli ürün", "özel soru"])
            assert not kw["allow_redirects"]
            return Yanıt()

    liste = [Icgoru("Pazar", "belirli ürün", {"fiyat": 20, "eposta": "secret@example.invalid"}, "tarama"),
             Icgoru("Satış", "özel ciro", {"ciro": 1234}, "müşteri", tur="satis")]
    sonuc, kullanim = llm_ozeti(liste, "mock", "model", oturum=İstemci(), soru="özel soru")
    assert sonuc is None and kullanim["cikis"] == 8
