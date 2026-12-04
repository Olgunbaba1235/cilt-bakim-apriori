"""DermaAI analiz fonksiyonları.

Streamlit'ten bağımsız, test edilebilir saf pandas/numpy fonksiyonları:
- İçerik (INCI) birliktelik kurallarını CSV'den okuyup temizleme
- Sipariş verisinden gerçek Apriori (1→1 ürün) kuralları hesaplama
- Demo sipariş verisi üretme
- Basit Türkçe anahtar kelime tabanlı yorum duygu skoru
"""
from __future__ import annotations

import ast
import itertools
import re

import numpy as np
import pandas as pd

# ------------------------------------------------------------------------------
# İçerik grupları (INCI adları küçük harf)
# ------------------------------------------------------------------------------
# AB Kozmetik Yönetmeliği'nde etikette ayrıca belirtilmesi gereken parfüm alerjenleri
PARFUM_ALERJENLERI = {
    "linalool", "limonene", "citral", "geraniol", "citronellol", "coumarin",
    "benzyl salicylate", "hydroxycitronellal", "alpha-isomethyl ionone",
    "benzyl alcohol", "benzyl benzoate", "benzyl cinnamate", "eugenol",
    "isoeugenol", "cinnamal", "cinnamyl alcohol", "farnesol", "amyl cinnamal",
    "hexyl cinnamal", "anise alcohol", "methyl 2-octynoate", "butylphenyl methylpropional",
    "evernia prunastri extract", "evernia furfuracea extract",
}
KORUYUCULAR = {
    "phenoxyethanol", "potassium sorbate", "sodium benzoate", "benzoic acid",
    "dehydroacetic acid", "ethylhexylglycerin", "chlorphenesin", "caprylyl glycol",
    "1,2-hexanediol",
}
UV_FILTRELERI = {
    "butyl methoxydibenzoylmethane", "ethylhexyl methoxycinnamate", "octocrylene",
    "bis-ethylhexyloxyphenol methoxyphenyl triazine", "ethylhexyl triazone",
    "diethylamino hydroxybenzoyl hexyl benzoate", "homosalate", "ethylhexyl salicylate",
    "zinc oxide",
}


def icerik_grubu(inci: str) -> str:
    inci = inci.lower().strip()
    if inci in PARFUM_ALERJENLERI or inci.startswith("parfum"):
        return "Parfüm / Alerjen"
    if inci in KORUYUCULAR:
        return "Koruyucu"
    if inci in UV_FILTRELERI:
        return "UV Filtresi"
    if re.search(r"\bci \d{5}", inci) or inci.startswith("iron oxides"):
        return "Renklendirici"
    return "Diğer"


# ------------------------------------------------------------------------------
# 1) İçerik kural CSV'sini okuma ve temizleme
# ------------------------------------------------------------------------------
def _frozenset_metnini_coz(metin: str) -> list[str]:
    """"frozenset({'a', 'b'})" → ['a', 'b']"""
    icerik = metin.strip()
    if icerik.startswith("frozenset(") and icerik.endswith(")"):
        icerik = icerik[len("frozenset("):-1]
    try:
        deger = ast.literal_eval(icerik)
        return [str(x).strip().lower() for x in deger]
    except (ValueError, SyntaxError):
        return re.findall(r"'([^']+)'", metin)


def icerik_listesini_onar(ogeler: list[str]) -> list[str]:
    """İçerik listesi virgülle bölünürken parçalanan INCI adlarını birleştirir.

    Örnekler (orijinal CSV'de görülen hatalar):
      '1' + '2-hexanediol'                 → '1,2-hexanediol'
      'iron oxides (ci 77491' + 'ci 77499)' → 'iron oxides (ci 77491, ci 77499)'
    """
    ogeler = [o.strip() for o in ogeler if o and o.strip()]
    kume = set(ogeler)

    # 1,2-hexanediol
    if "2-hexanediol" in kume:
        kume.discard("2-hexanediol")
        kume.discard("1")
        kume.add("1,2-hexanediol")
    # Tek başına kalmış saf sayılar anlamsızdır
    kume = {o for o in kume if not re.fullmatch(r"\d+", o)}

    # Renklendiricileri (CI kodları) tek biçime getir; parantez içinde bölünenler dahil
    kume = {_ci_normalize(o) for o in kume}
    # Geriye kalan dengesiz parantezleri temizle
    kume = {o if o.count("(") == o.count(")") else o.replace("(", "").replace(")", "").strip()
            for o in kume}
    return sorted(kume)


CI_ADLARI = {
    "77491": "iron oxides", "77492": "iron oxides", "77499": "iron oxides",
    "77891": "titanium dioxide", "77947": "zinc oxide", "77007": "ultramarines",
    "77742": "manganese violet", "77510": "ferric ferrocyanide", "77019": "mica",
}


def _ci_normalize(oge: str) -> str:
    """'iron oxides (ci 77491', 'ci 77499)', 'ci 77499 (iron oxides)' → 'iron oxides (ci 77499)'"""
    kodlar = re.findall(r"ci\s*(\d{5})", oge)
    if len(kodlar) != 1:
        return oge
    kod = kodlar[0]
    ad = CI_ADLARI.get(kod)
    if ad is None:
        ad = re.sub(r"[()]|ci\s*\d{5}", "", oge).strip(" ,") or "colorant"
    return f"{ad} (ci {kod})"


def icerik_kurallarini_yukle(kaynak) -> pd.DataFrame:
    """mlxtend association_rules çıktısı CSV'sini okuyup temizler."""
    ham = pd.read_csv(kaynak)
    gerekli = {"antecedents", "consequents", "support", "confidence", "lift"}
    eksik = gerekli - set(ham.columns)
    if eksik:
        raise ValueError(f"CSV'de eksik kolonlar: {', '.join(sorted(eksik))}")

    df = ham.copy()
    df["Oncul"] = df["antecedents"].map(lambda s: icerik_listesini_onar(_frozenset_metnini_coz(s)))
    df["Sonuc"] = df["consequents"].map(lambda s: icerik_listesini_onar(_frozenset_metnini_coz(s)))

    # Onarım sonrası boş kalan veya kendini içeren kuralları at
    df = df[df["Oncul"].map(len).gt(0) & df["Sonuc"].map(len).gt(0)]
    df = df[[not (set(o) & set(s)) for o, s in zip(df["Oncul"], df["Sonuc"])]]

    df["Oncul_Metin"] = df["Oncul"].map(" + ".join)
    df["Sonuc_Metin"] = df["Sonuc"].map(" + ".join)
    df = (df.sort_values("lift", ascending=False)
            .drop_duplicates(["Oncul_Metin", "Sonuc_Metin"])
            .reset_index(drop=True))

    df["Sonuc_Grubu"] = df["Sonuc"].map(lambda xs: ", ".join(sorted({icerik_grubu(x) for x in xs})))
    df["Tum_Icerikler_Alerjen"] = [
        all(icerik_grubu(x) == "Parfüm / Alerjen" for x in o + s)
        for o, s in zip(df["Oncul"], df["Sonuc"])
    ]
    return df


# ------------------------------------------------------------------------------
# 2) Sipariş verisinden Apriori (1 → 1 ve 2 → 1 kuralları)
# ------------------------------------------------------------------------------
def sepet_kurallari(siparisler: pd.DataFrame, siparis_kolonu: str = "Siparis_ID",
                    urun_kolonu: str = "Urun", min_support: float = 0.02,
                    min_confidence: float = 0.2, max_oncul: int = 2) -> pd.DataFrame:
    """Apriori ile sık ürün kümelerini bulur ve birliktelik kurallarını üretir.

    Dönen kolonlar: Oncul, Sonuc, Birlikte_Siparis, Support, Confidence, Lift
    """
    sep = (siparisler[[siparis_kolonu, urun_kolonu]].dropna()
           .astype(str).drop_duplicates())
    sepetler = sep.groupby(siparis_kolonu)[urun_kolonu].apply(frozenset)
    n = len(sepetler)
    bos = pd.DataFrame(columns=["Oncul", "Sonuc", "Birlikte_Siparis", "Support", "Confidence", "Lift"])
    if n == 0:
        return bos

    min_adet = max(1, int(np.ceil(min_support * n)))

    # k=1
    sayac = sep[urun_kolonu].value_counts()
    sik = {frozenset([u]): int(c) for u, c in sayac.items() if c >= min_adet}
    tum_sik = dict(sik)

    # k=2..max_oncul+1 (Apriori aday üretimi + budama)
    k = 2
    onceki = list(sik.keys())
    while onceki and k <= max_oncul + 1:
        adaylar = set()
        for a, b in itertools.combinations(onceki, 2):
            birlesim = a | b
            if len(birlesim) == k and all(frozenset(alt) in tum_sik for alt in itertools.combinations(birlesim, k - 1)):
                adaylar.add(birlesim)
        if not adaylar:
            break
        sayim = {c: 0 for c in adaylar}
        for sepet in sepetler:
            if len(sepet) < k:
                continue
            for c in adaylar:
                if c <= sepet:
                    sayim[c] += 1
        onceki = [c for c, v in sayim.items() if v >= min_adet]
        tum_sik.update({c: sayim[c] for c in onceki})
        k += 1

    satirlar = []
    for kume, adet in tum_sik.items():
        if len(kume) < 2:
            continue
        for sonuc in kume:
            oncul = kume - {sonuc}
            if len(oncul) > max_oncul:
                continue
            sup_o = tum_sik[oncul] / n
            sup_s = tum_sik[frozenset([sonuc])] / n
            sup = adet / n
            conf = sup / sup_o
            if conf < min_confidence:
                continue
            satirlar.append({
                "Oncul": " + ".join(sorted(oncul)),
                "Sonuc": sonuc,
                "Birlikte_Siparis": adet,
                "Support": round(sup, 4),
                "Confidence": round(conf, 4),
                "Lift": round(conf / sup_s, 3),
            })
    if not satirlar:
        return bos
    return pd.DataFrame(satirlar).sort_values(["Lift", "Confidence"], ascending=False).reset_index(drop=True)


# ------------------------------------------------------------------------------
# 3) Demo sipariş verisi
# ------------------------------------------------------------------------------
# Rutinde birbirini tamamlayan ürün kodları (dermokozmetik kullanım mantığı)
TAMAMLAYICI = {
    "SKN-111": [("SKN-106", 0.55), ("SKN-114", 0.40)],   # Retinol → SPF, seramid krem
    "SKN-108": [("SKN-110", 0.45), ("SKN-113", 0.40)],   # AHA/BHA peeling → B5 krem, SPF
    "SKN-104": [("SKN-114", 0.50), ("SKN-110", 0.25)],   # Hyalüronik asit → nemlendirici
    "SKN-109": [("SKN-106", 0.60), ("SKN-113", 0.25)],   # C vitamini → SPF
    "SKN-116": [("SKN-101", 0.45), ("SKN-103", 0.30)],   # BHA tonik → niacinamide, temizleyici
    "SKN-101": [("SKN-103", 0.35), ("SKN-102", 0.20)],
    "SKN-102": [("SKN-103", 0.40)],
    "SKN-105": [("SKN-107", 0.40)],
    "SKN-115": [("SKN-111", 0.35)],
}


def demo_siparisleri_uret(urunler: pd.DataFrame, n_siparis: int = 2500, seed: int = 7) -> pd.DataFrame:
    """Ürün satış adetleriyle orantılı ve rutin mantığına uygun sentetik siparişler üretir."""
    rng = np.random.default_rng(seed)
    kodlar = urunler["Urun_Kodu"].tolist()
    agirlik = urunler["Aylik_Satis_Adedi"].to_numpy(dtype=float)
    agirlik = agirlik / agirlik.sum()
    ad = dict(zip(urunler["Urun_Kodu"], urunler["Marka"] + " | " + urunler["Urun_Adi"]))

    satirlar = []
    for i in range(n_siparis):
        sepet = {rng.choice(kodlar, p=agirlik)}
        for ana in list(sepet):
            for tamam, p in TAMAMLAYICI.get(ana, []):
                if tamam in ad and rng.random() < p:
                    sepet.add(tamam)
        # rastgele ek ürün (gürültü)
        if rng.random() < 0.30:
            sepet.add(rng.choice(kodlar, p=agirlik))
        for kod in sepet:
            satirlar.append({"Siparis_ID": f"S-{100000 + i}", "Urun_Kodu": kod, "Urun": ad[kod]})
    return pd.DataFrame(satirlar)


# ------------------------------------------------------------------------------
# 4) Basit yorum duygu analizi (sözlük tabanlı)
# ------------------------------------------------------------------------------
OLUMLU = ["harika", "mükemmel", "çok iyi", "iyi geldi", "nemlendir", "memnun", "tavsiye ederim",
          "beğendim", "yumuşacık", "sevdim", "başarılı", "kurutmadan", "bırakmıyor", "sağlam"]
OLUMSUZ = ["kızarıklık", "kaşıntı", "yanma", "batma", "alerji", "sivilce yaptı", "döktürdü",
           "kötü", "berbat", "iade", "pişman", "kuruttu", "ezilmiş", "tahriş", "yakıyor"]
CILT_TEPKISI = ["kızarıklık", "kaşıntı", "yanma", "batma", "alerji", "tahriş", "döktürdü", "yakıyor", "sivilce yaptı"]


def yorum_skorla(metin: str) -> dict:
    m = str(metin).lower()
    arti = sum(m.count(k) for k in OLUMLU)
    eksi = sum(m.count(k) for k in OLUMSUZ)
    tepki = any(k in m for k in CILT_TEPKISI)
    skor = arti - eksi
    if tepki:
        etiket = "🔴 Cilt tepkisi bildirimi"
    elif skor > 0:
        etiket = "🟢 Olumlu"
    elif skor < 0:
        etiket = "🟠 Olumsuz"
    else:
        etiket = "🟡 Nötr"
    return {"Olumlu_Ifade": arti, "Olumsuz_Ifade": eksi, "Duygu_Skoru": skor, "Etiket": etiket}
