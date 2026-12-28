import json
from collections import Counter
from datetime import datetime
from itertools import combinations
from math import isfinite
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
FILE = "2026-12-04T20-10_trendyol_sst_bestseller.jsonl"
ARCHIVE = ROOT / FILE
if not ARCHIVE.exists():
    ARCHIVE = ROOT.parent / "data" / "legacy" / FILE


def label(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 500:
        raise ValueError
    return " ".join(value.split())


def read(raw):
    rows = {}
    invalid = duplicates = 0
    dates = set()
    for line in raw.decode("utf-8-sig").splitlines():
        try:
            item = json.loads(line)
            stamp = datetime.fromisoformat(item["zaman"])
            p = item["urun"]
            key = p["id"]
            price = p["price"]["current"]
            score = p["ratingScore"]["averageRating"]
            count = p["ratingScore"]["totalCount"]
            if not (type(key) is int and key > 0 and type(count) is int and count >= 0
                    and type(price) in (float, int) and isfinite(price) and price > 0
                    and type(score) in (float, int) and 0 <= score <= 5
                    and (score > 0) == (count > 0) and stamp.date() <= datetime.now().date()):
                raise ValueError
            row = [key, label(p["name"]), label(p["brand"]), label(p["category"]["name"]),
                   price, score or None, count]
            dates.add(stamp.date())
            if key in rows:
                duplicates += 1
            rows[key] = row
        except (TypeError, ValueError, KeyError, OverflowError):
            invalid += 1
    if len(dates) != 1:
        raise ValueError("Tek güne ait geçerli kayıtlar gerekiyor.")
    df = pd.DataFrame(rows.values(), columns=["Kimlik","Ürün","Marka","Kategori","Fiyat","Puan","Değerlendirme"])
    df["Puan"] = pd.to_numeric(df.Puan)
    df["Fayda"] = 100 * df.Puan / df.Fiyat
    return df, dates.pop().strftime("%d.%m.%Y"), invalid, duplicates


def group(df, field):
    return df.groupby(field).agg(
        Adet=("Kimlik","size"), Ortalama=("Fiyat","mean"), Medyan=("Fiyat","median"),
        En_düşük=("Fiyat","min"), En_yüksek=("Fiyat","max"),
        Puan=("Puan","mean"), Değerlendirme=("Değerlendirme","sum")
    ).reset_index().sort_values("Adet", ascending=False)


def apriori(df, support=.05, confidence=.6):
    # Bir işlem bir ürün. Önce sık tekiller, sonra yalnız bunlardan ikililer.
    median = df.Fiyat.median()
    baskets = []
    for r in df.itertuples():
        values = ["Marka · "+r.Marka, "Kategori · "+r.Kategori,
                  "Fiyat ≤ medyan" if r.Fiyat <= median else "Fiyat > medyan"]
        if pd.notna(r.Puan):
            values.append("Puan ≥ 4,5" if r.Puan >= 4.5 else "Puan < 4,5")
        baskets.append(values)
    n = len(df)
    singles = Counter(v for basket in baskets for v in basket)
    frequent = {v for v,c in singles.items() if c/n >= support}
    pairs = Counter(pair for basket in baskets for pair in combinations(
        [v for v in basket if v in frequent], 2))
    result = []
    for (a,b), c in pairs.items():
        if c/n < support:
            continue
        for x,y in [(a,b),(b,a)]:
            conf = c/singles[x]
            if conf >= confidence and singles[y] < n:
                result.append([x,y,c,c/n,conf,conf*n/singles[y]])
    return pd.DataFrame(result, columns=["Koşul","Sonuç","Birlikte","Destek","Güven","Lift"]).sort_values(
        ["Lift","Birlikte"], ascending=False)


def num(x):
    return "—" if pd.isna(x) else f"{x:,.2f}".translate(str.maketrans(",.",".,"))


def comments(d, rules):
    r = d.loc[d.Değerlendirme.idxmax()]
    valid = d.dropna(subset=["Puan"])
    corr = valid.Fiyat.corr(valid.Puan) if valid.Fiyat.nunique()>1 and valid.Puan.nunique()>1 else None
    lines = [
        f"{len(d)} ürün • {d.Marka.nunique()} marka • {d.Kategori.nunique()} alt kategori",
        f"Ortalama fiyat {num(d.Fiyat.mean())} TL. Ürünlerin en az yarısı {num(d.Fiyat.median())} TL veya altında.",
        f"En çok değerlendirme alan ürünlerden biri {r.Marka} {r.Ürün} ({r.Değerlendirme}). Bu sayı satış adedi değildir.",
        f"Fiyat ve puan için Pearson katsayısı {num(corr)}. " + (
            "Doğrusal ilişki zayıf." if abs(corr)<.3 else "İlişki pozitif." if corr>0 else "İlişki negatif."
        ) if corr is not None else "Korelasyon için iki değişkende de farklı değerler gerekir."
    ]
    if not rules.empty:
        a = rules.iloc[0]
        lines.append(f"“{a.Koşul}” grubunun %{num(100*a.Güven)} kadarı “{a.Sonuç}” özelliğinde. "
                     f"Bu özelliğin gruptaki oranı genel oranın {num(a.Lift)} katı.")
    else:
        lines.append("Bu eşiklerde ayırt edici kural çıkmadı.")
    return lines
