# Trendyol web taraması • 27 Aralık 2026

**Durum • İzin doğrulanamadığı için canlı toplama durdu.** Bu bir teknik inceleme ve engel kaydıdır. Akademik bulgu veya yeni teslim çıktısı içermez.

## Gerçek çalıştırma

- DermaAI dalı `codex/dermaai-akademik-final`. Bağımsız motor `../dermaai-trendyol-engine`, yerel sürüm `5bdf486`. Motorun deposunda değişiklik yapılmadı. `state` altında yalnız test çalışmaları vardı. Canlı bir ürün çıktısı bulunamadı.
- `python -B -m akademik.aktar --tara` komutu ilk istekten önce kod 2 ile durdu. İncelenmiş izin belgesi, ortak izin referansı, onaylı alanlar ve canlı erişim yapılandırması eksikti. Ürün/kategori HTTP isteği 0, gerçek yeni ürün 0, kabul edilen ürün 0, analiz edilen ürün 0. Robota yönelik kural dosyasını ve koşulları araştırma amaçlı okumak bu sayaca girmez.
- Fiyat, indirim, değerlendirme, içerik tamlığı ve tekrar oranı ölçülemedi. Boş örneklem için oran, model skoru veya istatistiksel anlamlılık yazılmadı. Model komutu veri okumadan durdu.
- 864 eski kayıt kaynak sicilinde karantinada. Eski proje ve yedek test dosyaları, diğer kataloglar ve önceki teslim sürümü analiz girişine bağlı değil. Önceki belgeler ve ZIP yeni kapsama uygun değildir.
- Yazılı izin kanıtı kullanıcı adına üretilmedi. Hesap açılmadı, ücretli hizmet, CAPTCHA çözme, IP değiştirme, oturum taklidi veya erişim engeli aşma yöntemi kullanılmadı.

## Trendyol kuralları

[Alıcı üyelik sözleşmesi](https://www.trendyol.com/s/alici-uyelik-sozlesmesi) içinde otomatik tarama, robot ve veri madenciliği için DSM'nin önceden yazılı izni aranıyor. Sayfanın başlığı hata metni gösterebilse de sözleşme gövdesindeki ilgili maddeye erişildi. [Kullanım koşulları](https://www.trendyol.com/kullanim_kosullari) materyallerin kopyalanması ve dağıtımında izin ile kaynak gösterme yükümlülüklerini içeriyor. Bu proje için genel bir akademik istisna veya yazılı yetki tespit edilemedi. Ürün açıklamalarını ve ham tabloyu ödevde paylaşma hakkı ayrıca önemlidir.

[robots.txt](https://www.trendyol.com/robots.txt) 837 satır olarak okundu. Motorun Protego 0.7.0 ayrıştırıcısı ve DermaCatalogBot adı ile aşağıdaki sekiz yol yerel olarak sınandı. İlgili sayfalar çağrılmadı. Sonuç yalnız tarayıcı kuralını ifade eder. URL'nin varlığı, içerik lisansı veya saklama izni bu testle doğrulanamaz.

| Yol | Robots sonucu |
|---|---|
| /sr | Engelli |
| /sr?q=kozmetik | Engelli |
| /pd/ | Engelli |
| /listing/ | Engelli |
| /kozmetik-x-c89 | Engelleme yok |
| /kozmetik-x-c89?sst=BEST_SELLER | Engelli |
| /kozmetik-x-c89?pr=1 | Engelli |
| /kozmetik-x-c89?pi=2 | Engelleme yok |

Genel grupta benzer ürün, satıcı soruları ve yorum yazma gibi ürün alt yolları da kısıtlı. Bu bot için Crawl-delay bulunmadı. Motor her turda güncel dosyayı tekrar okur ve en az beş saniye bekler. Kural dosyası okunamazsa ürün isteği gönderilmez.

## Ücretsiz erişim araştırması

Aşağıdaki adayların hiçbiri için bu projeye verilmiş otomatik toplama, akademik işleme, saklama ve ham veri paylaşım haklarının tümü doğrulanmadı. Araçlar için lisans tespiti, hedef veriye erişim izni sayılmadı.

| Yol | Kanıt ve karar |
|---|---|
| Yerel bağımsız motor | Python, HTTPX, BeautifulSoup ve Protego kurulu. Tek istemci, bağlantı keşfi ve JSON-LD ayrıştırması uygun. Yazılı onay yok. |
| [omkarcloud/trendyol-scraper](https://github.com/omkarcloud/trendyol-scraper) | MIT kod lisansı. Ürün ve yorumları hedefliyor. Veri lisansı doğrulanmadı. |
| [yusufesatt/trendyol-category-scraper](https://github.com/yusufesatt/trendyol-category-scraper) | MIT kod lisansı. Kategori ürünlerini hedefliyor. Akademik depolama izni sağlamıyor. |
| [shms](https://github.com/shms/trendyol-scraper), [sametcodes](https://github.com/sametcodes/trendyol-scraper) ve [ysfzkn](https://github.com/ysfzkn/trendyol-scraper) | Ürün çekme örnekleri. Açık görünmeleri nedeniyle lisans varsayılmadı. Kod veya veri alınmadı. |
| [codeyevsky](https://github.com/codeyevsky/trendyol-scrapper) ve [AlperenGrmz](https://github.com/AlperenGrmz/trendyol-review-scraper) | Yorum odaklı örnekler. Ders örneği olmak platform izni sağlamıyor. Yorum metni ve yazar kapsam dışı. |
| [MaviAPI Trendyol](https://maviapi.com/apis/trendyol) · [Şartlar §7](https://maviapi.com/terms) · [Kullanım](https://maviapi.com/acceptable-use) | Ücretsiz test kredisi teknik erişim sunuyor. Aracı kaynak veri haklarını aktarmıyor. 13 Aralık tarihli sağlayıcı yanıtında test kredileriyle deneme serbest, saklama ve ticari kullanım iznini veremeyeceklerini bildiriyorlar. Akademik saklama ve ders teslimi için açık yetki yok. |
| [Apify](https://apify.com/themineworks/trendyol-scraper) · [Şartlar](https://docs.apify.com/legal/general-terms-and-conditions) · [Üniversiteler](https://apify.com/resources/universities) | İncelenen aktör çalıştırma ve satır başına ücret alıyor. Deneme bakiyesi veya akademik indirim platform iznini sağlamıyor. Yetkili erişimi doğrulamak kullanıcının sorumluluğunda. |
| [Resmî yetkilendirme](https://developers.trendyol.com/docs/2-authorization) · [V2](https://developers.trendyol.com/docs/ürün-v2-api-endpoint) · [Buybox](https://developers.trendyol.com/docs/ürün-buybox-kontrol-servisi) | V2 onaylı ürünler satıcı mağazasıyla sınırlı. Mevcut istemci GET products/approved kullanıyor. Buybox POST products/buybox-information en çok 10 kendi barkodu için. Satıcı anahtar çifti ve akademik veri hakkı doğrulanamadı. API verisi web taraması olarak sayılamaz. |
| [Kaggle](https://www.kaggle.com/c/trendyol/data) · [Hugging Face](https://huggingface.co/datasets/byanaliz/trendyol) · [DergiPark](https://dergipark.org.tr/tr/pub/akufemubid/article/1537513) | Yarışma koşulları, eksik kaynak lisansı veya araştırma yayını bu çalışma için toplama ve paylaşım hakkı vermiyor. Hazır veri seti kendi web taramamızın yerini tutmuyor. |

[Scrapy](https://pypi.org/project/Scrapy/) BSD-3-Clause ile kuyruk ve tarama, [BeautifulSoup](https://pypi.org/project/beautifulsoup4/) MIT ile HTML ayrıştırma, [requests](https://pypi.org/project/requests/) Apache-2.0 ile HTTP, [Playwright](https://github.com/microsoft/playwright) Apache-2.0 ile tarayıcı otomasyonu sunuyor. Mevcut motorun tek istemcisi korundu. Playwright yalnız yerel akademik arayüz üzerinde çalıştırıldı.

## Kodun işleyişi ve doğrulama sınırı

1. `akademik/izin.py` önce DermaAI kaynağının devre dışı bırakılma durumunu, onaylı inceleme sürümünü ve alan kapsamını okur. Haricî izin dosyasındaki referans, süre, izinli adresler, başlangıç adresleri, akademik kullanım ve yerel saklama kapsamı kontrol edilir. Yazılım bir hukuki belgenin gerçekliğini tek başına doğrulayamaz. Operatörün incelediği yazılı izin gerekir.
2. `akademik/aktar.py` bağımsız motorun `source.Live`, `parse_catalog.parse`, `scope` ve ortak kilit modüllerini kullanır. Yalnız izin listesinde bulunan tam adresler ve kozmetik kapsamı kabul edilir. Canlı oturumlar veya yorumlar aktarılmaz. İstek sayımına kural dosyası ve yeniden denemeler dahildir. Erişim reddi, CAPTCHA, yönlendirme ve kural engeli turu durdurur.
3. HTML bellek içinde ayrıştırılır. Ad, marka, kategori yolu, TL fiyat, önceki fiyat, puan, değerlendirme sayısı, izinli ürün açıklaması, açık içerik listesi, URL, kaynak, UTC zamanı ve sayfa özeti hedeflenir. Ürün açıklaması yalnız eşleşen JSON-LD Product/SKU üzerinden gelir. İçerik pazarlama metninden üretilmez. ratingCount ile reviewCount birbirine çevrilmez. İndirim yüzde olarak 100 × (1 − güncel / önceki) ile hesaplanır. Belirsiz teklifler veya eksik fiyatlarda oran boş kalır.
4. `akademik/katalog.py` canlı kaynak, URL ve kimlik denetimi yapar. Aynı ürün ve varyantın eş kayıtları tekilleştirilir. Çelişkide tur yayımlanmaz. Geçici SQLite dosyasının bütünlüğü kontrol edilir. Boş veya yarım tur etkin kesiti değiştirmez. İzin kapsamı değişince önceki kesit kullanılamaz.
5. `akademik/sorular.py` on araştırma sorusunu içerir. `akademik/analiz.py` aynı ürünün varyantlarını tek gözleme indirir, çelişen ölçüleri boş bırakır. Fiyat, indirim, puan, değerlendirme, içerik birlikteliği, kümeler, sınıf tahmini, aykırı değerler ve benzerlikler yalnız doğrulanmış turdan hesaplanabilir. İzinli ürün örneği bulunmadığı için gerçek sayfa ayrıştırma, dolu veritabanı ve model performansı sınanmadı.

## Devam etmek için gerekli kapsam

Trendyol/DSM tarafından verilmiş yazılı belgede hedef alan adı, kategori ve ürün adresleri, belirtilen alanlar, otomatik istek sıklığı, tarih aralığı, akademik işleme ve saklama kapsamı net olmalıdır. Ders sunumunda özet istatistikleri ve ayrı olarak ürün açıklamalarını veya ham tabloyu paylaşma hakları da belirlenmelidir. Ham tablo dağıtım izni yoksa dağıtım yapılmaz. İzin belgesi, anahtar ve yazışmalar Git'e konmaz. Bir ortam değişkeni tek başına bu izni vermez.


## Test kaydı

Sekiz akademik koruma testi geçti. Bunlar izin yokken ağ girişinin ve veri okumanın durduğunu, kaynak kaydını, bağımsız motor modüllerini, boş turun reddini, ayrı SQLite şemasını ve kapsam ayrımını kontrol eder. Playwright yerel Chromium içinde beş bölümü ve on soruyu açtı, sıfır sayaçları ve indirme çıkışı olmadığını kontrol etti. İlk testte son soru yüklenmeden sayım yapılmıştı. Son soruyu bekleyen test tekrarında çıkış kodu 0 oldu. Tarama testi için HTML veya yapay ürün üretilmedi. Daha önceki iki DB, karantina JSONL ve ZIP dosyasının SHA-256 değerleri işlem öncesi ve sonrasında eşleşti. Bağımsız motorun Git durumu temiz kaldı.
