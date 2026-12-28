# DermaAI • Trendyol arşiv araştırması

## Windows’ta çalıştırma

1. Windows 64 bit ve Python 3.13 x64 kullanın. ZIP’i kısa, yazılabilir bir klasöre tamamen çıkarın.
2. BASLAT.cmd dosyasına çift tıklayın. İlk açılışta yerel Python ortamı kurulur. ZIP içindeki wheels klasörü sayesinde internet gerekmez. Git kopyasında ilk kurulum için internet gerekir.
3. Tarayıcı açılmazsa http://127.0.0.1:8654 adresini ziyaret edin. Açık uygulamayı ikinci kez başlatmayın. Kapatmak için komut penceresinde Ctrl+C kullanın.

## Üç dakikalık sunum

- Genel Bakış sayfasında 864 ürünün ortalamasıyla medyanını karşılaştırın. Dağılım grafiklerinde ilk sekiz grup gösterilir.
- Ürün İnceleme sayfasında Puan sıralamasını seçin. En az değerlendirme değerini 100 yapın, sonra sıfırlayın. Fayda, 100 TL başına puandır.
- Marka Karşılaştırma sayfasında iki marka seçip medyan fiyatı inceleyin. Filtreleri temizleyin.
- Veri Analizi ve Apriori sayfasında her nokta bir üründür. Cilt bakım seti kuralının 98 ortak kaydını gösterin. Tabloda 0,9074 güven %90,74 demektir.
- Raporlar sayfasında seçili ürünlerin özetini PDF, ayrıntılarını Excel olarak alın. Sol filtreler ortaktır. Ürün araması ve sıralama yalnız inceleme sayfasına, özel eşikler analiz sayfasına aittir. Raporda destek %5, güven %60.

## Kaynak ve güncelleme

04.12.2026 saat 20.10 tarihli 2026-12-04T20-10_trendyol_sst_bestseller.jsonl dosyası ZIP kökünden veya depodaki data/legacy dizininden okunur. Bu bir arşiv çalışmasıdır. Satış, gerçek sepet veya geçmiş fiyat serisi içermez. Arşivi kullanım hakkınızın dışında dağıtmayın.

Veri güncelle bölümünde yetkili Trendyol kaynağından aldığınız kozmetik ve bakım ürünlerini aynı JSONL biçimine dönüştürerek yükleyin ve izin kutusunu işaretleyin. Aktarım oturuma özeldir. Kaldırıldığında arşive dönülür. Kaynak iznini ve ürün kapsamını aktaran kişi doğrular. Uygulama mağazaya bağlanmaz ve kimlik bilgisi istemez.

UTF-8, en fazla 5 MB, her satır tek JSON nesnesi. Tek güne ait ISO tarihli zaman ve urun alanları gerekir. urun içinde id, name, brand, category.name, price.current (TL), ratingScore.averageRating ve ratingScore.totalCount bulunur. Biçim örneği arşivin ilk satırıdır. Geçersiz satır içeren güncelleme reddedilir. Aynı kimlikte son geçerli kayıt kullanılır.

## Belgeler ve doğrulama

Proje-Raporu.pdf altı sayfadır. Sunum.pptx on slayttır. Soru-Cevap.md yirmi sorudan oluşur. Belgeler özgün arşive aittir. Windows Arial yazı tipi kullanılır.

Kaynak depoda odev dizininden çalışın. Python ortamına python-pptx ve pypdf eklendiğinde belgeler.py ile belgeler yeniden üretilebilir. Tarayıcı testi depo kökünden node odev/tarayici.cjs komutuyla çalışır ve frontend/node_modules/playwright-core ile Chromium gerektirir. Ticari sürümün giriş noktası ve veritabanı ayrıdır.
