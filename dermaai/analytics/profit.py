"""Birim ekonomisi, kârlılık ve akıllı fiyat önerisi (DermaAI 3.0).

Saf fonksiyonlar: yalnız kullanıcının girdiği maliyet varsayımları ve isteğe bağlı rakip fiyatlarıyla çalışır.
Veri toplamaz, kalıcı veri yazmaz.

Varsayımlar (yanıtta `varsayimlar` olarak da döner):
- Satış fiyatı KDV dahildir; maliyet, kargo ve diğer giderler KDV hariç girilir.
- Komisyon KDV HARİÇ ciro üzerinden hesaplanır ve komisyonun KDV'si indirilebilir (maliyete girmez) kabul edilir. DOĞRULANMAMIŞ varsayım:
  Trendyol'un resmî belgesi bulunamadı; üçüncü taraf kaynakların çoğu KDV hariç taban + ayrıca KDV yazıyor. Gerçek hakedişle doğrulanmalıdır
  (mutabakat modülü tabanı seçilebilir yapar).
- İade edilen siparişte ürün yeniden satılabilir (maliyet geri kazanılır), komisyon iade edilir,
  gidiş ve dönüş kargosu kaybedilir.
- Reklam gideri iade öncesi KDV hariç ciroya oranla düşer.
- Marj, iade sonrası KDV hariç net ciroya göre hesaplanır.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

VARSAYIMLAR = [
    "Satış fiyatı KDV dahil, maliyet/kargo/diğer gider KDV hariç.",
    "Komisyon KDV hariç ciro üzerinden alınır; komisyonun KDV'si indirilebilir kabul edilir (doğrulanmamış varsayım; gerçek hakedişle teyit edin).",
    "İadede ürün yeniden satılır, komisyon iade edilir, kargo (gidiş + dönüş) kaybedilir.",
    "Reklam gideri iade öncesi KDV hariç ciroya oranlıdır.",
    "Marj iade sonrası KDV hariç net ciroya göredir.",
]


@dataclass(frozen=True)
class Varsayim:
    maliyet: float                 # birim ürün maliyeti (KDV hariç)
    komisyon: float = 0.15         # 0-1
    kargo: float = 0.0             # sipariş başına (KDV hariç)
    kdv: float = 0.20              # 0-1
    reklam: float = 0.0            # ciroya oran, 0-1
    iade: float = 0.0              # sipariş iade oranı, 0-1
    diger: float = 0.0             # birim başına diğer gider (ambalaj, paketleme; KDV hariç)

    def dogrula(self) -> "Varsayim":
        for ad, d, ust in (("komisyon", self.komisyon, 0.6), ("kdv", self.kdv, 0.5), ("reklam", self.reklam, 0.8),
                           ("iade", self.iade, 0.9)):
            if not (isinstance(d, (int, float)) and math.isfinite(d) and 0 <= d <= ust):
                raise ValueError(f"{ad} 0 ile {ust} arasında olmalıdır.")
        for ad, d in (("maliyet", self.maliyet), ("kargo", self.kargo), ("diger", self.diger)):
            if not (isinstance(d, (int, float)) and math.isfinite(d) and d >= 0):
                raise ValueError(f"{ad} negatif olamaz.")
        if self.maliyet <= 0:
            raise ValueError("maliyet sıfırdan büyük olmalıdır.")
        return self

    @property
    def _sabit(self) -> float:
        return self.maliyet * (1 - self.iade) + self.kargo * (1 + self.iade) + self.diger

    @property
    def _katsayi(self) -> float:
        """Net kâr = (fiyat / (1+kdv)) * katsayi - sabit."""
        return (1 - self.iade) * (1 - self.komisyon) - self.reklam


def birim_ekonomi(fiyat: float, v: Varsayim) -> dict:
    """Bir satış fiyatındaki birim kâr kırılımı."""
    v = v.dogrula()
    if not (isinstance(fiyat, (int, float)) and math.isfinite(fiyat) and fiyat > 0):
        raise ValueError("fiyat sıfırdan büyük olmalıdır.")
    brut = fiyat / (1 + v.kdv)                   # KDV hariç ciro
    net_ciro = brut * (1 - v.iade)
    komisyon = brut * v.komisyon * (1 - v.iade)
    reklam = brut * v.reklam
    maliyet = v.maliyet * (1 - v.iade)
    kargo = v.kargo * (1 + v.iade)
    net = net_ciro - komisyon - reklam - maliyet - kargo - v.diger
    return {
        "fiyat": round(fiyat, 2), "kdv_haric_ciro": round(brut, 2), "iade_sonrasi_ciro": round(net_ciro, 2),
        "gider": {"urun_maliyeti": round(maliyet, 2), "komisyon": round(komisyon, 2), "kargo": round(kargo, 2),
                  "reklam": round(reklam, 2), "diger": round(v.diger, 2)},
        "net_kar": round(net, 2),
        "net_marj_yuzde": round(net / net_ciro * 100, 1) if net_ciro > 0 else None,
        "yatirim_getirisi_yuzde": round(net / v.maliyet * 100, 1),
    }


def fiyat_hedef_marj(v: Varsayim, marj: float) -> float | None:
    """Verilen net marjı (0-1) sağlayan en düşük KDV dahil fiyat; mümkün değilse None."""
    v = v.dogrula()
    payda = v._katsayi - marj * (1 - v.iade)
    return round(v._sabit * (1 + v.kdv) / payda, 2) if payda > 1e-9 else None


def basabas_fiyati(v: Varsayim) -> float | None:
    return fiyat_hedef_marj(v, 0.0)


def _nokta(fiyat: float | None, v: Varsayim) -> dict | None:
    return None if fiyat is None else birim_ekonomi(fiyat, v)


def fiyat_onerisi(v: Varsayim, rakip_fiyatlari: list[float] | None = None, min_marj: float = 0.10,
                  hedef_marj: float = 0.25) -> dict:
    """Marj tabanı ve rakip konumuna göre fiyat önerisi.

    Kural: piyasa medyanı hedef marjı sağlıyorsa medyanda kal (marj fırsatı), taban marjı sağlıyorsa medyanda kal
    ama uyar, taban marjın altındaysa fiyat savaşına girmeden taban fiyatı öner.
    """
    v = v.dogrula()
    if not (0 <= min_marj < hedef_marj < 0.9):
        raise ValueError("0 ≤ taban marj < hedef marj < 0.9 olmalıdır.")
    taban = fiyat_hedef_marj(v, min_marj)
    hedef = fiyat_hedef_marj(v, hedef_marj)
    basabas = basabas_fiyati(v)
    if taban is None or hedef is None:
        return {"durum": "uygulanamaz", "mesaj": "Komisyon, reklam ve iade oranları hedef marja izin vermiyor. Maliyet yapısını değiştirin.",
                "varsayimlar": VARSAYIMLAR}
    rakipler = np.array([x for x in (rakip_fiyatlari or []) if isinstance(x, (int, float)) and math.isfinite(x) and x > 0], dtype=float)
    cikti = {"basabas_fiyati": basabas, "taban_fiyat": taban, "hedef_fiyat": hedef, "varsayimlar": VARSAYIMLAR,
             "rakip_sayisi": int(len(rakipler))}
    if len(rakipler) < 3:
        cikti.update(durum="rakipsiz", onerilen_fiyat=hedef, nokta=_nokta(hedef, v),
                     mesaj=f"Güvenilir rakip karşılaştırması için en az 3 emsal fiyat gerekir. Hedef marjı ({hedef_marj:.0%}) sağlayan fiyat öneriliyor.")
        return cikti
    q1, med, q3 = (float(np.percentile(rakipler, p)) for p in (25, 50, 75))
    cikti["rakip"] = {"alt_ceyrek": round(q1, 2), "medyan": round(med, 2), "ust_ceyrek": round(q3, 2)}
    if med >= hedef:
        oner, durum = med, "marj_firsati"
        mesaj = f"Piyasa medyanı ({med:.2f} TL) hedef marjın üstünde. Fiyatı medyanda tutarak fazladan marj kazanın."
        if q3 > med * 1.05 and q3 >= hedef:
            oner, durum = round((med + q3) / 2, 2), "premium_firsati"
            mesaj = f"Piyasa medyanı hedef marjın üstünde ve üst çeyrek {q3:.2f} TL. Değer önerisi güçlüyse {oner:.2f} TL'ye çıkılabilir."
    elif med >= taban:
        oner, durum = med, "dar_marj"
        mesaj = f"Medyan fiyatta marj taban ile hedef arasında. Medyanda kalın ama reklam ve kargo maliyetini düşürmeye öncelik verin."
    else:
        oner, durum = taban, "fiyat_savasi_riski"
        fark = (taban / med - 1) * 100
        mesaj = (f"Piyasa medyanı ({med:.2f} TL) taban fiyatınızın ({taban:.2f} TL) %{fark:.0f} altında. "
                 "Fiyat savaşına girmeyin; maliyeti düşürün ya da farklılaşan (set, hacim, içerik) bir ürünle girin.")
    cikti.update(durum=durum, onerilen_fiyat=round(oner, 2), nokta=_nokta(round(oner, 2), v), mesaj=mesaj,
                 rakip_konumu_yuzde=round((oner / med - 1) * 100, 1))
    return cikti


def duyarlilik(v: Varsayim, fiyat: float, adim: float = 0.10) -> list[dict]:
    """Fiyat ±%adim ve iade/reklam şoklarında marj duyarlılığı (karar riski için)."""
    v = v.dogrula()
    from dataclasses import replace
    yuzde = f"%{adim * 100:.0f}"
    senaryolar = [("Mevcut", v, fiyat), (f"Fiyat {yuzde} düşerse", v, fiyat * (1 - adim)),
                  (f"Fiyat {yuzde} artarsa", v, fiyat * (1 + adim)),
                  ("Reklam oranı 2 puan artarsa", replace(v, reklam=min(v.reklam + 0.02, 0.8)), fiyat),
                  ("İade oranı 5 puan artarsa", replace(v, iade=min(v.iade + 0.05, 0.9)), fiyat)]
    sonuc = []
    for ad, vv, f in senaryolar:
        e = birim_ekonomi(f, vv)
        sonuc.append({"senaryo": ad, "fiyat": e["fiyat"], "net_kar": e["net_kar"], "net_marj_yuzde": e["net_marj_yuzde"]})
    return sonuc


def indirim_senaryolari(v: Varsayim, fiyat: float, indirimler=(0.05, 0.10, 0.15, 0.20, 0.30), esneklik: float | None = None) -> list[dict]:
    """İndirim kârlı mı? Varsayımsız çekirdek: **başabaş satış artışı** = eski birim kâr / yeni birim kâr − 1 (toplam kârın korunması için
    gereken minimum adet artışı). `esneklik` (fiyat esnekliği, ≤ 0; ör. −2) verilirse sabit esneklikli talep varsayımıyla beklenen kâr
    değişimi de eklenir; bu bir VARSAYIMDIR, ölçüm değildir. Eski birim kârı ≤ 0 ise artış hesaplanamaz."""
    v = v.dogrula()
    if esneklik is not None and not (-10 <= esneklik <= 0):
        raise ValueError("esneklik −10 ile 0 arasında olmalıdır.")
    eski = birim_ekonomi(fiyat, v)["net_kar"]
    sonuc = []
    for d in indirimler:
        yeni_fiyat = fiyat * (1 - d)
        yeni = birim_ekonomi(yeni_fiyat, v)["net_kar"]
        satir = {"indirim_yuzde": round(d * 100, 1), "fiyat": round(yeni_fiyat, 2), "birim_kar": yeni, "eski_birim_kar": eski}
        if eski <= 0:
            satir.update(durum="hesaplanamaz", basabas_artis_yuzde=None, not_="Mevcut fiyatta birim kâr sıfır veya negatif; indirim önce kârsızlığı artırır.")
        elif yeni <= 0:
            satir.update(durum="zarar", basabas_artis_yuzde=None, not_="Bu indirimde birim kâr ≤ 0; hiçbir satış artışı telafi edemez.")
        else:
            satir.update(durum="kosullu", basabas_artis_yuzde=round((eski / yeni - 1) * 100, 1),
                         not_=f"Toplam kârı korumak için satış adedi en az %{(eski / yeni - 1) * 100:.0f} artmalı.")
        if esneklik is not None and eski > 0:
            carpan = (1 - d) ** esneklik
            satir.update(varsayimsal_adet_degisimi_yuzde=round((carpan - 1) * 100, 1), varsayimsal_kar_degisimi_yuzde=round((yeni * carpan / eski - 1) * 100, 1))
        sonuc.append(satir)
    return sonuc
