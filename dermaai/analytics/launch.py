"""Ürün lansman asistanı: planlanan ürünü marj, rekabet, fiyat konumu ve farklılaşma açısından değerlendirir.

Skor şeffaftır (bileşenleri döner) ve yalnız eldeki kanıtlarla hesaplanır; eksik kanıt bileşeni 'veri yok' sayılır,
skora uydurma puan eklenmez. Skor "başarı tahmini" değildir, hazırlık ve risk özetidir.
"""
from __future__ import annotations

import numpy as np

from . import profit

AGIRLIK = {"marj": 40, "rekabet": 25, "fiyat_konumu": 20, "farklilasma": 15}


def degerlendir(v: profit.Varsayim, fiyat: float, rakip_fiyatlari: list[float] | None, kategori: dict | None,
                ihtiyaclar: dict | None = None, formul: dict | None = None, hedef_marj: float = 0.25, min_marj: float = 0.10) -> dict:
    e = profit.birim_ekonomi(fiyat, v)
    bilesen: dict[str, dict] = {}
    marj = e["net_marj_yuzde"]
    p = 0.0 if marj is None else float(np.clip((marj - 0) / (hedef_marj * 100), 0, 1))
    bilesen["marj"] = {"puan": round(p * AGIRLIK["marj"], 1), "aciklama": f"Net marj %{marj} (hedef %{hedef_marj * 100:.0f})"}
    if kategori and kategori.get("urun"):
        hhi = kategori.get("hhi")
        yog = 0.5 if hhi is None or hhi != hhi else float(np.clip(1 - hhi / 5000, 0, 1))     # HHI 0-10000; 5000+ çok yoğun
        marka = min(kategori.get("marka", 0) / 25, 1)
        pr = 0.6 * yog + 0.4 * (1 - marka * 0.5)
        bilesen["rekabet"] = {"puan": round(pr * AGIRLIK["rekabet"], 1),
                              "aciklama": f"{kategori['urun']} ürün, {kategori.get('marka')} marka" + ("" if hhi is None or hhi != hhi else f", HHI {hhi:.0f}")}
    else:
        bilesen["rekabet"] = {"puan": None, "aciklama": "Kategori verisi yok"}
    r = profit.fiyat_onerisi(v, rakip_fiyatlari, min_marj, hedef_marj)
    if r.get("rakip"):
        med = r["rakip"]["medyan"]
        sapma = fiyat / med - 1
        fp = float(np.clip(1 - max(abs(sapma) - 0.1, 0) / 0.4, 0, 1))         # ±%10 içinde tam puan
        bilesen["fiyat_konumu"] = {"puan": round(fp * AGIRLIK["fiyat_konumu"], 1), "aciklama": f"Rakip medyanına göre %{sapma * 100:+.0f}"}
    else:
        bilesen["fiyat_konumu"] = {"puan": None, "aciklama": "En az 3 rakip fiyatı gerekir"}
    kanit = []
    if ihtiyaclar and ihtiyaclar.get("yeterli"):
        kanit.append(min(len(ihtiyaclar["firsatlar"]) / 3, 1))
    if formul and formul.get("yeterli"):
        kanit.append(min(len(formul["farklilastirici_iceren"]) / 2, 1) * (0.5 if formul["eksik_standart"] else 1))
    bilesen["farklilasma"] = ({"puan": round(float(np.mean(kanit)) * AGIRLIK["farklilasma"], 1), "aciklama": "Şikâyet temaları ve formül farkı"}
                              if kanit else {"puan": None, "aciklama": "Yorum veya INCI kanıtı yok"})
    bilinen = {k: b for k, b in bilesen.items() if b["puan"] is not None}
    olculen_agirlik = sum(AGIRLIK[k] for k in bilinen)
    skor = round(sum(b["puan"] for b in bilinen.values()) / olculen_agirlik * 100) if olculen_agirlik else None
    kontrol = []
    if e["net_kar"] <= 0:
        kontrol.append({"seviye": "kritik", "madde": f"Bu fiyatta birim başı zarar: {e['net_kar']:.2f} TL. Başabaş fiyatı {profit.basabas_fiyati(v)} TL."})
    elif marj is not None and marj < min_marj * 100:
        kontrol.append({"seviye": "uyari", "madde": f"Marj taban marjın (%{min_marj * 100:.0f}) altında; fiyatı {r.get('taban_fiyat')} TL'ye çıkarın."})
    if r.get("durum") == "fiyat_savasi_riski":
        kontrol.append({"seviye": "uyari", "madde": r["mesaj"]})
    if ihtiyaclar and ihtiyaclar.get("yeterli"):
        for f in ihtiyaclar["firsatlar"][:3]:
            kontrol.append({"seviye": "firsat", "madde": f"Farklılaşma: {f['ihtiyac']} (yorumların %{f['kanit_oran_yuzde']}'inde şikâyet)."})
    if formul and formul.get("yeterli") and formul["eksik_standart"]:
        kontrol.append({"seviye": "uyari", "madde": "Kategorinin standart içerikleri eksik: " + ", ".join(formul["eksik_standart"][:5])})
    eksik_kanit = [k for k, b in bilesen.items() if b["puan"] is None]
    return {"skor": skor, "skor_kapsami_yuzde": olculen_agirlik, "bilesenler": bilesen, "birim_ekonomi": e, "fiyat_onerisi": r,
            "kontrol_listesi": kontrol, "eksik_kanit": eksik_kanit,
            "not": "Skor hazırlık ve risk özetidir; satış başarısı tahmini değildir. Eksik kanıt skora dahil edilmez."}
