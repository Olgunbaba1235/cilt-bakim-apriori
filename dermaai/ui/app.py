"""DermaAI Streamlit arayüzü. Çalıştırma: streamlit run dermaai/ui/app.py"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo kökü (paket kurulmadan çalıştırma için)

import streamlit as st  # noqa: E402

from dermaai.ui.client import IstemciHatasi, istemci_olustur  # noqa: E402
from dermaai.ui.common import baslik, tema  # noqa: E402
from dermaai.ui.views import operasyon, pazar, zeka  # noqa: E402

st.set_page_config(page_title="DermaAI · Beauty Market Intelligence", page_icon="◆", layout="wide")
tema()

if "istemci" not in st.session_state:
    st.session_state["istemci"] = istemci_olustur()
    st.session_state["girisli"] = False


def giris_ekrani():
    sol, orta, sag = st.columns([1, 1.2, 1])
    with orta:
        baslik("DermaAI", "Beauty Market Intelligence · Trendyol kişisel bakım pazarı")
        t1, t2 = st.tabs(["Giriş", "Yeni hesap (14 gün deneme)"])
        with t1, st.form("giris"):
            e = st.text_input("E-posta")
            p = st.text_input("Parola", type="password")
            if st.form_submit_button("Giriş yap", type="primary", width="stretch"):
                try:
                    st.session_state["istemci"].giris(e, p)
                    st.session_state["girisli"] = True
                    st.rerun()
                except IstemciHatasi as h:
                    st.error(str(h))
        with t2, st.form("kayit"):
            o = st.text_input("Şirket / organizasyon")
            ad = st.text_input("Ad soyad")
            e = st.text_input("İş e-postası")
            p = st.text_input("Parola (en az 10 karakter)", type="password")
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
    st.session_state.clear()
    st.rerun()


sayfalar = {
    "Pazar": [
        st.Page(pazar.genel_bakis, title="Genel bakış", url_path="genel", default=True),
        st.Page(pazar.urun_analizi, title="Ürün analizi", url_path="urun"),
        st.Page(pazar.kategori_analizi, title="Kategori analizi", url_path="kategori"),
        st.Page(pazar.rakip_marka, title="Rakip ve marka analizi", url_path="marka"),
    ],
    "Zeka": [
        st.Page(zeka.yz_merkezi, title="Yapay zeka analiz merkezi", url_path="yz"),
        st.Page(zeka.fiyat_kampanya, title="Fiyat ve kampanya takibi", url_path="fiyat"),
    ],
    "Veri": [
        st.Page(operasyon.veri_toplama, title="Veri toplama merkezi", url_path="toplama"),
        st.Page(operasyon.veri_kalite, title="Veri işleme ve kalite", url_path="kalite"),
        st.Page(operasyon.gorsellestirme, title="Veri görselleştirme", url_path="gorsel"),
    ],
    "Hesap": [
        st.Page(operasyon.raporlama, title="Raporlama", url_path="rapor"),
        st.Page(operasyon.hesap, title="Kullanıcı ve abonelik", url_path="hesap"),
    ],
}
with st.sidebar:
    st.markdown("### ◆ DermaAI")
    st.caption("Beauty Market Intelligence")
nav = st.navigation(sayfalar)
with st.sidebar:
    st.divider()
    st.button("Çıkış yap", on_click=cikis)
nav.run()
