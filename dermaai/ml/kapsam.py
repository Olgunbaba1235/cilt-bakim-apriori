"""Analizlerin hangi veri alanlarını gerektirdiği ve eldeki katalogda bulunup bulunmadığı. Eksik alan yalnız ona BAĞLI analizi sınırlar.

`puan_sayisi` = değerlendirme sayısı (ratingCount). Yorum sayısı (reviewCount) ile eşitlenmez, yerine konmaz, tahmin edilmez."""
from __future__ import annotations

import pandas as pd

GEREKSINIMLER = {
    "regresyon": {"ad": "Regresyon (ilgi göstergesi)", "gerekli": ["fiyat", "puan", "puan_sayisi", "indirim_orani"],
                  "neden": "Hedef değişken log(1 + değerlendirme sayısı)'dır; ratingCount yoksa tanımsızdır."},
    "segmentasyon": {"ad": "K-Means segmentasyonu", "gerekli": ["fiyat", "puan"], "istege_bagli": ["puan_sayisi"],
                     "neden": "ratingCount yoksa segmentler yalnız fiyat ve puanla kurulur; 'ilgi' boyutu ve adı kullanılmaz."},
    "anomali": {"ad": "Çok değişkenli anomali", "gerekli": ["fiyat", "puan", "indirim_orani"], "istege_bagli": ["puan_sayisi"],
                "neden": "ratingCount yoksa anomali özellikleri fiyat, puan ve indirimdir."},
    "apriori": {"ad": "Öznitelik birlikteliği (Apriori)", "gerekli": ["icerikler"], "neden": "Yalnız içerik/öznitelik listesi gerekir."},
    "benzerlik": {"ad": "Ürün benzerliği", "gerekli": ["ad", "yaprak_kategori", "fiyat"], "neden": "Kategori, içerik ve fiyat yakınlığı."},
    "firsat": {"ad": "Fırsat skoru", "gerekli": ["fiyat", "puan", "puan_sayisi"], "neden": "İlgi bileşeni ratingCount'a dayanır."},
}


def alan_kapsami(df: pd.DataFrame) -> dict:
    """Her analiz için: çalışır mı, hangi alan eksik, ne yapılır. Satır sayısı değil sütunun kaynakta HİÇ bulunmaması sınırlar."""
    n = len(df)
    dolu = {c: int(df[c].notna().sum()) if c in df else 0 for c in {a for g in GEREKSINIMLER.values() for a in g["gerekli"] + g.get("istege_bagli", [])}}
    sonuc = {}
    for kod, g in GEREKSINIMLER.items():
        eksik = [a for a in g["gerekli"] if dolu[a] == 0]
        sonuc[kod] = {"ad": g["ad"], "calisir": not eksik and n > 0, "eksik_alanlar": eksik, "gerekli": g["gerekli"],
                      "istege_bagli_eksik": [a for a in g.get("istege_bagli", []) if dolu[a] == 0], "not": g["neden"]}
    return {"satir": n, "rating_count_var": dolu["puan_sayisi"] > 0, "rating_count_dolu": dolu["puan_sayisi"], "analizler": sonuc,
            "uyari": None if dolu["puan_sayisi"] > 0 else "Değerlendirme sayısı (ratingCount) bu kaynakta yok. Yorum sayısı (reviewCount) onun yerine KULLANILMAZ; yalnız buna bağlı analizler sınırlandı."}
