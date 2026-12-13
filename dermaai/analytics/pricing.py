"""Fiyat ve kampanya takibi; fiyat alarmı değerlendirmesi."""
from __future__ import annotations

import numpy as np
import pandas as pd


def birim_fiyat_karsilastir(df: pd.DataFrame, min_emsal: int = 3) -> pd.DataFrame:
    """Aynı alt kategori ve ölçüde, ürün hariç emsallerle karşılaştır."""
    alanlar = ["urun_id", "ad", "marka", "yaprak_kategori", "birim", "birim_fiyat_100"]
    d = df[alanlar].dropna(subset=["yaprak_kategori", "birim_fiyat_100"])
    d = d[d["birim"].isin(["ml", "g"]) & np.isfinite(d["birim_fiyat_100"]) & (d["birim_fiyat_100"] > 0)]
    d = d.drop_duplicates("urun_id", keep="last")
    parcalar = []
    for _, grup in d.groupby(["yaprak_kategori", "birim"]):
        if len(grup) <= min_emsal:
            continue
        grup = grup.sort_values("birim_fiyat_100", kind="stable").copy()
        fiyatlar = grup["birim_fiyat_100"].to_numpy()
        siralar = np.arange(len(grup))
        sol, sag = (len(grup) - 2) // 2, (len(grup) - 1) // 2
        medyan = (fiyatlar[sol + (siralar <= sol)] + fiyatlar[sag + (siralar <= sag)]) / 2
        grup["emsal_urun"] = len(grup) - 1
        grup["emsal_medyan"] = medyan.round(2)
        grup["emsal_fark_yuzde"] = ((fiyatlar / medyan - 1) * 100).round(2)
        parcalar.append(grup)
    return (pd.concat(parcalar).sort_values(["yaprak_kategori", "birim", "emsal_fark_yuzde", "urun_id"])
            if parcalar else pd.DataFrame(columns=[*alanlar, "emsal_urun", "emsal_medyan", "emsal_fark_yuzde"]))


def fiyat_degisimleri(gecmis: pd.DataFrame) -> pd.DataFrame:
    """Son iki terfi etmiş tarama arasında her iki taramada da bulunan ürünlerin değişimi."""
    if gecmis.empty:
        return pd.DataFrame()
    zamanlar = sorted(gecmis["zaman"].unique())
    if len(zamanlar) < 2:
        return pd.DataFrame()
    a = gecmis[gecmis["zaman"] == zamanlar[-2]].set_index("urun_id")
    b = gecmis[gecmis["zaman"] == zamanlar[-1]].set_index("urun_id")
    ortak = a.index.intersection(b.index)
    ortak = ortak[(a.loc[ortak, "fiyat"] > 0) & (b.loc[ortak, "fiyat"] > 0) &
                 np.isfinite(a.loc[ortak, "fiyat"]) & np.isfinite(b.loc[ortak, "fiyat"])]
    d = b.loc[ortak, ["ad", "marka", "bolge", "yaprak_kategori", "fiyat", "puan_sayisi", "kampanyalar"]].copy()
    d["onceki_fiyat"] = a.loc[ortak, "fiyat"]
    d["fiyat_degisim_yuzde"] = ((d["fiyat"] / d["onceki_fiyat"] - 1) * 100).round(2)
    d["yeni_degerlendirme"] = d["puan_sayisi"] - a.loc[ortak, "puan_sayisi"]
    d["onceki_kampanyalar"] = a.loc[ortak, "kampanyalar"]
    d["kampanya_degisti"] = [set(x or []) != set(y or []) for x, y in zip(d["kampanyalar"], d["onceki_kampanyalar"])]
    d.attrs["donem"] = (zamanlar[-2], zamanlar[-1])
    return d.reset_index().sort_values("fiyat_degisim_yuzde")


def kampanya_ozeti(df: pd.DataFrame, grup: str = "bolge") -> pd.DataFrame:
    d = df.assign(kampanya=df["kampanyalar"]).explode("kampanya")
    toplam = df.groupby(grup)["urun_id"].count()
    k = d.dropna(subset=["kampanya"]).groupby([grup, "kampanya"])["urun_id"].nunique().rename("urun").reset_index()
    if k.empty:                                    # kaynak kampanya bildirmiyorsa (ör. yalnız fiyat/puan alanları) boş sonuç
        return k.assign(oran=pd.Series(dtype=float))
    k["oran"] = [u / toplam[g] for u, g in zip(k["urun"], k[grup])]
    return k.sort_values([grup, "urun"], ascending=[True, False])


KURALLAR = {
    "altina_duserse": "Fiyat eşiğin altına düşerse",
    "yuzde_dusus": "Fiyat önceki taramaya göre en az % eşik kadar düşerse",
    "yuzde_artis": "Fiyat önceki taramaya göre en az % eşik kadar artarsa",
}


def alarm_tetiklendi_mi(kural: str, esik: float, onceki: float | None, yeni: float | None) -> bool:
    if yeni is None or not np.isfinite(yeni) or yeni <= 0 or not np.isfinite(esik) or esik <= 0:
        return False
    if onceki is not None and (not np.isfinite(onceki) or onceki <= 0):
        return False
    if kural == "altina_duserse":
        return yeni < esik and (onceki is None or onceki >= esik)
    if onceki is None:
        return False
    degisim = round((yeni / onceki - 1) * 100, 6)  # kayan nokta: %10 düşüş -9.999999 çıkmasın
    if kural == "yuzde_dusus":
        return degisim <= -abs(esik)
    if kural == "yuzde_artis":
        return degisim >= abs(esik)
    raise ValueError(f"Bilinmeyen alarm kuralı: {kural}")


MIN_YORUM = 20


def urun_karsilastir(df: pd.DataFrame, idler: list[int]) -> dict:
    """2–4 ürünü yan yana koyar. Karşılaştırılabilirlik AÇIKÇA denetlenir: birim fiyat yalnız hepsinde aynı ölçü birimi (ml/g) varsa kıyaslanır,
    kategori farklıysa uyarılır, satış adedi/ciro/kâr uydurulmaz (katalogda yok). Kayıt sırası istenen sıradır; bulunamayan ürün atlanır ve bildirilir."""
    idler = list(dict.fromkeys(idler))
    if not 2 <= len(idler) <= 4:
        raise ValueError("Karşılaştırma için 2 ile 4 ürün seçin.")
    d = df[df["urun_id"].isin(idler)].drop_duplicates("urun_id", keep="last").set_index("urun_id")
    bulunan = [i for i in idler if i in d.index]
    eksik = [i for i in idler if i not in d.index]
    if len(bulunan) < 2:
        raise LookupError("Seçilen ürünlerin en az ikisi mevcut veri setinde yok.")

    def sayi(v):
        return None if v is None or (isinstance(v, float) and not np.isfinite(v)) else (float(v) if isinstance(v, (int, float, np.number)) else v)
    urunler = []
    for i in bulunan:
        r = d.loc[i]
        yorum = sayi(r.get("puan_sayisi"))
        urunler.append({
            "urun_id": int(i), "ad": r.get("ad"), "marka": r.get("marka"), "kategori": r.get("yaprak_kategori"), "bolge": r.get("bolge"),
            "fiyat": sayi(r.get("fiyat")), "liste_fiyati": sayi(r.get("liste_fiyati")), "indirim_orani": sayi(r.get("indirim_orani")),
            "birim": r.get("birim") if isinstance(r.get("birim"), str) else None, "birim_miktar": sayi(r.get("birim_miktar")),
            "paket_adedi": sayi(r.get("paket_adedi")), "birim_fiyat_100": sayi(r.get("birim_fiyat_100")),
            "puan": sayi(r.get("puan")), "puan_sayisi": yorum, "yorum_guveni": "düşük" if yorum is None or yorum < MIN_YORUM else "yeterli",
            "favori_sayisi": sayi(r.get("favori_sayisi")), "siparis_rozeti_alt_sinir": sayi(r.get("siparis_rozeti_min")),
            "icerikler": list(r.get("icerikler") or []), "kargo_bedava": r.get("kargo_bedava"), "resmi_satici": r.get("resmi_satici")})
    uyarilar = []
    birimler = {u["birim"] for u in urunler}
    birim_ok = len(birimler) == 1 and None not in birimler and all(u["birim_fiyat_100"] for u in urunler)
    if not birim_ok:
        uyarilar.append("Ürünlerin ölçü birimi (ml/g) aynı değil veya bilinmiyor; birim fiyat kıyaslanmadı. Farklı ölçüdeki ürünler eşdeğer kabul edilmez.")
    kategoriler = {u["kategori"] for u in urunler}
    ayni_kategori = len(kategoriler) == 1 and None not in kategoriler
    if not ayni_kategori:
        uyarilar.append("Ürünler farklı kategorilerde; fiyat ve puan kıyası doğrudan rakip anlamına gelmez.")
    if any(u["yorum_guveni"] == "düşük" for u in urunler):
        uyarilar.append(f"En az bir üründe değerlendirme sayısı {MIN_YORUM} altında veya bilinmiyor; puan güvenilir değil.")
    sonuc = {"urunler": urunler, "eksik_urunler": eksik, "ayni_kategori": ayni_kategori, "birim_fiyat_karsilastirilabilir": birim_ok, "uyarilar": uyarilar,
             "notlar": ["Satış adedi ve ciro katalog verisinde yoktur; gösterilmez ve tahmin edilmez.",
                        "Kâr potansiyeli için 'Fiyat ve kâr' sayfasında kendi maliyetinizle hesaplayın."]}
    if birim_ok:
        en_ucuz = min(urunler, key=lambda u: u["birim_fiyat_100"])
        sonuc["birim_fiyat"] = {"birim": urunler[0]["birim"], "en_ucuz_urun_id": en_ucuz["urun_id"],
                                "fark_yuzde": {u["urun_id"]: round((u["birim_fiyat_100"] / en_ucuz["birim_fiyat_100"] - 1) * 100, 1) for u in urunler}}
    ortak = set(urunler[0]["icerikler"]).intersection(*[set(u["icerikler"]) for u in urunler[1:]])
    sonuc["icerik"] = {"ortak": sorted(ortak), "ayirt_edici": {u["urun_id"]: sorted(set(u["icerikler"]) - ortak) for u in urunler}}
    return sonuc


def _sayi_veya_none(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return round(v, 2) if np.isfinite(v) else None


def _varyant_adi(oz) -> str | None:
    v = oz.get("Varyant") if isinstance(oz, dict) else None
    v = ", ".join(map(str, v)) if isinstance(v, (list, tuple)) else v
    return str(v) if v not in (None, "") else None


def kardes_varyantlar(df: pd.DataFrame, urun_id: int, limit: int = 30) -> list[dict]:
    """Aynı `grup_id` (ürün ailesi) altındaki diğer katalog satırları. Fiyatlar birleştirilmez; her varyant kendi değerleriyle listelenir."""
    if "grup_id" not in df:
        return []
    r = df[df["urun_id"] == urun_id].iloc[0]
    if pd.isna(r["grup_id"]):
        return []
    aile = df[(df["grup_id"] == r["grup_id"]) & (df["urun_id"] != urun_id)].drop_duplicates("urun_id").sort_values("urun_id").head(limit)
    return [{"urun_id": int(x["urun_id"]), "ad": x.get("ad"), "varyant": _varyant_adi(x.get("ozellikler")), "fiyat": _sayi_veya_none(x.get("fiyat")),
             "puan": _sayi_veya_none(x.get("puan")), "puan_sayisi": _sayi_veya_none(x.get("puan_sayisi"))} for _, x in aile.iterrows()]


def urun_detay(df: pd.DataFrame, gecmis: pd.DataFrame, urun_id: int, benzer_adet: int = 5) -> dict:
    """Tek ürünün analizi: kimlik, güncel değerler, fiyat geçmişi, kategori içi konum, 'aynı kategoride yakın fiyatlı' ürünler, eksik alanlar.
    Yakın fiyatlı ürünler EŞDEĞER sayılmaz (içerik/miktar farkı olabilir); yalnız aynı kategori + aynı birim ve ±%30 fiyat. Satış adedi üretilmez."""
    if df.empty or urun_id not in set(df["urun_id"]):
        raise LookupError("Ürün aktif gerçek veri setinde bulunamadı.")
    r = df[df["urun_id"] == urun_id].iloc[0]
    kat = df[df["yaprak_kategori"] == r["yaprak_kategori"]].drop_duplicates("urun_id")
    fiyat = _sayi_veya_none(r.get("fiyat"))
    konum = {"kategori_urun_sayisi": int(len(kat)), "kategori_marka_sayisi": int(kat["marka"].nunique())}
    if fiyat is not None and len(kat) >= 5:
        f = kat["fiyat"].astype(float)
        konum["fiyat_yuzdelik"] = round(float((f < fiyat).mean() * 100), 1)
        konum["kategori_medyan_fiyat"] = _sayi_veya_none(f.median())
        if "fiyat_bandi" in r.index:
            konum["fiyat_segmenti"] = None if pd.isna(r["fiyat_bandi"]) else str(r["fiyat_bandi"])
        if pd.notna(r.get("puan_sayisi")):
            konum["degerlendirme_sirasi"] = int((kat["puan_sayisi"].fillna(0).astype(float) > float(r["puan_sayisi"])).sum() + 1)
    else:
        konum["not"] = "Kategori içi konum için en az 5 ürün ve geçerli fiyat gerekir."
    benzer = []
    if fiyat:
        aday = kat[(kat["urun_id"] != urun_id) & kat["fiyat"].notna()].copy()
        if "birim" in aday and pd.notna(r.get("birim")):
            aday = aday[aday["birim"] == r["birim"]]
        aday = aday[(aday["fiyat"] >= fiyat * 0.7) & (aday["fiyat"] <= fiyat * 1.3)]
        aday["_u"] = (aday["fiyat"] - fiyat).abs()
        for _, x in aday.sort_values(["_u", "urun_id"]).head(benzer_adet).iterrows():
            benzer.append({"urun_id": int(x["urun_id"]), "ad": x["ad"], "marka": x["marka"], "fiyat": _sayi_veya_none(x["fiyat"]), "puan": _sayi_veya_none(x.get("puan"))})
    g = gecmis[gecmis["urun_id"] == urun_id].sort_values("zaman") if not gecmis.empty else gecmis
    seri = [] if g.empty else [{"zaman": z.isoformat(), "fiyat": _sayi_veya_none(f), "liste_fiyati": _sayi_veya_none(lf), "puan_sayisi": _sayi_veya_none(ps)}
                              for z, f, lf, ps in zip(g["zaman"], g["fiyat"], g["liste_fiyati"], g["puan_sayisi"])]
    url = r.get("url") if isinstance(r.get("url"), str) and r["url"].startswith("https://www.trendyol.com/") else None
    inci = r.get("inci_beyan") if "inci_beyan" in r.index else None
    alanlar = {"puan": r.get("puan"), "degerlendirme": r.get("puan_sayisi"), "liste_fiyati": r.get("liste_fiyati"), "birim_fiyat": r.get("birim_fiyat_100"),
               "url": url, "doğrulanmış_içerik (INCI)": inci if isinstance(inci, list) and inci else None}
    eksik = [a for a, v in alanlar.items() if v is None or (not isinstance(v, (list, str)) and pd.isna(v))]
    return {"urun": {"urun_id": int(urun_id), "ad": r.get("ad"), "marka": r.get("marka"), "kategori": r.get("yaprak_kategori"), "url": url, "fiyat": fiyat,
                     "liste_fiyati": _sayi_veya_none(r.get("liste_fiyati")), "puan": _sayi_veya_none(r.get("puan")), "puan_sayisi": _sayi_veya_none(r.get("puan_sayisi")),
                     "birim": None if pd.isna(r.get("birim")) else r.get("birim"), "birim_fiyat_100": _sayi_veya_none(r.get("birim_fiyat_100")),
                     "kampanyalar": list(r.get("kampanyalar") or []) if isinstance(r.get("kampanyalar"), (list, tuple)) else [],
                     "dogrulanmis_inci": inci if isinstance(inci, list) and inci else None,
                     "ozellikler": {str(k): v for k, v in (r.get("ozellikler") or {}).items() if not str(k).startswith("__")} if isinstance(r.get("ozellikler"), dict) else {}},
            "fiyat_ozeti": fiyat_ozeti(g), "varyant": _varyant_adi(r.get("ozellikler")), "kardes_varyantlar": kardes_varyantlar(df, urun_id), "konum": konum, "yakin_fiyatli_urunler": benzer, "fiyat_gecmisi": seri, "gozlem_sayisi": len(seri), "gecmis_yeterli": len(seri) >= 2,
            "eksik_alanlar": eksik, "uyari": "Satış adedi ve ciro gözlenmez; yakın fiyatlı ürünler eşdeğer kabul edilmez.",
            "veri_modeli_eksikleri": ["ürün görseli", "ürün açıklaması"]}


def fiyat_ozeti(g: pd.DataFrame, simdi=None) -> dict:
    """Gözlenen fiyat serisinden en düşük/en yüksek ve 1/7/30 gün değişimi. Geçmiş UYDURULMAZ: bir pencere için en az o kadar eski
    bir gözlem yoksa değişim `None` olur. Değişim, son gözlemden ≥N gün önceki en yeni gözleme göre hesaplanır."""
    g = g.dropna(subset=["fiyat"]).sort_values("zaman") if not g.empty else g
    if g.empty:
        return {"gozlem": 0, "en_dusuk": None, "en_yuksek": None, "degisim": {}}
    son = g.iloc[-1]
    f = g["fiyat"].astype(float)
    degisim = {}
    for ad, gun in (("gunluk", 1), ("haftalik", 7), ("aylik", 30)):
        eski = g[g["zaman"] <= son["zaman"] - pd.Timedelta(days=gun)]
        if eski.empty or float(eski.iloc[-1]["fiyat"]) <= 0:
            degisim[ad] = None
        else:
            o = float(eski.iloc[-1]["fiyat"])
            degisim[ad] = {"onceki_fiyat": round(o, 2), "tl": round(float(son["fiyat"]) - o, 2), "yuzde": round((float(son["fiyat"]) / o - 1) * 100, 1),
                           "onceki_zaman": eski.iloc[-1]["zaman"].isoformat()}
    return {"gozlem": int(len(g)), "en_dusuk": round(float(f.min()), 2), "en_yuksek": round(float(f.max()), 2),
            "en_dusuk_zaman": g.loc[f.idxmin(), "zaman"].isoformat(), "en_yuksek_zaman": g.loc[f.idxmax(), "zaman"].isoformat(), "degisim": degisim}


def _kelimeler(metin: str | None) -> set[str]:
    import re
    if not isinstance(metin, str):
        return set()
    durak = {"ml", "gr", "g", "ve", "ile", "icin", "için", "set", "adet", "yeni", "cilt", "bakim", "bakım", "kremi", "krem"}
    return {w for w in re.findall(r"[a-zçğıöşü0-9]+", metin.replace("İ", "i").lower()) if len(w) >= 3 and w not in durak}


def _ozellik_seti(oz) -> set[str]:
    if not isinstance(oz, dict):
        return set()
    cikti = set()
    for k, v in oz.items():
        if str(k).startswith("__"):
            continue
        vals = v if isinstance(v, (list, tuple, set)) else [v]
        for x in vals:
            if x:
                cikti.add(f"{str(k).lower()}:{str(x).lower()}")
    return cikti


def benzer_urunler(df: pd.DataFrame, urun_id: int, limit: int = 6, min_skor: float = 25.0) -> dict:
    """Çok faktörlü, açıklanabilir ürün benzerliği (0–100): kategori (30), içerik/INCI (30), özellik+ad (20), fiyat yakınlığı (20).
    Eşdeğer ürün iddiası yapmaz; her önerinin dayanağını açıkça listeler."""
    from . import formulation
    d = df.drop_duplicates("urun_id", keep="last")
    if d.empty or urun_id not in set(d["urun_id"]):
        raise LookupError("Ürün aktif veri setinde bulunamadı.")
    hedef = d[d["urun_id"] == urun_id].iloc[0]
    h_kat, h_bolge = hedef.get("yaprak_kategori"), hedef.get("bolge")
    h_fiyat = _sayi_veya_none(hedef.get("fiyat"))
    h_bf = _sayi_veya_none(hedef.get("birim_fiyat_100"))
    h_birim = hedef.get("birim") if isinstance(hedef.get("birim"), str) else None
    h_ic = set(hedef.get("icerikler") or []) if isinstance(hedef.get("icerikler"), (list, tuple, set)) else set()
    h_inci = hedef.get("inci_beyan") if "inci_beyan" in hedef.index and isinstance(hedef.get("inci_beyan"), list) else None
    h_oz = _ozellik_seti(hedef.get("ozellikler")) | _kelimeler(hedef.get("ad"))

    adaylar = d[d["urun_id"] != urun_id]
    if pd.notna(h_bolge):
        ayni_bolge = adaylar[(adaylar["yaprak_kategori"] == h_kat) | (adaylar["bolge"] == h_bolge)]
        if len(ayni_bolge) >= limit:
            adaylar = ayni_bolge

    sonuc = []
    for _, r in adaylar.iterrows():
        nedenler = []
        ayni_kat = bool(pd.notna(h_kat) and r.get("yaprak_kategori") == h_kat)
        if ayni_kat:
            s_kat = 30.0
            nedenler.append("aynı alt kategori")
        elif pd.notna(h_bolge) and r.get("bolge") == h_bolge:
            s_kat = 12.0
            nedenler.append("aynı bakım bölgesi")
        else:
            s_kat = 0.0

        r_ic = set(r.get("icerikler") or []) if isinstance(r.get("icerikler"), (list, tuple, set)) else set()
        r_inci = r.get("inci_beyan") if "inci_beyan" in r.index and isinstance(r.get("inci_beyan"), list) else None
        ortak_ic = sorted(h_ic & r_ic)
        if h_inci and r_inci:
            oran_ic = formulation.benzerlik(h_inci, r_inci)
            s_ic = 30.0 * oran_ic
            if oran_ic >= 0.2:
                nedenler.append(f"INCI uyumu %{round(oran_ic * 100)}")
        elif h_ic and r_ic:
            oran_ic = len(h_ic & r_ic) / len(h_ic | r_ic)
            s_ic = 30.0 * oran_ic
            if ortak_ic:
                nedenler.append(f"ortak içerik: {', '.join(ortak_ic[:3])}")
        else:
            s_ic = 0.0

        r_oz = _ozellik_seti(r.get("ozellikler")) | _kelimeler(r.get("ad"))
        s_oz = 20.0 * (len(h_oz & r_oz) / len(h_oz | r_oz)) if (h_oz and r_oz) else 0.0
        if s_oz >= 6.0:
            nedenler.append("benzer özellik/ürün tipi")

        r_fiyat = _sayi_veya_none(r.get("fiyat"))
        r_bf = _sayi_veya_none(r.get("birim_fiyat_100"))
        r_birim = r.get("birim") if isinstance(r.get("birim"), str) else None
        fark_yuzde = round((r_fiyat / h_fiyat - 1) * 100, 1) if (h_fiyat and r_fiyat) else None
        if h_birim and r_birim == h_birim and h_bf and r_bf:
            s_fiyat = 20.0 * max(0.0, 1.0 - abs(h_bf - r_bf) / max(h_bf, r_bf))
        elif h_fiyat and r_fiyat:
            s_fiyat = 20.0 * max(0.0, 1.0 - abs(h_fiyat - r_fiyat) / max(h_fiyat, r_fiyat))
        else:
            s_fiyat = 0.0
        if s_fiyat >= 14.0:
            nedenler.append("yakın fiyat segmenti")

        skor = round(s_kat + s_ic + s_oz + s_fiyat, 1)
        if skor >= min_skor:
            sonuc.append({
                "urun_id": int(r["urun_id"]), "ad": r.get("ad"), "marka": r.get("marka"),
                "kategori": r.get("yaprak_kategori"), "fiyat": r_fiyat,
                "puan": _sayi_veya_none(r.get("puan")), "puan_sayisi": _sayi_veya_none(r.get("puan_sayisi")),
                "benzerlik_skoru": skor, "ayni_kategori": ayni_kat, "fiyat_farki_yuzde": fark_yuzde,
                "ortak_icerikler": ortak_ic, "nedenler": nedenler,
            })
    sonuc.sort(key=lambda x: (-x["benzerlik_skoru"], x["urun_id"]))
    return {
        "urun_id": int(urun_id),
        "benzerler": sonuc[:limit],
        "yontem": "Çok faktörlü açıklanabilir benzerlik (kategori %30, içerik/INCI %30, özellik+ad %20, fiyat yakınlığı %20).",
        "uyari": "Benzerlik skoru gözlenen özellik yakınlığına dayanır; birebir eşdeğer ürün veya aynı formülasyon garantisi değildir.",
    }
