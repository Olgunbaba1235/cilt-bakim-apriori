"""API (FastAPI TestClient) ve arayüz (Streamlit AppTest) — gerçek bağımlılıklarla; yoksa atlanır."""
from __future__ import annotations

import pytest

from .conftest import ESKI, plana_gecir

pytestmark = pytest.mark.entegrasyon


@pytest.fixture
def api(db_ortami):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from dermaai.api.main import app, hiz
    from dermaai.services import ingestion
    hiz.sifirla()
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


def test_gercek_modda_veri_yoksa_404_demo_modunda_var(api):
    h = _token(api)
    r = api.get("/analiz/genel", headers=h)
    assert r.status_code == 404 and "Demo" in r.json()["detail"]
    assert api.get("/veri/kaynak", headers=h).json() is None
    g = api.get("/analiz/genel", params={"mod": "demo"}, headers=h).json()
    assert g["urun"] > 0 and isinstance(g["bolge_ozeti"], list)
    assert api.get("/veri/kaynak", params={"mod": "demo"}, headers=h).json()["karantina"] is True
    assert api.get("/analiz/genel", params={"mod": "her_ikisi"}, headers=h).status_code == 422


def test_analiz_uc_noktalari(api):
    h = _token(api)
    p = {"mod": "demo"}
    k = api.get("/analiz/kategori", params=p, headers=h).json()
    assert {"ozet", "firsat", "icerik", "kampanya"} <= set(k)
    assert k["yontem_surumleri"]["rekabet"] and k["kapsam"]["kaynak"]["karantina"]
    unit = api.get("/analiz/birim-fiyat", params={**p, "birim": "ml", "limit": 2}, headers=h).json()
    assert len(unit["satirlar"]) == 2 and all(r["birim"] == "ml" for r in unit["satirlar"])
    assert not api.get("/analiz/icerik-trendi", params={**p, "tur": "formulasyon"}, headers=h).json()["yeterli"]
    assert not api.get("/fiyat/endeks", params=p, headers=h).json()["tahmin"]["yeterli"]
    y = api.get("/analiz/yz", params=p, headers=h).json()
    assert y["regresyon"]["yeterli"] and "sepeti değildir" in y["apriori_meta"]["tur"]
    assert y["kapsam"]["mod"] == "demo" and y["kapsam"]["kaynak"]["karantina"] is True
    assert 0 < y["regresyon"]["n"] <= y["kapsam"]["urun"]
    assert api.get("/analiz/kategori", params={**p, "grup": "kotu"}, headers=h).status_code == 422
    d = api.get("/analiz/danisman", params=p, headers=h).json()
    assert d["mod"] == "demo" and d["icgoruler"] and all(i["tur"] in {"ilgi", "satis", "skor", "pazar"} for i in d["icgoruler"])
    assert api.get("/analiz/danisman", params={**p, "llm": True}, headers=h).status_code == 402  # Starter


def test_rapor_ve_plan_kisitlari(api, db_ortami):
    from sqlalchemy import select
    from dermaai.db.models import Kullanici
    h = _token(api)
    x = api.get("/rapor", params={"bicim": "xlsx", "mod": "demo"}, headers=h)
    assert x.status_code == 200 and x.content[:2] == b"PK"
    assert api.get("/rapor", params={"bicim": "pdf", "mod": "demo"}, headers=h).status_code == 402
    with db_ortami.oturum() as s:
        plana_gecir(s, s.scalar(select(Kullanici).where(Kullanici.eposta == "sahip@ornek.com")))
    p = api.get("/rapor", params={"bicim": "pdf", "mod": "demo"}, headers=h)
    assert p.status_code == 200 and p.content[:4] == b"%PDF"


def test_takip_alarm_ve_planlar(api):
    h = _token(api)
    urun = api.get("/urunler", params={"limit": 1, "mod": "demo"}, headers=h).json()[0]
    assert api.post("/takip", json={"tur": "marka", "referans": urun["marka"]}, headers=h).status_code == 201
    assert api.post("/alarmlar", json={"urun_id": urun["urun_id"], "kural": "yuzde_dusus", "esik": 10}, headers=h).status_code == 201
    assert api.post("/alarmlar", json={"urun_id": urun["urun_id"], "kural": "bilinmeyen", "esik": 10}, headers=h).status_code == 400
    assert len(api.get("/alarmlar", headers=h).json()) == 1
    pl = {p["kod"]: p for p in api.get("/planlar").json()}
    assert set(pl) == {"baslangic", "profesyonel", "kurumsal"} and pl["baslangic"]["ad"] == "Starter"


def test_kamu_tarama_kapali(api, monkeypatch):
    h = _token(api)
    assert api.post("/taramalar/kamu", headers=h).status_code == 403  # yeni kayıt olan sahip ortak veriyi değiştiremez
    monkeypatch.setenv("PLATFORM_ADMIN_EMAILS", "sahip@ornek.com")
    r = api.post("/taramalar/kamu", headers=h)
    assert r.status_code == 400 and "kapalı" in r.json()["detail"]


# ------------------------------------------------------------------ arayüz
GORUNUMLER = ["pazar.pazar_ozeti", "pazar.rakip_analizi", "takip.urun_fiyat_takibi", "satis.satis_analitigi",
              "danisman.ai_danisman", "hesap.raporlar", "hesap.hesap_ayarlari"]


@pytest.fixture
def ui_veri(db_ortami):
    pytest.importorskip("streamlit")
    from dermaai.services import accounts, ingestion
    with db_ortami.oturum() as s:
        ingestion.eski_veriyi_aktar(s, ESKI)
        plana_gecir(s, accounts.kayit(s, "Test", "ui@ornek.com", "cok-guclu-parola-1"))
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


def _sayfa(gorunum: str, veri_modu: str):
    import streamlit as st
    from dermaai.ui.client import YerelIstemci
    from dermaai.ui.views import danisman, hesap, pazar, satis, takip
    if "istemci" not in st.session_state:
        i = YerelIstemci()
        i.giris("ui@ornek.com", "cok-guclu-parola-1")
        st.session_state["istemci"] = i
    st.session_state["veri_modu"] = veri_modu
    modul, ad = gorunum.split(".")
    getattr({"pazar": pazar, "takip": takip, "satis": satis, "danisman": danisman, "hesap": hesap}[modul], ad)()


@pytest.mark.parametrize("gorunum", GORUNUMLER)
@pytest.mark.parametrize("veri_modu", ["demo", "gercek"])
def test_arayuz_sayfalari_hatasiz_calisir(ui_veri, gorunum, veri_modu):
    """Demo modunda veriyle, gerçek modda boş durumla her sayfa hatasız açılmalı."""
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_function(_sayfa, args=(gorunum, veri_modu), default_timeout=180).run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]


def test_hesap_liste_yardimcisi_bos_dataframe_kabul_eder():
    """HTTP istemcisi boş listeyi boş DataFrame'e çevirir; Veri kaynakları sekmesi bu yüzden çöküyordu (CI ekran görüntüsü)."""
    pytest.importorskip("streamlit")
    import pandas as pd

    from dermaai.ui.client import _dfler
    from dermaai.ui.views.hesap import _liste

    d = _dfler({"terfi_gerekceleri": [], "kalite": {"sorunlar": []}})
    assert isinstance(d["terfi_gerekceleri"], pd.DataFrame)
    assert _liste(d["terfi_gerekceleri"]) == [] and _liste(d["kalite"]["sorunlar"]) == []
    assert _liste(None) == [] and _liste(["a"]) == ["a"]
    assert _liste(pd.DataFrame({"seviye": ["uyari"], "mesaj": ["m"]})) == [{"seviye": "uyari", "mesaj": "m"}]


def test_karlilik_ve_yorum_sikayet_uclari(api):
    assert api.post("/analiz/karlilik", json={"maliyet": 100}).status_code == 401
    h = _token(api)
    r = api.post("/analiz/karlilik", headers=h, json={"maliyet": 100, "fiyat": 250, "kargo": 20, "reklam": 0.05,
                                                       "rakip_fiyatlari": [200, 230, 260, 300]})
    assert r.status_code == 200, r.text
    g = r.json()
    assert g["mevcut"]["net_kar"] is not None and len(g["duyarlilik"]) == 5
    assert g["oneri"]["durum"] in {"marj_firsati", "premium_firsati", "dar_marj", "fiyat_savasi_riski"}
    assert g["rakip_kaynagi"] == "girdi"
    assert len(g["indirim"]) == 5 and all("basabas_artis_yuzde" in x and "varsayimsal_kar_degisimi_yuzde" not in x for x in g["indirim"])
    e = api.post("/analiz/karlilik", headers=h, json={"maliyet": 100, "fiyat": 250, "esneklik": -2}).json()
    assert "varsayimsal_kar_degisimi_yuzde" in e["indirim"][0]
    assert api.post("/analiz/karlilik", headers=h, json={"maliyet": 100, "fiyat": 250, "esneklik": 2}).status_code == 422
    assert api.post("/analiz/karlilik", headers=h, json={"maliyet": -1}).status_code == 422
    assert api.post("/analiz/karlilik", headers=h, json={"maliyet": 10, "komisyon": 0.9}).status_code == 422
    # katalogdan rakip: gerçek modda veri yok → boş rakip listesi, rakipsiz öneri
    k = api.post("/analiz/karlilik", headers=h, params={"mod": "demo"}, json={"maliyet": 50, "kategori": "Güneş Koruyucu"})
    assert k.status_code in (200, 404) and (k.status_code == 404 or k.json()["oneri"]["durum"])
    y = api.post("/analiz/yorum-sikayet", headers=h, json={"yorumlar": [{"metin": "Tahriş yaptı, kargo geç geldi", "puan": 1}]})
    assert y.status_code == 200 and {t["tema"] for t in y.json()["temalar"]} == {"tahris", "kargo"}
    assert api.post("/analiz/yorum-sikayet", headers=h, json={"yorumlar": [{"metin": "x", "puan": 9}]}).status_code == 422


def test_radar_ucu_yetersiz_gozlemde_durust(api):
    h = _token(api)
    r = api.get("/analiz/radar", params={"mod": "demo"}, headers=h)
    assert r.status_code == 200, r.text
    g = r.json()
    assert g["yeterli"] is False and g["bildirimler"] == []       # demo arşivi tek gözlem
    assert api.get("/analiz/radar").status_code == 401


def test_lansman_ve_formul_uclari(api):
    h = _token(api)
    p = {"mod": "demo"}
    kat = api.get("/urunler/kategoriler", params=p, headers=h).json()
    kategori = kat[0] if isinstance(kat[0], str) else list(kat[0].values())[0]
    yorum = [{"metin": "Cildimi tahriş etti", "puan": 1}] * 6 + [{"metin": "Harika", "puan": 5}] * 30
    r = api.post("/analiz/lansman", params=p, headers=h, json={"maliyet": 40, "fiyat": 200, "kategori": kategori, "yorumlar": yorum,
                                                                "planlanan_inci": ["Aqua", "Glycerin"]})
    assert r.status_code == 200, r.text
    g = r.json()
    assert 0 <= g["skor"] <= 100 and g["bilesenler"]["rekabet"]["puan"] is not None
    assert any(k["seviye"] == "firsat" for k in g["kontrol_listesi"])
    # demo arşivinde lisanslı beyanlı INCI yok → profil yeterli değil, uydurma yok
    pr = api.get("/analiz/formul-profil", params={**p, "kategori_secimi": kategori}, headers=h).json()
    assert pr["yeterli"] is False
    assert api.post("/analiz/lansman", params=p, headers=h, json={"maliyet": 40}).status_code == 422
    u = api.get("/urunler", params={**p, "limit": 1}, headers=h).json()[0]["urun_id"]
    assert api.get("/analiz/formul-benzer", params={**p, "urun_id": u}, headers=h).json()["yeterli"] is False
