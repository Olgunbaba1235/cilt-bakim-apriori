"""Analiz sayfası: fırsat haritası, segmentasyon, talep regresyonu, Apriori, fiyat takibi."""
import streamlit as st

from trendyol_cilt import analiz, arayuz, gorsellestirme as gr

arayuz.sayfa_basla("Analiz", "Kategoriler arası fırsatlar, ürün segmentleri, talebi etkileyen faktörler ve özellik birliktelikleri.", "📊")
v = arayuz.veri_veya_dur()
u = arayuz.kenar_cubugu(v["urunler"], v["ozet"])

sekmeler = st.tabs(["🎯 Fırsat Haritası", "🧩 Ürün Segmentleri", "📈 Talep Regresyonu", "🧪 Apriori", "💸 Fiyat Takibi"])

with sekmeler[0]:
    arayuz.bilgi("Talebi (değerlendirme) yüksek ama ortalama puanı düşük ya da az markanın paylaştığı alt kategoriler, "
                 "yeni bir ürün veya marka için en iyi giriş noktalarıdır. Skor: %50 talep, %30 memnuniyet açığı, %20 az rekabet.")
    f = analiz.firsat_skoru(analiz.kategori_ozeti(u))
    if f.empty:
        st.info("En az 5 ürünlü alt kategori yok.")
    else:
        st.plotly_chart(gr.firsat_grafigi(f), use_container_width=True)
        st.dataframe(f[["alt_kategori", "firsat_skoru", "urun", "marka", "toplam_degerlendirme", "agirlikli_puan", "medyan_fiyat", "lider_marka", "lider_marka_payi"]],
                     use_container_width=True, hide_index=True,
                     column_config={"firsat_skoru": st.column_config.ProgressColumn(min_value=0, max_value=1),
                                    "agirlikli_puan": st.column_config.NumberColumn(format="%.2f"),
                                    "medyan_fiyat": st.column_config.NumberColumn(format="₺%.0f"),
                                    "lider_marka_payi": st.column_config.ProgressColumn(min_value=0, max_value=1)})

with sekmeler[1]:
    arayuz.bilgi("Ürünler fiyat, puan, değerlendirme ve favori sayısına göre K-Means ile 4 gruba ayrılır.")
    seg = analiz.urun_segmentleri(u)
    st.plotly_chart(gr.segment_grafigi(seg), use_container_width=True)
    st.dataframe(seg.groupby("segment").agg(urun=("urun_id", "count"), medyan_fiyat=("fiyat", "median"), ort_puan=("puan", "mean"),
                                            medyan_degerlendirme=("degerlendirme", "median"), medyan_favori=("favori", "median")).round(2),
                 use_container_width=True)

with sekmeler[2]:
    favori = st.toggle("Favori sayısını modele kat", value=False,
                       help="Favori de bir talep göstergesidir; eklenince açıklama gücü artar ama satıcının kontrolündeki etkiler gölgede kalır.")
    r = analiz.talep_regresyonu(u, bolge_etkisi=True, favori_dahil=favori)
    if not r["yeterli"]:
        st.info(f"Regresyon için yeterli ürün yok ({r['n']}).")
    else:
        m1, m2, m3 = st.columns(3)
        m1.metric("Test R²", f"{r['r2_test']:.2f}")
        m2.metric("Eğitim R²", f"{r['r2_egitim']:.2f}")
        m3.metric("Ürün", r["n"])
        arayuz.bilgi("Hedef: log(değerlendirme sayısı). Katsayılar standartlaştırılmıştır, yani birbiriyle karşılaştırılabilir. "
                     "Bölge etkileri kontrol edilir. Regresyon ilişkiyi gösterir, nedensellik kanıtlamaz. "
                     + ("R² düşükse fiyat, puan ve kampanya gibi değişkenler talebin küçük bir kısmını açıklıyor demektir; "
                        "marka bilinirliği ve reklam gibi ölçülemeyen etkenler daha belirleyicidir." if r["r2_test"] < 0.3 else ""))
        c1, c2 = st.columns(2)
        with c1:
            st.plotly_chart(gr.regresyon_katsayilari(r["katsayilar"][~r["katsayilar"]["degisken"].str.startswith("Bölge")]), use_container_width=True)
        with c2:
            st.plotly_chart(gr.korelasyon(r["korelasyon"]), use_container_width=True)

with sekmeler[3]:
    arayuz.bilgi("Her ürün bir sepet, kalemleri ise ürün adından çıkan <b>aktif içerikler</b> ve Trendyol'daki <b>kullanım amacı, cilt tipi, ek özellik</b> etiketleridir. "
                 "Kurallar, hangi içerik ve iddiaların birlikte sunulduğunu gösterir (ör. peptit içeren ürünlerde hyalüronik asit de bulunuyor mu?).")
    a1, a2 = st.columns(2)
    min_sup = a1.slider("Minimum support", 0.005, 0.10, 0.01, step=0.005, format="%.3f")
    min_conf = a2.slider("Minimum confidence", 0.05, 0.9, 0.2, step=0.05)
    oz = v["ozellikler"][v["ozellikler"]["urun_id"].isin(u["urun_id"])]
    kur = analiz.apriori_kurallari(oz, min_sup, min_conf)
    st.caption(f"{oz['urun_id'].nunique()} ürün • {oz['kalem'].nunique()} farklı kalem • {len(kur)} kural")
    if kur.empty:
        st.info("Bu eşiklerle kural yok; değerleri düşürün.")
    else:
        st.plotly_chart(gr.apriori_haritasi(kur), use_container_width=True)
        st.dataframe(kur, use_container_width=True, hide_index=True)
        st.download_button("📥 Kuralları indir (CSV)", kur.to_csv(index=False).encode("utf-8"), "apriori_kurallari.csv", "text/csv")

with sekmeler[4]:
    gecmis = v["fiyat_gecmisi"]
    taramalar = gecmis["zaman"].nunique()
    if taramalar < 2:
        arayuz.bilgi(f"Şu an {taramalar} tarama var. Fiyat ve sıra değişimleri için toplayıcıyı farklı günlerde tekrar çalıştırın; "
                     "her tarama <code>veri/ham</code> klasörüne yeni bir dosya ekler.")
    else:
        d = analiz.fiyat_degisimleri(gecmis)
        d = d[d["urun_id"].isin(u["urun_id"])]
        c1, c2 = st.columns(2)
        c1.markdown("#### 📉 En çok indirime girenler")
        c1.dataframe(d.head(15), use_container_width=True, hide_index=True)
        c2.markdown("#### 🚀 Sırada en çok yükselenler")
        c2.dataframe(d.sort_values("sira_degisimi", ascending=False).head(15), use_container_width=True, hide_index=True)
        secim = st.multiselect("Fiyat geçmişini çiz", d["urun_id"].tolist()[:200], max_selections=6,
                               format_func=lambda i: d.set_index("urun_id").loc[i, "urun"][:60])
        if secim:
            st.plotly_chart(gr.fiyat_gecmisi(gecmis, secim), use_container_width=True)
