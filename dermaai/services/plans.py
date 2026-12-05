"""Abonelik planları ve limitleri.

Fiyatlar bilinçli olarak kodda sabitlenmemiştir: PLAN_FIYAT_<KOD> ortam değişkeniyle (aylık TL)
verilir. Tanımlı değilse arayüzde "Teklif alın" gösterilir.
"""
from __future__ import annotations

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
    satici_api: bool
    api_erisimi: bool
    aciklama: str

    @property
    def aylik_fiyat(self) -> float | None:
        v = os.getenv(f"PLAN_FIYAT_{self.kod.upper()}")
        return float(v) if v else None


PLANLAR: dict[str, Plan] = {
    "baslangic": Plan("baslangic", "Başlangıç", 1, 25, 10, False, False, False, False, False,
                      "Tek kullanıcı; 3 bakım bölgesi, Excel rapor, temel fiyat takibi."),
    "profesyonel": Plan("profesyonel", "Profesyonel", 5, 250, 100, True, True, True, True, False,
                        "Tüm bölgeler, PDF rapor, AI danışman, Trendyol satıcı API bağlantısı."),
    "kurumsal": Plan("kurumsal", "Kurumsal", None, None, None, True, True, True, True, True,
                     "Sınırsız kullanıcı ve takip, REST API erişimi, özel kategori kapsamı."),
}
BASLANGIC_BOLGE_LIMITI = 3


class PlanLimitiAsildi(Exception):
    pass


def plan(kod: str) -> Plan:
    return PLANLAR.get(kod, PLANLAR["baslangic"])


def limit_kontrol(kod: str, alan: str, mevcut: int) -> None:
    sinir = getattr(plan(kod), alan)
    if sinir is not None and mevcut >= sinir:
        raise PlanLimitiAsildi(f"{plan(kod).ad} planında {alan} limiti {sinir}. Planınızı yükseltin.")


def ozellik_var_mi(kod: str, ozellik: str) -> bool:
    return bool(getattr(plan(kod), ozellik))
