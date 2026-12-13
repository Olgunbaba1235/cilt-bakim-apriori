"""DermaAI REST API (FastAPI). Yalnız servis katmanını çağırır.

Çalıştırma: uvicorn dermaai.api.main:app
Güvenlik: JWT, rol + plan kontrolü (backend'de), organizasyon izolasyonu, hız sınırı, maskeli JSON log,
istek kimliği, iç hata ayrıntısı istemciye dönmez.
"""
from __future__ import annotations

import datetime as dt
import hmac
import logging
import math
import os
import re
import threading
import time
import uuid
from contextlib import asynccontextmanager, contextmanager
from functools import lru_cache
from typing import Annotated, Literal

import jwt
import numpy as np
import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from .. import __version__, providers
from ..analytics import market, pricing
from ..config import PROJE_KOKU, ayarlar
from ..db.models import DemoTalebi, DestekKaydi, FiyatAlarmi, GuvenlikOlayi, HaftalikRapor, HaftalikRaporAyari, KimlikOturumu, Kullanici, Organizasyon, SATICI_TARAMA_KAYNAKLARI, SaticiBaglantisi, SaticiSiparisSatiri, TakipOgesi, TotpFaktoru, VeriTalebi, simdi
from ..db.session import _fabrika, motor, oturum, tenant_bagla
from ..db.runtime_roles import require_runtime
from ..logging_config import istek_kimligi, kur
from ..services import accounts, analysis, billing, collection, commercial, dataset, ingestion, invitations, llm_usage, plans, privacy, sessions
from ..services.security import amac_anahtari, sifre_dogrula, token_coz
from ..governance.ozellikler import kapali_yol
from .proxy import istemci_ip
from .ratelimit import MUAF, SayacKullanilamiyor, kural, olustur

kur()
log = logging.getLogger("dermaai.api")
hiz = olustur()
_agir_istek = threading.BoundedSemaphore(2)

@asynccontextmanager
async def lifespan(app):
    require_runtime("dermaai_api")
    yield


app = FastAPI(title="DermaAI API", version=__version__, lifespan=lifespan,
              description="Beauty & Skincare Market Intelligence: Trendyol kişisel bakım pazarı için B2B analitik.")
_kokenler = [k.strip() for k in os.getenv("CORS_ORIGINS", "").split(",") if k.strip()]
if _kokenler:
    app.add_middleware(CORSMiddleware, allow_origins=_kokenler, allow_methods=["GET", "POST", "DELETE", "PATCH"],
                       allow_headers=["Authorization", "Content-Type"])


# ------------------------------------------------------------------ ara katmanlar
def _istemci_ip(istek: Request) -> str:
    return istemci_ip(istek.client.host if istek.client else None, istek.headers.get("x-forwarded-for"))


_ISTEK_ID = re.compile(r"[A-Za-z0-9_\-]{1,64}")


@app.middleware("http")
async def istek_ara_katmani(istek: Request, sonraki):
    gelen = istek.headers.get("x-request-id") or ""
    rid = gelen if _ISTEK_ID.fullmatch(gelen) else uuid.uuid4().hex[:16]
    jeton = istek_kimligi.set(rid)
    bas = time.monotonic()
    try:
        yol = istek.url.path
        boyut = istek.headers.get("content-length")
        if boyut is not None and (len(boyut) > 9 or not boyut.isascii() or not boyut.isdecimal()
                                  or int(boyut) > (5 * 1024 * 1024 if yol in {"/veri/aktarim", "/satis/aktar"} else 128 * 1024)):
            return JSONResponse({"detail": "İstek gövdesi sınırı aşıyor."}, status_code=413)
        if yol not in MUAF and os.getenv("RATE_LIMIT_ENABLED", "true").lower() == "true":
            onek, limit = kural(yol)
            try:
                izin, sonra = await run_in_threadpool(hiz.izin_ver, f"{_istemci_ip(istek)}|{onek}", limit, 60)
            except SayacKullanilamiyor:
                return _sayac_kesintisi(rid)
            if not izin:
                log.warning("hiz_siniri", extra={"yol": yol, "onek": onek})
                return JSONResponse({"detail": "Çok fazla istek. Lütfen biraz sonra tekrar deneyin.", "istek_id": rid},
                                    status_code=429, headers={"Retry-After": str(sonra), "X-Request-ID": rid})
        if (ozellik := kapali_yol(yol)):
            return JSONResponse({"detail": f"Bu özellik veri hakkı veya veri kalitesi nedeniyle geçici olarak kapalı ({ozellik}).", "istek_id": rid},
                                status_code=403, headers={"X-Request-ID": rid})
        agir = yol in {"/analiz/yz", "/rapor"} or (yol == "/veri/aktarim" and istek.method == "POST")
        if agir and not _agir_istek.acquire(blocking=False):
            return JSONResponse({"detail": "Analiz kapasitesi dolu. Tekrar deneyin."}, status_code=429,
                                headers={"Retry-After": "5", "X-Request-ID": rid})
        try:
            yanit = await sonraki(istek)
        finally:
            if agir:
                _agir_istek.release()
        yanit.headers["X-Request-ID"] = rid
        yanit.headers["X-Content-Type-Options"] = "nosniff"
        yanit.headers["Referrer-Policy"] = "no-referrer"
        yanit.headers["X-Frame-Options"] = "DENY"
        yanit.headers["Cache-Control"] = "no-store"
        if yol not in {"/docs", "/redoc"}:
            yanit.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        # Sorgu dizesi ve gövde loglanmaz (e-posta/arama metni içerebilir)
        log.info("istek", extra={"yontem": istek.method, "yol": yol, "durum_kodu": yanit.status_code,
                                 "sure_ms": int((time.monotonic() - bas) * 1000)})
        return yanit
    finally:
        istek_kimligi.reset(jeton)


def _sayac_kesintisi(rid):
    return JSONResponse({"detail": "Hizmet geçici olarak kullanılamıyor.", "istek_id": rid},
                        status_code=503, headers={"Retry-After": "5", "X-Request-ID": rid, "Cache-Control": "no-store"})


@app.exception_handler(SayacKullanilamiyor)
async def sayac_kesintisi(istek, hata):
    return _sayac_kesintisi(istek_kimligi.get())


@app.exception_handler(Exception)
async def beklenmeyen_hata(istek: Request, hata: Exception):
    log.error("beklenmeyen_hata", extra={"yol": istek.url.path, "hata_turu": type(hata).__name__})
    return JSONResponse({"detail": "Beklenmeyen bir hata oluştu.", "istek_id": istek_kimligi.get()}, status_code=500)


@app.exception_handler(RequestValidationError)
async def dogrulama_hatasi(istek: Request, hata: RequestValidationError):
    alanlar = [".".join(str(x) for x in e.get("loc", [])) for e in hata.errors()]  # girilen değerler yansıtılmaz
    return JSONResponse({"detail": "Geçersiz istek.", "alanlar": alanlar, "istek_id": istek_kimligi.get()}, status_code=422)


# ------------------------------------------------------------------ bağımlılıklar
def db():
    s: Session = _fabrika()()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


_bearer = HTTPBearer(auto_error=False)
Oturum = Annotated[Session, Depends(db, scope="function")]


def aktif_kullanici(kimlik: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
                    s: Oturum, istek: Request) -> Kullanici:
    if kimlik is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Kimlik doğrulama gerekli.")
    try:
        yuk = token_coz(kimlik.credentials)
        uid = int(yuk["sub"])
    except (jwt.PyJWTError, ValueError, TypeError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Geçersiz ya da süresi dolmuş oturum.")
    k = s.get(Kullanici, uid)
    sid = yuk.get("sid")
    if k is None or not k.aktif or k.organizasyon_id != yuk.get("org") or not sessions.yetkili(s, uid, sid):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Geçersiz ya da süresi dolmuş oturum.")
    istek.state.sid = sid
    tenant_bagla(s, k.organizasyon_id)
    return k


def yonetici(k: Annotated[Kullanici, Depends(aktif_kullanici)]) -> Kullanici:
    if k.rol not in accounts.YONETIM_ROLLERI:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Yönetici yetkisi gerekir.")
    return k


def yazar(k: Annotated[Kullanici, Depends(aktif_kullanici)]) -> Kullanici:
    try:
        accounts.yazma_yetkisi(k)
    except accounts.YetkiHatasi as e:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(e))
    return k


def _platform_yetkili(k: Kullanici) -> bool:
    izinli = {e.strip().lower() for e in os.getenv("PLATFORM_ADMIN_EMAILS", "").split(",") if e.strip()}
    return k.eposta in izinli


def _platform_panel_yetkisi(k: Kullanici) -> bool:
    ids = {deger.strip() for deger in os.getenv("PLATFORM_ADMIN_USER_IDS", "").split(",")}
    return k.rol == "sahip" and str(k.id) in ids and _platform_yetkili(k)


def platform_yoneticisi(k: Annotated[Kullanici, Depends(aktif_kullanici)]) -> Kullanici:
    """Tüm müşterilerin ortak veri setini değiştiren işlemler. Her kayıt olan 'sahip' olduğundan rol yetmez."""
    if not _platform_yetkili(k):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Bu işlemi yalnız platform yöneticisi yapabilir.")
    return k


def sahip(k: Annotated[Kullanici, Depends(aktif_kullanici)]) -> Kullanici:
    if k.rol != "sahip":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Bu işlemi yalnız hesap sahibi yapabilir.")
    return k


Kul = Annotated[Kullanici, Depends(aktif_kullanici)]
Yon = Annotated[Kullanici, Depends(yonetici)]
Yazar = Annotated[Kullanici, Depends(yazar)]
Platform = Annotated[Kullanici, Depends(platform_yoneticisi)]
Sahip = Annotated[Kullanici, Depends(sahip)]
Mod = Annotated[Literal["gercek", "demo"], Query(description="gercek: ticari veri; demo: karantinadaki örnek veri")]


def filtre(bolge: Annotated[list[str] | None, Query()] = None, kategori: Annotated[list[str] | None, Query()] = None,
           marka: Annotated[list[str] | None, Query()] = None, fiyat_min: float | None = None, fiyat_max: float | None = None,
           min_degerlendirme: int | None = None) -> analysis.Filtre:
    return analysis.Filtre(bolge, kategori, marka, fiyat_min, fiyat_max, min_degerlendirme)


Flt = Annotated[analysis.Filtre, Depends(filtre)]


# ------------------------------------------------------------------ JSON dönüşümü
def _deger(v):
    if isinstance(v, (float, np.floating)):
        return None if math.isnan(v) else float(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, (pd.Timestamp, dt.datetime, dt.date)):
        return v.isoformat()
    if isinstance(v, np.bool_):
        return bool(v)
    return v


def js(x):
    if isinstance(x, pd.DataFrame):
        return [{k: js(v) for k, v in r.items()} for r in x.to_dict(orient="records")]
    if isinstance(x, dict):
        return {k: js(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [js(v) for v in x]
    if hasattr(x, "__dataclass_fields__"):
        return js(x.__dict__)
    return _deger(x)


def _hata(e: Exception):
    if isinstance(e, accounts.YetkiHatasi):
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(e))
    if isinstance(e, plans.PlanLimitiAsildi):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, str(e))
    if isinstance(e, (ValueError, collection.ToplamaDevreDisi, billing.OdemeHatasi)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    raise e


def _veri(s: Session, f: analysis.Filtre, k: Kullanici, mod: str) -> pd.DataFrame:
    try:
        df = analysis.veri(s, f, k.organizasyon_id, mod)
    except plans.PlanLimitiAsildi as e:
        _hata(e)
    if df.empty:
        if dataset.aktif_tarama(s, mod) is not None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Seçili filtrelerle eşleşen ürün yok.")
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            "Genel pazar kataloğu henüz yok. Satıcı hesabınızın ürünleri bu kataloğa eklenmez; yetkili bir pazar veri kaynağı (lisanslı dosya veya doğrulanmış API) bağlayın ya da Demo modunu seçin."
                            if mod == "gercek" else "Demo veri seti yok.")
    return df


# ------------------------------------------------------------------ şemalar
class KayitIstegi(BaseModel):
    organizasyon: str = Field(min_length=2, max_length=200)
    eposta: str = Field(max_length=254)
    sifre: str = Field(min_length=10, max_length=200)
    ad_soyad: str | None = Field(default=None, max_length=200)


class GirisIstegi(BaseModel):
    eposta: str = Field(max_length=254)
    sifre: str = Field(max_length=200)
    kod: str | None = Field(default=None, pattern=r"^(?:[0-9]{6}|[0-9A-Fa-f]{5}(?:-[0-9A-Fa-f]{5}){3})$")


class YenilemeIstegi(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=2048)


class MfaKurulumIstegi(BaseModel):
    sifre: str = Field(max_length=200)


class MfaKodIstegi(BaseModel):
    kod: str = Field(pattern=r"^[0-9]{6}$")


class SilmeIstegi(BaseModel):
    onay: Literal["SILME_TALEBI"]


class KullaniciIstegi(BaseModel):
    eposta: str = Field(max_length=254)
    sifre: str = Field(min_length=10, max_length=200)
    rol: str = "analist"
    ad_soyad: str | None = Field(default=None, max_length=200)


class TakipIstegi(BaseModel):
    tur: str
    referans: str = Field(max_length=300)
    etiket: str | None = Field(default=None, max_length=300)


class AlarmIstegi(BaseModel):
    urun_id: int
    kural: str
    esik: float


class SaticiIstegi(BaseModel):
    satici_id: str = Field(max_length=32)
    api_anahtari: str = Field(max_length=200)
    api_sirri: str = Field(max_length=200)


class DemoIstegi(BaseModel):
    ad_soyad: str = Field(min_length=2, max_length=200)
    eposta: str = Field(max_length=254)
    sirket: str | None = Field(default=None, max_length=200)
    mesaj: str | None = Field(default=None, max_length=4000)
    web_sitesi: str | None = Field(default=None, max_length=200, description="Bot tuzağı; insanlar boş bırakır")


class PlanTalebi(BaseModel):
    plan_kodu: str


class DavetIstegi(BaseModel):
    eposta: str = Field(min_length=5, max_length=254)
    rol: Literal["yonetici", "analist", "izleyici"] = "analist"


class DavetKabul(BaseModel):
    eposta: str = Field(min_length=5, max_length=254)
    sifre: str = Field(min_length=10, max_length=200)
    kod: str = Field(min_length=20, max_length=512)


class DestekIstegi(BaseModel):
    konu: str = Field(min_length=4, max_length=120)
    mesaj: str = Field(min_length=10, max_length=3000)


# ------------------------------------------------------------------ sistem
@app.get("/saglik", tags=["sistem"])
def saglik():
    """Canlılık: süreç ayakta mı (veritabanına bakmaz)."""
    return {"durum": "ok", "surum": __version__}


@lru_cache(maxsize=1)
def _sema_hedefi():
    from alembic.script import ScriptDirectory
    return ScriptDirectory(str(PROJE_KOKU / "alembic")).get_current_head()


@app.get("/hazir", tags=["sistem"])
def hazir():
    """Hazırlık: veritabanı erişilebilir ve şema güncel mi."""
    try:
        with motor().connect() as c:
            c.execute(text("SELECT 1"))
            try:
                surum = c.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
            except Exception:
                surum = None
    except Exception as e:
        log.error("hazirlik_basarisiz", extra={"hata_turu": type(e).__name__})
        return JSONResponse({"durum": "hazir_degil", "veritabani": "erisilemiyor"}, status_code=503)
    redis_durumu = ("ok" if hiz.saglik() else "erisilemiyor") if hiz.arka_uc == "redis" else "yapilandirilmamis"
    if ayarlar().ortam == "production" and (surum != _sema_hedefi() or redis_durumu != "ok"):
        return JSONResponse({"durum": "hazir_degil", "veritabani": "ok", "sema_surumu": surum,
                             "hiz_siniri": hiz.arka_uc, "redis": redis_durumu}, status_code=503)
    return {"durum": "hazir", "veritabani": "ok", "sema_surumu": surum, "hiz_siniri": hiz.arka_uc, "redis": redis_durumu}


# ------------------------------------------------------------------ pazarlama
@app.get("/planlar", tags=["pazarlama"])
def planlar():
    return [{**p.__dict__, "aylik_fiyat": p.aylik_fiyat} for p in plans.PLANLAR.values()]


@app.post("/demo-talebi", status_code=201, tags=["pazarlama"])
def demo_talebi(i: DemoIstegi, s: Oturum):
    if i.web_sitesi:  # bot: başarılı gibi yanıt ver, kaydetme
        return {"id": None}
    try:
        t = accounts.demo_talebi(s, i.ad_soyad, i.eposta, i.sirket, i.mesaj)
    except ValueError as e:
        _hata(e)
    log.info("demo_talebi", extra={"talep_id": t.id})
    return {"id": t.id}


# ------------------------------------------------------------------ kimlik
@app.post("/auth/kayit", status_code=201, tags=["kimlik"])
def kayit(i: KayitIstegi, s: Oturum):
    try:
        k = accounts.kayit(s, i.organizasyon, i.eposta, i.sifre, i.ad_soyad)
    except ValueError as e:
        _hata(e)
    return {"kullanici_id": k.id, "organizasyon_id": k.organizasyon_id, "plan": "baslangic", "abonelik_durumu": "deneme"}


@app.post("/auth/giris", tags=["kimlik"])
def giris(i: GirisIstegi, s: Oturum):
    if os.getenv("RATE_LIMIT_ENABLED", "true").lower() == "true":
        hesap = hmac.digest(amac_anahtari(b"login-limit"), i.eposta.strip().lower().encode(), "sha256").hex()
        izin, sonra = hiz.izin_ver("hesap:" + hesap, 12, 300)
        if not izin:
            raise HTTPException(429, "Giriş denemesi sınırı doldu.", headers={"Retry-After": str(sonra)})
    try:
        k = accounts.kimlik_dogrula(s, i.eposta, i.sifre)
        sessions.mfa_dogrula(s, k, i.kod)
    except sessions.MfaGerekli:
        return JSONResponse({"detail": "Doğrulama veya kurtarma kodunuzu girin.", "mfa_gerekli": True}, status_code=401)
    except (accounts.YetkiHatasi, ValueError):
        log.info("giris_basarisiz")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-posta ya da parola hatalı.")
    return sessions.baslat(s, k)


@app.post("/auth/yenile", tags=["kimlik"])
def yenile(i: YenilemeIstegi, s: Oturum):
    sonuc = sessions.yenile(s, i.refresh_token)
    # Yanıt normal döner ki tekrar kullanılan jetonun iptali ve audit kaydı commit edilsin.
    return sonuc if sonuc is not None else JSONResponse({"detail": "Oturum yenilenemedi."}, status_code=401)


@app.post("/auth/cikis", tags=["kimlik"])
def cikis(k: Kul, s: Oturum, istek: Request):
    return {"iptal": sessions.iptal_et(s, k, istek.state.sid)}


@app.get("/auth/oturumlar", tags=["kimlik"])
def oturumlar(k: Kul, s: Oturum, istek: Request):
    q = select(KimlikOturumu).where(KimlikOturumu.kullanici_id == k.id, KimlikOturumu.iptal.is_(None),
           KimlikOturumu.bitis > simdi()).order_by(KimlikOturumu.olusturma.desc()).limit(20)
    return js([{"id": o.id, "olusturma": o.olusturma, "bitis": o.bitis, "mevcut": o.id == istek.state.sid} for o in s.scalars(q)])


@app.delete("/auth/oturumlar/{sid}", tags=["kimlik"])
def oturum_iptal(sid: Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")], k: Kul, s: Oturum):
    if not sessions.iptal_et(s, k, sid):
        raise HTTPException(404, "Oturum bulunamadı.")
    return {"iptal": True}


@app.post("/auth/mfa/kurulum", tags=["kimlik"])
def mfa_kurulum(i: MfaKurulumIstegi, k: Kul, s: Oturum):
    if not sifre_dogrula(i.sifre, k.sifre_ozeti):
        raise HTTPException(403, "Doğrulama başarısız.")
    uri = sessions.mfa_kur(s, k)
    if uri is None:
        raise HTTPException(409, "İkinci faktör zaten etkin.")
    return {"kurulum_uri": uri}


@app.post("/auth/mfa/etkinlestir", tags=["kimlik"])
def mfa_etkinlestir(i: MfaKodIstegi, k: Kul, s: Oturum):
    try:
        kodlar = sessions.mfa_etkinlestir(s, k, i.kod)
    except sessions.MfaGerekli:
        raise HTTPException(403, "Kurulum süresi doldu veya kod geçersiz.") from None
    return {"etkin": True, "kurtarma_kodlari": kodlar}


@app.post("/auth/mfa/kurtarma-kodlari", tags=["kimlik"])
def kurtarma_kodlari(i: MfaKodIstegi, k: Kul, s: Oturum):
    try:
        kodlar = sessions.kurtarma_kodlari_yenile(s, k, i.kod)
    except sessions.MfaGerekli:
        raise HTTPException(403, "Geçerli doğrulama kodu gerekli.") from None
    sessions.olay(s, k, "mfa_kurtarma_kodlari_yenilendi")
    return {"kurtarma_kodlari": kodlar}


@app.get("/guvenlik/olaylar", tags=["güvenlik"])
def guvenlik_olaylari(k: Yon, s: Oturum):
    q = select(GuvenlikOlayi).where(GuvenlikOlayi.organizasyon_id == k.organizasyon_id).order_by(
        GuvenlikOlayi.id.desc()).limit(100)
    return js([{"olay": o.olay, "zaman": o.zaman, "kullanici_id": o.kullanici_id, "istek": o.istek} for o in s.scalars(q)])


@app.get("/hesap/veri-disa-aktar", tags=["hesap"])
def veri_disa_aktar(k: Sahip, s: Oturum):
    sessions.olay(s, k, "veri_disa_aktarildi")
    veri = js({"kurulus": k.organizasyon.ad,
               "uyeler": [{"eposta": u.eposta, "ad_soyad": u.ad_soyad, "rol": u.rol, "aktif": u.aktif}
                          for u in accounts.kullanicilar(s, k.organizasyon_id)],
               "takip": commercial.takip_listesi(s, k.organizasyon_id), "alarmlar": commercial.alarmlar(s, k.organizasyon_id),
               "musteri_verisi": privacy.musteri_verisi(s, k.organizasyon_id)})
    return JSONResponse(veri, headers={"Content-Disposition": 'attachment; filename="dermaai_kurulus.json"'})


@app.post("/hesap/silme-talebi", status_code=202, tags=["hesap"])
def silme_talebi(i: SilmeIstegi, k: Sahip, s: Oturum):
    # Her kuruluşta yalnız bir sahip vardır. Eşzamanlı talepleri bu satır üzerinden serileştir.
    s.scalar(select(Kullanici.id).where(Kullanici.id == k.id).with_for_update())
    t = s.scalar(select(VeriTalebi).where(VeriTalebi.organizasyon_id == k.organizasyon_id,
                                          VeriTalebi.durum == "incelemede").limit(1))
    if t is None:
        t = VeriTalebi(organizasyon_id=k.organizasyon_id, kullanici_id=k.id)
        s.add(t)
        s.flush()
        sessions.olay(s, k, "silme_talebi")
    return {"id": t.id, "durum": t.durum}


@app.get("/ben", tags=["kimlik"])
def ben(k: Kul, s: Oturum):
    o = k.organizasyon
    kod = plans.etkin_plan_kodu(o)
    faktor = s.get(TotpFaktoru, k.id)
    satici_var = bool(s.scalar(select(SaticiBaglantisi.id).where(SaticiBaglantisi.organizasyon_id == o.id).limit(1))
                      or s.scalar(select(SaticiSiparisSatiri.id).where(SaticiSiparisSatiri.organizasyon_id == o.id).limit(1)))
    return {"id": k.id, "eposta": k.eposta, "ad_soyad": k.ad_soyad, "rol": k.rol,
            "mfa_etkin": bool(faktor and faktor.etkin),
            "platform_yonetimi": _platform_panel_yetkisi(k), "ekip_daveti": k.rol == "sahip",
            "haftalik_rapor": True, "satici_verisi_var": satici_var,
            "organizasyon": {"id": o.id, "ad": o.ad, "etkin_plan": kod, "etkin_plan_adi": plans.plan(kod).ad if kod else None,
                             "abonelik_durumu": o.abonelik_durumu, "abonelik_bitis": _deger(o.abonelik_bitis)}}


# ------------------------------------------------------------------ abonelik
@app.get("/abonelik", tags=["abonelik"])
def abonelik(k: Kul, s: Oturum):
    o = k.organizasyon
    kod = plans.etkin_plan_kodu(o)
    kullanim = {}
    if kod:
        p = plans.plan(kod)
        sayimlar = {"kullanici": (Kullanici, Kullanici.aktif.is_(True)), "takip": (TakipOgesi, True),
                    "alarm": (FiyatAlarmi, FiyatAlarmi.aktif.is_(True))}
        for ad, (model, filtre) in sayimlar.items():
            sayi = s.scalar(select(func.count()).select_from(model).where(model.organizasyon_id == o.id, filtre))
            limit = getattr(p, ad)
            kullanim[ad] = {"kullanilan": sayi, "limit": limit, "kalan": None if limit is None else max(0, limit - sayi)}
    return js({"etkin_plan": kod, "abonelik_durumu": o.abonelik_durumu, "abonelik_bitis": o.abonelik_bitis,
               "kullanim": kullanim,
               "talepler": [{"id": t.id, "plan_kodu": t.plan_kodu, "durum": t.durum, "saglayici": t.saglayici,
                             "test": t.saglayici == "hmac", "tutar": t.tutar, "para_birimi": t.para_birimi,
                             "olusturma": t.olusturma} for t in billing.talepler(s, k.organizasyon_id)]})


@app.post("/abonelik/iptal", tags=["abonelik"])
def abonelik_iptal(k: Sahip, s: Oturum):
    org = billing.abonelik_iptal(s, k)
    sessions.olay(s, k, "abonelik_iptal_edildi")
    return {"durum": org.abonelik_durumu, "bitis": org.abonelik_bitis}


@app.get("/yonetim/ozet", tags=["yonetim"])
def yonetim_ozet(k: Kul, s: Oturum):
    if not _platform_panel_yetkisi(k):
        raise HTTPException(403, "Platform yönetimi için yetki gerekiyor.")
    kuruluslar = s.execute(select(Organizasyon.abonelik_durumu, func.count()).group_by(Organizasyon.abonelik_durumu))
    talepler = s.scalars(select(DemoTalebi).order_by(DemoTalebi.id.desc()).limit(50))
    son = s.scalars(select(Organizasyon).order_by(Organizasyon.id.desc()).limit(50))
    return js({"abonelikler": [{"durum": durum, "adet": adet} for durum, adet in kuruluslar],
               "kuruluslar": [{"id": o.id, "ad": o.ad, "plan": plans.etkin_plan_kodu(o), "durum": o.abonelik_durumu} for o in son],
               "demo_talepleri": [{"sirket": t.sirket, "eposta": t.eposta, "olusturma": t.olusturma} for t in talepler]})


def _destek_kayitlari(s: Session, oid: int):
    q = select(DestekKaydi).where(DestekKaydi.organizasyon_id == oid).order_by(DestekKaydi.id.desc()).limit(50)
    return js([{"id": t.id, "konu": t.konu, "mesaj": t.mesaj, "durum": t.durum, "olusturma": t.olusturma} for t in s.scalars(q)])


@app.get("/destek", tags=["destek"])
def destek(k: Kul, s: Oturum):
    return _destek_kayitlari(s, k.organizasyon_id)


@app.post("/destek", status_code=201, tags=["destek"])
def destek_olustur(i: DestekIstegi, k: Kul, s: Oturum):
    konu, mesaj = i.konu.strip(), i.mesaj.strip()
    if len(konu) < 4 or len(mesaj) < 10:
        raise HTTPException(422, "Konu ve açıklama gerekli.")
    s.scalar(select(Organizasyon.id).where(Organizasyon.id == k.organizasyon_id).with_for_update())
    acik = s.scalar(select(func.count()).select_from(DestekKaydi).where(
        DestekKaydi.organizasyon_id == k.organizasyon_id, DestekKaydi.durum == "acik"))
    if acik >= 10:
        raise HTTPException(409, "Kuruluşunuzun açık destek kayıtları sınırına ulaştınız.")
    t = DestekKaydi(organizasyon_id=k.organizasyon_id, konu=konu, mesaj=mesaj)
    s.add(t)
    s.flush()
    return {"id": t.id, "durum": t.durum}


@app.get("/yonetim/kuruluslar/{oid}/operasyon", tags=["yonetim"])
def yonetim_kurulus(oid: Annotated[int, Path(gt=0)], k: Kul, istek_oturumu: Oturum):
    if not _platform_panel_yetkisi(k):
        raise HTTPException(403, "Platform yönetimi için yetki gerekiyor.")
    with _yonetim_oturumu(istek_oturumu, oid) as s:
        if s.get(Organizasyon, oid) is None:
            raise HTTPException(404, "Kuruluş bulunamadı.")
        s.add(GuvenlikOlayi(organizasyon_id=oid, kullanici_id=k.id, olay="platform_kurulus_incelemesi"))
        olaylar = s.scalars(select(GuvenlikOlayi).where(GuvenlikOlayi.organizasyon_id == oid).order_by(GuvenlikOlayi.id.desc()).limit(15))
        return js({"destek": _destek_kayitlari(s, oid), "kullanim": llm_usage.ozet(s, oid),
                   "saglayicilar": providers.durumlar(s, oid), "olaylar": [{"olay": o.olay, "zaman": o.zaman} for o in olaylar]})


@app.post("/yonetim/kuruluslar/{oid}/destek/{tid}/kapat", tags=["yonetim"])
def yonetim_destek_kapat(oid: Annotated[int, Path(gt=0)], tid: Annotated[int, Path(gt=0)], k: Kul, istek_oturumu: Oturum):
    if not _platform_panel_yetkisi(k):
        raise HTTPException(403, "Platform yönetimi için yetki gerekiyor.")
    with _yonetim_oturumu(istek_oturumu, oid) as s:
        t = s.scalar(select(DestekKaydi).where(DestekKaydi.id == tid, DestekKaydi.organizasyon_id == oid).with_for_update())
        if t is None:
            raise HTTPException(404, "Destek kaydı bulunamadı.")
        if t.durum != "kapali":
            t.durum = "kapali"
            s.add(GuvenlikOlayi(organizasyon_id=oid, kullanici_id=k.id, olay="platform_destek_kapatildi"))
        return {"durum": t.durum}


@contextmanager
def _yonetim_oturumu(istek_oturumu: Session, oid: int):
    if istek_oturumu.get_bind().dialect.name == "postgresql":
        with oturum() as s:
            tenant_bagla(s, oid)
            yield s
    else:
        yield istek_oturumu


@app.post("/abonelik/talep", status_code=202, tags=["abonelik"])
def plan_talebi(i: PlanTalebi, k: Sahip, s: Oturum):
    """Plan YALNIZ ödeme onaylanınca etkinleşir. Bu çağrı yetki vermez."""
    try:
        sonuc = billing.plan_talebi(s, k, i.plan_kodu)
        sessions.olay(s, k, "plan_talebi")
        return sonuc
    except Exception as e:
        _hata(e)


@app.post("/odeme/webhook/{saglayici}", tags=["abonelik"])
async def odeme_webhook(saglayici: str, istek: Request, s: Oturum):
    govde = bytearray()
    async for parca in istek.stream():
        if len(govde) + len(parca) > 8 * 1024:
            raise HTTPException(413, "Webhook gövdesi sınırı aşıyor.")
        govde.extend(parca)
    try:
        t = billing.webhook_isle(s, saglayici, bytes(govde), dict(istek.headers))
    except billing.OdemeHatasi as e:
        log.warning("webhook_reddedildi", extra={"saglayici": saglayici})
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    return {"talep_id": t.id, "durum": t.durum, "test": t.saglayici == "hmac"}


@app.get("/llm/kullanim", tags=["abonelik"])
def llm_kullanim(k: Yon, s: Oturum):
    return llm_usage.ozet(s, k.organizasyon_id)


# ------------------------------------------------------------------ kullanıcılar
@app.post("/kullanicilar/davet", status_code=201, tags=["hesap"])
def ekip_daveti(i: DavetIstegi, k: Sahip, s: Oturum):
    try:
        return {"kod": invitations.olustur(s, k, i.eposta, i.rol), "gecerlilik_saat": 24}
    except (ValueError, plans.PlanLimitiAsildi) as e:
        _hata(e)


@app.post("/auth/davet-kabul", status_code=201, tags=["kimlik"])
def davet_kabul(i: DavetKabul, s: Oturum):
    try:
        k = invitations.kabul(s, i.kod, i.eposta, i.sifre)
        return {"kullanici_id": k.id}
    except (ValueError, plans.PlanLimitiAsildi) as e:
        _hata(e)
    except IntegrityError:
        raise HTTPException(409, "Bu e-posta zaten kayıtlı.") from None


@app.get("/kullanicilar", tags=["hesap"])
def kullanicilar(k: Yon, s: Oturum):
    return [{"id": u.id, "eposta": u.eposta, "ad_soyad": u.ad_soyad, "rol": u.rol, "aktif": u.aktif}
            for u in accounts.kullanicilar(s, k.organizasyon_id)]


@app.post("/kullanicilar", status_code=201, tags=["hesap"])
def kullanici_ekle(i: KullaniciIstegi, k: Yon, s: Oturum):
    try:
        u = accounts.kullanici_ekle(s, k, i.eposta, i.sifre, i.rol, i.ad_soyad)
        sessions.olay(s, k, "uye_eklendi")
    except Exception as e:
        _hata(e)
    return {"id": u.id}


@app.patch("/kullanicilar/{kid}", tags=["hesap"])
def kullanici_durum(kid: int, aktif: bool, k: Yon, s: Oturum):
    try:
        accounts.kullanici_durumu(s, k, kid, aktif)
        if not aktif:
            sessions.tumunu_iptal_et(s, kid)
        sessions.olay(s, k, "uye_durumu_degisti")
    except accounts.YetkiHatasi:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kullanıcı bulunamadı.")
    except plans.PlanLimitiAsildi as e:
        _hata(e)
    return {"id": kid, "aktif": aktif}


# ------------------------------------------------------------------ veri & analiz
@app.get("/analiz/haftalik-ozet", tags=["analiz"])
def haftalik_ozet(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek"):
    df = _veri(s, f, k, mod)
    tarama = dataset.aktif_tarama(s, mod)
    bas = simdi() - dt.timedelta(days=7)
    kaynak = analysis.kaynak_bilgisi(s, mod)
    if tarama is None or plans._tz(tarama.baslangic) < bas:
        return js({"kaynak": kaynak, "baslangic": bas, "gerekce": "Son 7 günde uygun bir gözlem bulunamadı."})
    sayilar = analysis.genel_bakis(df)
    kategoriler = market.kategori_firsat_skoru(market.kategori_ozeti(df)).head(3)
    return js({"kaynak": kaynak, "baslangic": bas, "urun": sayilar["urun"], "marka": sayilar["marka"],
               "medyan_fiyat": sayilar["medyan_fiyat"], "firsatlar": kategoriler})


@app.get("/veri/kaynak", tags=["veri"])
def kaynak(k: Kul, s: Oturum, mod: Mod = "gercek"):
    return js(analysis.kaynak_bilgisi(s, mod))


@app.get("/urunler", tags=["veri"])
def urunler(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek", arama: str | None = Query(None, max_length=100),
            limit: int = Query(200, ge=1, le=5000), offset: int = Query(0, ge=0),
            sirala: Literal["ad", "marka", "fiyat"] | None = None, azalan: bool = False):
    df = _veri(s, f, k, mod)
    if arama:
        duzeltme = str.maketrans("Iİ", "ıi")
        aranan = arama.translate(duzeltme).casefold()
        df = df[df["ad"].str.translate(duzeltme).str.casefold().str.contains(aranan, na=False, regex=False)
                | df["marka"].str.translate(duzeltme).str.casefold().str.contains(aranan, na=False, regex=False)]
    if sirala:
        df = df.sort_values([sirala, "urun_id"], ascending=[not azalan, True], na_position="last")
    elif offset:
        raise HTTPException(422, "Sayfalama için sıralama seçin.")
    return js(df.iloc[offset:offset + limit].drop(columns=["ozellikler"]))


@app.get("/urunler/karsilastir", tags=["veri"])
def urun_karsilastir(k: Kul, s: Oturum, f: Flt, ids: Annotated[list[int], Query(min_length=2, max_length=4)], mod: Mod = "gercek"):
    """2–4 ürünü yan yana karşılaştırır (birim/kategori uyumu açıkça denetlenir; satış adedi uydurulmaz)."""
    df = _veri(s, f, k, mod)
    try:
        sonuc = pricing.urun_karsilastir(df, ids)
    except LookupError as e:
        raise HTTPException(404, str(e)) from None
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    tarama = dataset.aktif_tarama(s, mod)
    return js({**sonuc, "veri_tarihi": tarama.baslangic if tarama else None})


def _zengin(s: Session, f: Filtre, k: Kullanici, mod: str):
    from ..analytics import market_intel
    df = _veri(s, f, k, mod)
    return market_intel.birlestir(df, dataset.zengin_alanlar(s, mod)), dataset.aktif_tarama(s, mod)


@app.get("/pazar/kategori-agaci", tags=["pazar"])
def pazar_kategori_agaci(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek"):
    """Dinamik kategori ağacı (katalogdaki yollardan). Satıcı hesabı gerekmez."""
    from ..analytics import market_intel
    d, t = _zengin(s, f, k, mod)
    return js({**market_intel.kategori_agaci(d), "veri_tarihi": t.baslangic if t else None})


@app.get("/pazar/kategori-detay", tags=["pazar"])
def pazar_kategori_detay(k: Kul, s: Oturum, f: Flt, yol: Annotated[str, Query(min_length=1, max_length=400, description="Düğüm yolu, ör. 'Yüz Bakımı > Serum'")], mod: Mod = "gercek"):
    """Seçilen kategoriye (ve alt kategorilerine) ait kapsamlı analiz. Satıcı hesabı gerekmez."""
    from ..analytics import market_intel
    d, t = _zengin(s, f, k, mod)
    try:
        r = market_intel.kategori_detay(d, analysis.filtreli_gecmis(s, f, k.organizasyon_id, mod), yol, t.baslangic if t else None)
    except LookupError as e:
        raise HTTPException(404, str(e)) from None
    return js({**r, "veri_tarihi": t.baslangic if t else None})


@app.get("/pazar/veri-kalitesi", tags=["pazar"])
def pazar_veri_kalitesi(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek"):
    from ..analytics import market_intel
    d, t = _zengin(s, f, k, mod)
    r = market_intel.veri_kalitesi(d, t.baslangic if t else None)
    r.pop("urun_skorlari", None)
    return js({**r, "yeni_urunler": market_intel.yeni_urunler(analysis.filtreli_gecmis(s, f, k.organizasyon_id, mod)), "veri_tarihi": t.baslangic if t else None})


@app.get("/pazar/toplayici-durumu", tags=["pazar"])
def pazar_toplayici_durumu(k: Kul, s: Oturum):
    """Salt okunur: Trendyol web toplayıcı izin/robots durumu, kayıtlı kategoriler, teklif ve kalite özeti. Canlı istek atmaz."""
    from sqlalchemy import inspect as sa_inspect
    from ..scraping.izin import izin_durumu
    from ..services import motor_durum, pazar_teklif as pt
    tablolar = set(sa_inspect(s.get_bind()).get_table_names())
    hazir = {"market_offers", "market_source_state", "market_scrape_categories"} <= tablolar
    if hazir:
        ozetler = {o["kod"]: o for o in pt.platform_ozeti(s)}
        ty_ozet = ozetler.get("trendyol", {})
        kats = pt.kategoriler(s, "trendyol")
    else:
        izin = izin_durumu("trendyol")
        ty_ozet = {"kod": "trendyol", "ad": "Trendyol", "teklif_sayisi": 0, "eslesen_teklif": 0, "ortalama_kalite": None,
                   "son_basarili_guncelleme": None, "durduruldu": False, "durdurma_nedeni": None,
                   "canli_izinli": izin.canli_izinli, "izin_eksikleri": izin.eksikler, "robots": izin.robots_notu,
                   "kosullar": izin.kosullar_notu, "veri_turu": "kayitli_ornek_veya_izinli_dosya"}
        kats = []
    return js({
        "etkin_platform": "trendyol",
        "ertelenen_platformlar": ["amazon_tr", "hepsiburada"],
        "tablo_hazir": hazir,
        "not": "Şimdilik yalnız Trendyol üzerinde ilerlenmektedir; Amazon Türkiye ve Hepsiburada ertelenmiştir. Canlı toplama yazılı izin olmadan kapalıdır.",
        "trendyol": {**ty_ozet, "kategori_sayisi": len(kats), "kategoriler": kats[:50]},
        "kontrol": pt.kontrol_merkezi(s, "trendyol") if hazir and "market_scrape_runs" in tablolar else None,
        "motor_dosya": motor_durum.oku(),
    })


def _teklif_tablolari_hazir(s) -> bool:
    from sqlalchemy import inspect as sa_inspect
    return {"market_offers", "market_offer_prices"} <= set(sa_inspect(s.get_bind()).get_table_names())


@app.get("/pazar/teklifler", tags=["pazar"])
def pazar_teklifler(k: Kul, s: Oturum, mod: Mod = "gercek", platform: str | None = None, arama: Annotated[str | None, Query(max_length=120)] = None,
                    kategori: Annotated[str | None, Query(max_length=120)] = None, marka: Annotated[str | None, Query(max_length=120)] = None,
                    limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    """Trendyol teklifleri: ürün → varyant → satıcı teklifleri. gercek: sentetik olmayan; demo: yalnız sentetik (test) çıktı."""
    from ..services import teklif_analiz as ta
    if platform is not None:
        from .platform_router import teklifler
        return teklifler(k, s, platform, arama, limit, offset)
    if not _teklif_tablolari_hazir(s):
        return js({"toplam_urun": 0, "toplam_teklif": 0, "urunler": [], "mod": mod, "tablo_hazir": False})
    return js({**ta.teklif_listesi(s, mod, arama, kategori, marka, limit, offset), "tablo_hazir": True})


@app.get("/pazar/teklifler/{urun_id}", tags=["pazar"])
def pazar_teklif_ayrinti(urun_id: Annotated[str, Path(pattern=r"^\d{1,20}$")], k: Kul, s: Oturum, mod: Mod = "gercek"):
    from ..services import teklif_analiz as ta
    if not _teklif_tablolari_hazir(s):
        raise HTTPException(404, "Teklif tabloları bu ortamda yok.")
    try:
        return js(ta.urun_ayrintisi(s, urun_id, mod))
    except LookupError as e:
        raise HTTPException(404, str(e)) from None


@app.get("/pazar/teklif-analizi", tags=["pazar"])
def pazar_teklif_analizi(k: Kul, s: Oturum, mod: Mod = "gercek"):
    """Teklif katmanında kategori/alt kategori, marka ve rakip özeti, fiyat değişimleri ve içgörü kartları."""
    from ..services import teklif_analiz as ta
    if not _teklif_tablolari_hazir(s):
        return js({"teklif_sayisi": 0, "kategoriler": [], "markalar": [], "degisimler": [], "icgoruler": [], "mod": mod, "tablo_hazir": False})
    return js({**ta.kategori_marka_ozeti(s, mod), "fiyat_degisimleri": ta.fiyat_degisimleri(s, mod), "icgoruler": ta.icgoruler(s, mod), "tablo_hazir": True})


@app.get("/urunler/{urun_id}/benzer", tags=["veri"])
def urun_benzer(urun_id: int, k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek", limit: int = Query(6, ge=1, le=20)):
    """Çok faktörlü ürün benzerliği (kategori, içerik/INCI, özellikler, fiyat yakınlığı). Satıcı hesabı gerekmez."""
    from ..analytics import formulation
    df, tarama = _zengin(s, f, k, mod)
    try:
        sonuc = pricing.benzer_urunler(df, urun_id, limit=limit)
    except LookupError as e:
        raise HTTPException(404, str(e)) from None
    sonuc["formul_benzerleri"] = formulation.benzer_formuller(df, urun_id, n=limit)
    return js({**sonuc, "veri_tarihi": tarama.baslangic if tarama else None})


@app.get("/urunler/{urun_id}/detay", tags=["veri"])
def urun_detay(urun_id: int, k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek"):
    """Ürün bazlı analiz: güncel değerler, fiyat geçmişi, kategori içi konum, yakın fiyatlı ve benzer ürünler, eksik alanlar. Satıcı hesabı gerekmez."""
    from ..analytics import market_intel
    df, tarama = _zengin(s, f, k, mod)
    try:
        sonuc = pricing.urun_detay(df, analysis.filtreli_gecmis(s, f, k.organizasyon_id, mod), urun_id)
    except LookupError as e:
        raise HTTPException(404, str(e)) from None
    satir = df[df["urun_id"] == urun_id].iloc[0].to_dict()
    sonuc["teklifler"] = market_intel.teklif_ozeti(satir)
    sonuc["yorum_ozeti"] = satir.get("yorum_ozeti") if isinstance(satir.get("yorum_ozeti"), dict) else None
    sonuc["kategori_yolu"] = satir.get("yol")
    sonuc["kalite_skoru"] = market_intel.veri_kalitesi(df, tarama.baslangic if tarama else None)["urun_skorlari"].get(urun_id)
    sonuc["benzer_urunler"] = pricing.benzer_urunler(df, urun_id)
    return js({**sonuc, "veri_tarihi": tarama.baslangic if tarama else None, "kaynak": ((tarama.parametreler or {}).get("kaynak_adi") or tarama.kaynak) if tarama else None})


@app.get("/urunler/kategoriler", tags=["veri"])
def urun_kategorileri(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek"):
    return sorted(_veri(s, f, k, mod)["yaprak_kategori"].dropna().unique().tolist())


@app.get("/analiz/genel", tags=["analiz"])
def genel(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek"):
    return js(analysis.genel_bakis(_veri(s, f, k, mod)))


@app.get("/analiz/fiyat-dagilimi", tags=["analiz"])
def fiyat_dagilimi(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek"):
    df = _veri(s, f, k, mod)
    fiyat = df["fiyat"]
    fiyat = fiyat[np.isfinite(fiyat)]
    if fiyat.empty:
        return {"kapsam": len(df), "fiyatli": 0, "araliklar": []}
    alt = math.floor(fiyat.min())
    genislik = max(1, math.ceil((fiyat.max() - alt + 1) / 6))
    gruplar = ((fiyat - alt) // genislik).astype(int).clip(upper=5).value_counts()
    return {"kapsam": len(df), "fiyatli": len(fiyat), "araliklar": [
        {"alt": alt + i * genislik, "ust": alt + (i + 1) * genislik, "adet": int(gruplar.get(i, 0))} for i in range(6)
    ]}


@app.get("/analiz/kategori", tags=["analiz"])
def kategori(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek",
             grup: str = Query("yaprak_kategori", pattern="^(yaprak_kategori|bolge)$")):
    df = _veri(s, f, k, mod)
    return js({**analysis.kategori_analizi(df, grup), **analysis.analiz_izi(s, df, mod, "firsat_kategori", "rekabet"),
               "firsat_agirliklari": market.FIRSAT_AGIRLIKLARI})


@app.get("/analiz/urun", tags=["analiz"])
def urun(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek", limit: int = Query(200, ge=1, le=2000)):
    df = _veri(s, f, k, mod)
    r = analysis.urun_analizi(df)
    return js({"firsat": r["firsat"].drop(columns=["ozellikler"]).head(limit), "anomali": r["anomali"].drop(columns=["ozellikler"]),
               **analysis.analiz_izi(s, df, mod, "firsat_urun", "anomali"), "firsat_agirliklari": market.URUN_FIRSAT_AGIRLIKLARI})


@app.get("/analiz/marka", tags=["analiz"])
def marka(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek", rakip: Annotated[list[str] | None, Query()] = None):
    df = _veri(s, f, k, mod)
    return js({**analysis.marka_analizi(df, rakip), **analysis.analiz_izi(s, df, mod, "rekabet")})


@app.get("/analiz/birim-fiyat", tags=["analiz"])
def birim_fiyat(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek", kategori_secimi: str | None = Query(None, max_length=200),
                birim: Literal["ml", "g"] | None = None, offset: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=200)):
    df = _veri(s, f, k, mod)
    sonuc = pricing.birim_fiyat_karsilastir(df)
    kategoriler = sorted(sonuc["yaprak_kategori"].unique())
    if kategori_secimi:
        sonuc = sonuc[sonuc["yaprak_kategori"] == kategori_secimi]
    if birim:
        sonuc = sonuc[sonuc["birim"] == birim]
    return js({"satirlar": sonuc.iloc[offset:offset + limit], "toplam": len(sonuc), "kategoriler": kategoriler,
               **analysis.analiz_izi(s, df, mod, "birim_fiyat")})


@app.get("/analiz/icerik-trendi", tags=["analiz"])
def icerik_trendi(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek", tur: Literal["baslik", "formulasyon"] = "baslik"):
    try:
        return js(analysis.icerik_trendi(s, f, k.organizasyon_id, mod, formulasyon=tur == "formulasyon"))
    except Exception as e:
        _hata(e)


@app.get("/analiz/yz", tags=["analiz"])
def yz(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek", favori_dahil: bool = False,
       min_support: float = Query(0.01, gt=0, le=1), min_confidence: float = Query(0.2, gt=0, le=1),
       kume: int | None = Query(None, ge=2, le=8)):
    r = analysis.yz_analizi(s, _veri(s, f, k, mod), k.organizasyon_id, favori_dahil, min_support, min_confidence, kume, mod, f=f)
    for anahtar in ("segment", "anomali", "cok_degiskenli_anomali"):
        r[anahtar] = r[anahtar].drop(columns=["ozellikler"], errors="ignore")
    return js(r)


@app.get("/analiz/danisman", tags=["analiz"])
def danisman_(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek", bolge_odak: str | None = None, llm: bool = False,
              soru: str | None = Query(None, max_length=500)):
    try:
        df = analysis.veri(s, f, k.organizasyon_id, mod)
        return js(analysis.danisman(s, df, k.organizasyon_id, k.id, bolge_odak, llm, soru, mod))
    except Exception as e:
        _hata(e)


@app.get("/fiyat/takip", tags=["fiyat"])
def fiyat(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek"):
    try:
        r = analysis.fiyat_takibi(s, f, mod, k.organizasyon_id)
    except Exception as e:
        _hata(e)
    return js({alan: veri for alan, veri in r.items() if alan != "gecmis"})


@app.get("/fiyat/endeks", tags=["fiyat"])
def fiyat_endeksi(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek",
                  grup: str = Query("bolge", pattern="^(bolge|marka|yaprak_kategori)$")):
    """Eşleştirilmiş ürün medyanıyla zincirlenen fiyat endeksi. Yeterli tarama yoksa `yeterli=false`."""
    try:
        return js(analysis.fiyat_endeksi(s, f, k.organizasyon_id, mod, grup))
    except Exception as e:
        _hata(e)


@app.get("/veri/saglayicilar", tags=["veri"])
def saglayicilar(k: Kul, s: Oturum):
    """Her veri kaynağının hazır olup olmadığı ve eksikleri (ör. API anahtarı yok)."""
    return js(providers.durumlar(s, k.organizasyon_id))


@app.get("/veri/baglanti-merkezi", tags=["veri"])
def veri_baglanti_merkezi(k: Kul, s: Oturum):
    """Kaynak durumu, kredi sayaçları, gerçek katalog kapsamı, kullanılabilir analizler ve eksik gereksinimler (salt okunur)."""
    from dataclasses import asdict
    from ..services import veri_merkezi
    return js(veri_merkezi.ozet(s, k.organizasyon_id, [asdict(d) for d in providers.durumlar(s, k.organizasyon_id)]))


def _dosya_yetkileri(k: Kullanici, s: Session) -> dict:
    cfg = ayarlar()
    motor_url = s.get_bind().url
    izole_demo = (cfg.ortam != "production" and motor_url.database == "dermaai_demo" and
                 motor_url.get_backend_name() == "postgresql" and motor_url.host in {"localhost", "127.0.0.1"})
    gercek = cfg.dosya_aktarim_modu == "gercek" and motor_url.database != "dermaai_demo" and _platform_yetkili(k)
    return {"inceleme": gercek or (cfg.dosya_aktarim_modu == "demo" and izole_demo),
            "aktarim": gercek, "azami_bayt": providers.licensed_file.DOSYA_LIMITI}


@app.get("/veri/aktarim", tags=["veri"])
def aktarim_yetkileri(k: Kul, s: Oturum):
    return _dosya_yetkileri(k, s)


def _dosya_sonucu(s: Session, govde: bytes, dosya: str, kaynak: str, lisans: str, veri_tarihi: str, islem: str):
    sonuc, kayitlar = providers.LisansliDosyaSaglayici().ayikla(govde, dosya, kaynak, lisans, veri_tarihi)
    if islem == "incele":
        return ingestion.dosyayi_incele(sonuc, kayitlar)
    t = ingestion.dosya_etl(s, sonuc, kayitlar)
    return {"tarama_id": t.id, "durum": t.durum, "tekil_urun": t.tekil_urun, "terfi": t.terfi,
            "gerekceler": t.terfi_gerekceleri, "kalite": t.kalite, "hatalar": [
                {"satir": h.url, "asama": h.asama, "mesaj": h.mesaj} for h in t.hatalar]}


@app.post("/veri/aktarim", tags=["veri"])
async def dosya_aktar(istek: Request, k: Kul, s: Oturum,
                      dosya: Annotated[str, Query(min_length=1, max_length=200)],
                      kaynak: Annotated[str, Query(min_length=1, max_length=200)],
                      lisans: Annotated[str, Query(min_length=1, max_length=200)],
                      veri_tarihi: Annotated[str, Query(min_length=10, max_length=40)],
                      islem: Literal["incele", "aktar"] = "incele", hak_onayi: bool = False):
    yetki = _dosya_yetkileri(k, s)
    if not yetki["inceleme"] or (islem == "aktar" and not yetki["aktarim"]):
        raise HTTPException(403, "Bu ortamda dosya işlemi için yetki yok.")
    if islem == "aktar" and not hak_onayi:
        raise HTTPException(422, "Aktarım için veri kullanım hakkı onayı gerekli.")
    govde = bytearray()
    async for parca in istek.stream():
        if len(govde) + len(parca) > yetki["azami_bayt"]:
            raise HTTPException(413, "Dosya 5 MiB sınırını aşıyor.")
        govde.extend(parca)
    try:
        sonuc = await run_in_threadpool(_dosya_sonucu, s, bytes(govde), dosya, kaynak, lisans, veri_tarihi, islem)
        if islem == "aktar":
            sessions.olay(s, k, "dosya_aktarim_denendi")
        return sonuc
    except ValueError as e:
        raise HTTPException(422, str(e)) from None


@app.get("/rapor", tags=["rapor"])
def rapor(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek", bicim: str = Query("xlsx", pattern="^(xlsx|pdf)$"),
          kapsam: str = Query("Filtrelenmiş veri", max_length=120), donem: Literal["guncel", "haftalik"] = "guncel"):
    try:
        df = _veri(s, f, k, mod)
        if donem == "haftalik":
            bas = simdi() - dt.timedelta(days=7)
            tarama = dataset.aktif_tarama(s, mod)
            if tarama is None or plans._tz(tarama.baslangic) < bas:
                raise HTTPException(404, "Son 7 günde rapora uygun bir gözlem bulunamadı.")
            kapsam = f"Haftalık yönetici raporu · {bas.date()} sonrası en güncel gözlem · filtrelenmiş veri"
        govde = analysis.rapor(s, df, bicim, kapsam, k.organizasyon_id, mod)
    except HTTPException:
        raise
    except Exception as e:
        _hata(e)
    tur = "application/pdf" if bicim == "pdf" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    ad = "dermaai_haftalik_rapor" if donem == "haftalik" else "dermaai_rapor"
    return Response(govde, media_type=tur, headers={"Content-Disposition": f'attachment; filename="{ad}.{bicim}"'})


@app.get("/rapor/haftalik", tags=["rapor"])
def haftalik_raporlar(k: Kul, s: Oturum):
    ayar = s.get(HaftalikRaporAyari, k.organizasyon_id)
    if not plans.etkin_plan_kodu(k.organizasyon):
        raise HTTPException(402, "Raporlar için etkin paket gerekli.")
    haftalar = s.scalars(select(HaftalikRapor.hafta).where(HaftalikRapor.organizasyon_id == k.organizasyon_id)
                         .order_by(HaftalikRapor.hafta.desc()).limit(12))
    return {"etkin": bool(ayar and ayar.etkin), "haftalar": list(haftalar)}


class HaftalikRaporIstegi(BaseModel):
    etkin: bool


@app.post("/rapor/haftalik", tags=["rapor"])
def haftalik_rapor_ayari(i: HaftalikRaporIstegi, k: Sahip, s: Oturum):
    from ..services.weekly_reports import rapor_kilidi
    rapor_kilidi(s, k.organizasyon_id)
    s.scalar(select(Organizasyon.id).where(Organizasyon.id == k.organizasyon_id).with_for_update())
    if i.etkin and not plans.etkin_plan_kodu(k.organizasyon):
        raise HTTPException(402, "Raporlar için etkin paket gerekli.")
    ayar = s.get(HaftalikRaporAyari, k.organizasyon_id)
    if ayar is None:
        ayar = HaftalikRaporAyari(organizasyon_id=k.organizasyon_id)
        s.add(ayar)
    ayar.etkin = i.etkin
    return {"etkin": ayar.etkin}


@app.get("/rapor/haftalik/{hafta}", tags=["rapor"])
def haftalik_rapor_indir(hafta: dt.date, k: Kul, s: Oturum):
    if not plans.etkin_plan_kodu(k.organizasyon):
        raise HTTPException(402, "Raporlar için etkin paket gerekli.")
    rapor = s.get(HaftalikRapor, (k.organizasyon_id, hafta))
    if rapor is None:
        raise HTTPException(404, "Bu haftaya ait rapor bulunamadı.")
    if dataset.gosterilemeyen_veri_var(s):
        raise HTTPException(403, "Bir veri kaynağı durdurulduğu veya kullanım hakkı değiştiği için kayıtlı raporlar geçici olarak kapalı.")
    return Response(rapor.govde, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="dermaai-{hafta}.xlsx"'})


# ------------------------------------------------------------------ ticari (organizasyona özel)
@app.get("/takip", tags=["ticari"])
def takip_listesi(k: Kul, s: Oturum):
    return js(commercial.takip_listesi(s, k.organizasyon_id))


@app.post("/takip", status_code=201, tags=["ticari"])
def takip_ekle(i: TakipIstegi, k: Yazar, s: Oturum):
    try:
        o = commercial.takip_ekle(s, k.organizasyon_id, i.tur, i.referans, i.etiket)
    except Exception as e:
        _hata(e)
    return {"id": o.id}


@app.delete("/takip/{oid}", tags=["ticari"])
def takip_sil(oid: int, k: Yazar, s: Oturum):
    if not commercial.takip_sil(s, k.organizasyon_id, oid):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kayıt bulunamadı.")
    return {"silindi": oid}


@app.get("/alarmlar", tags=["ticari"])
def alarmlar(k: Kul, s: Oturum):
    return js(commercial.alarmlar(s, k.organizasyon_id))


@app.post("/alarmlar", status_code=201, tags=["ticari"])
def alarm_ekle(i: AlarmIstegi, k: Yazar, s: Oturum):
    try:
        a = commercial.alarm_ekle(s, k.organizasyon_id, i.urun_id, i.kural, i.esik)
    except Exception as e:
        _hata(e)
    return {"id": a.id}


@app.delete("/alarmlar/{aid}", tags=["ticari"])
def alarm_sil(aid: int, k: Yazar, s: Oturum):
    if not commercial.alarm_sil(s, k.organizasyon_id, aid):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Alarm bulunamadı.")
    return {"pasif": aid}


@app.get("/alarmlar/olaylar", tags=["ticari"])
def olaylar(k: Kul, s: Oturum):
    return js(commercial.alarm_olaylari(s, k.organizasyon_id))


# ------------------------------------------------------------------ veri toplama (yönetici)
@app.get("/taramalar", tags=["veri"])
def taramalar(k: Kul, s: Oturum, mod: Mod | None = None,
              limit: int | None = Query(None, ge=1, le=200), offset: int = Query(0, ge=0)):
    return js(dataset.taramalar(s, k.organizasyon_id, mod=mod, limit=limit, offset=offset))


@app.get("/taramalar/{tid}", tags=["veri"])
def tarama(tid: int, k: Kul, s: Oturum, mod: Mod | None = None):
    d = dataset.tarama_detay(s, tid)
    if d is None:
        raise HTTPException(404, "Tarama bulunamadı.")
    t = d["tarama"]
    if mod is not None and t.karantina != (mod == "demo"):
        raise HTTPException(404, "Tarama bulunamadı.")
    if t.kaynak in SATICI_TARAMA_KAYNAKLARI and (t.parametreler or {}).get("organizasyon_id") != k.organizasyon_id:
        raise HTTPException(404, "Tarama bulunamadı.")  # başka müşterinin satıcı senkronu görünmez
    kaynak = t.parametreler or {}
    iz = {"kaynak_adi": kaynak.get("kaynak_adi"), "bicim": kaynak.get("bicim"), "icerik_sha256": t.ham_sha256,
          "veri_zamani": t.baslangic, "tamamlanma": t.bitis}
    if _platform_yetkili(k):
        iz["lisans"] = kaynak.get("lisans")
    return js({"id": t.id, "kaynak": t.kaynak, "durum": t.durum, "kapsama": t.kapsama, "terfi": t.terfi, "iz": iz,
               "karantina": t.karantina, "terfi_gerekceleri": t.terfi_gerekceleri, "kalite": d["kalite"],
               "hatalar": d["hatalar"], "notlar": t.notlar})


@app.post("/taramalar/kamu", tags=["veri"])
def kamu_tarama(k: Platform, s: Oturum, sayfa: int = Query(3, ge=1, le=20)):
    try:
        t = collection.kamu_taramasi(s, sayfa=sayfa, gunluk=lambda m: None)
    except Exception as e:
        _hata(e)
    return {"tarama_id": t.id, "durum": t.durum, "terfi": t.terfi, "gerekceler": t.terfi_gerekceleri}


@app.post("/satici/baglanti", tags=["satıcı"])
def satici_baglanti(i: SaticiIstegi, k: Yon, s: Oturum):
    try:
        plans.ozellik_gerekli(k.organizasyon, "satici_api", "Satıcı API bağlantısı Professional ve Enterprise planlarda vardır.")
        collection.satici_baglantisi_kaydet(s, k.organizasyon_id, i.satici_id, i.api_anahtari, i.api_sirri)
        sessions.olay(s, k, "satici_anahtari_guncellendi")
    except RuntimeError:
        raise HTTPException(500, "Sunucu şifreleme anahtarı yapılandırılmamış.")
    except Exception as e:
        _hata(e)
    return {"kaydedildi": True}


@app.post("/satici/senkron", tags=["satıcı"])
def satici_senkron(k: Yon, s: Oturum, gun: int = Query(30, ge=1, le=90), artimli: bool = False):
    try:
        plans.ozellik_gerekli(k.organizasyon, "satici_api", "Satıcı API bağlantısı Professional ve Enterprise planlarda vardır.")
        t = collection.satici_senkron(s, k.organizasyon_id, gun, artimli=artimli)
    except Exception as e:
        _hata(e)
    magaza = (t.parametreler or {}).get("magaza")
    return {"tarama_id": t.id, "durum": t.durum, "satir": t.kayit_sayisi, "urun": t.tekil_urun, "magaza": magaza,
            "hata_sayisi": len(t.hatalar), "aciklama": collection.magaza_aciklamasi(magaza, t.kayit_sayisi) if not t.kayit_sayisi else ""}


@app.post("/satici/hakedis-mutabakat", tags=["satıcı"])
def satici_hakedis_mutabakat(k: Yon, s: Oturum, gun: int = Query(14, ge=1, le=30), komisyon_tabani: Literal["kdv_haric", "kdv_dahil"] = "kdv_haric",
                             komisyona_kdv_ekle: bool = False):
    """Salt okunur: Trendyol hakediş kayıtlarını (settlements) çeker ve mutabakat hesaplar. Mağazada hiçbir şeyi değiştirmez, hakediş saklanmaz."""
    if not _agir_istek.acquire(blocking=False):
        raise HTTPException(429, "Analiz kapasitesi dolu. Tekrar deneyin.", headers={"Retry-After": "5"})
    try:
        plans.ozellik_gerekli(k.organizasyon, "satici_api", "Satıcı API bağlantısı Professional ve Enterprise planlarda vardır.")
        return js(collection.hakedis_mutabakat(s, k.organizasyon_id, gun, komisyon_tabani=komisyon_tabani, komisyona_kdv_ekle=komisyona_kdv_ekle))
    except Exception as e:
        _hata(e)
    finally:
        _agir_istek.release()


@app.get("/satici/iade-ozeti", tags=["satıcı"])
def satici_iade_ozeti(k: Yon, s: Oturum, gun: int = Query(30, ge=1, le=90)):
    """Salt okunur iade özeti (Trendyol getClaims). Kişisel veri okunmaz, hiçbir şey saklanmaz."""
    try:
        plans.ozellik_gerekli(k.organizasyon, "satici_api", "Satıcı API bağlantısı Professional ve Enterprise planlarda vardır.")
        return js(collection.iade_ozeti(s, k.organizasyon_id, gun))
    except Exception as e:
        _hata(e)


@app.post("/satici/test", tags=["satıcı"])
def satici_test(k: Yon, s: Oturum):
    """Saklanan anahtarla Trendyol'a tek bir okuma isteği atar."""
    try:
        plans.ozellik_gerekli(k.organizasyon, "satici_api", "Satıcı API bağlantısı Professional ve Enterprise planlarda vardır.")
        return collection.satici_baglanti_testi(s, k.organizasyon_id)
    except Exception as e:
        _hata(e)


@app.delete("/satici/baglanti", tags=["satıcı"])
def satici_baglanti_sil(k: Yon, s: Oturum):
    if not collection.satici_baglantisi_sil(s, k.organizasyon_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Satıcı bağlantısı yok.")
    return {"silindi": True}


@app.get("/satis/ozet", tags=["satıcı"])
def satis_ozet(k: Kul, s: Oturum):
    """Gerçek satış ve katalog fiyat geçmişi: yalnız bu organizasyonun bağlı satıcı hesabı."""
    try:
        return js(analysis.satis_raporu(s, k.organizasyon_id))
    except Exception as e:
        _hata(e)


# Satış/kârlılık, radar ve kozmetik istihbaratı uçları ayrı modülde (bu dosyanın büyümesini sınırlar).
from .satis_router import router as _satis_router  # noqa: E402

app.include_router(_satis_router)

# Çok platformlu pazar (Trendyol/Amazon TR/Hepsiburada) salt okunur uçları.
from .platform_router import router as _platform_router  # noqa: E402

app.include_router(_platform_router)

# Kaynak kaydı, veri durumu ve açık veri uçları (bağımlılıklar yukarıda tanımlandığı için sonda).
from .yonetisim_router import router as _yonetisim_router  # noqa: E402

app.include_router(_yonetisim_router)
