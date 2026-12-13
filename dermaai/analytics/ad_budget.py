"""SKU reklam bütçesi dağılımı ve portföy kârlılığı (açıklanabilir, varsayımları açık, garanti vermez).

Model (VARSAYIMDIR, ölçüm değildir): bir SKU'nun reklamla gelen KDV hariç net geliri harcamayla azalan getirili artar:
    R_ad(s) = a · R0 · (s / S0)^β
 S0, R0: gözlenen penceredeki harcama ve SKU net geliri; a: gelirin reklama atfedilebilen payı (organik satış reklam değildir);
 β ∈ (0,1): azalan getiri üssü (1 olsaydı getiri doğrusal olurdu). Reklam sonrası katkı: C(s) = m · (R_org + R_ad(s)) − s,
 m = reklam öncesi katkı marjı. Marjinal getiri: dC/ds = m·β·a·(R0/S0)·(s/S0)^(β−1) − 1 (TL katkı / TL reklam).

Geçmiş ROAS gelecekteki getirinin garantisi DEĞİLDİR: a ve β gözlemlenemez, bu yüzden (a, β) ızgarasında duyarlılık hesaplanır;
yön (artır/azalt) yalnız tüm ızgarada aynıysa "net" sayılır, aksi halde "belirsiz: küçük adımla deneyin" denir.
Değişiklikler SKU başına [0,5×; 2×] aralığıyla sınırlıdır (modelin gözlenmemiş bölgelere aşırı genellenmesini önlemek için).
Stok kapasitesi: pencere eşdeğeri toplam satış adedi (organik + reklam) stoğu aşmayacak şekilde sınırlanır; stok girilmediyse sınır uygulanmaz ve belirtilir."""
from __future__ import annotations

import math

BETA, PAY = 0.6, 0.5                       # merkez varsayımlar
IZGARA = [(b, a) for b in (0.4, 0.6, 0.8) for a in (0.3, 0.5, 0.8)]
ALT, UST = 0.5, 2.0                        # SKU başına harcama değişim sınırı (mevcut harcamaya göre)
MIN_HARCAMA, MIN_ADET = 100.0, 5
SENARYO_CARPANLARI = (0.5, 0.75, 1.0, 1.25, 1.5)


def _ba(sku, b, a):
    return (sku["b"] if b is None else b), (sku["a"] if a is None else a)


def _r_ad(s, sku, b, a):
    return a * sku["R0"] * (s / sku["S0"]) ** b if s > 0 else 0.0


def katki(s, sku, b=None, a=None):
    """Reklam kaynaklı net katkı: m·R_ad(s) − s (organik kısım harcamadan bağımsız sabittir ve karşılaştırmada düşer)."""
    b, a = _ba(sku, b, a)
    return sku["m"] * _r_ad(s, sku, b, a) - s


def marjinal(s, sku, b=None, a=None):
    b, a = _ba(sku, b, a)
    return sku["m"] * b * a * (sku["R0"] / sku["S0"]) * (max(s, 1e-9) / sku["S0"]) ** (b - 1) - 1


def _a_etkin(mu: float, S0: float, R0: float, b: float) -> tuple[float, bool]:
    """Kalibre μ (TL gelir / TL reklam, mevcut harcamada) için reklam payı: μ = β·a·R0/S0 → a = μ·S0/(β·R0). a ≤ 1 olmalı (aşarsa kırpılır, işaretlenir)."""
    ham = mu * S0 / (b * R0)
    return min(ham, 1.0), ham > 1.0


def _izgara_kalibre(S0, R0, kal):
    mu, (alt, ust) = kal["mu"], kal["mu_aralik"]
    b0 = kal.get("beta") or BETA
    betalar = (max(b0 - 0.2, 0.3), b0, min(b0 + 0.2, 0.9)) if not kal.get("beta") else (max(b0 - 0.1, 0.3), b0, min(b0 + 0.1, 0.9))
    izgara, kirpildi = [], False
    for b in betalar:
        for m_ in (max(alt, 1e-6), mu, ust):
            a, k = _a_etkin(m_, S0, R0, b)
            izgara.append((b, a))
            kirpildi = kirpildi or k
    return izgara, kirpildi


def _optimum(sku, b=None, a=None):
    """Marjinal getirinin 1 olduğu harcama (kapalı form); m ≤ 0 ise reklam hiçbir zaman karşılamaz → 0."""
    b, a = _ba(sku, b, a)
    k = sku["m"] * b * a * sku["R0"] / sku["S0"]
    return 0.0 if k <= 0 else sku["S0"] * k ** (1 / (1 - b))


def stok_siniri(sku, b=None, a=None):
    """Stoğa göre azami harcama: (organik + reklam geliri) / birim net gelir ≤ stok. Stok yoksa None."""
    b, a = _ba(sku, b, a)
    if sku.get("stok") is None or not sku.get("birim_gelir"):
        return None
    bos = sku["stok"] * sku["birim_gelir"] - (1 - a) * sku["R0"]
    r_ad0 = a * sku["R0"]
    return 0.0 if bos <= 0 else sku["S0"] * (bos / r_ad0) ** (1 / b)


def uygun(satirlar: list[dict], kalibrasyon: dict | None = None) -> tuple[list[dict], list[dict]]:
    """(optimize edilebilir SKU'lar, dışarıda kalanlar ve nedenleri). Maliyeti/harcaması/örneklemi yetersizler tahmine girmez."""
    ok, dis = [], []
    for k in satirlar:
        if not k.get("maliyet_var") or not k.get("reklam_verisi") or not k.get("reklam_harcama"):
            continue
        neden = None
        if k["reklam_harcama"] < MIN_HARCAMA:
            neden = f"Harcama {MIN_HARCAMA:.0f} TL altında; getiri eğrisi için yetersiz"
        elif k["adet"] < MIN_ADET:
            neden = f"Örneklem {MIN_ADET} adet altında"
        elif not k.get("net_gelir") or k["net_gelir"] <= 0:
            neden = "Net gelir sıfır veya negatif"
        if neden:
            dis.append({"barkod": k["barkod"], "urun_adi": k["urun_adi"], "neden": neden})
            continue
        S0, R0 = float(k["reklam_harcama"]), float(k["net_gelir"])
        kal = (kalibrasyon or {}).get(k["barkod"])
        if kal and kal.get("durum") == "kalibre":
            izgara, kirpildi = _izgara_kalibre(S0, R0, kal)
            b_m, a_m = izgara[4]
        else:
            izgara, kirpildi, b_m, a_m = list(IZGARA), False, BETA, PAY
        ok.append({"barkod": k["barkod"], "urun_adi": k["urun_adi"], "S0": S0, "R0": R0,
                   "m": float(k["reklam_oncesi_marj"]), "stok": k.get("stok"), "birim_gelir": k.get("birim_net_gelir"),
                   "adet": k["adet"], "roas": k["roas"], "izgara": izgara, "b": b_m, "a": a_m, "kal": kal, "kirpildi": kirpildi})
    return ok, dis


def _sinirlar(sku):
    ust = sku["S0"] * UST
    sn = stok_siniri(sku)
    if sn is not None:
        ust = min(ust, sn)
    return sku["S0"] * ALT, max(ust, 0.0)


def dagit(skular: list[dict], butce: float) -> dict[str, float]:
    """Merkez varsayımlarla açgözlü marjinal dağıtım (içbükey getiri → adım hassasiyetinde en iyi). Marjinal getiri ≤ 0 ise harcanmaz.
    m ≤ 0 olan SKU'ya 0 verilir. Bütçe, tüm alt sınırlara yetmiyorsa alt sınırlar 0'a çekilir."""
    adaylar = [s for s in skular if s["m"] > 0]
    sinir = {s["barkod"]: _sinirlar(s) for s in adaylar}
    alt = {b: lo for b, (lo, _) in sinir.items()}
    if sum(min(lo, hi) for lo, hi in sinir.values()) > butce:
        alt = {b: 0.0 for b in alt}
    atama = {s["barkod"]: 0.0 for s in skular}
    for s in adaylar:
        atama[s["barkod"]] = min(alt[s["barkod"]], sinir[s["barkod"]][1])
    kalan = butce - sum(atama.values())
    adim = max(butce / 400, 1.0)
    while kalan > 1e-6:
        en, en_g = None, 0.0
        for s in adaylar:
            b = s["barkod"]
            if atama[b] >= sinir[b][1] - 1e-9:
                continue
            g = marjinal(max(atama[b], s["S0"] * 0.05), s)
            if g > en_g:
                en, en_g = s, g
        if en is None:
            break
        b = en["barkod"]
        ekle = min(adim, kalan, sinir[b][1] - atama[b])
        atama[b] += ekle
        kalan -= ekle
    return {b: round(v, 2) for b, v in atama.items()}


def _toplam(atama: dict[str, float], skular: list[dict], i: int = 4) -> float:
    """i. ızgara noktasındaki (her SKU kendi (β, a) çiftiyle) toplam reklam kaynaklı katkı; 4 = merkez."""
    return sum(katki(atama[s["barkod"]], s, *s["izgara"][i]) for s in skular)


def senaryo(skular: list[dict], butce: float, mevcut: dict[str, float]) -> dict:
    atama = dagit(skular, butce)
    farklar = [_toplam(atama, skular, i) - _toplam(mevcut, skular, i) for i in range(9)]     # mevcut dağılıma göre fark
    return {"butce": round(butce, 2), "harcanan": round(sum(atama.values()), 2), "atama": atama,
            "katki_orta": round(_toplam(atama, skular), 2),
            "fark_orta": round(_toplam(atama, skular) - _toplam(mevcut, skular), 2),
            "fark_min": round(min(farklar), 2), "fark_max": round(max(farklar), 2)}


def optimize(satirlar: list[dict], butce: float | None = None, kalibrasyon: dict | None = None) -> dict:
    """`satirlar`: sku_actions kayıtları. Dönüş: yeterli, sku önerileri, bütçe senaryoları, portföy özeti, varsayımlar."""
    skular, dis = uygun(satirlar, kalibrasyon)
    varsayim = {"beta": BETA, "reklam_payi": PAY, "izgara": [{"beta": b, "reklam_payi": a} for b, a in IZGARA], "degisim_siniri": [ALT, UST],
                "notlar": ["Geçmiş ROAS gelecekteki getirinin garantisi değildir; sonuçlar varsayıma bağlıdır.",
                           "Gelirin yalnız bir kısmı (reklam payı) reklama atfedilir; organik satış reklam sayılmaz.",
                           "Kampanya maliyeti sabit kabul edilir ve optimizasyona girmez.",
                           "Her SKU için harcama mevcut değerin 0,5–2 katı aralığında önerilir."]}
    if not skular:
        return {"yeterli": False, "mesaj": "Reklam bütçesi önerisi için maliyeti ve reklam harcaması girilmiş, yeterli örneklemli SKU gerekir.",
                "disarida": dis, "varsayimlar": varsayim}
    mevcut = {s["barkod"]: s["S0"] for s in skular}
    toplam_mevcut = sum(mevcut.values())
    hedef = float(butce) if butce is not None else toplam_mevcut
    merkez = senaryo(skular, hedef, mevcut)
    oneriler = []
    for s in skular:
        b = s["barkod"]
        yeni = merkez["atama"][b]
        optimumlar = [_optimum(s, bb, aa) for bb, aa in s["izgara"]]
        yonler = {1 if o > s["S0"] * 1.05 else -1 if o < s["S0"] * 0.95 else 0 for o in optimumlar}
        net = len(yonler) == 1 and 0 not in yonler
        sn = stok_siniri(s)
        if s["m"] <= 0:
            eylem, neden = "durdur", "Reklam öncesi katkı marjı ≤ 0: her reklam lirası zararı büyütür."
        elif yeni < s["S0"] * 0.98:
            eylem, neden = "azalt", f"Marjinal getiri {marjinal(s['S0'], s):+.2f} TL/TL; harcama optimumun üzerinde görünüyor."
        elif yeni > s["S0"] * 1.02:
            eylem, neden = "artir", f"Marjinal getiri {marjinal(s['S0'], s):+.2f} TL/TL; ek harcama katkıyı artırıyor (azalan getiriyle)."
        else:
            eylem, neden = "koru", "Harcama optimum civarında."
        if sn is not None and yeni >= sn - 1 and eylem != "durdur":
            neden += " Stok kapasitesi sınırlıyor; önce stok artırın."
        oneriler.append({"barkod": b, "urun_adi": s["urun_adi"], "mevcut_harcama": round(s["S0"], 2), "onerilen_harcama": yeni, "eylem": eylem,
                         "yon_net": net if eylem in ("azalt", "artir") else None, "roas": s["roas"],
                         "marjinal_getiri": round(marjinal(s["S0"], s), 3), "reklam_oncesi_marj_yuzde": round(s["m"] * 100, 1),
                         "optimum_araligi": [round(min(optimumlar), 2), round(max(optimumlar), 2)], "stok_siniri": None if sn is None else round(sn, 2),
                         "stok_girilmedi": s.get("stok") is None, "neden": neden,
                         "kaynak": "kalibre" if s["kal"] and s["kal"].get("durum") == "kalibre" else "varsayim",
                         "kalibrasyon": s["kal"], "reklam_payi_kirpildi": s["kirpildi"]})
    carpanlar = sorted({*SENARYO_CARPANLARI, *([hedef / toplam_mevcut] if butce is not None and toplam_mevcut > 0 else [])})
    senaryolar = [{k: v for k, v in senaryo(skular, toplam_mevcut * c, mevcut).items() if k != "atama"} | {"carpan": round(c, 2)} for c in carpanlar]
    kalan = hedef - merkez["harcanan"]
    return {"yeterli": True, "butce": merkez["butce"], "mevcut_toplam": round(toplam_mevcut, 2), "onerilen_toplam": merkez["harcanan"],
            "harcanmasi_onerilmeyen": round(max(kalan, 0), 2), "fark_orta": merkez["fark_orta"], "fark_aralik": [merkez["fark_min"], merkez["fark_max"]],
            "riskli": merkez["fark_min"] < 0, "oneriler": sorted(oneriler, key=lambda o: -abs(o["onerilen_harcama"] - o["mevcut_harcama"])),
            "senaryolar": senaryolar, "disarida": dis, "varsayimlar": varsayim,
            "kalibrasyon_ozeti": {"kalibre": sum(1 for o in oneriler if o["kaynak"] == "kalibre"), "varsayim": sum(1 for o in oneriler if o["kaynak"] == "varsayim"),
                                  "not": "Kalibre edilmeyen SKU'lar varsayımlı modelle (a=%50, β=0,6 ± ızgara) hesaplanır; sonuçları senaryodur." if any(o["kaynak"] == "varsayim" for o in oneriler) else None}}


def portfoy(satirlar: list[dict], taban_marj: float = 10.0, hedef_marj: float = 25.0) -> dict:
    """Katkı kârına göre portföy: yoğunlaşma (kârın %80'i kaç üründen), zarar toplamı ve sınıflar. Yalnız maliyeti olan SKU'lar."""
    k = [x for x in satirlar if x.get("maliyet_var")]
    if len(k) < 3:
        return {"yeterli": False, "mesaj": "Portföy özeti için maliyeti girilmiş en az 3 ürün gerekir."}
    pozitif = sorted((x["katki_kari"] for x in k if x["katki_kari"] > 0), reverse=True)
    zarar = sum(x["katki_kari"] for x in k if x["katki_kari"] < 0)
    toplam_poz = sum(pozitif)
    kumul, n80 = 0.0, 0
    for v in pozitif:
        kumul += v
        n80 += 1
        if kumul >= 0.8 * toplam_poz:
            break
    siniflar = {"yildiz": [], "koru": [], "duzelt": [], "zarar": []}
    for x in k:
        marj = x.get("katki_marji_yuzde")
        if x["katki_kari"] < 0:
            siniflar["zarar"].append(x)
        elif marj is not None and marj < taban_marj or (x.get("marj_degisimi_puan") or 0) <= -5:
            siniflar["duzelt"].append(x)
        elif marj is not None and marj >= hedef_marj:
            siniflar["yildiz"].append(x)
        else:
            siniflar["koru"].append(x)
    ad = {"yildiz": "Yıldız (marj hedefte)", "koru": "Koru", "duzelt": "Düzelt (düşük/düşen marj)", "zarar": "Zarar ediyor"}
    return {"yeterli": True, "urun": len(k), "katki_toplam": round(sum(x["katki_kari"] for x in k), 2), "zarar_toplam": round(zarar, 2),
            "kar_yogunlasmasi": {"urun": n80, "oran": round(n80 / max(len(pozitif), 1) * 100, 0), "not": f"Pozitif katkının %80'i {n80} üründen geliyor."} if pozitif else None,
            "siniflar": [{"sinif": ad[s], "urun": len(v), "katki": round(sum(x["katki_kari"] for x in v), 2),
                          "ciro_payi_yuzde": round(sum(x["ciro"] for x in v) / max(sum(x["ciro"] for x in k), 1e-9) * 100, 1)} for s, v in siniflar.items()]}
