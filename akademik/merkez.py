"""Trendyol web araştırması. Etkin veri yokken grafikleri örnekle doldurmaz."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import streamlit as st

from akademik.izin import DB, ENGINE, gates
from akademik.katalog import snapshot, status
from akademik.sorular import QUESTIONS

TABS = ["Toplama durumu", "Çekilen ürünler", "Veri temizleme", "Araştırma soruları", "İzin ve kaynaklar"]
LABELS = {
    "ad": "Ürün adı", "marka": "Marka", "kategori": "Kategori", "fiyat": "Fiyat (TL)",
    "onceki_fiyat": "Önceki fiyat (TL)", "indirim_yuzde": "İndirim (%)", "puan": "Puan",
    "degerlendirme_sayisi": "Değerlendirme sayısı", "aciklama": "Açıklama",
    "icerik": "İçerik beyanı", "url": "Ürün URL’si", "zaman": "Toplama zamanı (UTC)",
}


def pipeline(progress, errors):
    if errors:
        st.warning("Tarama durdu. Canlı erişim için gerekli izinler doğrulanamadı.")
    else:
        st.info("Yerel kapsam denetimi geçti. Her URL için canlı robots kontrolü gerekir.")
    with st.container(border=True):
        st.subheader("Son tarama")
        if not progress:
            st.caption("Ürün veya kategori isteği gönderilmiş bir akademik tur yok.")
        else:
            st.caption(f'{progress["durum"]} · Son kayıt {progress["zaman"]} UTC')
            if progress.get("hata"):
                st.warning("Tur yayımlanmadı. Hata türü • " + progress["hata"])
        total = progress.get("hedef", 0)
        done = progress.get("sayfa", 0)
        st.progress(min(1.0, done / total) if total else 0.0,
                    text=f"{done} sayfa işlendi · {total} izinli adres kuyruğa alındı")
        for col, (title, field) in zip(st.columns(4), [
            ("HTTP isteği", "istek"), ("Ham satır", "ham"), ("Tekil varyant", "tekil"), ("Kaydedilen ürün", "urun")
        ]):
            col.metric(title, progress.get(field, 0))
        st.caption("İstek sayacına robots.txt ve yeniden denemeler de girer. Kuyruk keşif sırasında büyüyebilir.")
    if errors:
        st.markdown("#### Eksik koşullar")
        for reason in errors:
            st.write("• " + reason)
    else:
        st.caption("Yerel terminalden izinli tur komutu")
        st.code(r".\.venv\Scripts\python.exe -B -m akademik.aktar --tara", language="powershell")
    st.caption("Kaynak motoru • " + ("Bulundu" if (ENGINE / "source.py").exists() else "Bulunamadı"))


def catalog(frame):
    if frame.empty:
        st.info("Gösterilecek doğrulanmış Trendyol ürünü yok.")
        st.write("Beklenen alanlar")
        st.caption(" · ".join(LABELS.values()))
        return
    left, right = st.columns(2)
    category = left.selectbox("Kategori", ["Tümü", *sorted(frame.kategori.dropna().unique())])
    term = right.text_input("Ürün adı veya marka")
    if category != "Tümü":
        frame = frame[frame.kategori == category]
    if term:
        frame = frame[(frame.ad + " " + frame.marka.fillna("")).str.contains(term, case=False, regex=False)]
    st.caption(f"{frame.urun_id.nunique()} ürün · {len(frame)} ürün ve varyant satırı")
    st.dataframe(frame[list(LABELS)].rename(columns=LABELS), hide_index=True,
                 column_config={LABELS["url"]: st.column_config.LinkColumn("Ürün URL’si", display_text="Trendyol")})


def cleaning(progress, frame):
    st.subheader("Son turdaki satır akışı")
    steps = [("Ayrıştırılan", "ham"), ("Kapsam veya alan nedeniyle elenen", "elenen"),
             ("Yinelenen", "tekrar"), ("Tekil", "tekil")]
    st.dataframe(pd.DataFrame([{"Aşama": k, "Satır": progress.get(v, 0)} for k, v in steps]), hide_index=True)
    st.caption("Kimlik, ürün numarası ve varyanttan oluşur. Çelişki varsa tur yayımlanmaz. "
               "Fiyat tek teklif ve TL için tutulur. Eksik değerlere sıfır atanmaz.")
    if frame.empty:
        st.info("Alan doluluk oranları ilk doğrulanmış turdan sonra hesaplanacak.")
        return
    missing = frame[list(LABELS)].rename(columns=LABELS).isna().sum()
    st.subheader("Etkin kesitte saklanmayan veya eksik alanlar")
    st.dataframe(pd.DataFrame({"Adet": missing, "Yüzde": (100 * missing / len(frame)).round(2)}))


def questions(run):
    if not run:
        st.info("Analiz için doğrulanmış Trendyol verisi bekleniyor. Henüz sayısal bulgu yok.")
    elif st.button("Etkin turu analiz et", type="primary"):
        from akademik.analiz import analyze

        with st.spinner("Yalnız etkin Trendyol turu analiz ediliyor…"):
            key, values = analyze()
            st.session_state["ty_results"] = (key, values)
    key, values = st.session_state.get("ty_results", (None, {}))
    for i, (title, method, limit) in enumerate(QUESTIONS, start=1):
        with st.expander(f"{i}. {title}", expanded=i == 1):
            st.write(method)
            st.caption(limit)
            if run and key == run["kimlik"]:
                if i in values:
                    st.json(values[i])
                else:
                    st.write("Uygun alanlar veya yeterli grup bulunamadı.")


def render():
    st.caption("DERMAAI   /   WEB SCRAPING   /   TRENDYOL")
    st.title("Akademik Araştırma Merkezi")
    st.caption("Kozmetik ve kişisel bakım · Yalnız yazılı izin kapsamındaki Trendyol sayfaları")
    tab = st.radio("Araştırma alanı", TABS, horizontal=True, label_visibility="collapsed")
    initial = status()
    running = initial.get("durum") in {"Başlatılıyor", "Taranıyor", "Doğrulanıyor"}

    @st.fragment(run_every="5s" if running else None)
    def view():
        _, errors = gates()
        progress = status()
        run, frame = None, pd.DataFrame()
        if not errors and DB.is_file():
            try:
                run, rows = snapshot()
                frame = pd.DataFrame(rows)
                st.caption(f'Etkin tur · {run["bitis"]} · {frame.urun_id.nunique()} ürün')
            except (PermissionError, OSError, ValueError, sqlite3.Error, KeyError, TypeError):
                st.error("Etkin kesit doğrulanamadı. Ürünler ve analiz kapalı.")
        if not run:
            st.session_state.pop("ty_results", None)
        if tab == TABS[0]:
            pipeline(progress, errors)
        elif tab == TABS[1]:
            catalog(frame)
        elif tab == TABS[2]:
            cleaning(progress, frame)
        elif tab == TABS[3]:
            questions(run)
        else:
            st.subheader("Veri kullanım sınırları")
            st.write("Trendyol alıcı sözleşmesi otomatik erişim için önceden yazılı izin arıyor. "
                     "Robots kuralları ayrıca denetlenir. API kredisi saklama veya yayımlama hakkı sağlamaz.")
            st.markdown("[robots.txt](https://www.trendyol.com/robots.txt) · "
                        "[Kullanım koşulları](https://www.trendyol.com/kullanim_kosullari) · "
                        "[Üyelik sözleşmesi](https://www.trendyol.com/s/alici-uyelik-sozlesmesi)")
            st.write("Karantina, test verileri ve diğer kataloglar kapalı. Rapor, sunum ve teslim paketi oluşturulmadı.")
            st.caption("Ayrıntılı inceleme • akademik/TARAMA_NOTU.md")
    view()
    if st.button("Durumu yenile"):
        st.rerun()


if __name__ == "__main__":
    st.set_page_config(page_title="DermaAI · Trendyol", layout="wide")
    render()
