"""Arayüz ortak parçaları: tema, filtreler, kaynak bandı, biçimlendirme."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from ..categories import BOLGELER
from ..viz.theme import GRI_CIZGI, GRI_METIN, GRI_ZEMIN, LACIVERT, ZUMRUT

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stMarkdown, .stButton button {{ font-family: 'Inter', 'Segoe UI', sans-serif; }}
[data-testid="stSidebar"] {{ background: {LACIVERT}; }}
[data-testid="stSidebar"] * {{ color: #E2E8F0 !important; }}
[data-testid="stSidebar"] [data-baseweb="select"] *, [data-testid="stSidebar"] input {{ color: {LACIVERT} !important; }}
.block-container {{ padding-top: 1.6rem; max-width: 1400px; }}
h1, h2, h3, h4 {{ color: {LACIVERT}; letter-spacing: -0.01em; }}
.d-baslik {{ display:flex; align-items:baseline; gap:12px; margin-bottom: 2px; }}
.d-baslik h1 {{ font-size: 1.55rem; font-weight: 700; margin: 0; }}
.d-alt {{ color: {GRI_METIN}; font-size: 0.93rem; margin-bottom: 14px; }}
.d-bant {{ background: {GRI_ZEMIN}; border: 1px solid {GRI_CIZGI}; border-left: 4px solid {ZUMRUT}; border-radius: 8px;
          padding: 9px 14px; font-size: 0.86rem; color: {LACIVERT}; margin-bottom: 14px; }}
.d-bant.uyari {{ border-left-color: #D97706; }}
div[data-testid="stMetric"] {{ background: #fff; border: 1px solid {GRI_CIZGI}; border-radius: 10px; padding: 12px 14px; }}
div[data-testid="stMetricLabel"] p {{ color: {GRI_METIN}; font-size: 0.8rem; }}
.stButton button[kind="primary"] {{ background: {ZUMRUT}; border-color: {ZUMRUT}; }}
</style>
"""

TERIM = "Değerlendirme ve favori sayıları ilgi göstergesidir, satış adedi değildir."


def tema():
    st.markdown(CSS, unsafe_allow_html=True)


def baslik(metin: str, alt: str | None = None):
    st.markdown(f"<div class='d-baslik'><h1>{metin}</h1></div>" + (f"<div class='d-alt'>{alt}</div>" if alt else ""),
                unsafe_allow_html=True)


def bant(metin: str, uyari: bool = False):
    st.markdown(f"<div class='d-bant{' uyari' if uyari else ''}'>{metin}</div>", unsafe_allow_html=True)


def istemci():
    return st.session_state["istemci"]


def hata_goster(fn, *a, **kw):
    from .client import IstemciHatasi
    try:
        return fn(*a, **kw)
    except IstemciHatasi as e:
        st.error(str(e))
        st.stop()


def kaynak_bandi():
    k = hata_goster(istemci().kaynak)
    if not k:
        st.warning("Aktif veri seti yok. **Veri Toplama Merkezi** sayfasından yetkili bir kaynakla veri toplayın.")
        st.stop()
    st.session_state["_kaynak_id"] = k["tarama_id"]
    metin = (f"Kaynak: Trendyol · Tarama #{k['tarama_id']} · {k['tarih']} · {k['tekil_urun']} ürün · "
             f"kapsama %{(k['kapsama'] or 0) * 100:.0f}. {TERIM}")
    bant(metin)
    if not k.get("robots_uyumlu"):
        bant("⚠️ Aktif veri robots.txt'de yasak olan <code>sst</code> sıralama parametresiyle toplanmış eski bir taramadır. "
             "Liste sırası Trendyol'un en çok satan sıralamasıdır. Robots uyumlu ilk geçerli tarama terfi edince yerini alır.", uyari=True)
    return k


def filtreler() -> dict:
    """Kenar çubuğu filtreleri. Değerler oturum boyunca sayfalar arasında korunur."""
    with st.sidebar:
        st.markdown("##### Filtreler")
        bolgeler = st.multiselect("Bakım bölgesi", BOLGELER, key="f_bolge", placeholder="Tümü")
        c1, c2 = st.columns(2)
        fmin = c1.number_input("Min ₺", min_value=0, value=0, step=50, key="f_fmin")
        fmax = c2.number_input("Maks ₺", min_value=0, value=0, step=50, key="f_fmax", help="0 = sınır yok")
        mind = st.number_input("En az değerlendirme", min_value=0, value=0, step=50, key="f_mind")
    return {"bolgeler": bolgeler or None, "fiyat_min": fmin or None, "fiyat_max": fmax or None,
            "min_degerlendirme": mind or None}


def tl(x) -> str:
    return "—" if x is None or pd.isna(x) else f"₺{x:,.0f}".replace(",", ".")


def sayi(x) -> str:
    if x is None or pd.isna(x):
        return "—"
    if abs(x) >= 1e6:
        return f"{x/1e6:.1f} Mn".replace(".", ",")
    if abs(x) >= 1e4:
        return f"{x/1e3:.0f} B"
    return f"{x:,.0f}".replace(",", ".")


KOLON = {
    "ad": st.column_config.TextColumn("Ürün", width="large"),
    "marka": "Marka", "bolge": "Bölge", "yaprak_kategori": "Alt kategori",
    "fiyat": st.column_config.NumberColumn("Fiyat", format="₺%.2f"),
    "liste_fiyati": st.column_config.NumberColumn("Liste fiyatı", format="₺%.2f"),
    "birim_fiyat_100": st.column_config.NumberColumn("Birim fiyat /100", format="₺%.2f", help="100 ml ya da 100 g başına"),
    "puan": st.column_config.NumberColumn("Puan", format="%.2f"),
    "puan_sayisi": st.column_config.NumberColumn("Değerlendirme", format="%d"),
    "favori_sayisi": st.column_config.NumberColumn("Favori", format="%d"),
    "siparis_rozeti_metin": "Sipariş rozeti",
    "url": st.column_config.LinkColumn("Trendyol", display_text="Aç"),
    "agirlikli_puan": st.column_config.NumberColumn("Ağırlıklı puan", format="%.2f"),
    "medyan_fiyat": st.column_config.NumberColumn("Medyan fiyat", format="₺%.0f"),
    "medyan_birim_fiyat_100": st.column_config.NumberColumn("Medyan birim /100", format="₺%.0f"),
    "toplam_degerlendirme": st.column_config.NumberColumn("Toplam değerlendirme", format="%d"),
    "firsat_skoru": st.column_config.ProgressColumn("Fırsat skoru", min_value=0, max_value=1, format="%.2f"),
    "urun_firsat_skoru": st.column_config.ProgressColumn("Ürün fırsat skoru", min_value=0, max_value=1, format="%.2f"),
    "degerlendirme_payi": st.column_config.ProgressColumn("Değerlendirme payı", min_value=0, max_value=1, format="%.3f"),
    "lider_marka_degerlendirme_payi": st.column_config.ProgressColumn("Lider payı", min_value=0, max_value=1, format="%.2f"),
    "oran": st.column_config.ProgressColumn("Oran", min_value=0, max_value=1, format="%.2f"),
    "indirim_orani": st.column_config.NumberColumn("İndirim", format="percent"),
}


def tablo(df: pd.DataFrame, kolonlar: list[str] | None = None, yukseklik: int | None = None):
    if df is None or len(df) == 0:
        st.caption("Gösterilecek kayıt yok.")
        return
    d = df[[k for k in kolonlar if k in df.columns]] if kolonlar else df
    kw = {"height": yukseklik} if yukseklik else {}
    st.dataframe(d, hide_index=True, width="stretch", column_config={k: v for k, v in KOLON.items() if k in d.columns}, **kw)


def grafik(fig):
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})
