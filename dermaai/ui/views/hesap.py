"""Raporlar ve Hesap ayarları (abonelik, kullanıcılar, veri kaynakları, LLM kullanımı)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from ..common import bant, baslik, bos_durum, filtreler, hata_goster, istemci, mod, tablo, veri_bandi

DURUM = {"success": "✅ Başarılı", "partial": "🟡 Kısmi", "failed": "❌ Başarısız", "blocked": "⛔ Engellendi", "running": "⏳"}



def _liste(x) -> list:
    """HTTP istemcisi boş listeleri boş DataFrame'e çevirir; her iki biçimi de listeye indirger."""
    if x is None:
        return []
    if isinstance(x, pd.DataFrame):
        return x.to_dict("records") if len(x.columns) > 1 else x.iloc[:, 0].tolist() if len(x.columns) else []
    return list(x)

def raporlar():
    baslik("Raporlar", "Seçili kapsamı Excel ya da PDF olarak indirin. Her rapor kaynağını ve tarama tarihini içerir.")
    f = filtreler()
    veri_bandi()
    i = istemci()
    kapsam = st.text_input("Rapor başlığı", value=", ".join(f["bolgeler"]) if f["bolgeler"] else "Tüm bölgeler", max_chars=120)
    c1, c2 = st.columns(2)
    if c1.button("Excel hazırla", width="stretch"):
        st.session_state["rapor_xlsx"] = hata_goster(i.rapor, f, "xlsx", kapsam)
    if c2.button("PDF hazırla (Professional+)", width="stretch"):
        st.session_state["rapor_pdf"] = hata_goster(i.rapor, f, "pdf", kapsam)
    if st.session_state.get("rapor_xlsx"):
        c1.download_button("⬇ Excel", st.session_state["rapor_xlsx"], "dermaai_rapor.xlsx", width="stretch",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if st.session_state.get("rapor_pdf"):
        c2.download_button("⬇ PDF", st.session_state["rapor_pdf"], "dermaai_rapor.pdf", "application/pdf", width="stretch")
    st.markdown("##### Takip listesi")
    t = hata_goster(i.takip_listesi)
    tablo(t, ["tur", "etiket", "referans", "olusturma"], bos="Takip listeniz boş.")
    if len(t):
        sil = st.selectbox("Listeden çıkar", t["id"], format_func=lambda x: str(t.set_index("id").loc[x, "etiket"] or t.set_index("id").loc[x, "referans"])[:60])
        if st.button("Çıkar"):
            hata_goster(i.takip_sil, int(sil))
            st.rerun()


def _abonelik(i, ben):
    a = hata_goster(i.abonelik)
    o = ben["organizasyon"]
    c = st.columns(3)
    c[0].metric("Etkin plan", o["etkin_plan_adi"] or "Yok")
    c[1].metric("Durum", {"deneme": "Deneme", "aktif": "Aktif", "iptal": "İptal"}.get(o["abonelik_durumu"], o["abonelik_durumu"]))
    bitis = pd.to_datetime(o["abonelik_bitis"]) if o["abonelik_bitis"] else None
    c[2].metric("Bitiş", bitis.strftime("%d.%m.%Y") if bitis is not None else "—")
    pl = pd.DataFrame(hata_goster(i.planlar))
    pl["Fiyat (aylık, KDV hariç)"] = pl["aylik_fiyat"].map(lambda v: f"₺{v:,.0f}".replace(",", ".") if v and not pd.isna(v) else "Teklif alın")
    for k in ["kullanici", "takip", "alarm", "llm_aylik"]:
        pl[k] = pl[k].map(lambda v: "Sınırsız" if v is None or pd.isna(v) else int(v))
    st.dataframe(pl.rename(columns={"ad": "Plan", "kullanici": "Kullanıcı", "takip": "Takip", "alarm": "Alarm",
                                    "llm_aylik": "AI yorum/ay", "aciklama": "Kapsam"})
                 [["Plan", "Fiyat (aylık, KDV hariç)", "Kullanıcı", "Takip", "Alarm", "AI yorum/ay", "Kapsam"]],
                 hide_index=True, width="stretch")
    if ben["rol"] == "sahip":
        with st.form("plan"):
            secim = st.selectbox("Plan talep et", pl["kod"], format_func=lambda k: pl.set_index("kod").loc[k, "ad"])
            if st.form_submit_button("Talep oluştur", type="primary"):
                r = hata_goster(i.plan_talebi, secim)
                st.success(r["mesaj"])
                if r.get("odeme_url"):
                    st.link_button("Ödemeye geç", r["odeme_url"])
        st.caption("Ücretli plan yalnız ödeme onaylandığında etkinleşir.")
    if a.get("talepler") is not None and len(a["talepler"]):
        st.markdown("##### Talepler")
        tablo(a["talepler"])


def _kullanicilar(i, ben):
    if ben["rol"] not in ("sahip", "yonetici"):
        st.caption("Kullanıcı yönetimi için yönetici yetkisi gerekir.")
        return
    u = hata_goster(i.kullanicilar)
    tablo(u, ["eposta", "ad_soyad", "rol", "aktif"])
    with st.form("kullanici", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        e = c1.text_input("E-posta")
        p = c2.text_input("Geçici parola (≥10)", type="password")
        r = c3.selectbox("Rol", ["analist", "yonetici", "izleyici"])
        if st.form_submit_button("Kullanıcı ekle"):
            hata_goster(i.kullanici_ekle, e, p, r)
            st.toast("Kullanıcı eklendi.")
    digerleri = u[u["rol"] != "sahip"] if len(u) else u
    if len(digerleri):
        k = st.selectbox("Kullanıcı", digerleri["id"], format_func=lambda x: digerleri.set_index("id").loc[x, "eposta"])
        if st.button("Aktif/pasif değiştir"):
            hata_goster(i.kullanici_durum, int(k), not bool(digerleri.set_index("id").loc[k, "aktif"]))
            st.rerun()


def _veri_kaynaklari(i, ben):
    yonetici = ben["rol"] in ("sahip", "yonetici")
    kaynaklar = hata_goster(i.saglayicilar)
    st.dataframe(pd.DataFrame([{"Kaynak": k["ad"], "Tür": "Demo" if k["veri_turu"] == "demo" else "Gerçek",
                                "Durum": "✅ Hazır" if k["hazir"] else "⚠️ Hazır değil",
                                "Eksik": " ".join(k["eksikler"]) or "—"} for k in kaynaklar]),
                 hide_index=True, width="stretch")
    satici = next(k for k in kaynaklar if k["kod"] == "trendyol_seller_api")
    st.markdown("**Trendyol satıcı API'si** · Gerçek satış verisi için (Professional+)")
    if not satici["hazir"]:
        st.warning(" ".join(satici["eksikler"]))
    if yonetici:
        with st.form("satici"):
            c1, c2, c3 = st.columns(3)
            sid = c1.text_input("Satıcı ID")
            anahtar = c2.text_input("API Key", type="password")
            sir = c3.text_input("API Secret", type="password")
            st.caption("Satıcı panelinde Hesap Bilgilerim → Entegrasyon Bilgileri. Anahtarlar şifreli saklanır ve loglanmaz.")
            b1, b2 = st.columns(2)
            kaydet = b1.form_submit_button("Bağlantıyı kaydet")
            senkron = b2.form_submit_button("Son 30 günü senkronize et")
        if kaydet and sid and anahtar and sir:
            hata_goster(i.satici_baglanti, sid, anahtar, sir)
            st.toast("Bağlantı kaydedildi.")
        b3, b4 = st.columns(2)
        if b3.button("Bağlantıyı test et", width="stretch"):
            t = hata_goster(i.satici_test)
            (st.success if t["basarili"] else st.error)(t["mesaj"])
        if b4.button("Kayıtlı API anahtarını sil", width="stretch"):
            hata_goster(i.satici_sil)
            st.rerun()
        if senkron:
            r = hata_goster(i.satici_senkron, 30)
            st.info(f"Senkron #{r['tarama_id']}: {DURUM.get(r['durum'], r['durum'])} · {r['satir']} satır")
    st.markdown("**Kamu kategori sayfaları** · Varsayılan olarak kapalı. Trendyol kullanım koşulları ve veri izinleri "
                "doğrulanmadan açılmamalıdır. Açık olduğunda bile robots.txt her taramada denetlenir.")
    tar = hata_goster(i.taramalar)
    if len(tar):
        t = tar.assign(durum=tar["durum"].map(DURUM).fillna(tar["durum"]),
                       veri=tar.apply(lambda r: "Demo (karantina)" if r["karantina"] else ("Gerçek · aktif adayı" if r["terfi"] else "—"), axis=1),
                       kapsama=tar["kapsama"].map(lambda v: f"%{v*100:.0f}"))
        st.dataframe(t[["id", "kaynak", "baslangic", "durum", "kapsama", "tekil_urun", "veri"]], hide_index=True, width="stretch")
        with st.expander("Tarama kalite raporu"):
            tid = st.selectbox("Tarama", tar["id"])
            d = hata_goster(i.tarama, int(tid))
            if d:
                if d.get("notlar"):
                    bant(d["notlar"])
                gerekce = _liste(d.get("terfi_gerekceleri"))
                if gerekce:
                    st.warning("Aktif veri setine alınmadı: " + "; ".join(map(str, gerekce)))
                k = d.get("kalite") or {}
                if k:
                    e = pd.DataFrame({"alan": list(k["eksik_oranlari"]), "eksik oranı": list(k["eksik_oranlari"].values())})
                    st.dataframe(e, hide_index=True, width="stretch",
                                 column_config={"eksik oranı": st.column_config.ProgressColumn(min_value=0, max_value=1, format="%.3f")})
                    for s in _liste(k.get("sorunlar")):
                        st.markdown(f"- **{s['seviye']}**: {s['mesaj']}")
                tablo(d.get("hatalar"), bos="Hata kaydı yok.")
    else:
        st.caption("Henüz tarama yok.")


def _llm(i, ben):
    if ben["rol"] not in ("sahip", "yonetici"):
        st.caption("Yönetici yetkisi gerekir.")
        return
    u = hata_goster(i.llm_kullanim)
    basarili = (u["durumlar"].get("basarili") or {})
    c = st.columns(3)
    c[0].metric("Bu ay çağrı", f"{basarili.get('cagri', 0)} / {u['kota'] if u['kota'] is not None else '∞'}")
    c[1].metric("Token (giriş/çıkış)", f"{basarili.get('giris_token', 0)} / {basarili.get('cikis_token', 0)}")
    c[2].metric("Tahmini maliyet", f"${basarili['maliyet_usd']:.2f}" if basarili.get("maliyet_usd") is not None else "Fiyat tanımsız")
    hatali = {k: v["cagri"] for k, v in u["durumlar"].items() if k != "basarili"}
    if hatali:
        st.caption(f"Başarısız/reddedilen çağrılar: {hatali}")


def hesap_ayarlari():
    baslik("Hesap ayarları")
    i = istemci()
    ben = hata_goster(i.ben)
    st.caption(f"{ben['organizasyon']['ad']} · {ben['eposta']} · rol: {ben['rol']}")
    t = st.tabs(["Abonelik", "Kullanıcılar", "Veri kaynakları", "AI kullanımı"])
    with t[0]:
        _abonelik(i, ben)
    with t[1]:
        _kullanicilar(i, ben)
    with t[2]:
        _veri_kaynaklari(i, ben)
    with t[3]:
        _llm(i, ben)
