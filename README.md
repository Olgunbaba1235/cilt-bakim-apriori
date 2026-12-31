# DermaAI: cilt bakımı veri analitiği demosu

Streamlit ile yazılmış bir öğrenci projesi. Müşteri segmentasyonu, regresyon, kâr analizi ve ürün önerisi
fikirlerini tek sayfada gösterir.

> **Bütün veriler örnektir.** Ürün fiyatları, satış, stok, maliyet, müşteri kayıtları ve yorumlar gerçek bir
> mağazadan gelmez. Uygulama Trendyol'dan veya başka bir siteden ürün verisi çekmez.

## Bölümler

| Bölüm | Ne yapar | Veri |
| --- | --- | --- |
| Ön eleme | Eksik değerleri medyanla doldurur, uç değerleri IQR ile sınırlar | Rastgele üretilmiş müşteriler |
| İhtiyaç ve kâr grafikleri | Satış, maliyet ve net kârı karşılaştırır | Elle yazılmış katalog |
| Segmentasyon | K-Means ile dört müşteri grubu | Rastgele üretilmiş müşteriler |
| Regresyon | Doğrusal regresyon ve Pearson korelasyonu | Formülle üretilmiş harcama |
| Apriori tavsiyesi | Destek, güven ve lift kavramlarını gösterir | Elle yazılmış örnek kurallar |
| Kampanya tahmini | Random Forest ile harcama tahmini | Formülle üretilmiş hedef |
| Yorum ve stok | Yorum etiketleme ve stok uyarısı örneği | Elle yazılmış |
| Örnek fiyatlar | Sabit fiyat listesi | Elle yazılmış |

`requests` ve `BeautifulSoup` yalnızca verilen sayfanın başlığını okuma örneğinde kullanılır.

## Çalıştırma

```bash
git clone https://github.com/Olgunbaba1235/cilt-bakim-apriori.git
cd cilt-bakim-apriori
pip install -r requirements.txt
streamlit run app.py
```

## Ekip

Olgun Dağdelen, Ahmet Emek, İbrahim Taştekin, Emir Kıdrez. Danışman: Öğr. Gör. Ümit Bulut.
