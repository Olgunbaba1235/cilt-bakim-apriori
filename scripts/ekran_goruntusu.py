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
    etiket = sayfa.locator("label").filter(has_text="Demo veri").first
    if not etiket.is_visible():  # mobilde kenar çubuğu kapalıdır
        for secici in ['[data-testid="stExpandSidebarButton"]', '[data-testid="stSidebarCollapsedControl"] button']:
            if sayfa.locator(secici).count():
                sayfa.locator(secici).first.click()
                sayfa.wait_for_timeout(1000)
                break
    etiket.click(timeout=15000)
    sayfa.wait_for_timeout(9000)
    sayfa.screenshot(path=f"{CIKTI}/{onek}_2_pazar_demo.png", full_page=True)
    for yol, ad in [("takip", "3_takip"), ("danisman", "4_danisman"), ("hesap", "5_hesap")]:
        sayfa.goto(f"{UI}/{yol}")
        sayfa.wait_for_timeout(8000)
        sayfa.screenshot(path=f"{CIKTI}/{onek}_{ad}.png", full_page=True)


def guvenli(ad, fn, *a):
    try:
        fn(*a)
    except Exception as e:  # bir görünüm başarısız olsa da diğerleri alınsın
        print(f"[{ad}] ekran görüntüsü alınamadı: {type(e).__name__}: {str(e)[:200]}")


with sync_playwright() as p:
    t = p.chromium.launch()
    masa = t.new_page(viewport={"width": 1440, "height": 900})
    guvenli("masaustu", ui_turu, masa, "masaustu")
    mobil = t.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    guvenli("mobil", ui_turu, mobil, "mobil")
    for ad, sayfa in [("masaustu", masa), ("mobil", mobil)]:
        sayfa.goto(LANDING)
        sayfa.wait_for_timeout(1500)
        sayfa.screenshot(path=f"{CIKTI}/landing_{ad}.png", full_page=True)
    t.close()
print("Ekran görüntüleri:", sorted(os.listdir(CIKTI)))


# Artifact indirilemeyen ortamlar için: küçültülmüş JPEG'leri loga base64 olarak yaz.
if os.getenv("EKRAN_LOGA_YAZ") == "1":
    import base64
    import io

    from PIL import Image
    for ad in sorted(os.listdir(CIKTI)):
        im = Image.open(os.path.join(CIKTI, ad)).convert("RGB")
        genislik = 720 if not ad.startswith("mobil") else 390
        im = im.resize((genislik, int(im.height * genislik / im.width)))
        im = im.crop((0, 0, im.width, min(im.height, 2600)))
        tampon = io.BytesIO()
        im.save(tampon, "JPEG", quality=55)
        print(f"===EKRAN {ad}===")
        veri = base64.b64encode(tampon.getvalue()).decode()
        for i in range(0, len(veri), 4000):
            print("EKRANB64 " + veri[i:i + 4000])
        print(f"===SON {ad}===")
