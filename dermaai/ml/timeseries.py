"""Zaman serisi analizi: yeterli tarihsel tarama birikince fiyat endeksi ve eğilim.

En az `MIN_TARAMA` farklı terfi etmiş tarama yoksa analiz yapılmaz ve bu açıkça raporlanır.
Endeks, her iki taramada da bulunan ürünlerin fiyat oranlarının medyanıyla zincirlenir; böylece
ürün karışımındaki değişim fiyat değişimi gibi görünmez.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_TARAMA = 4
MIN_ESLESEN = 5
MIN_TAHMIN = 12


def fiyat_endeksi(gecmis: pd.DataFrame, grup: str = "bolge") -> dict:
    zamanlar = sorted(gecmis["zaman"].dropna().unique()) if not gecmis.empty else []
    if len(zamanlar) < MIN_TARAMA:
        return {"yeterli": False, "mevcut_tarama": len(zamanlar), "gerekli_tarama": MIN_TARAMA}
    d = gecmis[np.isfinite(gecmis["fiyat"]) & (gecmis["fiyat"] > 0)]
    kaynaklar = None
    if {"kaynak", "kaynak_adi"} <= set(d.columns):
        iz = d[["zaman", "kaynak", "kaynak_adi"]].fillna({"kaynak": "", "kaynak_adi": ""}).drop_duplicates()
        kaynaklar = {z: (k["kaynak"].iloc[0], k["kaynak_adi"].iloc[0]) for z, k in iz.groupby("zaman") if len(k) == 1}
    satirlar = []
    for g_ad, g in d.groupby(grup):
        ilk = g["zaman"].min()
        tarih = [zaman for zaman in zamanlar if zaman >= ilk]
        anliklar = {zaman: a.drop_duplicates("urun_id").set_index("urun_id")["fiyat"] for zaman, a in g.groupby("zaman")}
        bos = pd.Series(dtype=float)
        endeks = 100.0
        satirlar.append({grup: g_ad, "zaman": ilk, "endeks": endeks, "eslesen_urun": len(anliklar[ilk]), "olculdu": True})
        for once, simdi in zip(tarih, tarih[1:]):
            a = anliklar.get(once, bos)
            b = anliklar.get(simdi, bos)
            ortak = a.index.intersection(b.index)
            olculdu = len(ortak) >= MIN_ESLESEN and (kaynaklar is None or
                                                   (once in kaynaklar and kaynaklar[once] == kaynaklar.get(simdi)))
            if olculdu:
                endeks *= float(np.median(b[ortak] / a[ortak]))
            satirlar.append({grup: g_ad, "zaman": simdi, "endeks": round(endeks, 2), "eslesen_urun": len(ortak),
                             "olculdu": olculdu})  # False: yeterli eşleşme yok, endeks öncekinden taşındı
    e = pd.DataFrame(satirlar)
    if e.empty:
        return {"yeterli": False, "mevcut_tarama": len(zamanlar), "gerekli_tarama": MIN_TARAMA,
                "gerekce": "Karşılaştırılabilir pozitif fiyat bulunamadı."}
    egilim = []
    for g_ad, g in e.groupby(grup):
        if not g["olculdu"].iloc[1:].any():
            continue  # hiçbir adım ölçülemedi: düz çizgiyi "eğilim yok" diye sunma
        g = g[g["olculdu"]]
        gun = (pd.to_datetime(g["zaman"]) - pd.to_datetime(g["zaman"]).min()).dt.total_seconds() / 86400
        if gun.max() > 0:
            egim = np.polyfit(gun, g["endeks"], 1)[0]
            egilim.append({grup: g_ad, "gunluk_degisim_puan": round(float(egim), 3), "son_endeks": float(g["endeks"].iloc[-1])})
    return {"yeterli": True, "endeks": e, "egilim": pd.DataFrame(egilim), "tarama": len(zamanlar)}


def endeks_tahmini(gecmis: pd.DataFrame, endeks: dict, grup: str) -> dict:
    """Tek gözlem ileri. Aday, geçmişte son değeri taşıyan modeli geçmelidir."""
    temel = {"gerekli_gozlem": MIN_TAHMIN, "ufuk": 1, "taban": "Son ölçülen değer",
             "yontem": "Son beş log değişimin medyanı", "gruplar": []}
    if not endeks["yeterli"]:
        return {**temel, "yeterli": False, "gerekce": f"Tahmin için en az {MIN_TAHMIN} düzenli ölçüm gerekir."}
    for ad, grup_df in endeks["endeks"].groupby(grup):
        d = grup_df.sort_values("zaman").tail(32)
        z = pd.to_datetime(d["zaman"], utc=True)
        aday = {grup: ad, "yeterli": False, "gozlem": len(d)}
        temel["gruplar"].append(aday)
        if len(d) < MIN_TAHMIN or not d["olculdu"].all() or (d["eslesen_urun"] < MIN_ESLESEN).any():
            aday["gerekce"] = "Kesintisiz ve yeterli sayıda eşleşen fiyat gözlemi yok."
            continue
        araliklar = z.diff().dropna().dt.total_seconds().to_numpy()
        adim = float(np.median(araliklar))
        if adim <= 0 or (z.iloc[-1] - z.iloc[0]).days < 14 or np.any(np.abs(araliklar - adim) > adim * 0.15):
            aday["gerekce"] = "Gözlem aralıkları düzenli değil veya gözlem süresi 14 günden kısa."
            continue
        kaynak = gecmis[(gecmis[grup] == ad) & gecmis["zaman"].isin(d["zaman"])]
        if kaynak[["kaynak", "kaynak_adi"]].drop_duplicates().shape[0] != 1:
            aday["gerekce"] = "Gözlem döneminde veri kaynağı değişti."
            continue
        y = d["endeks"].to_numpy(float)
        if not np.isfinite(y).all() or (y <= 0).any():
            aday["gerekce"] = "Fiyat endeksinde geçersiz değer var."
            continue
        log_y = np.log(y)

        def kestir(t: int) -> float:
            return float(np.exp(log_y[t - 1] + np.median(np.diff(log_y[max(0, t - 6):t]))))

        deneme = range(max(6, len(y) - 8), len(y))
        hata = float(np.mean([abs(kestir(t) - y[t]) for t in deneme]))
        taban_hata = float(np.mean([abs(y[t - 1] - y[t]) for t in deneme]))
        aday.update(deneme=len(deneme), mae=hata, taban_mae=taban_hata)
        if not taban_hata or hata > 0.9 * taban_hata:
            aday["gerekce"] = "Model geçmiş sınamada son değeri taşıyan basit yöntemi yeterince geçemedi."
            continue
        aday.update(yeterli=True, zaman=z.iloc[-1] + pd.Timedelta(seconds=adim), tahmin=round(kestir(len(y)), 2))
    yeterli = any(g["yeterli"] for g in temel["gruplar"])
    return {**temel, "yeterli": yeterli, "gerekce": None if yeterli else "Tahmin eşiğini geçen bir grup yok."}
