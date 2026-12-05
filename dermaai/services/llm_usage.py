"""LLM çağrılarının kota, token, maliyet ve hata kaydı."""
from __future__ import annotations

import datetime as dt
import os

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import LlmKullanim, Organizasyon
from . import plans


def _fiyat(ad: str) -> float | None:
    v = os.getenv(ad)
    try:
        return float(v) if v else None
    except ValueError:
        return None


def maliyet_usd(giris: int | None, cikis: int | None) -> float | None:
    """LLM_GIRIS_USD_MTOK / LLM_CIKIS_USD_MTOK tanımlı değilse maliyet bilinmiyor kabul edilir (None)."""
    g, c = _fiyat("LLM_GIRIS_USD_MTOK"), _fiyat("LLM_CIKIS_USD_MTOK")
    if g is None or c is None or giris is None or cikis is None:
        return None
    return round(giris / 1e6 * g + cikis / 1e6 * c, 6)


def _ay_basi() -> dt.datetime:
    n = dt.datetime.now(dt.timezone.utc)
    return n.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def bu_ay_cagri(s: Session, organizasyon_id: int) -> int:
    return s.scalar(select(func.count()).select_from(LlmKullanim).where(
        LlmKullanim.organizasyon_id == organizasyon_id, LlmKullanim.durum == "basarili",
        LlmKullanim.zaman >= _ay_basi())) or 0


def kota_kontrol(s: Session, org: Organizasyon) -> None:
    p = plans.etkin(org)
    if not p.ai_danisman or p.llm_aylik == 0:
        raise plans.PlanLimitiAsildi("Dil modeli destekli danışman Professional ve Enterprise planlarda vardır.")
    if p.llm_aylik is not None and bu_ay_cagri(s, org.id) >= p.llm_aylik:
        raise plans.PlanLimitiAsildi(f"Bu ayki dil modeli kotanız ({p.llm_aylik} çağrı) doldu.")


def kaydet(s: Session, organizasyon_id: int, kullanici_id: int | None, model: str, durum: str,
           giris: int | None = None, cikis: int | None = None, sure_ms: int | None = None, hata: str | None = None) -> LlmKullanim:
    k = LlmKullanim(organizasyon_id=organizasyon_id, kullanici_id=kullanici_id, model=model, durum=durum,
                    giris_token=giris, cikis_token=cikis, maliyet_usd=maliyet_usd(giris, cikis), sure_ms=sure_ms,
                    hata=(hata or "")[:300] or None)
    s.add(k)
    s.flush()
    return k


def ozet(s: Session, organizasyon_id: int) -> dict:
    r = s.execute(select(LlmKullanim.durum, func.count(), func.sum(LlmKullanim.giris_token), func.sum(LlmKullanim.cikis_token),
                         func.sum(LlmKullanim.maliyet_usd))
                  .where(LlmKullanim.organizasyon_id == organizasyon_id, LlmKullanim.zaman >= _ay_basi())
                  .group_by(LlmKullanim.durum)).all()
    satirlar = {d: {"cagri": n, "giris_token": gi or 0, "cikis_token": ci or 0, "maliyet_usd": m} for d, n, gi, ci, m in r}
    org = s.get(Organizasyon, organizasyon_id)
    kota = plans.plan(plans.etkin_plan_kodu(org)).llm_aylik if plans.etkin_plan_kodu(org) else 0
    return {"donem_basi": _ay_basi().date().isoformat(), "kota": kota, "durumlar": satirlar,
            "maliyet_bilinir": _fiyat("LLM_GIRIS_USD_MTOK") is not None and _fiyat("LLM_CIKIS_USD_MTOK") is not None}
