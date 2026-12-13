# Yardımcı kaynak araştırması (13 Aralık 2026)

Bu belge hukuki görüş değildir. Yalnız resmî sayfalardan okunanları yazar; okunamayan veya bulunamayan her şey "doğrulanamadı" sayılır ve ilgili kaynak kapalı ya da koşullu kalır. Makine tarafından uygulanan karşılığı: `dermaai/governance/kaynaklar.json`.

| Kaynak | Resmî kanıt | Okunan | Doğrulanamayan | Karar |
|---|---|---|---|---|
| Open Beauty Facts | world.openbeautyfacts.org/terms-of-use, /data; openfoodfacts.github.io/openfoodfacts-server/api/ | Veritabanı ODbL 1.0, içerikler DbCL, görseller CC BY-SA 3.0. Ticari kullanım serbest; atıf ve benzer paylaşım zorunlu. Toplu dışa aktarım önerilir (API: ürün 15/dk, arama 10/dk) | Katkıların doğruluğu | **Onaylı.** Toplu dışa aktarım; görsel alınmaz; ayrı veritabanı; ekranda atıf |
| CosIng (AB) | single-market-economy.ec.europa.eu/sectors/cosmetics/cosmetic-ingredient-database_en; commission.europa.eu/legal-notice_en | Bilgilendirme amaçlı, "hukuki değeri yoktur". AB'ye ait içerik için genel kural CC BY 4.0 | CosIng uygulamasına özgü koşullar; INCI adlarındaki üçüncü taraf hakları | İncelenmedi (kapalı) |
| AB Safety Gate | data.europa.eu | — | Veri setinin lisansı | İncelenmedi (kapalı) |
| TİTCK | titck.gov.tr/dinamikmodul/113 | Sayfada "Tüm hakları saklıdır"; yeniden kullanım lisansı yok | Yazılı izin yolu | **Engelli** |
| Üretici katalogları | — | Her üreticinin koşulu ayrı | Hiçbiri için yazılı lisans alınmadı | Yalnız yazılı lisansla `licensed_file` yolu |
| Müşteri dosyaları | Müşterinin beyanı | — | Üçüncü taraf hakları müşteri sözleşmesine bağlı | Yalnız yükleyen kuruluşa gösterilir |
| Trendyol Satıcı API | developers.trendyol.com/docs/getting-started.md, /docs/1-servis-limitleri.md (13 Aralık 2026 güncel) | Kimlik doğrulama ve servis grubu başına istek sınırları | **API kullanım koşulları bulunamadı** | Koşullu: yalnız satıcının kendi verisi, kendi kuruluşunda. Ticari ortak katalog yapılmaz |
| Trendyol web | trendyol.com/robots.txt | `/sr/`, `/pd/` yasak. robots.txt lisans değildir | Kullanım koşulları sayfası otomatik istemciye 403 döndü (aşılmadı); yazılı izin yok | Koşullu; **canlı toplama kapalı** |
| Amazon TR, Hepsiburada | — | Bu planda kapsam dışı | — | Engelli |

## Gerçek veriyle entegrasyon sınaması (hakkı doğrulanan tek kaynak)

- Kaynak: `https://static.openbeautyfacts.org/data/en.openbeautyfacts.org.products.csv.gz`, 13 Aralık 2026, SHA-256 `ba50251d6618bb298ae739a69620e733e047adfd0754caf53997d25120e06982`.
- 82.896 satır okundu; **53.896** ürün alındı (geçerli GTIN ve ad), **23.518** tanesinde içerik listesi var; 29.000 satır atlandı (geçersiz barkod, adsız veya kırık satır).
- `869` ile başlayan barkod: 414 ürün, 183'ü içerikli. **Türkiye pazarı kapsamı çok düşüktür**; bu kaynak Trendyol pazar verisinin yerine geçmez.
- Benzer içerik araması: ilk istek 2,5 sn, sonrakiler 0,06 sn (bu makinede).
- Gerçek dosya iki varsayımı düzeltti: sütun adları `brands_en`/`categories_en`; hammadde karışımlarında `(and)` ayraç olarak kullanılıyor.

## Hukuk görüşü gerektiren açık sorular

1. ODbL veritabanı müşteri verisiyle aynı ekranda birlikte gösterildiğinde "türetilmiş veritabanı" oluşur mu? (Şu an ayrı dosyada tutulur, birleştirilmez.)
2. Trendyol Satıcı API verisinin SaaS içinde saklanması ve işlenmesi için hangi koşullar geçerli?
3. INCI adları ve CosIng içeriği ticari üründe nasıl kullanılabilir?
4. Depo geçmişinde izlenen eski 864 ürünlük arşivin (`data/legacy/`) dağıtım hakkı var mı?
