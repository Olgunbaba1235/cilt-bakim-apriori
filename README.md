# 🧴 DermaAI: Cilt Bakımı Satış, Kâr ve Ürün Tavsiye Analitiği

Cilt bakımı ürünü satan e-ticaret mağazaları ve dermokozmetik satıcıları için Streamlit ile hazırlanmış bir analitik paneli. Ürün kataloğunuzu ve sipariş verinizi yüklüyorsunuz. Panel kâr ve stok durumunu, müşteri segmentlerini ve **"bu ürünü alanlar şunu da aldı"** önerilerini (Apriori) çıkarıyor.

## İki sayfa

1. **Gerçek müşteri verisi (ana sayfa, `app.py`):** Kaggle'daki [Sephora Products and Skincare Reviews](https://www.kaggle.com/datasets/nadyinky/sephora-products-and-skincare-reviews) veri setindeki gerçek cilt bakımı yorumlarını kullanır. Cilt tipine göre memnuniyet ve cilt tepkisi oranlarını, müşteri segmentlerini ve aynı müşterilerin tercih ettiği ürünlerden çıkan Apriori önerilerini gösterir.
2. **Kendi verinle analiz (`pages/2_Kendi_Verinle_Analiz.py`):** Mağazanın kendi ürün ve sipariş dosyalarıyla kâr, stok ve sepet analizi yapar.

### Gerçek veriyi hazırlama

```bash
# Kaggle'dan indirilen klasörde product_info.csv ve reviews_*.csv olmalı
python sephora_hazirla.py ~/Downloads/sephora
```

Betik, yorum metinlerini saklamadan özet dosyaları `veri/sephora/` klasörüne yazar. Bu dosyalar repoya eklenip Streamlit Cloud'da kullanılabilir.

> **Kendi verinle analiz sayfasındaki demo modu:** Dosya yüklenmezse uygulama örnek verilerle açılır. Örnek ürün tablosundaki marka adları gerçektir. Satış, maliyet, kâr, sipariş ve müşteri rakamları ise **sentetiktir**: markaların gerçek verisini yansıtmaz.

## Ne işe yarar?

| Modül | Sağladığı fayda |
|---|---|
| 📋 Veri ve ön eleme | Ürün CSV'sini doğrular. Birim maliyet, brüt kâr ve stoğun kaç günde biteceğini hesaplar. Eksik değerleri medyanla doldurur, uç değerleri IQR yöntemiyle sınırlar. |
| 🎯 Cilt ihtiyaçları | Harcamayı ve memnuniyeti ihtiyaca göre (akne, leke, nem vb.) ayırır. Cilt tipi ile ihtiyacı çapraz tabloda gösterir. |
| 💰 Kâr ve satış | Ürün bazında ciro ve brüt kâr, kâr marjı haritası. Fiyat esnekliği ve pazaryeri komisyonu ayarlanabilen indirim simülatörü. |
| 🧴 Segmentasyon | Müşterileri K-Means ile 4 gruba ayırır: yüksek harcayanlar, düzenli alanlar, çok inceleyip az alanlar, kayıp riski olanlar. |
| 📈 Regresyon | Sitede geçirilen süre ile harcama arasındaki ilişkiyi r, R² ve regresyon doğrusuyla gösterir. |
| 🧪 **Apriori öneri motoru** | Sipariş verisinden kuralları **gerçekten hesaplar**, eşikler ayarlanabilir. Sepete eklenen ürün için en güçlü 3 tamamlayıcıyı önerir. Ayrıca 1.165 içerik (INCI) birliktelik kuralını gösterir. |
| 💡 Rutin ve kampanya | Cilt tipine göre örnek sabah/akşam rutini (uyarılarıyla birlikte). Random Forest ile kampanya harcaması tahmini; modelin test R² değeri de gösterilir. |
| 💬 Yorumlar ve stok | Türkçe yorumları puanlar, kızarıklık, yanma ve kaşıntı gibi **cilt tepkisi bildirimlerini** işaretler. Stoğu kritik seviyedeki ürünleri listeler. |
| 🟠 Pazaryeri fiyatı | Trendyol'a bağlanmayı dener. Site erişimi engellerse bunu açıkça yazar ve referans fiyatları gösterir. **Sahte canlı veri üretmez.** |

## Kendi verinizle kullanım

Sol menüden iki CSV yükleyebilirsiniz.

**1. Ürün kataloğu.** Şablonu uygulamadaki "Ürün şablonunu indir" düğmesinden alabilir ya da `veri/demo_urunler.csv` dosyasını kullanabilirsiniz.

| Kolon | Zorunlu | Açıklama |
|---|---|---|
| `Urun_Kodu`, `Marka`, `Urun_Adi` | ✔ | |
| `Alt_Kategori`, `Temel_Ihtiyac` | ✔ | ör. "Yüz Serumu", "Leke Karşıtı & Aydınlatma" |
| `Fiyat_TL`, `Maliyet_Orani` | ✔ | Maliyet oranı 0,55 ya da 55 biçiminde girilebilir |
| `Stok`, `Aylik_Satis_Adedi` | ✔ | |
| `Ana_Icerik`, `Hedef_Cilt_Tipi`, `Puan`, `Yorum_Sayisi` | – | |

**2. Sipariş satırları.** Her satır, bir siparişteki bir ürünü gösterir.

```csv
Siparis_ID,Urun
S-1001,Niacinamide %5 Serum
S-1001,SPF 50+ Güneş Kremi
S-1002,Retinol Serum
```

## Kurulum

```bash
git clone https://github.com/Olgunbaba1235/cilt-bakim-apriori.git
cd cilt-bakim-apriori
pip install -r requirements.txt
streamlit run app.py
```

Streamlit Community Cloud'a yüklerken ana dosya olarak `app.py` seçilmelidir.

## Proje yapısı

```
app.py                     Ana sayfa: gerçek müşteri verisi (Sephora)
pages/2_Kendi_Verinle_Analiz.py  Mağazanın kendi verisiyle analiz
sephora_hazirla.py         Kaggle ham verisini özet dosyalara çevirir
analiz.py                  Apriori, içerik kuralı temizliği, demo sipariş üretimi, yorum skoru (arayüzden bağımsız)
cilt_bakim_kurallari.csv   Ürün içerik listelerinden çıkarılmış INCI birliktelik kuralları
veri/demo_urunler.csv      Demo ürün kataloğu ve yükleme şablonu
```

## Sınırlamalar

- Brüt kâra kargo, iade ve reklam giderleri dahil değildir.
- Fiyat esnekliği bir varsayımdır. En doğru değer, kendi kampanya geçmişinizden çıkarılır.
- Müşteri modülleri (segment, regresyon, kampanya tahmini) şimdilik demo müşteri verisiyle çalışır.
- Rutin önerileri genel bilgi niteliğindedir ve tıbbi tavsiye yerine geçmez.
- Bir siteyi taramadan önce sitenin kullanım koşullarını kontrol edin.

## Ekip

Olgun Dağdelen (proje lideri) · Ahmet Emek · İbrahim Taştekin · Emir Kıdrez
Danışman: Öğr. Gör. Ümit Bulut
İletişim: olgundagdelen46@gmail.com
