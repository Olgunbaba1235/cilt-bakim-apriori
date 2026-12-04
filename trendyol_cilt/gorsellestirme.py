"""4) GÖRSELLEŞTİRME: Plotly grafik üreticileri. Hesaplama yapmaz, analiz çıktısını çizer."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

ANA_RENK = "#F27A1A"      # Trendyol turuncusu
IKINCIL = "#0D9488"
PALET = ["#F27A1A", "#0D9488", "#6366F1", "#E11D48", "#0EA5E9", "#84CC16", "#A855F7", "#F59E0B", "#14B8A6", "#64748B"]


def _duzen(fig: go.Figure, yukseklik: int = 420) -> go.Figure:
    fig.update_layout(height=yukseklik, margin=dict(l=10, r=10, t=50, b=10), legend_title_text="",
                      font=dict(family="Inter, sans-serif"))
    return fig


def bolge_talep(ozet: pd.DataFrame) -> go.Figure:
    fig = px.bar(ozet.sort_values("toplam_degerlendirme"), x="toplam_degerlendirme", y="bolge", orientation="h",
                 color="agirlikli_puan", color_continuous_scale="Oranges", text="urun",
                 labels={"toplam_degerlendirme": "Toplam değerlendirme (talep göstergesi)", "bolge": "", "agirlikli_puan": "Puan"},
                 title="Bölgelere göre talep ve memnuniyet (çubuk üstü: ürün sayısı)")
    return _duzen(fig)


def kategori_haritasi(urunler: pd.DataFrame) -> go.Figure:
    d = urunler.assign(degerlendirme_1=urunler["degerlendirme"] + 1)
    fig = px.treemap(d, path=["bolge", "alt_kategori", "marka"], values="degerlendirme_1", color="puan",
                     color_continuous_scale="RdYlGn", range_color=(3.8, 4.8),
                     title="Bölge → alt kategori → marka (alan: değerlendirme, renk: puan)")
    return _duzen(fig, 560)


def fiyat_puan(urunler: pd.DataFrame, renk: str = "bolge") -> go.Figure:
    fig = px.scatter(urunler, x="fiyat", y="puan", size=urunler["degerlendirme"].clip(lower=1) ** 0.5, color=renk,
                     hover_name="urun", hover_data=["marka", "alt_kategori", "degerlendirme"], log_x=True,
                     color_discrete_sequence=PALET, labels={"fiyat": "Fiyat (TL, log)", "puan": "Puan"},
                     title="Fiyat × puan (balon: değerlendirme sayısı)")
    return _duzen(fig, 480)


def fiyat_dagilimi(urunler: pd.DataFrame, grup: str) -> go.Figure:
    sira = urunler.groupby(grup)["fiyat"].median().sort_values().index.tolist()
    fig = px.box(urunler, x=grup, y="fiyat", color=grup, points=False, category_orders={grup: sira}, log_y=True,
                 color_discrete_sequence=PALET, labels={"fiyat": "Fiyat (TL, log)", grup: ""}, title="Fiyat dağılımı")
    fig.update_layout(showlegend=False)
    return _duzen(fig)


def marka_paylari(paylar: pd.DataFrame, baslik: str = "Marka payı (değerlendirme bazında)") -> go.Figure:
    fig = px.bar(paylar.sort_values("pay"), x="pay", y="marka", orientation="h", text=paylar.sort_values("pay")["pay"].map("{:.0%}".format),
                 color_discrete_sequence=[ANA_RENK], labels={"pay": "Pay", "marka": ""}, title=baslik)
    fig.update_xaxes(tickformat=".0%")
    return _duzen(fig, 460)


def icerik_isi_haritasi(yayginlik: pd.DataFrame, grup: str = "bolge") -> go.Figure:
    p = yayginlik.pivot(index="icerik", columns=grup, values="oran").fillna(0)
    p = p.loc[p.max(axis=1).sort_values(ascending=False).index]
    fig = px.imshow(p, text_auto=".0%", aspect="auto", color_continuous_scale="Oranges",
                    title="Aktif içeriklerin ürün adlarında geçme oranı")
    return _duzen(fig, max(380, 26 * len(p)))


def firsat_grafigi(firsat: pd.DataFrame) -> go.Figure:
    fig = px.scatter(firsat, x="toplam_degerlendirme", y="agirlikli_puan", size="urun", color="firsat_skoru",
                     hover_name="alt_kategori", hover_data=["marka", "medyan_fiyat", "lider_marka"], log_x=True,
                     color_continuous_scale="Oranges", text="alt_kategori",
                     labels={"toplam_degerlendirme": "Talep (değerlendirme, log)", "agirlikli_puan": "Ağırlıklı puan"},
                     title="Fırsat haritası: sağ alt = talep yüksek, memnuniyet düşük")
    fig.update_traces(textposition="top center", textfont_size=10)
    return _duzen(fig, 520)


def segment_grafigi(seg: pd.DataFrame) -> go.Figure:
    fig = px.scatter(seg, x="fiyat", y="degerlendirme", color="segment", log_x=True, log_y=True, hover_name="urun",
                     hover_data=["marka", "puan"], color_discrete_sequence=PALET, opacity=0.75,
                     labels={"fiyat": "Fiyat (TL, log)", "degerlendirme": "Değerlendirme (log)"},
                     title="Ürün segmentleri (K-Means)")
    return _duzen(fig, 480)


def regresyon_katsayilari(katsayi: pd.DataFrame) -> go.Figure:
    d = katsayi.sort_values("standart_etki")
    fig = px.bar(d, x="standart_etki", y="degisken", orientation="h",
                 color=d["standart_etki"].gt(0).map({True: "Artırıyor", False: "Azaltıyor"}),
                 color_discrete_map={"Artırıyor": IKINCIL, "Azaltıyor": "#E11D48"},
                 labels={"standart_etki": "Standartlaştırılmış etki", "degisken": ""},
                 title="Değerlendirme sayısını ne etkiliyor? (doğrusal regresyon)")
    return _duzen(fig, 380)


def korelasyon(kor: pd.DataFrame) -> go.Figure:
    return _duzen(px.imshow(kor, text_auto=True, color_continuous_scale="RdBu", zmin=-1, zmax=1, title="Korelasyon matrisi"), 420)


def apriori_haritasi(kurallar: pd.DataFrame) -> go.Figure:
    fig = px.scatter(kurallar, x="Support", y="Confidence", size="Lift", color="Lift", hover_data=["Oncul", "Sonuc", "Birlikte"],
                     color_continuous_scale="Oranges", title="Birliktelik kuralları (balon: lift)")
    return _duzen(fig)


def fiyat_gecmisi(gecmis: pd.DataFrame, urun_idler: list) -> go.Figure:
    d = gecmis[gecmis["urun_id"].isin(urun_idler)]
    fig = px.line(d, x="zaman", y="fiyat", color="urun", markers=True, title="Fiyat geçmişi",
                  labels={"fiyat": "Fiyat (TL)", "zaman": ""})
    fig.update_layout(legend=dict(orientation="h", y=-0.3))
    return _duzen(fig)
