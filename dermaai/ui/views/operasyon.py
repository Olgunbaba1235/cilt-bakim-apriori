"""Sayfa 7-11: Veri toplama merkezi, Veri işleme ve kalite, Veri görselleştirme, Raporlama, Kullanıcı ve abonelik."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from ...categories import KATEGORILER
from ...viz import charts
from ..common import bant, baslik, filtreler, grafik, hata_goster, istemci, kaynak_bandi, tablo

DURUM = {"success": "✅ Başarılı", "partial": "🟡 Kısmi", "failed": "❌ Başarısız", "blocked": "⛔ Engellendi", "running": "⏳ Sürüyor"}


def veri_toplama():
    baslik("Veri toplama merkezi", "Yetkili kaynaklar, tarama geçmişi ve yeni tarama.")
    i = istemci()
    st.markdown("""
**Kaynaklar**
1. **Trendyol satıcı API'si (önerilen, yetkili):** Bağlı satıcı hesabının kendi sipariş ve ürün verisi. Gerçek satış rakamları yalnız buradan gelir.
2. **Trendyol kamu kategori sayfaları:** Varsayılan olarak **kapalıdır** (`TRENDYOL_PUBLIC_COLLECTION_ENABLED`). Açıldığında:
   - robots.txt her taramada yeniden okunur; okunamazsa tarama başlamaz,
   - her URL robots.txt'ye karşı denetlenir; `sst` gibi yasak parametreler kullanılmaz,
   - HTTP 403/429 gibi engellerde tarama durur, engel aşılmaya çalışılmaz,
   - kapsama ve kalite eşiğini geçmeyen tarama aktif veri setinin üzerine yazılmaz.
""")
    tar = hata_goster(i.taramalar)
    if len(tar):
        t = tar.assign(durum=tar["durum"].map(DURUM).fillna(tar["durum"]), kapsama=tar["kapsama"].map(lambda v: f"%{v*100:.0f}"),
                       robots_uyumlu=tar["robots_uyumlu"].map({True: "Evet", False: "Hayır"}),
                       terfi=tar["terfi"].map({True: "Aktif veri", False: "—"}))
        st.markdown("##### Tarama geçmişi")
        st.dataframe(t[["id", "kaynak", "baslangic", "durum", "robots_uyumlu", "basarili_sayfa", "planlanan_sayfa", "kapsama",
                        "tekil_urun", "terfi"]], hide_index=True, width="stretch")
    else:
        st.info("Henüz tarama yok.")
    with st.expander("Taranan Trendyol kategorileri"):
        st.dataframe(pd.DataFrame([{"id": k.id, "kategori": k.ad, "varsayılan bölge": k.varsayilan_bolge,
                                    "url": f"https://www.trendyol.com{k.yol}"} for k in KATEGORILER]),
                     hide_index=True, width="stretch", column_config={"url": st.column_config.LinkColumn()})
    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.markdown("**Kamu taraması başlat** (yönetici)")
        sayfa = st.number_input("Kategori başına sayfa", 1, 20, 3)
        if st.button("Taramayı başlat"):
            kutu = st.empty()
            satirlar: list[str] = []

            def gunluk(m):
                satirlar.append(m)
                kutu.code("\n".join(satirlar[-20:]))
            r = hata_goster(i.kamu_tarama, sayfa, gunluk)
            (st.success if r["terfi"] else st.warning)(
                f"Tarama #{r['tarama_id']}: {DURUM.get(r['durum'], r['durum'])}. "
                + ("Aktif veri setine alındı." if r["terfi"] else "Aktif veri seti değişmedi: " + "; ".join(r["gerekceler"] or [])))
    with c2, st.container(border=True):
        st.markdown("**Trendyol satıcı API bağlantısı** (yönetici, Profesyonel+)")
        sid = st.text_input("Satıcı ID")
        anahtar = st.text_input("API Key", type="password")
        sir = st.text_input("API Secret", type="password")
        st.caption("Satıcı panelinde Hesap Bilgilerim → Entegrasyon Bilgileri. Anahtarlar şifreli saklanır.")
        b1, b2 = st.columns(2)
        if b1.button("Bağlantıyı kaydet") and sid and anahtar and sir:
            hata_goster(i.satici_baglanti, sid, anahtar, sir)
            st.success("Kaydedildi.")
        if b2.button("Son 30 günü senkronize et"):
            r = hata_goster(i.satici_senkron, 30)
            st.info(f"Senkron #{r['tarama_id']}: {DURUM.get(r['durum'], r['durum'])}, {r['satir']} sipariş satırı.")
    oz = hata_goster(i.satici_ozet)
    if len(oz):
        st.markdown("##### Bağlı satıcının gerçek satışları (iptal/iade hariç)")
        st.dataframe(oz, hide_index=True, width="stretch")


def veri_kalite():
    baslik("Veri işleme ve kalite merkezi", "Her taramanın kalite raporu, hata kayıtları ve terfi kararı.")
    i = istemci()
    tar = hata_goster(i.taramalar)
    if not len(tar):
        st.info("Henüz tarama yok.")
        return
    tid = st.selectbox("Tarama", tar["id"], format_func=lambda x: f"#{x} · {tar.set_index('id').loc[x, 'kaynak']} · "
                       f"{tar.set_index('id').loc[x, 'baslangic']}")
    d = hata_goster(i.tarama, int(tid))
    c = st.columns(4)
    c[0].metric("Durum", DURUM.get(d["durum"], d["durum"]))
    c[1].metric("Kapsama", f"%{(d['kapsama'] or 0)*100:.0f}")
    c[2].metric("Aktif veri seti", "Evet" if d["terfi"] else "Hayır")
    k = d.get("kalite") or {}
    c[3].metric("Tekil ürün", k.get("tekil_urun", "—"))
    if d.get("notlar"):
        bant(d["notlar"], uyari=True)
    if d.get("terfi_gerekceleri"):
        st.warning("Terfi edilmedi: " + "; ".join(d["terfi_gerekceleri"]))
    if k:
        sol, sag = st.columns(2)
        with sol:
            st.markdown("##### Eksik değer oranları")
            st.caption("Eksik değerler sıfırla doldurulmaz; analizlerde ilgili kayıt dışarıda bırakılır.")
            e = pd.DataFrame({"alan": list(k["eksik_oranlari"]), "eksik": list(k["eksik_oranlari"].values())})
            st.dataframe(e, hide_index=True, width="stretch",
                         column_config={"eksik": st.column_config.ProgressColumn("Eksik oranı", min_value=0, max_value=1, format="%.3f")})
        with sag:
            st.markdown("##### Kontroller")
            st.write({"kayıt": k["kayit"], "tekil ürün": k["tekil_urun"], "tekrar eden kayıt (tekilleştirildi)": k["tekrar_eden"],
                      "reklam kartı oranı (analiz dışı)": round(k["reklam_orani"], 3), **{f"geçersiz: {a}": v for a, v in k["gecersiz"].items()},
                      "aşırı uç fiyat": k["aykiri_fiyat"]})
            for s in k.get("sorunlar", []):
                st.markdown(f"- **{s['seviye']}**: {s['mesaj']}")
    st.markdown("##### Hata kayıtları")
    tablo(d["hatalar"])


def gorsellestirme():
    baslik("Veri görselleştirme", "Seçtiğiniz kapsam için temel görünümler.")
    kaynak_bandi()
    f = filtreler()
    df = hata_goster(istemci().veri, f)
    gorunum = st.radio("Görünüm", ["Pazar haritası", "Fiyat ve puan", "Fiyat dağılımı"], horizontal=True)
    if gorunum == "Pazar haritası":
        grafik(charts.agac(df))
    elif gorunum == "Fiyat ve puan":
        renk = st.selectbox("Renk", ["bolge", "fiyat_bandi"], format_func={"bolge": "Bölge", "fiyat_bandi": "Kategori içi fiyat bandı"}.get)
        grafik(charts.fiyat_puan(df, renk))
    else:
        c1, c2 = st.columns(2)
        grup = c1.selectbox("Grup", ["bolge", "yaprak_kategori"], format_func={"bolge": "Bölge", "yaprak_kategori": "Alt kategori"}.get)
        olcu = c2.selectbox("Ölçü", ["fiyat", "birim_fiyat_100"], format_func={"fiyat": "Fiyat", "birim_fiyat_100": "100 ml/g birim fiyat"}.get)
        d = df
        if grup == "yaprak_kategori":
            ust = d["yaprak_kategori"].value_counts().head(20).index
            d = d[d["yaprak_kategori"].isin(ust)]
        grafik(charts.fiyat_kutusu(d, grup, olcu))


def raporlama():
    baslik("Raporlama", "Filtrelediğiniz kapsamı Excel ya da PDF olarak indirin. Her rapor veri kaynağını ve tarama tarihini içerir.")
    kaynak_bandi()
    f = filtreler()
    i = istemci()
    kapsam = st.text_input("Rapor başlığı / kapsam", value=", ".join(f["bolgeler"]) if f["bolgeler"] else "Tüm bölgeler")
    c1, c2 = st.columns(2)
    if c1.button("Excel raporu hazırla", width="stretch"):
        st.session_state["rapor_xlsx"] = hata_goster(i.rapor, f, "xlsx", kapsam)
    if c2.button("PDF raporu hazırla (Profesyonel+)", width="stretch"):
        st.session_state["rapor_pdf"] = hata_goster(i.rapor, f, "pdf", kapsam)
    if st.session_state.get("rapor_xlsx"):
        c1.download_button("⬇ Excel indir", st.session_state["rapor_xlsx"], "dermaai_rapor.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
    if st.session_state.get("rapor_pdf"):
        c2.download_button("⬇ PDF indir", st.session_state["rapor_pdf"], "dermaai_rapor.pdf", "application/pdf", width="stretch")
    st.markdown("##### Takip listesi")
    t = hata_goster(i.takip_listesi)
    tablo(t)
    if len(t):
        sil = st.selectbox("Listeden çıkar", t["id"], format_func=lambda x: f"#{x} · {t.set_index('id').loc[x, 'etiket'] or t.set_index('id').loc[x, 'referans']}")
        if st.button("Çıkar"):
            hata_goster(i.takip_sil, int(sil))
            st.rerun()


def hesap():
    baslik("Kullanıcı ve abonelik yönetimi")
    i = istemci()
    ben = hata_goster(i.ben)
    o = ben["organizasyon"]
    c = st.columns(4)
    c[0].metric("Organizasyon", o["ad"])
    c[1].metric("Plan", o["plan_adi"])
    c[2].metric("Abonelik", o["abonelik_durumu"])
    c[3].metric("Rolünüz", ben["rol"])
    st.markdown("##### Planlar")
    pl = pd.DataFrame(hata_goster(i.planlar))
    pl["aylik_fiyat"] = pl["aylik_fiyat"].map(lambda v: f"₺{v:,.0f}".replace(",", ".") if v else "Teklif alın")
    for k in ["kullanici", "takip", "alarm"]:
        pl[k] = pl[k].map(lambda v: "Sınırsız" if v is None or pd.isna(v) else int(v))
    st.dataframe(pl[["ad", "aylik_fiyat", "kullanici", "takip", "alarm", "bolge_tumu", "pdf_rapor", "ai_danisman", "satici_api",
                     "api_erisimi", "aciklama"]], hide_index=True, width="stretch")
    st.caption("Ödeme entegrasyonu henüz yoktur; plan değişikliği hesap sahibi tarafından kayıt amaçlı yapılır.")
    if ben["rol"] == "sahip":
        yeni = st.selectbox("Planı değiştir", pl.index, format_func=lambda x: pl.loc[x, "ad"])
        if st.button("Planı güncelle"):
            hata_goster(i.plan_degistir, pl.loc[yeni, "kod"])
            st.rerun()
    if ben["rol"] in ("sahip", "yonetici"):
        st.markdown("##### Kullanıcılar")
        u = hata_goster(i.kullanicilar)
        tablo(u)
        with st.form("kullanici_ekle", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            e = c1.text_input("E-posta")
            p = c2.text_input("Geçici parola (en az 10 karakter)", type="password")
            r = c3.selectbox("Rol", ["analist", "yonetici", "izleyici"])
            if st.form_submit_button("Kullanıcı ekle"):
                hata_goster(i.kullanici_ekle, e, p, r)
                st.success("Kullanıcı eklendi.")
        if len(u):
            secim = st.selectbox("Kullanıcı durumu", u[u["rol"] != "sahip"]["id"] if len(u[u["rol"] != "sahip"]) else [],
                                 format_func=lambda x: u.set_index("id").loc[x, "eposta"])
            if secim and st.button("Aktif/pasif değiştir"):
                hata_goster(i.kullanici_durum, int(secim), not bool(u.set_index("id").loc[secim, "aktif"]))
                st.rerun()
