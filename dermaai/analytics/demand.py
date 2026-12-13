"""Talep tahmini ve stok tükenme günü (SKU bazlı, açıklanabilir, belirsizlik aralıklı).

Yöntem: son N tam haftanın net adetlerine en küçük kareler doğrusal eğilim uydurulur; sonraki haftalar için nokta tahmin ve
artıklardan %80 aralık (±1,2816 σ) üretilir. Eğilim yarı sönümlenir (aşırı uç tahmini önlemek için). Yetersiz veride tahmin
ÜRETİLMEZ: en az 6 tam hafta ve 20 net adet gerekir. Bu bir tahmindir; kampanya, mevsim ve stok kaynaklı satış kaybı modele girmez."""
from __future__ import annotations

import math

import numpy as np
import datetime as dt

import pandas as pd

MIN_HAFTA = 6
MAKS_HAFTA = 12
TR = dt.timezone(dt.timedelta(hours=3))   # Türkiye 2016'dan beri sabit UTC+3 (yaz saati yok); gün/hafta sınırları Türkiye gününe göredir


def yerel_gun(x, naif: str = "utc"):
    """Zaman damgasını (Timestamp, Series veya DatetimeIndex) TÜRKİYE takvim gününe (saat dilimsiz, 00:00) çevirir.
    Saat dilimsiz değerler `naif="utc"` ise UTC kabul edilir (veritabanı sipariş zamanları), `naif="yerel"` ise zaten yerel takvim günüdür (kullanıcı tarihleri)."""
    if isinstance(x, pd.Series):
        x = pd.to_datetime(x, utc=True) if naif == "utc" else x
        return x.dt.tz_convert(TR).dt.tz_localize(None).dt.normalize() if x.dt.tz is not None else x.dt.normalize()
    if isinstance(x, pd.DatetimeIndex):
        if x.tz is None:
            x = x.tz_localize("UTC") if naif == "utc" else x
        return x.tz_convert(TR).tz_localize(None).normalize() if x.tz is not None else x.normalize()
    x = pd.Timestamp(x)
    if x.tzinfo is None:
        x = x.tz_localize("UTC") if naif == "utc" else x
    return x.tz_convert(TR).tz_localize(None).normalize() if x.tzinfo is not None else x.normalize()
MIN_ADET = 20
Z80 = 1.2816


def haftalik_seri(gunluk: pd.Series, bitis: pd.Timestamp) -> list[float]:
    """`gunluk`: tarih indeksli net adet. `bitis` dahil geriye doğru 7 günlük tam bloklar; en eski blok önce. Eksik gün = 0 satış."""
    bitis = yerel_gun(bitis)
    if gunluk.empty:
        return []
    gunluk = pd.Series(gunluk.values, index=yerel_gun(pd.DatetimeIndex(gunluk.index))).groupby(level=0).sum()
    ilk = gunluk.index.min()
    n = min(int((bitis - ilk).days + 1) // 7, MAKS_HAFTA)
    return [float(gunluk[(gunluk.index > bitis - pd.Timedelta(days=7 * (k + 1))) & (gunluk.index <= bitis - pd.Timedelta(days=7 * k))].sum())
            for k in range(n - 1, -1, -1)]


def tahmin(haftalik: list[float], ufuk_hafta: int = 4) -> dict:
    """Haftalık net adetten ileriye tahmin. Dönüş: yeterli, haftalik_ort, egilim, haftalar[{orta, alt, ust}], gunluk_orta/alt/ust."""
    n, toplam = len(haftalik), float(sum(haftalik))
    if n < MIN_HAFTA or toplam < MIN_ADET:
        return {"yeterli": False, "mesaj": f"Tahmin için en az {MIN_HAFTA} tam hafta ve {MIN_ADET} net adet gerekir (var: {n} hafta, {toplam:.0f} adet)."}
    y = np.asarray(haftalik, dtype=float)
    t = np.arange(n, dtype=float)
    egim, kesisim = np.polyfit(t, y, 1)
    artik = y - (kesisim + egim * t)
    sigma = float(math.sqrt(max(float((artik ** 2).sum()) / (n - 2), 0.0)))
    egim_son = egim * 0.5                                           # sönümlü eğilim
    son = float(kesisim + egim * (n - 1))
    haftalar = []
    for h in range(1, ufuk_hafta + 1):
        orta = max(son + egim_son * h, 0.0)
        yay = Z80 * sigma * math.sqrt(1 + h / n)                    # ufuk uzadıkça belirsizlik artar
        haftalar.append({"orta": round(orta, 2), "alt": round(max(orta - yay, 0.0), 2), "ust": round(orta + yay, 2)})
    return {"yeterli": True, "hafta_sayisi": n, "haftalik_ort": round(float(y.mean()), 2), "egilim_haftalik": round(float(egim), 3),
            "sigma": round(sigma, 2), "haftalar": haftalar, "aralik": "80%"}


def tukenme_gunu(stok: float, haftalar: list[dict], anahtar: str) -> float | None:
    """Verilen stokun, haftalık tahmin dizisinin `anahtar` ('orta'|'alt'|'ust') değerleriyle kaç günde biteceği. Ufuk içinde bitmezse
    son haftanın hızı sürer varsayılır; hız 0 ise None (tükenmez)."""
    if stok <= 0:
        return 0.0
    kalan, gun = float(stok), 0.0
    for h in haftalar:
        w = h[anahtar]
        if w > 0 and kalan <= w:
            return round(gun + 7 * kalan / w, 1)
        kalan -= w
        gun += 7
    son = haftalar[-1][anahtar] if haftalar else 0.0
    return round(gun + 7 * kalan / son, 1) if son > 0 else None
