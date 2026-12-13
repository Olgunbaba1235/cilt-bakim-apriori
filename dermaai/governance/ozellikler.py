"""Özellik bayrakları: veri hakkı ya da veri kalitesi yetersiz olan modül, kodu silinmeden kapatılır.

DERMAAI_KAPALI_OZELLIKLER=ml,danisman  → ilgili API yolları 403 döner. Varsayılan: hiçbiri kapalı değil (veri yetersizliğini analizlerin kendisi söyler).
"""
from __future__ import annotations

import os

# özellik → API yol önekleri
OZELLIKLER = {
    "ml": ("/analiz/yz",),
    "danisman": ("/analiz/danisman",),
    "teklifler": ("/pazar/teklif",),
    "satis": ("/satis",),
    "acik_veri": ("/acik-veri",),
}


def kapali_ozellikler(env=None) -> list[str]:
    env = os.environ if env is None else env
    return sorted({x.strip() for x in str(env.get("DERMAAI_KAPALI_OZELLIKLER", "")).split(",") if x.strip() in OZELLIKLER})


def kapali_yol(yol: str, env=None) -> str | None:
    """Yol kapalı bir özelliğe aitse özellik adını döndürür."""
    return next((ad for ad in kapali_ozellikler(env) if yol.startswith(OZELLIKLER[ad])), None)
