# Kod Denetimi: `duzeltme/satilabilir-surum` (commit 532616e)

Denetim tarihi: 4 Aralık 2026. Bulgular önem sırasına göre listelenmiştir. Her bulgunun yanında bu PR'daki durumu yazılıdır.

## 🔴 Kritik

| # | Bulgu | Kanıt | Durum |
|---|---|---|---|
| K1 | **Toplayıcı robots.txt'nin yasakladığı parametreyi kullanıyor.** `veri_toplama.py` istekleri `?sst=BEST_SELLER&pi=N` ile atıyordu. Trendyol robots.txt'de `User-agent: *` grubunda `Disallow: /*?sst=` ve `Disallow: /*&sst=` kuralları var (4 Aralık 2026'da doğrulandı). | `trendyol_cilt/veri_toplama.py:98` | ✅ Düzeltildi. Yeni toplayıcı yalnız sade kategori yolu ve `?pi=` kullanıyor. Her URL istekten önce canlı robots.txt'ye karşı joker karakter destekli bir ayrıştırıcıyla kontrol ediliyor. robots.txt alınamazsa ya da URL yasaksa tarama **durduruluyor** (fail-closed). |
| K2 | **Repodaki tek tarama robots uyumsuz yöntemle toplanmış.** `veri/ham/2026-12-04T20-10.jsonl` (864 ürün) `sst=BEST_SELLER` ile alındı. Python `requests` ile değil, tarayıcıdan aynı URL'lerle toplandı. | `veri/ham/` | ⚠️ Kullanıcının "mevcut gerçek verileri koru" talimatı nedeniyle silinmedi. `data/legacy/` altına taşındı. Veritabanına `kaynak=legacy_browser_import`, `robots_uyumlu=False` olarak işleniyor ve arayüzde uyarıyla gösteriliyor. Uyumlu ilk tarama başarıyla tamamlanınca aktif veri seti otomatik olarak ona geçiyor. Silinip silinmeyeceği kararı proje sahibinde. |
| K3 | **Başarısız ya da eksik tarama geçerli veriyi eziyordu.** Veri Toplama sayfası, `topla()` kaç sayfa çekerse çeksin `veri_isleme.kaydet()` ile `veri/islenmis/*` dosyalarının üzerine yazıyordu. Tarama kaydı, kapsama oranı ve hata günlüğü yoktu. | `pages/3_Veri_Toplama.py` | ✅ `scans` ve `scan_errors` tabloları eklendi. Kapsama eşiğini ve kalite kontrollerini geçmeyen tarama aktif veri setine **terfi ettirilmiyor**. |
| K4 | **Eksik değerler sıfıra çevriliyordu.** `degerlendirme = totalCount or 0` ve `indirim_orani = 0.0`, değerlendirmesi olmayan ürünle değerlendirme bilgisi gelmeyen ürünü aynı gösteriyordu. | `trendyol_cilt/veri_isleme.py` | ✅ Eksik alanlar `NULL` olarak saklanıyor. Analizler `NULL`'u açıkça dışarıda bırakıyor ve kaç kayıt dışarıda kaldığını raporluyor. |
| K5 | **Regresyonda veri sızıntısı vardı.** `StandardScaler` train/test ayrımından **önce** tüm veriye fit ediliyordu. | `trendyol_cilt/analiz.py:183` | ✅ `sklearn.pipeline.Pipeline` (ölçekleme + one-hot + model) ve K-katlı çapraz doğrulama kullanılıyor. R², MAE ve RMSE ortalama ± standart sapma olarak gösteriliyor. |

## 🟠 Yüksek

| # | Bulgu | Durum |
|---|---|---|
| Y1 | "Satış sırası", "talep" ve "pazar payı" ifadeleri satış verisi varmış izlenimi veriyordu. Değerlendirme payına dayanan HHI "pazar yoğunlaşması" diye sunuluyordu. | ✅ Ad değişikliği: "liste sırası", "ilgi göstergesi", "değerlendirme payı". Satış ve ciro yalnız yetkili satıcı API verisi varsa ve o satıcının kendi siparişleri için gösteriliyor. |
| Y2 | Apriori sonuçları sepet analizi gibi okunabiliyordu. | ✅ Kamu verisinde "ürün özelliği birlikteliği" olarak adlandırılıyor. Gerçek sepet analizi yalnız satıcı API'sinden gelen sipariş satırlarıyla, ayrı bir modda yapılıyor. |
| Y3 | Hiç otomatik test yoktu. | ✅ `tests/` altında pytest takımı eklendi (bkz. test raporu). |
| Y4 | Kalıcı veri katmanı yoktu; CSV dosyaları ve bellek kullanılıyordu. Kullanıcı, yetki ve abonelik de yoktu. | ✅ SQLAlchemy modelleri, Alembic göçü, PostgreSQL/SQLite desteği, JWT kimlik doğrulama ve plan limitleri eklendi. |
| Y5 | Katmanlar iç içeydi: Streamlit sayfaları analiz fonksiyonlarını ve dosya sistemini doğrudan çağırıyordu. | ✅ Katmanlar ayrıldı: `collectors → processing → db → ml/analytics → services → api → ui`. Arayüz yalnız istemci üzerinden servis katmanına erişiyor. |
| Y6 | Reklamlı (sponsorlu) kartlar ayıklanmıyordu. Önerilen sıralamada `cardType=ADS` kartlar listeye karışıyor. | ✅ Reklam kartları işaretlenip analizden çıkarılıyor. |
| Y7 | Kişisel iletişim bilgileri kodda sabitti (e-posta; daha önceki commit'lerde telefon numarası). | ✅ Koddan kaldırıldı, `.env` üzerinden yapılandırılıyor. ⚠️ Git geçmişindeki eski commit'lerde telefon numarası hâlâ duruyor. Geçmişi yeniden yazmak (force-push) proje sahibinin kararına bırakıldı. |

## 🟡 Orta

| # | Bulgu | Durum |
|---|---|---|
| O1 | Fırsat skoru ağırlıkları (%50/%30/%20) gerekçesiz sabitlerdi. | ✅ Ağırlıklar parametre yapıldı ve formül arayüzde açıkça gösteriliyor. Skor bir "sezgisel" olarak etiketlendi. |
| O2 | K-Means için küme sayısı ve kalite ölçütü yoktu. | ✅ Siluet skoru, k=2..8 için hesaplanıp gösteriliyor. |
| O3 | Fiyat bandı tüm veriye göre hesaplanıyordu; kategoriler arası karşılaştırmada yanıltıcıydı. | ✅ Bant, kategori içinde hesaplanıyor. |
| O4 | Hacim ayrıştırma çoklu paketleri ("2'li", "3 x 50 ml") dikkate almıyordu. Birim fiyat yanlış çıkabiliyordu. | ✅ Paket adedi ayrıştırılıyor; birim fiyat ml ve g için ayrı ayrı hesaplanıyor. |
| O5 | `streamlit<1.50` sabitlemesi `use_container_width` kullanımından kaynaklıydı. | ✅ `width="stretch"` kullanılıyor. Sürüm aralıkları güncellendi. |
| O6 | Bölge eşlemesi El & Ayak ile Banyo & Duş'u birleşik tutuyordu. | ✅ Yaprak kategoriye göre El, Ayak, Banyo ve Duş ayrı bölgeler. |

## 🔵 Düşük

- Türkçe karakterli dosya adları ve emoji sayfa adları bazı ortamlarda sorun çıkarabiliyordu. ✅ ASCII dosya adları kullanılıyor.
- `arsiv/cilt_bakim_kurallari.csv` (eski INCI kuralları) uygulamada kullanılmıyor. Repoda arşiv olarak bırakıldı.

---

# Tur 2: Production sertleştirme denetimi (5 Aralık 2026)

## Bu turda bulunan ve düzeltilen sorunlar

| Önem | Bulgu | Durum |
|---|---|---|
| 🔴 | **Kullanıcı kendine ücretli plan verebiliyordu.** `POST /plan/{kod}` sahibin planını ödeme olmadan değiştiriyordu. | ✅ Uç nokta kaldırıldı. Plan talebi yetki vermiyor; plan yalnız onaylı ödemeyle (imzalı webhook ya da yönetici CLI) etkinleşiyor. Test: `test_kullanici_kendini_ucretli_plana_yukseltemez`. |
| 🔴 | **Robots uyumsuz eski veri ticari analizlerde aktif veri olarak kullanılıyordu.** | ✅ Karantinaya alındı (`scans.karantina`). Gerçek modda görünmüyor, yalnız etiketli Demo modunda gösteriliyor, alarm tetiklemiyor. |
| 🔴 | **Silme işlemleri başka organizasyonun kaydında sessizce başarılı görünüyordu.** İşlem yapılmıyordu ama 200 dönüyordu. Tarama listesinde başka müşterilerin satıcı senkron kayıtları görünüyordu. | ✅ 404 dönüyor; satıcı senkronları yalnız sahibine görünüyor. İzolasyon testleri eklendi. |
| 🟠 | Loglarda gizli bilgi koruması yoktu (Uvicorn erişim logu, istisna metinleri). | ✅ JSON log, `GizliFiltre` (parola, jeton, API anahtarı, e-posta, telefon), istek kimliği, genel hata yakalayıcı. Doğrulama hatası girilen değeri yansıtmıyor. CI'da Docker loglarında gizli bilgi taraması yapılıyor. |
| 🟠 | Hız sınırı yoktu (kaba kuvvet ile giriş denemesi, demo form spam'i). | ✅ Yol bazlı kayan pencere sınırı, `Retry-After` başlığı, landing'de bot tuzağı. |
| 🟠 | Sağlık/hazırlık uçları ve konteyner sağlık kontrolleri yoktu. | ✅ `/saglik`, `/hazir` ve tüm compose servislerinde healthcheck. |
| 🟠 | LLM maliyeti ve kotası izlenmiyordu; veri yokken de çağrı yapılabiliyordu. | ✅ `llm_usage` tablosu (token, maliyet, süre, hata türü), plan bazlı aylık kota; veri yoksa çağrı yapılmıyor. |
| 🟡 | Deneme süresi bittiğinde erişim kesilmiyordu. | ✅ `AbonelikGerekli` → 402. |
| 🟡 | İlk alarm kuralında kayan nokta hatası (Tur 1'de düzeltildi) ve takip listesi limiti hatası. | ✅ |

## Kalan eksikler ve production riskleri (önem sırasıyla)

| # | Önem | Risk | Öneri |
|---|---|---|---|
| R1 | 🔴 | **Gerçek veri kaynağı henüz yok.** Kamu toplama kapalı (izin doğrulanmadı), satıcı API istemcisi gerçek bir hesapla hiç test edilmedi. Ürün şu an yalnız Demo veriyle gösterilebiliyor. | Bir pilot satıcıdan API anahtarı alıp `sync-seller` ile doğrulayın. Kamu verisi için Trendyol'dan yazılı izin ya da resmi bir veri ortaklığı arayın. |
| R2 | 🔴 | **Ödeme sağlayıcısı yok.** Ücretli planlar yalnız manuel onayla açılıyor. | iyzico ya da PayTR adaptörü (`OdemeSaglayici`), fatura (e-Arşiv) entegrasyonu. |
| R3 | 🔴 | **Hukuki uyum (KVKK) belgeleri yok:** aydınlatma metni, açık rıza, veri işleme envanteri, satıcı verisi için veri işleme sözleşmesi, kullanım koşulları. | Hukuk danışmanıyla hazırlayın. Landing'deki demo formuna aydınlatma metni bağlantısı ekleyin. |
| R4 | 🟠 | **Git geçmişinde kişisel telefon numarası duruyor.** | [GIT_GECMISI_TEMIZLIK.md](GIT_GECMISI_TEMIZLIK.md) planı; onayınızla uygulanır. |
| R5 | 🟠 | Hız sınırı süreç içi. Birden fazla API kopyasında sınır kopya başına uygulanır. | Redis tabanlı sınırlayıcı. |
| R6 | 🟠 | Parola sıfırlama, e-posta doğrulama ve 2FA yok. JWT iptal listesi yok (8 saat geçerli). | E-posta servisi (SES/Postmark) ve sıfırlama akışı; kısa ömürlü erişim jetonu + yenileme jetonu. |
| R7 | 🟠 | Streamlit arayüzü yüksek eşzamanlı kullanıcıda ölçeklenmez; oturum durumu sunucu belleğinde tutuluyor. | Plan gereği ikinci aşamada React. API hazır. |
| R8 | 🟡 | Hata izleme (Sentry vb.) ve metrik (Prometheus) entegrasyonu yok; yalnız yapılandırılmış loglar var. | Sentry SDK'sı, `/metrics` ucu. |
| R9 | 🟡 | Yedekler aynı sunucuda tutuluyor; şifreli ve sunucu dışı yedek otomasyonu yok. | `restic` ile S3 (SSE) ve aylık geri yükleme provası. |
| R10 | 🟡 | Ürün adından içerik çıkarımı ve birim fiyat ayrıştırması sezgisel. Karma setlerde birim fiyat hesaplanmıyor. | Satıcı API'sinden barkod ve ölçü alanlarıyla doğrulama. |
| R11 | 🟡 | `requirements.txt` aralık sürümlerle tanımlı; kilit dosyası yok. Bağımlılık açığı taraması yapılmıyor. | `pip-tools`/`uv lock`, Dependabot, `pip-audit`. |
| R12 | 🔵 | Fiyatlar varsayım (bkz. [FIYATLANDIRMA.md](FIYATLANDIRMA.md)). | Müşteri görüşmeleriyle doğrulayın. |

---

# Tur 3: Doğrulama denetimi (5 Aralık 2026, `dermaai-production`)

Önceki turlardaki iddialar kod ve testlerle yeniden kontrol edildi. Karantina, ödeme onaylı plan, sağlık uçları, LLM kotası ve
organizasyon izolasyonu uygulanmış. Aşağıdakiler eksik ya da hatalıydı.

| Önem | Bulgu | Durum |
|---|---|---|
| 🔴 | **Satıcı senkronu gerçek siparişte çökerdi:** istemci `indirim` alanı üretiyor, modelde kolon yoktu (sahte istemcili test bunu gizliyordu). | ✅ Kolon (göç 0003). |
| 🔴 | **Satıcı API istemcisi resmi dokümana uymuyordu:** akış servisine `startDate/endDate` ve 90 günlük tek pencere gönderiliyordu; ürün yolu eskiydi; birim brüt tutar satır cirosu sayılıyordu. | ✅ `lastModified*`, 14 günlük pencereler, onaylı ürün servisi, ciro = net birim fiyat × adet, 429/5xx beklemesi. ⚠️ Gerçek hesapla denenmedi. |
| 🔴 | **Hız sınırı aşılabiliyordu:** API portu açıkken `X-Forwarded-For` herkesten kabul ediliyordu. | ✅ Yalnız `TRUSTED_PROXY_HOSTS`. Arayüz tarayıcı IP'sini iletir. |
| 🔴 | **`.dockerignore` yoktu:** `.env`, `.git` ve yerel veritabanı imaja kopyalanabiliyordu. | ✅ |
| 🟠 | Starter bölge sınırı fiyat takibi ve zaman serisinde uygulanmıyordu. | ✅ |
| 🟠 | `/satis/ozet`, satış içgörüleri ve günlük satıcı senkronu planı kontrol etmiyordu. | ✅ |
| 🟠 | Her yeni kayıt (sahip) ortak veri setini değiştiren kamu taramasını tetikleyebiliyordu. | ✅ Yalnız `PLATFORM_ADMIN_EMAILS`. |
| 🟠 | Pasif kullanıcı yeniden açılarak kullanıcı limiti aşılıyordu; izleyici rolü yazabiliyordu. | ✅ |
| 🟠 | Satıcı ID doğrulanmadan API adres yoluna yazılıyordu. | ✅ Yalnız rakam. |
| 🟡 | Fiyat filtresi geçmişe satır satır uygulanıyor, sınırı geçen ürün karşılaştırmadan düşüyordu. Ölçülemeyen endeks adımı "değişim yok" gibi görünüyordu. | ✅ |
| 🟡 | Boş filtre sonucu "gerçek veri yok" diyordu; demo veri iki kez aktarılabiliyordu; bozuk webhook 500 üretiyordu; girişte kullanıcı varlığı süreden anlaşılabiliyordu. | ✅ |
| 🟡 | R5 (süreç içi hız sınırı). | ✅ Redis. |

R1 (gerçek veri yok), R2 (ödeme sağlayıcısı), R3 (KVKK), R4 (git geçmişi), R6–R12 açıktır. Ek açık noktalar:
kullanıcı sayısı limiti plan düşürülünce mevcut kullanıcılara geriye dönük uygulanmıyor; JWT tarayıcı oturumu dışında iptal edilemiyor.
