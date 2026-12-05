"""AI danışmanı ve model ayrıntıları."""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from ...categories import BOLGELER
from ...viz import charts
from ..common import bant, baslik, bos_durum, filtreler, grafik, hata_goster, istemci, tablo, veri_bandi

TUR_ETIKETI = {"ilgi": ("İlgi göstergesi", "#3B82F6"), "satis": ("Gerçek satış", "#047857"),
               "skor": ("Skor / tahmin", "#7C3AED"), "pazar": ("Pazar gözlemi", "#64748B")}


def _yz(f, favori_dahil=False, min_support=0.01, min_confidence=0.2, kume=None):
    """Aynı parametrelerle ML hesabını oturum içinde bir kez yapar."""
    onbellek = st.session_state.setdefault("_yz_onbellek", {})
    anahtar = json.dumps([f, favori_dahil, min_support, min_confidence, kume, st.session_state.get("_kaynak_id")],
                         sort_keys=True, default=str)
    if anahtar not in onbellek:
        if len(onbellek) > 12:
            onbellek.clear()
        onbellek[anahtar] = hata_goster(istemci().yz, f, favori_dahil, min_support, min_confidence, kume)
    return onbellek[anahtar]


def ai_danisman():
    baslik("AI danışmanı", "Her öneri hesaplanmış bir sayıya ve kaynağına dayanır. Veri yoksa öneri üretilmez.")
    f = filtreler()
    veri_bandi()
    i = istemci()
    with st.form("danisman"):
        c1, c2 = st.columns([1, 2])
        bolge = c1.selectbox("Odak", [None, *BOLGELER], format_func=lambda b: b or "Tüm bölgeler")
        soru = c2.text_input("Sorunuz (isteğe bağlı)", max_chars=500, placeholder="ör. Vücut bakımında hangi alt kategoriye girmeliyim?")
        llm = st.toggle("Dil modeliyle yorumla (Professional+, aylık kotaya sayılır)", value=False)
        gonder = st.form_submit_button("Analiz et", type="primary")
    if gonder:
        st.session_state["_danisman"] = hata_goster(i.danisman, f, bolge, llm, soru or None)
    r = st.session_state.get("_danisman")
    if r:
        if r.get("veri_yok"):
            bos_durum("Analiz edilecek veri yok", "Seçili kapsamda veri bulunmadığı için öneri üretilmedi.")
        for ic in r["icgoruler"]:
            etiket, renk = TUR_ETIKETI.get(ic.get("tur", "pazar"), TUR_ETIKETI["pazar"])
            with st.container(border=True):
                st.markdown(f"<span style='color:{renk};font-size:.75rem;font-weight:700'>{etiket.upper()}</span><br>"
                            f"<b>{ic['baslik']}</b><br>{ic['metin']}", unsafe_allow_html=True)
                st.caption(f"Kanıt: {ic['kanit']} · Kaynak: {ic['kaynak']}")
        if r.get("llm"):
            st.markdown("##### Danışman yorumu")
            st.markdown(r["llm"])
            st.caption("Dil modeli yalnız yukarıdaki kanıtlarla yanıt verir.")
        if r.get("llm_hata"):
            st.info(r["llm_hata"])

    with st.expander("Model ayrıntıları (Apriori, segmentasyon, regresyon, zaman serisi)"):
        t = st.tabs(["Özellik birlikteliği", "Segmentler", "Regresyon", "Zaman serisi"])
        with t[0]:
            bant("Her ürün bir işlemdir; kalemler ürün adındaki içerikler ve kart etiketleridir. <b>Müşteri sepeti değildir.</b>")
            rr = _yz(f)
            m = rr["apriori_meta"]
            st.caption(f"{m['islem']} ürün · {m['kalem_turu']} özellik · {len(rr['apriori'])} kural")
            tablo(rr["apriori"], None, 320)
            if "sepet" in rr:
                st.markdown("**Sepet analizi (sizin siparişleriniz)**")
                tablo(rr["sepet"], None, 260)
        with t[1]:
            m = _yz(f)["segment_meta"]
            if not m.get("yeterli"):
                st.info("Segmentasyon için yeterli ürün yok.")
            else:
                c = st.columns(3)
                c[0].metric("Küme", m["k"])
                c[1].metric("Siluet", f"{m['siluet']:.2f}", help="0,25 altı zayıf ayrışmadır.")
                c[2].metric("Dışarıda kalan", m["disarida"])
                grafik(charts.segmentler(_yz(f)["segment"]))
        with t[2]:
            bant("Hedef: log(1 + değerlendirme) — <b>ilgi göstergesi</b>, satış tahmini değildir. Pipeline + 5 katlı CV.")
            reg = _yz(f)["regresyon"]
            if not reg.get("yeterli"):
                st.info("Yeterli veri yok.")
            else:
                p = reg["performans"]
                st.dataframe(pd.DataFrame(p).rename(columns={"r2_ort": "R²", "r2_std": "± std", "mae_ort": "MAE", "rmse_ort": "RMSE"}).round(3),
                             hide_index=True, width="stretch")
                grafik(charts.katsayilar(pd.DataFrame(reg["katsayilar"]).head(10)))
        with t[3]:
            z = _yz(f)["zaman_serisi"]
            if not z.get("yeterli"):
                st.info(f"En az {z['gerekli_tarama']} geçerli tarama gerekir; şu an {z['mevcut_tarama']}.")
            else:
                grafik(charts.endeks(pd.DataFrame(z["endeks"])))
