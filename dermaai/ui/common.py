"""Arayüz ortak parçaları: tema, veri modu, filtreler, boş/yükleniyor/hata durumları, biçimlendirme."""
from __future__ import annotations

import html

import pandas as pd
import streamlit as st

from ..categories import BOLGELER
from ..viz.theme import GRI_CIZGI, GRI_METIN, GRI_ZEMIN, LACIVERT, UYARI, ZUMRUT

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stMarkdown, button, input {{ font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; }}
[data-testid="stSidebar"] {{ background: {LACIVERT}; }}
[data-testid="stSidebar"] * {{ color: #E2E8F0; }}
[data-testid="stSidebar"] [data-baseweb="select"] *, [data-testid="stSidebar"] input {{ color: {LACIVERT}; }}
[data-testid="stSidebarNav"] a[aria-current="page"] {{ background: rgba(16,185,129,.18); border-radius: 8px; }}
.block-container {{ padding-top: 1.4rem; padding-bottom: 3rem; max-width: 1320px; }}
h1, h2, h3, h4, h5 {{ color: {LACIVERT}; letter-spacing: -0.01em; }}
.d-bas h1 {{ font-size: 1.45rem; font-weight: 700; margin: 0; }}
.d-bas p {{ color: {GRI_METIN}; font-size: .92rem; margin: 2px 0 14px; }}
.d-bant {{ background: {GRI_ZEMIN}; border: 1px solid {GRI_CIZGI}; border-radius: 8px; padding: 8px 12px; font-size: .84rem;
          color: {LACIVERT}; margin-bottom: 12px; }}
.d-demo {{ background: #FFFBEB; border: 1px solid #FCD34D; border-left: 5px solid {UYARI}; border-radius: 8px; padding: 10px 14px;
          color: #78350F; font-size: .9rem; margin-bottom: 14px; }}
.d-demo b {{ letter-spacing: .06em; }}
.d-bos {{ border: 1px dashed {GRI_CIZGI}; border-radius: 12px; padding: 28px 22px; text-align: center; background: #fff; margin: 8px 0 16px; }}
.d-bos h4 {{ margin: 0 0 6px; }} .d-bos p {{ color: {GRI_METIN}; margin: 0; font-size: .92rem; }}
div[data-testid="stMetric"] {{ background: #fff; border: 1px solid {GRI_CIZGI}; border-radius: 10px; padding: 10px 14px; }}
div[data-testid="stMetricLabel"] p {{ color: {GRI_METIN}; font-size: .78rem; }}
div[data-testid="stMetricValue"] {{ font-size: 1.35rem; }}
.stButton button[kind="primary"], .stFormSubmitButton button[kind="primary"] {{ background: {ZUMRUT}; border-color: {ZUMRUT}; }}
[data-testid="stSidebar"] .stButton button {{ background: transparent; border: 1px solid rgba(226,232,240,.35); }}
[data-testid="stSidebar"] .stButton button:hover {{ border-color: {ZUMRUT}; }}
[data-testid="stSidebar"] .stButton button p {{ color: #E2E8F0; }}
@media (max-width: 640px) {{
  .block-container {{ padding: 3.6rem .7rem 2rem; }}
  .d-bas h1 {{ font-size: 1.2rem; }}
  div[data-testid="stMetricValue"] {{ font-size: 1.1rem; }}
  div[data-testid="stHorizontalBlock"] {{ gap: .4rem; }}
}}
</style>
"""

TERIM = "Değerlendirme ve favori sayıları ilgi göstergesidir, satış değildir."


def tema():
    st.markdown(CSS, unsafe_allow_html=True)


def baslik(metin: str, alt: str | None = None):
    st.markdown(f"<div class='d-bas'><h1>{metin}</h1>" + (f"<p>{alt}</p>" if alt else "") + "</div>", unsafe_allow_html=True)


def bant(metin: str):
    st.markdown(f"<div class='d-bant'>{metin}</div>", unsafe_allow_html=True)


def bos_durum(baslik_: str, aciklama: str):
    st.markdown(f"<div class='d-bos'><h4>{baslik_}</h4><p>{aciklama}</p></div>", unsafe_allow_html=True)


def istemci():
    return st.session_state["istemci"]


def mod() -> str:
    return st.session_state.get("veri_modu", "gercek")


def hata_goster(fn, *a, **kw):
    """Çağrıyı yapar; hata olursa kullanıcıya anlaşılır mesaj gösterip sayfayı durdurur."""
    from .client import AbonelikHatasi, IstemciHatasi
    try:
        with st.spinner("Yükleniyor…"):
            return fn(*a, **kw)
    except AbonelikHatasi as e:
        bos_durum("Aboneliğiniz aktif değil", f"{e} <br>Hesap ayarları → Abonelik bölümünden plan seçebilirsiniz.")
        st.stop()
    except IstemciHatasi as e:
        if e.kod == 402:
            st.info(f"🔒 {e}")
        else:
            st.error(str(e) + (f" (istek: {e.istek_id})" if e.istek_id else ""))
        st.stop()


_BOLGE_LIMITI = 3  # services.plans.BASLANGIC_BOLGE_LIMITI ile aynı; arayüz yalnız bilgilendirir, sınır backend'dedir


def _bolge_sinirli() -> bool:
    try:  # ödeme onaylanınca plan değişir; önbelleğe alınmaz
        org = (istemci().ben() or {}).get("organizasyon") or {}
    except Exception:
        return False
    return org.get("etkin_plan") == "baslangic"


def veri_bandi() -> dict:
    """Seçili veri modunun kaynağını gösterir. Veri yoksa boş durumu gösterip sayfayı durdurur."""
    m = mod()
    k = hata_goster(istemci().kaynak, m)
    if m == "demo":
        st.markdown("<div class='d-demo'><b>DEMO VERİ</b> · Karantinadaki eski bir Trendyol taramasıdır (robots.txt'de yasak "
                    "<code>sst</code> parametresiyle toplanmıştır). Yalnız ürünü tanımak içindir; ticari karar için kullanmayın.</div>",
                    unsafe_allow_html=True)
    if not k:
        if m == "gercek":
            bos_durum("Henüz gerçek veri yok",
                      "Gerçek veri, yetkili bir kaynak bağlandığında oluşur: <b>Hesap ayarları → Veri kaynakları</b> bölümünden "
                      "Trendyol satıcı hesabınızı bağlayın. Paneli tanımak için soldan <b>Demo veri</b> modunu seçebilirsiniz.")
        else:
            bos_durum("Demo veri yüklenmemiş", "Yönetici `python -m dermaai.cli import-legacy` komutuyla demo veriyi yükleyebilir.")
        st.stop()
    st.session_state["_kaynak_id"] = k["tarama_id"]
    if _bolge_sinirli():
        bant(f"Starter planında analizler aynı anda en fazla {_BOLGE_LIMITI} bakım bölgesini kapsar. Bölgeleri soldaki "
             "<b>Filtreler</b>den seçebilirsiniz; 11 bölgenin tamamı Professional ve Enterprise planlarındadır.")
    if m == "gercek":
        kaynak_adi = {"licensed_file": "Lisanslı veri", "trendyol_public": "Trendyol kamu sayfaları"}.get(k["kaynak"], k["kaynak"])
        if k.get("kaynak_adi"):
            kaynak_adi += f" ({html.escape(k['kaynak_adi'])})"
        bant(f"{kaynak_adi} · Tarama #{k['tarama_id']} · {k['tarih']} · {k['tekil_urun']} ürün. {TERIM}")
    return k


def filtreler() -> dict:
    with st.sidebar.expander("Filtreler", expanded=False):
        bolgeler = st.multiselect("Bakım bölgesi", BOLGELER, key="f_bolge", placeholder="Tümü")
        c1, c2 = st.columns(2)
        fmin = c1.number_input("Min ₺", min_value=0, value=0, step=50, key="f_fmin")
        fmax = c2.number_input("Maks ₺", min_value=0, value=0, step=50, key="f_fmax", help="0 = sınır yok")
        mind = st.number_input("En az değerlendirme", min_value=0, value=0, step=50, key="f_mind")
    return {"bolgeler": bolgeler or None, "fiyat_min": fmin or None, "fiyat_max": fmax or None,
            "min_degerlendirme": mind or None, "mod": mod()}


def tl(x) -> str:
    return "—" if x is None or pd.isna(x) else f"₺{x:,.0f}".replace(",", ".")


def sayi(x) -> str:
    if x is None or pd.isna(x):
        return "—"
    if abs(x) >= 1e6:
        return f"{x/1e6:.1f} Mn".replace(".", ",")
    if abs(x) >= 1e4:
        return f"{x/1e3:.0f} B"
    return f"{x:,.0f}".replace(",", ".")


KOLON = {
    "ad": st.column_config.TextColumn("Ürün", width="large"),
    "urun_adi": st.column_config.TextColumn("Ürün", width="large"),
    "marka": "Marka", "bolge": "Bölge", "yaprak_kategori": "Alt kategori",
    "fiyat": st.column_config.NumberColumn("Fiyat", format="₺%.2f"),
    "onceki_fiyat": st.column_config.NumberColumn("Önceki", format="₺%.2f"),
    "fiyat_degisim_yuzde": st.column_config.NumberColumn("Değişim %", format="%.1f"),
    "birim_fiyat_100": st.column_config.NumberColumn("₺ / 100 ml-g", format="₺%.2f"),
    "puan": st.column_config.NumberColumn("Puan", format="%.2f"),
    "puan_sayisi": st.column_config.NumberColumn("Değerlendirme", format="%d", help="İlgi göstergesi, satış değildir"),
    "favori_sayisi": st.column_config.NumberColumn("Favori", format="%d"),
    "url": st.column_config.LinkColumn("Trendyol", display_text="Aç"),
    "agirlikli_puan": st.column_config.NumberColumn("Puan (ağırlıklı)", format="%.2f"),
    "medyan_fiyat": st.column_config.NumberColumn("Medyan fiyat", format="₺%.0f"),
    "toplam_degerlendirme": st.column_config.NumberColumn("Değerlendirme", format="%d"),
    "firsat_skoru": st.column_config.ProgressColumn("Fırsat skoru", min_value=0, max_value=1, format="%.2f"),
    "urun_firsat_skoru": st.column_config.ProgressColumn("Fırsat skoru", min_value=0, max_value=1, format="%.2f"),
    "degerlendirme_payi": st.column_config.ProgressColumn("Değ. payı", min_value=0, max_value=1, format="%.3f"),
    "lider_marka_degerlendirme_payi": st.column_config.ProgressColumn("Lider payı", min_value=0, max_value=1, format="%.2f"),
    "ciro": st.column_config.NumberColumn("Ciro", format="₺%.0f"),
    "adet": st.column_config.NumberColumn("Adet", format="%d"),
    "siparis": st.column_config.NumberColumn("Sipariş", format="%d"),
    "urun": st.column_config.NumberColumn("Ürün sayısı", format="%d"),
    "kategori_sayisi": st.column_config.NumberColumn("Kategori", format="%d"),
    "oran": st.column_config.NumberColumn("Oran", format="%.2f"),
    "icerik": "İçerik", "kampanya": "Kampanya",
    "barkod": "Barkod", "kategori": "Kategori",
    "son_endeks": st.column_config.NumberColumn("Son endeks (başlangıç 100)", format="%.1f"),
    "gunluk_degisim_puan": st.column_config.NumberColumn("Günlük eğilim (puan)", format="%.3f"),
}


def tablo(df: pd.DataFrame | None, kolonlar: list[str] | None = None, yukseklik: int | None = None, bos: str = "Kayıt yok."):
    if df is None or len(df) == 0:
        st.caption(bos)
        return
    d = df[[k for k in kolonlar if k in df.columns]] if kolonlar else df
    kw = {"height": yukseklik} if yukseklik else {}
    st.dataframe(d, hide_index=True, width="stretch", column_config={k: v for k, v in KOLON.items() if k in d.columns}, **kw)


def grafik(fig):
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False, "responsive": True})
