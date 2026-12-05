"""DermaAI REST API (FastAPI). Yalnız servis katmanını çağırır.

Çalıştırma: uvicorn dermaai.api.main:app
Güvenlik: JWT, rol + plan kontrolü (backend'de), organizasyon izolasyonu, hız sınırı, maskeli JSON log,
istek kimliği, iç hata ayrıntısı istemciye dönmez.
"""
from __future__ import annotations

import datetime as dt
import logging
import math
import os
import time
import uuid
from typing import Annotated, Literal

import jwt
import numpy as np
import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import __version__
from ..db.models import Kullanici
from ..db.session import _fabrika, motor
from ..logging_config import istek_kimligi, kur
from ..services import accounts, analysis, billing, collection, commercial, dataset, llm_usage, plans
from ..services.security import token_coz
from .ratelimit import MUAF, HizSiniri, kural

kur()
log = logging.getLogger("dermaai.api")
hiz = HizSiniri()

app = FastAPI(title="DermaAI API", version=__version__,
              description="Beauty & Skincare Market Intelligence: Trendyol kişisel bakım pazarı için B2B analitik.")
_kokenler = [k.strip() for k in os.getenv("CORS_ORIGINS", "").split(",") if k.strip()]
if _kokenler:
    app.add_middleware(CORSMiddleware, allow_origins=_kokenler, allow_methods=["GET", "POST", "DELETE", "PATCH"],
                       allow_headers=["Authorization", "Content-Type"])


# ------------------------------------------------------------------ ara katmanlar
def _istemci_ip(istek: Request) -> str:
    if os.getenv("TRUST_PROXY_HEADERS", "false").lower() == "true":
        xff = istek.headers.get("x-forwarded-for")
        if xff:
            return xff.split(",")[0].strip()
    return istek.client.host if istek.client else "bilinmiyor"


@app.middleware("http")
async def istek_ara_katmani(istek: Request, sonraki):
    rid = istek.headers.get("x-request-id") or uuid.uuid4().hex[:16]
    jeton = istek_kimligi.set(rid)
    bas = time.monotonic()
    try:
        yol = istek.url.path
        if not yol.startswith(MUAF) and os.getenv("RATE_LIMIT_ENABLED", "true").lower() == "true":
            onek, limit = kural(yol)
            izin, sonra = hiz.izin_ver(f"{_istemci_ip(istek)}|{onek}", limit, 60)
            if not izin:
                log.warning("hiz_siniri", extra={"yol": yol, "onek": onek})
                return JSONResponse({"detail": "Çok fazla istek. Lütfen biraz sonra tekrar deneyin.", "istek_id": rid},
                                    status_code=429, headers={"Retry-After": str(sonra), "X-Request-ID": rid})
        yanit = await sonraki(istek)
        yanit.headers["X-Request-ID"] = rid
        yanit.headers["X-Content-Type-Options"] = "nosniff"
        yanit.headers["Referrer-Policy"] = "no-referrer"
        # Sorgu dizesi ve gövde loglanmaz (e-posta/arama metni içerebilir)
        log.info("istek", extra={"yontem": istek.method, "yol": yol, "durum_kodu": yanit.status_code,
                                 "sure_ms": int((time.monotonic() - bas) * 1000)})
        return yanit
    finally:
        istek_kimligi.reset(jeton)


@app.exception_handler(Exception)
async def beklenmeyen_hata(istek: Request, hata: Exception):
    log.error("beklenmeyen_hata", exc_info=hata, extra={"yol": istek.url.path, "hata_turu": type(hata).__name__})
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


def aktif_kullanici(kimlik: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
                    s: Annotated[Session, Depends(db)]) -> Kullanici:
    if kimlik is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Kimlik doğrulama gerekli.")
    try:
        yuk = token_coz(kimlik.credentials)
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Geçersiz ya da süresi dolmuş oturum.")
    k = s.get(Kullanici, int(yuk["sub"]))
    if k is None or not k.aktif or k.organizasyon_id != yuk.get("org"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Kullanıcı bulunamadı.")
    return k


def yonetici(k: Annotated[Kullanici, Depends(aktif_kullanici)]) -> Kullanici:
    if k.rol not in accounts.YONETIM_ROLLERI:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Yönetici yetkisi gerekir.")
    return k


def sahip(k: Annotated[Kullanici, Depends(aktif_kullanici)]) -> Kullanici:
    if k.rol != "sahip":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Bu işlemi yalnız hesap sahibi yapabilir.")
    return k


Oturum = Annotated[Session, Depends(db)]
Kul = Annotated[Kullanici, Depends(aktif_kullanici)]
Yon = Annotated[Kullanici, Depends(yonetici)]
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
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            "Gerçek veri seti henüz yok. Yetkili bir kaynak bağlayın ya da Demo modunu seçin."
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


# ------------------------------------------------------------------ sistem
@app.get("/saglik", tags=["sistem"])
def saglik():
    """Canlılık: süreç ayakta mı (veritabanına bakmaz)."""
    return {"durum": "ok", "surum": __version__}


@app.get("/hazir", tags=["sistem"])
def hazir():
    """Hazırlık: veritabanı erişilebilir ve şema güncel mi."""
    try:
        with motor().connect() as c:
            c.execute(text("SELECT 1"))
            try:
                surum = c.execute(text("SELECT version_num FROM alembic_version")).scalar()
            except Exception:
                surum = None
    except Exception as e:
        log.error("hazirlik_basarisiz", extra={"hata_turu": type(e).__name__})
        return JSONResponse({"durum": "hazir_degil", "veritabani": "erisilemiyor"}, status_code=503)
    return {"durum": "hazir", "veritabani": "ok", "sema_surumu": surum}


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
    try:
        k, token = accounts.giris(s, i.eposta, i.sifre)
    except (accounts.YetkiHatasi, ValueError):
        log.info("giris_basarisiz")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-posta ya da parola hatalı.")
    return {"access_token": token, "token_type": "bearer", "rol": k.rol}


@app.get("/ben", tags=["kimlik"])
def ben(k: Kul):
    o = k.organizasyon
    kod = plans.etkin_plan_kodu(o)
    return {"id": k.id, "eposta": k.eposta, "ad_soyad": k.ad_soyad, "rol": k.rol,
            "organizasyon": {"id": o.id, "ad": o.ad, "etkin_plan": kod, "etkin_plan_adi": plans.plan(kod).ad if kod else None,
                             "abonelik_durumu": o.abonelik_durumu, "abonelik_bitis": _deger(o.abonelik_bitis)}}


# ------------------------------------------------------------------ abonelik
@app.get("/abonelik", tags=["abonelik"])
def abonelik(k: Kul, s: Oturum):
    o = k.organizasyon
    return js({"etkin_plan": plans.etkin_plan_kodu(o), "abonelik_durumu": o.abonelik_durumu, "abonelik_bitis": o.abonelik_bitis,
               "talepler": [{"id": t.id, "plan_kodu": t.plan_kodu, "durum": t.durum, "saglayici": t.saglayici,
                             "tutar": t.tutar, "olusturma": t.olusturma} for t in billing.talepler(s, k.organizasyon_id)]})


@app.post("/abonelik/talep", status_code=202, tags=["abonelik"])
def plan_talebi(i: PlanTalebi, k: Sahip, s: Oturum):
    """Plan YALNIZ ödeme onaylanınca etkinleşir. Bu çağrı yetki vermez."""
    try:
        return billing.plan_talebi(s, k, i.plan_kodu)
    except Exception as e:
        _hata(e)


@app.post("/odeme/webhook/{saglayici}", tags=["abonelik"])
async def odeme_webhook(saglayici: str, istek: Request, s: Oturum):
    govde = await istek.body()
    try:
        t = billing.webhook_isle(s, saglayici, govde, dict(istek.headers))
    except billing.OdemeHatasi as e:
        log.warning("webhook_reddedildi", extra={"saglayici": saglayici})
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    return {"talep_id": t.id, "durum": t.durum}


@app.get("/llm/kullanim", tags=["abonelik"])
def llm_kullanim(k: Yon, s: Oturum):
    return llm_usage.ozet(s, k.organizasyon_id)


# ------------------------------------------------------------------ kullanıcılar
@app.get("/kullanicilar", tags=["hesap"])
def kullanicilar(k: Yon, s: Oturum):
    return [{"id": u.id, "eposta": u.eposta, "ad_soyad": u.ad_soyad, "rol": u.rol, "aktif": u.aktif}
            for u in accounts.kullanicilar(s, k.organizasyon_id)]


@app.post("/kullanicilar", status_code=201, tags=["hesap"])
def kullanici_ekle(i: KullaniciIstegi, k: Yon, s: Oturum):
    try:
        u = accounts.kullanici_ekle(s, k, i.eposta, i.sifre, i.rol, i.ad_soyad)
    except Exception as e:
        _hata(e)
    return {"id": u.id}


@app.patch("/kullanicilar/{kid}", tags=["hesap"])
def kullanici_durum(kid: int, aktif: bool, k: Yon, s: Oturum):
    try:
        accounts.kullanici_durumu(s, k, kid, aktif)
    except accounts.YetkiHatasi:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kullanıcı bulunamadı.")
    return {"id": kid, "aktif": aktif}


# ------------------------------------------------------------------ veri & analiz
@app.get("/veri/kaynak", tags=["veri"])
def kaynak(k: Kul, s: Oturum, mod: Mod = "gercek"):
    return js(analysis.kaynak_bilgisi(s, mod))


@app.get("/urunler", tags=["veri"])
def urunler(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek", arama: str | None = Query(None, max_length=100),
            limit: int = Query(200, ge=1, le=5000)):
    df = _veri(s, f, k, mod)
    if arama:
        df = df[df["ad"].str.contains(arama, case=False, na=False, regex=False)
                | df["marka"].str.contains(arama, case=False, na=False, regex=False)]
    return js(df.drop(columns=["ozellikler"]).head(limit))


@app.get("/analiz/genel", tags=["analiz"])
def genel(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek"):
    return js(analysis.genel_bakis(_veri(s, f, k, mod)))


@app.get("/analiz/kategori", tags=["analiz"])
def kategori(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek",
             grup: str = Query("yaprak_kategori", pattern="^(yaprak_kategori|bolge)$")):
    return js(analysis.kategori_analizi(_veri(s, f, k, mod), grup))


@app.get("/analiz/urun", tags=["analiz"])
def urun(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek", limit: int = Query(200, ge=1, le=2000)):
    r = analysis.urun_analizi(_veri(s, f, k, mod))
    return js({"firsat": r["firsat"].drop(columns=["ozellikler"]).head(limit), "anomali": r["anomali"].drop(columns=["ozellikler"])})


@app.get("/analiz/marka", tags=["analiz"])
def marka(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek", rakip: Annotated[list[str] | None, Query()] = None):
    return js(analysis.marka_analizi(_veri(s, f, k, mod), rakip))


@app.get("/analiz/yz", tags=["analiz"])
def yz(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek", favori_dahil: bool = False,
       min_support: float = Query(0.01, gt=0, le=1), min_confidence: float = Query(0.2, gt=0, le=1),
       kume: int | None = Query(None, ge=2, le=8)):
    r = analysis.yz_analizi(s, _veri(s, f, k, mod), k.organizasyon_id, favori_dahil, min_support, min_confidence, kume, mod)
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
        plans.etkin(k.organizasyon)
    except plans.PlanLimitiAsildi as e:
        _hata(e)
    r = analysis.fiyat_takibi(s, f, mod)
    return js({"degisim": r["degisim"], "degisim_anomalisi": r["degisim_anomalisi"], "tarama_sayisi": r["tarama_sayisi"]})


@app.get("/rapor", tags=["rapor"])
def rapor(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek", bicim: str = Query("xlsx", pattern="^(xlsx|pdf)$"),
          kapsam: str = Query("Filtrelenmiş veri", max_length=120)):
    try:
        govde = analysis.rapor(s, _veri(s, f, k, mod), bicim, kapsam, k.organizasyon_id, mod)
    except HTTPException:
        raise
    except Exception as e:
        _hata(e)
    tur = "application/pdf" if bicim == "pdf" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(govde, media_type=tur, headers={"Content-Disposition": f'attachment; filename="dermaai_rapor.{bicim}"'})


# ------------------------------------------------------------------ ticari (organizasyona özel)
@app.get("/takip", tags=["ticari"])
def takip_listesi(k: Kul, s: Oturum):
    return js(commercial.takip_listesi(s, k.organizasyon_id))


@app.post("/takip", status_code=201, tags=["ticari"])
def takip_ekle(i: TakipIstegi, k: Kul, s: Oturum):
    try:
        o = commercial.takip_ekle(s, k.organizasyon_id, i.tur, i.referans, i.etiket)
    except Exception as e:
        _hata(e)
    return {"id": o.id}


@app.delete("/takip/{oid}", tags=["ticari"])
def takip_sil(oid: int, k: Kul, s: Oturum):
    if not commercial.takip_sil(s, k.organizasyon_id, oid):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kayıt bulunamadı.")
    return {"silindi": oid}


@app.get("/alarmlar", tags=["ticari"])
def alarmlar(k: Kul, s: Oturum):
    return js(commercial.alarmlar(s, k.organizasyon_id))


@app.post("/alarmlar", status_code=201, tags=["ticari"])
def alarm_ekle(i: AlarmIstegi, k: Kul, s: Oturum):
    try:
        a = commercial.alarm_ekle(s, k.organizasyon_id, i.urun_id, i.kural, i.esik)
    except Exception as e:
        _hata(e)
    return {"id": a.id}


@app.delete("/alarmlar/{aid}", tags=["ticari"])
def alarm_sil(aid: int, k: Kul, s: Oturum):
    if not commercial.alarm_sil(s, k.organizasyon_id, aid):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Alarm bulunamadı.")
    return {"pasif": aid}


@app.get("/alarmlar/olaylar", tags=["ticari"])
def olaylar(k: Kul, s: Oturum):
    return js(commercial.alarm_olaylari(s, k.organizasyon_id))


# ------------------------------------------------------------------ veri toplama (yönetici)
@app.get("/taramalar", tags=["veri"])
def taramalar(k: Kul, s: Oturum):
    return js(dataset.taramalar(s, k.organizasyon_id))


@app.get("/taramalar/{tid}", tags=["veri"])
def tarama(tid: int, k: Kul, s: Oturum):
    d = dataset.tarama_detay(s, tid)
    if d is None:
        raise HTTPException(404, "Tarama bulunamadı.")
    t = d["tarama"]
    if t.kaynak == "trendyol_seller_api" and (t.parametreler or {}).get("organizasyon_id") != k.organizasyon_id:
        raise HTTPException(404, "Tarama bulunamadı.")  # başka müşterinin satıcı senkronu görünmez
    return js({"id": t.id, "kaynak": t.kaynak, "durum": t.durum, "kapsama": t.kapsama, "terfi": t.terfi,
               "karantina": t.karantina, "terfi_gerekceleri": t.terfi_gerekceleri, "kalite": d["kalite"],
               "hatalar": d["hatalar"], "notlar": t.notlar})


@app.post("/taramalar/kamu", tags=["veri"])
def kamu_tarama(k: Yon, s: Oturum, sayfa: int = Query(3, ge=1, le=20)):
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
    except RuntimeError:
        raise HTTPException(500, "Sunucu şifreleme anahtarı yapılandırılmamış.")
    except Exception as e:
        _hata(e)
    return {"kaydedildi": True}


@app.post("/satici/senkron", tags=["satıcı"])
def satici_senkron(k: Yon, s: Oturum, gun: int = Query(30, ge=1, le=90)):
    try:
        plans.ozellik_gerekli(k.organizasyon, "satici_api", "Satıcı API bağlantısı Professional ve Enterprise planlarda vardır.")
        t = collection.satici_senkron(s, k.organizasyon_id, gun)
    except Exception as e:
        _hata(e)
    return {"tarama_id": t.id, "durum": t.durum, "satir": t.kayit_sayisi}


@app.get("/satis/ozet", tags=["satıcı"])
def satis_ozet(k: Kul, s: Oturum):
    """Gerçek satış: yalnız bu organizasyonun bağlı satıcı hesabının siparişleri."""
    return js({"urunler": analysis.satici_ozeti(s, k.organizasyon_id), "gunluk": analysis.satis_zaman_serisi(s, k.organizasyon_id)})
