"""Kategori bazlı analiz: bir bölge ve alt kategori seçip pazarı derinlemesine inceleme."""
import streamlit as st

from trendyol_cilt import analiz, arayuz, gorsellestirme as gr

arayuz.sayfa_basla("Kategori Analizi", "Seçtiğiniz bakım bölgesi ve alt kategoride fiyat, marka rekabeti, içerik ve öne çıkan ürünler.", "📂")
v = arayuz.veri_veya_dur()
u_tum = arayuz.kenar_cubugu(v["urunler"], v["ozet"])

s1, s2 = st.columns(2)
bolge = s1.selectbox("Bakım bölgesi", sorted(u_tum["bolge"].unique()))
u_bolge = u_tum[u_tum["bolge"] == bolge]
alt_secenek = ["Tümü"] + u_bolge["alt_kategori"].value_counts().index.tolist()
alt = s2.selectbox("Alt kategori", alt_secenek)
u = u_bolge if alt == "Tümü" else u_bolge[u_bolge["alt_kategori"] == alt]
etiket = bolge if alt == "Tümü" else f"{bolge} › {alt}"

if u.empty:
    st.info("Bu seçimde ürün yok.")
    st.stop()

paylar_tum = analiz.marka_paylari(u, ilk=1000)
k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Ürün", len(u))
k2.metric("Marka", u["marka"].nunique())
k3.metric("Medyan fiyat", f"₺{u['fiyat'].median():,.0f}".replace(",", "."))
k4.metric("Ağırlıklı puan", f"{analiz._agirlikli_puan(u):.2f}")
k5.metric("Lider marka payı", f"%{paylar_tum['pay'].iloc[0] * 100:.0f}", delta=paylar_tum["marka"].iloc[0], delta_color="off")
h = analiz.hhi(paylar_tum.set_index("marka")["deger"]) if paylar_tum["deger"].sum() else float("nan")
k6.metric("Yoğunlaşma (HHI)", f"{h:,.0f}".replace(",", "."), delta="yoğun" if h > 2500 else "orta" if h > 1500 else "rekabetçi", delta_color="off")

c1, c2 = st.columns(2)
with c1:
    st.plotly_chart(gr.marka_paylari(analiz.marka_paylari(u, ilk=12), f"{etiket}: marka payı (değerlendirme)"), use_container_width=True)
with c2:
    st.plotly_chart(gr.fiyat_puan(u, renk="alt_kategori" if alt == "Tümü" else "fiyat_bandi"), use_container_width=True)

if alt == "Tümü":
    st.markdown(f"#### {bolge}: alt kategori karşılaştırması")
    ok = analiz.kategori_ozeti(u, "alt_kategori")
    st.dataframe(ok, use_container_width=True, hide_index=True,
                 column_config={"agirlikli_puan": st.column_config.NumberColumn(format="%.2f"),
                                "medyan_fiyat": st.column_config.NumberColumn(format="₺%.0f"),
                                "indirimli_urun_orani": st.column_config.ProgressColumn(min_value=0, max_value=1),
                                "resmi_satici_orani": st.column_config.ProgressColumn(min_value=0, max_value=1),
                                "lider_marka_payi": st.column_config.ProgressColumn(min_value=0, max_value=1),
                                "hhi": st.column_config.NumberColumn(format="%.0f")})

c3, c4 = st.columns(2)
with c3:
    st.markdown("#### 💰 Fiyat bandına göre performans")
    bant = u.groupby("fiyat_bandi", observed=True).agg(urun=("urun_id", "count"), medyan_fiyat=("fiyat", "median"),
                                                        ort_puan=("puan", "mean"), toplam_degerlendirme=("degerlendirme", "sum")).reset_index()
    st.dataframe(bant, use_container_width=True, hide_index=True,
                 column_config={"ort_puan": st.column_config.NumberColumn(format="%.2f"),
                                "medyan_fiyat": st.column_config.NumberColumn(format="₺%.0f")})
    st.caption("Fiyat bantları tüm verinin çeyreklerine göredir.")
with c4:
    st.markdown("#### 🧪 Öne çıkan içerikler")
    ic = analiz.icerik_yayginligi(u.assign(_g="seçim"), "_g")
    if ic.empty:
        st.info("Ürün adlarında tanınan aktif içerik yok.")
    else:
        st.dataframe(ic.drop(columns="_g").sort_values("urun", ascending=False), use_container_width=True, hide_index=True,
                     column_config={"oran": st.column_config.ProgressColumn("ürünlerdeki oranı", min_value=0, max_value=1),
                                    "agirlikli_puan": st.column_config.NumberColumn(format="%.2f"),
                                    "medyan_fiyat": st.column_config.NumberColumn(format="₺%.0f")})

st.markdown("#### 🏆 Kategorinin en çok satanları (Trendyol sırası)")
st.dataframe(u.sort_values("satis_sirasi")[["satis_sirasi", "urun", "marka", "alt_kategori", "fiyat", "puan", "degerlendirme",
                                            "favori", "siparis_sinyali", "kampanya", "cilt_tipi", "url"]].head(30),
             use_container_width=True, hide_index=True,
             column_config={"url": st.column_config.LinkColumn("Trendyol", display_text="Aç"),
                            "puan": st.column_config.NumberColumn(format="%.2f"),
                            "siparis_sinyali": st.column_config.NumberColumn("sipariş sinyali", help="Trendyol kartındaki 'X+ sipariş' bilgisi")})
st.download_button("📥 Bu kategorinin verisini indir (CSV)", u.to_csv(index=False).encode("utf-8"),
                   file_name=f"trendyol_{etiket.replace(' › ', '_').replace(' ', '_')}.csv", mime="text/csv")
