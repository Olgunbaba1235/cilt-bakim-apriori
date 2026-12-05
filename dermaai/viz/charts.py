"""Plotly grafik üreticileri. Hesap yapmaz; analiz katmanının çıktısını çizer."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from .theme import AYRISAN, GRI_CIZGI, GRI_METIN, LACIVERT, SERI, SIRALI_LACIVERT, SIRALI_ZUMRUT, ZUMRUT


def _duzen(fig: go.Figure, yukseklik: int = 400, baslik: str | None = None) -> go.Figure:
    fig.update_layout(
        height=yukseklik, title=dict(text=baslik, font=dict(size=15, color=LACIVERT)) if baslik else None,
        margin=dict(l=8, r=8, t=48 if baslik else 16, b=8), paper_bgcolor="white", plot_bgcolor="white",
        font=dict(family="Inter, Segoe UI, sans-serif", color=LACIVERT, size=12), legend_title_text="",
        colorway=SERI,
    )
    fig.update_xaxes(gridcolor=GRI_CIZGI, zerolinecolor=GRI_CIZGI, linecolor=GRI_CIZGI, title_font_color=GRI_METIN)
    fig.update_yaxes(gridcolor=GRI_CIZGI, zerolinecolor=GRI_CIZGI, linecolor=GRI_CIZGI, title_font_color=GRI_METIN)
    return fig


def yatay_cubuk(df: pd.DataFrame, x: str, y: str, baslik: str, x_etiket: str, yuzde: bool = False, renk: str = LACIVERT) -> go.Figure:
    d = df.sort_values(x)
    fig = px.bar(d, x=x, y=y, orientation="h", color_discrete_sequence=[renk], labels={x: x_etiket, y: ""},
                 text=d[x].map(lambda v: f"{v:.0%}" if yuzde else f"{v:,.0f}".replace(",", ".")))
    fig.update_traces(textposition="outside", cliponaxis=False)
    if yuzde:
        fig.update_xaxes(tickformat=".0%")
    return _duzen(fig, max(280, 28 * len(d) + 80), baslik)


def fiyat_puan(df: pd.DataFrame, renk: str = "bolge", baslik: str = "Fiyat ve puan") -> go.Figure:
    d = df.dropna(subset=["fiyat", "puan", "puan_sayisi"])
    fig = px.scatter(d, x="fiyat", y="puan", size=d["puan_sayisi"].clip(lower=1) ** 0.5, color=renk, log_x=True,
                     hover_name="ad", hover_data={"marka": True, "yaprak_kategori": True, "puan_sayisi": ":,"},
                     color_discrete_sequence=SERI, labels={"fiyat": "Fiyat (TL, log ölçek)", "puan": "Puan"}, opacity=0.75)
    return _duzen(fig, 440, baslik)


def fiyat_kutusu(df: pd.DataFrame, grup: str, olcu: str = "fiyat", baslik: str = "Fiyat dağılımı") -> go.Figure:
    d = df.dropna(subset=[olcu])
    sira = d.groupby(grup)[olcu].median().sort_values().index.tolist()
    fig = px.box(d, x=grup, y=olcu, points=False, category_orders={grup: sira}, log_y=True,
                 color_discrete_sequence=[LACIVERT], labels={olcu: "TL (log ölçek)", grup: ""})
    return _duzen(fig, 380, baslik)


def isi_haritasi(pivot: pd.DataFrame, baslik: str, bicim: str = ".0%", olcek=SIRALI_ZUMRUT) -> go.Figure:
    fig = px.imshow(pivot, text_auto=bicim, aspect="auto", color_continuous_scale=olcek)
    return _duzen(fig, max(320, 26 * len(pivot) + 120), baslik)


def firsat_haritasi(f: pd.DataFrame) -> go.Figure:
    fig = px.scatter(f, x="toplam_degerlendirme", y="agirlikli_puan", size="urun", color="firsat_skoru", log_x=True,
                     hover_name="yaprak_kategori", hover_data=["marka", "lider_marka"], color_continuous_scale=SIRALI_ZUMRUT,
                     labels={"toplam_degerlendirme": "Toplam değerlendirme (ilgi, log)", "agirlikli_puan": "Ağırlıklı puan",
                             "firsat_skoru": "Skor"})
    return _duzen(fig, 460, "Fırsat haritası: sağ alt = yüksek ilgi, düşük memnuniyet")


def segmentler(d: pd.DataFrame) -> go.Figure:
    fig = px.scatter(d, x="fiyat", y="puan_sayisi", color="segment", log_x=True, log_y=True, hover_name="ad",
                     hover_data=["marka", "puan"], color_discrete_sequence=SERI, opacity=0.7,
                     labels={"fiyat": "Fiyat (TL, log)", "puan_sayisi": "Değerlendirme (log)"})
    return _duzen(fig, 440, "Ürün segmentleri")


def siluet(k: pd.DataFrame) -> go.Figure:
    fig = px.line(k, x="k", y="siluet", markers=True, color_discrete_sequence=[ZUMRUT], labels={"siluet": "Siluet skoru", "k": "Küme sayısı"})
    return _duzen(fig, 260, "Küme sayısı seçimi")


def model_performansi(p: pd.DataFrame) -> go.Figure:
    fig = go.Figure(go.Bar(x=p["model"], y=p["r2_ort"], error_y=dict(type="data", array=p["r2_std"]),
                           marker_color=[GRI_METIN, LACIVERT, ZUMRUT][: len(p)]))
    fig.update_yaxes(title="Çapraz doğrulama R²")
    return _duzen(fig, 300, "Model performansı (ortalama ± std)")


def katsayilar(k: pd.DataFrame) -> go.Figure:
    d = k.sort_values("standart_etki")
    fig = go.Figure(go.Bar(x=d["standart_etki"], y=d["degisken"], orientation="h",
                           marker_color=[ZUMRUT if v > 0 else "#DC2626" for v in d["standart_etki"]]))
    fig.update_xaxes(title="Standartlaştırılmış etki (Ridge)")
    return _duzen(fig, max(280, 24 * len(d) + 80), "Değerlendirme sayısıyla ilişki")


def kurallar(k: pd.DataFrame) -> go.Figure:
    fig = px.scatter(k, x="support", y="confidence", size="lift", color="lift", hover_data=["oncul", "sonuc", "birlikte"],
                     color_continuous_scale=SIRALI_LACIVERT)
    return _duzen(fig, 380, "Birliktelik kuralları")


def fiyat_gecmisi(g: pd.DataFrame) -> go.Figure:
    fig = px.line(g, x="zaman", y="fiyat", color="ad", markers=True, color_discrete_sequence=SERI,
                  labels={"fiyat": "Fiyat (TL)", "zaman": ""})
    fig.update_layout(legend=dict(orientation="h", y=-0.25))
    return _duzen(fig, 380, "Fiyat geçmişi")


def endeks(e: pd.DataFrame, grup: str = "bolge") -> go.Figure:
    fig = px.line(e, x="zaman", y="endeks", color=grup, markers=True, color_discrete_sequence=SERI)
    fig.add_hline(y=100, line_dash="dot", line_color=GRI_METIN)
    return _duzen(fig, 380, "Zincirleme fiyat endeksi (ilk tarama = 100)")


def agac(df: pd.DataFrame) -> go.Figure:
    d = df.dropna(subset=["puan_sayisi"]).assign(_d=lambda x: x["puan_sayisi"] + 1)
    fig = px.treemap(d, path=["bolge", "yaprak_kategori", "marka"], values="_d", color="puan",
                     color_continuous_scale=AYRISAN, range_color=(3.6, 4.8))
    return _duzen(fig, 560, "Bölge → alt kategori → marka (alan: değerlendirme, renk: puan)")
