"""Veri toplama sayfası: scraper'ın nasıl çalıştığı, ham dosyalar ve elle tarama başlatma."""
import json

import pandas as pd
import streamlit as st

from trendyol_cilt import HAM_KLASOR, arayuz, veri_isleme, veri_toplama
from trendyol_cilt.kategoriler import KATEGORILER

arayuz.sayfa_basla("Veri Toplama", "Trendyol kategori sayfalarından veri çekme, ham veriyi saklama ve işleme.", "🕷️")

st.markdown("""
#### Nasıl çalışıyor?
1. **İstek:** Her kategori sayfası `?sst=BEST_SELLER&pi=<sayfa>` ile istenir. Bu sıralama reklamsızdır, bu yüzden ürünün listedeki yeri satış sırası olarak kullanılır.
2. **Ayıklama:** Trendyol sayfayı sunucuda oluşturur ve HTML'e `window["__single-search-result__PROPS"]` adlı bir JSON gömer. Toplayıcı bu JSON'u parantez eşleştirerek çıkarır. Her sayfada 36 ürün vardır; her ürün için fiyat, puan, değerlendirme, favori, "X+ sipariş" sinyali, alt kategori, cilt tipi, kullanım amacı ve kampanya bilgisi alınır.
3. **Ham kayıt:** Her tarama `veri/ham/<zaman>.jsonl` dosyasına olduğu gibi yazılır ve sonradan değiştirilmez.
4. **İşleme:** `veri_isleme.py` ham dosyaları birleştirir; içerik, hacim, bölge ve fiyat bandı çıkarır, fiyat geçmişini oluşturur.

**Kurallar:** Yalnız robots.txt'nin izin verdiği kategori sayfaları taranır; arama (`/sr`) ve yorum sayfalarına gidilmez. İstekler arasında 2-4 saniye beklenir. Kişisel veri toplanmaz.
""")

st.markdown("#### Taranan kategoriler")
st.dataframe(pd.DataFrame(KATEGORILER, columns=["id", "kategori", "bölge", "url"]).assign(url=lambda d: "https://www.trendyol.com" + d["url"]),
             use_container_width=True, hide_index=True, column_config={"url": st.column_config.LinkColumn()})

st.markdown("#### Ham taramalar")
dosyalar = sorted(HAM_KLASOR.glob("*.jsonl"), reverse=True)
if dosyalar:
    tablo = []
    for d in dosyalar:
        with open(d, encoding="utf-8") as f:
            satirlar = [json.loads(l) for l in f if l.strip()]
        tablo.append({"dosya": d.name, "ürün satırı": len(satirlar), "kategori": len({s["kategori"] for s in satirlar}),
                      "boyut (KB)": round(d.stat().st_size / 1024)})
    st.dataframe(pd.DataFrame(tablo), use_container_width=True, hide_index=True)
else:
    st.info("Henüz ham tarama yok.")

st.markdown("#### Yeni tarama başlat")
st.caption("Trendyol bazı bulut sunucularından gelen istekleri engelleyebilir. Engellenirse toplayıcıyı kendi bilgisayarınızda "
           "`python -m trendyol_cilt.veri_toplama --sayfa 5` ile çalıştırıp `veri/` klasörünü repoya gönderin.")
c1, c2 = st.columns([1, 2])
sayfa = c1.number_input("Kategori başına sayfa", 1, 20, 3)
secili = c2.multiselect("Kategoriler", [k[1] for k in KATEGORILER], default=[k[1] for k in KATEGORILER])
if st.button("🕷️ Taramayı başlat ve işle", type="primary"):
    kutu = st.empty()
    gunluk_satirlari = []

    def gunluk(m):
        gunluk_satirlari.append(m)
        kutu.code("\n".join(gunluk_satirlari[-25:]))

    yol = veri_toplama.topla(sayfa, [k for k in KATEGORILER if k[1] in secili], gunluk=gunluk)
    if yol:
        veri_isleme.kaydet(veri_isleme.isle(veri_isleme.ham_oku()))
        arayuz.veri_yukle.clear()
        st.success("Tarama ve işleme tamamlandı. Diğer sayfalar yeni veriyi kullanıyor.")
    else:
        st.error("Veri toplanamadı. Günlükteki hata mesajına bakın.")
