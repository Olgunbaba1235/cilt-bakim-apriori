"""API (FastAPI TestClient) ve arayüz duman testleri (Streamlit AppTest). Bağımlılık yoksa atlanır."""
from __future__ import annotations

import io

import pytest

from .conftest import ESKI


@pytest.fixture
def api(db_ortami):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from dermaai.api.main import app
    from dermaai.services import ingestion
    with db_ortami.oturum() as s:
        ingestion.eski_veriyi_aktar(s, ESKI)
    return TestClient(app)


def _token(api, eposta="sahip@ornek.com"):
    r = api.post("/auth/kayit", json={"organizasyon": "Test", "eposta": eposta, "sifre": "cok-guclu-parola-1"})
    assert r.status_code == 201, r.text
    t = api.post("/auth/giris", json={"eposta": eposta, "sifre": "cok-guclu-parola-1"}).json()["access_token"]
    return {"Authorization": f"Bearer {t}"}


def test_saglik_ve_kimliksiz_erisim(api):
    assert api.get("/saglik").json()["durum"] == "ok"
    assert api.get("/analiz/genel").status_code == 401
    assert api.get("/analiz/genel", headers={"Authorization": "Bearer bozuk"}).status_code == 401


def test_analiz_uc_noktalari(api):
    h = _token(api)
    g = api.get("/analiz/genel", headers=h).json()
    assert g["urun"] > 0 and isinstance(g["bolge_ozeti"], list)
    k = api.get("/analiz/kategori", headers=h).json()
    assert {"ozet", "firsat", "icerik", "kampanya"} <= set(k)
    y = api.get("/analiz/yz", headers=h).json()
    assert y["regresyon"]["yeterli"] and "sepeti değildir" in y["apriori_meta"]["tur"]
    assert api.get("/analiz/kategori", params={"grup": "kotu"}, headers=h).status_code == 422
    assert api.get("/veri/kaynak", headers=h).json()["robots_uyumlu"] is False


def test_rapor_ve_plan_kisitlari(api):
    h = _token(api)
    x = api.get("/rapor", params={"bicim": "xlsx"}, headers=h)
    assert x.status_code == 200 and x.content[:2] == b"PK"
    assert api.get("/rapor", params={"bicim": "pdf"}, headers=h).status_code == 402  # Başlangıç planı
    assert api.post("/plan/profesyonel", headers=h).status_code == 200
    p = api.get("/rapor", params={"bicim": "pdf"}, headers=h)
    assert p.status_code == 200 and p.content[:4] == b"%PDF"


def test_takip_alarm_ve_demo(api):
    h = _token(api)
    urun = api.get("/urunler", params={"limit": 1}, headers=h).json()[0]
    assert api.post("/takip", json={"tur": "marka", "referans": urun["marka"]}, headers=h).status_code == 201
    assert api.post("/alarmlar", json={"urun_id": urun["urun_id"], "kural": "yuzde_dusus", "esik": 10}, headers=h).status_code == 201
    assert api.post("/alarmlar", json={"urun_id": urun["urun_id"], "kural": "bilinmeyen", "esik": 10}, headers=h).status_code == 400
    assert len(api.get("/alarmlar", headers=h).json()) == 1
    assert api.post("/demo-talebi", json={"ad_soyad": "Ayşe Y", "eposta": "ayse@firma.com"}).status_code == 201
    assert api.post("/demo-talebi", json={"ad_soyad": "Ayşe Y", "eposta": "gecersiz"}).status_code == 400


def test_kamu_tarama_yetki_ve_kapali(api):
    h = _token(api)
    r = api.post("/taramalar/kamu", headers=h)
    assert r.status_code == 400 and "kapalı" in r.json()["detail"]


GORUNUMLER = ["pazar.genel_bakis", "pazar.urun_analizi", "pazar.kategori_analizi", "pazar.rakip_marka", "zeka.yz_merkezi",
              "zeka.fiyat_kampanya", "operasyon.veri_toplama", "operasyon.veri_kalite", "operasyon.gorsellestirme",
              "operasyon.raporlama", "operasyon.hesap"]


@pytest.fixture
def ui_veri(db_ortami):
    pytest.importorskip("streamlit")
    from dermaai.services import accounts, ingestion
    with db_ortami.oturum() as s:
        ingestion.eski_veriyi_aktar(s, ESKI)
        accounts.kayit(s, "Test", "ui@ornek.com", "cok-guclu-parola-1", plan_kodu="profesyonel")
    return db_ortami


def test_arayuz_giris_ekrani(ui_veri):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file("../dermaai/ui/app.py", default_timeout=120).run()
    assert not at.exception, at.exception
    at.text_input[0].input("ui@ornek.com")
    at.text_input[1].input("cok-guclu-parola-1")
    at.button[0].click().run()
    assert not at.exception, at.exception
    assert at.session_state["girisli"] is True


def _sayfa(gorunum: str):
    import streamlit as st
    from dermaai.ui.client import YerelIstemci
    from dermaai.ui.views import operasyon, pazar, zeka
    if "istemci" not in st.session_state:
        i = YerelIstemci()
        i.giris("ui@ornek.com", "cok-guclu-parola-1")
        st.session_state["istemci"] = i
    modul, ad = gorunum.split(".")
    getattr({"pazar": pazar, "zeka": zeka, "operasyon": operasyon}[modul], ad)()


@pytest.mark.parametrize("gorunum", GORUNUMLER)
def test_arayuz_sayfalari_hatasiz_calisir(ui_veri, gorunum):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_function(_sayfa, args=(gorunum,), default_timeout=180).run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]
