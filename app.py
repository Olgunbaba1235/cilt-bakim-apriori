"""DermaAI ana sayfa: Trendyol cilt bakımı pazarına genel bakış."""
import streamlit as st

from trendyol_cilt import analiz, arayuz, gorsellestirme as gr

arayuz.sayfa_basla("DermaAI: Trendyol Cilt Bakımı Pazar Analitiği",
                   "Yüzden ayağa tüm cilt bakımı kategorilerinde Trendyol'un gerçek fiyat, puan, talep ve kampanya verisi.")

v = arayuz.veri_veya_dur()
ozet = v["ozet"]
u = arayuz.kenar_cubugu(v["urunler"], ozet)

arayuz.bilgi(
    f"Bu sayfadaki her rakam Trendyol'un <b>en çok satanlar</b> sıralamasından toplanmıştır (son tarama: {ozet['son_tarama'][:16]}). "
    "Trendyol satış adedi yayımlamadığı için talep; <b>değerlendirme sayısı, favori sayısı ve satış sırası</b> ile ölçülür."
)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Ürün", arayuz.sayi(len(u)), delta=f"{u['alt_kategori'].nunique()} alt kategori", delta_color="off")
k2.metric("Marka", arayuz.sayi(u["marka"].nunique()))
k3.metric("Toplam değerlendirme", arayuz.sayi(u["degerlendirme"].sum()))
k4.metric("Medyan fiyat", f"₺{u['fiyat'].median():,.0f}".replace(",", "."))
k5.metric("Ağırlıklı puan", f"{analiz._agirlikli_puan(u):.2f} / 5")

bolge_ozet = analiz.kategori_ozeti(u, "bolge")
c1, c2 = st.columns([1, 1.25])
with c1:
    st.plotly_chart(gr.bolge_talep(bolge_ozet), use_container_width=True)
with c2:
    st.plotly_chart(gr.fiyat_dagilimi(u, "bolge"), use_container_width=True)

st.plotly_chart(gr.kategori_haritasi(u), use_container_width=True)

st.markdown("#### 🏆 En çok değerlendirilen ürünler")
st.dataframe(
    u.sort_values("degerlendirme", ascending=False)[["urun", "marka", "bolge", "alt_kategori", "fiyat", "puan", "degerlendirme", "favori", "url"]].head(20),
    use_container_width=True, hide_index=True,
    column_config={"url": st.column_config.LinkColumn("Trendyol", display_text="Aç"),
                   "puan": st.column_config.NumberColumn(format="%.2f"),
                   "fiyat": st.column_config.NumberColumn("fiyat (TL)", format="%.2f")},
)

st.markdown("#### 🔄 Veri hattı")
st.markdown("""
| Adım | Dosya | Ne yapar |
|---|---|---|
| 1. Veri çekme | `trendyol_cilt/veri_toplama.py` | Kategori sayfalarındaki ürün JSON'unu toplar → `veri/ham/*.jsonl` |
| 2. Veri işleme | `trendyol_cilt/veri_isleme.py` | Temizler, içerik/hacim/bölge çıkarır → `veri/islenmis/*.csv` |
| 3. Analiz | `trendyol_cilt/analiz.py` | Kategori özetleri, fırsat skoru, Apriori, segmentasyon, regresyon |
| 4. Görselleştirme | `trendyol_cilt/gorsellestirme.py` | Plotly grafikleri |
""")
st.caption("Sol menüden **Kategori Analizi**, **Analiz** ve **Veri Toplama** sayfalarına geçebilirsiniz.")
