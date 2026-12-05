"""Komut satırı: python -m dermaai.cli <komut>

  init-db                 Tabloları oluşturur (geliştirme). Üretimde: alembic upgrade head
  import-legacy [yol]     data/legacy altındaki eski taramayı etiketli olarak içe aktarır
  collect-public          Robots uyumlu kamu taraması (TRENDYOL_PUBLIC_COLLECTION_ENABLED=true gerekir)
  sync-seller ORG_ID      Yetkili satıcı API senkronu
  daily                   Yetkili tüm kaynaklar için günlük güncelleme (bir kez)
  worker                  Her gün DAILY_UPDATE_HOUR saatinde `daily` çalıştıran süreç
  create-account          Organizasyon + sahip kullanıcı oluşturur
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import os
import time
from pathlib import Path

from .config import PROJE_KOKU
from .db.session import oturum, tablolari_olustur
from .services import accounts, collection, ingestion

ESKI_VERI = PROJE_KOKU / "data" / "legacy" / "2026-12-04T20-10_trendyol_sst_bestseller.jsonl"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="dermaai")
    alt = ap.add_subparsers(dest="komut", required=True)
    alt.add_parser("init-db")
    p = alt.add_parser("import-legacy")
    p.add_argument("yol", nargs="?", default=str(ESKI_VERI))
    p = alt.add_parser("collect-public")
    p.add_argument("--sayfa", type=int, default=None)
    p = alt.add_parser("sync-seller")
    p.add_argument("org_id", type=int)
    p.add_argument("--gun", type=int, default=30)
    alt.add_parser("daily")
    alt.add_parser("worker")
    p = alt.add_parser("create-account")
    p.add_argument("--organizasyon", required=True)
    p.add_argument("--eposta", required=True)
    p.add_argument("--plan", default="baslangic")
    a = ap.parse_args(argv)

    if a.komut == "init-db":
        tablolari_olustur()
        print("Tablolar hazır.")
    elif a.komut == "import-legacy":
        with oturum() as s:
            t = ingestion.eski_veriyi_aktar(s, Path(a.yol))
            print(f"Tarama #{t.id}: {t.tekil_urun} ürün, terfi={t.terfi} {t.terfi_gerekceleri or ''}")
    elif a.komut == "collect-public":
        with oturum() as s:
            collection.kamu_taramasi(s, sayfa=a.sayfa)
    elif a.komut == "sync-seller":
        with oturum() as s:
            t = collection.satici_senkron(s, a.org_id, a.gun)
            print(f"Tarama #{t.id}: {t.durum}, {t.kayit_sayisi} satır")
    elif a.komut == "daily":
        with oturum() as s:
            collection.gunluk_guncelleme(s)
    elif a.komut == "worker":
        saat = int(os.getenv("DAILY_UPDATE_HOUR", "6"))
        print(f"Günlük güncelleme her gün {saat:02d}:00 (UTC) çalışacak.")
        while True:
            simdi = dt.datetime.now(dt.timezone.utc)
            hedef = simdi.replace(hour=saat, minute=0, second=0, microsecond=0)
            if hedef <= simdi:
                hedef += dt.timedelta(days=1)
            time.sleep((hedef - simdi).total_seconds())
            try:
                with oturum() as s:
                    collection.gunluk_guncelleme(s)
            except Exception as e:  # süreç düşmesin, bir sonraki gün tekrar denesin
                print(f"Günlük güncelleme hatası: {type(e).__name__}: {e}")
    elif a.komut == "create-account":
        sifre = os.getenv("DERMAAI_INITIAL_PASSWORD") or getpass.getpass("Parola (en az 10 karakter): ")
        with oturum() as s:
            k = accounts.kayit(s, a.organizasyon, a.eposta, sifre, plan_kodu=a.plan)
            print(f"Kullanıcı #{k.id} (sahip) ve organizasyon #{k.organizasyon_id} oluşturuldu.")


if __name__ == "__main__":
    main()
