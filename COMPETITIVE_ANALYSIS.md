# DermaAI rakip ve veri sağlayıcı analizi

**Araştırma tarihi: 10 Aralık 2026.** Yalnız kamuya açık sayfalar okundu; hesap açılmadı, form doldurulmadı, ödeme yapılmadı. Yalnız sayfada açıkça yazan bilgi alındı; her şey kaynak URL'li. Bulunamayan veya doğrulanamayan bilgi **"doğrulanamadı"** diye işaretlidir. Bu oturumda tüm alt sayfalar okunmadı; okunan sayfalar her bölümde sayılmıştır.

## 1. Platform karşılaştırması

| | Spate | BeautyData AI | Merytics | KosIndex |
|---|---|---|---|---|
| Odak | Tüketici talebi ve trend tahmini (güzellik, wellness, gıda-içecek) | Yeni ürün/claim/formülasyon istihbaratı | **Doğrulanamadı** | Kozmetik tedarik zinciri endeksleri (formül, hammadde, tedarikçi, üretim) |
| Hedef kitle | Marka ekipleri (pazarlama, satış, Ar-Ge, PR); müşteri olarak Sephora, L'Oréal, Unilever, P&G listeli | Markalar, hammadde tedarikçileri, fason üreticiler; "1.500+ müşteri" iddiası | Doğrulanamadı | Markalar, private label, fasonculer, tedarikçiler, satın alma, yatırımcılar |
| Veri kaynağı | Google arama (~1 trilyon sinyal), TikTok (515 mn gönderi), Instagram (105 mn), Reddit (20 mn yorum); anonim/toplulaştırılmış. TikTok/Instagram haftalık, arama aylık yenilenir | Kaynak adı verilmiyor; Çin, Japonya, G. Kore, Avrupa, ABD kapsamı; "AI + uzman incelemesi" | Doğrulanamadı | Belirtilmiyor ("Bloomberg · Gartner · Nielsen" altbilgide anılıyor ama kaynak olduğu söylenmiyor) |
| Satış/fiyat/rakip | Rakip ve kategori kıyaslama, izleme listesi. **Rakip fiyatı ve mağaza satışı anlatılmıyor.** Satış verisinin yerine değil tamamlayıcısı olarak konumlu | Rakip lansman ve claim analizi. Rakip fiyatı/satış sayfada geçmiyor | Doğrulanamadı | Fırsat/White Space endeksleri; fiyat-satış anlatılmıyor |
| Çıktı / deneyim | Self-servis pano, AI asistan, Report Builder (PowerPoint), özel uyarılar (haftalık/aylık), demo ve deneme | "Try It Free" AI içgörü raporu, analist trend raporları | Doğrulanamadı | Örnek pano **statik demo veri**; gerçek zamanlı lansman "gelecek"; bekleme listesi (ilk dalga 2026 Q3 yazıyor, gerçekleşip gerçekleşmediği doğrulanamadı) |
| Fiyat | Yayımlanmamış | Yayımlanmamış | Doğrulanamadı | Yayımlanmamış (bekleme listesine "founding-member" fiyat) |
| İddialar | "%72 tahmin doğruluğu" (yöntem/ufuk/test tanımsız), 12 ay ufuk, güven skoru (hesabı açıklanmıyor) | Fırsatı 6-12 ay erken yakalama (kanıtsız) | Doğrulanamadı | "En eksiksiz resim" (kanıtsız) |

Okunan sayfalar: Spate ana sayfa, `/features/competitive-benchmarking`, `/features/accurate-trend-prediction`, `/teams/sales`; BeautyData AI ana sayfa ve `/services/gnpi`; KosIndex ana sayfa. **Merytics** (`merytics.com`) hem otomatik okumada hem tarayıcıda bot doğrulama sayfasının (HTTP 403) arkasındaydı; erişimi aşmaya çalışılmadı, aramalar siteyle ilgili sonuç vermedi. Merytics'in Trendyol satış/rakip istihbaratı olduğu kullanıcı brifine dayanır, **doğrulanmadı**.

## 2. Veri sağlayıcılar

| | MaviAPI | Roketfy Data Engine | Trendyol resmi Satıcı API |
|---|---|---|---|
| Ne | api.market üzerinde "Trendyol Data API (**Unofficial**)" | Trendyol/Hepsiburada/Amazon/Google için REST/MCP API | Satıcıların resmi entegrasyon API'si |
| Rakip/pazar verisi | Açıklamaya göre ürün arama, fiyat, satıcı bilgili detay, yorum, soru | Evet: ürün detayı (buybox ve diğer satıcılar), arama/kategori sıralaması, yorum, soru-cevap, çok satanlar | **Yok** (yalnız kendi verin). İstisna: Buybox Kontrol servisi kendi barkodların için buybox/ikinci/üçüncü buybox fiyatı verir; satıcı kimliği dönüp dönmediği belirtilmemiş |
| Satış tahmini | Doğrulanamadı | Yok (yalnız çok satan sıralaması) | Yok |
| Kendi mağaza verisi | Yok | Yok | Ürün, sipariş, iade, finans (settlements), soru, stok, fiyat |
| Kimlik doğrulama | Doğrulanamadı | Bearer token | Basic Auth (key+secret), `supplierId`, zorunlu `User-Agent` ("SellerId - Entegratör") |
| Limit / kredi | "50 FREE API units"; birim ve limit doğrulanamadı | İstek başı 1 kredi (sayfa başı ayrı), eşzamanlı 5/15/30 | Servis grubu başına dk limiti: ürün okuma 1000/dk, sipariş çekme 30–100/dk, iade 1000/dk, finans 100/dk |
| Fiyat | Doğrulanamadı | Tek seferlik paket: 99 USD/100 bin, 269 USD/500 bin, 699 USD/1,5 mn kredi; başarısız istek ücretsiz | Ücret bilgisi bulunmadı |
| Ticari kullanım, saklama, yeniden dağıtım | Doğrulanamadı | Doğrulanamadı; Trendyol koşullarına uyum kullanıcıya ait deniyor | Bu sayfalarda doğrulanamadı |
| Veri toplama yöntemi | Doğrulanamadı | Yazmıyor | — |

Kaynaklar: https://api.market/store/maviapi , https://api.market/store/maviapi/trendyol-data-api , https://roketfy.com/trendyol-veri-cekme-api/ , https://roketfy.com/pricing , https://developers.trendyol.com/v3.0/docs/getting-started-1 , https://developers.trendyol.com/docs/1-servis-limitleri , https://developers.trendyol.com/docs/cari-hesap-ekstresi-entegrasyonu , https://developers.trendyol.com/docs/%C3%BCr%C3%BCn-buybox-kontrol-servisi .

Notlar: "maviapi.com" adında ayrı resmi site bulunamadı; MaviAPI ile Roketfy ayrı sağlayıcılardır. Üçüncü taraf Trendyol verisinin yasal/sözleşmesel durumu için **hukuki görüş gerekir**; üretimde kullanmadan önce her sağlayıcıdan yazılı teyit alınmalıdır.

## 3. DermaAI için çıkarımlar

Kanıta dayalı boşluklar: dört platform da **satıcının kendi sipariş/maliyet verisiyle kâr kararı** vermiyor (Spate açıkça "satış verinizin tamamlayıcısı" diyor); Türkiye/Trendyol pazarları listelenmiyor; rakip fiyat izleme açık yazılmıyor; tahmin kalitesi (Spate %72) tanımsız; KosIndex örnek veri kullanıyor.

DermaAI farklılaşma kararları:
1. **Kendi veriyle kâr ve aksiyon** (SKU net marj, zarar, stok, haftalık öncelik listesi). *Uygulandı:* `sku_actions.py`.
2. **Her sonuçta kaynak ve tazelik izi, veri yoksa "yok" demek** (demo/gerçek ayrımı, uydurma yok). Mevcut ilke korunur.
3. **Tahmin kalitesini göstermek:** geri test hatası ve yeterlilik koşulu zaten ürün içinde; öne çıkarılacak.
4. **Türkiye/Trendyol ve birim fiyat (ml/g) odağı**, tek sayfalık Türkçe haftalık aksiyon çıktısı.
5. **Şeffaf, küçük satıcıya uygun başlangıç** (açık plan fiyatları mevcut).
6. Roketfy tipi sağlayıcılar yalnız **isteğe bağlı, kredi bütçeli, kaynak etiketli** rakip verisi olarak bağlanır; resmi API kendi verimiz içindir.

## 4. Roketfy yanıt şeması ve haklar (ek araştırma, 10 Aralık 2026)

Okunan sayfalar: https://roketfy.com/trendyol-veri-cekme-api/ ve https://data.roketfy.com/docs/trendyol/product-detail (diğer dokümantasyon sayfaları okunmadı).
- **Yanıt şeması yayımlanmamış.** `product-detail` sayfası yalnız istek tarafını anlatır: `GET /v1/trendyol/product-detail`, 1 kredi; parametreler `url` veya `contentId` (satıcıların SKU dediği Trendyol contentId), isteğe bağlı `merchantId`, `excludeSellerContact`. Yanıt "tam ürün kaydı: nitelikler, varyantlar, puanlar, buybox kazananı…" diye tarif edilir; alan adları ve tipleri yazılı değildir. Bu yüzden `RoketfySaglayici.ALAN_ESLEME` **varsayımdır** ve sağlayıcı `esleme_dogrulandi=False` ile hazır sayılmaz.
- **Veri kaynağı:** "herkese açık mağaza verisini okur"; Trendyol'un resmi kaynağı olduğu söylenmez. Saklama, yeniden dağıtım ve ticari kullanım koşulu bu sayfalarda yoktur; sorumluluk "Trendyol kullanım koşullarına ve mevzuata uyum" olarak kullanıcıya bırakılmıştır. Bu, üçüncü taraf kamu verisi kullanımı için **hukuki risk** taşır; yazılı teyit ve hukuki görüş olmadan üretimde açılmamalıdır.
- Limit: dakika bazlı limit yok; eşzamanlı istek 5/15/30 (pakete göre). Başarısız (Trendyol tarafı) istek ücretlenmez, yalnız veri dönünce kredi harcanır. DermaAI defteri güvenli tarafta kalır ve her isteği harcama sayar.
- Eşleme doğrulaması için gereken: Roketfy'den örnek yanıt/şema (yazılı) veya yetkili hesapla alınmış gerçek bir yanıt. Bunlar olmadan alan eşlemesi tamamlanmış sayılmaz.

## 5. Sağlayıcı değerlendirme matrisi ve strateji (10 Aralık 2026)

Yalnız §2 ve §4'te kaynakla doğrulanan bilgiler kullanılır; "Doğrulanamadı" hücreleri tahminle doldurulmaz.

| Ölçüt | MaviAPI | Roketfy | Resmi Trendyol API |
|---|---|---|---|
| Doğruluk | Doğrulanamadı (gayriresmî) | Doğrulanamadı; yanıt şeması yayımlanmamış | Yüksek (kaynak platform), yalnız kendi verin |
| Kapsam (rakip) | Açıklamaya göre ürün/fiyat/yorum | Ürün, buybox, yorum, çok satanlar | Yok (kendi barkodların için buybox hariç) |
| Tazelik | Doğrulanamadı | Doğrulanamadı | Gerçek zamanlıya yakın (kendi veri) |
| Tekil ürün başı maliyet | Doğrulanamadı | İstek başı 1 kredi; 99 USD/100 bin kredi ≈ 0,00099 USD/istek (sayfa başı ayrı kredi) | Ücret bilgisi yok |
| Kredi kullanımı | Doğrulanamadı | Hedef başı istek; DermaAI günlük/aylık sert tavanla sınırlar | Dakika limiti |
| Saklama (tarihçe) hakkı | Doğrulanamadı | Doğrulanamadı | Kendi verin için sorun beklenmez |
| Ticari kullanım hakkı | Doğrulanamadı | Doğrulanamadı | Doğrulanamadı (sözleşmeye bağlı) |
| Analizi müşteriye sunma hakkı | Doğrulanamadı | Doğrulanamadı | Kendi veri: evet (müşteri kendi sahibi) |
| DermaAI durumu | Kapalı (iskelet) | Kapalı (`ticari_haklar_dogrulandi=False`, şema doğrulanmadı) | Mevcut kendi-veri entegrasyonu |

Strateji:
1. **Çekirdek**: resmi Trendyol API ile müşterinin kendi satış, iade, stok ve fiyat verisi. Kâr, zarar, reklam ve stok kararları yalnız bu veriye ve müşterinin girdiği maliyete dayanır.
2. **Rakip/pazar katmanı**: isteğe bağlı ve haklar doğrulanana kadar kapalı. Etkinleştirme koşulu: sağlayıcıdan yazılı saklama, ticari kullanım ve müşteriye sunma teyidi + gerçek yanıt şemasının doğrulanması + kaynak adının `DERMAAI_MARKET_API_CUSTOMER_SOURCES` listesine eklenmesi.
3. **Adaptörler bağımsız**: yeni sağlayıcı yalnız `providers/market_data.py` arayüzünü uygular; radar ve fiyat öneri katmanı (`market_context.py`) kaynak adına göre çalışır.
4. **Güvenlik katmanı**: yalnız onaylı eşleşme, ≤7 gün taze, şüpheli işaretsiz gözlem öneride kullanılır; resmi satıcı verisi ve üçüncü taraf gözlem çıktıda ayrı etiketlenir.

**Engel (kullanıcıya ait)**: gerçek pazar verisi için (a) sağlayıcı API anahtarı ve ücretli kredi satın alımı, (b) yazılı kullanım hakkı teyidi gerekir. Bu oturumda ikisi de yapılmadı; canlı toplama yok.

