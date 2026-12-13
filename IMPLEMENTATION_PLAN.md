# DermaAI 2.0 uygulama planı

Fazların ortak kabul standardı [PRODUCT_VISION.md](PRODUCT_VISION.md) dosyasındadır. Faz tablosundaki ölçütlere ek olarak her teslimde on kalite alanının kanıtını ve açık maddelerini kaydedin.

## Faz 0 denetimi

`dermaai-production` dalı `1b8bc81` üzerinde. Mevcut, commit edilmemiş backend ve Streamlit değişiklikleri korunacak. [HANDOFF.md](HANDOFF.md), önceki 141 pytest geçişini (139 + gerçek PostgreSQL/Redis üzerinde 2) ve 11 uçtan uca kontrolü kaydediyor. Test kaynakları ve CI akışı repoda mevcut. Ayrı JUnit çıktısı bulunamadı. Bu sonuçlar önceki oturuma ait.

API, PostgreSQL, Redis ve Streamlit yerelde çalışıyor. Karantina arşivi ayrı `dermaai_demo` veritabanı ve Streamlit `:8502` üzerinde. Ana API `:8000`, Streamlit `:8501`, landing `:8088`. Docker imajı yarıda kesilen SciPy indirmesi ve RAM kısıtı nedeniyle ertelendi.

| Faz | Mevcut durum ve geliştirme işleri | Kabul kriterleri |
|---|---|---|
| 0 · Koruma | Git, devir ve test kanıtını incele. API sözleşmesini çıkar ve `frontend/` alanını ayır. | Mevcut süreçler ve veri alanları korunur. Faz sınırları, eksikler ve doğrulama yöntemi kaydedilir. |
| 1 · Frontend | React/TS/Tailwind/shadcn kabuğu, oturum, tema, navigasyon, pazar özeti, katalog, arama ve filtreler, fiyat alarm bildirimleri, profil ve durum ekranları. Vite loopback vekili. | Derleme geçer. Mobil/masaüstü, tema, klavye, oturum, mevcut API, boş veri ve hata yolları doğrulanır. Streamlit çalışmaya devam eder. |
| 2 · Analiz | Pazar, kategori, marka/rakip, ürün, fiyat/kampanya, fırsat, ML, AI danışmanı, satış, toplama, işleme, görselleştirme, rapor, abonelik ve sistem sayfalarını mevcut API’lerle tamamla. Eksik uçları geriye uyumlu ekle. | 15 sayfanın yetki, veri modu, filtre ve boş/hata durumları doğrulanır. Satış ve tahmin ayrı gösterilir. |
| 3 · Veri mühendisliği | Mevcut sağlayıcı, toplayıcı, işleme ve depolamayı katman sınırlarına göre doğrula. Yetkili satıcı API, lisanslı veri, CSV/Excel, kalite, kaynak ve tarihçe; retry, sayfalama, limit ve idempotency. | Başarısız aktarım önceki geçerli veriyi korur. Kaynak, zaman ve hatalı kayıtlar görülür. Yetkili veri yokken gerçek mod boş kalır. |
| 4 · AI/ML | Mevcut Apriori, segmentasyon, regresyon ve fırsat skorunu doğrula. Anomali ve yeterli geçmişte tahmin, model metrikleri ve danışman kanıtı ekle. | Sızıntısız değerlendirme, veri yeterliliği eşikleri ve açıklamalar test edilir. İlgi, satış ve tahmin etiketleri ayrı kalır. |
| 5 · Güvenlik | Mevcut tenant/RBAC, Redis, Fernet ve plan yetkilerini doğrula. Oturum iptali, audit, secret scanning, OWASP kontrolleri ve geri yükleme provası. | Tenant sınırları, roller ve plan kısıtları güvenlik testlerinden geçer. Yedek geri yüklenir. |
| 6 · Ticari ürün | Landing, demo talebi, onboarding, üç plan, ödeme adaptörü altyapısı, PDF/Excel, destek ve hukuk incelemesine sunulacak taslaklar. | Demo ve onboarding uçtan uca çalışır. Plan/rapor akışları doğrulanır. Hukuki taslaklar yayımdan önce uzman onayına gider. |
| 7 · Kalite | Birim, entegrasyon, E2E, responsive tarayıcı, güvenlik, sözleşme, performans ve veri doğruluğu kontrolleri. | Kanıt ve sonuçlar saklanır. Atlanan veya çalıştırılmayan kontroller açıkça belirtilir. |

Faz 0–3 uygulandı. Faz 4 demo doğrulaması genişletildi, Faz 5 güvenlik kontrolleri ve Faz 6 ticari akışları izole demoda doğrulandı. Faz 7 ölçümleri, yeni `0009` rapor akışı ve üretim koşulları [kabul raporunda](PRODUCT_QUALITY_REPORT.md). Üretim kabulü ve yetkili gerçek veri bağlantısı açık. Faz 8 başlamadı.

## Faz 1 doğrulama sonucu

- `npm run build` TypeScript ve Vite derlemesinden geçti. Canlı React önizlemesinin API vekili şema `0003` durumunu verdi.
- Headless Chromium ile 1440 px ve 390 px görünüm, mobil menü, Ctrl+K/Escape, koyu tema kalıcılığı, giriş hatası, yükleme, boş sonuç ve kontrollü 503 sonrası tekrar deneme doğrulandı.
- Geçici FastAPI örneği yalnız `dermaai_demo` veritabanına bağlandı. Girişten sonra gerçek modu boş kaldı. Demo grafiği, kategori filtresi, fiyat sıralaması, sayfalama, API araması, boş fiyat alarmı listesi, profil ve çıkış doğrulandı.
- Tam tarayıcı matrisi, erişilebilirlik denetimi, gerçek alarmlı bildirim listesi ve üretim dağıtımı bu turda denenmedi. Kullanıcı değerlendirmesi öncesi Faz 2’ye geçilmedi.

## Faz 2 teslim kapsamı

- React Router ile 14 bağımsız modül, aktif navigasyon, breadcrumb ve doğrudan URL erişimi.
- Kayıt, giriş ve sayfa yenilemede oturum devamlılığı. Yerel vekil, FastAPI belirtecini `HttpOnly`, `Secure` ve `SameSite=Strict` oturum çerezine alır. Gerçek ve demo ortamının çerezleri, API hedefleri, JWT anahtarları ve PostgreSQL veritabanları ayrıdır.
- Mevcut API’ye bağlı pasta, bar, fırsat dağılımı, fiyat histogramı ve yeterli veri olduğunda zaman serisi. Grafik kodu gerektiğinde yüklenir. Satış ve tarihçe için veri yokken boş/yetersiz durum gösterilir.
- Veri toplamada sağlayıcı ve tarama durumu, işlemede kalite/hata incelemesi, ML’de mevcut model ve metrikler, danışmanda kanıtlı kural tabanlı içgörüler. Gerçek kaynak bağlama, yeni toplayıcı ya da harici model çağrısı bu fazın çalışma kapsamı dışında.
- Rapor, takip ve abonelik işlemleri mevcut sunucu plan ve rol kontrollerini kullanır. Kullanıcı yönetimi ile satıcı anahtarı düzenlemeleri mevcut Streamlit akışında yer alır.

### Faz 2 kabul kontrolü sonuçları

- Chromium demo turu geçti. Pazar özeti ve 13 diğer rota; kayıt/giriş, çerezin yenilemede korunması, gerçek ortamın demo belirtecini reddetmesi, çıkış, mobil gezinme, tema, arama ve breadcrumb doğrulandı.
- Demo grafikleri, marka seçimi, tarama detayı, model sonuçları, takip ve alarm işlemleri, Excel indirme ve Starter PDF reddi doğrulandı. Gerçek satış ve dolu fiyat endeksi arşivde veri yetersizliği nedeniyle tarayıcıda doğrulanmadı.
- `npm run build` ve 4 hedefli FastAPI testi geçti. Tam kalite matrisi, üretim oturumu ve dağıtım sonraki fazlara kaldı.

## Faz 3 veri mühendisliği

| Teslim | Kabul kanıtı |
|---|---|
| Lisanslı dosya sağlayıcısı ve ETL | UTF-8 CSV ve ilk çalışma sayfasından XLSX ayrıştırılır. Dosya, satır ve açılmış arşiv boyutları sınırlı. Lisans referansı, kaynak, UTC gözlem zamanı, SHA-256 ve hata konumu kaydedilir. Önizleme yazmaz. |
| Temizleme ve yükleme | Alan doğrulaması, ürünü kimliğe göre tekilleştirme ve kalite skoru sağlanıyor. Skor, geçerli satır oranı ile fiyat doluluk oranının çarpımıdır. Terfi eşiğini geçemeyen dosya yalnız teşhis kaydı bırakır. |
| Tekrar ve geri alma | Kimlik içerik, kaynak, biçim, lisans ve gözlem zamanından türetilir. PostgreSQL eşzamanlı aynı dosya testi tek kayıt üretti. Hatalı yükleme, anlık kayıtlar ve alarm yan etkileri geri alınarak raporlanır. |
| İz ve geçmiş | `0004` göçü gözlem başına ürün bilgisi ekler. İlk kez yazılan gözlemlerin ad ve kategori bilgileri sonraki aktarımlarda değişmez. Eski gözlemler mevcut ürün bilgisiyle okunmaya devam eder. Aynı gözlem anı için en son kabul edilen tarama kullanılır. |
| Trendyol altyapısı | Mevcut yetkili satıcı istemcisi korunarak timeout/bağlantı tekrarları, Retry-After, sayfalama hataları ve imleç tabanlı artımlı sipariş okuma güçlendirildi. Başarılı imleç çevresinde iki gün örtüşme uygulanır. Başarısız adım geri alınır. |
| React veri merkezleri | Mobil Chromium’da demo dosyası önizlemesi, hata ve kalite görünümü, yazma engeli, değişmeyen tarama geçmişi ve kaynak izi geçti. Yetkili kalıcı aktarım REST testinde izole veritabanında doğrulandı. |

Demo `0004` üzerinde yazmasız önizleme sunar. Ana API `0003` üzerinde çalışmayı sürdürür. Gerçek ortam güncellemesi, bakım sırasında `alembic upgrade head` ve API kodunun birlikte devreye alınmasını gerektirir. `DERMAAI_FILE_IMPORT_MODE=gercek` ve `PLATFORM_ADMIN_EMAILS` yalnız yetkili kullanım için açılır. Lisans bilgisi kullanıcı beyanıdır. Canlı Trendyol veya lisans sağlayıcısı doğrulaması ertelendi, dosya yüklemeleri tam gözlem olarak alınır ve artımlı okuma satıcı siparişlerinde uygulanır.

## Faz 4 ilk teslim · Model kanıtı

- **İşlevsellik ve veri doğruluğu:** İlgi regresyonu bilinen ürün ailelerini aynı doğrulama katında tutar. Aile kimliği yoksa ürün kimliğini kullanır. Yeterli örnek, bağımsız grup veya hedef çeşitliliği yoksa metrik üretmez. API kaynak ve ürün kapsamını döndürür.
- **Tasarım ve kullanıcı deneyimi:** React model ekranı önce kaynak, gözlem zamanı ve uygun ürün sayısını verir. Teknik metrikler ve analiz tabloları açılabilir ayrıntılara taşındı. Görsel ve mobil tarayıcı doğrulaması açık.
- **Güvenlik:** Mevcut API kimlik ve plan sınırları kullanılıyor. Canlı kaynak veya ücretli çağrı yok. Bu dilimde kapsamlı güvenlik regresyonu yapılmadı.
- **Performans ve kod kalitesi:** Random Forest tek iş parçacığıyla çalışır. TypeScript/Vite ve ilgili ML/API testleri geçti. Gecikme ve bellek profili, grafik paketi boyutu ve kapsamlı erişilebilirlik kontrolü açık.
- **Test kapsamı ve ticari kullanılabilirlik:** Ailelerin eğitim ve test katlarında çakışmaması, tek ailede ölçüm üretilmemesi ve demo kaynağının API yanıtı ile taşınması test edildi. Gerçek veri ve müşteri kabulü bekliyor. Bu sonuçlar satış veya gelecek talep tahmini değildir.

## Faz 4 teknik teslim ve kabul kanıtı

| Alan | Sonuç |
|---|---|
| İşlevsellik | Ürün/kategori fırsat bileşenleri, K-Means küme kalitesi, Apriori, gruplu regresyon, fiyat sapmaları, marka/rekabet, birim fiyat, içerik gözlemi ve kural tabanlı danışman mevcut. |
| Tasarım | Kaynak ve karar bilgisi önce gelir. Ağırlıklar, model metrikleri ve örnek kapsamı açılabilir ayrıntıda. |
| Kullanıcı deneyimi | İzole Chromium turunda fırsat açıklaması, birim seçimi, rekabet, INCI yeterliliği, tahmin engeli, model metrikleri ve danışman akışı geçti. |
| Veri doğruluğu | Gram ve mililitre ayrı emsal grubunda. Emsal medyanında ürünün kendi fiyatı hariç. HHI bilinen değerlendirme kapsamına bağlı. INCI analizi yalnız lisanslı dosyada bildirilen ve iki tarihte eşleşen tam listeleri kullanır. Başlıktan çıkarılan ifadeler ayrı. |
| Güvenlik | İzole demo ve mevcut izin kontrolleri kullanıldı. Gerçek kaynak, harici model ve ana veritabanı göçü kullanılmadı. |
| Performans | Windows i7-13620H, demo PostgreSQL, tek yerel istemci. 268 ürün, 1 ısınma + 20 ardışık HTTP isteği. Pazar özeti p50 115 ms, p95 144 ms, en yüksek 154 ms. Model API’si üç ölçümde 2,39–2,48 sn. Çevrimdışı 1.000 satır model akışı, 864 arşiv ürünü ve 136 test satırı ile üç ölçümde medyan 4,07 sn. |
| Erişilebilirlik | Klavyeyle fırsat ayrıntısı açıldı. 390 px danışman ekranı koyu temada yatay taşma vermedi. Tam erişilebilirlik ve tarayıcı matrisi açık. |
| Kod kalitesi | Yöntem sürümleri ve tarama kimlikleri API’de ve React’te izlenebilir. Tarihsel tahmin, ayrı ölçüm ve geçmiş sınama koşullarına bağlı. TypeScript/Vite derlemesi geçti. |
| Test kapsamı | Tam varsayılan pytest paketi 160 geçti, üç ortama bağlı test varsayılan koşuda atlandı. PostgreSQL arşiv vakası salt okunur demo bağlantısıyla ayrıca geçti. Eşzamanlı PostgreSQL aktarımı ve özel Redis regresyonu bu fazda yeniden koşulmadı. Tarayıcı ve çevrimdışı ölçüm komutları depoda. |
| Ticari kullanılabilirlik | Demo ve sentetik testler teknik yolu doğruluyor. Gerçek satıcı verisi, tedarikçi INCI beyannamesi, üretim yükü ve müşteri kabulü bekliyor. |

Tahmin yalnız bir sonraki gözlemi hedefler. Aynı kaynaktan en az 12 düzenli gözlem, en az 14 günlük süre ve her adımda en az beş eşleşen ürün gerekir. Son değeri taşıyan taban modelden zaman sıralı sınamada en az %10 daha düşük MAE aranır. Demo arşivi tek gözlem içerir, bu nedenle tahmin sunmaz. Yeterli örnek ve engellenen örnekler sentetik testlerle doğrulandı.

Tarayıcı kontrolü `node frontend/scripts/check-analysis-demo.mjs`, çevrimdışı ölçüm `python -m scripts.benchmark_analytics`. Güncel izole demo `:5174` ve API `:18002`. Ana ortam `0003`, izole demo `0005`. Chromium ve Firefox demo analizi geçti. Chromium mobil koyu danışman axe denetimi geçti. WebKit yerel HTTP oturum akışında başarılı olmadı. Tek kayıt zamanlı arşiv ile dolu tahmin, tarihsel sapma ve beyan edilmiş INCI doğrulaması açık.

## Faz 5 güvenlik teslimi ve kabul kapıları

- İzole demo kimliğinde veritabanı oturumu, yenileme rotasyonu, TOTP, iptal, hesap bazlı hız sınırı ve denetim kayıtları devrede. React oturum doğrulaması `node frontend/scripts/check-security-demo.mjs` ile tekrarlanabilir.
- Veri dışa aktarma ve silme talebi kuruluş kapsamındadır. Kalıcı silme, hukuki inceleme, RLS ile ek veri katmanı izolasyonu, üretim rollerinin ayrılması ve yedek kurtarma tatbikatı üretim kabul kapılarıdır.
- OWASP risk eşlemesi ve yayın gereksinimleri [tehdit modelinde](THREAT_MODEL.md) ve [güvenlik işletiminde](SECURITY.md) tutulur. Ölçülen sonuçlar ve tarama bulguları [oturum devrindedir](HANDOFF.md).
- Final sertleştirme şeması `0006` izole PostgreSQL denetiminde. Yerel kabul kanıtı ve üretim kapıları [Faz 5 kabul raporunda](SECURITY_ACCEPTANCE.md). Standart demo ve ana ortamın bakım penceresi ayrı değerlendirilir.

## Faz 6 ticari ürün doğrulaması

| Alan | Yerel teslim ve kanıt |
| --- | --- |
| İlk kullanım | Kuruluş ve kullanıcıya göre tarayıcıda saklanan rehber, kaynak yardımı, rol ve geçerlilik süreli ekip daveti. Chromium masaüstü ve mobilde rehber yenilemeden sonra aynı adımda açıldı. Davet kotası, yanlış adres ve tekrar kullanım otomatik testte doğrulandı. |
| Abonelik | Üç paket, etkin kullanım ve kalan haklar, bekleyen talep tekrarlarını birleştirme, süre sonunda erişim kapatma, başarısız ve iptal edilmiş ödeme senaryoları. HMAC test sağlayıcısı üretimde kapalı. Kullanıcı ekranı test ödemesini etiketler. Resmî fatura belgesi ve canlı tahsilat açık. |
| Ticari istihbarat ve rapor | Ürün, marka ve kategori takibi, özel etiket, mevcut fiyat alarmları, kanıtlı danışman, kuruluş adı taşıyan Excel/PDF ve son yedi güne bağlı yönetici özeti ve Excel. Haftalık export eski veya eksik gözlemde reddedilir. Zamanlanmış gönderim ve çok gözlemli gerçek fiyat değişimi açık. |
| Tanıtım ve yönetim | Etkileşimli kullanım senaryoları, paketler, sık sorulan sorular, demo formu ve arama/sosyal metadata. Ayrı platform ekranı, onaylı kullanıcı kimliğiyle kuruluş durumu, sağlık, kullanım, kaynak, güvenlik ve destek kaydı inceleme. Müşteri destek kaydı oluşturur, yetkili operatör kapatır. Yayımlama ve tam operasyon kabulü açık. |
| Güvenlik ve performans | Faz 5 üretim kapıları yürürlükte. Sentetik destek ve davet tabloları `0007` / `0008` RLS politikaları taşır. Önceki izole PostgreSQL çalışmasında `0007` ve rol izinleri doğrulandı. Bu oturumda `0008` migrasyonu ve uçtan uca akış SQLite üzerinde doğrulandı. Son PostgreSQL desteği ve ödeme eşzamanlılığı, üretim yük profili ve manuel erişilebilirlik açık. |

Yerel tarayıcı rotası `node frontend/scripts/check-commercial-demo.mjs`. İzole `0008` API `127.0.0.1:18006`, geliştirme HTTPS React `127.0.0.1:5184` ve `python -m uvicorn scripts.commercial_preview:app --host 127.0.0.1 --port 18007` önyüzünü kullanır. API yalnız test veritabanına bağlanmalıdır. Güvenilir yerel test sertifikası `NODE_EXTRA_CA_CERTS` ile sağlanır. Normal Docker tanıtım sitesi mevcut Nginx yapılandırmasını kullanır.

FastAPI istek veritabanı oturumu fonksiyon kapsamındadır. Giriş yanıtından hemen sonra yapılan isteğin henüz kalıcılaşmamış oturuma denk gelmesi ayrı bağlantıyla test edildi. Minimum FastAPI bağımlılığı `0.121.1`. [FastAPI bağımlılık kapsamı](https://fastapi.tiangolo.com/advanced/advanced-dependencies/)

## Faz 7 doğrulama devri

- İzole PostgreSQL 16.16’da `0008` erişim politikaları, `0009` göçü ve ters göçü, CSV COPY geri yükleme ve gerçek PostgreSQL katalog okuması geçti.
- Katalog sayfalama ve fiyat dağılımı API sözleşmesi, React kod ayırma, alarm sorgu sayımı ve uygulama içi haftalık raporlar uygulandı. Chromium ve pytest doğrulamaları [kabul raporunda](PRODUCT_QUALITY_REPORT.md). Üretim güvenliği, büyük veri performansı, canlı ödeme ve yasal belge entegrasyonu yayın kapısıdır.
## Faz 7.5 üretim sertleştirmesi

API ve worker için zorunlu PostgreSQL rolleri, tam fiziksel geri yükleme, iki gerçek API süreciyle Redis kesinti/kurtarma, 100.000 ürünlük sorgu testi ve otomatik arayüz denetimleri geçti. Docker Desktop üzerinde temiz dağıtım ve mantıksal geri yükleme, manuel erişilebilirlik ve üretim güvenlik kapıları açık. [Kabul kanıtları](FINAL_ACCEPTANCE_REPORT.md) · [Devir notu](HANDOFF.md)

