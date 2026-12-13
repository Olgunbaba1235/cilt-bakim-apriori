"""Finansal mutabakat: sipariş + girilen maliyet/komisyon/kargo ↔ pazaryeri hakediş (settlement) satırları.

SAF hesap, veritabanı yok. Gerçek Trendyol finans verisiyle henüz çalıştırılmadı; bu modül yalnız yüklenen hakediş satırlarıyla çalışır ve
hakediş verisi yoksa "mutabakat yapılmadı" der. Eksik parametre (komisyon/kargo) SIFIR sayılmaz: beklenen tutar hesaplanamaz ve işaretlenir.

Varsayımlar (doğrulanmadı, pilotta Trendyol finans raporuyla karşılaştırılmalı):
- Komisyon tabanı seçilebilir; varsayılan KDV HARİÇ (kâr modeliyle tutarlı; üçüncü taraf kaynakların çoğunluğu böyle yazıyor, Trendyol resmî belgesiyle doğrulanmadı). Nakit hakedişte komisyon üzerine KDV de kesilebilir: `komisyona_kdv_ekle=True`; oran × taban; kargo ürün başına birim tutar × adet.
- Hakediş satırı türleri: `hakedis` (satış geliri, +), diğerleri kesintidir (`komisyon`, `kargo`, `kampanya`, `reklam`, `iade`); tutarın işareti önemsenmez, tür belirler.
- Teslim edilmiş sipariş için beklenen net = brüt − komisyon − kargo; kampanya kesintisi beklenmez (gerçekleşen kampanya ayrı raporlanır).
"""
from __future__ import annotations

import pandas as pd

KESINTI = ("komisyon", "kargo", "kampanya", "reklam", "iade")
TURLER = ("hakedis",) + KESINTI
IPTAL = {"cancelled", "unsupplied", "undelivered", "unpacked"}
TOLERANS = 0.5  # TL, sipariş başına yuvarlama toleransı


def _f(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def _hazirla_hakedis(hakedis: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    h = hakedis.copy()
    h["tur"] = h["tur"].astype(str).str.lower().str.strip()
    h["tutar"] = pd.to_numeric(h["tutar"], errors="coerce").abs()
    gecerli = h["tur"].isin(TURLER) & h["tutar"].notna()
    h = h[gecerli].copy()
    h["siparis_no"] = h["siparis_no"].astype(str)
    g = h.pivot_table(index="siparis_no", columns="tur", values="tutar", aggfunc="sum", fill_value=0.0)
    for tur in TURLER:
        if tur not in g:
            g[tur] = 0.0
    g["net"] = g["hakedis"] - g[list(KESINTI)].sum(axis=1)
    return g.add_prefix("g_").reset_index(), int((~gecerli).sum())


def mutabakat(satirlar: pd.DataFrame, maliyetler: pd.DataFrame | None, hakedis: pd.DataFrame | None,
              reklam_girilen: float | None = None, tolerans: float = TOLERANS, komisyon_tabani: str = "kdv_haric", varsayilan_kdv: float = 0.20, komisyona_kdv_ekle: bool = False) -> dict:
    """satirlar: siparis_no, barkod, adet, satir_tutari, durum. maliyetler: barkod, komisyon (oran 0-1), kargo (TL/adet).
    hakedis: siparis_no, tur, tutar. reklam_girilen: aynı dönem için kullanıcının girdiği reklam harcaması toplamı (TL).
    komisyon_tabani: "kdv_dahil" (varsayılan) veya "kdv_haric". NOT: kâr hesabı (`profit.birim_ekonomi`) komisyonu KDV HARİÇ cirodan alır; hangisinin doğru olduğu
    gerçek hakediş satırlarıyla pilotta belirlenmelidir (sistematik ≈ KDV oranı kadar komisyon farkı, yanlış tabanın işaretidir)."""
    if komisyon_tabani not in {"kdv_dahil", "kdv_haric"}:
        raise ValueError("komisyon_tabani kdv_dahil veya kdv_haric olmalı.")
    if hakedis is None or hakedis.empty:
        return {"yapildi": False, "mesaj": "Hakediş (settlement) verisi yüklenmedi; mutabakat yapılmadı. Beklenen/gerçekleşen karşılaştırması için dosya yükleyin."}
    if satirlar is None or satirlar.empty:
        return {"yapildi": False, "mesaj": "Sipariş verisi yok; hakediş satırları eşleştirilemez."}
    gercek, gecersiz = _hazirla_hakedis(hakedis)
    s = satirlar.copy()
    s["siparis_no"] = s["siparis_no"].astype(str)
    s["durum_k"] = s["durum"].fillna("").str.lower()
    s = s[~s["durum_k"].isin(IPTAL)]
    m = {}
    if maliyetler is not None and not maliyetler.empty:
        m = {str(r["barkod"]): r for r in maliyetler.to_dict("records") if r.get("barkod")}
    s["brut"] = pd.to_numeric(s["satir_tutari"], errors="coerce")
    def kdv_orani(b):
        v = _f((m.get(str(b)) or {}).get("kdv"))
        return varsayilan_kdv if v is None else v      # %0 KDV geçerlidir; yalnız boşsa varsayılan
    kdv = s["barkod"].map(kdv_orani)
    taban = s["brut"] if komisyon_tabani == "kdv_dahil" else s["brut"] / (1 + kdv)
    s["kom"] = taban * s["barkod"].map(lambda b: _f((m.get(str(b)) or {}).get("komisyon"))) * ((1 + kdv) if komisyona_kdv_ekle else 1.0)
    s["kargo"] = pd.to_numeric(s["adet"], errors="coerce") * s["barkod"].map(lambda b: _f((m.get(str(b)) or {}).get("kargo")))
    s["iade"] = s["durum_k"] == "returned"
    siparis = s.groupby("siparis_no").agg(brut=("brut", "sum"), brut_eksik=("brut", lambda x: bool(x.isna().any())),
                                          kom=("kom", "sum"), kom_eksik=("kom", lambda x: bool(x.isna().any())),
                                          kargo=("kargo", "sum"), kargo_eksik=("kargo", lambda x: bool(x.isna().any())),
                                          iade=("iade", "any"), barkodlar=("barkod", lambda x: sorted(set(map(str, x))))).reset_index()
    ek = siparis.merge(gercek, on="siparis_no", how="outer", indicator=True)
    cikti, eksik_barkod, toplam_fark = [], set(), 0.0
    for r in ek.to_dict("records"):
        no, kar = r["siparis_no"], r["_merge"]
        g = {t: round(float(r[f"g_{t}"]), 2) for t in TURLER} if kar != "left_only" else None
        if kar == "right_only":
            cikti.append({"siparis_no": no, "durum": "siparis_yok", "gerceklesen": g, "gerceklesen_net": round(float(r["g_net"]), 2),
                          "aciklama": "Hakedişte var, yüklenen siparişlerde yok (dönem veya dosya uyuşmuyor olabilir)."})
            continue
        if kar == "left_only":
            cikti.append({"siparis_no": no, "durum": "iade_hakedis_yok" if r["iade"] else "hakedis_yok",
                          "aciklama": "İade siparişinin hakediş kaydı yok." if r["iade"] else "Siparişin hakediş satırı yok (henüz yatmamış veya eksik)."})
            continue
        kayit = {"siparis_no": no, "beklenen_brut": None if r["brut_eksik"] else round(float(r["brut"]), 2), "gerceklesen": g, "gerceklesen_net": round(float(r["g_net"]), 2)}
        if r["iade"]:
            ok = g["iade"] > 0
            kayit.update(durum="uyumlu" if ok else "iade_eslesmedi", aciklama="İade; hakedişte iade kesintisi var." if ok else "İade siparişinde hakedişte iade kesintisi yok.")
        else:
            eksik = [n for n, k in (("tutar", r["brut_eksik"]), ("komisyon", r["kom_eksik"]), ("kargo", r["kargo_eksik"])) if k]
            if eksik:
                eksik_barkod.update(r["barkodlar"])
                kayit.update(durum="beklenen_hesaplanamadi", aciklama="Beklenen tutar hesaplanamadı: " + ", ".join(eksik) + " girilmemiş (sıfır sayılmadı).")
            else:
                bekl = float(r["brut"]) - float(r["kom"]) - float(r["kargo"])
                fark = float(r["g_net"]) - bekl
                kayit.update(beklenen_komisyon=round(float(r["kom"]), 2), beklenen_kargo=round(float(r["kargo"]), 2), beklenen_net=round(bekl, 2), fark=round(fark, 2),
                             fark_komisyon=round(g["komisyon"] - float(r["kom"]), 2), fark_kargo=round(g["kargo"] - float(r["kargo"]), 2),
                             durum="uyumlu" if abs(fark) <= tolerans else "fark")
                kayit["aciklama"] = "Beklenen ve gerçekleşen net tutar uyumlu." if kayit["durum"] == "uyumlu" else (
                    f"Gerçekleşen net {fark:+,.2f} TL farklı (komisyon farkı {kayit['fark_komisyon']:+,.2f}, kargo farkı {kayit['fark_kargo']:+,.2f}; kalan: kampanya/reklam kesintisi veya fiyat).")
                toplam_fark += fark
        cikti.append(kayit)
    sayim = pd.Series([c["durum"] for c in cikti]).value_counts().to_dict()
    toplam = {t: round(float(gercek[f"g_{t}"].sum()), 2) for t in TURLER}
    reklam = None
    if reklam_girilen is not None:
        reklam = {"girilen": round(float(reklam_girilen), 2), "hakedis": toplam["reklam"], "fark": round(toplam["reklam"] - float(reklam_girilen), 2)}
    return {"yapildi": True, "durumlar": sayim, "toplam_fark_hesaplanabilen": round(toplam_fark, 2), "hakedis_toplam": toplam, "reklam": reklam,
            "maliyeti_eksik_barkod": sorted(eksik_barkod), "gecersiz_hakedis_satiri": gecersiz, "tolerans_tl": tolerans,
            "komisyon_tabani": komisyon_tabani, "komisyona_kdv_ekle": komisyona_kdv_ekle,
            "varsayimlar": f"Komisyon {'KDV dahil' if komisyon_tabani == 'kdv_dahil' else 'KDV hariç'} tutar üzerinden, kargo adet başına; kampanya kesintisi beklenmez. Gerçek Trendyol finans raporuyla doğrulanmadı.",
            "satirlar": sorted(cikti, key=lambda c: (c["durum"] == "uyumlu", -abs(c.get("fark") or 0)))}
