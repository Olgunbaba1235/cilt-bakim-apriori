"""Güvenlik: çok kiracılı izolasyon, abonelik yetkisi, webhook imzası, hız sınırı, log maskeleme, LLM kotası.

Gerçek FastAPI + SQLAlchemy (SQLite) ile çalışır; bağımlılıklar yoksa atlanır.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import io
import json
import logging

import pytest

from .conftest import ESKI, plana_gecir

pytestmark = pytest.mark.guvenlik


@pytest.fixture
def api(db_ortami, monkeypatch):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from dermaai.api.main import app, hiz
    from dermaai.services import ingestion
    hiz.sifirla()
    with db_ortami.oturum() as s:
        ingestion.eski_veriyi_aktar(s, ESKI)
    return TestClient(app)


def _hesap(api, eposta, org="Firma"):
    assert api.post("/auth/kayit", json={"organizasyon": org, "eposta": eposta, "sifre": "cok-guclu-parola-1"}).status_code == 201
    t = api.post("/auth/giris", json={"eposta": eposta, "sifre": "cok-guclu-parola-1"}).json()["access_token"]
    return {"Authorization": f"Bearer {t}"}


def _profesyonel(db_ortami, eposta):
    from sqlalchemy import select
    from dermaai.db.models import Kullanici
    with db_ortami.oturum() as s:
        plana_gecir(s, s.scalar(select(Kullanici).where(Kullanici.eposta == eposta)))


# ------------------------------------------------------------------ tenant izolasyonu
def test_musteri_baskasinin_takip_ve_alarmini_goremez_silemez(api, db_ortami):
    a, b = _hesap(api, "a@firma-a.com", "Firma A"), _hesap(api, "b@firma-b.com", "Firma B")
    urun = api.get("/urunler", params={"mod": "demo", "limit": 1}, headers=a).json()[0]
    tid = api.post("/takip", json={"tur": "urun", "referans": str(urun["urun_id"])}, headers=a).json()["id"]
    aid = api.post("/alarmlar", json={"urun_id": urun["urun_id"], "kural": "yuzde_dusus", "esik": 10}, headers=a).json()["id"]

    assert api.get("/takip", headers=b).json() == []
    assert api.get("/alarmlar", headers=b).json() == []
    assert api.delete(f"/takip/{tid}", headers=b).status_code == 404
    assert api.delete(f"/alarmlar/{aid}", headers=b).status_code == 404
    assert len(api.get("/takip", headers=a).json()) == 1 and len(api.get("/alarmlar", headers=a).json()) == 1


def test_musteri_baskasinin_kullanicisini_yonetemez(api, db_ortami):
    a, b = _hesap(api, "a@firma-a.com", "Firma A"), _hesap(api, "b@firma-b.com", "Firma B")
    _profesyonel(db_ortami, "a@firma-a.com")
    assert api.post("/kullanicilar", json={"eposta": "analist@firma-a.com", "sifre": "cok-guclu-parola-2"}, headers=a).status_code == 201
    a_kullanicilar = api.get("/kullanicilar", headers=a).json()
    analist_id = [u for u in a_kullanicilar if u["eposta"] == "analist@firma-a.com"][0]["id"]
    assert all(u["eposta"].endswith("firma-b.com") for u in api.get("/kullanicilar", headers=b).json())
    assert api.patch(f"/kullanicilar/{analist_id}", params={"aktif": False}, headers=b).status_code == 404
    assert all(u["aktif"] for u in api.get("/kullanicilar", headers=a).json())


def test_satis_verisi_ve_senkron_kaydi_izole(api, db_ortami):
    from sqlalchemy import select
    from dermaai.db.models import Kullanici
    from dermaai.services import collection
    from .test_db_services import _SahteSatici
    a, b = _hesap(api, "a@firma-a.com", "Firma A"), _hesap(api, "b@firma-b.com", "Firma B")
    _profesyonel(db_ortami, "a@firma-a.com")
    with db_ortami.oturum() as s:
        ka = s.scalar(select(Kullanici).where(Kullanici.eposta == "a@firma-a.com"))
        collection.satici_baglantisi_kaydet(s, ka.organizasyon_id, "1", "k", "s")
        senkron = collection.satici_senkron(s, ka.organizasyon_id, istemci=_SahteSatici()).id
    assert len(api.get("/satis/ozet", headers=a).json()["urunler"]) == 2
    assert api.get("/satis/ozet", headers=b).json()["urunler"] == []
    assert senkron in [t["id"] for t in api.get("/taramalar", headers=a).json()]
    assert senkron not in [t["id"] for t in api.get("/taramalar", headers=b).json()]
    assert api.get(f"/taramalar/{senkron}", headers=b).status_code == 404


def test_danisman_baska_musterinin_satisini_kullanmaz(db_ortami):
    from dermaai.services import accounts, analysis, collection, ingestion
    from .test_db_services import _SahteSatici
    with db_ortami.oturum() as s:
        ingestion.eski_veriyi_aktar(s, ESKI)
        a = accounts.kayit(s, "A", "a@a.com", "cok-guclu-parola-1")
        b = accounts.kayit(s, "B", "b@b.com", "cok-guclu-parola-1")
        plana_gecir(s, a)
        collection.satici_baglantisi_kaydet(s, a.organizasyon_id, "1", "k", "s")
        collection.satici_senkron(s, a.organizasyon_id, istemci=_SahteSatici())
        df = analysis.veri(s, None, b.organizasyon_id, "gercek")
        rb = analysis.danisman(s, df, b.organizasyon_id, b.id)
        ra = analysis.danisman(s, df, a.organizasyon_id, a.id)
        assert not any(i.tur == "satis" for i in rb["icgoruler"]) and rb["veri_yok"]
        assert any(i.tur == "satis" for i in ra["icgoruler"])


def test_baska_organizasyon_iddiali_jwt_reddedilir(api, db_ortami):
    from dermaai.services.security import token_uret
    _hesap(api, "a@firma-a.com", "Firma A")
    sahte = token_uret(1, 999, "sahip")
    assert api.get("/ben", headers={"Authorization": f"Bearer {sahte}"}).status_code == 401


# ------------------------------------------------------------------ abonelik yetkisi
def test_kullanici_kendini_ucretli_plana_yukseltemez(api, db_ortami):
    h = _hesap(api, "a@firma-a.com")
    r = api.post("/abonelik/talep", json={"plan_kodu": "kurumsal"}, headers=h)
    assert r.status_code == 202 and r.json()["durum"] == "bekliyor"
    ben = api.get("/ben", headers=h).json()["organizasyon"]
    assert ben["etkin_plan"] == "baslangic" and ben["abonelik_durumu"] == "deneme"
    assert api.get("/rapor", params={"bicim": "pdf", "mod": "demo"}, headers=h).status_code == 402
    assert api.post("/plan/kurumsal", headers=h).status_code in (404, 405)  # eski kestirme uç nokta yok


def test_analist_plan_talep_edemez(api, db_ortami):
    a = _hesap(api, "a@firma-a.com")
    _profesyonel(db_ortami, "a@firma-a.com")
    api.post("/kullanicilar", json={"eposta": "an@firma-a.com", "sifre": "cok-guclu-parola-2"}, headers=a)
    t = api.post("/auth/giris", json={"eposta": "an@firma-a.com", "sifre": "cok-guclu-parola-2"}).json()["access_token"]
    assert api.post("/abonelik/talep", json={"plan_kodu": "kurumsal"}, headers={"Authorization": f"Bearer {t}"}).status_code == 403


def test_imzali_webhook_ile_plan_etkinlesir(api, db_ortami, monkeypatch):
    monkeypatch.setenv("ODEME_SAGLAYICI", "hmac")
    monkeypatch.setenv("ODEME_WEBHOOK_SECRET", "webhook-gizli")
    h = _hesap(api, "a@firma-a.com")
    ref = api.post("/abonelik/talep", json={"plan_kodu": "profesyonel"}, headers=h).json()["referans"]
    govde = json.dumps({"referans": ref, "durum": "odendi"}).encode()
    kotu = api.post("/odeme/webhook/hmac", content=govde, headers={"X-DermaAI-Imza": "yanlis"})
    assert kotu.status_code == 400
    assert api.get("/ben", headers=h).json()["organizasyon"]["etkin_plan"] == "baslangic"
    imza = hmac.new(b"webhook-gizli", govde, hashlib.sha256).hexdigest()
    ok = api.post("/odeme/webhook/hmac", content=govde, headers={"X-DermaAI-Imza": imza})
    assert ok.status_code == 200
    ben = api.get("/ben", headers=h).json()["organizasyon"]
    assert ben["etkin_plan"] == "profesyonel" and ben["abonelik_durumu"] == "aktif"
    bitis1 = ben["abonelik_bitis"]
    api.post("/odeme/webhook/hmac", content=govde, headers={"X-DermaAI-Imza": imza})  # tekrar: idempotent
    assert api.get("/ben", headers=h).json()["organizasyon"]["abonelik_bitis"] == bitis1
    assert api.get("/rapor", params={"bicim": "pdf", "mod": "demo"}, headers=h).status_code == 200


def test_manuel_saglayicida_webhook_yok(api):
    assert api.post("/odeme/webhook/manuel", content=b"{}").status_code == 400
    assert api.post("/odeme/webhook/bilinmeyen", content=b"{}").status_code == 400


# ------------------------------------------------------------------ hız sınırı, sağlık, hata
def test_giris_hiz_siniri(api, monkeypatch):
    from dermaai.api.main import hiz
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_AUTH_PER_MIN", "3")
    hiz.sifirla()
    kodlar = [api.post("/auth/giris", json={"eposta": "x@y.com", "sifre": "yanlis-parola-1"}).status_code for _ in range(4)]
    assert kodlar[:3] == [401, 401, 401] and kodlar[3] == 429
    r = api.post("/auth/giris", json={"eposta": "x@y.com", "sifre": "yanlis"})
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1
    assert api.get("/saglik").status_code == 200  # sağlık uçları muaf


def test_saglik_hazirlik_ve_istek_kimligi(api):
    r = api.get("/saglik")
    assert r.status_code == 200 and r.headers.get("X-Request-ID")
    h = api.get("/hazir")
    assert h.status_code == 200 and h.json()["veritabani"] == "ok"


def test_dogrulama_hatasi_girilen_degeri_yansitmaz(api):
    r = api.post("/auth/kayit", json={"organizasyon": "X", "eposta": "gizli@firma.com", "sifre": "kisa"})
    assert r.status_code == 422 and "gizli@firma.com" not in r.text and "kisa" not in r.text


def test_demo_talebi_ve_bot_tuzagi(api, db_ortami):
    from sqlalchemy import func, select
    from dermaai.db.models import DemoTalebi
    assert api.post("/demo-talebi", json={"ad_soyad": "Ayşe Y", "eposta": "ayse@firma.com", "sirket": "Firma"}).status_code == 201
    assert api.post("/demo-talebi", json={"ad_soyad": "Bot", "eposta": "bot@spam.com", "web_sitesi": "http://spam"}).json()["id"] is None
    with db_ortami.oturum() as s:
        assert s.scalar(select(func.count()).select_from(DemoTalebi)) == 1


# ------------------------------------------------------------------ log maskeleme
def test_loglara_gizli_bilgi_yazilmaz(api, db_ortami):
    from dermaai.logging_config import GizliFiltre, JsonBicimleyici
    tampon = io.StringIO()
    isleyici = logging.StreamHandler(tampon)
    isleyici.setFormatter(JsonBicimleyici())
    isleyici.addFilter(GizliFiltre())
    kok = logging.getLogger()
    kok.addHandler(isleyici)
    try:
        h = _hesap(api, "musteri@gizlifirma.com")
        _profesyonel(db_ortami, "musteri@gizlifirma.com")
        api.post("/auth/giris", json={"eposta": "musteri@gizlifirma.com", "sifre": "YanlisParola-123"})
        api.post("/satici/baglanti", json={"satici_id": "777", "api_anahtari": "APIKEY-COK-GIZLI", "api_sirri": "SECRET-COK-GIZLI"}, headers=h)
        logging.getLogger("deneme").warning("istemci hatası api_key=APIKEY-COK-GIZLI musteri@gizlifirma.com",
                                            extra={"api_sirri": "SECRET-COK-GIZLI"})
    finally:
        kok.removeHandler(isleyici)
    cikti = tampon.getvalue()
    assert cikti  # gerçekten log üretildi
    for gizli in ["APIKEY-COK-GIZLI", "SECRET-COK-GIZLI", "musteri@gizlifirma.com", "YanlisParola-123", h["Authorization"][7:]]:
        assert gizli not in cikti, gizli


# ------------------------------------------------------------------ LLM kota ve kullanım
class _SahteLLM:
    def __init__(self, hata=False):
        self.hata, self.cagri = hata, 0

    def post(self, url, **kw):
        self.cagri += 1
        if self.hata:
            raise ConnectionError("x-api-key=sk-ant-gizli zaman aşımı")

        class R:
            def raise_for_status(self): pass
            def json(self): return {"content": [{"type": "text", "text": "Öneri"}], "usage": {"input_tokens": 1200, "output_tokens": 300}}
        return R()


def test_llm_kota_token_maliyet_ve_hata(db_ortami, monkeypatch):
    from dermaai import config
    from dermaai.services import accounts, analysis, ingestion, llm_usage, plans
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setenv("LLM_GIRIS_USD_MTOK", "3")
    monkeypatch.setenv("LLM_CIKIS_USD_MTOK", "15")
    config.ayarlar.cache_clear()
    with db_ortami.oturum() as s:
        ingestion.eski_veriyi_aktar(s, ESKI)
        k = accounts.kayit(s, "A", "a@a.com", "cok-guclu-parola-1")
        df = analysis.veri(s, None, k.organizasyon_id, "demo")
        with pytest.raises(plans.PlanLimitiAsildi):  # Starter: dil modeli yok
            analysis.danisman(s, df, k.organizasyon_id, k.id, llm=True, mod="demo", oturum_http=_SahteLLM())
        plana_gecir(s, k)
        r = analysis.danisman(s, df, k.organizasyon_id, k.id, llm=True, mod="demo", oturum_http=_SahteLLM())
        assert r["llm"] == "Öneri"
        oz = llm_usage.ozet(s, k.organizasyon_id)["durumlar"]["basarili"]
        assert oz["cagri"] == 1 and oz["giris_token"] == 1200 and oz["maliyet_usd"] == pytest.approx(0.0081)
        r2 = analysis.danisman(s, df, k.organizasyon_id, k.id, llm=True, mod="demo", oturum_http=_SahteLLM(hata=True))
        assert r2["llm"] is None and "yanıt vermiyor" in r2["llm_hata"]
        from dermaai.db.models import LlmKullanim
        hatali = s.query(LlmKullanim).filter_by(durum="hata").one()
        assert hatali.hata == "ConnectionError" and "sk-ant" not in (hatali.hata or "")
    config.ayarlar.cache_clear()


def test_llm_veri_yoksa_cagrilmaz(db_ortami, monkeypatch):
    import pandas as pd
    from dermaai import config
    from dermaai.services import accounts, analysis
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    config.ayarlar.cache_clear()
    llm = _SahteLLM()
    with db_ortami.oturum() as s:
        k = accounts.kayit(s, "A", "a@a.com", "cok-guclu-parola-1")
        plana_gecir(s, k)
        r = analysis.danisman(s, pd.DataFrame(), k.organizasyon_id, k.id, llm=True, oturum_http=llm)
    assert r["veri_yok"] and llm.cagri == 0 and "çağrılmadı" in r["llm_hata"]
    config.ayarlar.cache_clear()


def test_llm_aylik_kota_asilinca_durur(db_ortami, monkeypatch):
    from dermaai.services import accounts, llm_usage, plans
    with db_ortami.oturum() as s:
        k = accounts.kayit(s, "A", "a@a.com", "cok-guclu-parola-1")
        plana_gecir(s, k)
        for _ in range(plans.PLANLAR["profesyonel"].llm_aylik):
            llm_usage.kaydet(s, k.organizasyon_id, k.id, "m", "basarili", 1, 1)
        with pytest.raises(plans.PlanLimitiAsildi):
            llm_usage.kota_kontrol(s, k.organizasyon)
