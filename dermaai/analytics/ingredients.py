"""Eşleşen ürünlerde başlıkta görülen içerik adlarının değişimi."""

import pandas as pd

MIN_ESLESEN = 30


def trend(gecmis: pd.DataFrame, *, formulasyon: bool = False) -> dict:
    zamanlar = sorted(gecmis["zaman"].dropna().unique())
    sonuc = {"yeterli": False, "gozlem": len(zamanlar), "asgari_eslesen": MIN_ESLESEN,
             "veri_turu": "tedarikçi beyanlı INCI" if formulasyon else "ürün adında geçen içerik", "satirlar": []}
    if len(zamanlar) < 2:
        return {**sonuc, "gerekce": "İçerik değişimini görmek için en az iki gözlem gerekir."}
    once, son = zamanlar[-2:]
    iki = gecmis[gecmis["zaman"].isin([once, son])]
    if iki[["kaynak", "kaynak_adi"]].drop_duplicates().shape[0] != 1:
        return {**sonuc, "gerekce": "Son iki gözlem farklı kaynaklardan geliyor."}
    kolon = "inci_beyan" if formulasyon else "icerikler"
    a = iki[iki["zaman"] == once].dropna(subset=["ad"]).drop_duplicates("urun_id").set_index("urun_id")
    b = iki[iki["zaman"] == son].dropna(subset=["ad"]).drop_duplicates("urun_id").set_index("urun_id")
    ortak = a.index.intersection(b.index)
    payda = max(len(a), len(b), 1)
    if formulasyon:
        if "inci_beyan" not in a or not iki["kaynak"].eq("licensed_file").all():
            return {**sonuc, "gerekce": "Son iki gözlemde lisanslı tedarikçi beyanlı tam INCI listesi yok."}
        uygun = a.loc[ortak, kolon].map(lambda x: isinstance(x, list) and bool(x))
        uygun &= b.loc[ortak, kolon].map(lambda x: isinstance(x, list) and bool(x))
        ortak = ortak[uygun]
    n = len(ortak)
    kapsama = n / payda
    sonuc.update(eslesen_urun=n, eslesme_orani=kapsama, onceki_gozlem=once, son_gozlem=son,
                 onceki_tarama=int(a["tarama_id"].iloc[0]) if not a.empty else None,
                 son_tarama=int(b["tarama_id"].iloc[0]) if not b.empty else None)
    if n < MIN_ESLESEN or kapsama < 0.7:
        return {**sonuc, "gerekce": "Karşılaştırılabilir ürün sayısı veya örtüşme oranı yetersiz."}
    sayimlar = []
    for tablo in (a, b):
        icerikler = tablo.loc[ortak, kolon].map(lambda x: set(x) if isinstance(x, list) else set())
        sayimlar.append(icerikler.explode().value_counts())
    sayim = pd.concat(sayimlar, axis=1).fillna(0)
    sayim.columns = ["once", "son"]
    for ad, (eski, yeni) in sayim.iterrows():
        if max(eski, yeni) >= 3:
            sonuc["satirlar"].append({"icerik": ad, "once_urun": int(eski), "son_urun": int(yeni),
                                     "once_pay": round(eski / n * 100, 2), "son_pay": round(yeni / n * 100, 2),
                                     "fark_puan": round((yeni - eski) / n * 100, 2)})
    sonuc["satirlar"].sort(key=lambda satir: (-abs(satir["fark_puan"]), satir["icerik"]))
    return {**sonuc, "yeterli": bool(sonuc["satirlar"]),
            "gerekce": None if sonuc["satirlar"] else "Tekrar eden içerik kaydı bulunamadı."}
