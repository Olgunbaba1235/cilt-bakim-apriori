"""Rakip radarı: iki gözlem arasındaki fiyat, yeni/kalkan ürün, kampanya değişimleri ve konumlandırma.

Girdi `dataset.fiyat_gecmisi` biçimindeki tarihsel tablodur (urun_id, zaman, fiyat, kampanyalar, ad, marka,
yaprak_kategori, ...). Yalnız yetkili ve etiketli kaynaklardan gelen gözlemler üzerinde çalışır; tek gözlem varsa
"değişim yok" demez, "karşılaştırma için en az iki gözlem gerekir" der. Önem puanı 0-100 arasıdır ve açıktır:
tür taban puanı + değişim büyüklüğü + izlenen marka katkısı.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ESIKLER = {"fiyat_degisim_yuzde": 5.0, "buyuk_degisim_yuzde": 15.0, "min_urun_konum": 3}
ESIKLER_YAS = 14          # bu günden eski son gözlem "eski veri" uyarısı taşır
TUR_PUANI = {"buyuk_fiyat_dususu": 60, "fiyat_dususu": 40, "fiyat_artisi": 30, "yeni_urun": 45, "kampanya_basladi": 35,
             "kampanya_bitti": 15, "urun_kalkti": 20}


def _kume(x) -> frozenset:
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return frozenset()
    return frozenset(str(i) for i in x)


def _puan(tur: str, degisim: float | None, izlenen: bool) -> int:
    p = TUR_PUANI[tur] + (min(abs(degisim), 50) * 0.6 if degisim is not None else 0) + (20 if izlenen else 0)
    return int(round(min(p, 100)))


def radar(gecmis: pd.DataFrame, izlenen_markalar: list[str] | None = None, esikler: dict | None = None, limit: int = 50) -> dict:
    es = {**ESIKLER, **(esikler or {})}
    if gecmis is None or gecmis.empty:
        return {"yeterli": False, "mesaj": "Gözlem verisi yok.", "bildirimler": []}
    g = gecmis.dropna(subset=["fiyat"]).copy()
    g = g[np.isfinite(g["fiyat"]) & (g["fiyat"] > 0)]
    zamanlar = sorted(g["zaman"].unique())
    if len(zamanlar) < 2:
        return {"yeterli": False, "mesaj": "Karşılaştırma için en az iki gözlem gerekir.", "gozlem_sayisi": len(zamanlar), "bildirimler": []}
    izlenen = {m.casefold() for m in (izlenen_markalar or [])}
    t_son, t_once = zamanlar[-1], zamanlar[-2]
    son = g[g["zaman"] == t_son].drop_duplicates("urun_id", keep="last").set_index("urun_id")
    once = g[g["zaman"] == t_once].drop_duplicates("urun_id", keep="last").set_index("urun_id")
    daha_eski = set(g[g["zaman"] < t_once]["urun_id"]) | set(once.index)
    bildirimler = []

    def _kayit(tur, uid, satir, baslik, detay, degisim=None, **ek):
        marka = satir.get("marka")
        izl = isinstance(marka, str) and marka.casefold() in izlenen
        bildirimler.append({"tur": tur, "urun_id": uid if isinstance(uid, str) else int(uid), "urun_adi": satir.get("ad"), "marka": marka,
                            "kategori": satir.get("yaprak_kategori"), "onem": _puan(tur, degisim, izl), "izlenen_marka": izl,
                            "baslik": baslik, "detay": detay, **ek})

    for uid in son.index.intersection(once.index):
        a, b = once.loc[uid], son.loc[uid]
        d = (b["fiyat"] / a["fiyat"] - 1) * 100
        if abs(d) >= es["fiyat_degisim_yuzde"]:
            tur = "fiyat_artisi" if d > 0 else ("buyuk_fiyat_dususu" if d <= -es["buyuk_degisim_yuzde"] else "fiyat_dususu")
            _kayit(tur, uid, b, f"{b['ad']}: fiyat %{d:+.1f}", f"{a['fiyat']:,.2f} TL → {b['fiyat']:,.2f} TL",
                   round(d, 1), onceki_fiyat=float(a["fiyat"]), yeni_fiyat=float(b["fiyat"]))
        ka, kb = _kume(a.get("kampanyalar")), _kume(b.get("kampanyalar"))
        if kb - ka:
            _kayit("kampanya_basladi", uid, b, f"{b['ad']}: yeni kampanya", ", ".join(sorted(kb - ka)))
        elif ka - kb:
            _kayit("kampanya_bitti", uid, b, f"{b['ad']}: kampanya bitti", ", ".join(sorted(ka - kb)))
    for uid in son.index.difference(once.index):
        if uid not in daha_eski:
            b = son.loc[uid]
            _kayit("yeni_urun", uid, b, f"Yeni ürün: {b['ad']}", f"{b['fiyat']:,.2f} TL" + (f" · {b['marka']}" if isinstance(b.get("marka"), str) else ""),
                   fiyat=float(b["fiyat"]))
    for uid in once.index.difference(son.index):
        a = once.loc[uid]
        _kayit("urun_kalkti", uid, a, f"Listeden çıktı: {a['ad']}", f"Son fiyat {a['fiyat']:,.2f} TL")
    bildirimler.sort(key=lambda x: (-x["onem"], x["tur"], x["urun_id"]))

    # Konumlandırma: marka × kategori fiyat endeksi (kategori medyanı = 100), son gözleme göre.
    k = son.dropna(subset=["marka", "yaprak_kategori"]).reset_index()
    konum = []
    for kat, grup in k.groupby("yaprak_kategori"):
        medyan = grup["fiyat"].median()
        for marka, m in grup.groupby("marka"):
            if len(m) >= es["min_urun_konum"]:
                konum.append({"kategori": kat, "marka": marka, "urun": int(len(m)), "medyan_fiyat": round(float(m["fiyat"].median()), 2),
                              "fiyat_endeksi": round(float(m["fiyat"].median() / medyan * 100), 1),
                              "izlenen_marka": marka.casefold() in izlenen})
    konum.sort(key=lambda x: (x["kategori"], -x["fiyat_endeksi"]))
    sayim = pd.Series([b["tur"] for b in bildirimler]).value_counts().to_dict() if bildirimler else {}
    yas = (pd.Timestamp.now(tz="UTC") - pd.Timestamp(t_son).tz_convert("UTC")).days if pd.Timestamp(t_son).tzinfo else None
    return {"yeterli": True, "veri_yasi_gun": yas, "eski_veri": yas is not None and yas > ESIKLER_YAS, "donem": {"onceki": pd.Timestamp(t_once).isoformat(), "son": pd.Timestamp(t_son).isoformat()},
            "gozlem_sayisi": len(zamanlar), "ortak_urun": int(len(son.index.intersection(once.index))),
            "sayim": sayim, "bildirimler": bildirimler[:limit], "toplam_bildirim": len(bildirimler), "konumlandirma": konum,
            "yontem": "Son iki gözlem karşılaştırılır; önem = tür puanı + değişim büyüklüğü + izlenen marka katkısı."}
