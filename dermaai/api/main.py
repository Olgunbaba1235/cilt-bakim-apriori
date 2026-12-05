"""DermaAI REST API (FastAPI). Yalnız servis katmanını çağırır.

Çalıştırma: uvicorn dermaai.api.main:app --reload
"""
from __future__ import annotations

import datetime as dt
import math
import os
from typing import Annotated

import jwt
import numpy as np
import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import __version__
from ..db.models import Kullanici
from ..db.session import _fabrika
from ..services import accounts, analysis, collection, commercial, dataset, plans
from ..services.security import token_coz

app = FastAPI(title="DermaAI API", version=__version__,
              description="Trendyol güzellik ve kişisel bakım pazarı için B2B pazar istihbaratı.")
_kokenler = [k.strip() for k in os.getenv("CORS_ORIGINS", "").split(",") if k.strip()]
if _kokenler:
    app.add_middleware(CORSMiddleware, allow_origins=_kokenler, allow_methods=["GET", "POST", "DELETE", "PATCH"],
                       allow_headers=["Authorization", "Content-Type"])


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
    if k is None or not k.aktif:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Kullanıcı bulunamadı.")
    return k


def yonetici(k: Annotated[Kullanici, Depends(aktif_kullanici)]) -> Kullanici:
    if k.rol not in accounts.YONETIM_ROLLERI:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Yönetici yetkisi gerekir.")
    return k


Oturum = Annotated[Session, Depends(db)]
Kul = Annotated[Kullanici, Depends(aktif_kullanici)]
Yon = Annotated[Kullanici, Depends(yonetici)]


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


def _veri(s: Session, f: analysis.Filtre, k: Kullanici) -> pd.DataFrame:
    df = analysis.veri(s, f, k.organizasyon_id)
    if df.empty:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aktif veri seti yok. Önce geçerli bir tarama gerekli.")
    return df


# ------------------------------------------------------------------ şemalar
class KayitIstegi(BaseModel):
    organizasyon: str = Field(min_length=2, max_length=200)
    eposta: str
    sifre: str = Field(min_length=10)
    ad_soyad: str | None = None


class GirisIstegi(BaseModel):
    eposta: str
    sifre: str


class KullaniciIstegi(BaseModel):
    eposta: str
    sifre: str = Field(min_length=10)
    rol: str = "analist"
    ad_soyad: str | None = None


class TakipIstegi(BaseModel):
    tur: str
    referans: str
    etiket: str | None = None


class AlarmIstegi(BaseModel):
    urun_id: int
    kural: str
    esik: float


class SaticiIstegi(BaseModel):
    satici_id: str
    api_anahtari: str
    api_sirri: str


class DemoIstegi(BaseModel):
    ad_soyad: str = Field(min_length=2, max_length=200)
    eposta: str
    sirket: str | None = None
    mesaj: str | None = Field(default=None, max_length=4000)


def _hata(e: Exception):
    if isinstance(e, accounts.YetkiHatasi):
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(e))
    if isinstance(e, plans.PlanLimitiAsildi):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, str(e))
    if isinstance(e, (ValueError, collection.ToplamaDevreDisi)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    raise e


# ------------------------------------------------------------------ uç noktalar
@app.get("/saglik", tags=["sistem"])
def saglik():
    return {"durum": "ok", "surum": __version__}


@app.post("/demo-talebi", status_code=201, tags=["pazarlama"])
def demo_talebi(i: DemoIstegi, s: Oturum):
    try:
        t = accounts.demo_talebi(s, i.ad_soyad, i.eposta, i.sirket, i.mesaj)
    except ValueError as e:
        _hata(e)
    return {"id": t.id}


@app.post("/auth/kayit", status_code=201, tags=["kimlik"])
def kayit(i: KayitIstegi, s: Oturum):
    try:
        k = accounts.kayit(s, i.organizasyon, i.eposta, i.sifre, i.ad_soyad)
    except ValueError as e:
        _hata(e)
    return {"kullanici_id": k.id, "organizasyon_id": k.organizasyon_id}


@app.post("/auth/giris", tags=["kimlik"])
def giris(i: GirisIstegi, s: Oturum):
    try:
        k, token = accounts.giris(s, i.eposta, i.sifre)
    except (accounts.YetkiHatasi, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-posta ya da parola hatalı.")
    return {"access_token": token, "token_type": "bearer", "rol": k.rol}


@app.get("/ben", tags=["kimlik"])
def ben(k: Kul):
    o = k.organizasyon
    p = plans.plan(o.plan_kodu)
    return {"id": k.id, "eposta": k.eposta, "ad_soyad": k.ad_soyad, "rol": k.rol,
            "organizasyon": {"id": o.id, "ad": o.ad, "plan": p.kod, "plan_adi": p.ad, "abonelik_durumu": o.abonelik_durumu,
                             "abonelik_bitis": _deger(o.abonelik_bitis)}}


@app.get("/planlar", tags=["abonelik"])
def planlar():
    return [{**p.__dict__, "aylik_fiyat": p.aylik_fiyat} for p in plans.PLANLAR.values()]


@app.post("/plan/{kod}", tags=["abonelik"])
def plan_degistir(kod: str, k: Kul, s: Oturum):
    try:
        o = accounts.plan_degistir(s, k, kod)
    except Exception as e:
        _hata(e)
    return {"plan": o.plan_kodu}


@app.get("/kullanicilar", tags=["abonelik"])
def kullanicilar(k: Yon, s: Oturum):
    return [{"id": u.id, "eposta": u.eposta, "ad_soyad": u.ad_soyad, "rol": u.rol, "aktif": u.aktif}
            for u in accounts.kullanicilar(s, k.organizasyon_id)]


@app.post("/kullanicilar", status_code=201, tags=["abonelik"])
def kullanici_ekle(i: KullaniciIstegi, k: Yon, s: Oturum):
    try:
        u = accounts.kullanici_ekle(s, k, i.eposta, i.sifre, i.rol, i.ad_soyad)
    except Exception as e:
        _hata(e)
    return {"id": u.id}


@app.patch("/kullanicilar/{kid}", tags=["abonelik"])
def kullanici_durum(kid: int, aktif: bool, k: Yon, s: Oturum):
    try:
        accounts.kullanici_durumu(s, k, kid, aktif)
    except Exception as e:
        _hata(e)
    return {"id": kid, "aktif": aktif}


@app.get("/veri/kaynak", tags=["veri"])
def kaynak(k: Kul, s: Oturum):
    return js(analysis.kaynak_bilgisi(s))


@app.get("/urunler", tags=["veri"])
def urunler(k: Kul, s: Oturum, f: Flt, arama: str | None = None, limit: int = Query(200, le=5000)):
    df = _veri(s, f, k)
    if arama:
        df = df[df["ad"].str.contains(arama, case=False, na=False) | df["marka"].str.contains(arama, case=False, na=False)]
    return js(df.drop(columns=["ozellikler"]).head(limit))


@app.get("/analiz/genel", tags=["analiz"])
def genel(k: Kul, s: Oturum, f: Flt):
    return js(analysis.genel_bakis(_veri(s, f, k)))


@app.get("/analiz/kategori", tags=["analiz"])
def kategori(k: Kul, s: Oturum, f: Flt, grup: str = Query("yaprak_kategori", pattern="^(yaprak_kategori|bolge)$")):
    return js(analysis.kategori_analizi(_veri(s, f, k), grup))


@app.get("/analiz/urun", tags=["analiz"])
def urun(k: Kul, s: Oturum, f: Flt, limit: int = 200):
    r = analysis.urun_analizi(_veri(s, f, k))
    return js({"firsat": r["firsat"].drop(columns=["ozellikler"]).head(limit), "anomali": r["anomali"].drop(columns=["ozellikler"])})


@app.get("/analiz/marka", tags=["analiz"])
def marka(k: Kul, s: Oturum, f: Flt, rakip: Annotated[list[str] | None, Query()] = None):
    return js(analysis.marka_analizi(_veri(s, f, k), rakip))


@app.get("/analiz/yz", tags=["analiz"])
def yz(k: Kul, s: Oturum, f: Flt, favori_dahil: bool = False, min_support: float = 0.01, min_confidence: float = 0.2,
       kume: int | None = None):
    r = analysis.yz_analizi(s, _veri(s, f, k), k.organizasyon_id, favori_dahil, min_support, min_confidence, kume)
    for anahtar in ("segment", "anomali", "cok_degiskenli_anomali"):
        r[anahtar] = r[anahtar].drop(columns=["ozellikler"], errors="ignore")
    return js(r)


@app.get("/analiz/danisman", tags=["analiz"])
def danisman_(k: Kul, s: Oturum, f: Flt, bolge_odak: str | None = None, llm: bool = False, soru: str | None = None):
    if llm and not plans.ozellik_var_mi(k.organizasyon.plan_kodu, "ai_danisman"):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "AI danışman Profesyonel ve Kurumsal planlarda vardır.")
    return js(analysis.danisman(s, _veri(s, f, k), bolge_odak, llm, soru))


@app.get("/fiyat/takip", tags=["fiyat"])
def fiyat(k: Kul, s: Oturum, f: Flt):
    r = analysis.fiyat_takibi(s, f)
    return js({"degisim": r["degisim"], "degisim_anomalisi": r["degisim_anomalisi"], "tarama_sayisi": r["tarama_sayisi"]})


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
    commercial.takip_sil(s, k.organizasyon_id, oid)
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
    commercial.alarm_sil(s, k.organizasyon_id, aid)
    return {"pasif": aid}


@app.get("/alarmlar/olaylar", tags=["ticari"])
def olaylar(k: Kul, s: Oturum):
    return js(commercial.alarm_olaylari(s, k.organizasyon_id))


@app.get("/taramalar", tags=["veri"])
def taramalar(k: Kul, s: Oturum):
    return js(dataset.taramalar(s))


@app.get("/taramalar/{tid}", tags=["veri"])
def tarama(tid: int, k: Kul, s: Oturum):
    d = dataset.tarama_detay(s, tid)
    if d is None:
        raise HTTPException(404, "Tarama bulunamadı.")
    t = d["tarama"]
    return js({"id": t.id, "kaynak": t.kaynak, "durum": t.durum, "kapsama": t.kapsama, "terfi": t.terfi,
               "terfi_gerekceleri": t.terfi_gerekceleri, "kalite": d["kalite"], "hatalar": d["hatalar"], "notlar": t.notlar})


@app.post("/taramalar/kamu", tags=["veri"])
def kamu_tarama(k: Yon, s: Oturum, sayfa: int = Query(3, ge=1, le=20)):
    try:
        t = collection.kamu_taramasi(s, sayfa=sayfa, gunluk=lambda m: None)
    except Exception as e:
        _hata(e)
    return {"tarama_id": t.id, "durum": t.durum, "terfi": t.terfi, "gerekceler": t.terfi_gerekceleri}


@app.post("/satici/baglanti", tags=["satıcı"])
def satici_baglanti(i: SaticiIstegi, k: Yon, s: Oturum):
    if not plans.ozellik_var_mi(k.organizasyon.plan_kodu, "satici_api"):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "Satıcı API bağlantısı Profesyonel ve Kurumsal planlarda vardır.")
    try:
        collection.satici_baglantisi_kaydet(s, k.organizasyon_id, i.satici_id, i.api_anahtari, i.api_sirri)
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    return {"kaydedildi": True}


@app.post("/satici/senkron", tags=["satıcı"])
def satici_senkron(k: Yon, s: Oturum, gun: int = Query(30, ge=1, le=90)):
    try:
        t = collection.satici_senkron(s, k.organizasyon_id, gun)
    except Exception as e:
        _hata(e)
    return {"tarama_id": t.id, "durum": t.durum, "satir": t.kayit_sayisi}


@app.get("/satici/ozet", tags=["satıcı"])
def satici_ozet(k: Kul, s: Oturum):
    return js(analysis.satici_ozeti(s, k.organizasyon_id))


@app.get("/rapor", tags=["rapor"])
def rapor(k: Kul, s: Oturum, f: Flt, bicim: str = Query("xlsx", pattern="^(xlsx|pdf)$"), kapsam: str = "Filtrelenmiş veri"):
    try:
        govde = analysis.rapor(s, _veri(s, f, k), bicim, kapsam, k.organizasyon_id)
    except Exception as e:
        _hata(e)
    tur = "application/pdf" if bicim == "pdf" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(govde, media_type=tur, headers={"Content-Disposition": f'attachment; filename="dermaai_rapor.{bicim}"'})
