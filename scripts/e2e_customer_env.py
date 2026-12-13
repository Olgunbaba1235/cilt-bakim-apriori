"""İzole SQLite uçtan uca müşteri senaryosu ortamı (yalnız sentetik; dış API yok).

  python -m scripts.e2e_customer_env serve <sqlite> [port]     boş veritabanıyla API başlatır
  python -m scripts.e2e_customer_env upgrade <sqlite> <eposta>  ödeme sağlayıcısı olmadığı için test hesabını Professional'a geçirir (billing.odeme_onayla)
  python -m scripts.e2e_customer_env weekly <sqlite> <eposta>   zamanlanmış işin yaptığı haftalık raporu bu kuruluş için hazırlar
Gerçek Trendyol/Roketfy/MaviAPI isteği yapılmaz; üçüncü taraf pazar kaynağı kapalıdır."""
from __future__ import annotations

import os
import sys
from pathlib import Path

komut, dosya = sys.argv[1], Path(sys.argv[2]).resolve()
os.environ.update(DATABASE_URL=f"sqlite:///{dosya}", DERMAAI_ENV="development", SCAN_MIN_PRODUCTS="100", DERMAAI_MARKET_API_CUSTOMER_SOURCES="")
os.environ.setdefault("SECRET_KEY", "e2e-customer-" + "x" * 40)
if not os.environ.get("FERNET_KEY"):
    from cryptography.fernet import Fernet
    os.environ["FERNET_KEY"] = Fernet.generate_key().decode()

from sqlalchemy import select  # noqa: E402

from dermaai.db import session as dbs  # noqa: E402
from dermaai.db.models import Kullanici  # noqa: E402
from dermaai.services import billing, weekly_reports  # noqa: E402


def _kullanici(s, eposta):
    return s.scalar(select(Kullanici).where(Kullanici.eposta == eposta.lower()))


if komut == "serve":
    import uvicorn
    from dermaai.api.main import app
    if not dosya.exists():
        dbs.tablolari_olustur()
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[3]) if len(sys.argv) > 3 else 18011, log_level="warning")
elif komut == "upgrade":
    with dbs.oturum() as s:
        k = _kullanici(s, sys.argv[3])
        r = billing.plan_talebi(s, k, "profesyonel")
        billing.odeme_onayla(s, r["referans"])
    print("ok")
elif komut == "weekly":
    with dbs.oturum() as s:
        k = _kullanici(s, sys.argv[3])
        print("hazirlandi" if weekly_reports.hazirla(s, k.organizasyon_id) else "hazirlanmadi")
else:
    raise SystemExit("bilinmeyen komut")
