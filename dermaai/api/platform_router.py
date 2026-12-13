"""Çok platformlu pazar okuma uçları (Trendyol / Amazon Türkiye / Hepsiburada). Salt okunur, ağ isteği atmaz; satıcı hesabı gerekmez.
Bağımlılıklar main.py'dedir; bu modül main.py'nin sonunda içe aktarılır (satis_router ile aynı desen)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from ..scraping import ADAPTORLER
from ..services import pazar_teklif as pt
from .main import Kul, Oturum, js

router = APIRouter()


def _platformlar(p: str | None) -> list[str] | None:
    """`trendyol,amazon_tr` ya da boş/`hepsi` (bütün kaynaklar)."""
    if not p or p == "hepsi":
        return None
    secilen = [x for x in p.split(",") if x]
    if any(x not in ADAPTORLER for x in secilen):
        raise HTTPException(422, "Bilinmeyen platform.")
    return secilen


@router.get("/pazar/platformlar", tags=["pazar"])
def platformlar(k: Kul, s: Oturum):
    """Kaynak başına teklif sayısı, veri kalitesi, son başarılı güncelleme, durdurma ve canlı izin durumu (robots/koşul notlarıyla)."""
    return js({"platformlar": pt.platform_ozeti(s),
               "not": "Canlı toplama, kaynak başına yazılı izin doğrulanana kadar kapalıdır; gösterilen veri kayıtlı örnek ya da izinli dosya kaynaklıdır."})


@router.get("/pazar/platform-karsilastirma", tags=["pazar"])
def platform_karsilastirma(k: Kul, s: Oturum, platform: str | None = None, olasi: bool = False, limit: int = Query(100, ge=1, le=500)):
    return js(pt.platform_karsilastirma(s, _platformlar(platform), olasi, limit))


@router.get("/pazar/platform-teklifleri", tags=["pazar"])
def teklifler(k: Kul, s: Oturum, platform: str | None = None, arama: str | None = Query(None, max_length=100),
              limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    p = _platformlar(platform)
    if p and len(p) > 1:
        raise HTTPException(422, "Tek platform seçin veya hepsi için boş bırakın.")
    return js(pt.katalog(s, p[0] if p else None, arama, limit, offset))


@router.get("/pazar/teklifler/{teklif_id}/fiyat-gecmisi", tags=["pazar"])
def fiyat_gecmisi(teklif_id: int, k: Kul, s: Oturum):
    return js({"teklif_id": teklif_id, "gecmis": pt.fiyat_gecmisi(s, teklif_id)})
