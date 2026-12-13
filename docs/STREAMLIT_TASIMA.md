# Eski Streamlit (trendyol_cilt) → DermaAI React taşıma karşılaştırması

Kaynak: git geçmişindeki ilk proje (`db47d1e^`: `trendyol_cilt/`, `pages/`). Eski kod silinmedi, geçmişte duruyor; güncel Streamlit arayüzü (`dermaai/ui`) korunuyor.
Karşılaştırma kod okumasıyla yapıldı; tarayıcıda yan yana denenmedi.

| Eski özellik | Eski kaynak | Yeni karşılığı | Durum |
|---|---|---|---|
| Kategori özeti (ürün, marka, ağırlıklı puan, medyan fiyat) | `analiz.kategori_ozeti` | `analytics/market.py` + Kategori analizi / gezgini | Taşındı |
| HHI yoğunlaşma | `analiz.hhi` | `market.hhi`, danışman ve lansman skoru | Taşındı |
| Fırsat skoru (talep/memnuniyet açığı/az rekabet) | `analiz.firsat_skoru`, fırsat grafiği | `/analiz` fırsat + scatter, ürün fırsat skoru | Taşındı |
| Marka payı (değerlendirme bazlı) | `analiz.marka_paylari` | Rakip analizi (`market.marka_ozeti`) | Taşındı; "gerçek pazar payı" denmez |
| İçerik yaygınlığı (bölgeye göre) | `analiz.icerik_yayginligi`, ısı haritası | Tablo + `Heatmap` bileşeni (Kategori analizi) | Taşındı (tarayıcıda sentetik veriyle açıldı; veri yetersizse mesaj) |
| Apriori kuralları + CSV indirme | `analiz.apriori_kurallari`, `pages/2_Analiz.py` | `ml/apriori.py`, ML sayfası; tabloda "CSV indir" (`DataTable csvName`, BOM'lu UTF-8, formül enjeksiyonuna karşı kaçışlı) | Taşındı (CSV butonu Oturum 15d; tarayıcıda dolu kategori tablosunda doğrulandı, Apriori tablosu sentetik veride boş) |
| K-Means segmentleri | `analiz.urun_segmentleri` | `ml/segmentation.py` | Taşındı (silhouette/kararlılık eklendi) |
| Talep regresyonu (log değerlendirme, Ridge) | `analiz.talep_regresyonu` | `ml/regression.py` (zaman/küme CV, MAE/RMSE/R²) | Taşındı ve genişletildi |
| Regresyon: korelasyon matrisi | `gr.korelasyon` | `regression.degerlendir` → `korelasyon_matrisi` (Spearman) + ısı haritası | Taşındı (Oturum 15c; birim testli) |
| Kategori verisini CSV indirme | `pages/1_Kategori_Analizi.py` | Kategori gezgini "Popüler ürünler" tablosunda "CSV indir" | Taşındı (Oturum 15d; tarayıcı testli) |
| Regresyon: favori sayısını modele katma anahtarı | arayüz toggle | ML sayfasında onay kutusu → `favori_dahil` | Taşındı |
| Fiyat değişimleri, sıra yükselenler | `analiz.fiyat_degisimleri` | Fiyat takibi, `pricing` | Taşındı |
| Çoklu ürün fiyat geçmişi grafiği | `gr.fiyat_gecmisi` | Takip sayfası + ürün detayı | Taşındı |
| Trendyol toplama (PROPS JSON, kategori listesi) | `veri_toplama.py` | `collectors/trendyol_public.py`, `scraping/` (izin kapılı, kapalı) | Taşındı ve genişletildi |
| Bölge/yaprak kategori eşlemesi | `kategoriler.bolge_bul` | `dermaai/categories.py` | Taşındı |

Son denetim (Oturum 15d): eski `pages/` altındaki iki `download_button` (kategori CSV, Apriori CSV) ve tam korelasyon matrisi taşındı. Oturum 15c notundaki "eski kodda CSV indirme yok" ifadesi YANLIŞTI (yalnız `trendyol_cilt/` modülleri taranmış, `pages/` taranmamıştı); düzeltildi. Kalan boşluk yok; tarayıcıda yan yana karşılaştırma yapılmadı.
