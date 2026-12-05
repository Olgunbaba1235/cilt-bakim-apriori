"""Sayfa 1-4: Genel bakış, Ürün analizi, Kategori analizi, Rakip ve marka analizi."""
from __future__ import annotations

import streamlit as st

from ...viz import charts
from ..common import baslik, bant, filtreler, grafik, hata_goster, istemci, kaynak_bandi, sayi, tablo, tl


def genel_bakis():
    baslik("Genel bakış", "Trendyol kişisel bakım pazarının özeti: yüzden ayağa 11 bakım bölgesi.")
    kaynak_bandi()
    f = filtreler()
    g = hata_goster(istemci().genel, f)
    c = st.columns(5)
    c[0].metric("Ürün", sayi(g["urun"]))
    c[1].metric("Marka", sayi(g["marka"]))
    c[2].metric("Alt kategori", sayi(g["alt_kategori"]))
    c[3].metric("Medyan fiyat", tl(g["medyan_fiyat"]))
    c[4].metric("Ağırlıklı puan", f"{g['agirlikli_puan']:.2f}" if g["agirlikli_puan"] else "—")
    b = g["bolge_ozeti"]
    sol, sag = st.columns([1, 1.25])
    with sol:
        grafik(charts.yatay_cubuk(b, "toplam_degerlendirme", "bolge", "Bölgelere göre toplam değerlendirme", "Değerlendirme (ilgi göstergesi)"))
    with sag:
        st.markdown("##### Bölge özeti")
        tablo(b, ["bolge", "urun", "marka", "medyan_fiyat", "medyan_birim_fiyat_100", "agirlikli_puan", "lider_marka",
                  "lider_marka_degerlendirme_payi"], 420)


def urun_analizi():
    baslik("Ürün analizi", "Ürün arama, fiyat/performans fırsatları ve fiyatı kategorisine göre aşırı uç ürünler.")
    kaynak_bandi()
    f = filtreler()
    i = istemci()
    df = hata_goster(i.veri, f)
    ara = st.text_input("Ürün ya da marka ara", placeholder="ör. niacinamide, La Roche-Posay, ayak kremi")
    if ara:
        df = df[df["ad"].str.contains(ara, case=False, na=False) | df["marka"].str.contains(ara, case=False, na=False)]
    st.caption(f"{len(df)} ürün")
    tablo(df.sort_values("puan_sayisi", ascending=False, na_position="last"),
          ["ad", "marka", "bolge", "yaprak_kategori", "fiyat", "birim_fiyat_100", "puan", "puan_sayisi", "favori_sayisi",
           "siparis_rozeti_metin", "url"], 380)
    r = hata_goster(i.urun, f)
    t1, t2 = st.tabs(["Ürün fırsat skoru", "Fiyat anomalileri"])
    with t1:
        bant("Skor kendi alt kategorisi içinde hesaplanır: %40 puan, %30 ilgi (değerlendirme), %30 değer (düşük birim fiyat). "
             "Sezgisel bir sıralamadır; satış tahmini değildir.")
        tablo(r["firsat"], ["urun_firsat_skoru", "ad", "marka", "yaprak_kategori", "fiyat", "birim_fiyat_100", "deger_olcusu",
                            "puan", "puan_sayisi", "url"], 420)
    with t2:
        bant("Birim fiyatı (yoksa fiyatı) kendi alt kategorisinin medyanından robust z-skoru ≥ 3,5 uzak olan ürünler. "
             "Yanlış ilan, deneme boy ya da set içerikli ürünler olabilir; inceleme gerektirir.")
        tablo(r["anomali"], ["ad", "marka", "yaprak_kategori", "olcu_turu", "fiyat", "birim_fiyat_100", "z", "yon", "url"])
    with st.expander("Takip listesine ya da fiyat alarmına ekle"):
        secenek = df.dropna(subset=["fiyat"]).head(500)
        if len(secenek):
            sec = st.selectbox("Ürün", secenek["urun_id"], format_func=lambda u: f"{secenek.set_index('urun_id').loc[u, 'marka']} · "
                               f"{str(secenek.set_index('urun_id').loc[u, 'ad'])[:70]}")
            c1, c2, c3 = st.columns(3)
            if c1.button("Takibe al"):
                hata_goster(i.takip_ekle, "urun", sec, secenek.set_index("urun_id").loc[sec, "ad"])
                st.success("Takip listesine eklendi.")
            kural = c2.selectbox("Alarm kuralı", ["yuzde_dusus", "altina_duserse", "yuzde_artis"],
                                 format_func={"yuzde_dusus": "% düşüş", "altina_duserse": "Fiyat altına düşerse", "yuzde_artis": "% artış"}.get)
            esik = c3.number_input("Eşik (% ya da ₺)", min_value=1.0, value=10.0)
            if st.button("Fiyat alarmı kur", type="primary"):
                hata_goster(i.alarm_ekle, sec, kural, esik)
                st.success("Alarm kuruldu. Sonraki geçerli taramada değerlendirilecek.")


def kategori_analizi():
    baslik("Kategori analizi", "Alt kategorilerin büyüklüğü, rekabet yoğunluğu ve fırsat skoru; kategori karşılaştırması.")
    kaynak_bandi()
    f = filtreler()
    i = istemci()
    r = hata_goster(i.kategori, f)
    oz = r["ozet"]
    t1, t2, t3 = st.tabs(["Fırsat skoru", "Kategori tablosu", "Karşılaştır"])
    with t1:
        bant("Fırsat skoru (sezgisel) = %50 ilgi yüzdeliği + %30 memnuniyet açığı + %20 az marka. En az 5 ürünlü alt kategoriler. "
             "Değerlendirme yoğunlaşması (HHI) pazar payı değil, değerlendirme dağılımıdır.")
        if len(r["firsat"]):
            grafik(charts.firsat_haritasi(r["firsat"]))
        tablo(r["firsat"], ["yaprak_kategori", "firsat_skoru", "urun", "marka", "toplam_degerlendirme", "agirlikli_puan",
                            "medyan_fiyat", "lider_marka", "lider_marka_degerlendirme_payi"])
    with t2:
        tablo(oz, None, 520)
        if len(r["icerik"]):
            st.markdown("##### Ürün adında belirtilen aktif içerikler (bölge bazında oran)")
            pv = r["icerik"].pivot(index="icerik", columns="bolge", values="oran").fillna(0)
            grafik(charts.isi_haritasi(pv.loc[pv.max(axis=1).sort_values(ascending=False).index], "İçerik yaygınlığı"))
    with t3:
        secim = st.multiselect("Karşılaştırılacak alt kategoriler (2-6)", oz["yaprak_kategori"].tolist(), max_selections=6)
        if len(secim) >= 2:
            k = oz[oz["yaprak_kategori"].isin(secim)].set_index("yaprak_kategori")
            gosterim = k[["urun", "marka", "medyan_fiyat", "medyan_birim_fiyat_100", "agirlikli_puan", "toplam_degerlendirme",
                          "kampanyali_urun_orani", "lider_marka", "lider_marka_degerlendirme_payi", "degerlendirme_yogunlasmasi_hhi"]].T
            st.dataframe(gosterim, width="stretch")
            if st.button("Bu kategorileri takibe al"):
                for s in secim:
                    hata_goster(i.takip_ekle, "kategori", s, s)
                st.success("Eklendi.")


def rakip_marka():
    baslik("Rakip ve marka analizi", "Değerlendirme payı, fiyat konumu ve rakiplerle ortak kategoriler.")
    kaynak_bandi()
    f = filtreler()
    i = istemci()
    tum = hata_goster(i.marka, f)["ozet"]
    bant("Değerlendirme payı = markanın değerlendirmelerinin seçili kapsamdaki tüm değerlendirmelere oranı. Pazar payı değildir.")
    tablo(tum.head(100), ["marka", "urun", "bolge_sayisi", "kategori_sayisi", "toplam_degerlendirme", "degerlendirme_payi",
                          "agirlikli_puan", "medyan_fiyat", "medyan_birim_fiyat_100", "kampanyali_oran"], 360)
    takip = hata_goster(i.takip_listesi)
    takipteki = takip[takip["tur"] == "marka"]["referans"].tolist() if len(takip) else []
    rakipler = st.multiselect("Karşılaştırılacak markalar (takip listeniz önceden seçilidir)", tum["marka"].tolist(),
                              default=[m for m in takipteki if m in set(tum["marka"])][:6], max_selections=8)
    c1, _ = st.columns([1, 3])
    if c1.button("Seçili markaları takibe al") and rakipler:
        for m in rakipler:
            hata_goster(i.takip_ekle, "marka", m, m)
        st.success("Takip listesi güncellendi.")
    if len(rakipler) >= 2:
        r = hata_goster(i.marka, f, rakipler)["rakip"]
        st.markdown("##### Rakip özeti")
        tablo(r["ozet"], ["marka", "urun", "toplam_degerlendirme", "degerlendirme_payi", "agirlikli_puan", "medyan_fiyat",
                          "medyan_birim_fiyat_100", "ort_indirim", "kampanyali_oran"])
        st.markdown("##### Ortak alt kategorilerde konum")
        oc = r["ortak_kategoriler"]
        if len(oc):
            pv = oc.pivot_table(index="yaprak_kategori", columns="marka", values="medyan_fiyat")
            st.dataframe(pv.style.format("₺{:,.0f}", na_rep="—"), width="stretch")
        else:
            st.caption("Seçili markaların ortak alt kategorisi yok.")
