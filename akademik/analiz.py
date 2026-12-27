"""Analiz giriş noktası yalnızca izin denetimli Trendyol kesitini kabul eder."""
from collections import Counter, defaultdict
import json
import re

from akademik.katalog import snapshot


def ingredients(raw):
    if not isinstance(raw, str) or not raw:
        return []
    raw = re.sub(r"(?<=\d),(?=\d+-[a-zA-Z])", "§", raw.casefold())
    parts = re.split(r"[,;•·](?![^()\[\]]*[)\]])", raw)
    aliases = {"water": "aqua", "water (aqua)": "aqua", "aqua (water)": "aqua",
               "glycerine": "glycerin", "fragrance": "parfum"}
    items = set()
    for part in parts:
        x = part.strip(" .*_").replace("§", ",")
        if 2 <= len(x) <= 90 and any(c.isalpha() for c in x):
            items.add(aliases.get(x, x))
    return sorted(items) if 3 <= len(items) <= 150 else []


def fp_pairs(rows, counts, threshold):
    """İki öğe derinliği için FP-Growth. Ortak önek ağacında koşullu destek."""
    tree = {}
    headers = defaultdict(list)
    for row in rows:
        parent = None
        node = tree
        for item in sorted((x for x in row if counts[x]>=threshold), key=lambda x:(-counts[x],x)):
            if item not in node:
                node[item] = [0, {}, item, parent]
                headers[item].append(node[item])
            current = node[item]
            current[0] += 1
            parent = current
            node = current[1]
    out = {}
    for item, nodes in headers.items():
        base = Counter()
        for weight,_,_,parent in nodes:
            while parent:
                base[parent[2]] += weight
                parent = parent[3]
        for other,n in base.items():
            if n>=threshold:
                out[tuple(sorted((item,other)))] = n
    return out


def analyze():
    run, rows = snapshot()
    import numpy as np
    import pandas as pd
    from scipy.stats import kruskal, spearmanr
    from sklearn.cluster import KMeans
    from sklearn.ensemble import IsolationForest, RandomForestClassifier
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics import classification_report, confusion_matrix, silhouette_score
    from sklearn.metrics.pairwise import cosine_similarity
    from sklearn.model_selection import StratifiedGroupKFold
    from sklearn.preprocessing import StandardScaler
    from threadpoolctl import threadpool_limits
    from dermaai.ml.apriori import kurallar

    # Bir ürün için aynı anda birden fazla SKU olduğunda çelişen ölçüyü boş bırak.
    def unique(values):
        distinct = values.dropna().unique()
        return distinct[0] if len(distinct) == 1 else None

    fields = ["marka", "kategori", "fiyat", "indirim_yuzde", "puan", "degerlendirme_sayisi", "icerik"]
    data = pd.DataFrame(rows)
    for key in ("marka", "kategori"):
        data[key] = data[key].astype("string").str.casefold()
    d = data.groupby("urun_id")[fields].agg(unique).reset_index()
    for key in ("fiyat", "indirim_yuzde", "puan", "degerlendirme_sayisi"):
        d[key] = pd.to_numeric(d[key], errors="coerce")
    d["inci"] = d.icerik.map(ingredients)
    results = {}

    def add(question, count, **values):
        results[question] = {"ürün": int(count), **values}

    def medians(key, target):
        groups = d.dropna(subset=[key, target]).groupby(key)[target]
        return {str(k): series for k, series in groups if len(series) >= 5}

    by_cat = medians("kategori", "fiyat")
    if by_cat:
        test = {}
        if len(by_cat) >= 2 and pd.concat(by_cat.values()).nunique() > 1:
            h, p = kruskal(*by_cat.values())
            test = {"H": float(h), "p": float(p)}
        add(1, sum(map(len, by_cat.values())), medyan_TL={k:float(v.median()) for k,v in by_cat.items()}, **test)
    brands = medians("marka", "indirim_yuzde")
    if brands:
        add(2, sum(map(len, brands.values())), medyan_yüzde={k:float(v.median()) for k,v in brands.items()})
    pair = d.loc[d.degerlendirme_sayisi > 0, ["puan","degerlendirme_sayisi"]].dropna()
    if len(pair) >= 5 and pair.nunique().min() > 1:
        rho, p = spearmanr(pair.puan, pair.degerlendirme_sayisi)
        add(3, len(pair), rho=float(rho), p=float(p))

    listed = d[d.inci.map(bool)].reset_index(drop=True)
    n = len(listed)
    if n:
        counts = Counter(i for row in listed.inci for i in row)
        add(4, n, adet=dict(counts.most_common(25)))
    if n >= 3:
        rules = kurallar(listed.inci.explode().rename("kalem").reset_index(), "index",
                         min_support=0.03, min_confidence=0, max_oncul=1)
        pairs = fp_pairs(listed.inci, counts, max(3, int(np.ceil(n*0.03))))
        if pairs != {tuple(sorted((r.oncul, r.sonuc))):r.birlikte for r in rules.itertuples()}:
            raise ValueError("İkili küme sayımları eşleşmedi.")
        add(5, n, çift=len(pairs), kurallar=rules.head(20).to_dict("records"))

    numeric = d.loc[d.degerlendirme_sayisi > 0, ["fiyat","puan","degerlendirme_sayisi"]].dropna()
    with threadpool_limits(limits=1):
        if len(numeric) >= 10 and len(numeric.drop_duplicates()) >= 3:
            x = numeric.copy()
            for col in ("fiyat", "degerlendirme_sayisi"):
                x[col] = np.log1p(x[col])
            x = StandardScaler().fit_transform(x)
            labels = KMeans(n_clusters=3, random_state=42, n_init=10).fit_predict(x)
            sample = np.random.default_rng(42).choice(len(x), min(2000, len(x)), replace=False)
            if len(set(labels[sample])) > 1:
                add(6, len(x), siluet=float(silhouette_score(x[sample], labels[sample])),
                    kümeler=numeric.assign(küme=labels).groupby("küme").median().to_dict("index"))
            iso = IsolationForest(random_state=42, contamination=0.01).fit(x)
            scores = -iso.decision_function(x)
            add(8, len(x), aday=int((scores > 0).sum()),
                ürün_kodları=d.loc[numeric.index[scores > 0],"urun_id"].tolist()[:30])

        lab = listed.dropna(subset=["kategori"]).copy()
        lab["formul"] = lab.inci.map(tuple).factorize()[0]
        lab = lab[lab.groupby("kategori").formul.transform("nunique") >= 5]
        if lab.kategori.nunique() >= 2:
            y = lab.kategori.to_numpy()
            split = StratifiedGroupKFold(5, shuffle=True, random_state=42)
            tr, te = next(split.split(lab, y, lab.formul))
            if set(y[tr]) == set(y[te]) and not set(lab.formul.iloc[tr]) & set(lab.formul.iloc[te]):
                tf = TfidfVectorizer(analyzer=list, dtype=np.float32)
                forest = RandomForestClassifier(n_estimators=120, class_weight="balanced", random_state=42, n_jobs=2)
                forest.fit(tf.fit_transform(lab.inci.iloc[tr]), y[tr])
                pred = forest.predict(tf.transform(lab.inci.iloc[te]))
                add(7, len(y), eğitim=len(tr), test=len(te), sınıflar=forest.classes_.tolist(),
                    metrik=classification_report(y[te], pred, output_dict=True, zero_division=0),
                    matris=confusion_matrix(y[te], pred, labels=forest.classes_).tolist())
        if n >= 2:
            x = TfidfVectorizer(analyzer=list, dtype=np.float32).fit_transform(listed.inci)
            for _, cluster in listed.groupby("kategori"):
                if len(cluster) < 2:
                    continue
                idx = cluster.index.to_numpy()
                sims = cosine_similarity(x[idx[:1]], x[idx[1:]])[0]
                top = np.argsort(-sims)[:6]
                add(9, len(idx), referans=listed.urun_id.iloc[idx[0]],
                    eşleşme={listed.urun_id.iloc[idx[j+1]]:float(sims[j]) for j in top if sims[j]>0})
                break
    if "icerik" in run["alanlar"] and d.kategori.notna().any():
        coverage = d.icerik.notna().groupby(d.kategori).mean()
        add(10, d.kategori.notna().sum(), doluluk=coverage.to_dict())
    return run["kimlik"], results


if __name__ == "__main__":
    try:
        print(json.dumps(analyze(), ensure_ascii=False, allow_nan=False))
    except (PermissionError, FileNotFoundError, ValueError) as error:
        raise SystemExit(f"Analiz durdu. {error}") from None
