import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st
from bs4 import BeautifulSoup
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

import analiz

KOK = Path(__file__).parent
DEMO_URUN_CSV = KOK / "veri" / "demo_urunler.csv"
ICERIK_KURAL_CSV = KOK / "cilt_bakim_kurallari.csv"

# İletişim bilgileri tek yerde: değiştirmek ya da gizlemek için burayı düzenleyin
ILETISIM = {
    "lider": "Olgun Dağdelen",
    "eposta": "olgundagdelen46@gmail.com",
    "telefon": "+90 543 932 23 72",
    "whatsapp": "905439322372",
    "danisman": "Öğr. Gör. Ümit Bulut",
    "ekip": ["Olgun Dağdelen", "Ahmet Emek", "İbrahim Taştekin", "Emir Kıdrez"],
}

st.set_page_config(
    page_title="DermaAI | Cilt Bakımı Satış, Kâr & Apriori Analitiği",
    page_icon="🧴",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ==============================================================================
# TASARIM
# ==============================================================================
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
    html, body, [class*="css"] { font-family: 'Inter', sans-serif !important; }
    .hero-box {
        background: linear-gradient(135deg, #0F766E 0%, #0D9488 55%, #14B8A6 100%);
        padding: 24px 28px; border-radius: 16px; color: white; margin-bottom: 20px;
        box-shadow: 0 8px 20px rgba(13, 148, 136, 0.2);
    }
    .hero-title {font-size: 2.0rem; font-weight: 800; margin: 0 0 6px 0; color: #FFFFFF;}
    .hero-sub {font-size: 0.98rem; margin: 0 0 14px 0; color: #E6FFFA; font-weight: 400;}
    .contact-bar { display: flex; flex-wrap: wrap; gap: 10px; padding-top: 12px; border-top: 1px solid rgba(255,255,255,0.25); }
    .badge-pill { background: rgba(255,255,255,0.18); color: #FFFFFF !important; padding: 5px 13px; border-radius: 20px; font-size: 0.84rem; font-weight: 600; text-decoration: none !important; }
    .explain-box { background-color: #F0FDF4; border-left: 5px solid #16A34A; padding: 12px 16px; border-radius: 8px; color: #14532D; font-size: 0.92rem; margin-bottom: 16px; }
    .warn-box { background-color: #FFFBEB; border-left: 5px solid #D97706; padding: 10px 16px; border-radius: 8px; color: #78350F; font-size: 0.88rem; margin-bottom: 14px; }
    div[data-testid="stMetric"] { background-color: #FFFFFF; border: 1px solid #E2E8F0; border-top: 4px solid #0D9488; padding: 14px 16px; border-radius: 12px; box-shadow: 0 2px 8px rgba(0,0,0,0.04); }
</style>
""", unsafe_allow_html=True)

st.markdown(f"""
<div class="hero-box">
    <div class="hero-title">🧴 DermaAI: Cilt Bakımı Satış, Kâr & Ürün Tavsiye Analitiği</div>
    <div class="hero-sub">
        Kendi ürün ve sipariş verinizi yükleyin; kâr, stok, müşteri segmenti ve "birlikte alınan ürün" (Apriori) önerilerini tek panelde görün.
    </div>
    <div class="contact-bar">
        <span class="badge-pill">👨‍💻 {ILETISIM['lider']}</span>
        <a class="badge-pill" href="mailto:{ILETISIM['eposta']}">📧 {ILETISIM['eposta']}</a>
        <a class="badge-pill" href="https://wa.me/{ILETISIM['whatsapp']}" target="_blank">💬 WhatsApp</a>
        <span class="badge-pill">🎓 Danışman: {ILETISIM['danisman']}</span>
    </div>
</div>
""", unsafe_allow_html=True)

# ==============================================================================
# VERİ YÜKLEME
# ==============================================================================
ZORUNLU_URUN_KOLONLARI = ["Urun_Kodu", "Marka", "Urun_Adi", "Alt_Kategori", "Temel_Ihtiyac",
                          "Fiyat_TL", "Maliyet_Orani", "Stok", "Aylik_Satis_Adedi"]
OPSIYONEL_URUN_KOLONLARI = {"Ana_Icerik": "-", "Hedef_Cilt_Tipi": "-", "Puan": np.nan, "Yorum_Sayisi": 0}


def urunleri_hazirla(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    eksik = [k for k in ZORUNLU_URUN_KOLONLARI if k not in df.columns]
    if eksik:
        raise ValueError("Ürün dosyasında eksik kolon(lar): " + ", ".join(eksik))
    for kolon, varsayilan in OPSIYONEL_URUN_KOLONLARI.items():
        if kolon not in df.columns:
            df[kolon] = varsayilan
    for kolon in ["Fiyat_TL", "Maliyet_Orani", "Stok", "Aylik_Satis_Adedi"]:
        df[kolon] = pd.to_numeric(df[kolon], errors="coerce")
    df = df.dropna(subset=["Fiyat_TL", "Maliyet_Orani", "Stok", "Aylik_Satis_Adedi"])
    if df["Maliyet_Orani"].gt(1).any():  # Yüzde olarak girildiyse (ör. 55) orana çevir
        df.loc[df["Maliyet_Orani"] > 1, "Maliyet_Orani"] /= 100.0

    df["Birim_Maliyet_TL"] = np.round(df["Fiyat_TL"] * df["Maliyet_Orani"], 2)
    df["Birim_Brut_Kar_TL"] = np.round(df["Fiyat_TL"] - df["Birim_Maliyet_TL"], 2)
    df["Kar_Marji_Yuzde"] = np.round((1.0 - df["Maliyet_Orani"]) * 100, 1)
    df["Toplam_Satis_Cirosu_TL"] = np.round(df["Fiyat_TL"] * df["Aylik_Satis_Adedi"], 2)
    df["Toplam_Brut_Kar_TL"] = np.round(df["Birim_Brut_Kar_TL"] * df["Aylik_Satis_Adedi"], 2)
    df["Gunluk_Satis_Adedi"] = np.round(df["Aylik_Satis_Adedi"] / 30.0, 2)
    df["Tahmini_Stok_Bitme_Gun"] = np.round(df["Stok"] / df["Gunluk_Satis_Adedi"].replace(0, np.nan), 1)
    return df.reset_index(drop=True)


@st.cache_data
def demo_urunleri_oku() -> pd.DataFrame:
    return pd.read_csv(DEMO_URUN_CSV)


@st.cache_data
def icerik_kurallari() -> pd.DataFrame:
    return analiz.icerik_kurallarini_yukle(ICERIK_KURAL_CSV)


@st.cache_data
def demo_siparisler(urunler: pd.DataFrame) -> pd.DataFrame:
    return analiz.demo_siparisleri_uret(urunler)


@st.cache_data
def sepet_kurallarini_hesapla(siparisler: pd.DataFrame, min_support: float, min_conf: float) -> pd.DataFrame:
    return analiz.sepet_kurallari(siparisler, min_support=min_support, min_confidence=min_conf)


@st.cache_data
def demo_musterileri_uret(n_customers: int = 650):
    """Sentetik müşteri verisi (demo). Gerçek müşteri verisi yüklenene kadar kullanılır."""
    rng = np.random.default_rng(42)
    cilt_tipleri = ["Yağlı ve Akneye Eğilimli", "Kuru ve Nem Kaybı Yaşayan", "Karma ve T-Bölgesi Yağlı", "Hassas ve Kızarık", "Leke ve Gözenek Sorunlu"]
    cilt_ihtiyaclari = ["Akne & Sivilce Karşıtı", "Gözenek & Siyah Nokta", "Yoğun Nem & Bariyer Onarımı",
                        "Leke Karşıtı & Aydınlatma", "Yaşlanma & İnce Çizgi (Anti-Aging)", "Kızarıklık & Hassasiyet Yatıştırma"]
    aktif_icerik_tercihi = {
        "Akne & Sivilce Karşıtı": "Salicylic Acid (BHA) & Zinc",
        "Gözenek & Siyah Nokta": "Niacinamide %5-%10",
        "Yoğun Nem & Bariyer Onarımı": "Hyaluronic Acid & Ceramides",
        "Leke Karşıtı & Aydınlatma": "Vitamin C & Arbutin + SPF 50+",
        "Yaşlanma & İnce Çizgi (Anti-Aging)": "Retinol & Peptides",
        "Kızarıklık & Hassasiyet Yatıştırma": "Centella Asiatica & Panthenol B5",
    }
    rutin_adimlari = ["1-2 Adım (Temizleyici + Krem)", "3-4 Adım (Temizleyici + Serum + Krem + SPF)", "5+ Adım (Tonik + Çift Serum + Krem + SPF)"]

    ihtiyac = rng.choice(cilt_ihtiyaclari, size=n_customers, p=[0.25, 0.22, 0.20, 0.14, 0.10, 0.09])
    df_c = pd.DataFrame({
        "Musteri_ID": [f"DERMA-{1000 + i}" for i in range(n_customers)],
        "Cilt_Tipi": rng.choice(cilt_tipleri, size=n_customers, p=[0.32, 0.24, 0.20, 0.12, 0.12]),
        "Cilt_Ihtiyaci": ihtiyac,
        "Tercih_Edilen_Icerik": [aktif_icerik_tercihi[k] for k in ihtiyac],
        "Bakim_Rutini": rng.choice(rutin_adimlari, size=n_customers, p=[0.30, 0.48, 0.22]),
        "Gunluk_Aktif_Sure_Dk": np.round(rng.gamma(shape=2.6, scale=7.5, size=n_customers), 1),
        "Incelenen_Urun_Sayisi": rng.integers(2, 28, size=n_customers),
        "Alisveris_Sikligi_Yillik": rng.integers(1, 24, size=n_customers),
        "Son_Alisveris_Gun_Once": rng.integers(1, 150, size=n_customers),
        "Musteri_Memnuniyet_Skoru": np.round(rng.uniform(72, 99, size=n_customers), 1),
    })

    # Ön eleme gösterimi için kasıtlı olarak eksik ve aykırı değer eklenir
    df_c["Ham_Aktif_Sure_Dk"] = df_c["Gunluk_Aktif_Sure_Dk"].copy()
    df_c.loc[rng.choice(n_customers, 18, replace=False), "Gunluk_Aktif_Sure_Dk"] = np.nan
    aykiri = rng.choice(n_customers, 8, replace=False)
    df_c.loc[aykiri, "Gunluk_Aktif_Sure_Dk"] = rng.uniform(110, 190, 8)
    df_c.loc[aykiri, "Ham_Aktif_Sure_Dk"] = df_c.loc[aykiri, "Gunluk_Aktif_Sure_Dk"]

    eksik_sayisi = int(df_c["Gunluk_Aktif_Sure_Dk"].isnull().sum())
    df_c["Gunluk_Aktif_Sure_Dk"] = df_c["Gunluk_Aktif_Sure_Dk"].fillna(df_c["Gunluk_Aktif_Sure_Dk"].median())
    q1, q3 = df_c["Gunluk_Aktif_Sure_Dk"].quantile([0.25, 0.75])
    ust_sinir = round(q3 + 1.5 * (q3 - q1), 1)
    aykiri_sayisi = int((df_c["Gunluk_Aktif_Sure_Dk"] > ust_sinir).sum())
    df_c["Gunluk_Aktif_Sure_Dk"] = np.clip(df_c["Gunluk_Aktif_Sure_Dk"], 2.0, ust_sinir)

    ek_tutar = df_c["Cilt_Ihtiyaci"].map({
        "Yaşlanma & İnce Çizgi (Anti-Aging)": 480.0, "Leke Karşıtı & Aydınlatma": 350.0,
        "Akne & Sivilce Karşıtı": 220.0, "Yoğun Nem & Bariyer Onarımı": 190.0,
        "Kızarıklık & Hassasiyet Yatıştırma": 260.0, "Gözenek & Siyah Nokta": 160.0,
    })
    df_c["Cilt_Bakim_Harcamasi_TL"] = np.clip(np.round(
        280.0 + ek_tutar + df_c["Gunluk_Aktif_Sure_Dk"] * 68.5 + df_c["Incelenen_Urun_Sayisi"] * 45.0
        + df_c["Alisveris_Sikligi_Yillik"] * 85.0 + rng.normal(0, 220, n_customers), 2), 250, None)
    df_c["Gelecek_Kampanya_Harcamasi_TL"] = np.clip(np.round(
        df_c["Cilt_Bakim_Harcamasi_TL"] * 0.45 + df_c["Gunluk_Aktif_Sure_Dk"] * 40.0
        + df_c["Alisveris_Sikligi_Yillik"] * 55.0 - df_c["Son_Alisveris_Gun_Once"] * 3.5
        + rng.normal(150, 90, n_customers), 2), 200, None)

    feats = ["Gunluk_Aktif_Sure_Dk", "Son_Alisveris_Gun_Once", "Alisveris_Sikligi_Yillik", "Cilt_Bakim_Harcamasi_TL"]
    scaled = StandardScaler().fit_transform(df_c[feats])
    df_c["Cluster"] = KMeans(n_clusters=4, random_state=42, n_init=10).fit_predict(scaled)
    order = df_c.groupby("Cluster")["Cilt_Bakim_Harcamasi_TL"].mean().sort_values(ascending=False).index
    seg_names = {
        order[0]: "💎 Cilt Bakım Tutkunları (Yüksek Harcama)",
        order[1]: "🧴 Düzenli Bakım Yapanlar",
        order[2]: "🔍 İçerik Araştıranlar (Çok İnceler, Az Alır)",
        order[3]: "⚠️ Kayıp Riski Olanlar",
    }
    df_c["Segment"] = df_c["Cluster"].map(seg_names)
    return df_c, {"eksik": eksik_sayisi, "aykiri": aykiri_sayisi, "ust_sinir": ust_sinir}


@st.cache_resource
def kampanya_modeli_egit(df: pd.DataFrame):
    X_kol = ["Gunluk_Aktif_Sure_Dk", "Incelenen_Urun_Sayisi", "Alisveris_Sikligi_Yillik", "Son_Alisveris_Gun_Once", "Cilt_Bakim_Harcamasi_TL"]
    X_tr, X_te, y_tr, y_te = train_test_split(df[X_kol], df["Gelecek_Kampanya_Harcamasi_TL"], test_size=0.25, random_state=42)
    model = RandomForestRegressor(n_estimators=200, random_state=42, min_samples_leaf=3)
    model.fit(X_tr, y_tr)
    return model, X_kol, float(r2_score(y_te, model.predict(X_te)))


# ==============================================================================
# YAN MENÜ
# ==============================================================================
with st.sidebar:
    st.markdown(f"""
    <div style="background:#F0FDF4; border:1px solid #BBF7D0; border-left:4px solid #0D9488; padding:14px; border-radius:10px; margin-bottom:15px;">
        <b style="color:#0F766E;">👨‍💻 Proje Lideri & Geliştirici</b><br>
        <span style="font-size:1.05rem; font-weight:700; color:#111827;">{ILETISIM['lider']}</span><br>
        <small>📧 <a href="mailto:{ILETISIM['eposta']}">{ILETISIM['eposta']}</a></small><br>
        <small>📞 <a href="tel:{ILETISIM['telefon'].replace(' ', '')}">{ILETISIM['telefon']}</a></small>
    </div>
    """, unsafe_allow_html=True)

    st.subheader("📂 Veri Kaynağı")
    urun_dosyasi = st.file_uploader("Ürün kataloğu (CSV)", type="csv",
                                    help="Zorunlu kolonlar: " + ", ".join(ZORUNLU_URUN_KOLONLARI))
    siparis_dosyasi = st.file_uploader("Sipariş satırları (CSV)", type="csv",
                                       help="Her satır bir siparişteki bir ürün. Kolonlar: Siparis_ID, Urun")
    st.download_button("📄 Ürün şablonunu indir", data=DEMO_URUN_CSV.read_bytes(),
                       file_name="urun_sablonu.csv", mime="text/csv", use_container_width=True)

    urun_kaynagi = "demo"
    df_products = urunleri_hazirla(demo_urunleri_oku())
    if urun_dosyasi is not None:
        try:
            df_products = urunleri_hazirla(pd.read_csv(urun_dosyasi))
            urun_kaynagi = "yuklenen"
        except Exception as e:
            st.error(f"Ürün dosyası okunamadı: {e}")

    siparis_kaynagi = "demo"
    df_orders = None
    if siparis_dosyasi is not None:
        try:
            yuklenen = pd.read_csv(siparis_dosyasi)
            if not {"Siparis_ID", "Urun"} <= set(yuklenen.columns):
                raise ValueError("Siparis_ID ve Urun kolonları gerekli.")
            df_orders = yuklenen
            siparis_kaynagi = "yuklenen"
        except Exception as e:
            st.error(f"Sipariş dosyası okunamadı: {e}")
    if df_orders is None:
        if urun_kaynagi == "demo":
            df_orders = demo_siparisler(demo_urunleri_oku())
        else:
            df_orders = analiz.demo_siparisleri_uret(df_products)

    stok_esik = st.slider("Kritik stok eşiği (gün)", 3, 30, 7)
    df_products["Stok_Durumu"] = np.where(df_products["Tahmini_Stok_Bitme_Gun"] < stok_esik,
                                          "🚨 Kritik Stok (Sipariş Ver)", "✅ Stok Yeterli")

    df_cust_all, etl_info = demo_musterileri_uret()
    st.subheader("🧴 Müşteri Filtreleri")
    secili_cilt = st.multiselect("Cilt tipi", options=df_cust_all["Cilt_Tipi"].unique(), default=df_cust_all["Cilt_Tipi"].unique())
    secili_ihtiyac = st.multiselect("Cilt ihtiyacı", options=df_cust_all["Cilt_Ihtiyaci"].unique(), default=df_cust_all["Cilt_Ihtiyaci"].unique())
    df_cust = df_cust_all[df_cust_all["Cilt_Tipi"].isin(secili_cilt) & df_cust_all["Cilt_Ihtiyaci"].isin(secili_ihtiyac)]

    st.download_button("📥 Filtrelenmiş müşteri verisi (CSV)", data=df_cust.to_csv(index=False).encode("utf-8"),
                       file_name="cilt_bakimi_musteri_verisi.csv", mime="text/csv", use_container_width=True)

    st.divider()
    st.markdown("**👥 Proje Ekibi**")
    st.caption(" • ".join(ILETISIM["ekip"]))
    st.caption(f"🎓 Danışman: {ILETISIM['danisman']}")

# Demo uyarısı
demo_parcalar = []
if urun_kaynagi == "demo":
    demo_parcalar.append("ürün satış/maliyet rakamları")
if siparis_kaynagi == "demo":
    demo_parcalar.append("siparişler")
demo_parcalar.append("müşteri profilleri")
st.markdown(
    f"<div class='warn-box'>ℹ️ <b>Demo modu:</b> {', '.join(demo_parcalar)} örnek amaçlı sentetik veridir; "
    "markaların gerçek satış, maliyet veya kâr rakamlarını yansıtmaz. Kendi verinizi sol menüden yükleyebilirsiniz.</div>",
    unsafe_allow_html=True,
)

if df_products.empty:
    st.error("Ürün verisi boş. Lütfen geçerli bir CSV yükleyin.")
    st.stop()

# ==============================================================================
# ÜST ÖZET KARTLARI
# ==============================================================================
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Ürün (SKU)", f"{len(df_products)}", delta=f"{df_products['Temel_Ihtiyac'].nunique()} cilt ihtiyacı", delta_color="off")
k2.metric("Analiz Edilen Müşteri", f"{len(df_cust)}", delta=f"{etl_info['eksik'] + etl_info['aykiri']} hatalı kayıt temizlendi", delta_color="off")
k3.metric("Aylık Ciro", f"₺{df_products['Toplam_Satis_Cirosu_TL'].sum():,.0f}", delta=f"{int(df_products['Aylik_Satis_Adedi'].sum()):,} adet", delta_color="off")
k4.metric("Aylık Brüt Kâr", f"₺{df_products['Toplam_Brut_Kar_TL'].sum():,.0f}",
          delta=f"%{df_products['Toplam_Brut_Kar_TL'].sum() / df_products['Toplam_Satis_Cirosu_TL'].sum() * 100:.1f} ağırlıklı marj", delta_color="off")
k5.metric("Sipariş Sayısı", f"{df_orders['Siparis_ID'].nunique():,}",
          delta=f"ort. {df_orders.groupby('Siparis_ID').size().mean():.2f} ürün/sepet", delta_color="off")

st.write("")

tabs = st.tabs([
    "📋 1. Veri & Ön Eleme",
    "🎯 2. Cilt İhtiyaçları",
    "💰 3. Kâr & Satış",
    "🧴 4. Müşteri Segmentleri",
    "📈 5. Regresyon & Korelasyon",
    "🧪 6. Apriori Öneri Motoru",
    "💡 7. Rutin & Kampanya Tahmini",
    "💬 8. Yorumlar & Stok",
])

# ------------------------------------------------------------------------------
# SEKME 1: VERİ & ÖN ELEME
# ------------------------------------------------------------------------------
with tabs[0]:
    st.subheader("📋 Ürün Kataloğu ve Veri Ön Eleme")
    st.markdown("""
    <div class="explain-box">
        <b>💡 Bu bölüm ne yapıyor?</b><br>
        1. Yüklenen (ya da demo) ürün kataloğunu doğrular; maliyet, brüt kâr ve stok bitiş süresini hesaplar.<br>
        2. Müşteri verisindeki eksik değerleri medyanla doldurur, aşırı uç değerleri <b>IQR yöntemiyle</b> sınırlar.
    </div>
    """, unsafe_allow_html=True)

    c1, c2 = st.columns([1.35, 1])
    with c1:
        st.markdown(f"#### 🧴 Ürün Kataloğu ({'yüklenen dosya' if urun_kaynagi == 'yuklenen' else 'demo'})")
        st.dataframe(df_products, use_container_width=True, height=310)
    with c2:
        st.markdown("#### 🧹 Ön Eleme Özeti")
        st.success(
            f"- **{etl_info['eksik']}** eksik (`NaN`) süre değeri medyanla dolduruldu.\n"
            f"- **{etl_info['aykiri']}** aşırı uç değer IQR üst sınırına (**{etl_info['ust_sinir']} dk**) çekildi."
        )
        with st.expander("🕷️ Web sayfası tarama (deneysel)"):
            st.caption("Girilen sayfanın başlığını ve ürün benzeri başlıklarını çeker. Birçok e-ticaret sitesi bot erişimini engeller; "
                       "tarama yapmadan önce sitenin kullanım koşullarını ve robots.txt dosyasını kontrol edin.")
            hedef_site = st.text_input("Sayfa URL'si", value="https://books.toscrape.com/")
            if st.button("Sayfayı tara"):
                try:
                    r = requests.get(hedef_site, headers={"User-Agent": "DermaAI-Analytics/1.0"}, timeout=8)
                    r.raise_for_status()
                    soup = BeautifulSoup(r.text, "html.parser")
                    basliklar = [h.get_text(" ", strip=True) for h in soup.select("h1, h2, h3, h4")][:30]
                    st.write(f"**Başlık:** {soup.title.string.strip() if soup.title and soup.title.string else '-'}")
                    st.write(f"HTTP {r.status_code} • {len(soup.find_all('a'))} bağlantı • {len(basliklar)} başlık")
                    if basliklar:
                        st.dataframe(pd.DataFrame({"Başlık": basliklar}), use_container_width=True)
                except Exception as e:
                    st.error(f"Sayfa çekilemedi: {e}")

    g1, g2 = st.columns(2)
    with g1:
        st.plotly_chart(px.box(df_cust, x="Cilt_Tipi", y="Ham_Aktif_Sure_Dk", color="Cilt_Tipi",
                               title="Ön eleme ÖNCESİ (uç değerler var)"), use_container_width=True)
    with g2:
        st.plotly_chart(px.box(df_cust, x="Cilt_Tipi", y="Gunluk_Aktif_Sure_Dk", color="Cilt_Tipi",
                               title="IQR ön eleme SONRASI"), use_container_width=True)

# ------------------------------------------------------------------------------
# SEKME 2: CİLT İHTİYAÇLARI
# ------------------------------------------------------------------------------
with tabs[1]:
    st.subheader("🎯 Cilt İhtiyacına Göre Harcama, İçerik Tercihi ve Memnuniyet")
    if df_cust.empty:
        st.info("Seçili filtrelerle müşteri kalmadı.")
    else:
        ih1, ih2 = st.columns(2)
        with ih1:
            st.plotly_chart(px.sunburst(df_cust, path=["Cilt_Ihtiyaci", "Tercih_Edilen_Icerik"], values="Cilt_Bakim_Harcamasi_TL",
                                        color="Cilt_Ihtiyaci", title="Cilt ihtiyacı → tercih edilen aktif içerik (harcama payı)"),
                            use_container_width=True)
        with ih2:
            ozet = df_cust.groupby("Cilt_Ihtiyaci", as_index=False).agg(
                Ortalama_Harcama_TL=("Cilt_Bakim_Harcamasi_TL", "mean"),
                Musteri_Sayisi=("Musteri_ID", "count"),
                Ort_Memnuniyet=("Musteri_Memnuniyet_Skoru", "mean"),
            ).sort_values("Ortalama_Harcama_TL")
            st.plotly_chart(px.bar(ozet, x="Ortalama_Harcama_TL", y="Cilt_Ihtiyaci", orientation="h", color="Ort_Memnuniyet",
                                   text_auto=".0f", color_continuous_scale="Tealgrn",
                                   title="İhtiyaca göre ortalama yıllık harcama (TL) ve memnuniyet"), use_container_width=True)
        ih3, ih4 = st.columns(2)
        with ih3:
            st.plotly_chart(px.imshow(pd.crosstab(df_cust["Cilt_Tipi"], df_cust["Cilt_Ihtiyaci"]), text_auto=True, aspect="auto",
                                      color_continuous_scale="Mint", title="Cilt tipi × cilt ihtiyacı (kişi sayısı)"),
                            use_container_width=True)
        with ih4:
            st.plotly_chart(px.box(df_cust, x="Cilt_Ihtiyaci", y="Gunluk_Aktif_Sure_Dk", color="Cilt_Ihtiyaci",
                                   title="İhtiyaca göre sitede günlük geçirilen süre (dk)"), use_container_width=True)

# ------------------------------------------------------------------------------
# SEKME 3: KÂR & SATIŞ
# ------------------------------------------------------------------------------
with tabs[2]:
    st.subheader("💰 Ürün Bazında Ciro, Maliyet ve Brüt Kâr")
    st.markdown("""
    <div class="explain-box">
        <b>💡 Not:</b> Brüt kâr = (satış fiyatı − ürün maliyeti) × adet. Kargo, komisyon, iade ve reklam giderleri dahil değildir;
        pazaryeri komisyonunu simülatörde ekleyebilirsiniz.
    </div>
    """, unsafe_allow_html=True)

    en_karli = df_products.sort_values("Toplam_Brut_Kar_TL", ascending=False).iloc[0]
    en_cok = df_products.sort_values("Aylik_Satis_Adedi", ascending=False).iloc[0]
    pk1, pk2, pk3, pk4 = st.columns(4)
    pk1.metric("Aylık Ciro", f"₺{df_products['Toplam_Satis_Cirosu_TL'].sum():,.0f}", delta=f"{len(df_products)} SKU", delta_color="off")
    pk2.metric("Aylık Brüt Kâr", f"₺{df_products['Toplam_Brut_Kar_TL'].sum():,.0f}")
    pk3.metric("En Çok Kâr Bırakan", en_karli["Marka"], delta=f"₺{en_karli['Toplam_Brut_Kar_TL']:,.0f}", delta_color="off")
    pk4.metric("En Çok Satan", en_cok["Marka"], delta=f"{int(en_cok['Aylik_Satis_Adedi'])} adet/ay", delta_color="off")

    ks1, ks2 = st.columns(2)
    with ks1:
        st.plotly_chart(px.bar(df_products.sort_values("Toplam_Brut_Kar_TL"), x=["Toplam_Brut_Kar_TL", "Toplam_Satis_Cirosu_TL"],
                               y="Urun_Adi", orientation="h", barmode="group", color_discrete_sequence=["#10B981", "#0284C7"],
                               title="Ürün bazında ciro ve brüt kâr (TL)"), use_container_width=True)
    with ks2:
        fig = px.scatter(df_products, x="Aylik_Satis_Adedi", y="Kar_Marji_Yuzde", size="Toplam_Brut_Kar_TL", color="Alt_Kategori",
                         hover_name="Urun_Adi", text="Marka", title="Satış adedi × kâr marjı (balon = brüt kâr)")
        fig.update_traces(textposition="top center")
        st.plotly_chart(fig, use_container_width=True)

    ks3, ks4 = st.columns([1.2, 1])
    with ks3:
        st.plotly_chart(px.treemap(df_products, path=["Temel_Ihtiyac", "Marka", "Urun_Adi"], values="Toplam_Brut_Kar_TL",
                                   color="Kar_Marji_Yuzde", color_continuous_scale="Emrld",
                                   title="İhtiyaç ve markaya göre brüt kâr dağılımı"), use_container_width=True)
    with ks4:
        st.markdown("#### 🧮 Fiyat / İndirim Simülatörü")
        sec = st.selectbox("Ürün", df_products["Urun_Adi"].tolist())
        u = df_products[df_products["Urun_Adi"] == sec].iloc[0]
        degisim = st.slider("Fiyat değişimi (%)", -30, 30, -10, step=5)
        esneklik = st.slider("Fiyat esnekliği (varsayım)", 0.5, 3.0, 1.8, step=0.1,
                             help="Fiyat %1 düştüğünde satış adedinin yüzde kaç arttığı. Kendi geçmiş kampanya verinizden tahmin edin.")
        komisyon = st.slider("Pazaryeri komisyonu (%)", 0, 30, 0)

        yeni_fiyat = u["Fiyat_TL"] * (1 + degisim / 100.0)
        yeni_adet = max(0, int(round(u["Aylik_Satis_Adedi"] * (1 - esneklik * degisim / 100.0))))
        eski_kar = (u["Fiyat_TL"] * (1 - komisyon / 100.0) - u["Birim_Maliyet_TL"]) * u["Aylik_Satis_Adedi"]
        yeni_kar = (yeni_fiyat * (1 - komisyon / 100.0) - u["Birim_Maliyet_TL"]) * yeni_adet
        st.metric(f"Yeni fiyat (birim maliyet ₺{u['Birim_Maliyet_TL']:,.2f})", f"₺{yeni_fiyat:,.2f}", delta=f"%{degisim}")
        st.metric("Tahmini aylık adet", f"{yeni_adet}", delta=f"{yeni_adet - int(u['Aylik_Satis_Adedi']):+d}")
        st.metric("Tahmini aylık kâr", f"₺{yeni_kar:,.0f}", delta=f"₺{yeni_kar - eski_kar:+,.0f}")

    st.dataframe(df_products[["Urun_Kodu", "Marka", "Urun_Adi", "Temel_Ihtiyac", "Fiyat_TL", "Birim_Maliyet_TL", "Birim_Brut_Kar_TL",
                              "Kar_Marji_Yuzde", "Aylik_Satis_Adedi", "Toplam_Satis_Cirosu_TL", "Toplam_Brut_Kar_TL"]]
                 .sort_values("Toplam_Brut_Kar_TL", ascending=False), use_container_width=True)

# ------------------------------------------------------------------------------
# SEKME 4: SEGMENTASYON
# ------------------------------------------------------------------------------
with tabs[3]:
    st.subheader("🧴 Alışveriş Davranışına Göre Müşteri Segmentleri (K-Means)")
    st.markdown("""
    <div class="explain-box">Müşteriler sitede geçirilen süre, son alışverişten bu yana geçen gün, alışveriş sıklığı ve harcamaya göre
    standartlaştırılıp K-Means ile <b>4 gruba</b> ayrılır. Gruplar ortalama harcamaya göre adlandırılır.</div>
    """, unsafe_allow_html=True)
    if not df_cust.empty:
        s1, s2 = st.columns(2)
        with s1:
            st.plotly_chart(px.scatter(df_cust, x="Gunluk_Aktif_Sure_Dk", y="Cilt_Bakim_Harcamasi_TL", color="Segment",
                                       size="Alisveris_Sikligi_Yillik", hover_data=["Cilt_Tipi", "Cilt_Ihtiyaci", "Bakim_Rutini"],
                                       title="Sitede kalma süresi × harcama"), use_container_width=True)
        with s2:
            st.plotly_chart(px.pie(df_cust, names="Segment", values="Cilt_Bakim_Harcamasi_TL", hole=0.4,
                                   title="Harcamanın segmentlere dağılımı"), use_container_width=True)
        st.dataframe(df_cust.groupby("Segment").agg(
            Musteri_Sayisi=("Musteri_ID", "count"),
            Ort_Sitede_Kalma_Dk=("Gunluk_Aktif_Sure_Dk", "mean"),
            Ort_Son_Alisveris_Gun=("Son_Alisveris_Gun_Once", "mean"),
            Ort_Yillik_Siparis=("Alisveris_Sikligi_Yillik", "mean"),
            Ort_Harcama_TL=("Cilt_Bakim_Harcamasi_TL", "mean"),
        ).round(1), use_container_width=True)

# ------------------------------------------------------------------------------
# SEKME 5: REGRESYON
# ------------------------------------------------------------------------------
with tabs[4]:
    st.subheader("📈 Sitede Geçirilen Süre ile Harcama Arasındaki İlişki")
    st.markdown("""
    <div class="warn-box">Regresyon ilişkiyi ölçer, nedenselliği kanıtlamaz. Demo müşteri verisinde bu ilişki veri üretilirken
    tanımlandığı için yüksek çıkar; gerçek müşteri verisiyle anlamlı hale gelir.</div>
    """, unsafe_allow_html=True)
    if len(df_cust) > 2:
        x = df_cust["Gunluk_Aktif_Sure_Dk"].to_numpy().reshape(-1, 1)
        y = df_cust["Cilt_Bakim_Harcamasi_TL"].to_numpy()
        reg = LinearRegression().fit(x, y)
        y_hat = reg.predict(x)
        b1, b0 = float(reg.coef_[0]), float(reg.intercept_)
        r = float(np.corrcoef(x.ravel(), y)[0, 1])
        r2 = float(r2_score(y, y_hat))
        guc = "güçlü" if abs(r) >= 0.7 else "orta" if abs(r) >= 0.4 else "zayıf"
        yon = "pozitif" if r >= 0 else "negatif"

        rc1, rc2, rc3, rc4 = st.columns(4)
        rc1.metric("Korelasyon (r)", f"{r:.2f}", delta=f"{guc} {yon} ilişki", delta_color="off")
        rc2.metric("R²", f"%{r2 * 100:.1f}")
        rc3.metric("Eğim (β₁)", f"₺{b1:+.1f} / dk")
        rc4.metric("Sabit (β₀)", f"₺{b0:,.0f}")
        st.info(f"📐 Harcama (TL) ≈ {b0:.0f} + {b1:.1f} × süre (dk). Sitede günlük 10 dk fazla geçiren müşteriler ortalamada ₺{b1 * 10:,.0f} daha fazla harcıyor.")

        r_col1, r_col2 = st.columns([1.3, 1])
        with r_col1:
            idx = np.argsort(x.ravel())
            fig = px.scatter(df_cust, x="Gunluk_Aktif_Sure_Dk", y="Cilt_Bakim_Harcamasi_TL", color="Cilt_Ihtiyaci", opacity=0.75,
                             title="Süre × harcama ve regresyon doğrusu")
            fig.add_trace(go.Scatter(x=x.ravel()[idx], y=y_hat[idx], mode="lines", name="Regresyon", line=dict(color="#DC2626", width=4)))
            st.plotly_chart(fig, use_container_width=True)
        with r_col2:
            cols = ["Gunluk_Aktif_Sure_Dk", "Incelenen_Urun_Sayisi", "Alisveris_Sikligi_Yillik", "Son_Alisveris_Gun_Once",
                    "Cilt_Bakim_Harcamasi_TL", "Gelecek_Kampanya_Harcamasi_TL"]
            st.plotly_chart(px.imshow(df_cust[cols].corr().round(2), text_auto=True, color_continuous_scale="Teal",
                                      title="Korelasyon ısı haritası"), use_container_width=True)

# ------------------------------------------------------------------------------
# SEKME 6: APRIORI
# ------------------------------------------------------------------------------
NEDEN_ACIKLAMALARI = [
    (("retinol",), ("spf", "güneş"), "Retinol cildi güneşe karşı hassaslaştırabilir; gündüz geniş spektrumlu güneş koruyucu önerilir."),
    (("aha", "peeling", "bha %2"), ("spf", "güneş"), "Asitli peelingler sonrası cilt güneşe daha duyarlı olabilir; güneş koruyucu önerilir."),
    (("aha", "peeling"), ("b5", "cicaplast", "bariyer"), "Peeling sonrası bariyeri destekleyen yatıştırıcı bir krem sık tercih edilir."),
    (("c vitamini", "vitamin c"), ("spf", "güneş"), "C vitamini ve güneş koruyucu leke karşıtı sabah rutininde sık birlikte kullanılır."),
    (("hyaluronic", "hyalüronik"), ("seramid", "krem"), "Hyalüronik asit nem çeker; üzerine nemlendirici krem nemi korumaya yardımcı olur."),
    (("bha", "salisilik"), ("niacinamide",), "BHA gözenek bakımı, niacinamide yağ dengesi için rutinde sık eşleşir."),
]


def neden_aciklamasi(oncul: str, sonuc: str) -> str:
    o, s = oncul.lower(), sonuc.lower()
    for a_kelime, b_kelime, aciklama in NEDEN_ACIKLAMALARI:
        if (any(k in o for k in a_kelime) and any(k in s for k in b_kelime)) or \
           (any(k in s for k in a_kelime) and any(k in o for k in b_kelime)):
            return aciklama
    return "Bu eşleşme sipariş verisindeki birlikte alım sıklığından çıkarılmıştır."


with tabs[5]:
    st.subheader("🧪 Apriori: Hangi Ürünler Birlikte Alınıyor?")
    st.markdown("""
    <div class="explain-box">
        Kurallar sipariş verisinden <b>Apriori algoritmasıyla hesaplanır</b> (elle girilmez).<br>
        • <b>Support:</b> Ürünlerin birlikte geçtiği siparişlerin oranı.<br>
        • <b>Confidence:</b> A'yı alanların B'yi de alma oranı.<br>
        • <b>Lift:</b> Birlikte alımın tesadüfe göre kaç kat sık olduğu (1'den büyükse ilişki var).
    </div>
    """, unsafe_allow_html=True)

    alt1, alt2 = st.tabs(["🛒 Ürün sepet kuralları", "🧬 İçerik (INCI) birliktelikleri"])

    with alt1:
        p1, p2 = st.columns(2)
        min_sup = p1.slider("Minimum support", 0.002, 0.10, 0.01, step=0.002, format="%.3f")
        min_conf = p2.slider("Minimum confidence", 0.05, 0.9, 0.2, step=0.05)
        kurallar = sepet_kurallarini_hesapla(df_orders[["Siparis_ID", "Urun"]], min_sup, min_conf)
        st.caption(f"Kaynak: {'yüklenen sipariş dosyası' if siparis_kaynagi == 'yuklenen' else 'demo siparişler'} • "
                   f"{df_orders['Siparis_ID'].nunique():,} sipariş • {len(kurallar)} kural")

        if kurallar.empty:
            st.warning("Bu eşiklerle kural bulunamadı. Support veya confidence değerini düşürün.")
        else:
            ap1, ap2 = st.columns([1.1, 1.2])
            with ap1:
                tekli = kurallar[~kurallar["Oncul"].str.contains(r" \+ ", regex=True)]
                secenekler = sorted(tekli["Oncul"].unique()) or sorted(kurallar["Oncul"].unique())
                secilen = st.selectbox("🛒 Sepete eklenen ürün", secenekler)
                oneriler = kurallar[kurallar["Oncul"] == secilen].sort_values("Lift", ascending=False).head(3)
                for _, k in oneriler.iterrows():
                    st.success(f"**Öner: {k['Sonuc']}**\n\nGüven %{k['Confidence'] * 100:.0f} • Lift {k['Lift']:.2f} • "
                               f"{k['Birlikte_Siparis']} siparişte birlikte")
                    st.caption("🩺 " + neden_aciklamasi(secilen, k["Sonuc"]))
            with ap2:
                st.plotly_chart(px.scatter(kurallar, x="Support", y="Confidence", size="Lift", color="Lift",
                                           hover_data=["Oncul", "Sonuc", "Birlikte_Siparis"], color_continuous_scale="Teal",
                                           title="Kural haritası (balon = lift)"), use_container_width=True)
            st.dataframe(kurallar, use_container_width=True)
            st.download_button("📥 Kuralları indir (CSV)", data=kurallar.to_csv(index=False).encode("utf-8"),
                               file_name="sepet_kurallari.csv", mime="text/csv")

    with alt2:
        ik = icerik_kurallari()
        st.markdown("""
        <div class="explain-box">Ürün içerik listelerinden (INCI) çıkarılmış birliktelik kuralları. Kuralların büyük kısmı
        <b>parfüm alerjenleri</b> (linalool, limonene, citronellol…) arasındadır: bu içeriklerden biri varsa diğerleri de büyük
        olasılıkla vardır. Bu, parfüme hassas müşteriler için <b>"alerjen uyarısı"</b> özelliğine dönüştürülebilir.</div>
        """, unsafe_allow_html=True)
        f1, f2, f3 = st.columns(3)
        gruplar = sorted(ik["Sonuc_Grubu"].unique())
        sec_grup = f1.multiselect("Sonuç içerik grubu", gruplar, default=gruplar)
        arama = f2.text_input("İçerik ara (ör. glycerin)")
        min_lift = f3.slider("Minimum lift", 1.0, float(ik["lift"].max()), 1.0)
        gorunen = ik[ik["Sonuc_Grubu"].isin(sec_grup) & (ik["lift"] >= min_lift)]
        if arama:
            m = arama.lower().strip()
            gorunen = gorunen[gorunen["Oncul_Metin"].str.contains(m, regex=False) | gorunen["Sonuc_Metin"].str.contains(m, regex=False)]

        i1, i2, i3 = st.columns(3)
        i1.metric("Kural sayısı", f"{len(gorunen):,}")
        i2.metric("Yalnız alerjen içeren kurallar", f"%{ik['Tum_Icerikler_Alerjen'].mean() * 100:.0f}")
        i3.metric("En yüksek lift", f"{ik['lift'].max():.1f}")
        st.dataframe(gorunen[["Oncul_Metin", "Sonuc_Metin", "Sonuc_Grubu", "support", "confidence", "lift"]]
                     .rename(columns={"Oncul_Metin": "İçerik varsa", "Sonuc_Metin": "Bu da var", "Sonuc_Grubu": "Grup"}),
                     use_container_width=True, height=380)

# ------------------------------------------------------------------------------
# SEKME 7: RUTİN & KAMPANYA
# ------------------------------------------------------------------------------
with tabs[6]:
    st.subheader("💡 Örnek Bakım Rutini & Kampanya Harcama Tahmini")
    sim1, sim2 = st.columns(2)
    with sim1:
        st.markdown("#### 🧴 Cilt tipine göre örnek sabah & akşam rutini")
        sec_cilt = st.selectbox("Cilt tipi / ihtiyaç", ["Yağlı ve Akneye Eğilimli", "Kuru ve Nem Kaybı Yaşayan", "Leke ve Gözenek Sorunlu", "Hassas ve Kızarık"])
        rutinler = {
            "Yağlı ve Akneye Eğilimli": {
                "Sabah": "1. Köpüren temizleyici → 2. Niacinamide serum → 3. Su bazlı SPF 50+",
                "Aksam": "1. Temizleyici → 2. BHA %2 tonik (gün aşırı başlayın) → 3. Akne eğilimli ciltler için bakım kremi",
            },
            "Kuru ve Nem Kaybı Yaşayan": {
                "Sabah": "1. Nazik temizleyici → 2. Hyalüronik asit serum → 3. Seramidli nemlendirici + SPF 50+",
                "Aksam": "1. Misel su → 2. Hyalüronik asit serum → 3. Pantenol (B5) içeren onarıcı krem",
            },
            "Leke ve Gözenek Sorunlu": {
                "Sabah": "1. Temizleyici → 2. C vitamini serum → 3. SPF 50+ güneş kremi",
                "Aksam": "1. Temizleyici → 2. Haftada 1-2 akşam AHA/BHA peeling, diğer akşamlar retinol (aynı akşam birlikte değil) → 3. Nemlendirici",
            },
            "Hassas ve Kızarık": {
                "Sabah": "1. Hassas ciltler için misel su → 2. Yatıştırıcı esans → 3. Mineral filtreli SPF 50+",
                "Aksam": "1. Nazik temizleyici → 2. Centella / pantenol içeren bariyer kremi",
            },
        }
        st.success(f"☀️ **Sabah:** {rutinler[sec_cilt]['Sabah']}")
        st.info(f"🌙 **Akşam:** {rutinler[sec_cilt]['Aksam']}")
        st.caption("⚠️ Bu öneriler genel bilgilendirme amaçlıdır, tıbbi tavsiye değildir. Yeni aktif içerikleri önce küçük bir bölgede deneyin. "
                   "Retinol ve yüksek oranlı asitler hamilelik/emzirme döneminde ve aktif cilt hastalıklarında hekime danışılmadan kullanılmamalıdır.")

    with sim2:
        st.markdown("#### 💰 Gelecek kampanya harcama tahmini (Random Forest)")
        model, X_kol, test_r2 = kampanya_modeli_egit(df_cust_all)
        st.caption(f"Model test verisi R²: %{test_r2 * 100:.1f} (demo müşteri verisiyle eğitildi)")
        t_sure = st.slider("Sitede günlük süre (dk)", 2.0, 50.0, 20.0)
        t_urun = st.slider("İncelenen ürün sayısı", 1, 30, 12)
        t_siklik = st.slider("Yıllık alışveriş sıklığı", 1, 24, 8)
        t_son = st.slider("Son alışverişten geçen gün", 1, 150, 15)
        t_gecmis = st.number_input("Yıllık cilt bakımı harcaması (TL)", 250, 20000, 2400, step=200)
        tahmin = model.predict(pd.DataFrame([[t_sure, t_urun, t_siklik, t_son, t_gecmis]], columns=X_kol))[0]
        st.success(f"### 🎯 Tahmini kampanya harcaması: ₺{tahmin:,.0f}")

# ------------------------------------------------------------------------------
# SEKME 8: YORUMLAR & STOK
# ------------------------------------------------------------------------------
with tabs[7]:
    st.subheader("💬 Yorum Analizi & Kritik Stok")
    st.markdown("""
    <div class="explain-box">Yorumlar Türkçe anahtar kelime sözlüğüyle puanlanır; <b>kızarıklık, yanma, kaşıntı</b> gibi cilt tepkisi
    bildirimleri ayrıca işaretlenir. Kendi yorumlarınızı aşağıya yapıştırabilirsiniz (her satır bir yorum).</div>
    """, unsafe_allow_html=True)

    ornek_yorumlar = [
        "Gözeneklerim daha az belirgin görünüyor, harika ürün.",
        "Cildimi kurutmadan nemlendiriyor, memnunum.",
        "Uzun süre beklettiğim için hafif kızarıklık ve yanma yaptı, dikkatli kullanılmalı.",
        "Kuru cildimi nemlendirdi, makyaj altına güzel oluyor.",
        "Beyazlık bırakmıyor, tavsiye ederim.",
        "Kargo paketi ezilmişti ama ürün sağlam.",
    ]
    metin = st.text_area("Yorumlar", value="\n".join(ornek_yorumlar), height=160)
    yorumlar = [y.strip() for y in metin.splitlines() if y.strip()]
    y1, y2 = st.columns(2)
    with y1:
        if yorumlar:
            yorum_df = pd.DataFrame([{"Yorum": y, **analiz.yorum_skorla(y)} for y in yorumlar])
            st.dataframe(yorum_df, use_container_width=True, height=290)
            st.caption(f"{(yorum_df['Etiket'] == '🔴 Cilt tepkisi bildirimi').sum()} yorumda cilt tepkisi bildirimi var.")
    with y2:
        stok = df_products.dropna(subset=["Tahmini_Stok_Bitme_Gun"]).sort_values("Tahmini_Stok_Bitme_Gun").head(10)
        st.plotly_chart(px.bar(stok, x="Tahmini_Stok_Bitme_Gun", y="Urun_Adi", color="Stok_Durumu", orientation="h",
                               title="Stoğu en hızlı bitecek 10 ürün (gün)",
                               color_discrete_map={"🚨 Kritik Stok (Sipariş Ver)": "#EF4444", "✅ Stok Yeterli": "#10B981"}),
                        use_container_width=True)

# ==============================================================================
# PAZARYERİ FİYAT KONTROLÜ
# ==============================================================================
st.divider()
st.markdown("""
<div style="background: linear-gradient(90deg, #EA580C 0%, #F97316 100%); padding: 18px 24px; border-radius: 14px; color: white; margin-bottom: 16px;">
    <h3 style="color: white; margin: 0; font-size: 1.4rem;">🟠 Pazaryeri Fiyat Kontrolü (Trendyol)</h3>
    <p style="margin: 4px 0 0 0; font-size: 0.9rem;">Trendyol cilt bakımı kategorisine bağlanmayı dener. Site bot erişimini engellerse
    bu açıkça belirtilir ve referans fiyat listesi gösterilir.</p>
</div>
""", unsafe_allow_html=True)


@st.cache_data(ttl=900)
def trendyol_dene():
    url = "https://www.trendyol.com/cilt-bakimi-x-c85"
    zaman = datetime.datetime.now().strftime("%H:%M:%S")
    try:
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}, timeout=8)
        if r.status_code != 200:
            return pd.DataFrame(), f"[{zaman}] Bağlantı kurulamadı (HTTP {r.status_code})."
        soup = BeautifulSoup(r.text, "html.parser")
        satirlar = []
        for kart in soup.select("div.p-card-wrppr, div.product-card"):
            marka = kart.select_one(".prdct-desc-cntnr-ttl, .product-brand")
            ad = kart.select_one(".prdct-desc-cntnr-name, .product-name")
            fiyat = kart.select_one(".prc-box-dscntd, .price-item, .prc-box-sllng")
            if ad and fiyat:
                satirlar.append({"Marka": marka.get_text(strip=True) if marka else "", "Urun": ad.get_text(strip=True),
                                 "Fiyat_Metni": fiyat.get_text(strip=True)})
        if not satirlar:
            return pd.DataFrame(), f"[{zaman}] Sayfa açıldı ama ürün kartı okunamadı (sayfa yapısı değişmiş ya da içerik JavaScript ile yükleniyor)."
        return pd.DataFrame(satirlar), f"[{zaman}] ✅ {len(satirlar)} ürün kartı okundu."
    except Exception as e:
        return pd.DataFrame(), f"[{zaman}] Bağlantı hatası: {type(e).__name__}"


if st.button("⚡ Trendyol'a bağlanmayı dene"):
    trendyol_dene.clear()
canli_df, durum = trendyol_dene()
st.code(durum, language="text")

if not canli_df.empty:
    st.dataframe(canli_df, use_container_width=True, height=340)
    st.download_button("📥 Çekilen veriyi indir (CSV)", data=canli_df.to_csv(index=False).encode("utf-8"),
                       file_name="trendyol_cilt_bakimi.csv", mime="text/csv")
else:
    st.warning("Canlı veri alınamadı. Aşağıdaki tablo kataloğunuzdaki **referans liste fiyatlarıdır**, canlı pazaryeri fiyatı değildir.")
    ref = df_products[["Marka", "Urun_Adi", "Temel_Ihtiyac", "Fiyat_TL"]]
    tb1, tb2 = st.columns([1.35, 1])
    with tb1:
        st.dataframe(ref, use_container_width=True, height=340)
    with tb2:
        st.plotly_chart(px.bar(ref, x="Fiyat_TL", y="Marka", color="Temel_Ihtiyac", orientation="h",
                               title="Referans fiyatlar (TL)"), use_container_width=True)
