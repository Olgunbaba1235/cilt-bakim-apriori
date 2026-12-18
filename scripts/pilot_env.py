"""Ayrı GERÇEK VERİ PİLOT ortamı (yerel, tek kullanıcı; demo ve karantina verisi YOK, ana veritabanına dokunmaz).

  python -m scripts.pilot_env status                       hazırlık özeti (anahtar var/yok, bayraklar, kredi sınırları; sır yazmaz)
  python -m scripts.pilot_env serve [port]                 boş pilot veritabanıyla API (varsayılan 18020, yalnız 127.0.0.1)
  python -m scripts.pilot_env account <eposta>             pilot hesabı (parola: DERMAAI_INITIAL_PASSWORD veya sorulur)
  python -m scripts.pilot_env upgrade <eposta>             YEREL test: ödeme sağlayıcısı olmadığından planı Professional'a geçirir (gerçek ödeme YOK)

Dosyalar backups/pilot/ altındadır (git dışı): pilot.db, secrets.json (SECRET_KEY/FERNET_KEY; kaybederseniz kayıtlı API anahtarları çözülemez),
.env.local (SİZİN oluşturduğunuz: MAVIAPI_API_KEY=... vb.). Anahtarlar kaynak koda, loga ve komut çıktısına yazılmaz.
Arayüz: frontend dizininde  DERMAAI_FRONTEND_API=http://127.0.0.1:18020 npm run dev  (gerçek mod, 5173)."""
from __future__ import annotations

import getpass
import json
import os
import secrets
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PILOT = KOK / "backups" / "pilot"
DB = PILOT / "pilot.db"
SIRLAR = PILOT / "secrets.json"
ENV_LOCAL = PILOT / ".env.local"
SAGLAYICI_ANAHTARLARI = ("MAVIAPI_API_KEY", "ROKETFY_API_KEY")


def _env_local() -> dict:
    sonuc = {}
    if ENV_LOCAL.exists():
        for satir in ENV_LOCAL.read_text(encoding="utf-8").splitlines():
            satir = satir.strip()
            if satir and not satir.startswith("#") and "=" in satir:
                k, v = satir.split("=", 1)
                sonuc[k.strip()] = v.strip().strip('"').strip("'")
    return sonuc


def _sirlar() -> dict:
    PILOT.mkdir(parents=True, exist_ok=True)
    if not SIRLAR.exists():
        from cryptography.fernet import Fernet
        SIRLAR.write_text(json.dumps({"SECRET_KEY": secrets.token_urlsafe(48), "FERNET_KEY": Fernet.generate_key().decode()}), encoding="utf-8")
    return json.loads(SIRLAR.read_text(encoding="utf-8"))


def _ortam():
    for ad in [a for a in os.environ if a.startswith(("DERMAAI_", "TRENDYOL_PUBLIC_"))]:
        del os.environ[ad]
    for k, v in _env_local().items():
        os.environ[k] = v
    s = _sirlar()
    os.environ.update(
        DATABASE_URL=f"sqlite:///{DB.as_posix()}",
        DERMAAI_ENV="development",
        SECRET_KEY=s["SECRET_KEY"],
        FERNET_KEY=s["FERNET_KEY"],
        SCAN_MIN_PRODUCTS=os.environ.get("SCAN_MIN_PRODUCTS", "100"),
        TRENDYOL_PUBLIC_COLLECTION_ENABLED="false",
        DERMAAI_FILE_IMPORT_MODE="kapali",
    )
    os.environ.setdefault("DERMAAI_MOTOR_AUTOSYNC", "false")
    os.environ.pop("DERMAAI_MARKET_API_CUSTOMER_SOURCES", None)
    # Gerçek şirket verisi dış yapay zekâ sağlayıcısına GİTMEZ: harici model kapalı, anahtar ortamdan kaldırılır.
    os.environ["DERMAAI_EXTERNAL_AI_ENABLED"] = "false"
    os.environ.pop("ANTHROPIC_API_KEY", None)


def _sema_dogrula() -> str:
    """Var olan pilot veritabanının güncel şema başında olduğunu doğrular; otomatik göç uygulamaz."""
    from alembic.script import ScriptDirectory
    from sqlalchemy import create_engine, text
    bas = ScriptDirectory(str(KOK / "alembic")).get_current_head()
    e = create_engine(f"sqlite:///{DB.as_posix()}")
    try:
        with e.connect() as c:
            surum = c.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except Exception as exc:
        raise SystemExit(f"Pilot veritabanında alembic_version okunamadı (göç uygulanmadı): {exc}") from exc
    finally:
        e.dispose()
    if surum != bas:
        raise SystemExit(f"Pilot veritabanı şeması {surum}, kod {bas} bekliyor. Göç uygulanmadı.")
    return str(surum)


def durum() -> dict:
    yerel = _env_local()
    def var(k):
        return bool(os.environ.get(k) or yerel.get(k))
    def sayi(k):
        v = os.environ.get(k) or yerel.get(k) or "0"
        return int(v) if v.isdigit() else 0
    bayrak = lambda k: str(os.environ.get(k) or yerel.get(k) or "").lower() in {"1", "true", "evet"}
    mavi = {"anahtar_var": var("MAVIAPI_API_KEY"), "etkin": bayrak("MAVIAPI_ENABLED"), "gunluk_kredi": sayi("MAVIAPI_DAILY_CREDITS"), "aylik_kredi": sayi("MAVIAPI_MONTHLY_CREDITS"),
            "sema_dogrulandi": bayrak("MAVIAPI_SCHEMA_VERIFIED"), "haklar_dogrulandi": bayrak("MAVIAPI_RIGHTS_VERIFIED")}
    eksik = []
    if not mavi["anahtar_var"]:
        eksik.append("MAVIAPI_API_KEY (backups/pilot/.env.local)")
    if not (mavi["gunluk_kredi"] > 0 and mavi["aylik_kredi"] > 0):
        eksik.append("MAVIAPI_DAILY_CREDITS / MAVIAPI_MONTHLY_CREDITS pozitif olmalı")
    for ad, k in (("etkinleştirme", "etkin"), ("şema doğrulaması (provider_probe)", "sema_dogrulandi"), ("hak teyidi", "haklar_dogrulandi")):
        if not mavi[k]:
            eksik.append(f"MAVIAPI {ad} bayrağı")
    return {"pilot_db_var": DB.exists(), "pilot_dizini": str(PILOT), "env_local_var": ENV_LOCAL.exists(), "maviapi": mavi, "maviapi_hazir": not eksik, "maviapi_eksikler": eksik,
            "otomatik_senkron": "KAPALI (worker yalnız hesap bazlı satıcı senkronu yapar; pazar API'si elle: dermaai.cli market-sync / mavi-katalog)"}


TRENDYOL_ENV = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "DermaAI" / "secrets" / "trendyol.env"
TRENDYOL_ANAHTARLAR = ("TRENDYOL_SELLER_ID", "TRENDYOL_API_KEY", "TRENDYOL_API_SECRET")


def trendyol_oku(yol: Path = TRENDYOL_ENV) -> dict:
    """Proje dışındaki sır dosyasını okur. DEĞERLER döndürülür ama asla yazdırılmaz; çağıran yalnız veritabanına şifreli yazar."""
    if not yol.exists():
        raise SystemExit("Trendyol sır dosyası yok.")
    d = {}
    for satir in yol.read_text(encoding="utf-8-sig").splitlines():
        satir = satir.strip()
        if satir and not satir.startswith("#") and "=" in satir:
            k, v = satir.split("=", 1)
            d[k.strip()] = v.strip().strip('"').strip("'")
    eksik = [k for k in TRENDYOL_ANAHTARLAR if not d.get(k)]
    if eksik:
        raise SystemExit(f"Sır dosyasında eksik alan: {', '.join(eksik)}")
    return d


def reset_parola(s, eposta: str, sifre: str):
    from sqlalchemy import select
    from dermaai.db.models import Kullanici
    from dermaai.services.security import sifre_ozeti
    k = s.scalar(select(Kullanici).where(Kullanici.eposta == eposta.strip().lower()))
    if k is None:
        raise SystemExit("Bu pilot veritabanında böyle bir kullanıcı yok.")
    k.sifre_ozeti = sifre_ozeti(sifre)
    s.flush()
    return k


def reset_parola_sor() -> str:
    for _ in range(3):
        a, b = getpass.getpass("Yeni parola (en az 10 karakter): "), getpass.getpass("Yeni parola (tekrar): ")
        if a != b:
            print("Parolalar eşleşmiyor.")
        elif len(a) < 10:
            print("En az 10 karakter olmalı.")
        else:
            return a
    raise SystemExit("Parola belirlenemedi.")


def main():
    komut = sys.argv[1] if len(sys.argv) > 1 else "status"
    if komut == "status":
        print(json.dumps(durum(), ensure_ascii=False, indent=1))
        return
    _ortam()
    from sqlalchemy import select
    from dermaai.db import session as dbs
    from dermaai.db.models import Kullanici
    if komut == "serve":
        yalniz_dogrula = "--check" in sys.argv[2:]
        port_arg = [a for a in sys.argv[2:] if not a.startswith("-")]
        port = int(port_arg[0]) if port_arg else 18020
        if DB.exists():
            surum = _sema_dogrula()
            if yalniz_dogrula:
                print(f"Pilot veritabanı güncel şemada: {surum} ({DB.name})")
                return
        else:
            if yalniz_dogrula:
                raise SystemExit(f"Pilot veritabanı henüz yok: {DB}")
            dbs.tablolari_olustur()
        import uvicorn
        from dermaai.api.main import app
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
    elif komut == "account":
        from dermaai.services import accounts
        sifre = os.environ.get("DERMAAI_INITIAL_PASSWORD") or getpass.getpass("Parola (en az 10 karakter): ")
        if not DB.exists():
            dbs.tablolari_olustur()
        with dbs.oturum() as s:
            k = accounts.kayit(s, "Pilot Kuruluş", sys.argv[2], sifre)
            print(f"Hesap oluşturuldu (organizasyon #{k.organizasyon_id}, Starter denemesi).")
    elif komut == "upgrade":
        from dermaai.services import billing
        with dbs.oturum() as s:
            k = s.scalar(select(Kullanici).where(Kullanici.eposta == sys.argv[2].lower()))
            if k is None:
                raise SystemExit("Kullanıcı yok.")
            billing.odeme_onayla(s, billing.plan_talebi(s, k, "profesyonel")["referans"])
        print("Plan yerel test için Professional yapıldı (gerçek ödeme alınmadı).")
    elif komut == "reset-password":
        # Kullanım: reset-password <eposta>. YALNIZ bu pilot veritabanındaki bu kullanıcının parola özetini değiştirir (Trendyol bağlantısı,
        # abonelik ve veriler korunur). Parola gizli girilir; ekrana/loga yazılmaz.
        sifre = reset_parola_sor()
        with dbs.oturum() as s:
            k = reset_parola(s, sys.argv[2], sifre)
        print(f"Parola güncellendi (kullanıcı #{k.id}). Diğer hesaplara ve verilere dokunulmadı.")
    elif komut == "connect-trendyol":
        # Kullanım: connect-trendyol <eposta> --evet   (salt okunur bağlantı kaydı + tek test isteği; mağazada değişiklik yapılmaz)
        d = trendyol_oku()
        if d.get("TRENDYOL_ENABLED", "").lower() not in {"1", "true", "evet"}:
            raise SystemExit("TRENDYOL_ENABLED=true değil; bağlantı kurulmadı ve hiçbir istek atılmadı.")
        if "--evet" not in sys.argv:
            raise SystemExit("Bu hesabın verisini işleme yetkim var (şirket onayı dahil) beyanı için --evet ekleyin.")
        from dermaai.services import collection
        with dbs.oturum() as s:
            k = s.scalar(select(Kullanici).where(Kullanici.eposta == sys.argv[2].lower()))
            if k is None:
                raise SystemExit("Kullanıcı yok.")
            collection.satici_baglantisi_kaydet(s, k.organizasyon_id, d["TRENDYOL_SELLER_ID"], d["TRENDYOL_API_KEY"], d["TRENDYOL_API_SECRET"])
            r = collection.satici_baglanti_testi(s, k.organizasyon_id)
        print(f"Bağlantı testi: {'başarılı' if r.get('basarili') else 'başarısız'} · {str(r.get('mesaj', ''))[:200]}")
    elif komut == "sync-trendyol":
        # Kullanım: sync-trendyol <eposta> [gun=30]. SALT OKUNUR; yalnız sayılar/özetler yazdırılır (kimlik, anahtar, müşteri verisi yazdırılmaz).
        from dataclasses import asdict
        from dermaai import providers
        from dermaai.services import collection, veri_merkezi
        gun = int(sys.argv[3]) if len(sys.argv) > 3 else 30
        with dbs.oturum() as s:
            k = s.scalar(select(Kullanici).where(Kullanici.eposta == sys.argv[2].lower()))
            if k is None:
                raise SystemExit("Kullanıcı yok.")
            oid = k.organizasyon_id
            t = collection.satici_senkron(s, oid, gun)
            s.commit()
            print(f"Senkron: durum={t.durum}, sipariş satırı={t.kayit_sayisi}, ürün={t.tekil_urun}, hata={[(h.asama, h.tur, h.mesaj[:160]) for h in t.hatalar]}")
            for ad, f in (("Hakediş", lambda: collection.hakedis_mutabakat(s, oid, min(gun, 30))), ("İade", lambda: collection.iade_ozeti(s, oid, gun))):
                try:
                    r = f()
                    print(ad, {a: v for a, v in r.items() if a in ("yapildi", "mesaj", "kayit", "atlanan", "talep_sayisi", "durumlar", "nedenler", "hakedis_toplam", "durum_sayilari", "dogrulama")})
                except Exception as e:
                    print(f"{ad} HATA: {type(e).__name__}: {str(e)[:200]}")
            o = veri_merkezi.ozet(s, oid, [asdict(d) for d in providers.durumlar(s, oid)])
            print("Satıcı:", o["satici"])
            print("Analizler:", [(a["ad"], a["kullanilabilir"]) for a in o["analizler"]])
    else:
        raise SystemExit("bilinmeyen komut")


if __name__ == "__main__":
    main()
