"""DermaAI Streamlit arayüzü. Çalıştırma: streamlit run dermaai/ui/app.py"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo kökü (paket kurulmadan çalıştırma için)

import streamlit as st  # noqa: E402

from dermaai.logging_config import kur  # noqa: E402
from dermaai.ui.client import IstemciHatasi, istemci_olustur  # noqa: E402
from dermaai.ui.common import baslik, tema  # noqa: E402
from dermaai.ui.views import danisman, hesap, pazar, satis, takip  # noqa: E402

kur()
st.set_page_config(page_title="DermaAI · Beauty & Skincare Market Intelligence", page_icon="◆", layout="wide",
                   initial_sidebar_state="auto")
tema()

if "istemci" not in st.session_state:
    st.session_state["istemci"] = istemci_olustur(lambda: st.context.ip_address)
    st.session_state["girisli"] = False


def giris_ekrani():
    _, orta, _ = st.columns([1, 1.3, 1])
    with orta:
        baslik("◆ DermaAI", "Beauty & Skincare Market Intelligence")
        t1, t2 = st.tabs(["Giriş", "Ücretsiz deneme (14 gün)"])
        with t1, st.form("giris"):
            e = st.text_input("E-posta", autocomplete="email")
            p = st.text_input("Parola", type="password")
            kod = st.text_input("Doğrulama veya kurtarma kodu (etkinse)", type="password", max_chars=23)
            if st.form_submit_button("Giriş yap", type="primary", width="stretch"):
                try:
                    st.session_state["istemci"].giris(e, p, kod or None)
                    st.session_state["girisli"] = True
                    st.rerun()
                except IstemciHatasi as h:
                    st.error(str(h))
        with t2, st.form("kayit"):
            o = st.text_input("Şirket")
            ad = st.text_input("Ad soyad")
            e = st.text_input("İş e-postası")
            p = st.text_input("Parola (en az 10 karakter)", type="password")
            st.caption("Deneme Starter planıyla başlar. Kredi kartı istenmez.")
            if st.form_submit_button("Hesap oluştur", width="stretch"):
                try:
                    st.session_state["istemci"].kayit(o, e, p, ad)
                    st.session_state["girisli"] = True
                    st.rerun()
                except IstemciHatasi as h:
                    st.error(str(h))


if not st.session_state["girisli"]:
    giris_ekrani()
    st.stop()


def cikis():
    try:
        st.session_state["istemci"].cikis()
    except IstemciHatasi as hata:
        st.session_state["cikis_hatasi"] = str(hata)
    else:
        st.session_state.clear()


def akademik_merkez():
    from akademik.merkez import render
    render()


sayfalar = [
    st.Page(akademik_merkez, title='Akademik Araştırma Merkezi', icon=':material/science:', url_path='akademik'),
    st.Page(pazar.pazar_ozeti, title="Pazar özeti", icon=":material/insights:", url_path="pazar", default=True),
    st.Page(pazar.rakip_analizi, title="Rakip analizi", icon=":material/groups:", url_path="rakip"),
    st.Page(takip.urun_fiyat_takibi, title="Ürün ve fiyat takibi", icon=":material/sell:", url_path="takip"),
    st.Page(satis.satis_analitigi, title="Satış analitiği", icon=":material/payments:", url_path="satis"),
    st.Page(danisman.ai_danisman, title="AI danışmanı", icon=":material/auto_awesome:", url_path="danisman"),
    st.Page(hesap.raporlar, title="Raporlar", icon=":material/description:", url_path="raporlar"),
    st.Page(hesap.hesap_ayarlari, title="Hesap ayarları", icon=":material/settings:", url_path="hesap"),
]
nav = st.navigation(sayfalar)
with st.sidebar:
    st.markdown("### ◆ DermaAI")
    if nav.url_path == "akademik":
        st.caption("Akademik kapsam · Yalnız Trendyol")
    else:
        st.radio("Veri", ["gercek", "demo"], key="veri_modu", horizontal=True,
                 format_func={"gercek": "Gerçek veri", "demo": "Demo veri"}.get,
                 help="Gerçek: yetkili kaynaklardan gelen ticari veri. Demo: karantinadaki örnek veri; ticari karar için kullanılmaz.")
    st.button("Çıkış yap", on_click=cikis, width="stretch")
    if hata := st.session_state.pop("cikis_hatasi", None):
        st.error(hata)
nav.run()
