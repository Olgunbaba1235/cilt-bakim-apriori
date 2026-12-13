"""Abonelik planları, etkin plan (yetki) hesabı ve limit kontrolleri.

Kurallar:
  * Bir organizasyonun ücretli plan yetkisi YALNIZ onaylanmış bir ödemeyle (services.billing) etkinleşir.
  * Deneme süresi Starter yetkileri verir. Deneme bittiyse ve ödeme yoksa analiz erişimi kapanır.
  * Fiyatlar kodda sabit değildir: PLAN_FIYAT_<KOD> ortam değişkenlerinden okunur (aylık, KDV hariç TL).
"""
from __future__ import annotations

import datetime as dt
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Plan:
    kod: str
    ad: str
    kullanici: int | None
    takip: int | None
    alarm: int | None
    bolge_tumu: bool
    pdf_rapor: bool
    ai_danisman: bool
    llm_aylik: int | None
    satici_api: bool
    api_erisimi: bool
    aciklama: str

    @property
    def aylik_fiyat(self) -> float | None:
        v = os.getenv(f"PLAN_FIYAT_{self.kod.upper()}")
        try:
            return float(v) if v else None
        except ValueError:
            return None


PLANLAR: dict[str, Plan] = {
    "baslangic": Plan("baslangic", "Starter", 1, 25, 10, False, False, False, 0, False, False,
                      "Tek kullanıcı, 3 bakım bölgesi, Excel rapor, temel fiyat takibi."),
    "profesyonel": Plan("profesyonel", "Professional", 5, 250, 100, True, True, True, 300, True, False,
                        "Tüm bölgeler, PDF rapor, AI danışman, Trendyol satıcı API ile satış analitiği."),
    "kurumsal": Plan("kurumsal", "Enterprise", None, None, None, True, True, True, 3000, True, True,
                     "Sınırsız kullanıcı ve takip, REST API erişimi, özel kategori kapsamı."),
}
BASLANGIC_BOLGE_LIMITI = 3


class PlanLimitiAsildi(Exception):
    pass


class AbonelikGerekli(PlanLimitiAsildi):
    pass


def plan(kod: str | None) -> Plan:
    return PLANLAR.get(kod or "", PLANLAR["baslangic"])


def _simdi() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _tz(d: dt.datetime | None) -> dt.datetime | None:
    return d.replace(tzinfo=dt.timezone.utc) if d is not None and d.tzinfo is None else d


def etkin_plan_kodu(org) -> str | None:
    """Organizasyonun şu anki yetki planı. None = erişim yok (deneme bitti, ödeme yok)."""
    bitis = _tz(org.abonelik_bitis)
    if (org.abonelik_durumu == "aktif" and (bitis is None or bitis > _simdi())
            or org.abonelik_durumu == "sonlanacak" and bitis is not None and bitis > _simdi()):
        return org.plan_kodu
    if org.abonelik_durumu == "deneme" and bitis is not None and bitis > _simdi():
        return "baslangic"
    return None


def etkin(org) -> Plan:
    kod = etkin_plan_kodu(org)
    if kod is None:
        raise AbonelikGerekli("Deneme süreniz sona erdi ya da aktif aboneliğiniz yok. Hesap ayarlarından plan seçin.")
    return plan(kod)


def limit_kontrol(org, alan: str, mevcut: int) -> None:
    p = etkin(org)
    sinir = getattr(p, alan)
    if sinir is not None and mevcut >= sinir:
        raise PlanLimitiAsildi(f"{p.ad} planında {alan} limiti {sinir}. Planınızı yükseltin.")


def ozellik_var_mi(org, ozellik: str) -> bool:
    try:
        return bool(getattr(etkin(org), ozellik))
    except AbonelikGerekli:
        return False


def ozellik_gerekli(org, ozellik: str, mesaj: str) -> None:
    if not ozellik_var_mi(org, ozellik):
        raise PlanLimitiAsildi(mesaj)
