# 🧴 DermaAI: Trendyol Cilt Bakımı Pazar Analitiği

Trendyol'daki cilt bakımı ürünlerinin gerçek fiyat, puan, talep ve kampanya verisini toplayan, işleyen ve analiz eden bir Streamlit uygulaması. Kapsam yalnız yüz değil: **yüz, göz çevresi, dudak, güneş koruma, vücut, el ve ayak, banyo ve duş, bakım yağları ve bakım setleri**.

## Mimari: dört ayrı katman

```
trendyol_cilt/
  kategoriler.py     Taranan Trendyol kategorileri ve bölge eşlemesi
  veri_toplama.py    1) VERİ ÇEKME: kategori sayfalarından ürün JSON'u → veri/ham/*.jsonl
  veri_isleme.py     2) VERİ İŞLEME: temizlik, içerik/hacim/bölge çıkarımı → veri/islenmis/*.csv
  analiz.py          3) ANALİZ: kategori özeti, fırsat skoru, Apriori, K-Means, regresyon, fiyat takibi
  gorsellestirme.py  4) GÖRSELLEŞTİRME: Plotly grafikleri
  arayuz.py          Streamlit sayfalarının ortak parçaları
app.py                       Ana sayfa: pazara genel bakış
pages/1_Kategori_Analizi.py  Bölge ve alt kategori bazında derin analiz
pages/2_Analiz.py            Fırsat haritası, segmentler, regresyon, Apriori, fiyat takibi
pages/3_Veri_Toplama.py      Scraper açıklaması, ham taramalar, tarama başlatma
```

## Veri nasıl çekiliyor?

1. Her kategori sayfası `https://www.trendyol.com/<kategori>-x-c<ID>?sst=BEST_SELLER&pi=<sayfa>` adresinden istenir. En çok satan sıralaması reklamsızdır; ürünün listedeki yeri **satış sırası** olarak kullanılır.
2. Trendyol sayfayı sunucuda oluşturur ve HTML'e `window["__single-search-result__PROPS"]` adlı bir JSON gömer. `veri_toplama.props_ayikla()` bu JSON'u parantez eşleştirerek çıkarır. Tarayıcı ya da JavaScript gerekmez.
3. Her ürün için şu bilgiler alınır: ad, marka, alt kategori, güncel ve liste fiyatı, ortalama puan, değerlendirme sayısı, favori sayısı, "X+ sipariş" sinyali, cilt tipi, kullanım amacı, ek özellikler (vegan, parfümsüz…), kampanyalar, resmi satıcı ve kargo bilgisi.
4. Ham veri `veri/ham/<zaman>.jsonl` dosyasına değiştirilmeden yazılır. Her yeni tarama ayrı bir dosyadır, böylece fiyat ve sıra geçmişi birikir.

Kurallar: Yalnız robots.txt'nin izin verdiği kategori sayfaları taranır; arama (`/sr`) ve yorum sayfalarına gidilmez. İstekler arasında 2-4 saniye beklenir. Kişisel veri toplanmaz.

> Trendyol satış adedi yayımlamaz. Talep; değerlendirme sayısı, favori sayısı, sipariş sinyali ve satış sırasıyla ölçülür.

## Çalıştırma

```bash
pip install -r requirements.txt

python -m trendyol_cilt.veri_toplama --sayfa 5   # 8 kategori × 5 sayfa ≈ 1.440 ürün
python -m trendyol_cilt.veri_isleme              # ham → işlenmiş
streamlit run app.py
```

Repoda 4 Aralık 2026'da yapılmış bir tarama hazır olarak bulunur (8 kategori × 3 sayfa, 864 ürün). Uygulama ilk açılışta bu veriyle çalışır.

**Canlı tutmak için:** Toplayıcıyı her gün çalıştırın (Windows Görev Zamanlayıcı ya da cron) ve `veri/` klasörünü repoya gönderin. Streamlit Cloud'daki uygulama yeni veriyi otomatik okur. Trendyol bazı bulut sunucu IP'lerini engelleyebilir; bu yüzden toplayıcıyı kendi bilgisayarınızda çalıştırmak en güvenilir yoldur.

## Analizler

| Analiz | Soru |
|---|---|
| Kategori özeti ve HHI | Hangi kategoride kaç marka var, pazar ne kadar yoğun, lider markanın payı ne? |
| Fırsat skoru | Talebi yüksek, memnuniyeti düşük ya da rekabeti az alt kategoriler hangileri? |
| İçerik yaygınlığı | Niacinamide, retinol, SPF, üre… hangi bölgede ne sıklıkta, hangi fiyat ve puanla? |
| Apriori | Hangi içerik ve iddialar birlikte sunuluyor? (ör. peptit → hyalüronik asit) |
| K-Means | Ürünler fiyat, puan ve talebe göre hangi segmentlere ayrılıyor? |
| Regresyon | Değerlendirme sayısıyla fiyat, puan, kampanya ve resmi satıcı arasındaki ilişki |
| Fiyat takibi | İki tarama arasında fiyatı düşen ve sırada yükselen ürünler |

## Ekip

Olgun Dağdelen (proje lideri) · Ahmet Emek · İbrahim Taştekin · Emir Kıdrez
Danışman: Öğr. Gör. Ümit Bulut · İletişim: olgundagdelen46@gmail.com

`arsiv/` klasöründe projenin önceki sürümüne ait içerik birliktelik kuralları (INCI) saklanmaktadır; uygulama bu dosyayı kullanmaz.
