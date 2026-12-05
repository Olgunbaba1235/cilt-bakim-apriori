"""Sayfa 5-6: Yapay zeka analiz merkezi, Fiyat ve kampanya takibi."""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from ...viz import charts
from ..common import bant, baslik, filtreler, grafik, hata_goster, istemci, kaynak_bandi, tablo


def _yz(f, favori_dahil=False, min_support=0.01, min_confidence=0.2, kume=None):
    """Aynı parametrelerle yapılan ML hesabını oturum içinde bir kez çalıştırır (sekmeler her yenilemede çalışır)."""
    onbellek = st.session_state.setdefault("_yz_onbellek", {})
    anahtar = json.dumps([f, favori_dahil, min_support, min_confidence, kume, st.session_state.get("_kaynak_id")],
                         sort_keys=True, default=str)
    if anahtar not in onbellek:
        if len(onbellek) > 12:
            onbellek.clear()
        onbellek[anahtar] = hata_goster(istemci().yz, f, favori_dahil, min_support, min_confidence, kume)
    return onbellek[anahtar]


def yz_merkezi():
    baslik("Yapay zeka analiz merkezi", "Danışman, birliktelik kuralları, segmentasyon, regresyon, anomali ve zaman serisi.")
    kaynak_bandi()
    f = filtreler()
    i = istemci()
    sekme = st.tabs(["AI danışman", "Özellik birlikteliği (Apriori)", "Segmentasyon (K-Means)", "Regresyon", "Anomali",
                     "Zaman serisi"])
    with sekme[0]:
        bant("Her öneri hesaplanmış bir sayıya ve kaynağına dayanır. Dil modeli (varsa) yalnız bu kanıtları kullanır.")
        c1, c2 = st.columns([1, 2])
        bolge = c1.selectbox("Odak bölge", [None, "Yüz", "Göz Çevresi", "Dudak", "Vücut", "Güneş Koruma", "El", "Ayak", "Banyo",
                                            "Duş", "Bakım Yağları", "Bakım Setleri"], format_func=lambda b: b or "Tümü")
        soru = c2.text_input("Danışmana soru (isteğe bağlı)", placeholder="ör. Vücut bakımında hangi alt kategoriye girmeliyim?")
        llm = st.toggle("Dil modeliyle yorumla (Profesyonel/Kurumsal)", value=False)
        if st.button("Analiz et", type="primary"):
            r = hata_goster(i.danisman, f, bolge, llm, soru or None)
            for ic in r["icgoruler"]:
                with st.container(border=True):
                    st.markdown(f"**{ic['baslik']}**  \n{ic['metin']}")
                    st.caption(f"Kanıt: {ic['kanit']} · Kaynak: {ic['kaynak']}")
            if r.get("llm"):
                st.markdown("##### Danışman yorumu")
                st.markdown(r["llm"])
            if r.get("llm_hata"):
                st.info(r["llm_hata"])
    with sekme[1]:
        bant("<b>Ürün özelliği birlikteliği</b>: her ürün bir işlem, kalemleri ürün adındaki içerikler ve Trendyol kart etiketleridir. "
             "Bu bir <b>müşteri sepeti analizi değildir</b>. Sepet analizi yalnız bağlı satıcı hesabının kendi siparişleriyle yapılır.")
        c1, c2 = st.columns(2)
        sup = c1.slider("Minimum support", 0.005, 0.10, 0.01, 0.005, format="%.3f")
        conf = c2.slider("Minimum confidence", 0.05, 0.9, 0.2, 0.05)
        r = _yz(f, False, sup, conf)
        m = r["apriori_meta"]
        st.caption(f"{m['islem']} ürünün en az bir özelliği var · {m['kalem_turu']} farklı özellik · "
                   f"{m['ozelliksiz_urun']} ürün özelliksiz olduğu için dışarıda · {len(r['apriori'])} kural")
        tablo(r["apriori"])
        if "sepet" in r:
            st.markdown("##### Sepet analizi (bağlı satıcı siparişleri)")
            st.caption(f"{r['sepet_meta']['islem']} sipariş · {r['sepet_meta']['cok_urunlu_siparis']} çok ürünlü sipariş")
            tablo(r["sepet"])
    with sekme[2]:
        k = st.select_slider("Küme sayısı", options=["Otomatik (en iyi siluet)", 2, 3, 4, 5, 6, 7, 8])
        r = _yz(f, False, 0.01, 0.2, None if isinstance(k, str) else k)
        m = r["segment_meta"]
        if not m.get("yeterli"):
            st.info("Segmentasyon için yeterli ürün yok.")
        else:
            c = st.columns(3)
            c[0].metric("Küme sayısı", m["k"])
            c[1].metric("Siluet skoru", f"{m['siluet']:.3f}", help="−1..1; 0,25 altı zayıf ayrışma demektir.")
            c[2].metric("Dışarıda kalan ürün", m["disarida"], help="Fiyat, puan ya da değerlendirme sayısı eksik olanlar.")
            sol, sag = st.columns([2, 1])
            with sol:
                grafik(charts.segmentler(r["segment"]))
            with sag:
                grafik(charts.siluet(pd.DataFrame(m["k_secimi"])))
            s = r["segment"]
            st.dataframe(s.groupby("segment").agg(urun=("urun_id", "count"), medyan_fiyat=("fiyat", "median"),
                                                  ort_puan=("puan", "mean"), medyan_degerlendirme=("puan_sayisi", "median")).round(2),
                         width="stretch")
    with sekme[3]:
        bant("Hedef: log(1 + değerlendirme sayısı), bir <b>ilgi göstergesi</b>; satış tahmini değildir. Ön işleme sklearn Pipeline "
             "içinde yalnız eğitim katlarında yapılır (veri sızıntısı yok). Performans 5 katlı çapraz doğrulama ile ölçülür.")
        fav = st.toggle("Favori sayısını açıklayıcı değişken olarak ekle", value=False,
                        help="Favori de bir ilgi göstergesidir; eklenince R² yükselir ama bu, ürün özelliklerinin açıklama gücü değildir.")
        r = _yz(f, fav)["regresyon"]
        if not r.get("yeterli"):
            st.info(f"Yeterli veri yok (n={r.get('n')}).")
        else:
            st.caption(f"n = {r['n']} ürün · eksik veri nedeniyle dışarıda: {r['disarida']}")
            p = r["performans"]
            st.dataframe(p.rename(columns={"r2_ort": "R² (ort.)", "r2_std": "R² (std)", "mae_ort": "MAE", "rmse_ort": "RMSE"}).round(3),
                         hide_index=True, width="stretch")
            sol, sag = st.columns(2)
            with sol:
                grafik(charts.model_performansi(p))
            with sag:
                grafik(charts.katsayilar(r["katsayilar"].head(12)))
    with sekme[4]:
        r = _yz(f)
        st.markdown("##### Kategoriye göre aşırı fiyat (robust z-skoru)")
        tablo(r["anomali"], ["ad", "marka", "yaprak_kategori", "olcu_turu", "fiyat", "birim_fiyat_100", "z", "yon", "url"])
        st.markdown("##### Çok değişkenli anomali (IsolationForest, %3)")
        st.caption("Fiyat, puan, değerlendirme ve indirim birlikte olağandışı olan ürünler. Yardımcı sinyaldir.")
        tablo(r["cok_degiskenli_anomali"], ["ad", "marka", "yaprak_kategori", "fiyat", "puan", "puan_sayisi", "indirim_orani", "url"])
    with sekme[5]:
        z = _yz(f)["zaman_serisi"]
        if not z.get("yeterli"):
            st.info(f"Zaman serisi için en az {z['gerekli_tarama']} geçerli tarama gerekir; şu an {z['mevcut_tarama']} tarama var. "
                    "Günlük güncelleme açıldığında veri birikir.")
        else:
            grafik(charts.endeks(z["endeks"]))
            tablo(z["egilim"])


def fiyat_kampanya():
    baslik("Fiyat ve kampanya takibi", "Taramalar arası fiyat değişimi, kampanya dağılımı ve fiyat alarmları.")
    kaynak_bandi()
    f = filtreler()
    i = istemci()
    t1, t2, t3 = st.tabs(["Fiyat değişimleri", "Kampanyalar", "Alarmlar"])
    with t1:
        r = hata_goster(i.fiyat, f)
        if r["tarama_sayisi"] < 2 or len(r["degisim"]) == 0:
            st.info(f"Karşılaştırma için en az 2 geçerli tarama gerekir; şu an {r['tarama_sayisi']} var.")
        else:
            d = r["degisim"]
            c = st.columns(3)
            c[0].metric("Karşılaştırılan ürün", len(d))
            c[1].metric("Fiyatı düşen", int((d["fiyat_degisim_yuzde"] < 0).sum()))
            c[2].metric("Fiyatı artan", int((d["fiyat_degisim_yuzde"] > 0).sum()))
            tablo(d[d["fiyat_degisim_yuzde"] != 0], ["ad", "marka", "yaprak_kategori", "onceki_fiyat", "fiyat", "fiyat_degisim_yuzde",
                                                     "kampanya_degisti"], 420)
            if len(r.get("degisim_anomalisi", [])):
                st.markdown("##### Olağandışı fiyat değişimleri")
                tablo(r["degisim_anomalisi"], ["ad", "marka", "onceki_fiyat", "fiyat", "fiyat_degisim_yuzde", "z"])
    with t2:
        k = hata_goster(i.kategori, f, "bolge")["kampanya"]
        if len(k):
            pv = k.pivot_table(index="kampanya", columns="bolge", values="oran", fill_value=0)
            pv = pv.loc[pv.max(axis=1).sort_values(ascending=False).index[:15]]
            grafik(charts.isi_haritasi(pv, "Kampanya etiketi taşıyan ürün oranı (ilk 15 kampanya)"))
        else:
            st.caption("Kampanya etiketi yok.")
    with t3:
        a = hata_goster(i.alarmlar)
        o = hata_goster(i.alarm_olaylari)
        st.markdown("##### Tetiklenen alarmlar")
        tablo(o)
        st.markdown("##### Aktif alarmlar")
        if len(a):
            tablo(a)
            sil = st.selectbox("Pasifleştirilecek alarm", a["id"], format_func=lambda x: f"#{x}")
            if st.button("Alarmı kapat"):
                hata_goster(i.alarm_sil, int(sil))
                st.rerun()
        else:
            st.caption("Alarm yok. Ürün analizi sayfasından alarm kurabilirsiniz.")
