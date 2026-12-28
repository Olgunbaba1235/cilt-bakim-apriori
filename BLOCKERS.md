# Engeller: dış bağımlılık ve kullanıcı yetkisi gerektirenler

Bu işler yerelde güvenle tamamlanamaz; tamamlandı sayılmaz. Her satır: ne gerekir, kim yapar.

| Kod | Engel | Gereken | Etkilenen görev |
|---|---|---|---|
| B1 | Roketfy canlı veri | API anahtarı, ücretli kredi (kullanıcı satın alır), yazılı saklama/ticari kullanım/müşteriye sunma teyidi, gerçek yanıt şeması | Rakip radarı ve piyasa fiyatı gerçek verisi |
| B2 | MaviAPI | Gayriresmî hizmet; resmi koşul, anahtar, hak teyidi, şema doğrulaması | Aynı |
| B3 | Gerçek satıcı verisi | Müşterinin Trendyol API anahtarı + yetkilendirmesi | Gerçek SKU aksiyonları |
| B4 | Lisanslı INCI/formül verisi | Veri lisansı; beyanlı INCI | Formülasyon istihbaratı derinliği |
| B5 | Yorum kaynağı | Resmi yorum API'si veya müşteri dosyası | Yorum/şikâyet ve ürün fırsatı otomasyonu |
| B6 | Üretim TLS ve proxy zinciri | Alan adı, sertifika, üretim sunucusu | Faz 7.5 |
| B7 | Harici denetim günlüğü deposu | Değiştirilemez günlük hizmeti (hesap/ücret) | Faz 7.5 |
| B8 | GitHub Actions doğrulaması | Push gerekir (yasak) | Faz 7.5 |
| B9 | Manuel ekran okuyucu denetimi | İnsan test uzmanı (NVDA/VoiceOver) | Faz 7.5 |
| B10 | Canlı ödeme | Ödeme sağlayıcı hesabı, sözleşme | Abonelik |
| B11 | Yasal belgeler | KVKK/aydınlatma/sözleşme için hukuki görüş | Ticari lansman |
| B12 | Pilot müşteri | Kullanıcı bulur ve yetkilendirir | Pilot |
| B13 | Üretime yayın | Kullanıcı onayı | Lansman |
| B14 | Ana veritabanı göçü 0010–0013 | Kullanıcı onayı (şimdilik yasak) | Canlı kullanım |
| B16 | Sipariş bazlı reklam eşlemesi | Trendyol reklam/kampanya raporu (resmi API veya müşteri dosyası); şimdilik harcama SKU + tarih aralığıyla girilir | Reklam analitiği derinliği |

Çözülenler: B15 (demo kalite testi): `python -m scripts.qa_demo_env start` yeni bağımsız küme kurar; eski QA kümesine ve kimlik bilgisine dokunulmaz. Yerel TLS sertifikası süresi dolmuştu; `openssl req -x509 ... -addext subjectAltName=IP:127.0.0.1` ile 7 günlük yenisi üretilip `NODE_EXTRA_CA_CERTS` ile kullanıldı.


## Kullanıcıdan gerekenler — öncelik sırası (11 Aralık 2026)
1. **Pilot müşteri bul ve yazılı yetkilendir** (B12, B3): maliyet, sipariş ve reklam verisi — Trendyol API anahtarı olmadan CSV/Excel şablonlarıyla da başlanabilir (API anahtarı sonraya bırakılabilir). Hakediş dosyası da istenmeli: komisyon tabanı (KDV dahil/hariç) buradan belirlenir. Gerçek doğruluk kanıtının tek yolu bu.
2. **Hukuki görüş ve belgeler** (B11): KVKK aydınlatma, pilot sözleşmesi, üçüncü taraf veri kullanımı.
3. **Ana veritabanı göçü 0010–0013 onayı** (B14) ve **üretim yayını onayı** (B13): yalnız pilot ortamı hazır olunca.
4. **Üretim altyapısı** (B6, B7): alan adı/TLS, değiştirilemez denetim deposu.
5. **Roketfy/MaviAPI** (B1, B2): önce yazılı hak teyidi ve örnek yanıt; sonra (onayınızla) anahtar ve ücretli kredi. Pilot için zorunlu değildir.
6. **Canlı ödeme** (B10): pilot ücretsizse ertelenebilir.
7. **Doğrulamalar** (B8, B9): GitHub Actions (push onayı), manuel ekran okuyucu denetimi.
8. **Veri lisansları** (B4, B5): INCI ve yorum kaynağı; çekirdek akış için gerekli değil.


## Araştırma oturumundan eklenenler (11 Aralık 2026)
- B-R1: Video içerikleri (Sellerboard, Trendyol eğitim) izlenemedi/okunamadı; araç veya kullanıcı transkripti gerekir.
- B-R2: İndirim ("indirim") alanının sipariş verisinde `satir_tutari`'na zaten yansıyıp yansımadığı gerçek Trendyol siparişiyle doğrulanmalı; şu an `satir_tutari` indirim sonrası net kabul edilir (`trendyol_seller.py` açıklaması).
- B-R3: Komisyon KDV tabanı ve "hizmet bedeli" için resmî Trendyol belgesi/gerçek hakediş gerekir; ticari bloglar çelişkili.
- B-R4: Helium 10 KB sayfaları otomatik istemciye 403 döndü; içerik kullanıcı tarafından metin olarak sağlanmadıkça okunamaz. Spate raporlarının yöntem bölümü form arkasında.

## B-RD (11 Aralık 2026) Gerçek veri canlı bağlantısı
- MaviAPI anahtarı yok; çağrı yapılamaz. Ticari kullanım/saklama hakkı yazılı teyit edilmedi (terms v1.9 sessiz). `MAVIAPI_RIGHTS_VERIFIED` yalnız kullanıcı açar.
- MaviAPI yanıt şeması gerçek yanıtla doğrulanmadı (liste anahtarı ve fiyat alanı anlamı varsayım). Önce `provider_probe`.
- Trendyol settlements şeması ve komisyon-KDV tabanı gerçek hakedişle doğrulanmadı; `/orders/stream` uç noktası dokümanda doğrulanamadı.
- Hakediş iade/iptal türleri mutabakat şemasında işaretsiz temsil edilemiyor (atlananlar raporlanır).
- B-RD2 (11 Aralık 2026): Kullanıcı anahtar oluşturdu fakat izin teyidi (ticari kullanım/saklama/analiz sunma) yazılı verilmedi; canlı istek BAŞLATILMADI. Satıcı hesabı yok → Trendyol resmi API adımları (B bölümü) şimdilik gereksiz.
- B-RD3 (11 Aralık 2026): MaviAPI destek yanıtı bekleniyor (ticari kullanım, saklama, entegrasyon testi). Yanıt gelene kadar `MAVIAPI_RIGHTS_VERIFIED=false`, `MAVIAPI_ENABLED=false`; canlı istek yok.
- B-TY (11 Aralık 2026): Trendyol sır dosyası `%LOCALAPPDATA%\DermaAI\secrets\trendyol.env` mevcut ve üç alan dolu; `TRENDYOL_ENABLED` etkin DEĞİL ve şirketin veri kullanım yetkisi kullanıcı tarafından açıkça beyan edilmedi → canlı Trendyol isteği atılmadı. Bağlantı: `python -m scripts.pilot_env connect-trendyol <eposta> --evet`.
- B-TY2: kullanıcı "true yaptım" yazdı (TRENDYOL_ENABLED) fakat şirket veri işleme yetkisini açıkça beyan etmedi; `--evet` verilmedi → pilot hesabı açılmadı, canlı istek yok. İade (getClaims) uç noktasının epoch-ms ve hız sınırı doğrulanmadı.
- B-TY3 (11 Aralık 2026, gerçek hesapla doğrulandı): Trendyol bağlantısı ÇALIŞIYOR (7 salt okunur uç nokta HTTP 200, yanıt şemaları koddaki beklentiyle uyumlu). Ancak mağazada son 90 günde SİPARİŞ YOK, hakediş/iade kaydı YOK ve 16 üründen hiçbiri onaylı/satışta değil (`products/approved` boş). Bu nedenle satış, kâr, hakediş ve iade analizleri çalıştırılamıyor; veri uydurulmaz. Gerçek sipariş/hakediş şeması ancak ilk satıştan sonra doğrulanabilir.
- B-TY3 teşhis sonucu (11 Aralık 2026, `scripts/trendyol_teshis.py`, 40 salt okunur GET, hepsi HTTP 200): sorgu hatası YOK. Mağaza gerçekten boş: V2 onaylı ürün 0 (tüm status/dateQueryType varyantları), V2 onaysız 16 (hepsi `pendingApproval`, `rejected` 0), V1 de aynı 16'yı onaysız gösteriyor; siparişler 7/30/90/180/365 gün, tarihsiz, tüm status değerleri ve stream 56 güne kadar 0; settlements (Sale/Return) 0; claims 0. Satıcı kimliği: `/integration/sellers/{id}/addresses` 200 (yetki eşleşiyor; öneksiz yol 556 döndü, kimlik sorunu değil). Çözüm: ürünlerin onaylanıp satışa çıkması ve ilk siparişler; sonra `sync-trendyol` tekrar.
- B-MI (11 Aralık 2026): Doğrudan Trendyol kamu toplama için yazılı izin YOK → toplayıcı kapalı kalır; MaviAPI yazılı izin yanıtı bekleniyor; Roketfy için kredi satın alma yasak. Bu nedenle "satıcı hesabı olmadan gerçek Trendyol kataloğu" kabul kriteri henüz sağlanamaz.
- B-MI2 (11 Aralık 2026): MaviAPI hazır entegrasyonu için izin gelince sırayla: `.env.local` → `MAVIAPI_ENABLED=true`, `MAVIAPI_RIGHTS_VERIFIED=true` → `provider_probe` (10 kredi) → `MAVIAPI_SCHEMA_VERIFIED=true` → `mavi-katalog --kuru` → pilot katalog → (isteğe bağlı) `MAVIAPI_CATALOG_QUERIES`, `MAVIAPI_ENRICH_PRODUCTS`, `DERMAAI_MARKET_AUTOSYNC=true`. Kategori/yorum/teklif ayrıştırıcıları gerçek yanıtla doğrulanmadı; probe raporu ek alan adlarını gösterir.
- B-SCRAPE (12 Aralık 2026, Antigravity devir turu): Trendyol web scraper modülü (`dermaai/scraping/`, dinamik kategori keşfi, çoklu satıcı teklifleri, izinli yorum özeti, katalog köprüsü, zamanlayıcı) kayıtlı sentetik HTML örnekleriyle uçtan uca doğrulandı. Canlı Trendyol taraması için yazılı izin ve kullanım koşulları teyidi (`DERMAAI_SCRAPE_LIVE=true`, `DERMAAI_SCRAPE_TRENDYOL_ETKIN=true`, `DERMAAI_SCRAPE_TRENDYOL_IZIN_REFERANSI=<ref>`) gereklidir; izin doğrulanmadan kapalı kalır ve CAPTCHA/robots engelleri aşılmaz. Migration 0014 ana veritabanına uygulanmadı (B14); `/pazar/toplayici-durumu` 0014 öncesi veritabanlarında da güvenle salt okunur durum döner. Amazon TR ve Hepsiburada bilinçli olarak ertelendi.

## Çok platformlu toplama (11 Aralık 2026)
- B-MP1: Trendyol/Amazon TR/Hepsiburada canlı toplama için kaynak başına YAZILI İZİN yok; Hepsiburada robots.txt bot doğrulamasıyla okunamadı. Detay: docs/KAYNAK_IZIN_DENETIMI.md. İzin gelince: `DERMAAI_SCRAPE_LIVE`, `_<KOD>_ETKIN`, `_<KOD>_IZIN_REFERANSI`, sonra `DERMAAI_SCRAPE_AUTOSYNC` (varsayılan kapalı).
- B-MP2: 100 / 1.000 / 10.000 benzersiz ürün hedefleri gerçek veriyle KARŞILANMADI (izin yok). Yalnız sentetik 3.600 tekliflik eşleştirme ölçeği sınandı (≈4 sn).
- B-MP3: Adaptör DOM seçicileri gerçek sayfalarla doğrulanmadı (yalnız sentetik örnek); izinli kayıtlı gerçek HTML örneği gerekir.
- B-MP4: Migration 0014 yalnız SQLite'ta test edildi; izole PostgreSQL (`check_native_postgres`) bu oturumda koşulmadı; ana DB'ye uygulanmadı (B14).

## Oturum 14 (12 Aralık 2026)
- B-MP4 kısmen çözüldü: migration 0014 ve 0015 izole PostgreSQL'de doğrulandı (yükseltme, 0013'e geri alma, roller). Kalan: toplayıcı yazma yolunun (`pt.kaydet`, zamanlayıcı turu) PostgreSQL üzerinde çalıştırılması; ana DB'ye uygulama B14 onayı bekler (0015 dahil).
- B-V1: Ürün görseli ve açıklaması için veri modeli (alan + migration + kaynak izni) kararı bekliyor; izinli kaynak olmadan doldurulamaz.


## Codex motoru entegrasyonu (12 Aralık 2026)
- **B-CX1 Canlı çıktı yok:** Motor yazılı izin olmadan canlı çalışmaz (motor BLOCKERS.md). DermaAI tarafı `authorized_live` etiketini izin kapısı (`DERMAAI_SCRAPE_*`) açık değilse reddeder. Gerçek HTML/kapsam kabulü için izinli, kişisel veriden arındırılmış örnek gerekir.
- **B-CX2 Migration 0016 ana DB:** yalnız izole SQLite/PG'de doğrulandı; ana DB'ye uygulama B14 onayına bağlı.
- **B-CX3 Varyant temsili:** şema değişmeden `ürün:varyant` anahtarı kullanıldı; ürün/varyant/mağaza/para birimi için kalıcı şema kararı (ayrı varyant tablosu, çoklu para birimi) açık. Katalog köprüsü çok varyantlı ürünleri dışlıyor.
- **B-CX4 Görsel:** `gorsel_url` yalnız `__motor` meta verisinde; gösterim/depolama için kullanım hakkı kararı (B-V1).

- **B-CX5 ML için ratingCount:** motor çıktısı yalnız reviewCount verir; ML hedefi (değerlendirme sayısı) için ratingCount kaynağı (MaviAPI veya izinli sayfa) gerekir. İki alan eşlenmez.
- **[ÇÖZÜLDÜ 12 Ara, Oturum 15c] B-CX6 Teklif düzeyi alarm:** kuruluş bazlı `FiyatAlarmi` katalog ürün kimliğine bağlı; teklif/varyant alarmı için şema kararı gerekir. Şimdilik platform düzeyi fiyat değişimi akışı var.
- **[ÇÖZÜLDÜ 12 Ara, Oturum 15c — kullanıcı onayıyla, yedekli] B-CX7 Pilot DB şeması:** `backups/pilot/pilot.db` 0014–0016 tablolarını içermiyor; eklemek için kullanıcı onayı gerekir.

- **B-CX5 güncelleme (Oturum 15c):** ratingCount yokken yalnız regresyon (hedef) ve fırsat ilgi bileşeni sınırlanır; K-Means/anomali ilgi boyutsuz çalışır; apriori/benzerlik etkilenmez. reviewCount ile eşitleme kod düzeyinde kaldırıldı.

- **B-CX5 güncelleme (Oturum 15d):** Motor v1 (`parse_catalog.py`) ratingCount üretmez, yalnız reviewCount. Köprü isteğe bağlı `degerlendirme_sayisi` alanını destekler. Çözüm için motor sözleşmesine gerçek ratingCount kaynağı eklenmeli (Codex/motor sahibi) veya izinli ikincil kaynak sağlanmalı. O zamana dek: ilgi regresyonu ve fırsat skoru sınırlı; hedonik fiyat modeli alternatif olarak çalışır.
- **B-CX8 (Oturum 15d) Teklif `source` sütunu:** kaynak (`synthetic`/`authorized_live`) bugün `__motor` meta verisinde; ayrı sütun şema göçü gerektirir → ana DB onayı olmadan yapılmaz.
- **B-CX8 (18 Aralık 2026, güncellendi):** Ana Docker yolu `scripts/motor_docker.ps1`. Ortak kalp-atışlı kilit (`lease.N`), motor healthcheck, zamanlı yedek/geri yükleme, Docker React geçidi ve `ENGINE_EXTERNAL_STOP` (`/yonetisim/motor.STOP`) doğrulandı. Kalan dış/ürün sınırları: (1) üretim modunda sentetik reddedildiği ve canlı izin olmadığı için yığında gerçek pazar veri kaynağı yok (B-CX1/B-V3-1); (2) yığın eski yerel ana veritabanından ayrı — birleştirmek 0016 onayı gerektirir (B14); (3) pilot paneli Windows motor klasörünü okur, Docker birimini değil; (4) gerçek makine/Docker yeniden başlatmasında otomatik açılış görevi yalnızca kullanıcı makinesinde teyit edilir.

## V3 (13–18 Aralık 2026)

- **B-V3-1 Trendyol:** Satıcı API kullanım koşulları bulunamadı; web için yazılı izin yok. Gereken: Trendyol'dan yazılı koşul/izin (kullanıcı). Gerçek pazar verisiyle uçtan uca sınama bu yüzden yapılamadı.
- **B-V3-2 CosIng ve AB Safety Gate:** uygulama/veri seti lisansı doğrulanamadı → kapalı. Gereken: hukuk görüşü veya yazılı teyit.
- **B-V3-3 Türkiye kapsamı:** Open Beauty Facts'te `869` barkodlu 414 ürün. Türkiye içerik verisi için üretici/distribütör lisansı gerekir.
- **B-V3-4 Eski 864 ürün:** Üretim Docker imajlarından (`dermaai-app:local`, `dermaai-motor-app:local`, `dermaai-motor-react:local`, `dermaai-web:*`) ve sürüm paketinden (`dist/dermaai-*.tar.gz`) **çıkarıldı ve doğrulandı**. Yalnız yerel depoda (`data/legacy/`) karantinada ve Git geçmişinde duruyor; geçmişten silme kullanıcı kararı gerektirir.
- **B-V3-5** ODbL ve saklama soruları için hukuk görüşü (`docs/KAYNAK_ARASTIRMASI.md`).


- 27.12.2026 Akademik kesit yalnız OBF. Trendyol canlı V2 ve Buybox için yetkili mağaza kimliği, genel tarama ve yeniden dağıtım için ayrıca izin doğrulanamadı.


- 27.12.2026 • Önceki akademik kapsam kaldırıldı. Trendyol otomatik tarama, akademik kullanım ve saklama izni bulunamadı. MaviAPI yanıtı geldi, şartlar §7 kapsamında kaynak hakkı vermiyor. İzin belgesi ve kapsam olmadan toplama, analiz ve yeni teslim kapalı. Bkz. akademik/TARAMA_NOTU.md.

## 28.12.2026 • Trendyol ödevi
DermaAI-Trendyol-Demo.html ve DermaAI-Demo-Kur.cmd kullanıcı dizininde ve erişilen Git geçmişinde bulunamadı. Bu iki dosyanın uyumluluğu doğrulanamadı. Yetkili canlı kaynak sağlanmadı. İzinli JSONL aktarımı ve yerel arşiv kullanılabilir. Tek tarihten fiyat değişimi veya yükselen ürün hesaplanamaz.
