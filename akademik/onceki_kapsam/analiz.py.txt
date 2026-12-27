"""DermaAI • Sabit açık veri kesitinden atomik analiz üretimi."""
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
import json
import os
import re
import sqlite3
import tempfile

import numpy as np
import pandas as pd
from scipy.stats import kruskal
from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import classification_report, confusion_matrix, silhouette_score
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import StratifiedGroupKFold
from threadpoolctl import threadpool_limits
from dermaai.analytics.formulation import normalize_inci
from dermaai.ml.apriori import kurallar

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'merkez.db'
SHA = 'ba50251d6618bb298ae739a69620e733e047adfd0754caf53997d25120e06982'
CATS = {
    'Ağız bakımı': 'tooth|dentifrice|mouthwash|oral care|dental|bain de bouche',
    'Güneş': 'sunscreen|suncare|sun protection|sun cream|solaire',
    'Deodorant': 'deodor|antiperspir|déodor',
    'Saç': 'hair|shampoo|shampoing|cheveu|capillaire',
    'Yıkanma': 'shower|soap|bath|savon|douche',
    'Makyaj': 'makeup|make up|lipstick|mascara|foundation|maquillage',
    'Yüz': 'facial|face|visage|eye cream',
    'Vücut': 'body|hand cream|foot cream|corps|crème mains',
}


def category(label):
    label = label.lower().replace('-', ' ')
    return next((k for k,v in CATS.items() if re.search(r'\b(?:'+v+')', label)), 'Belirsiz')


def clean(raw):
    raw = re.sub(r'(?<=\d),(?=\d+-[a-zA-Z])', '§', raw)
    parts = re.split(r'[,;•·](?![^()\[\]]*[)\]])|\s*\(and\)\s*', raw.lower())
    result = []
    for x in normalize_inci([p.replace('§', ',') for p in parts]):
        x = re.sub(r'^ingredients?\s*:\s*', '', x.strip(' .*_'))
        if re.fullmatch(r'(?:aqua|water|eau)(?:[\s()/,-]+(?:aqua|water|eau))*\)?', x):
            x = 'aqua'
        if x in ('glycerol','glycérine','glycerine'):
            x = 'glycerin'
        if x in ('fragrance','parfum (fragrance)','fragrance (parfum)'):
            x = 'parfum'
        if 2 <= len(x) <= 90 and any(c.isalpha() for c in x) and x not in ('none','unknown','n/a','voir photo','non renseigné'):
            result.append(x)
    return sorted(set(result))


def fp_pairs(rows, counts, threshold):
    """İki öğe derinliği için FP-Growth. Ortak önek ağacında koşullu destek."""
    tree = {}
    headers = defaultdict(list)
    for row in rows:
        node = tree
        for item in sorted((x for x in row if counts[x]>=threshold), key=lambda x:(-counts[x],x)):
            if item not in node:
                node[item] = [0,{},item,None]
                headers[item].append(node[item])
            current = node[item]
            current[0] += 1
            if node is not tree:
                current[3] = parent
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


def vector(rows, minimum=1):
    return TfidfVectorizer(analyzer=list,min_df=minimum,dtype=np.float32).fit_transform(rows)


def alternatives(x,i,labels):
    scores = cosine_similarity(x[i:i+1],x)[0]
    return [(int(j),round(float(scores[j]),5)) for j in np.argsort(-scores,kind='stable') if j!=i and labels[j]==labels[i] and scores[j]>0][:6]


def test_groups(groups):
    h,p = kruskal(*(g['adet'] for _,g in groups))
    return dict(H=float(h),p=float(p),epsilon=max(0,float((h-len(groups)+1)/(sum(len(g) for _,g in groups)-len(groups)))))


def analyze(df):
    d = df[df.adet>=3].reset_index(drop=True)
    rows = d.inci.tolist()
    n = len(d)
    counts = Counter(x for row in rows for x in row)
    rules = kurallar(d.inci.explode().rename('kalem').reset_index(),'index',min_support=.03,min_confidence=0,max_oncul=1)
    fp = fp_pairs(rows,counts,int(np.ceil(.03*n)))
    if fp != {tuple(sorted((r.oncul,r.sonuc))):r.birlikte for r in rules.itertuples()}:
        raise ValueError('Algoritma sonuçları uyuşmuyor')
    x = vector(rows)
    km = KMeans(n_clusters=6,n_init=5,random_state=42).fit(x)
    sil = silhouette_score(x,km.labels_,sample_size=min(n,2000),random_state=42)
    common = vector(rows,30)
    iso = IsolationForest(n_estimators=100,contamination=.01,random_state=42).fit(common)
    scores = -iso.decision_function(common)
    vocab = sorted(counts)
    clusters = {}
    for j,c in enumerate(km.cluster_centers_):
        clusters[str(j+1)] = [int(sum(km.labels_==j)),[vocab[i] for i in c.argsort()[-4:][::-1]]]
    d['Küme'] = km.labels_+1
    d['Aykırılık'] = scores
    lab = d[d.sinif!='Belirsiz'].copy()
    cats = list(lab.groupby('sinif'))
    profiles = {}
    for k,g in cats:
        freq = Counter(i for row in g.inci for i in row)
        profiles[k] = [len(g),float(g.adet.median()),dict(freq.most_common(10))]
    groups = lab.inci.map(tuple).factorize()[0]
    y = lab.sinif.to_numpy()
    tr,te = next(StratifiedGroupKFold(5,shuffle=True,random_state=42).split(lab,y,groups))
    assert not set(groups[tr]) & set(groups[te])
    tf = TfidfVectorizer(analyzer=list,min_df=3,dtype=np.float32)
    rf = RandomForestClassifier(n_estimators=120,class_weight='balanced_subsample',random_state=42,n_jobs=2)
    rf.fit(tf.fit_transform(lab.inci.iloc[tr]),y[tr])
    pred = rf.predict(tf.transform(lab.inci.iloc[te]))
    brands = [(k,g) for k,g in d.groupby('marka') if k and len(g)>=30]
    means = np.vstack([np.asarray(x[g.index].mean(axis=0)) for _,g in brands])
    sim = cosine_similarity(means)
    pairs = sorted([(float(sim[i,j]),brands[i][0],brands[j][0]) for i,j in zip(*np.triu_indices(len(brands),1))],reverse=True)
    seed = next(i for i in lab.index if d.adet[i]>=12 and d.sinif[i]=='Saç')
    result = dict(n=n,freq=dict(counts.most_common(25)),fp=len(fp),sil=float(sil),clusters=clusters,
                  atypical=int(sum(scores>0)),profiles=profiles,cat_test=test_groups(cats),
                  brand_test=test_groups(brands),brands=len(brands),bn=sum(len(g) for _,g in brands),
                  pairs=pairs[:15],train=len(tr),test=len(te),classes=rf.classes_.tolist(),
                  base=float(np.mean(y[te]==Counter(y[tr]).most_common(1)[0][0])),
                  metrics=classification_report(y[te],pred,output_dict=True,zero_division=0),
                  matrix=confusion_matrix(y[te],pred,labels=rf.classes_).tolist(),
                  seed=int(seed),near=alternatives(x,seed,d.sinif.tolist()),repeated=int(d.inci.map(tuple).duplicated().sum()))
    df = df.join(d.set_index('barkod')[['Küme','Aykırılık']],on='barkod')
    return result,df,rules


def build(source=ROOT/'ham.db',target=DB):
    if not source.exists() and target.exists():
        source = target
    with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as con:
        meta = dict(con.execute('select * from meta'))
        df = pd.read_sql('select barkod,ad,marka,kategori,icerik from urun order by barkod',con).fillna('')
    if (meta['dosya_sha256'],meta['kaynak'],meta['indirme_tarihi'],len(df),df.barkod.nunique(),sum(df.icerik!='')) != (SHA,'Open Beauty Facts','2026-12-13',53896,53896,23514 if source==target else 23518):
        raise ValueError('Kesit doğrulanamadı')
    for col in [] if source==target else ['ad','marka','kategori','icerik']:
        df[col] = df[col].str.replace(r'(?i)\S*@\S*|https?://\S+|www\.\S+|(?:\+?\d[\s().-]*){10,}', ' ',regex=True).str.strip()
    df['kaynak'] = meta['kaynak']
    df['tarih'] = meta['indirme_tarihi']
    df['sinif'] = df.kategori.map(category)
    df['marka'] = df.marka.str.casefold().str.replace(r'\s+',' ',regex=True)
    df['inci'] = df.icerik.map(clean)
    df['adet'] = df.inci.map(len)
    with threadpool_limits(1):
        info,df,rules = analyze(df)
    df['inci'] = df.inci.map(lambda row:json.dumps(row,ensure_ascii=False))
    fd,name = tempfile.mkstemp(dir=target.parent)
    os.close(fd)
    try:
        with closing(sqlite3.connect(name)) as con:
            con.execute('create table meta(anahtar text primary key,deger text)')
            con.executemany('insert into meta values(?,?)',meta.items())
            df.to_sql('urun',con,index=False)
            rules.to_sql('kurallar',con,index=False)
            con.execute('create unique index kod on urun(barkod)')
            con.execute('create table sonuc(json text)')
            con.execute('insert into sonuc values(?)',(json.dumps(info,allow_nan=False),))
            con.commit()
            if con.execute('pragma integrity_check').fetchone()!=('ok',):
                raise ValueError('SQLite bütünlüğü')
        os.replace(name,target)
    finally:
        Path(name).unlink(missing_ok=True)
    print(info['n'],info['metrics']['accuracy'],info['sil'],info['fp'])


if __name__ == '__main__':
    build()
