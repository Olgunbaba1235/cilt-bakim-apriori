# Gerçek veri için tek kontrol listesi

Bu liste, DermaAI'yi gerçek satış ve pazar verisiyle çalıştırmak için **sizden** gerekenleri toplar. Hiçbir madde bu oturumda yapılmadı; canlı bağlantı, ücretli satın alma ve yetkisiz veri toplama yoktur. Durum: ☐ bekliyor.

## A. Müşterinin kendi verisi (çekirdek, önce bu)
| # | Gereken | Kim | Nerede kullanılır |
|---|---|---|---|
| A1 ☐ | Trendyol **Satıcı ID, API Key, API Secret** (satıcı panelindeki entegrasyon bölümü) | Müşteri (marka sahibi) | React: Hesap → Veri bağlantıları → "Bağlantıyı kaydet". Anahtarlar şifreli saklanır (sunucuda `FERNET_KEY` zorunlu) |
| A2 ☐ | Müşterinin kendi satıcı verisinin DermaAI'da işlenmesine yazılı izni (KVKK aydınlatma/sözleşme) | Müşteri + hukuk | Pilot sözleşmesi (BLOCKERS B11) |
| A3 ☐ | **Professional veya Enterprise plan** (satıcı API özelliği) | Müşteri | Plan ve ödeme (B10) |
| A4 ☐ | Bağlantıyı test et → "Son 30 günü senkronla" | Müşteri yöneticisi | Aynı ekran. Test ve senkron gerçek Trendyol isteği atar |
| A5 ☐ | **Ürün maliyetleri** (barkod;maliyet;stok;komisyon;kargo;KDV) | Müşteri | Bugün ne yapmalı → Maliyet ve stok tablosu. Maliyeti olmayan ürün için kâr hesaplanmaz |
| A6 ☐ | **Reklam/kampanya harcaması**, tercihen **haftalık** (barkod;tür;başlangıç;bitiş;tutar) | Müşteri | Aynı sayfa. SKU başına ≥10 tam hafta ve değişken harcama girilince reklam modeli gerçek veriden kalibre olur; yoksa varsayım olarak etiketlenir |

## B. Üçüncü taraf pazar/rakip verisi (isteğe bağlı, varsayılan KAPALI)
Hak teyidi yapılmadan açılmaz. Kod tarafında `ticari_haklar_dogrulandi` ve `esleme_dogrulandi` bayrakları `False` kalır.

| # | Gereken | Kim |
|---|---|---|
| B1 ☐ | Roketfy **API anahtarı** (`ROKETFY_API_KEY`) ve **ücretli kredi satın alımı** (örnek fiyatlar COMPETITIVE_ANALYSIS §2) | Siz (ücretli işlem sizin onayınızla) |
| B2 ☐ | Roketfy'den **yazılı** teyit: veriyi saklama (tarihçe), ticari kullanım, analizi müşteriye sunma/yeniden dağıtım | Siz → sağlayıcı |
| B3 ☐ | Roketfy **gerçek yanıt şeması** (örnek yanıt). Doğrulanınca `ALAN_ESLEME` güncellenir, bayraklar `True` yapılır | Siz → sağlayıcı; sonra geliştirici |
| B4 ☐ | Ortam: `ROKETFY_ENABLED=true`, `ROKETFY_DAILY_CREDITS`, `ROKETFY_MONTHLY_CREDITS` (sert tavanlar, >0), `DERMAAI_MARKET_API_CUSTOMER_SOURCES=roketfy` | Siz/operasyon |
| B5 ☐ | MaviAPI: gayriresmî hizmet; resmî koşullar, anahtar, saklama/ticari kullanım teyidi, şema | Siz → sağlayıcı |
| B6 ☐ | Hukuki görüş: üçüncü taraf Trendyol verisinin kullanımı | Hukuk |

Not: bu kaynaklar açılsa bile pazar gözlemi satıcı verisinden ayrı etiketlenir, yalnız onayladığınız ürün eşleşmeleri fiyat önerisinde kullanılır ve 7 günden eski gözlem kullanılmaz.

## C. Diğer veri
| # | Gereken | Etki |
|---|---|---|
| C1 ☐ | Lisanslı **INCI/formül** verisi (≥30 beyanlı ürün) | Formülasyon istihbaratı; yoksa "yetersiz" |
| C2 ☐ | **Yorum kaynağı** (resmî API veya müşteri dosyası) | Şikâyet/ihtiyaç analizinin otomasyonu (şimdilik elle yapıştırma) |
| C3 ☐ | Reklam platformu raporu (sipariş bazlı) | Sipariş bazlı reklam eşlemesi (B16) |

## D. Üretim ortamı (Faz 7.5)
Alan adı + TLS, harici denetim günlüğü deposu, GitHub Actions (push gerekir), manuel ekran okuyucu denetimi, canlı ödeme sağlayıcısı, ana veritabanı göçü 0010–0012 onayı: [BLOCKERS.md](BLOCKERS.md).

## Güvenli çalıştırma sırası (öneri)
1. A1–A4 ile satıcı hesabını bağlayın ve 30 günü senkronlayın. 2. A5 maliyetleri girin; "Bugün ne yapmalı"da ilk aksiyonları görün. 3. A6 haftalık reklam harcamasını girmeye başlayın. 4. Ancak B maddelerinin tamamı yazılı onaylandıktan sonra pazar verisini düşünün.


---

# Uygulama rehberi (ayrıntılar)

## 0. API anahtarı olmadan başlamak (CSV / Excel — önerilen pilot yolu)
"Bugün ne yapmalı" sayfasında **Dosyadan veri aktar (CSV / Excel)**: şablonları indirin (sipariş, maliyet, stok, reklam/kampanya harcaması, hakediş), doldurun, yükleyin. Önizleme yazmaz; sütun eşleştirme, hatalı satır listesi ve tekrar engeli vardır. İade durumu sipariş durumundan, komisyon/kargo maliyet dosyasından gelir. Hakediş dosyası kaydedilmez, yalnız mutabakat hesaplar. Trendyol panelinden alınan Excel dışa aktarımlarının başlıkları çoğunlukla otomatik eşleşir; eşleşmeyen sütunu ekrandan seçersiniz. Müşterinin yazılı izni gerekir (A2).

## 1. Trendyol API anahtarları: nereden, ne yetki
- **Nereden:** Trendyol satıcı panelindeki entegrasyon/API bilgileri bölümü (Satıcı ID, API Key, API Secret). Panel menü adı Trendyol tarafında değişebilir; resmî kaynak: https://developers.trendyol.com/v3.0/docs/getting-started-1 (bu oturumda menü yolu panelden doğrulanmadı).
- **Kimlik doğrulama:** Basic Auth (key+secret), `supplierId`, zorunlu `User-Agent`. DermaAI yalnız **okuma** çağrıları yapar (sipariş, ürün/fiyat). Yazma (fiyat/stok güncelleme) yoktur.
- **Yetki:** anahtarı üretebilen satıcı hesabı yetkilisi (genellikle hesap sahibi). DermaAI'da bağlantıyı yalnız kuruluşun sahip/yöneticisi girer; Professional veya Enterprise plan gerekir.
- **Alınabilen veri (resmî API, kendi mağazanız):** ürünler, siparişler, iadeler, finans (settlement), sorular, stok, fiyat. **DermaAI bugün siparişleri ve onaylı ürün fiyatlarını okur;** iade/finans/komisyon mutabakatı henüz alınmaz (komisyon elle girilir).
- **Rakip verisi alınamaz** (yalnız kendi barkodlarınız için buybox istisnası).
- **Hız limitleri (resmî sayfa, 10 Aralık 2026):** ürün okuma 1000/dk, sipariş çekme 30–100/dk, finans 100/dk. DermaAI 429 yanıtında bekleyip sınırlı tekrar dener.

## 2. Üçüncü taraf sağlayıcılar: izin ve maliyet
| | Roketfy | MaviAPI |
|---|---|---|
| Yazılı izin gerekir | Saklama (tarihçe), ticari kullanım, analizi müşteriye sunma | Aynısı + resmî koşullar (şu an "Unofficial" ilan edilmiş) |
| Yayımlı fiyat | 99 USD/100 bin kredi, 269 USD/500 bin, 699 USD/1,5 mn (tek seferlik; kaynak roketfy.com/pricing, 10 Aralık 2026) | Doğrulanamadı |
| Birim | İstek başı 1 kredi (sayfa başı ayrı) → ≈ 0,00099 USD/istek (en küçük paket) | Doğrulanamadı |
| Şema | Yanıt şeması yayımlanmamış → alan eşlemesi doğrulanmadı | Doğrulanamadı |

**Maliyet varsayımı (tahmin, taahhüt değil):** 300 takip edilen rakip ürünü günde 1 kez → 300 istek/gün ≈ 9.000/ay ≈ 9 USD/ay (en küçük paket birim fiyatıyla; sayfa başı ek kredi yoksa). Gerçek tüketim sağlayıcı şemasına bağlıdır; DermaAI günlük/aylık sert kredi tavanı (`ROKETFY_DAILY_CREDITS`, `ROKETFY_MONTHLY_CREDITS`) koymadan çağrı yapmaz. Hukuki görüş olmadan müşteriye sunulmaz.

## 3. Başlangıç için gereken minimum veri kapsamı
| Özellik | Minimum |
|---|---|
| Satış analizi, "Bugün ne yapmalı" | Son 30 gün sipariş (A1–A4) |
| Kâr | Satan ürünler için maliyet (A5); maliyeti olmayan ürün kâr tablosuna girmez |
| Talep tahmini | ≥6 hafta ve ≥20 adet satış geçmişi |
| Reklam bütçesi önerisi | Maliyet + reklam harcaması girilmiş yeterli SKU; **kalibre** için SKU başına ≥10 hafta değişken haftalık harcama (β için ≥16 hafta). Aksi halde "Varsayım" etiketi |
| Rakip fiyat önerisi | Onaylı eşleşme + ≤7 gün taze gözlem (üçüncü taraf açıkken) |

## 4. İlk senkronizasyon, kalite kontrol, otomatik güncelleme
1. Hesap → Veri bağlantıları: kaydet → **Bağlantıyı test et** → **Son 30 günü senkronla** (en çok 90 gün). Bunlar gerçek Trendyol isteği atar; müşteri onayıyla yapılır.
2. Kontrol: Veri işleme sayfasında tarama kaydı (satır sayısı, kaynak izi, SHA-256, karantina, kalite skoru). Satır sayısını Trendyol panelindeki sipariş sayısıyla elle karşılaştırın; fark varsa BLOCKERS'a yazın.
3. Otomatik güncelleme: operasyon tarafında `python -m dermaai.cli daily` (artımlı senkron, son başarılı imleçten 2 gün geri) ve `weekly-reports`. Zamanlayıcıyı (cron/Compose) kurmak operasyon işidir; üretim ortamı yok (B6/B13).
4. Maliyet ve haftalık reklam harcamasını girin (A5/A6).

## 5. Rapor ayrımı: sahte (mock) test ↔ gerçek bağlantı
| Kategori | Durum |
|---|---|
| Sahte istemci / sentetik veri ile otomatik testler | **Var, geçiyor** (`tests/test_collectors.py`, `test_entegrasyon_zinciri.py`, `test_market_*`, tarayıcı betikleri) |
| Gerçek Trendyol API çağrısı | **Hiç yapılmadı** (anahtar yok) |
| Gerçek Roketfy/MaviAPI çağrısı | **Hiç yapılmadı** (hak teyidi, anahtar, ücretli kredi yok) |
| Gerçek müşteri verisiyle doğruluk ölçümü | **Yapılmadı** → PILOT_CUSTOMER_PLAN.md |


## DermaAI 3.0 — Gerçek veri bağlantısı: sizin yapacağınız adımlar (11 Aralık 2026)

Durum: altyapı hazır ve SAHTE taşımayla test edildi (307 test geçti). **Hiçbir gerçek API çağrısı yapılmadı; anahtar yok.** Demo ortamı (5174) gerçek veri değildir ve bu işlemlerle karışmaz.

### A. Pazar verisi — MaviAPI (ücretsiz plan, 1.000 kredi/ay, çağrı başına 5 kredi)
1. maviapi.com'da ücretsiz hesap açın, anahtarı alın. Anahtarı sohbete yazmayın.
2. `backups/pilot/.env.local` dosyasını kendiniz oluşturun (git dışıdır):
   `MAVIAPI_API_KEY=...`, `MAVIAPI_ENABLED=true`, `MAVIAPI_DAILY_CREDITS=100`, `MAVIAPI_MONTHLY_CREDITS=900`
3. **Hak teyidi (sizin sorumluluğunuz):** MaviAPI koşulları (v1.9) ticari kullanımı ve saklamayı açıkça belirtmiyor; kaynak sitenin (Trendyol) koşullarına uyum kullanıcıya aittir. Yazılı teyit alın (MaviAPI destek e-postası) ve ticari kullanımın uygun olduğuna karar verdikten sonra `MAVIAPI_RIGHTS_VERIFIED=true` yazın. Bunu ben açmam.
4. Şema yoklaması (en çok 2 çağrı = 10 kredi): PowerShell'de anahtarı ortama alıp `python -m scripts.provider_probe maviapi --sorgu "güneş kremi" --evet`. Rapor yalnız alan adı/türü içerir. `TEMIZ` ise ve fiyat alanlarının (price / selling_price / original_price) anlamını MaviAPI dokümanından teyit ettiyseniz `MAVIAPI_SCHEMA_VERIFIED=true`.
5. Maliyeti görün (çağrı yok): `python -m dermaai.cli mavi-katalog --sorgu "güneş kremi" --sorgu "yüz serumu" --sayfa 3 --kuru`
6. Pilot (6 kategori × 3 sayfa ≈ 90 çağrı ≈ 450 kredi, ≈ 300 benzersiz ürün hedefi): aynı komut `--kuru` olmadan ve `--evet` ile. Önce `python -m scripts.pilot_env account <eposta>` ile pilot hesabı açın.
7. Fiyat geçmişi için birkaç gün sonra aynı komutu elle tekrarlayın (otomatik senkron KAPALI).

### B. Kendi satıcı verisi — Trendyol resmi API (salt okunur)
1. Satıcı panelinde Hesap Bilgilerim → Entegrasyon Bilgileri: Satıcı ID, API Key, API Secret (master kullanıcı).
2. Pilot arayüzde Hesap ayarları → Veri bağlantıları'ndan girin (şifreli saklanır, tekrar gösterilmez). Professional plan gerekir (yerel test: `pilot_env upgrade`; gerçek ödeme alınmaz).
3. "Bağlantıyı test et", sonra "Senkron". Maliyetlerinizi ve reklam harcamalarınızı girin; maliyetsiz satış kâr sayılmaz.
4. Hakediş mutabakatı düğmesi `settlements` kayıtlarını okur. **Komisyon KDV tabanı hâlâ doğrulanmadı**: birkaç gerçek hakediş kaydını (değerleri) paylaşırsanız teyit ederiz. Sonuç "DOĞRULANMAMIŞ" etiketli çıkar.

### Ortam komutları
`python -m scripts.pilot_env status | account <eposta> | upgrade <eposta> | serve 18020`. Arayüz: `frontend`'te `DERMAAI_FRONTEND_API=http://127.0.0.1:18020 npm run dev`.

### Neden "Bugün ne yapmalı" demo'da çalışmaz
Satış, maliyet ve harcama yalnız bağlı satıcı hesabından gelir; demo karantina verisi bunları içermez ve sahte satış üretilmez.

### Sağlayıcı karşılaştırması
MaviAPI: ücretsiz 1.000 kredi, 5 kredi/çağrı, resmi değil. Roketfy: 1 kredi/çağrı ama satın alma gerekir (yapılmadı). Trendyol resmi API: yalnız kendi mağazanız, ücretsiz.

### Test ayrımı
`tests/test_maviapi.py`, `test_trendyol_finans.py` sahte taşımalıdır; gerçek API doğrulaması sayılmaz.

### Trendyol satıcı API — yetki onayı ve bağlantı (başka cihazdaki panel gerekmez)
Panel açık olmak zorunda değil: API yalnız Satıcı ID + API Key + API Secret ile `apigw.trendyol.com` üzerinden çalışır. Trendyol'un User-Agent kuralı `"<SellerID> - SelfIntegration"` olarak kodda hazır.
**Yetki onayı (sizin beyanınız):** Şirketin sahibi/yetkilisi olduğunuzu veya yazılı yetkiniz bulunduğunu, bu API anahtarının DermaAI'de salt okunur analiz için kullanılmasına izin verdiğinizi ve verinin dış yapay zekâ sağlayıcılarına gönderilmeyeceğini bana yazılı olarak bildirin ("yetkim var, --evet"). Bunu ben doğrulayamam.
Sırayla: 1) sır dosyasında `TRENDYOL_ENABLED=true`; 2) `python -m scripts.pilot_env account <eposta>`; 3) `python -m scripts.pilot_env upgrade <eposta>` (yerel test, ödeme yok); 4) `python -m scripts.pilot_env connect-trendyol <eposta> --evet`; 5) arayüzde test → 30 günlük senkron → hakediş (14 gün) ve iade özeti (30 gün).
Ek bilgi gerekebilir: API anahtarının IP kısıtı varsa bu bilgisayarın çıkış IP'sinin Trendyol panelinde izinli olması; master kullanıcı anahtarı; kullanılan sipariş ucunun (`/orders/stream`) gerçek hesapta çalıştığının teyidi.
Eksik maliyet/reklam: Hesap → Veri bağlantıları → "Veri durumu" satıcı bölümünde maliyeti ve reklamı girilmemiş barkod sayıları listelenir.
