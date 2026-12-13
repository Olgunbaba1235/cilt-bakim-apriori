"""SKU bazlı kârlılık, stok ve haftalık ticari aksiyon motoru (DermaAI 3.0).

Girdi yalnız satıcının kendi sipariş satırları ve kendi girdiği maliyet/stok tablosudur. Maliyeti olmayan SKU için
kâr UYDURULMAZ: "maliyeti eksik" olarak listelenir. Komisyon, kargo ve KDV SKU'da yoksa kullanıcının verdiği
varsayılanlar kullanılır ve çıktıda `varsayilanlar` olarak gösterilir.

Dönem: `bitis` tarihinden geriye `pencere` gün (güncel) ve ondan önceki aynı uzunlukta dönem (önceki).
Sipariş durumları: iptal/tedarik edilemedi/teslim edilemedi/bölünmüş paket satırları hariç; `returned` iade sayılır.
Satır tutarı KDV dahil ve kampanya indirimi sonrası kabul edilir; `indirim` yalnız bilgi amaçlı gösterilir
(kâra ikinci kez düşülmez).
"""
from __future__ import annotations

import math
from itertools import combinations

import pandas as pd
from dataclasses import replace

from . import ad_budget, ad_calibration, demand, profit

DISLANAN = {"cancelled", "unsupplied", "undelivered", "unpacked"}
IADE = {"returned"}
VARSAYILAN = {"komisyon": 0.15, "kargo": 0.0, "kdv": 0.20, "reklam": 0.0}
ESIKLER = {"dusus_puan": 5.0, "buyume_orani": 1.3, "min_adet": 5, "stok_kritik_gun": 7, "stok_uyari_gun": 14,
           "atil_stok_gun": 120, "min_reklam_tl": 100.0, "piyasa_fark_yuzde": 8.0, "hedef_marj": 0.25, "taban_marj": 0.10}


def _sayi(x, varsayilan=None):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return varsayilan
    return v if math.isfinite(v) else varsayilan


HARCAMA_TURLERI = ("reklam", "kampanya")


def harcama_ayir(harcamalar: pd.DataFrame | None, bas: pd.Timestamp, bit: pd.Timestamp) -> dict[str, dict[str, float]]:
    """Harcama satırlarını (barkod, tur, bas, bit, harcama) pencereyle kesişen GÜN oranında paylaştırır.

    Varsayım: harcama kendi aralığında düzgün dağılır. Aralığı pencereyle hiç kesişmeyen satır sayılmaz."""
    sonuc: dict[str, dict[str, float]] = {}
    if harcamalar is None or harcamalar.empty:
        return sonuc
    for r in harcamalar.to_dict("records"):
        tur, tutar = r.get("tur"), _sayi(r.get("harcama"))
        if tur not in HARCAMA_TURLERI or tutar is None or tutar < 0:
            continue
        b, e = pd.Timestamp(r["bas"]), pd.Timestamp(r["bit"])
        b = b.tz_localize("UTC") if b.tzinfo is None else b.tz_convert("UTC")
        e = (e.tz_localize("UTC") if e.tzinfo is None else e.tz_convert("UTC")) + pd.Timedelta(days=1)   # bitiş günü dahil
        gun = max((e - b).total_seconds(), 1.0)
        kesisim = (min(e, bit) - max(b, bas)).total_seconds()
        if kesisim <= 0:
            continue
        d = sonuc.setdefault(str(r["barkod"]), {"reklam": 0.0, "kampanya": 0.0})
        d[tur] += tutar * min(kesisim / gun, 1.0)
    return sonuc


def _harcamali(adet, iade, ciro, c, varsayilan, sp):
    """Dönem katkısı. `sp` (reklam/kampanya TL) varsa GERÇEK harcama düşülür ve varsayılan reklam oranı kullanılmaz."""
    sonuc = _ekonomi(adet, iade, ciro, c, varsayilan, 0.0 if sp else None)
    if sonuc is None or not sp:
        return (*sonuc, None) if sonuc else None
    v, e, kar_on, marj_on = sonuc
    rek, kam = sp["reklam"], sp["kampanya"]
    net_gelir = ciro / (1 + v.kdv) * (1 - v.iade)
    kar = kar_on - rek - kam
    ayrinti = {"reklam": round(rek, 2), "kampanya": round(kam, 2), "katki_on": round(kar_on, 2), "net_gelir_kdv_haric": round(net_gelir, 2),
               "roas": round(net_gelir / rek, 2) if rek > 0 else None,
               "on_marj": kar_on / net_gelir if net_gelir > 0 else None}
    ayrinti["basabas_roas"] = round(1 / ayrinti["on_marj"], 2) if ayrinti["on_marj"] and ayrinti["on_marj"] > 0 else None
    return v, e, kar, round(kar / net_gelir * 100, 1) if net_gelir > 0 else None, ayrinti


def hazirla(satirlar: pd.DataFrame, bitis: pd.Timestamp, pencere: int):
    """Sipariş satırlarını (güncel, önceki) dönemlerine böler; iptalleri atar."""
    d = satirlar.copy()
    d["durum"] = d["durum"].fillna("").str.lower()
    d = d[~d["durum"].isin(DISLANAN)].dropna(subset=["barkod", "siparis_tarihi"])
    d["siparis_tarihi"] = pd.to_datetime(d["siparis_tarihi"], utc=True)
    for k in ("adet", "satir_tutari", "indirim"):
        d[k] = pd.to_numeric(d.get(k), errors="coerce")
    d = d[(d["adet"] > 0) & (d["satir_tutari"] >= 0)]
    d["iade"] = d["durum"].isin(IADE)
    bas = bitis - pd.Timedelta(days=pencere)
    once = bas - pd.Timedelta(days=pencere)
    return d[(d["siparis_tarihi"] > bas) & (d["siparis_tarihi"] <= bitis)], d[(d["siparis_tarihi"] > once) & (d["siparis_tarihi"] <= bas)]


def _haftalik_seriler(satirlar: pd.DataFrame, bitis: pd.Timestamp) -> dict[str, list[float]]:
    """SKU → son (en çok 12) tam haftanın NET adedi, en eski hafta önce. Tek vektörel geçiş (binlerce SKU için hızlı).

    Hafta k (0 = en yeni) bitişten geriye 7k..7k+6 gün öncesini kapsar; SKU'nun ilk siparişinden önceki tam olmayan hafta sayılmaz.
    `demand.haftalik_seri` ile aynı sonucu verir (testle doğrulanır)."""
    d = satirlar[["barkod", "durum", "adet", "siparis_tarihi"]].copy()
    d["durum"] = d["durum"].fillna("").str.lower()
    d = d[~d["durum"].isin(DISLANAN)].dropna(subset=["barkod", "siparis_tarihi"])
    gun = demand.yerel_gun(d["siparis_tarihi"])
    d["ofset"] = (demand.yerel_gun(bitis) - gun).dt.days
    d = d[(d["ofset"] >= 0) & (d["ofset"] < 7 * demand.MAKS_HAFTA)]
    d["net"] = d["adet"].where(~d["durum"].isin(IADE), 0).astype(float)
    d["hafta"] = d["ofset"] // 7
    sayim = d.groupby(["barkod", "hafta"])["net"].sum().unstack(fill_value=0.0).reindex(columns=range(demand.MAKS_HAFTA), fill_value=0.0)
    en_eski = d.groupby("barkod")["ofset"].max()
    sonuc = {}
    for barkod, satir in zip(sayim.index, sayim.to_numpy()):
        n = min(int(en_eski[barkod] + 1) // 7, demand.MAKS_HAFTA)
        sonuc[str(barkod)] = [float(x) for x in satir[:n][::-1]]
    return sonuc


def _sku_donem(d: pd.DataFrame) -> pd.DataFrame:
    if d.empty:
        return pd.DataFrame(columns=["barkod", "adet", "iade_adet", "ciro", "indirim"]).set_index("barkod")
    g = d.assign(iade_adet=d["adet"].where(d["iade"], 0), indirim=d["indirim"].fillna(0)).groupby("barkod").agg(
        adet=("adet", "sum"), iade_adet=("iade_adet", "sum"), ciro=("satir_tutari", "sum"), indirim=("indirim", "sum"),
        urun_adi=("urun_adi", "last"))
    return g


def _ekonomi(adet: float, iade_adet: float, ciro: float, c: dict, varsayilan: dict, reklam: float | None = None):
    """Dönem katkı kârı. Fiyat = sipariş edilen ortalama birim KDV dahil fiyat (iade dahil)."""
    if adet <= 0 or ciro <= 0:
        return None
    v = profit.Varsayim(
        maliyet=c["maliyet"], komisyon=_sayi(c.get("komisyon"), varsayilan["komisyon"]),
        kargo=_sayi(c.get("kargo"), varsayilan["kargo"]), kdv=_sayi(c.get("kdv"), varsayilan["kdv"]),
        reklam=reklam if reklam is not None else varsayilan["reklam"], iade=min(iade_adet / adet, 0.9))
    e = profit.birim_ekonomi(ciro / adet, v)
    return v, e, e["net_kar"] * adet, e["net_marj_yuzde"]


def hesapla(satirlar: pd.DataFrame, maliyetler: pd.DataFrame, bitis: pd.Timestamp | None = None, pencere: int = 28,
            varsayilan: dict | None = None, esikler: dict | None = None, harcamalar: pd.DataFrame | None = None,
            piyasa: dict | None = None, piyasa_uyari: dict | None = None, butce: float | None = None) -> dict:
    """Haftalık aksiyon raporu. `maliyetler`: barkod, maliyet, [komisyon, kargo, kdv, stok]."""
    varsayilan = {**VARSAYILAN, **(varsayilan or {})}
    es = {**ESIKLER, **(esikler or {})}
    if satirlar is None or satirlar.empty:
        return {"yeterli": False, "mesaj": "Gerçek satış verisi yok. Yetkili satıcı hesabını bağlayıp senkron yapın; veri uydurulmaz.", "aksiyonlar": []}
    bitis = pd.Timestamp(bitis) if bitis is not None else pd.to_datetime(satirlar["siparis_tarihi"], utc=True).max()
    bitis = bitis.tz_localize("UTC") if bitis.tzinfo is None else bitis.tz_convert("UTC")
    guncel, onceki = hazirla(satirlar, bitis, pencere)
    if guncel.empty:
        return {"yeterli": False, "mesaj": f"Son {pencere} günde sipariş yok.", "aksiyonlar": []}
    cur, prev = _sku_donem(guncel), _sku_donem(onceki)
    bas_ts = bitis - pd.Timedelta(days=pencere)
    seriler = _haftalik_seriler(satirlar, bitis)
    harcama_cur = harcama_ayir(harcamalar, bas_ts, bitis)
    harcama_prev = harcama_ayir(harcamalar, bas_ts - pd.Timedelta(days=pencere), bas_ts)
    maliyet = {}
    if maliyetler is not None and not maliyetler.empty:
        for r in maliyetler.to_dict("records"):
            m = _sayi(r.get("maliyet"))
            if r.get("barkod") and m and m > 0:
                maliyet[str(r["barkod"])] = {**r, "maliyet": m}
    satirlar_cikti, eksik, aksiyonlar = [], [], []
    bilgi: dict[str, dict] = {}
    for barkod, r in cur.iterrows():
        adet, iade, ciro = float(r["adet"]), float(r["iade_adet"]), float(r["ciro"])
        net_adet = adet - iade
        kayit = {"barkod": barkod, "urun_adi": r["urun_adi"], "adet": int(adet), "iade_adet": int(iade),
                 "iade_orani_yuzde": round(iade / adet * 100, 1), "net_adet": int(net_adet), "ciro": round(ciro, 2),
                 "kampanya_indirimi": round(float(r["indirim"]), 2), "net_ciro": round(ciro * (net_adet / adet), 2)}
        c = maliyet.get(barkod)
        if c is None:
            eksik.append({"barkod": barkod, "urun_adi": r["urun_adi"], "ciro": kayit["ciro"], "adet": kayit["adet"]})
            satirlar_cikti.append({**kayit, "maliyet_var": False})
            continue
        sp = harcama_cur.get(barkod)
        sonuc = _harcamali(adet, iade, ciro, c, varsayilan, sp)
        if sonuc is None:      # sıfır tutarlı satırlar (hediye/numune): kâr hesaplanmaz, "maliyet yok" gibi gösterilmez
            satirlar_cikti.append({**kayit, "maliyet_var": False, "not": "Tutarı sıfır; kâr hesaplanmadı."})
            continue
        v, e, kar, marj, reklam_ayr = sonuc
        bilgi[barkod] = {"adet": int(adet), "varsayimlar": [ad for ad in ("komisyon", "kargo", "kdv") if _sayi(c.get(ad)) is None],
                         "reklam_verisi": reklam_ayr is not None}
        if reklam_ayr is None:
            bilgi[barkod]["varsayimlar"].append("reklam")          # SKU için reklam harcaması girilmemiş: varsayılan oran (genelde 0) kullanıldı
        kayit.update(maliyet_var=True, birim_maliyet=c["maliyet"], katki_kari=round(kar, 2), katki_marji_yuzde=marj,
                     birim_net_kar=e["net_kar"], reklam_verisi=reklam_ayr is not None)
        if reklam_ayr:
            kayit.update(reklam_harcama=reklam_ayr["reklam"], kampanya_maliyeti=reklam_ayr["kampanya"], roas=reklam_ayr["roas"],
                         basabas_roas=reklam_ayr["basabas_roas"], reklam_oncesi_katki=reklam_ayr["katki_on"],
                         net_gelir=reklam_ayr["net_gelir_kdv_haric"], reklam_oncesi_marj=reklam_ayr["on_marj"],
                         birim_net_gelir=reklam_ayr["net_gelir_kdv_haric"] / net_adet if net_adet > 0 else None)
        if barkod in prev.index:
            p = prev.loc[barkod]
            ps = _harcamali(float(p["adet"]), float(p["iade_adet"]), float(p["ciro"]), c, varsayilan, harcama_prev.get(barkod))
            if ps:
                kayit.update(onceki_marj_yuzde=ps[3], onceki_adet=int(p["adet"]))
                kayit["marj_degisimi_puan"] = round(marj - ps[3], 1) if marj is not None and ps[3] is not None else None
        satirlar_cikti.append(kayit)
        if reklam_ayr:    # fiyat önerisi gerçek reklam+kampanya yükünü ciro oranı olarak taşır
            v = replace(v, reklam=min((reklam_ayr["reklam"] + reklam_ayr["kampanya"]) / max(ciro / (1 + v.kdv), 1e-9), 0.8))
        taban = profit.fiyat_hedef_marj(v, es["taban_marj"])
        hedef = profit.fiyat_hedef_marj(v, es["hedef_marj"])
        haftalik = 7 / pencere
        guncel_fiyat = ciro / adet
        kayit["onerilen_fiyat"] = hedef if kar < 0 or (marj is not None and marj < es["taban_marj"] * 100) else None
        if kar < 0 and adet >= es["min_adet"]:
            artis = (taban / guncel_fiyat - 1) * 100 if taban else None
            aksiyonlar.append({
                "tur": "zarar", "oncelik": "kritik", "barkod": barkod, "urun_adi": r["urun_adi"],
                "haftalik_etki_tl": round(-kar * haftalik, 2),
                "baslik": f"Zarar ediyor: {r['urun_adi']}",
                "detay": f"{pencere} günde {abs(kar):,.0f} TL zarar (marj %{marj}). " + (
                    f"Taban marj için fiyat ≈ {taban:,.2f} TL (%{artis:+.0f}). Talep düşebilir; önce reklam/kargo/komisyon kalemlerini inceleyin."
                    if taban and artis is not None else "Bu maliyet yapısıyla taban marj sağlanamıyor; ürünü satıştan çekmeyi değerlendirin."),
                "onerilen_fiyat": taban})
        elif marj is not None and marj < es["taban_marj"] * 100 and adet >= es["min_adet"]:
            aksiyonlar.append({
                "tur": "dusuk_marj", "oncelik": "yuksek", "barkod": barkod, "urun_adi": r["urun_adi"],
                "haftalik_etki_tl": round(max((es["taban_marj"] * 100 - marj) / 100 * ciro / (1 + v.kdv), 0) * haftalik, 2),
                "baslik": f"Marj taban altında: {r['urun_adi']}",
                "detay": f"Net marj %{marj}, taban %{es['taban_marj'] * 100:.0f}. Önerilen fiyat ≈ {taban:,.2f} TL.", "onerilen_fiyat": taban})
        if reklam_ayr and adet >= es["min_adet"] and reklam_ayr["reklam"] >= es["min_reklam_tl"] and reklam_ayr["katki_on"] > 0 and kar < 0:
            aksiyonlar.append({
                "tur": "verimsiz_reklam", "oncelik": "yuksek", "barkod": barkod, "urun_adi": r["urun_adi"],
                "haftalik_etki_tl": round(min(reklam_ayr["reklam"], -kar) * haftalik, 2),
                "baslik": f"Reklam kârı götürüyor: {r['urun_adi']}",
                "detay": f"Reklam öncesi katkı {reklam_ayr['katki_on']:,.0f} TL, reklam {reklam_ayr['reklam']:,.0f} TL"
                         + (f", kampanya {reklam_ayr['kampanya']:,.0f} TL" if reklam_ayr["kampanya"] else "")
                         + f". ROAS {reklam_ayr['roas']} < başabaş ROAS {reklam_ayr['basabas_roas']}. Reklam bütçesini kısın veya fiyat/marjı iyileştirin."})
        elif reklam_ayr and reklam_ayr["kampanya"] > 0 and reklam_ayr["katki_on"] - reklam_ayr["reklam"] >= 0 and kar < 0:
            aksiyonlar.append({
                "tur": "zarar_kampanya", "oncelik": "yuksek", "barkod": barkod, "urun_adi": r["urun_adi"],
                "haftalik_etki_tl": round(-kar * haftalik, 2), "baslik": f"Kampanya zarar yazdırıyor: {r['urun_adi']}",
                "detay": f"Kampanya maliyeti {reklam_ayr['kampanya']:,.0f} TL, kampanya öncesi kâr {reklam_ayr['katki_on'] - reklam_ayr['reklam']:,.0f} TL. Net sonuç {kar:,.0f} TL."})
        pz = (piyasa or {}).get(barkod)
        if pz and adet >= es["min_adet"]:
            fark = (guncel_fiyat / pz["medyan"] - 1) * 100
            kayit["piyasa_medyan"], kayit["piyasa_fark_yuzde"] = pz["medyan"], round(fark, 1)
            if fark <= -es["piyasa_fark_yuzde"] and marj is not None and marj < es["hedef_marj"] * 100 + 15:
                yeni = round(min(pz["medyan"] * 0.98, guncel_fiyat * 1.15), 2)
                ek_kar = (yeni - guncel_fiyat) / (1 + v.kdv) * (1 - v.iade) * (1 - v.komisyon) * net_adet * haftalik
                aksiyonlar.append({
                    "tur": "fiyat_firsati", "oncelik": "orta", "barkod": barkod, "urun_adi": r["urun_adi"], "piyasa": pz,
                    "haftalik_etki_tl": round(max(ek_kar, 0), 2) if pz["guvenilir"] else 0.0,
                    "baslik": f"Fiyat fırsatı: {r['urun_adi']}",
                    "detay": f"Fiyatınız {guncel_fiyat:,.2f} TL, piyasa medyanı {pz['medyan']:,.2f} TL (%{fark:+.0f}). {yeni:,.2f} TL'ye çıkmak marjı artırır; "
                             "talep kaybı hesaba katılmadı, küçük adımlarla deneyin."})
            elif fark >= es["piyasa_fark_yuzde"] + 7:
                aksiyonlar.append({
                    "tur": "fiyat_riski", "oncelik": "orta", "barkod": barkod, "urun_adi": r["urun_adi"], "piyasa": pz, "haftalik_etki_tl": 0.0,
                    "baslik": f"Fiyatınız piyasanın üstünde: {r['urun_adi']}",
                    "detay": f"Fiyatınız {guncel_fiyat:,.2f} TL, piyasa medyanı {pz['medyan']:,.2f} TL (%{fark:+.0f}). Satış hızı düşüyorsa bu fark nedeni olabilir."})
        dusus = kayit.get("marj_degisimi_puan")
        if dusus is not None and dusus <= -es["dusus_puan"] and kar >= 0 and adet >= es["min_adet"]:
            aksiyonlar.append({
                "tur": "kar_dusuyor", "oncelik": "yuksek", "barkod": barkod, "urun_adi": r["urun_adi"],
                "haftalik_etki_tl": round(abs(dusus) / 100 * ciro / (1 + v.kdv) * haftalik, 2),
                "baslik": f"Kârlılık düşüyor: {r['urun_adi']}",
                "detay": f"Net marj %{kayit['onceki_marj_yuzde']} → %{marj} ({dusus:+.1f} puan). İade oranı %{kayit['iade_orani_yuzde']}; fiyat, iade ve reklam kalemlerini kontrol edin."})
        oadet = kayit.get("onceki_adet", 0)
        if (oadet and adet / oadet >= es["buyume_orani"] and adet >= es["min_adet"] and marj is not None
                and marj >= es["hedef_marj"] * 100 and kayit["iade_orani_yuzde"] < 10):
            aksiyonlar.append({
                "tur": "buyut", "oncelik": "orta", "barkod": barkod, "urun_adi": r["urun_adi"],
                "haftalik_etki_tl": round(kar * haftalik * 0.2, 2),
                "baslik": f"Yüksek potansiyel: {r['urun_adi']}",
                "detay": f"Satış {oadet} → {int(adet)} adet (×{adet / oadet:.1f}) ve marj %{marj}. Stoğu ve reklam bütçesini artırmayı değerlendirin (tahmini etki varsayımsaldır)."})
        stok = _sayi(c.get("stok"))
        if stok is not None and stok >= 0:
            hiz = net_adet / pencere
            kayit["stok"] = int(stok)
            kayit["stok_devir_orani"] = round(net_adet / stok, 2) if stok > 0 else None
            tm = demand.tahmin(seriler.get(barkod, []))
            if tm["yeterli"]:
                kayit["talep_tahmini"] = {"haftalik_ort": tm["haftalik_ort"], "sonraki_4_hafta": [h["orta"] for h in tm["haftalar"]],
                                          "aralik": tm["aralik"], "egilim_haftalik": tm["egilim_haftalik"],
                                          "tukenme_gun": {k: demand.tukenme_gunu(stok, tm["haftalar"], a) for k, a in (("orta", "orta"), ("erken", "ust"), ("gec", "alt"))}}
            if hiz > 0:
                gun = stok / hiz
                tg = kayit.get("talep_tahmini", {}).get("tukenme_gun")
                if tg and tg["orta"] is not None:
                    gun = tg["orta"]            # tahmin varsa eğilimi hesaba katan süre kullanılır; sabit hız yalnız yedektir
                kayit["stok_kapsama_gun"] = round(gun, 1)
                if gun < es["stok_uyari_gun"] and adet >= es["min_adet"]:
                    kritik = gun < es["stok_kritik_gun"]
                    gunluk_kar = max(kar, 0) / pencere
                    aksiyonlar.append({
                        "tur": "stok_riski", "oncelik": "kritik" if kritik else "yuksek", "barkod": barkod, "urun_adi": r["urun_adi"],
                        "haftalik_etki_tl": round(gunluk_kar * max(7 - gun, 0) if kritik else gunluk_kar * 2, 2),
                        "baslik": f"Stok {gun:.0f} gün yeter: {r['urun_adi']}",
                        "detay": f"Stok {int(stok)} adet, günlük net satış {hiz:.1f}."
                                 + (f" Tahmini tükenme {tg['erken']:.0f}–{tg['gec']:.0f} gün (orta {tg['orta']:.0f}; %80 aralık)." if tg and tg["erken"] is not None and tg["gec"] is not None else "")
                                 + f" Tedarik süresi {gun:.0f} günden uzunsa sipariş verin."})
                elif gun > es["atil_stok_gun"]:
                    aksiyonlar.append({
                        "tur": "atil_stok", "oncelik": "orta", "barkod": barkod, "urun_adi": r["urun_adi"],
                        "haftalik_etki_tl": round(stok * c["maliyet"] * 0.002, 2),
                        "baslik": f"Yavaş dönen stok: {r['urun_adi']}",
                        "detay": f"Stok {gun:.0f} günlük satışa eşit ({int(stok)} adet). Bağlanan sermaye ≈ {stok * c['maliyet']:,.0f} TL; set, kampanya ya da sipariş durdurma düşünün."})
            elif stok > 0:
                aksiyonlar.append({"tur": "atil_stok", "oncelik": "orta", "barkod": barkod, "urun_adi": r["urun_adi"],
                                   "haftalik_etki_tl": round(stok * c["maliyet"] * 0.002, 2), "baslik": f"Satış yok, stok var: {r['urun_adi']}",
                                   "detay": f"{pencere} günde net satış yok, {int(stok)} adet stok bekliyor."})
    pu = piyasa_uyari or {}
    if pu.get("onay_bekleyen"):
        aksiyonlar.append({"tur": "eslesme_onayla", "oncelik": "orta", "barkod": "-", "urun_adi": None, "haftalik_etki_tl": 0.0,
                           "baslik": f"{pu['onay_bekleyen']} ürün eşleşmesi onayınızı bekliyor",
                           "detay": "Pazar gözlemi ile SKU'larınız arasındaki olası eşleşmeler onaylanmadan fiyat önerisinde kullanılmaz. Yanlış ürünle eşleşme hatalı fiyat önerisi üretir."})
    # Maliyeti olmayan ama cirosu yüksek ürünler: önce veri girişi.
    for e_ in sorted(eksik, key=lambda x: -x["ciro"])[:3]:
        aksiyonlar.append({"tur": "maliyet_gir", "oncelik": "orta", "barkod": e_["barkod"], "urun_adi": e_["urun_adi"], "haftalik_etki_tl": 0.0,
                           "baslik": f"Maliyetini girin: {e_['urun_adi']}",
                           "detay": f"{pencere} günde {e_['ciro']:,.0f} TL ciro var ama maliyet yok; kârlılık hesaplanamıyor."})
    kal = ad_calibration.hepsini_kalibre_et(satirlar, harcamalar, bitis) if harcamalar is not None and not harcamalar.empty else {}
    opt = ad_budget.optimize(satirlar_cikti, butce, kal)
    if opt["yeterli"]:
        haftalik_c = 7 / pencere
        for o in opt["oneriler"]:
            if o["eylem"] == "durdur" and o["mevcut_harcama"] >= es["min_reklam_tl"]:
                aksiyonlar.append({"tur": "reklam_durdur", "oncelik": "yuksek", "barkod": o["barkod"], "urun_adi": next(x["urun_adi"] for x in satirlar_cikti if x["barkod"] == o["barkod"]),
                                   "haftalik_etki_tl": round(o["mevcut_harcama"] * haftalik_c, 2), "baslik": f"Reklamı durdurun: {o['urun_adi']}",
                                   "detay": f"{o['neden']} Son {pencere} günde {o['mevcut_harcama']:,.0f} TL reklam harcandı; reklam öncesi marj %{o['reklam_oncesi_marj_yuzde']}. "
                                            "Önce fiyat/maliyet/komisyonu düzeltin."})
        hareket = [o for o in opt["oneriler"] if o["eylem"] in ("artir", "azalt")]
        if hareket and opt["fark_orta"] >= 100:
            artir = [o for o in hareket if o["eylem"] == "artir"][:2]
            azalt = [o for o in hareket if o["eylem"] == "azalt"][:2]
            parca = [f"{o['urun_adi']} {o['mevcut_harcama']:,.0f}→{o['onerilen_harcama']:,.0f} TL" for o in azalt + artir]
            aksiyonlar.append({"tur": "reklam_butcesi", "oncelik": "yuksek" if not opt["riskli"] else "orta", "barkod": "-", "urun_adi": None,
                               "haftalik_etki_tl": round(opt["fark_orta"] * haftalik_c, 2) if not opt["riskli"] else 0.0,
                               "baslik": "Reklam bütçesini yeniden dağıtın", "optimizasyon": {"fark_orta": opt["fark_orta"], "fark_aralik": opt["fark_aralik"], "riskli": opt["riskli"]},
                               "detay": f"Aynı toplam bütçeyle ({opt['butce']:,.0f} TL) tahmini katkı farkı {opt['fark_orta']:+,.0f} TL (varsayım aralığı {opt['fark_aralik'][0]:+,.0f} ile {opt['fark_aralik'][1]:+,.0f} TL). "
                                        + "; ".join(parca) + "."
                                        + (" Bazı varsayımlarda sonuç kötüleşebilir; küçük adımlarla deneyin, TL etkisi gösterilmedi." if opt["riskli"] else "")})
    sira = {"kritik": 0, "yuksek": 1, "orta": 2}
    aksiyonlar.sort(key=lambda a: (sira[a["oncelik"]], -a["haftalik_etki_tl"], a["barkod"]))
    kanit_ekle(aksiyonlar, bilgi, str(bitis.date()), pencere)
    kayitli = [k for k in satirlar_cikti if k["maliyet_var"]]
    ozet = {"ciro": round(sum(k["ciro"] for k in satirlar_cikti), 2), "net_ciro": round(sum(k["net_ciro"] for k in satirlar_cikti), 2),
            "sku": len(satirlar_cikti), "maliyetli_sku": len(kayitli), "maliyet_kapsami_yuzde": round(len(kayitli) / len(satirlar_cikti) * 100, 1),
            "katki_kari": round(sum(k["katki_kari"] for k in kayitli), 2) if kayitli else None,
            "zarar_eden_sku": sum(1 for k in kayitli if k["katki_kari"] < 0),
            "reklam_harcama": round(sum(k.get("reklam_harcama", 0) for k in kayitli), 2),
            "reklam_verili_sku": sum(1 for k in kayitli if k.get("reklam_verisi")),
            "kampanya_indirimi": round(sum(k["kampanya_indirimi"] for k in satirlar_cikti), 2)}
    return {"yeterli": True, "donem": {"bas": str((bitis - pd.Timedelta(days=pencere)).date()), "bitis": str(bitis.date()), "gun": pencere},
            "ozet": ozet, "urunler": sorted(satirlar_cikti, key=lambda k: -k["ciro"]), "aksiyonlar": aksiyonlar,
            "kar_dokumu": kar_dokumu(guncel, onceki, maliyet, varsayilan, harcama_cur, harcama_prev),
            "capraz_satis": capraz_satis(guncel), "maliyeti_eksik": eksik, "varsayilanlar": varsayilan, "esikler": es,
            "piyasa_uyarilari": pu if any(pu.values()) else None, "reklam_optimizasyonu": opt, "portfoy": ad_budget.portfoy(satirlar_cikti, es["taban_marj"] * 100, es["hedef_marj"] * 100),
            "uyari": None if ozet["maliyet_kapsami_yuzde"] >= 80 else
            f"Ürünlerin yalnız %{ozet['maliyet_kapsami_yuzde']:.0f}'inde maliyet var; kâr toplamı eksik veriyle hesaplandı."}


KANIT = {
    # tür: (kanıt türü, kaynak, etki türü)
    "zarar": ("gercek_satis", "Satıcı siparişleri + girdiğiniz maliyet", "varsayimsal"),
    "dusuk_marj": ("gercek_satis", "Satıcı siparişleri + girdiğiniz maliyet", "varsayimsal"),
    "kar_dusuyor": ("gercek_satis", "Satıcı siparişleri (iki dönem) + girdiğiniz maliyet", "varsayimsal"),
    "buyut": ("gercek_satis", "Satıcı siparişleri (iki dönem) + girdiğiniz maliyet", "tahmin"),
    "stok_riski": ("gercek_satis", "Satıcı siparişleri + girdiğiniz stok", "tahmin"),
    "atil_stok": ("gercek_satis", "Satıcı siparişleri + girdiğiniz stok", "varsayimsal"),
    "verimsiz_reklam": ("gercek_satis", "Satıcı siparişleri + girdiğiniz maliyet ve reklam harcaması", "varsayimsal"),
    "zarar_kampanya": ("gercek_satis", "Satıcı siparişleri + girdiğiniz maliyet ve kampanya maliyeti", "varsayimsal"),
    "fiyat_firsati": ("piyasa_gozlemi", "Satıcı siparişleri + üçüncü taraf pazar gözlemi (onaylı eşleşme)", "varsayimsal"),
    "fiyat_riski": ("piyasa_gozlemi", "Satıcı siparişleri + üçüncü taraf pazar gözlemi (onaylı eşleşme)", "yok"),
    "eslesme_onayla": ("veri_eksik", "Pazar gözlemi eşleşmeleri", "yok"),
    "reklam_durdur": ("gercek_satis", "Satıcı siparişleri + girdiğiniz maliyet ve reklam harcaması", "varsayimsal"),
    "reklam_butcesi": ("gercek_satis", "Satıcı siparişleri + girdiğiniz maliyet ve reklam harcaması (azalan getiri varsayımlı model)", "varsayimsal"),
    "maliyet_gir": ("veri_eksik", "Satıcı siparişleri", "yok"),
}
KANIT_ACIKLAMA = {"piyasa_gozlemi": "Pazar gözlemi (üçüncü taraf)", "gercek_satis": "Gerçek satış verisi", "veri_eksik": "Veri eksik", "tahmin": "Tahmin", "varsayimsal": "Varsayımsal"}



# ---------------------------------------------------------------- gelir-gider dökümü, kâr köprüsü, genel gider dağıtımı
KALEMLER = ("komisyon", "urun_maliyeti", "kargo", "reklam", "kampanya", "diger")
KALEM_ADI = {"komisyon": "Komisyon", "urun_maliyeti": "Ürün maliyeti", "kargo": "Kargo", "reklam": "Reklam", "kampanya": "Kampanya maliyeti",
             "diger": "Diğer birim gideri"}


def _kirilim(d: pd.DataFrame, maliyet: dict, varsayilan: dict, harcama: dict) -> dict:
    """Dönem başına SKU gelir-gider kırılımı (KDV hariç TL). Maliyeti girilmemiş SKU kırılıma GİRMEZ (sıfır maliyet sayılmaz)."""
    skular, eksik_ciro = {}, 0.0
    for barkod, r in _sku_donem(d).iterrows():
        adet, iade, ciro = float(r["adet"]), float(r["iade_adet"]), float(r["ciro"])
        c = maliyet.get(barkod)
        s = _harcamali(adet, iade, ciro, c, varsayilan, harcama.get(barkod)) if c else None
        if s is None:
            eksik_ciro += ciro
            continue
        v, e, kar, _marj, rek = s
        g = e["gider"]
        net_gelir_kdv_haric = e["iade_sonrasi_ciro"] * adet
        skular[barkod] = {
            "barkod": barkod, "urun_adi": r["urun_adi"], "adet": int(adet), "net_adet": int(adet - iade),
            "ciro_kdv_dahil": round(ciro, 2), "kdv": round(ciro - e["kdv_haric_ciro"] * adet, 2), "ciro_kdv_haric": round(e["kdv_haric_ciro"] * adet, 2),
            "iade_dusumu": round((e["kdv_haric_ciro"] - e["iade_sonrasi_ciro"]) * adet, 2), "net_ciro": round(net_gelir_kdv_haric, 2),
            "komisyon": round(g["komisyon"] * adet, 2), "urun_maliyeti": round(g["urun_maliyeti"] * adet, 2), "kargo": round(g["kargo"] * adet, 2),
            "reklam": round(g["reklam"] * adet + (rek["reklam"] if rek else 0), 2), "kampanya": round(rek["kampanya"] if rek else 0, 2),
            "diger": round(g["diger"] * adet, 2), "katki_kari": round(kar, 2), "reklam_verisi": rek is not None}
    return {"skular": skular, "maliyetsiz_ciro": round(eksik_ciro, 2)}


def _topla(skular: dict) -> dict:
    alanlar = ("adet", "net_adet", "ciro_kdv_dahil", "kdv", "ciro_kdv_haric", "iade_dusumu", "net_ciro", *KALEMLER, "katki_kari")
    t = {a: round(sum(s[a] for s in skular.values()), 2) for a in alanlar}
    t["katki_marji_yuzde"] = round(t["katki_kari"] / t["net_ciro"] * 100, 1) if t["net_ciro"] > 0 else None
    return t


def kar_dokumu(guncel: pd.DataFrame, onceki: pd.DataFrame, maliyet: dict, varsayilan: dict, harcama_cur: dict, harcama_prev: dict) -> dict:
    """Gelir-gider dökümü + önceki dönemle kâr köprüsü. Doğrulama: net_ciro − Σ(kalemler) = katki_kari (her SKU ve toplam).
    Köprü iki ayrı, tam toplamlı ayrıştırma verir: (1) kalem değişimleri, (2) hacim / birim katkı / yeni-bırakılan ürün etkileri.
    Her iki dönem de BUGÜNKÜ maliyet girdileriyle hesaplanır (maliyet geçmişi tutulmaz)."""
    cur = _kirilim(guncel, maliyet, varsayilan, harcama_cur)
    prev = _kirilim(onceki, maliyet, varsayilan, harcama_prev)
    t1, t0 = _topla(cur["skular"]), _topla(prev["skular"])
    if not cur["skular"]:
        return {"yeterli": False, "mesaj": "Maliyeti girilmiş ürün satışı yok; döküm için maliyet girin (maliyeti olmayan satış sıfır maliyet sayılmaz).",
                "maliyetsiz_ciro": cur["maliyetsiz_ciro"]}
    out = {"yeterli": True, "donem": t1, "kalem_adlari": KALEM_ADI, "maliyetsiz_ciro_kdv_dahil": cur["maliyetsiz_ciro"],
           "urunler": sorted(cur["skular"].values(), key=lambda s: -s["net_ciro"])[:100],
           "varsayimlar": ["Ciro (satır tutarı) indirim sonrası, KDV dahil kabul edilir; komisyon KDV hariç ciro üzerinden ve KDV'siz alınır (doğrulanmamış).",
                           "Maliyeti girilmemiş ürünler dökümün dışındadır; kâr bu nedenle eksik olabilir.",
                           "Reklam/kampanya: girilen gerçek harcama varsa o, yoksa varsayılan oran."]}
    if not prev["skular"]:
        out["onceki"] = None
        out["kopru_mesaji"] = "Önceki dönemde maliyeti girilmiş ürün satışı yok; karşılaştırma yapılamaz."
        return out
    out["onceki"] = t0
    d_net, d_kar = t1["net_ciro"] - t0["net_ciro"], t1["katki_kari"] - t0["katki_kari"]
    kalem = [{"kalem": "net_ciro", "ad": "Net ciro (KDV hariç, iade sonrası)", "etki_tl": round(d_net, 2)}]
    for k in KALEMLER:
        kalem.append({"kalem": k, "ad": KALEM_ADI[k], "etki_tl": round(-(t1[k] - t0[k]), 2),
                      "oran_once": round(t0[k] / t0["net_ciro"] * 100, 1) if t0["net_ciro"] > 0 else None,
                      "oran_sonra": round(t1[k] / t1["net_ciro"] * 100, 1) if t1["net_ciro"] > 0 else None})
    hacim = birim = yeni = birakilan = 0.0
    for b, s in cur["skular"].items():
        p = prev["skular"].get(b)
        if p is None:
            yeni += s["katki_kari"]
        else:
            kp0, kp1 = p["katki_kari"] / p["adet"], s["katki_kari"] / s["adet"]
            hacim += (s["adet"] - p["adet"]) * kp0
            birim += (kp1 - kp0) * s["adet"]
    for b, p in prev["skular"].items():
        if b not in cur["skular"]:
            birakilan -= p["katki_kari"]
    out["kopru"] = {"katki_degisimi_tl": round(d_kar, 2), "net_ciro_degisimi_tl": round(d_net, 2),
                    "net_ciro_degisimi_yuzde": round(d_net / t0["net_ciro"] * 100, 1) if t0["net_ciro"] > 0 else None,
                    "kalemler": kalem,
                    "hacim_birim": {"hacim_etkisi_tl": round(hacim, 2), "birim_katki_etkisi_tl": round(birim, 2),
                                    "yeni_urun_tl": round(yeni, 2), "birakilan_urun_tl": round(birakilan, 2)}}
    # Satış artarken kâr düşüyor mu? En çok oranı artan gider kalemi neden olarak gösterilir (kesin neden değil, gözlem)
    if out["kopru"]["net_ciro_degisimi_yuzde"] is not None and out["kopru"]["net_ciro_degisimi_yuzde"] >= 5 and d_kar < 0:
        oran = [(k["oran_sonra"] - k["oran_once"], k) for k in kalem[1:] if k["oran_once"] is not None and k["oran_sonra"] is not None]
        en = max(oran, key=lambda x: x[0]) if oran else None
        out["kar_dusuyor"] = {"mesaj": "Satış büyürken katkı kârı düştü.",
                              "en_cok_artan_kalem": None if not en or en[0] <= 0 else {"kalem": en[1]["ad"], "oran_once": en[1]["oran_once"], "oran_sonra": en[1]["oran_sonra"]},
                              "not": "Gözlemdir: en çok ciro oranı artan gider kalemi gösterilir; nedensel kanıt değildir."}
    return out


YONTEMLER = {"ciro": "Net ciro payına göre", "adet": "Net satış adedi payına göre", "esit": "Aktif ürünler arasında eşit"}


def genel_gider_dagit(dokum: dict, tutar: float, yontem: str = "ciro") -> dict:
    """Dönem için GİRİLEN dolaylı işletme gideri (kira, personel, muhasebe vb., KDV hariç TL) ürünlere dağıtılır. Doğrudan ürün maliyetinden ayrı
    gösterilir; katkı kârı değişmez, `tam_maliyetli_kar` = katkı kârı − dağıtılan pay. Dağıtım bir muhasebe varsayımıdır, ürünün gerçek maliyeti değildir."""
    if yontem not in YONTEMLER:
        raise ValueError("Dağıtım yöntemi ciro, adet veya esit olmalıdır.")
    if not (isinstance(tutar, (int, float)) and math.isfinite(tutar) and 0 <= tutar <= 1e9):
        raise ValueError("Genel gider 0 ile 1 milyar TL arasında olmalıdır.")
    if not dokum.get("yeterli"):
        return dokum
    sk = dokum["urunler"]
    agirlik = {"ciro": lambda s: max(s["net_ciro"], 0), "adet": lambda s: max(s["net_adet"], 0), "esit": lambda s: 1.0}[yontem]
    toplam = sum(agirlik(s) for s in sk)
    if toplam <= 0:
        raise ValueError("Dağıtım için pozitif satış gerekir.")
    urunler = []
    for s in sk:
        pay = round(tutar * agirlik(s) / toplam, 2)
        urunler.append({**s, "genel_gider_payi": pay, "tam_maliyetli_kar": round(s["katki_kari"] - pay, 2)})
    kalan = round(tutar - sum(u["genel_gider_payi"] for u in urunler), 2)
    if urunler and kalan:
        urunler[0]["genel_gider_payi"] = round(urunler[0]["genel_gider_payi"] + kalan, 2)     # kuruş yuvarlama farkı: toplam tam tutara eşit
        urunler[0]["tam_maliyetli_kar"] = round(urunler[0]["katki_kari"] - urunler[0]["genel_gider_payi"], 2)
    return {**dokum, "urunler": urunler,
            "genel_gider": {"tutar": round(tutar, 2), "yontem": yontem, "yontem_aciklamasi": YONTEMLER[yontem],
                            "katki_kari": dokum["donem"]["katki_kari"], "tam_maliyetli_kar": round(dokum["donem"]["katki_kari"] - tutar, 2),
                            "uyari": "Dolaylı gider, ürünlerin doğrudan maliyeti değildir; dağıtım yöntemi seçime bağlı bir varsayımdır. "
                                     "Yalnız maliyeti girilmiş ürünlere dağıtılır; maliyetsiz ürünler payı almaz."}}


def _belirsizlik(a: dict, b: dict | None) -> str:
    n = b["adet"] if b else None
    if a["tur"] == "eslesme_onayla":
        return "Eşleşme güveni düşük veya onaysız; bu yüzden fiyat önerisi üretilmedi."
    if a["tur"] == "reklam_butcesi":
        return ("Model varsayımlıdır: reklama atfedilen gelir payı ve azalan getiri üssü ölçülmedi, ızgarada denendi. Geçmiş ROAS gelecek getirinin garantisi değildir. "
                "Kampanya maliyeti sabit sayıldı; SKU başına değişim 0,5–2 kat ile sınırlı.")
    if a["tur"] == "maliyet_gir":
        return "Kâr hesaplanamıyor; maliyet girilmeden sonuç yok."
    parcalar = []
    if n is not None:
        parcalar.append("Düşük güven: yalnız %d adetlik örneklem." % n if n < 15 else "Örneklem %d adet." % n)
    if a["tur"] == "reklam_durdur":
        parcalar.append("Karar reklam öncesi marjın ≤ 0 olmasına dayanır (reklam gelirinden bağımsız); marj hesabı girdiğiniz maliyet ve komisyon varsayımlarına bağlıdır.")
    if a["tur"] in ("verimsiz_reklam", "zarar_kampanya"):
        parcalar.append("Harcama aralığı pencereyle kesişen günlere orantılı paylaştırıldı; harcamanın günlere düzgün dağıldığı varsayıldı. Reklam satışı sipariş bazında eşlenmedi.")
    if a["tur"] in ("fiyat_firsati", "fiyat_riski"):
        pz = a["piyasa"]
        parcalar.append(f"Piyasa fiyatı {pz['gozlem']} gözlemin medyanı; en eski gözlem {pz['en_eski_gun']} gün önce. Eşleşme güveni %{pz['guven'] * 100:.0f} ({pz['tur']}). "
                        "Aynı ürün/paket boyutunda olduğu eşleşmeyle varsayıldı.")
    if a["tur"] == "buyut":
        parcalar.append("Büyüme iki dönemin karşılaştırmasıdır; kampanya veya mevsim etkisi ayrıştırılmadı. TL etkisi varsayımsal (%20 pay).")
    elif a["tur"] == "stok_riski":
        parcalar.append("Gelecek satış hızının son dönemle aynı kalacağı varsayıldı.")
    elif a["tur"] == "atil_stok":
        parcalar.append("Bağlanan sermaye maliyeti %0,2/hafta varsayımıyla; gerçek finansman maliyetiniz farklı olabilir.")
    else:
        parcalar.append("Fiyat artışının talebi nasıl etkileyeceği bilinmiyor.")
    if b and b["varsayimlar"]:
        parcalar.append("Varsayılan kullanılan kalemler: " + ", ".join(b["varsayimlar"]) + ".")
    return " ".join(parcalar)


def kanit_ekle(aksiyonlar: list[dict], bilgi: dict, veri_tarihi: str, pencere: int) -> None:
    for a in aksiyonlar:
        tur, kaynak, etki = KANIT[a["tur"]]
        b = bilgi.get(a["barkod"])
        a.update(kanit_turu=tur, kanit_etiketi=KANIT_ACIKLAMA[tur], kaynak=kaynak, veri_tarihi=veri_tarihi,
                 donem_gun=pencere, etki_turu=etki, belirsizlik=_belirsizlik(a, b),
                 gerekce=a["detay"], varsayimlar=b["varsayimlar"] if b else [])


def capraz_satis(d: pd.DataFrame, min_birlikte: int = 5, min_lift: float = 1.2, limit: int = 10) -> list[dict]:
    """Aynı siparişte birlikte alınan SKU çiftleri (destek, güven, lift). Küçük örneklemde boş döner."""
    if d.empty:
        return []
    sepet = d.groupby("siparis_no")["barkod"].agg(lambda x: sorted(set(x)))
    n = len(sepet)
    if n < 30:
        return []
    tekil: dict[str, int] = {}
    cift: dict[tuple, int] = {}
    for urunler in sepet:
        for u in urunler:
            tekil[u] = tekil.get(u, 0) + 1
        for a, b in combinations(urunler[:30], 2):
            cift[(a, b)] = cift.get((a, b), 0) + 1
    adlar = d.drop_duplicates("barkod").set_index("barkod")["urun_adi"].to_dict()
    sonuc = []
    for (a, b), say in cift.items():
        if say < min_birlikte:
            continue
        lift = say * n / (tekil[a] * tekil[b])
        if lift >= min_lift:
            sonuc.append({"urun_a": adlar.get(a), "urun_b": adlar.get(b), "barkod_a": a, "barkod_b": b, "birlikte": say,
                          "guven_a_b": round(say / tekil[a], 3), "guven_b_a": round(say / tekil[b], 3), "lift": round(lift, 2)})
    return sorted(sonuc, key=lambda x: (-x["lift"], -x["birlikte"], x["barkod_a"]))[:limit]
