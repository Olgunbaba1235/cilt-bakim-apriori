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
    assert api.get("/satis/ozet", headers=b).status_code == 402  # Starter: satış analitiği yok
    _profesyonel(db_ortami, "b@firma-b.com")
    assert api.get("/satis/ozet", headers=b).json()["urunler"] == []
    assert senkron in [t["id"] for t in api.get("/taramalar", headers=a).json()]
    assert senkron not in [t["id"] for t in api.get("/taramalar", headers=b).json()]
    assert api.get(f"/taramalar/{senkron}", headers=b).status_code == 404
    assert api.get(f"/taramalar/{senkron}", headers=a).status_code == 200
    saglayicilar = {p["kod"]: p for p in api.get("/veri/saglayicilar", headers=b).json()}
    assert not saglayicilar["trendyol_seller_api"]["hazir"]
    assert api.get("/urunler", params={"mod": "gercek"}, headers=b).status_code == 404
    assert api.get("/rapor", params={"mod": "gercek"}, headers=b).status_code == 404
    rapor = api.get("/rapor", params={"mod": "demo"}, headers=b)
    assert rapor.status_code == 200
    from openpyxl import load_workbook
    with io.BytesIO(rapor.content) as dosya:
        kitap = load_workbook(dosya, read_only=True)
        try:
            degerler = {str(hucre) for sayfa in kitap for satir in sayfa.values for hucre in satir}
            assert not {"Krem", "Serum"} & degerler
        finally:
            kitap.close()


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
            def json(self): return {"content": [{"type": "text", "text": '{"kanit":[1]}'}], "usage": {"input_tokens": 1200, "output_tokens": 300}}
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
        assert r["llm"].startswith("[1] ") and "Tarama #" in r["llm"]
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


def test_maliyet_ve_aksiyon_tenant_izolasyonu_ve_plan(api, db_ortami):
    a, b = _hesap(api, "a@firma-a.com", "Firma A"), _hesap(api, "b@firma-b.com", "Firma B")
    satir = {"satirlar": [{"barkod": "111", "maliyet": 50, "stok": 3}, {"barkod": "111", "maliyet": 55, "stok": 4}]}
    assert api.post("/satis/maliyet", json=satir, headers=a).status_code == 402      # Starter: yok
    assert api.get("/satis/aksiyon", headers=a).status_code == 402
    _profesyonel(db_ortami, "a@firma-a.com")
    _profesyonel(db_ortami, "b@firma-b.com")
    r = api.post("/satis/maliyet", json=satir, headers=a)
    assert r.status_code == 200 and r.json()["eklenen"] == 1 and r.json()["tekrar_eden_barkod"] == 1
    api.post("/satis/maliyet", json={"satirlar": [{"barkod": "111", "maliyet": 60}]}, headers=a)
    kayit = api.get("/satis/maliyet", headers=a).json()["satirlar"]
    assert len(kayit) == 1 and kayit[0]["maliyet"] == 60 and kayit[0]["stok"] is None
    assert api.get("/satis/maliyet", headers=b).json()["satirlar"] == []              # başka kuruluş göremez
    assert api.post("/satis/maliyet", json={"satirlar": [{"barkod": "x", "maliyet": -1}]}, headers=a).status_code == 422
    # sipariş yoksa sonuç uydurulmaz
    g = api.get("/satis/aksiyon", headers=a).json()
    assert g["yeterli"] is False and g["aksiyonlar"] == []


def test_harcama_ve_eslesme_uclari_plan_tenant_ve_dogrulama(api, db_ortami, monkeypatch):
    monkeypatch.setenv("DERMAAI_MARKET_API_CUSTOMER_SOURCES", "roketfy")
    a, b = _hesap(api, "a@firma-a.com", "Firma A"), _hesap(api, "b@firma-b.com", "Firma B")
    satir = {"satirlar": [{"barkod": "111", "tur": "reklam", "bas": "2026-11-01", "bit": "2026-11-30", "harcama": 500}]}
    assert api.post("/satis/harcama", json=satir, headers=a).status_code == 402      # Starter: yok
    assert api.get("/satis/harcama", headers=a).status_code == 402 and api.get("/satis/eslesme", headers=a).status_code == 402
    _profesyonel(db_ortami, "a@firma-a.com")
    _profesyonel(db_ortami, "b@firma-b.com")
    assert api.post("/satis/harcama", json=satir, headers=a).json()["eklenen"] == 1
    assert api.post("/satis/harcama", json={"satirlar": [{**satir["satirlar"][0], "harcama": 700}]}, headers=a).json()["guncellenen"] == 1
    assert [x["harcama"] for x in api.get("/satis/harcama", headers=a).json()["satirlar"]] == [700.0]
    assert api.get("/satis/harcama", headers=b).json()["satirlar"] == []              # başka kuruluş göremez
    for kotu in ({**satir["satirlar"][0], "tur": "diger"}, {**satir["satirlar"][0], "harcama": -1},
                 {**satir["satirlar"][0], "bit": "2026-10-01"}):
        assert api.post("/satis/harcama", json={"satirlar": [kotu]}, headers=a).status_code in (400, 422)
    e = api.get("/satis/eslesme", headers=a).json()
    assert e["etkin_kaynaklar"] == ["roketfy"] and e["eslesmeler"] == []
    assert api.post("/satis/eslesme/999", headers=a).status_code == 404
    assert api.post("/satis/eslesme-guncelle", headers=a).status_code == 200


def test_yeni_satici_bos_durumda_sonraki_adimi_gorur(api, db_ortami):
    """Yeni kayıt: veri yokken her uç uydurma sonuç döndürmez ve kullanıcıya sonraki adımı söyler."""
    h = _hesap(api, "yeni@marka.com", "Yeni Marka")
    _profesyonel(db_ortami, "yeni@marka.com")
    a = api.get("/satis/aksiyon", headers=h).json()
    assert a["yeterli"] is False and a["aksiyonlar"] == [] and "bağla" in a["mesaj"]          # sonraki adım: hesabı bağla
    tr = next(x for x in api.get("/veri/saglayicilar", headers=h).json() if x["kod"] == "trendyol_seller_api")
    assert tr["hazir"] is False and any("API anahtarı yok" in e for e in tr["eksikler"])      # bağlantı durumu dürüst
    assert api.get("/satis/maliyet", headers=h).json()["satirlar"] == []                       # maliyet uydurulmaz


def test_dosya_aktarimi_plan_tenant_ve_sinirlar(api, db_ortami):
    a, b = _hesap(api, "a@aktar-a.com", "Aktar A"), _hesap(api, "b@aktar-b.com", "Aktar B")
    maliyet = "barkod;maliyet\nKREM;40\n".encode()
    q = {"tur": "maliyet", "dosya": "m.csv", "islem": "uygula"}
    assert api.post("/satis/aktar", params=q, content=maliyet, headers=a).status_code == 402          # Starter: yok
    _profesyonel(db_ortami, "a@aktar-a.com")
    _profesyonel(db_ortami, "b@aktar-b.com")
    assert api.post("/satis/aktar", params={**q, "islem": "onizle"}, content=maliyet, headers=a).json()["yazildi"] is False
    assert api.get("/satis/maliyet", headers=a).json()["satirlar"] == []                              # önizleme yazmadı
    r = api.post("/satis/aktar", params=q, content=maliyet, headers=a)
    assert r.status_code == 200 and r.json()["sonuc"]["eklenen"] == 1
    assert len(api.get("/satis/maliyet", headers=a).json()["satirlar"]) == 1
    assert api.get("/satis/maliyet", headers=b).json()["satirlar"] == []                              # başka kuruluş göremez
    assert api.post("/satis/aktar", params={**q, "tur": "x"}, content=maliyet, headers=a).status_code == 422
    assert api.post("/satis/aktar", params={**q, "dosya": "m.exe"}, content=maliyet, headers=a).status_code == 422
    assert api.post("/satis/aktar", params={**q, "eslesme": "[1]"}, content=maliyet, headers=a).status_code == 422
    assert api.post("/satis/aktar", params=q, content=b"x" * (5 * 1024 * 1024 + 1), headers=a).status_code == 413
    assert api.post("/satis/aktar", params=q, content=maliyet).status_code in (401, 403)              # kimlik doğrulamasız
    t = api.get("/satis/sablon/siparis", headers=a)
    assert t.status_code == 200 and t.text.lstrip("﻿").startswith("siparis_no;") and api.get("/satis/sablon/yok", headers=a).status_code == 404


def test_dosya_aktarim_tarama_kaydi_baska_kurulusa_gorunmez(api, db_ortami):
    """Regresyon (bağımsız denetim, kritik): `seller_file` tarama kayıtları (dosya adı, sayılar) başka kuruluşlara /taramalar'dan sızıyordu."""
    a, b = _hesap(api, "a@sizinti-a.com", "Sizinti A"), _hesap(api, "b@sizinti-b.com", "Sizinti B")
    _profesyonel(db_ortami, "a@sizinti-a.com")
    r = api.post("/satis/aktar", params={"tur": "maliyet", "dosya": "gizli-musteri-adi.csv", "islem": "uygula"}, content="barkod;maliyet\nKREM;40\n".encode(), headers=a)
    tid = r.json()["tarama_id"]
    assert any(t["id"] == tid for t in api.get("/taramalar", headers=a).json())                 # sahibi görür
    assert api.get("/taramalar", headers=b).json() == [] or all(t["id"] != tid for t in api.get("/taramalar", headers=b).json())
    assert api.get(f"/taramalar/{tid}", headers=b).status_code == 404                           # başkası detayı da göremez
    assert "gizli-musteri-adi" not in api.get("/taramalar", headers=b).text


def test_dosya_aktarimi_agir_istek_yuvasi_dolunca_429_ve_yuva_serbest_birakilir(api, db_ortami):
    from dermaai.api import main as m
    h = _hesap(api, "a@yuva.com", "Yuva A")
    _profesyonel(db_ortami, "a@yuva.com")
    q = {"tur": "maliyet", "dosya": "m.csv", "islem": "onizle"}
    icerik = "barkod;maliyet\nKREM;40\n".encode()
    tutulan = [m._agir_istek.acquire(blocking=False) for _ in range(2)]            # tüm ağır-istek yuvalarını doldur
    try:
        assert all(tutulan)
        r = api.post("/satis/aktar", params=q, content=icerik, headers=h)
        assert r.status_code == 429 and r.headers.get("Retry-After") == "5"
    finally:
        for t in tutulan:
            if t:
                m._agir_istek.release()
    assert api.post("/satis/aktar", params=q, content=icerik, headers=h).status_code == 200
    assert m._agir_istek.acquire(blocking=False) and m._agir_istek.acquire(blocking=False)   # işlem sonrası yuva sızıntısı yok
    m._agir_istek.release(); m._agir_istek.release()


def test_aksiyon_karari_api_yetki_dogrulama(api, db_ortami):
    h = _hesap(api, "a@aksiyon-api.com", "Aksiyon Api")
    govde = {"anahtar": "zarar:X", "durum": "reddedildi"}
    assert api.post("/satis/aksiyon-karar", json=govde, headers=h).status_code in (402, 403)       # Starter planda yok
    _profesyonel(db_ortami, "a@aksiyon-api.com")
    assert api.post("/satis/aksiyon-karar", json={"anahtar": "zarar:X", "durum": "sil"}, headers=h).status_code == 422
    assert api.post("/satis/aksiyon-karar", json=govde, headers=h).status_code == 404               # güncel öneri yok
    assert api.post("/satis/aksiyon-karar", json=govde).status_code == 401
    assert api.get("/satis/aksiyon-gecmis", params={"anahtar": "zarar:X"}, headers=h).status_code == 200


def test_kar_dokumu_api_yetki_ve_dogrulama(api, db_ortami):
    h = _hesap(api, "a@dokum.com", "Dokum Api")
    assert api.get("/satis/kar-dokumu", headers=h).status_code in (402, 403)                          # Starter planda yok
    _profesyonel(db_ortami, "a@dokum.com")
    r = api.get("/satis/kar-dokumu", headers=h)
    assert r.status_code == 200 and r.json()["yeterli"] is False                                       # veri yok → uydurma sonuç yok
    assert api.get("/satis/kar-dokumu", params={"genel_gider": -5}, headers=h).status_code == 422
    assert api.get("/satis/kar-dokumu", params={"genel_gider": 10, "dagitim": "rastgele"}, headers=h).status_code == 422
    assert api.get("/satis/kar-dokumu").status_code == 401


def test_veri_baglanti_merkezi_ve_hakedis_ucu_yetki_ve_sir_sizdirmaz(api, db_ortami, monkeypatch):
    monkeypatch.setenv("MAVIAPI_API_KEY", "GIZLI-ANAHTAR-XYZ")
    monkeypatch.setenv("MAVIAPI_MONTHLY_CREDITS", "20")
    h = _hesap(api, "a@merkez-api.com", "Merkez Api")
    assert api.get("/veri/baglanti-merkezi").status_code == 401
    r = api.get("/veri/baglanti-merkezi", headers=h)
    assert r.status_code == 200 and "GIZLI-ANAHTAR-XYZ" not in r.text
    o = r.json()
    assert o["katalog"]["var"] is False and not any(a["kullanilabilir"] for a in o["analizler"])
    mavi = next(x for x in o["kaynaklar"] if x["kod"] == "maviapi")
    assert mavi["hazir"] is False and mavi["kredi"]["aylik_sinir"] == 20
    assert api.post("/satici/hakedis-mutabakat", headers=h).status_code in (402, 403)                # Starter planda yok
    assert api.post("/satici/hakedis-mutabakat").status_code == 401
    _profesyonel(db_ortami, "a@merkez-api.com")
    assert api.post("/satici/hakedis-mutabakat", headers=h).status_code in (400, 404, 409, 422)      # bağlantı yoksa istek yok
    assert api.post("/satici/hakedis-mutabakat", params={"gun": 99}, headers=h).status_code == 422
