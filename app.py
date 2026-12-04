"""DermaAI ana sayfa: gerçek müşteri verisiyle cilt bakımı analitiği.

Veri: Kaggle "Sephora Products and Skincare Reviews". Ham dosyalar sephora_hazirla.py ile
veri/sephora/ klasörüne özetlenir. Kendi mağaza verinizle analiz için sol menüdeki ikinci sayfayı kullanın.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

import analiz

KOK = Path(__file__).resolve().parent
VERI = KOK / "veri" / "sephora"
ICERIK_KURAL_CSV = KOK / "cilt_bakim_kurallari.csv"
KAGGLE_URL = "https://www.kaggle.com/datasets/nadyinky/sephora-products-and-skincare-reviews"

ILETISIM = {"lider": "Olgun Dağdelen", "eposta": "olgundagdelen46@gmail.com", "danisman": "Öğr. Gör. Ümit Bulut"}

st.set_page_config(page_title="DermaAI | Gerçek Müşteri Verisiyle Cilt Bakımı Analitiği", page_icon="🧴",
                   layout="wide", initial_sidebar_state="expanded")

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
    html, body, [class*="css"] { font-family: 'Inter', sans-serif !important; }
    .hero-box { background: linear-gradient(135deg, #0F766E 0%, #0D9488 55%, #14B8A6 100%); padding: 24px 28px; border-radius: 16px; color: white; margin-bottom: 18px; }
    .hero-title {font-size: 2.0rem; font-weight: 800; margin: 0 0 6px 0; color: #FFFFFF;}
    .hero-sub {font-size: 0.98rem; margin: 0; color: #E6FFFA;}
    .explain-box { background-color: #F0FDF4; border-left: 5px solid #16A34A; padding: 12px 16px; border-radius: 8px; color: #14532D; font-size: 0.92rem; margin-bottom: 16px; }
    .warn-box { background-color: #FFFBEB; border-left: 5px solid #D97706; padding: 10px 16px; border-radius: 8px; color: #78350F; font-size: 0.88rem; margin-bottom: 14px; }
    div[data-testid="stMetric"] { background-color: #FFFFFF; border: 1px solid #E2E8F0; border-top: 4px solid #0D9488; padding: 14px 16px; border-radius: 12px; }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="hero-box">
    <div class="hero-title">🧴 DermaAI: Gerçek Müşteri Verisiyle Cilt Bakımı Analitiği</div>
    <div class="hero-sub">Gerçek müşteri yorumlarından cilt tipi içgörüleri, müşteri segmentleri, cilt tepkisi takibi ve "bunu alan şunu da aldı" önerileri.</div>
</div>
""", unsafe_allow_html=True)

if not (VERI / "ozet.json").exists():
    st.warning("Gerçek veri henüz hazırlanmamış.")
    st.markdown(f"""
1. [Kaggle'dan Sephora veri setini]({KAGGLE_URL}) indirip bir klasöre açın.
2. `python sephora_hazirla.py <klasör>` komutunu çalıştırın. Özet dosyalar `veri/sephora/` klasörüne yazılır.
3. Sayfayı yenileyin.

Bu arada kendi mağaza verinizle çalışmak için sol menüden **Kendi Verinle Analiz** sayfasını açabilirsiniz.
""")
    st.stop()


@st.cache_data
def yukle():
    ozet = json.loads((VERI / "ozet.json").read_text(encoding="utf-8"))
    musteri = pd.read_csv(VERI / "musteriler.csv.gz", dtype={"author_id": str})
    urun = pd.read_csv(VERI / "urunler.csv.gz")
    kural = pd.read_csv(VERI / "kurallar.csv.gz")
    cilt = pd.read_csv(VERI / "cilt_tipi_kategori.csv")
    aylik = pd.read_csv(VERI / "aylik.csv", parse_dates=["Ay"])
    return ozet, musteri, urun, kural, cilt, aylik


@st.cache_data
def segmentle(musteri: pd.DataFrame, k: int = 4) -> pd.DataFrame:
    df = musteri.dropna(subset=["Toplam_Urun_Degeri_USD", "Son_Yorumdan_Gun", "Ort_Puan"]).copy()
    X = np.column_stack([np.log1p(df["Yorum_Sayisi"]), df["Son_Yorumdan_Gun"],
                         np.log1p(df["Toplam_Urun_Degeri_USD"]), df["Ort_Puan"]])
    olcek = StandardScaler().fit(X)
    Xs = olcek.transform(X)
    rng = np.random.default_rng(42)
    ornek = Xs[rng.choice(len(Xs), size=min(60_000, len(Xs)), replace=False)]
    model = KMeans(n_clusters=k, random_state=42, n_init=10).fit(ornek)
    df["Kume"] = model.predict(Xs)
    ozet = df.groupby("Kume").agg(deger=("Toplam_Urun_Degeri_USD", "mean"), gun=("Son_Yorumdan_Gun", "mean"),
                                   puan=("Ort_Puan", "mean"), yorum=("Yorum_Sayisi", "mean"))
    medyan_gun = df["Son_Yorumdan_Gun"].median()
    adlar = {}
    for sira, (kume, satir) in enumerate(ozet.sort_values("deger", ascending=False).iterrows()):
        deger = ["💎 En yüksek değerli", "🧴 Değerli", "🙂 Orta değerli", "🌱 Düşük değerli"][min(sira, 3)]
        aktiflik = "aktif" if satir["gun"] <= medyan_gun else "uzun süredir sessiz"
        memnun = ", memnuniyeti düşük" if satir["puan"] < 3.5 else ""
        adlar[kume] = f"{deger} ({aktiflik}{memnun})"
    df["Segment"] = df["Kume"].map(adlar)
    return df


ozet, musteri, urun, kural, cilt, aylik = yukle()

with st.sidebar:
    st.markdown(f"**📊 Veri kaynağı**\n\n[{ozet['kaynak']}]({KAGGLE_URL})")
    st.caption(f"{ozet['ilk_tarih']} – {ozet['son_tarih']} arası yorumlar • yalnız cilt bakımı ürünleri")
    kategoriler = sorted(urun["secondary_category"].dropna().unique())
    sec_kat = st.multiselect("Ürün kategorisi", kategoriler, default=kategoriler)
    st.divider()
    st.caption(f"👨‍💻 {ILETISIM['lider']} • {ILETISIM['eposta']}")
    st.caption(f"🎓 Danışman: {ILETISIM['danisman']}")

st.markdown(
    "<div class='warn-box'>ℹ️ <b>Gerçek veri:</b> Sayılar Sephora.com'daki gerçek müşteri yorumlarından hesaplanmıştır. "
    "Burada müşteri, yorum yazan kullanıcı demektir. Yorum, satın alma kaydının yerine kullanılan bir göstergedir; "
    "ciro ya da kâr verisi içermez.</div>", unsafe_allow_html=True)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Gerçek müşteri", f"{ozet['musteri']:,}".replace(",", "."))
k2.metric("Müşteri yorumu", f"{ozet['yorum']:,}".replace(",", "."))
k3.metric("Cilt bakım ürünü", f"{ozet['urun']:,}".replace(",", "."), delta=f"{ozet['marka']} marka", delta_color="off")
k4.metric("Ortalama puan", f"{ozet['ort_puan']:.2f} / 5", delta=f"%{ozet['tavsiye_orani'] * 100:.0f} tavsiye ediyor", delta_color="off")
k5.metric("Cilt tepkisi bildiren yorum", f"%{ozet['tepki_orani'] * 100:.1f}", delta="tahriş, yanma, sivilce vb.", delta_color="off")

tabs = st.tabs(["📈 Genel Bakış", "🧬 Cilt Tipleri", "🧴 Ürünler", "👥 Müşteri Segmentleri", "🧪 Apriori Önerileri", "🔬 İçerik Birliktelikleri"])

urun_f = urun[urun["secondary_category"].isin(sec_kat)]

# ------------------------------------------------------------------------------
with tabs[0]:
    g1, g2 = st.columns([1.5, 1])
    with g1:
        st.plotly_chart(px.line(aylik, x="Ay", y=["Yorum", "Aktif_Musteri"], title="Aylık yorum ve aktif müşteri sayısı"),
                        use_container_width=True)
    with g2:
        pd_df = pd.DataFrame({"Puan": list(ozet["puan_dagilimi"].keys()), "Yorum": list(ozet["puan_dagilimi"].values())})
        st.plotly_chart(px.bar(pd_df, x="Puan", y="Yorum", title="Puan dağılımı", color_discrete_sequence=["#0D9488"]),
                        use_container_width=True)
    dagilim = musteri["Yorum_Sayisi"].clip(upper=20).value_counts().sort_index().rename_axis("Yorum").reset_index(name="Müşteri")
    dagilim["Yorum"] = dagilim["Yorum"].astype(int).astype(str).replace({"20": "20+"})
    st.plotly_chart(px.bar(dagilim, x="Yorum", y="Müşteri", title="Müşteri başına yorum sayısı (sadakat göstergesi)",
                           color_discrete_sequence=["#14B8A6"]), use_container_width=True)
    st.caption(f"{ozet['coklu_urun_musteri']:,} müşteri birden fazla ürün hakkında yorum yazmış; Apriori önerileri bu müşterilerden çıkarılır.")

# ------------------------------------------------------------------------------
with tabs[1]:
    st.markdown("<div class='explain-box'>Müşterilerin kendi beyan ettiği cilt tipine göre memnuniyet ve cilt tepkisi oranları. "
                "Satıcı için anlamı şudur: hangi kategoriyi hangi cilt tipine önermeli, hangisinde uyarı göstermeli.</div>",
                unsafe_allow_html=True)
    c1, c2 = st.columns([1, 1.6])
    with c1:
        ct = pd.DataFrame({"Cilt tipi": list(ozet["cilt_tipi_dagilimi"].keys()), "Müşteri": list(ozet["cilt_tipi_dagilimi"].values())})
        st.plotly_chart(px.pie(ct, names="Cilt tipi", values="Müşteri", hole=0.45, title="Müşterilerin cilt tipi"), use_container_width=True)
    with c2:
        min_yorum = st.slider("Hücre için en az yorum", 50, 2000, 300, step=50)
        kat = (cilt[cilt["secondary_category"].isin(sec_kat)]
               .assign(agirlikli_puan=lambda d: d["Ort_Puan"] * d["Yorum"], agirlikli_tepki=lambda d: d["Tepki_Orani"] * d["Yorum"])
               .groupby(["skin_type", "secondary_category"])[["Yorum", "agirlikli_puan", "agirlikli_tepki"]].sum().reset_index())
        kat = kat[kat["Yorum"] >= min_yorum]
        kat["Ort_Puan"] = kat["agirlikli_puan"] / kat["Yorum"]
        kat["Tepki_%"] = kat["agirlikli_tepki"] / kat["Yorum"] * 100
        metrik = st.radio("Gösterilen", ["Ort_Puan", "Tepki_%"], horizontal=True,
                          format_func=lambda x: "Ortalama puan" if x == "Ort_Puan" else "Cilt tepkisi oranı (%)")
        pivot = kat.pivot(index="skin_type", columns="secondary_category", values=metrik).round(2)
        st.plotly_chart(px.imshow(pivot, text_auto=True, aspect="auto",
                                  color_continuous_scale="Teal" if metrik == "Ort_Puan" else "OrRd",
                                  title="Cilt tipi × kategori"), use_container_width=True)

# ------------------------------------------------------------------------------
with tabs[2]:
    min_u = st.slider("Ürün için en az yorum", 20, 2000, 200, step=20)
    uf = urun_f[urun_f["Yorum_Veri_Sayisi"].fillna(0) >= min_u]
    st.caption(f"{len(uf)} ürün gösteriliyor")
    st.plotly_chart(px.scatter(uf, x="price_usd", y="Ort_Puan_Yorum", size="Yorum_Veri_Sayisi", color="secondary_category",
                               hover_name="Urun", log_x=True, title="Fiyat (USD) × müşteri puanı (balon = yorum sayısı)"),
                    use_container_width=True)
    u1, u2 = st.columns(2)
    goster = ["Urun", "secondary_category", "price_usd", "Yorum_Veri_Sayisi", "Ort_Puan_Yorum", "Tavsiye_Orani", "Tepki_Orani"]
    with u1:
        st.markdown("#### ⭐ En çok tavsiye edilenler")
        st.dataframe(uf.sort_values(["Tavsiye_Orani", "Yorum_Veri_Sayisi"], ascending=False)[goster].head(25), use_container_width=True, height=420)
    with u2:
        st.markdown("#### ⚠️ Cilt tepkisi en sık bildirilenler")
        st.dataframe(uf.sort_values("Tepki_Orani", ascending=False)[goster].head(25), use_container_width=True, height=420)
    st.caption("Cilt tepkisi oranı yorumlarda geçen 'irritation, burning, broke me out, rash, itchy' gibi ifadelerden hesaplanır; "
               "tıbbi bir değerlendirme değildir.")

# ------------------------------------------------------------------------------
with tabs[3]:
    seg = segmentle(musteri)
    st.markdown("<div class='explain-box'>Müşteriler yorum sayısı, son yorumdan geçen süre, yorumladıkları ürünlerin toplam liste değeri "
                "ve verdikleri ortalama puana göre K-Means ile 4 gruba ayrılır.</div>", unsafe_allow_html=True)
    s1, s2 = st.columns(2)
    with s1:
        ornek = seg.sample(min(6000, len(seg)), random_state=1)
        st.plotly_chart(px.scatter(ornek, x="Son_Yorumdan_Gun", y="Toplam_Urun_Degeri_USD", color="Segment", log_y=True,
                                   opacity=0.6, title="Son yorumdan geçen gün × toplam ürün değeri (örneklem)"),
                        use_container_width=True)
    with s2:
        st.plotly_chart(px.pie(seg, names="Segment", hole=0.4, title="Müşteri dağılımı"), use_container_width=True)
    st.dataframe(seg.groupby("Segment").agg(
        Musteri=("author_id", "count"), Ort_Yorum=("Yorum_Sayisi", "mean"), Ort_Son_Yorum_Gun=("Son_Yorumdan_Gun", "mean"),
        Ort_Toplam_Deger_USD=("Toplam_Urun_Degeri_USD", "mean"), Ort_Puan=("Ort_Puan", "mean"),
        Tavsiye_Orani=("Tavsiye_Orani", "mean")).round(2), use_container_width=True)

# ------------------------------------------------------------------------------
with tabs[4]:
    st.markdown(f"""<div class='explain-box'>Aynı müşterinin yorum yazdığı ürünlerden hesaplanan birliktelik kuralları
    ({ozet['coklu_urun_musteri']:,} müşteri, en az {ozet['min_ortak']} ortak müşteri).
    <b>Lift</b> 1'in üzerindeyse iki ürün tesadüften daha sık birlikte tercih ediliyordur.</div>""", unsafe_allow_html=True)
    f1, f2, f3 = st.columns(3)
    min_conf = f1.slider("Minimum confidence", 0.0, 0.5, 0.05, step=0.01)
    min_lift = f2.slider("Minimum lift", 1.0, 20.0, 2.0, step=0.5)
    min_ortak = f3.slider("En az ortak müşteri", int(ozet["min_ortak"]), 500, int(ozet["min_ortak"]), step=5)
    kf = kural[(kural["Confidence"] >= min_conf) & (kural["Lift"] >= min_lift) & (kural["Birlikte_Musteri"] >= min_ortak)]
    kf = kf[kf["Oncul_ID"].isin(urun_f["product_id"]) & kf["Sonuc_ID"].isin(urun_f["product_id"])]
    st.caption(f"{len(kf):,} kural")
    if kf.empty:
        st.info("Bu eşiklerle kural yok; değerleri düşürün.")
    else:
        a1, a2 = st.columns([1, 1.2])
        with a1:
            secenek = kf.groupby("Oncul")["Birlikte_Musteri"].sum().sort_values(ascending=False).index.tolist()
            secilen = st.selectbox("🛒 Müşterinin baktığı ürün", secenek)
            for _, r in kf[kf["Oncul"] == secilen].sort_values("Lift", ascending=False).head(5).iterrows():
                st.success(f"**{r['Sonuc']}**\n\nGüven %{r['Confidence'] * 100:.1f} • Lift {r['Lift']:.1f} • "
                           f"{int(r['Birlikte_Musteri'])} ortak müşteri")
        with a2:
            st.plotly_chart(px.scatter(kf.head(3000), x="Support", y="Confidence", size="Lift", color="Lift",
                                       hover_data=["Oncul", "Sonuc", "Birlikte_Musteri"], color_continuous_scale="Teal",
                                       title="Kural haritası (en güçlü 3.000)"), use_container_width=True)
        st.dataframe(kf[["Oncul", "Sonuc", "Birlikte_Musteri", "Support", "Confidence", "Lift"]].head(2000), use_container_width=True)

# ------------------------------------------------------------------------------
with tabs[5]:
    ik = analiz.icerik_kurallarini_yukle(ICERIK_KURAL_CSV)
    st.markdown("<div class='explain-box'>Ürünlerin içerik listelerinden (INCI) çıkarılan birliktelikler. Kuralların çoğu "
                "<b>parfüm alerjenleri</b> arasındadır. Örneğin linalool olan bir üründe limonene de büyük olasılıkla bulunur. "
                "Bu bilgi, parfüme hassas müşterilere alerjen uyarısı göstermek için kullanılabilir.</div>", unsafe_allow_html=True)
    ara = st.text_input("İçerik ara (ör. glycerin, linalool)")
    gor = ik if not ara else ik[ik["Oncul_Metin"].str.contains(ara.lower(), regex=False) | ik["Sonuc_Metin"].str.contains(ara.lower(), regex=False)]
    st.dataframe(gor[["Oncul_Metin", "Sonuc_Metin", "Sonuc_Grubu", "support", "confidence", "lift"]]
                 .rename(columns={"Oncul_Metin": "İçerik varsa", "Sonuc_Metin": "Bu da var", "Sonuc_Grubu": "Grup"}),
                 use_container_width=True, height=420)
