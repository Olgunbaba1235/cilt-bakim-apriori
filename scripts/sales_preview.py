"""İzole SQLite satış önizleme API'si (yalnız sentetik veri; tarayıcı testi içindir).

Kullanım: python -m scripts.sales_preview <sqlite-dosyası> [port]
Sentetik hesap: sales-preview@example.invalid / parola SALES_PREVIEW_PASSWORD ortam değişkeni (zorunlu).
Veri gerçek değildir: Starter yerine Professional plan test akışıyla açılır, sipariş satırları rastgele-sabit tohumludur.
"""
from __future__ import annotations

import datetime as dt
import os
import random
import sys
from pathlib import Path

dosya = Path(sys.argv[1]).resolve()
port = int(sys.argv[2]) if len(sys.argv) > 2 else 18010
parola = os.environ["SALES_PREVIEW_PASSWORD"]
os.environ.update(DATABASE_URL=f"sqlite:///{dosya}", DERMAAI_ENV="development", SCAN_MIN_PRODUCTS="100")
os.environ.setdefault("DERMAAI_MARKET_API_CUSTOMER_SOURCES", "roketfy")   # yalnız bu sentetik önizlemede; gözlem de sentetiktir
os.environ.setdefault("SECRET_KEY", "sales-preview-" + "x" * 40)
if not os.environ.get("FERNET_KEY"):
    from cryptography.fernet import Fernet
    os.environ["FERNET_KEY"] = Fernet.generate_key().decode()

import uvicorn  # noqa: E402

from dermaai.db import session as dbs  # noqa: E402
from dermaai.db.models import PazarApiEslesmesi, PazarApiGozlemi, SaticiHarcamasi, SaticiMaliyeti, SaticiSiparisSatiri  # noqa: E402
from dermaai.services import accounts, billing  # noqa: E402

if not dosya.exists():
    dbs.tablolari_olustur()
    rnd = random.Random(7)
    with dbs.oturum() as s:
        k = accounts.kayit(s, "Sentetik Satıcı", "sales-preview@example.invalid", parola)
        r = billing.plan_talebi(s, k, "profesyonel")
        billing.odeme_onayla(s, r["referans"])
        bitis = dt.datetime.now(dt.timezone.utc)
        k_org = k.organizasyon_id
        urunler = {"SENT-ZARAR": ("Sentetik Nemlendirici 50 ml", 90), "SENT-IYI": ("Sentetik Serum 30 ml", 220), "SENT-STOK": ("Sentetik Güneş Kremi 100 ml", 160)}
        no = 0
        for barkod, (ad, fiyat) in urunler.items():
            for gun in range(27):
                for _ in range(2 if barkod != "SENT-IYI" or gun < 14 else 4):
                    no += 1
                    s.add(SaticiSiparisSatiri(organizasyon_id=k.organizasyon_id, siparis_no=f"S{no}", paket_id=f"P{no}", barkod=barkod,
                                              urun_adi=ad, durum="returned" if rnd.random() < 0.05 else "delivered",
                                              siparis_tarihi=bitis - dt.timedelta(days=gun, hours=1), adet=1, birim_fiyat=fiyat,
                                              satir_tutari=fiyat, indirim=0))
        s.add_all([SaticiMaliyeti(organizasyon_id=k.organizasyon_id, barkod="SENT-ZARAR", maliyet=100, kargo=15, stok=500),
                   SaticiMaliyeti(organizasyon_id=k.organizasyon_id, barkod="SENT-IYI", maliyet=60, stok=300),
                   SaticiMaliyeti(organizasyon_id=k.organizasyon_id, barkod="SENT-STOK", maliyet=50, stok=20)])
        bugun = dt.date.today()
        # Kalibrasyon örneği: 14 hafta, her 50 TL reklam ≈ +1 sipariş (gerçek μ ≈ 2 TL net gelir / TL), sentetik
        harcamalar = [200, 600, 300, 800, 250, 700, 400, 900, 350, 650, 450, 850, 500, 750]
        for hi, h in enumerate(harcamalar):
            yeni = len(harcamalar) - 1 - hi
            for j in range(10 + round(h / 50)):
                no += 1
                s.add(SaticiSiparisSatiri(organizasyon_id=k_org, siparis_no=f"K{no}", paket_id=f"KP{no}", barkod="SENT-KALIBRE", urun_adi="Sentetik Kalibre Krem",
                                          durum="delivered", siparis_tarihi=bitis - dt.timedelta(days=7 * yeni + j % 6, hours=1), adet=1, birim_fiyat=120, satir_tutari=120, indirim=0))
            s.add(SaticiHarcamasi(organizasyon_id=k_org, barkod="SENT-KALIBRE", tur="reklam", bas=bugun - dt.timedelta(days=7 * yeni + 6), bit=bugun - dt.timedelta(days=7 * yeni), harcama=float(h)))
        s.add(SaticiMaliyeti(organizasyon_id=k_org, barkod="SENT-KALIBRE", maliyet=20, stok=5000))
        for barkod, tutar in (("SENT-ZARAR", 300.0), ("SENT-IYI", 600.0), ("SENT-STOK", 400.0)):   # sentetik reklam harcaması
            s.add(SaticiHarcamasi(organizasyon_id=k.organizasyon_id, barkod=barkod, tur="reklam", bas=bugun - dt.timedelta(days=27), bit=bugun, harcama=tutar))
        s.add(PazarApiGozlemi(kaynak="roketfy", urun_anahtari="ad:sentetik-serum", zaman=bitis - dt.timedelta(days=1), fiyat=260.0, ad="Sentetik Serum 30ml",
                              marka="Sentetik", istek_kimligi="sentetik", kalite="ok", kampanyalar=[]))
        s.add(PazarApiEslesmesi(organizasyon_id=k.organizasyon_id, barkod="SENT-IYI", kaynak="roketfy", urun_anahtari="ad:sentetik-serum",
                                guven=0.8, tur="olasi", onayli=False))
        s.commit()

from dermaai.api.main import app  # noqa: E402

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
