"""SENTETİK pazar istihbaratı önizlemesi (GERÇEK VERİ DEĞİL): izole SQLite, satıcı hesabı BAĞLANMAMIŞ, kategori yolu/teklif/yorum özeti içeren 3 gözlemlik katalog.
  python -m scripts.mi_preview prepare      → backups/mi-qa/mi.db + parola dosyası (parola ekrana yazılmaz)
  python -m scripts.mi_preview serve [port] → API (varsayılan 18030, yalnız 127.0.0.1). Arayüz: frontend'te DERMAAI_FRONTEND_API=http://127.0.0.1:18030 npm run dev"""
from __future__ import annotations

import csv
import io
import json
import os
import secrets
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
DIZIN = KOK / "backups" / "mi-qa"
DB = DIZIN / "mi.db"
KATS = [("Yüz Bakımı > Güneş Koruyucu", "Güneş Kremi"), ("Yüz Bakımı > Serum", "Yüz Serumu"), ("Saç Bakımı > Şampuan", "Şampuan"), ("Vücut Bakımı > Losyon", "Vücut Losyonu")]


def _csv(n: int, carpan: float, ekstra: int) -> bytes:
    cikti = io.StringIO()
    w = csv.writer(cikti, lineterminator="\n")
    w.writerow(["urun_id", "ad", "marka", "kategori", "fiyat", "liste_fiyati", "puan", "puan_sayisi", "url", "kategori_yolu", "satici_id", "teklifler", "yorum_ozeti"])
    for i in range(1, n + ekstra + 1):
        yol, kat = KATS[i % 4]
        teklif = json.dumps([{"satici": "A Mağaza", "fiyat": 100 + i, "stokta": True}, {"satici": "B Mağaza", "fiyat": 110 + i, "stokta": False}]) if i % 10 == 0 else ""
        yorum = json.dumps({"yorum": 40, "olumsuz_yorum": 8, "ortalama_puan": 4.1, "temalar": [{"tema": "koku", "etiket": "Koku", "adet": 5}]}) if i % 5 == 0 else ""
        w.writerow([5000 + i, f"Sentetik Ürün {i} 50 ml", f"Marka{i % 9}", kat, round((50 + i * 2) * carpan, 2), round((60 + i * 2) * carpan, 2), 4.2, 10 + i,
                    f"https://www.trendyol.com/m/u-p-{5000 + i}", yol, 700 + i % 6, teklif, yorum])
    return cikti.getvalue().encode()


def _ortam():
    DIZIN.mkdir(parents=True, exist_ok=True)
    anahtarlar = DIZIN / "secrets.json"
    if not anahtarlar.exists():
        from cryptography.fernet import Fernet
        anahtarlar.write_text(json.dumps({"SECRET_KEY": secrets.token_urlsafe(48), "FERNET_KEY": Fernet.generate_key().decode()}))
    k = json.loads(anahtarlar.read_text())
    os.environ.update(DATABASE_URL=f"sqlite:///{DB.as_posix()}", DERMAAI_ENV="development", SECRET_KEY=k["SECRET_KEY"], FERNET_KEY=k["FERNET_KEY"], DERMAAI_EXTERNAL_AI_ENABLED="false")
    os.environ.pop("ANTHROPIC_API_KEY", None)


def main():
    _ortam()
    komut = sys.argv[1] if len(sys.argv) > 1 else "prepare"
    from dermaai.db import session as dbs
    if komut == "prepare":
        if DB.exists():
            raise SystemExit("backups/mi-qa/mi.db zaten var; silmeden yeniden oluşturulmaz. Mevcut veriyi kullanın.")
        from dermaai.providers import licensed_file
        from dermaai.services import accounts, billing, ingestion
        from sqlalchemy import select
        from dermaai.db.models import Kullanici
        dbs.tablolari_olustur()
        parola = secrets.token_urlsafe(14)
        (DIZIN / "pw.txt").write_text(parola)
        with dbs.oturum() as s:
            k = accounts.kayit(s, "Pazar Önizleme", "mi-preview@example.invalid", parola)
            kul = s.scalar(select(Kullanici).where(Kullanici.eposta == "mi-preview@example.invalid"))
            billing.odeme_onayla(s, billing.plan_talebi(s, kul, "profesyonel")["referans"])
            for gun, carpan, ekstra in (("2026-12-01", 1.0, 0), ("2026-12-02", 1.1, 0), ("2026-12-03", 1.1, 8)):
                sonuc, kayit = licensed_file.oku_icerik(_csv(120, carpan, ekstra), "mi.csv", "SENTETİK ÖNİZLEME (gerçek değil)", "yok", f"{gun}T06:00:00+00:00")
                assert ingestion.dosya_etl(s, sonuc, kayit).terfi
        print("Hazır: sentetik katalog yüklendi, satıcı hesabı bağlı DEĞİL. Parola: backups/mi-qa/pw.txt")
    elif komut == "serve":
        import uvicorn
        from dermaai.api.main import app
        uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[2]) if len(sys.argv) > 2 else 18030, log_level="warning")
    else:
        raise SystemExit("bilinmeyen komut")


if __name__ == "__main__":
    main()
