"""MaviAPI zengin veri: kategori ağacı (get_categories), satıcı teklifleri (get_product → seller/other_sellers), yorum özeti (get_product_reviews).
Yanıt şemaları kamu dokümanındaki örneklerden okunmuştur ve gerçek yanıtla DOĞRULANMADI; ayrıştırıcılar toleranslıdır ve bilinmeyeni UYDURMAZ.
Her çağrı 5 kredi ve sert bütçe sınırına tabidir; sağlayıcı hazır değilse (`eksikler()`) hiçbir istek atılmaz. Ham yorum metni/yazar saklanmaz."""
from __future__ import annotations

import datetime as dt

from ..analytics import reviews
from . import market_data as md

LISTE_ANAHTARLARI = ("categories", "items", "results", "data")
COCUK_ANAHTARLARI = ("children", "sub_categories", "subcategories", "categories")


def istek(sag: md.MaviApiSaglayici, yol: str, params: dict, simdi: dt.datetime) -> tuple[int, dict]:
    """Bütçeyi düşer (istekten ÖNCE), isteği atar, defter durumunu işler. Hazır değilse hiçbir şey yapılmaz."""
    if e := sag.eksikler():
        raise md.SaglayiciHazirDegil("; ".join(e))
    sag.butce.harca(sag.kredi_basina, simdi)
    satir = getattr(sag.butce, "son_satir", None)
    try:
        durum, govde = sag._tasima("GET", sag.TABAN + yol, sag.basliklar(), params)
    except Exception:
        if satir is not None:
            satir.durum = "hata"
        raise
    if satir is not None:
        satir.durum = "ok" if durum == 200 else "hata"
    return durum, govde if isinstance(govde, dict) else {}


def kategori_yollari(govde: dict, azami_dugum: int = 5000) -> list[dict]:
    """Ağaç yanıtını düz yol listesine çevirir: [{"id", "yol": ["Üst", "Alt"], "yaprak": bool}]."""
    kok = next((govde[k] for k in LISTE_ANAHTARLARI if isinstance(govde.get(k), list)), None)
    if kok is None:
        return []
    cikti: list[dict] = []

    def gez(dugumler, ust):
        for n in dugumler:
            if len(cikti) >= azami_dugum or not isinstance(n, dict) or not isinstance(n.get("name"), str) or not n["name"].strip():
                continue
            yol = ust + [n["name"].strip()[:100]]
            cocuklar = next((n[k] for k in COCUK_ANAHTARLARI if isinstance(n.get(k), list) and n[k]), None)
            nid = n.get("id")
            cikti.append({"id": nid if isinstance(nid, int) and not isinstance(nid, bool) else None, "yol": yol, "yaprak": cocuklar is None})
            if cocuklar and len(yol) < 8:
                gez(cocuklar, yol)
    gez(kok, [])
    return cikti


def teklifler(govde: dict) -> list[dict]:
    """get_product yanıtından satıcı teklifleri: ana satıcı + other_sellers. Fiyatı olmayan teklif atlanır (uydurma yok)."""
    d = govde.get("product") if isinstance(govde.get("product"), dict) else govde
    sayi = lambda v: float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v < 1e9 else None
    cikti = []
    ana = d.get("seller")
    ad = ana.get("name") if isinstance(ana, dict) else ana if isinstance(ana, str) else None
    if ad and (f := sayi(d.get("selling_price")) or sayi(d.get("price"))):
        cikti.append({"satici": str(ad)[:200], "fiyat": round(f, 2), "stokta": d.get("in_stock") if isinstance(d.get("in_stock"), bool) else None})
    for x in (d.get("other_sellers") or [])[:19]:
        if not isinstance(x, dict):
            continue
        ad = next((x[k] for k in ("name", "seller_name", "merchant_name") if isinstance(x.get(k), str) and x[k].strip()), None)
        f = sayi(x.get("selling_price")) or sayi(x.get("price"))
        if ad and f:
            cikti.append({"satici": ad.strip()[:200], "fiyat": round(f, 2), "stokta": x.get("in_stock") if isinstance(x.get("in_stock"), bool) else None})
    return cikti


def yorum_ozeti(govde: dict) -> dict | None:
    """get_product_reviews yanıtından YALNIZ sayısal/tema özeti (metin ve yazar saklanmaz). Yorum yoksa None."""
    liste = next((govde[k] for k in ("reviews", "items", "results", "data") if isinstance(govde.get(k), list)), [])
    girdi = []
    for y in liste[: reviews.MAKS_YORUM]:
        if isinstance(y, dict) and isinstance(y.get("comment"), str):
            p = y.get("rating")
            girdi.append({"metin": y["comment"][: reviews.MAKS_UZUNLUK], "puan": p if isinstance(p, (int, float)) and not isinstance(p, bool) and 1 <= p <= 5 else None})
    if not girdi:
        return None
    a = reviews.sikayet_analizi(girdi)
    return {"yorum": a["yorum"], "olumsuz_yorum": a["olumsuz_yorum"], "ortalama_puan": a["ortalama_puan"],
            "temalar": [{"tema": t["tema"], "etiket": t["etiket"], "adet": t["adet"]} for t in a["temalar"]][:12]}
