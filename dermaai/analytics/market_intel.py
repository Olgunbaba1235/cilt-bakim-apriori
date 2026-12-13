"""Satıcı hesabından BAĞIMSIZ pazar istihbaratı: dinamik kategori ağacı, kategori detayı, satıcı teklifleri, yorum özetleri, veri kalitesi, yeni ürün tespiti.
Yalnız aktif gerçek Trendyol kataloğundan hesaplanır. Katalog kapsamı pazarın tamamı sayılmaz; satış adedi gözlenmez ve üretilmez."""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from . import market, pricing

KAPSAM_UYARISI = "Gözlenen katalog kapsamı, Trendyol pazarının tamamı veya kesin büyüklüğü değildir."
KALITE_AGIRLIKLARI = {"fiyat": 25, "marka": 10, "kategori": 10, "puan": 15, "url": 10, "liste_fiyati": 5, "birim_fiyat": 10, "satici": 5, "dogrulanmis_inci": 5, "yorum_ozeti": 5}


def _yol(r) -> list[str]:
    y = r.get("kategori_yolu")
    if isinstance(y, (list, tuple)) and len(y):
        return [str(p) for p in y]
    return [str(p) for p in (r.get("bolge"), r.get("yaprak_kategori")) if isinstance(p, str) and p]


def birlestir(df: pd.DataFrame, zengin: pd.DataFrame) -> pd.DataFrame:
    """Ürün satırlarına zengin alanları (yol, satıcı, teklifler, yorum özeti) ekler; eksikse boş bırakır."""
    if df.empty:
        return df
    d = df.drop_duplicates("urun_id").copy()
    if zengin is not None and not zengin.empty:
        d = d.merge(zengin.drop_duplicates("urun_id"), on="urun_id", how="left", suffixes=("", "_z"))
    for kolon in ("kategori_yolu", "satici", "teklifler", "yorum_ozeti"):
        if kolon not in d:
            d[kolon] = None
    d["yol"] = [_yol(r) for r in d.to_dict("records")]
    return d


def kategori_agaci(d: pd.DataFrame) -> dict:
    """Her ürün yolundaki her düzeye sayılır (üst kategori alt kategorileri kapsar). Yol yoksa bölge → yaprak kategori türetilir ve bu açıkça belirtilir."""
    if d.empty:
        return {"dugumler": [], "kaynak": None}
    uyeler: dict[tuple, set] = {}
    for uid, yol in zip(d["urun_id"], d["yol"]):
        for i in range(1, len(yol) + 1):
            uyeler.setdefault(tuple(yol[:i]), set()).add(uid)
    gercek_yol = d["kategori_yolu"].map(lambda x: isinstance(x, (list, tuple)) and len(x) > 0).any()
    idx = d.set_index("urun_id")
    dugumler = []
    for yol, ids in sorted(uyeler.items()):
        alt = idx.loc[list(ids)]
        dugumler.append({"yol": " > ".join(yol), "ad": yol[-1], "ust": " > ".join(yol[:-1]) or None, "duzey": len(yol), "urun": len(ids), "marka": int(alt["marka"].nunique()),
                         "medyan_fiyat": None if alt["fiyat"].dropna().empty else round(float(alt["fiyat"].median()), 2)})
    return {"dugumler": dugumler, "kaynak": "Trendyol kategori yolu" if gercek_yol else "bölge → yaprak kategori (türetilmiş; kaynak yol vermedi)", "uyari": KAPSAM_UYARISI}


def kategori_urunleri(d: pd.DataFrame, kategori: str) -> pd.DataFrame:
    """`kategori`: tam yol ('A > B') ya da düzey adı; eşleşen düğümün tüm alt kategorilerindeki ürünleri döner."""
    hedef = [p.strip() for p in kategori.split(">") if p.strip()]
    if not hedef:
        return d.iloc[0:0]
    n = len(hedef)
    if n > 1:
        return d[d["yol"].map(lambda y: y[:n] == hedef)]
    return d[d["yol"].map(lambda y: hedef[0] in y)]


def _hist(f: pd.Series, kova: int = 6) -> list[dict]:
    f = f[np.isfinite(f)]
    if f.empty:
        return []
    alt = float(np.floor(f.min()))
    gen = max(1.0, float(np.ceil((f.max() - alt + 1) / kova)))
    sayac = ((f - alt) // gen).astype(int).clip(upper=kova - 1).value_counts()
    return [{"alt": alt + i * gen, "ust": alt + (i + 1) * gen, "adet": int(sayac.get(i, 0))} for i in range(kova)]


def yorum_toplami(alt: pd.DataFrame) -> dict:
    """Ürün yorum özetlerini toplar (ham yorum saklanmaz). Kapsam: özeti olan ürün / toplam ürün."""
    ozetler = [o for o in alt["yorum_ozeti"] if isinstance(o, dict) and o.get("yorum")]
    if not ozetler:
        return {"yeterli": False, "kapsam_urun": 0, "gerekce": "Bu kategoride yorum özeti olan ürün yok (yorumlar sağlayıcıdan çekilmedi)."}
    tema: dict[str, dict] = {}
    for o in ozetler:
        for t in o.get("temalar") or []:
            x = tema.setdefault(t["tema"], {"tema": t["tema"], "etiket": t.get("etiket", t["tema"]), "adet": 0})
            x["adet"] += int(t["adet"])
    toplam, olumsuz = sum(o["yorum"] for o in ozetler), sum(o.get("olumsuz_yorum", 0) for o in ozetler)
    return {"yeterli": toplam >= 30, "kapsam_urun": len(ozetler), "toplam_urun": int(len(alt)), "yorum": int(toplam), "olumsuz_yorum": int(olumsuz),
            "olumsuz_oran_yuzde": round(olumsuz / toplam * 100, 1), "temalar": sorted(tema.values(), key=lambda x: (-x["adet"], x["tema"]))[:10],
            "uyari": None if toplam >= 30 else "30'dan az yorum; yön gösterir, istatistiksel çıkarım için yetersizdir."}


def veri_kalitesi(d: pd.DataFrame, veri_tarihi: dt.datetime | None, simdi: dt.datetime | None = None) -> dict:
    """Ürün başına 0–100 kalite skoru (alan doluluğu × güncellik çarpanı) ve alan doluluk oranları."""
    simdi = simdi or dt.datetime.now(dt.timezone.utc)
    if d.empty:
        return {"urun": 0, "skor": None}
    dolu = pd.DataFrame({
        "fiyat": d["fiyat"].notna() & (d["fiyat"] > 0), "marka": d["marka"].notna(), "kategori": d["yaprak_kategori"].notna(),
        "puan": d["puan"].notna() & d["puan_sayisi"].notna(), "url": d["url"].map(lambda x: isinstance(x, str) and x.startswith("https://")),
        "liste_fiyati": d["liste_fiyati"].notna(), "birim_fiyat": d["birim_fiyat_100"].notna() if "birim_fiyat_100" in d else False,
        "satici": d["satici"].map(lambda x: isinstance(x, str) and bool(x)) | (d["satici_id"].notna() if "satici_id" in d else False),
        "dogrulanmis_inci": d["inci_beyan"].map(lambda x: isinstance(x, list) and bool(x)) if "inci_beyan" in d else False,
        "yorum_ozeti": d["yorum_ozeti"].map(lambda x: isinstance(x, dict) and bool(x.get("yorum")))}, index=d.index)
    skor_ham = sum(dolu[a].astype(float) * w for a, w in KALITE_AGIRLIKLARI.items())
    gun = None
    carpan = 1.0
    if veri_tarihi is not None:
        vt = veri_tarihi if veri_tarihi.tzinfo else veri_tarihi.replace(tzinfo=dt.timezone.utc)
        gun = max(0.0, (simdi - vt).total_seconds() / 86400)
        carpan = 1.0 if gun <= 2 else 0.9 if gun <= 7 else 0.7 if gun <= 30 else 0.4
    skor = (skor_ham * carpan).round(1)
    return {"urun": int(len(d)), "skor": round(float(skor.mean()), 1), "ham_skor": round(float(skor_ham.mean()), 1), "guncellik_gun": None if gun is None else round(gun, 1),
            "guncellik_carpani": carpan, "alan_doluluk_yuzde": {a: round(float(dolu[a].mean() * 100), 1) for a in KALITE_AGIRLIKLARI},
            "eksik_alanlar": [a for a in KALITE_AGIRLIKLARI if dolu[a].mean() < 0.5], "urun_skorlari": dict(zip(d["urun_id"].astype(int), skor)),
            "yontem": "Alan doluluğu ağırlıkları + güncellik çarpanı (≤2 gün 1.0; ≤7 gün 0.9; ≤30 gün 0.7; daha eski 0.4)."}


def yeni_urunler(gecmis: pd.DataFrame) -> dict:
    """Son gözlemde ilk kez görülen ürünler. En az iki gözlem tarihi gerekir; aksi halde hiçbir ürün 'yeni' sayılmaz."""
    if gecmis.empty or gecmis["zaman"].nunique() < 2:
        return {"yeterli": False, "urunler": [], "gerekce": "Yeni ürün tespiti için en az iki farklı gözlem tarihi gerekir."}
    ilk = gecmis.groupby("urun_id")["zaman"].min()
    son = gecmis["zaman"].max()
    ids = ilk[ilk == son].index
    k = gecmis[gecmis["urun_id"].isin(ids) & (gecmis["zaman"] == son)].drop_duplicates("urun_id")
    return {"yeterli": True, "gozlem_tarihi": son.isoformat(), "urunler": [{"urun_id": int(r.urun_id), "ad": r.ad, "marka": r.marka, "kategori": r.yaprak_kategori,
                                                                          "fiyat": None if pd.isna(r.fiyat) else round(float(r.fiyat), 2)} for r in k.itertuples()]}


def teklif_ozeti(satir: dict) -> dict:
    """Aynı ürünün satıcı teklifleri TEK ürün olarak kalır; fiyat farkı yüzdesiyle ayrı listelenir."""
    t = satir.get("teklifler")
    if not isinstance(t, list) or not t:
        return {"var": False, "gerekce": "Kaynak bu ürün için satıcı teklifi vermedi."}
    sirali = sorted(t, key=lambda x: x["fiyat"])
    en_ucuz = sirali[0]["fiyat"]
    return {"var": True, "satici_sayisi": len(sirali), "en_ucuz": en_ucuz, "en_pahali": sirali[-1]["fiyat"],
            "fark_yuzde": round((sirali[-1]["fiyat"] / en_ucuz - 1) * 100, 1) if en_ucuz else None,
            "teklifler": [{**x, "fark_yuzde": round((x["fiyat"] / en_ucuz - 1) * 100, 1)} for x in sirali]}


def kategori_detay(d: pd.DataFrame, gecmis: pd.DataFrame, kategori: str, veri_tarihi: dt.datetime | None = None, simdi: dt.datetime | None = None) -> dict:
    alt = kategori_urunleri(d, kategori)
    if alt.empty:
        raise LookupError("Kategori aktif gerçek katalogda bulunamadı.")
    fiyat = alt["fiyat"].astype(float)
    ozet = market.kategori_ozeti(alt.assign(_k=kategori), grup="_k").iloc[0].to_dict()
    ozet.pop("_k", None)
    marka = alt.groupby("marka").agg(urun=("urun_id", "count"), medyan_fiyat=("fiyat", "median"), degerlendirme=("puan_sayisi", "sum")).sort_values(["urun", "degerlendirme"], ascending=False)
    marka["pay_yuzde"] = (marka["urun"] / len(alt) * 100).round(1)
    firsat = None
    if len(alt) >= 5:
        try:
            tum = market.kategori_ozeti(d.drop_duplicates("urun_id"))
            skor = market.kategori_firsat_skoru(tum)
            satir = skor[skor["yaprak_kategori"] == kategori] if "yaprak_kategori" in skor else skor.iloc[0:0]
            firsat = None if satir.empty else {k: round(float(satir.iloc[0][k]), 3) for k in ("firsat_skoru", "bilesen_ilgi", "bilesen_memnuniyet_acigi", "bilesen_rekabet_azligi")}
        except Exception:                                            # fırsat skoru yeterli kategori gerektirir; yoksa boş kalır
            firsat = None
    degisim = {"yeterli": False}
    ids = set(alt["urun_id"])
    g = gecmis[gecmis["urun_id"].isin(ids)] if not gecmis.empty else gecmis
    if not g.empty and g["zaman"].nunique() >= 2:
        dg = pricing.fiyat_degisimleri(g)
        if not dg.empty:
            degisim = {"yeterli": True, "donem": [x.isoformat() for x in dg.attrs.get("donem", ())], "degisen_urun": int((dg["fiyat_degisim_yuzde"].abs() > 0).sum()),
                       "ortalama_degisim_yuzde": round(float(dg["fiyat_degisim_yuzde"].mean()), 2),
                       "en_cok_dusen": dg.head(3)[["urun_id", "ad", "fiyat_degisim_yuzde"]].to_dict("records"), "en_cok_artan": dg.tail(3)[["urun_id", "ad", "fiyat_degisim_yuzde"]].to_dict("records")}
    sid = alt["satici_id"].dropna() if "satici_id" in alt else pd.Series(dtype=float)
    segment = alt["fiyat_bandi"].value_counts().to_dict() if "fiyat_bandi" in alt else {}
    temiz = lambda x: None if isinstance(x, float) and not np.isfinite(x) else x
    return {"kategori": kategori, "urun": int(len(alt)), "marka": int(alt["marka"].nunique()), "satici": int(sid.nunique()) if len(sid) else None,
            "fiyat": {"ortalama": None if fiyat.dropna().empty else round(float(fiyat.mean()), 2), "medyan": None if fiyat.dropna().empty else round(float(fiyat.median()), 2),
                      "min": None if fiyat.dropna().empty else float(fiyat.min()), "max": None if fiyat.dropna().empty else float(fiyat.max()), "dagilim": _hist(fiyat)},
            "segmentler": {str(k): int(v) for k, v in segment.items()}, "ozet": {k: temiz(v) for k, v in ozet.items()},
            "marka_rekabeti": marka.head(8).reset_index().to_dict("records"),
            "populer_urunler": alt.sort_values("puan_sayisi", ascending=False, na_position="last").head(8)[["urun_id", "ad", "marka", "fiyat", "puan", "puan_sayisi"]].to_dict("records"),
            "firsat": firsat, "fiyat_degisimi": degisim, "yeni_urunler": yeni_urunler(g), "sikayetler": yorum_toplami(alt),
            "kalite": {k: v for k, v in veri_kalitesi(alt, veri_tarihi, simdi).items() if k != "urun_skorlari"}, "uyari": KAPSAM_UYARISI}
