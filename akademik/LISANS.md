# Veri kaynakları ve izin incelemesi • 27.12.2026

Open Beauty Facts verisi içerir. https://world.openbeautyfacts.org
Bu paketteki türetilmiş veritabanı ODbL 1.0 ile sunulur.
https://opendatacommons.org/licenses/odbl/1-0/
Tekil içerikler için DbCL 1.0 https://opendatacommons.org/licenses/dbcl/1-0/
Yerel meta ve DermaAI kaynak sicili bu lisansları kaydediyor. Kaynak sitesi bu oturumda robots kısıtı nedeniyle yeniden okunamadı. Lisans metinleri ayrıca incelendi. Akademik işleme ve saklama açık lisans kapsamında. Kamusal paylaşımda kaynağı ve lisansı belirtin, türetilmiş veritabanını aynı lisansla makinece okunabilir biçimde sağlayın. Görsel alınmadı. Paket yalnız seçili ürün alanlarını, türetilmiş sütunları ve sonuçları içerir. İletişim kalıpları temizlendi. Kullanıcı katkıları doğruluk garantisi taşımaz.

13.12.2026 tarihli obf.csv.gz SHA-256
ba50251d6618bb298ae739a69620e733e047adfd0754caf53997d25120e06982
82.896 satır, 29.000 atlama. Sütun sayısı, geçerli GTIN ve ad denetlenir. Yinelenen barkod varsa son kayıt kalır. Bu kesitte kabul sonrası barkod kaybı sıfır. Yeni web indirmesi yok.

## Trendyol ve alternatifler

Aşağıda aksi belirtilmedikçe akademik toplama, yerel arşivleme ve yeniden dağıtım haklarının üçü de doğrulanamadı. Bu nedenle bu kaynaklardan veri eklenmedi.

- Trendyol alıcı sözleşmesi dizininde otomatik tarama ve veri madenciliği için önceden yazılı izin koşulu var. Sayfa başlığı erişim sorunu gösterdi. Açık yetki belgesi yok. https://www.trendyol.com/s/alici-uyelik-sozlesmesi
- V2 onaylı ürünler GET /integration/product/sellers/{sellerId}/products/approved mevcut istemciyle uyumlu. Buybox POST /integration/product/sellers/{sellerId}/products/buybox-information en çok 10 kendi barkodu içindir. Genel kataloğu veya ders paketinde satıcı verisi paylaşmayı yetkilendirmez. Yerel .env içinde satıcı anahtar çifti bulunmadı. Canlı kimlik doğrulaması yapılmadı. https://developers.trendyol.com/docs/ürün-v2-api-endpoint ve https://developers.trendyol.com/docs/ürün-buybox-kontrol-servisi
- GitHub omkarcloud/trendyol-scraper MIT kodu. Hedef veri için ayrı izin gerekir. https://github.com/omkarcloud/trendyol-scraper
- Kaggle Trendyol Deneme yarışma koşullarına bağlı. https://www.kaggle.com/c/trendyol/data
- Hugging Face Trendyol kuruluşunun listesinde kozmetik içerik tablosu görülmedi. https://huggingface.co/Trendyol/datasets
- Apify solidcode aktörü sonuç başına ücretli. https://apify.com/solidcode/trendyol-scraper
- MaviAPI test anahtarı sunuyor. Kullanım planına ve hukuka uygunluk müşterinin sorumluluğunda. https://maviapi.com/tr/apis/trendyol ve https://maviapi.com/acceptable-use
- Zenodo INCITES DB kimyasal bileşik kaynağıdır. Ürün sepeti içermez. https://zenodo.org/records/22079517
- AB açık veri portalındaki Ingredio kullanım örneği, Trendyol kayıtları için lisans belgesi sağlamıyor. https://data.europa.eu/en/publications/use-cases/ingredio-detect-hazardous-ingredients-food-cosmetics

## Araçlar

Yazılım lisansı hedef sayfayı tarama veya sonucu yayımlama izni sağlamaz. İzinli statik sayfada requests (Apache-2.0, HTTP) ve BeautifulSoup (MIT, HTML), çok sayfalı işte Scrapy (BSD-3-Clause, kuyruk), dinamik arayüzde Playwright (Apache-2.0, tarayıcı) uygundur. Burada arşiv aktarımı ve yerel Playwright testi kullanıldı. Ücretli plan, engel aşma ve kamu sayfası taraması yok.
https://pypi.org/project/requests/
https://pypi.org/project/beautifulsoup4/
https://pypi.org/project/Scrapy/
https://github.com/microsoft/playwright