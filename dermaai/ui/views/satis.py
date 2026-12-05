"""Satış analitiği: YALNIZ bağlı Trendyol satıcı hesabının gerçek sipariş verisi."""
from __future__ import annotations

import plotly.express as px
import streamlit as st

from ...viz.charts import _duzen
from ...viz.theme import ZUMRUT
from ..common import bant, baslik, bos_durum, grafik, hata_goster, istemci, mod, sayi, tablo, tl


def satis_analitigi():
    baslik("Satış analitiği", "Bağlı Trendyol satıcı hesabınızın gerçek siparişleri (iptal ve iadeler hariç).")
    if mod() == "demo":
        bos_durum("Demo modunda satış verisi yok",
                  "Satış analitiği yalnız sizin yetkili satıcı verinizle çalışır; demo veri satış içermez.")
        return
    r = hata_goster(istemci().satis)
    u, g = r["urunler"], r["gunluk"]
    if u is None or len(u) == 0:
        bos_durum("Satıcı hesabı bağlı değil ya da sipariş yok",
                  "Hesap ayarları → Veri kaynakları bölümünden Trendyol satıcı API bilgilerinizi girip senkronize edin "
                  "(Professional ve Enterprise).")
        return
    bant("Bu sayfadaki her rakam sizin kendi siparişlerinizdir. Pazar sayfalarındaki değerlendirme sayıları satış değildir.")
    c = st.columns(3)
    c[0].metric("Ciro", tl(u["ciro"].sum()))
    c[1].metric("Satılan adet", sayi(u["adet"].sum()))
    c[2].metric("Ürün", sayi(len(u)))
    if g is not None and len(g):
        fig = px.bar(g, x="gun", y="ciro", color_discrete_sequence=[ZUMRUT], labels={"gun": "", "ciro": "Ciro (₺)"})
        grafik(_duzen(fig, 300, "Günlük ciro"))
    tablo(u, ["urun_adi", "siparis", "adet", "ciro"], 420)
