"""Arayüz ve landing ekran görüntüleri (masaüstü + mobil). CI'da Docker yığını ayaktayken çalışır."""
from __future__ import annotations

import os
import uuid

from playwright.sync_api import sync_playwright

UI = os.getenv("E2E_UI", "http://localhost:8501")
LANDING = os.getenv("E2E_LANDING", "http://localhost:8080")
CIKTI = os.getenv("EKRAN_KLASORU", "ekran")
os.makedirs(CIKTI, exist_ok=True)
EPOSTA = f"ekran-{uuid.uuid4().hex[:6]}@ornek.com"


def ui_turu(sayfa, onek):
    sayfa.goto(UI)
    sayfa.get_by_role("tab", name="Ücretsiz deneme (14 gün)").click()
    sayfa.get_by_label("Şirket").fill("Ekran Test A.Ş.")
    sayfa.get_by_label("Ad soyad").fill("Ekran Test")
    sayfa.get_by_label("İş e-postası").fill(f"{onek}-{EPOSTA}")
    sayfa.get_by_label("Parola (en az 10 karakter)").fill("cok-guclu-parola-1")
    sayfa.get_by_role("button", name="Hesap oluştur").click()
    sayfa.wait_for_timeout(6000)
    sayfa.screenshot(path=f"{CIKTI}/{onek}_1_gercek_bos.png", full_page=True)
    sayfa.get_by_text("Demo veri").first.click()
    sayfa.wait_for_timeout(9000)
    sayfa.screenshot(path=f"{CIKTI}/{onek}_2_pazar_demo.png", full_page=True)
    for yol, ad in [("takip", "3_takip"), ("danisman", "4_danisman"), ("hesap", "5_hesap")]:
        sayfa.goto(f"{UI}/{yol}")
        sayfa.wait_for_timeout(8000)
        sayfa.screenshot(path=f"{CIKTI}/{onek}_{ad}.png", full_page=True)


with sync_playwright() as p:
    t = p.chromium.launch()
    masa = t.new_page(viewport={"width": 1440, "height": 900})
    ui_turu(masa, "masaustu")
    mobil = t.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    ui_turu(mobil, "mobil")
    for ad, sayfa in [("masaustu", masa), ("mobil", mobil)]:
        sayfa.goto(LANDING)
        sayfa.wait_for_timeout(1500)
        sayfa.screenshot(path=f"{CIKTI}/landing_{ad}.png", full_page=True)
    t.close()
print("Ekran görüntüleri:", sorted(os.listdir(CIKTI)))
