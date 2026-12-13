"""Ürün ve fiyat takibi: arama, fiyat değişimi, alarmlar, anomaliler."""
from __future__ import annotations

import streamlit as st

from ..common import bant, baslik, filtreler, hata_goster, istemci, mod, tablo, veri_bandi

KURAL_ETIKETI = {"yuzde_dusus": "% düşüş", "altina_duserse": "Fiyat altına düşerse", "yuzde_artis": "% artış"}


def urun_fiyat_takibi():
    baslik("Ürün ve fiyat takibi", "Ürün arayın, takibe alın ve fiyat alarmı kurun.")
    f = filtreler()
    veri_bandi()
    i = istemci()
    t1, t2, t3 = st.tabs(["Ürünler", "Fiyat değişimleri", "Alarmlar"])
    with t1:
        df = hata_goster(i.veri, f)
        ara = st.text_input("Ara", placeholder="Ürün ya da marka: niacinamide, ayak kremi, La Roche-Posay…")
        if ara:
            df = df[df["ad"].str.contains(ara, case=False, na=False, regex=False)
                    | df["marka"].str.contains(ara, case=False, na=False, regex=False)]
        st.caption(f"{len(df)} ürün")
        tablo(df.sort_values("puan_sayisi", ascending=False, na_position="last"),
              ["ad", "marka", "yaprak_kategori", "fiyat", "birim_fiyat_100", "puan", "puan_sayisi", "url"], 380)
        if len(df) and mod() == "gercek":
            with st.form("alarm"):
                st.markdown("**Takip ve alarm**")
                secenek = df.dropna(subset=["fiyat"]).head(300).set_index("urun_id")
                uid = st.selectbox("Ürün", secenek.index, format_func=lambda u: f"{secenek.loc[u, 'marka']} · {str(secenek.loc[u, 'ad'])[:60]}")
                c1, c2 = st.columns(2)
                kural = c1.selectbox("Alarm kuralı", list(KURAL_ETIKETI), format_func=KURAL_ETIKETI.get)
                esik = c2.number_input("Eşik (% ya da ₺)", min_value=1.0, value=10.0)
                b1, b2 = st.columns(2)
                takibe = b1.form_submit_button("Takibe al")
                alarm = b2.form_submit_button("Alarm kur", type="primary")
            if takibe:
                hata_goster(i.takip_ekle, "urun", uid, str(secenek.loc[uid, "ad"])[:300])
                st.toast("Takip listesine eklendi.")
            if alarm:
                hata_goster(i.alarm_ekle, uid, kural, esik)
                st.toast("Alarm kuruldu; bir sonraki geçerli taramada değerlendirilecek.")
        elif mod() == "demo":
            st.caption("Takip ve alarm yalnız gerçek veride kurulabilir.")
        with st.expander("Kategorisine göre aşırı fiyatlı/ucuz ürünler"):
            r = hata_goster(i.urun, f)
            st.caption("Birim fiyatı kendi alt kategorisinin medyanından robust z ≥ 3,5 uzak. Yanlış ilan ya da deneme boy olabilir.")
            tablo(r["anomali"], ["ad", "marka", "yaprak_kategori", "fiyat", "birim_fiyat_100", "yon", "url"])
    with t2:
        r = hata_goster(i.fiyat, f)
        d = r["degisim"]
        if r["tarama_sayisi"] < 2 or d is None or len(d) == 0:
            st.info(f"Fiyat değişimi için en az iki geçerli tarama gerekir (şu an {r['tarama_sayisi']}).")
        else:
            c = st.columns(3)
            c[0].metric("Karşılaştırılan ürün", len(d))
            c[1].metric("Fiyatı düşen", int((d["fiyat_degisim_yuzde"] < 0).sum()))
            c[2].metric("Fiyatı artan", int((d["fiyat_degisim_yuzde"] > 0).sum()))
            tablo(d[d["fiyat_degisim_yuzde"] != 0], ["ad", "marka", "yaprak_kategori", "onceki_fiyat", "fiyat", "fiyat_degisim_yuzde",
                                                     "kampanya_degisti"], 420)
        st.markdown("##### Fiyat endeksi")
        etiket = {"bolge": "Bakım bölgesi", "marka": "Marka", "yaprak_kategori": "Alt kategori"}
        grup = st.selectbox("Kırılım", list(etiket), format_func=etiket.get)
        e = hata_goster(i.fiyat_endeksi, f, grup)
        if not e["yeterli"]:
            st.info(f"Fiyat endeksi için en az {e['gerekli_tarama']} geçerli tarama gerekir (şu an {e['mevcut_tarama']}).")
        else:
            st.caption("Her iki taramada da bulunan ürünlerin medyan fiyat oranı zincirlenir. Yeterli eşleşmesi olmayan "
                       "gruplar eğilim tablosunda gösterilmez.")
            tablo(e["egilim"], [grup, "son_endeks", "gunluk_degisim_puan"], bos="Eğilim için yeterli eşleşen ürün yok.")
    with t3:
        o = hata_goster(i.alarm_olaylari)
        a = hata_goster(i.alarmlar)
        st.markdown("##### Tetiklenen alarmlar")
        tablo(o, ["zaman", "ad", "marka", "kural", "esik", "onceki_fiyat", "yeni_fiyat"], bos="Henüz tetiklenen alarm yok.")
        st.markdown("##### Aktif alarmlar")
        if len(a):
            tablo(a, ["id", "ad", "marka", "kural", "esik"])
            sil = st.selectbox("Kapatılacak alarm", a["id"], format_func=lambda x: f"#{x}")
            if st.button("Alarmı kapat"):
                hata_goster(i.alarm_sil, int(sil))
                st.rerun()
        else:
            st.caption("Aktif alarm yok. Ürünler sekmesinden kurabilirsiniz.")
        bant("Alarmlar yalnız gerçek (karantinada olmayan) taramalarda değerlendirilir.")
