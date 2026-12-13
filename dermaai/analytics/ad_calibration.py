"""Reklam getirisinin gerçek geçmiş veriden KALİBRASYONU (SKU bazlı, zaman sıralı doğrulamalı, güven aralıklı).

Yapılan şey: haftalık KDV hariç net gelir ile haftalık reklam harcaması arasındaki ilişkiyi (en küçük kareler, zaman eğilimi kontrollü)
tahmin edip "bir ek reklam lirası kaç TL gelir getiriyor" (μ = dR/ds) değerini bulmak. Kalibrasyon KABUL EDİLMEDİKÇE model varsayımda kalır;
kabul koşulları (hepsi birden):
  1. SKU'nun harcama kaydıyla kapsanan en az `MIN_HAFTA` tam haftası var ve haftalık harcama değişkenliği yeterli (CV ≥ 0,25);
  2. aykırı hafta (sağlam z > 3,5) en fazla %20 ve her tur en çok 2 hafta; kalanlar ≥ MIN_HAFTA;
  3. μ'nün %95 güven aralığının alt sınırı > 0 (etki sıfırdan ayırt edilebiliyor);
  4. zaman sıralı doğrulama: genişleyen pencerede bir adım ileri tahmin hatası (MAE) "harcamayı yok sayan" ortalama tahmininden en az %5 iyi.
Azalan getiri üssü β yalnız ≥ `MIN_HAFTA_BETA` hafta ve harcama aralığı ≥ 3× ise ve doğrulama hatasını azaltıyorsa veriden seçilir; aksi halde β varsayımdır.
Sınırlar: korelasyon nedensellik değildir (kampanya, mevsim ve fiyat değişimi ayrıştırılmaz); gelir tüm SKU gelirini kapsar, organik kısım trend
terimiyle yalnız kısmen kontrol edilir. Sonuç bu yüzden "tahmini getiri" olarak sunulur, garanti değildir."""
from __future__ import annotations

import math
import statistics

import numpy as np
import pandas as pd

from . import demand

MIN_HAFTA = 10
MIN_HAFTA_BETA = 16
MAKS_HAFTA = 26
MIN_CV = 0.25
MIN_IYILESME = 0.05
ESIK_Z = 3.5
BETA_ADAYLARI = (0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
DISLANAN = {"cancelled", "unsupplied", "undelivered", "unpacked"}
IADE = {"returned"}


_T_TABLO = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228}   # t(0,975): küçük serbestlik derecesinde yaklaşıklık yanıltır


def _t_kritik_yaklasik(df: int, p: float = 0.975) -> float:
    """Student t kritik değeri (Cornish-Fisher yaklaşımı; df ≥ 3 için yeterli doğrulukta)."""
    z = statistics.NormalDist().inv_cdf(p)
    return z + (z ** 3 + z) / (4 * df) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * df ** 2)


def haftalik_seriler(satirlar: pd.DataFrame, harcamalar: pd.DataFrame, bitis: pd.Timestamp, kdv: float = 0.20) -> dict[str, pd.DataFrame]:
    """SKU → haftalık DataFrame(hafta, harcama, gelir). Yalnız harcama kaydının kapsadığı tam haftalar alınır (kapsam dışı hafta bilinmez, 0 sayılmaz).

    Hafta k (0 = en yeni) bitişten geriye 7k..7k+6 gün öncesidir. Gelir = iade ve iptal hariç satır tutarı / (1+KDV)."""
    if satirlar is None or satirlar.empty or harcamalar is None or harcamalar.empty:
        return {}
    bitis = demand.yerel_gun(bitis)
    d = satirlar[["barkod", "durum", "satir_tutari", "siparis_tarihi"]].copy()
    d["durum"] = d["durum"].fillna("").str.lower()
    d = d[~d["durum"].isin(DISLANAN | IADE)].dropna(subset=["barkod", "siparis_tarihi"])
    d["ofset"] = (bitis - demand.yerel_gun(d["siparis_tarihi"])).dt.days
    d = d[(d["ofset"] >= 0) & (d["ofset"] < 7 * MAKS_HAFTA)]
    d["hafta"] = d["ofset"] // 7
    gelir = (d.groupby(["barkod", "hafta"])["satir_tutari"].sum() / (1 + kdv)).to_dict()
    sonuc: dict[str, pd.DataFrame] = {}
    h = harcamalar[harcamalar["tur"] == "reklam"]
    for barkod, g in h.groupby("barkod"):
        gunluk: dict[int, float] = {}
        for r in g.to_dict("records"):
            b0, b1 = demand.yerel_gun(r["bas"], "yerel"), demand.yerel_gun(r["bit"], "yerel")      # kullanıcının takvim günleri
            n = max((b1 - b0).days + 1, 1)
            for i in range(n):
                o = (bitis - (b0 + pd.Timedelta(days=i))).days
                if 0 <= o < 7 * MAKS_HAFTA:
                    gunluk[o] = gunluk.get(o, 0.0) + float(r["harcama"]) / n
        if not gunluk:
            continue
        kapsam_en_eski = max(gunluk)                          # harcama kaydının kapsadığı en eski gün (ofset)
        tam = range(0, (kapsam_en_eski + 1) // 7)             # tam haftalar
        satir = [{"hafta": k, "harcama": sum(v for o, v in gunluk.items() if o // 7 == k), "gelir": float(gelir.get((barkod, k), 0.0))} for k in tam]
        if satir:
            sonuc[str(barkod)] = pd.DataFrame(satir).sort_values("hafta", ascending=False).reset_index(drop=True)   # en eski önce
    return sonuc


def _ols(y: np.ndarray, s: np.ndarray, t: np.ndarray):
    X = np.column_stack([np.ones_like(s), s, t])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ beta
    n, p = X.shape
    s2 = float(res @ res) / max(n - p, 1)
    cov = s2 * np.linalg.pinv(X.T @ X)
    return beta, res, math.sqrt(max(cov[1, 1], 0.0)), n - p


def _aykirilar(res: np.ndarray) -> list[int]:
    med = float(np.median(res))
    mad = float(np.median(np.abs(res - med)))
    if mad == 0:
        return []
    z = 0.6745 * (res - med) / mad
    return [int(i) for i in np.argsort(-np.abs(z))[:2] if abs(z[i]) > ESIK_Z]


def _dogrula(y: np.ndarray, s: np.ndarray, t: np.ndarray) -> dict | None:
    """Genişleyen pencerede bir adım ileri tahmin (zaman sıralı). Model MAE ve harcamayı yok sayan ortalama tahmininin MAE'si."""
    n = len(y)
    bas = max(6, n // 2)
    if n - bas < 3:
        return None
    satir, hm, hn = [], [], []
    for k in range(bas, n):
        beta, *_ = _ols(y[:k], s[:k], t[:k])
        tahmin = float(beta[0] + beta[1] * s[k] + beta[2] * t[k])
        naif = float(np.mean(y[:k]))
        hm.append(abs(tahmin - y[k])); hn.append(abs(naif - y[k]))
        satir.append({"hafta": int(t[k]), "gerceklesen": round(float(y[k]), 2), "tahmin": round(tahmin, 2), "naif": round(naif, 2)})
    mae_m, mae_n = float(np.mean(hm)), float(np.mean(hn))
    return {"adim": len(satir), "mae_model": round(mae_m, 2), "mae_naif": round(mae_n, 2), "iyilesme": round(1 - mae_m / mae_n, 3) if mae_n > 0 else None, "satirlar": satir[-6:]}


def kalibre_et(seri: pd.DataFrame) -> dict:
    """Tek SKU: `seri` (en eski önce; kolonlar harcama, gelir). Dönüş: durum 'kalibre'|'varsayim', neden/μ/aralık/doğrulama/β."""
    n0 = len(seri)
    if n0 < MIN_HAFTA:
        return {"durum": "varsayim", "neden": f"En az {MIN_HAFTA} tam hafta harcama kaydı gerekir (var: {n0}).", "hafta": n0}
    s = seri["harcama"].to_numpy(float)
    y = seri["gelir"].to_numpy(float)
    t = np.arange(n0, dtype=float)
    cv = float(np.std(s) / np.mean(s)) if np.mean(s) > 0 else 0.0
    if cv < MIN_CV:
        return {"durum": "varsayim", "neden": f"Haftalık harcama neredeyse sabit (değişkenlik {cv:.2f} < {MIN_CV}); etki ayrıştırılamaz.", "hafta": n0}
    ay = _aykirilar(_ols(y, s, t)[1])
    if ay:
        keep = np.array([i for i in range(n0) if i not in ay])
        if len(ay) > 0.2 * n0 or len(keep) < MIN_HAFTA:
            return {"durum": "varsayim", "neden": f"Aykırı hafta çok ({len(ay)}/{n0}); veri güvenilir değil.", "hafta": n0, "aykiri": len(ay)}
        s, y, t = s[keep], y[keep], t[keep]
    beta, _, se, df = _ols(y, s, t)
    if df < 3 or se == 0:
        return {"durum": "varsayim", "neden": "Serbestlik derecesi yetersiz.", "hafta": len(y)}
    mu = float(beta[1])
    kr = _t_kritik(df)
    alt, ust = mu - kr * se, mu + kr * se
    dog = _dogrula(y, s, t)
    out = {"hafta": len(y), "aykiri": len(ay), "mu": round(mu, 3), "mu_aralik": [round(alt, 3), round(ust, 3)], "dogrulama": dog, "degiskenlik": round(cv, 2),
           "aciklama": "Haftalık net gelir ~ sabit + μ·reklam harcaması + zaman eğilimi (en küçük kareler)."}
    if alt <= 0:
        return {**out, "durum": "varsayim", "neden": f"Reklam etkisi %95 güvenle sıfırdan ayırt edilemedi (μ aralığı {alt:.2f} ile {ust:.2f})."}
    if dog is None or dog["iyilesme"] is None or dog["iyilesme"] < MIN_IYILESME:
        return {**out, "durum": "varsayim", "neden": "Zaman sıralı doğrulamada model, harcamayı yok sayan tahmini yeterince geçemedi."}
    beta_secimi = None
    if len(y) >= MIN_HAFTA_BETA and s.max() / max(s[s > 0].min(), 1e-9) >= 3:
        en = None
        for b in BETA_ADAYLARI:
            sb = np.where(s > 0, s, 0.0) ** b
            d = _dogrula(y, sb, t)
            if d and d["mae_model"] is not None and (en is None or d["mae_model"] < en[1]):
                en = (b, d["mae_model"])
        if en and dog["mae_model"] > 0 and en[1] < 0.95 * dog["mae_model"]:
            beta_secimi = en[0]
    return {**out, "durum": "kalibre", "beta": beta_secimi, "beta_kaynak": "veri" if beta_secimi else "varsayim",
            "neden": "Etki sıfırdan ayırt edilebilir ve zaman sıralı doğrulamada naif tahmini geçti. Bu bir tahmindir, garanti değildir."}


def hepsini_kalibre_et(satirlar: pd.DataFrame, harcamalar: pd.DataFrame, bitis: pd.Timestamp) -> dict[str, dict]:
    return {b: kalibre_et(seri) for b, seri in haftalik_seriler(satirlar, harcamalar, bitis).items()}


def _t_kritik(df: int) -> float:
    """Çift taraflı %95 t kritik değeri: df ≤ 10 için tablo, üstü için Cornish-Fisher yaklaşıklığı."""
    return _T_TABLO[int(df)] if int(df) in _T_TABLO else _t_kritik_yaklasik(df)
