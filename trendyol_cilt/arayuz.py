"""Streamlit sayfalarının ortak parçaları: stil, başlık, veri yükleme, filtreler."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from . import ISLENMIS_KLASOR
from . import veri_isleme

ILETISIM = {"lider": "Olgun Dağdelen", "eposta": "olgundagdelen46@gmail.com", "danisman": "Öğr. Gör. Ümit Bulut",
            "ekip": "Olgun Dağdelen • Ahmet Emek • İbrahim Taştekin • Emir Kıdrez"}

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"] { font-family: 'Inter', sans-serif !important; }
.hero { background: linear-gradient(120deg, #F27A1A 0%, #FF9F43 100%); padding: 22px 26px; border-radius: 16px; color: #fff; margin-bottom: 16px; }
.hero h1 { font-size: 1.9rem; font-weight: 800; margin: 0 0 4px 0; color: #fff; }
.hero p { margin: 0; font-size: 0.97rem; color: #FFF7ED; }
.bilgi { background: #FFF7ED; border-left: 5px solid #F27A1A; padding: 11px 15px; border-radius: 8px; color: #7C2D12; font-size: 0.9rem; margin-bottom: 14px; }
div[data-testid="stMetric"] { background: #fff; border: 1px solid #E2E8F0; border-top: 4px solid #F27A1A; padding: 12px 14px; border-radius: 12px; }
</style>
"""


def sayfa_basla(baslik: str, alt: str, ikon: str = "🧴") -> None:
    st.set_page_config(page_title=f"DermaAI | {baslik}", page_icon=ikon, layout="wide", initial_sidebar_state="expanded")
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(f"<div class='hero'><h1>{ikon} {baslik}</h1><p>{alt}</p></div>", unsafe_allow_html=True)


def bilgi(metin: str) -> None:
    st.markdown(f"<div class='bilgi'>{metin}</div>", unsafe_allow_html=True)


@st.cache_data(ttl=600)
def veri_yukle() -> dict | None:
    if not (ISLENMIS_KLASOR / "urunler.csv").exists():
        return None
    return veri_isleme.oku()


def veri_veya_dur() -> dict:
    v = veri_yukle()
    if v is None:
        st.warning("Henüz işlenmiş Trendyol verisi yok. **Veri Toplama** sayfasından tarama başlatın.")
        st.stop()
    return v


def kenar_cubugu(urunler: pd.DataFrame, ozet: dict) -> pd.DataFrame:
    with st.sidebar:
        st.markdown(f"**🟠 Veri:** Trendyol • son tarama {ozet['son_tarama'][:16]}")
        st.caption(f"{ozet['tarama_sayisi']} tarama • {ozet['urun']} ürün • {ozet['marka']} marka")
        bolgeler = sorted(urunler["bolge"].unique())
        secili = st.multiselect("Bakım bölgesi", bolgeler, default=bolgeler)
        fiyat_max = float(urunler["fiyat"].max())
        aralik = st.slider("Fiyat aralığı (TL)", 0.0, fiyat_max, (0.0, fiyat_max))
        min_deg = st.number_input("En az değerlendirme", 0, 100000, 0, step=50)
        st.divider()
        st.caption(f"👨‍💻 {ILETISIM['lider']} • {ILETISIM['eposta']}")
        st.caption(f"👥 {ILETISIM['ekip']}")
        st.caption(f"🎓 Danışman: {ILETISIM['danisman']}")
    return urunler[urunler["bolge"].isin(secili) & urunler["fiyat"].between(*aralik) & (urunler["degerlendirme"] >= min_deg)]


def sayi(x: float) -> str:
    if x >= 1e6:
        return f"{x / 1e6:.1f} Mn".replace(".", ",")
    if x >= 1e3:
        return f"{x / 1e3:.1f} B".replace(".", ",")
    return f"{x:,.0f}".replace(",", ".")
