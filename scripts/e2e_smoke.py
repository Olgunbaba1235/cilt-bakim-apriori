"""Docker Compose yığını üzerinde uçtan uca duman testi (gerçek PostgreSQL, API, arayüz, nginx).

Kullanım: docker compose up -d --build && python scripts/e2e_smoke.py
Her adım ayrı raporlanır; biri başarısız olursa çıkış kodu 1 olur.
"""
from __future__ import annotations

import os
import sys
import time
import uuid

import requests

API = os.getenv("E2E_API", "http://localhost:8000")
UI = os.getenv("E2E_UI", "http://localhost:8501")
LANDING = os.getenv("E2E_LANDING", "http://localhost:8080")
sonuclar: list[tuple[str, bool, str]] = []


def adim(ad):
    def sar(fn):
        try:
            fn()
            sonuclar.append((ad, True, ""))
        except Exception as e:
            sonuclar.append((ad, False, f"{type(e).__name__}: {e}"))
        return fn
    return sar


def bekle(url, sure=180):
    son = time.time() + sure
    while time.time() < son:
        try:
            if requests.get(url, timeout=5).status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(3)
    raise TimeoutError(url)


bekle(f"{API}/hazir")
bekle(f"{UI}/_stcore/health")
bekle(f"{LANDING}/healthz")


@adim("API hazırlık: veritabanı + şema sürümü")
def _():
    r = requests.get(f"{API}/hazir", timeout=10).json()
    assert r["veritabani"] == "ok" and r["sema_surumu"] == "0016", r
    assert r["hiz_siniri"] == "redis" and r["redis"] == "ok", r


@adim("Landing sayfası ve API vekili (/api/planlar)")
def _():
    assert "DermaAI" in requests.get(LANDING, timeout=10).text
    p = requests.get(f"{LANDING}/api/planlar", timeout=10).json()
    assert {x["kod"] for x in p} == {"baslangic", "profesyonel", "kurumsal"}
    assert requests.get(f"{LANDING}/api/kullanicilar", timeout=10).status_code == 404  # vekil yalnız iki ucu açar


@adim("Demo talep formu → backend")
def _():
    r = requests.post(f"{LANDING}/api/demo-talebi", json={"ad_soyad": "E2E Test", "eposta": "e2e@ornek.com",
                                                          "sirket": "Test"}, timeout=10)
    assert r.status_code == 201 and r.json()["id"], r.text


eposta = f"e2e-{uuid.uuid4().hex[:8]}@ornek.com"
basliklar: dict = {}


@adim("Kayıt ve giriş (Starter denemesi)")
def _():
    assert requests.post(f"{API}/auth/kayit", json={"organizasyon": "E2E", "eposta": eposta, "sifre": "cok-guclu-parola-1"},
                         timeout=10).status_code == 201
    t = requests.post(f"{API}/auth/giris", json={"eposta": eposta, "sifre": "cok-guclu-parola-1"}, timeout=10).json()
    basliklar["Authorization"] = f"Bearer {t['access_token']}"
    assert requests.get(f"{API}/ben", headers=basliklar, timeout=10).json()["organizasyon"]["etkin_plan"] == "baslangic"


@adim("Gerçek modda veri yok (karantina ticari analize girmez), demo modda var")
def _():
    assert requests.get(f"{API}/analiz/genel", headers=basliklar, timeout=30).status_code == 404
    g = requests.get(f"{API}/analiz/genel", params={"mod": "demo"}, headers=basliklar, timeout=60).json()
    assert g["urun"] > 0


@adim("Kendi kendine ücretli plan yetkisi alınamaz")
def _():
    r = requests.post(f"{API}/abonelik/talep", json={"plan_kodu": "kurumsal"}, headers=basliklar, timeout=10)
    assert r.status_code == 202
    assert requests.get(f"{API}/ben", headers=basliklar, timeout=10).json()["organizasyon"]["etkin_plan"] == "baslangic"
    assert requests.get(f"{API}/rapor", params={"bicim": "pdf", "mod": "demo"}, headers=basliklar, timeout=60).status_code == 402


@adim("Excel raporu")
def _():
    r = requests.get(f"{API}/rapor", params={"bicim": "xlsx", "mod": "demo"}, headers=basliklar, timeout=120)
    assert r.status_code == 200 and r.content[:2] == b"PK"


@adim("Kimliksiz erişim reddedilir")
def _():
    assert requests.get(f"{API}/takip", timeout=10).status_code == 401


@adim("Veri kaynakları: API anahtarı yokluğu açıkça bildiriliyor")
def _():
    k = {x["kod"]: x for x in requests.get(f"{API}/veri/saglayicilar", headers=basliklar, timeout=10).json()}
    assert k["trendyol_seller_api"]["hazir"] is False
    assert any("API anahtarı yok" in e for e in k["trendyol_seller_api"]["eksikler"])


@adim("Uydurma X-Forwarded-For ile giriş hız sınırı aşılamıyor (Redis)")
def _():
    kodlar = [requests.post(f"{API}/auth/giris", json={"eposta": "yok@ornek.com", "sifre": "yanlis-parola-1"},
                            headers={"X-Forwarded-For": f"10.9.{i}.1"}, timeout=10).status_code for i in range(15)]
    assert 429 in kodlar, kodlar


@adim("Arayüz giriş sayfası yükleniyor")
def _():
    assert requests.get(UI, timeout=10).status_code == 200


for ad, ok, not_ in sonuclar:
    print(f"{'✔' if ok else '✘'} {ad}" + (f"  → {not_}" if not_ else ""))
sys.exit(0 if all(ok for _, ok, _ in sonuclar) else 1)
