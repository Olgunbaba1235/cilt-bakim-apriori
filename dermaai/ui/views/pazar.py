"""Pazar özeti ve Rakip analizi."""
from __future__ import annotations

import streamlit as st

from ...viz import charts
from ..common import baslik, filtreler, grafik, hata_goster, istemci, sayi, tablo, tl, veri_bandi


def pazar_ozeti():
    baslik("Pazar özeti", "Trendyol kişisel bakım pazarı: yüzden ayağa 11 bakım bölgesi.")
    f = filtreler()
    veri_bandi()
    i = istemci()
    g = hata_goster(i.genel, f)
    c = st.columns(4)
    c[0].metric("Ürün", sayi(g["urun"]))
    c[1].metric("Marka", sayi(g["marka"]))
    c[2].metric("Medyan fiyat", tl(g["medyan_fiyat"]))
    c[3].metric("Ağırlıklı puan", f"{g['agirlikli_puan']:.2f}" if g["agirlikli_puan"] else "—")

    sol, sag = st.columns([1, 1])
    with sol:
        st.markdown("##### Bölgeler")
        tablo(g["bolge_ozeti"], ["bolge", "urun", "marka", "medyan_fiyat", "agirlikli_puan", "toplam_degerlendirme", "lider_marka"], 430)
    with sag:
        st.markdown("##### Fırsat skoru en yüksek alt kategoriler")
        k = hata_goster(i.kategori, f)
        tablo(k["firsat"].head(10) if len(k["firsat"]) else None,
              ["yaprak_kategori", "firsat_skoru", "urun", "marka", "agirlikli_puan", "lider_marka"], 430,
              bos="En az 5 ürünlü alt kategori yok.")
    with st.expander("Fırsat skoru nasıl hesaplanır?"):
        st.write("Sezgisel bir skordur: %50 ilgi (değerlendirme sayısı yüzdeliği) + %30 memnuniyet açığı (düşük puan) + "
                 "%20 az rekabet (az marka). Satış tahmini değildir.")
        if len(k["firsat"]):
            grafik(charts.firsat_haritasi(k["firsat"]))


def rakip_analizi():
    baslik("Rakip analizi", "Markaların değerlendirme payı, fiyat konumu ve ortak kategorilerdeki rekabet.")
    f = filtreler()
    veri_bandi()
    i = istemci()
    tum = hata_goster(i.marka, f)["ozet"]
    takip = hata_goster(i.takip_listesi)
    takipteki = takip[takip["tur"] == "marka"]["referans"].tolist() if len(takip) else []
    markalar = tum["marka"].tolist()
    secim = st.multiselect("Karşılaştırılacak markalar", markalar, default=[m for m in takipteki if m in set(markalar)][:6],
                           max_selections=8, placeholder="Marka seçin (takip listeniz önceden seçilir)")
    if secim:
        c1, _ = st.columns([1, 3])
        if c1.button("Seçimi takip listesine kaydet"):
            for m in secim:
                hata_goster(i.takip_ekle, "marka", m, m)
            st.toast("Takip listesi güncellendi.")
    if len(secim) >= 2:
        r = hata_goster(i.marka, f, secim)["rakip"]
        tablo(r["ozet"], ["marka", "urun", "toplam_degerlendirme", "degerlendirme_payi", "agirlikli_puan", "medyan_fiyat",
                          "kampanyali_oran"])
        oc = r["ortak_kategoriler"]
        st.markdown("##### Ortak alt kategorilerde medyan fiyat")
        if len(oc):
            pv = oc.pivot_table(index="yaprak_kategori", columns="marka", values="medyan_fiyat")
            st.dataframe(pv.style.format("₺{:,.0f}", na_rep="—"), width="stretch")
        else:
            st.caption("Seçili markaların ortak alt kategorisi yok.")
    else:
        st.caption("Karşılaştırma için en az iki marka seçin.")
    st.markdown("##### Tüm markalar")
    st.caption("Değerlendirme payı = markanın değerlendirmelerinin kapsamdaki tüm değerlendirmelere oranı. Pazar payı değildir.")
    tablo(tum.head(100), ["marka", "urun", "kategori_sayisi", "toplam_degerlendirme", "degerlendirme_payi", "agirlikli_puan",
                          "medyan_fiyat"], 420)
