# DermaAI Faz 7.5 kabul raporu

7–8 Aralık 2026 · `dermaai-production` · temel commit `1b8bc81`. Kanıtlar yerel çalışma ağacına aittir. **Üretim kabulü bekliyor.**

| Alan | Doğrulanan sonuç | Kapsam |
|---|---|---|
| PostgreSQL servis kimliği | Compose eksik servis adresini reddetti. Üretim API başlangıcı yalnız `dermaai_api` ile, günlük iş yalnız `dermaai_worker` ile geçti. Sahip ve ters servis kimliği iki giriş noktasında reddedildi. | Yeni, sentetik PostgreSQL 16.16 kümesi. Ana ortamda göç yapılmadı. |
| Yetki ve tenant | API iki kuruluşu oluşturdu. Worker kuruluş tercihini okudu, karantinadaki test girdisinden haftalık XLSX üretti. İkinci çağrı yeni rapor üretmedi. Gerçek veri modunda rapor oluşmadı. Worker kullanıcı tablosunu okuyamadı. API rapor silemedi. Tenant bağlanmadan rapor görünmedi. | Gerçek roller ve RLS. Yetkili sağlayıcıyla senkron ve canlı ödeme bu testin dışında. |
| Tam fiziksel geri yükleme | Temiz kapanan kümenin yedeği ayrı dizine geri yüklendi. Kaynak, yedek ve geri yükleme kopyasında 1.104 dosyanın SHA-256 özeti eşleşti. Kopya bağımsız bağlantı noktasında açıldı. Şema `0009`, 100.000 ürün, iki kuruluş, rapor ve rol sınırları yeniden doğrulandı. | Windows üzerinde soğuk küme yedeği. Canlı WAL arşivleme, zaman noktasına dönüş ve uzak yedek için ayrı tatbikat gerekir. |
| Yük | 100.000 sentetik ürün, 50 marka, bir ısınma ve dört eşzamanlı okuyucuyla 100 sorgu. Marka filtresiyle sıralanan ilk 25 kayıt için bağlantı alımı dahil p95 **2,8 ms**. | Loopback PostgreSQL, 16 MiB shared buffers. HTTP, ML ve genel üretim kapasitesi bu ölçümün dışında. |
| React, tanıtım ve onboarding | Chromium ile mobil açık ve masaüstü koyu temada 15’er rota, tablette dört rota geçti. axe, yatay taşma, klavyeyle katalog sayfalama ve rapor tercihinin kalıcılığı kontrol edildi. Tanıtım ve müşteri yolculuğu 390 ve 1440 px’de geçti. | Mevcut izole demo. Yönetim ekranının yetkisiz görünümü tarayıcıda, yetkili işlemleri API testlerinde sınandı. |
| Streamlit | Girişte 23 karakterlik MFA kurtarma kodunu kesen alan düzeltildi. AppTest giriş alanlarının etiketlerini ve kod uzunluğunu doğruladı. Demo ve boş gerçek veri görünümleri pytest kapsamındadır. | Manuel ekran okuyucu turu ve yetkili yönetici tarayıcı turu açık. |
| Regresyon | Tam varsayılan pytest koşusunda 175 geçti, dört ortam testi atlandı. Sonradan eklenen iki eksik bağlantı testi ayrıca geçti. Tek uyarı Starlette/httpx test istemcisiyle ilgili. | Atlananlar PostgreSQL arşiv, eşzamanlı ETL, final RLS ve Redis sunucusu fikstürleridir. Yerel tatbikatlar ayrı kanıttır. |
| Docker | Compose çözümlemesi servis adreslerinin zorunlu olduğunu ve kimlik bilgilerinin servisler arasında ayrıldığını doğruladı. Geri yükleme betiğinin eksik veya geçersiz özeti Docker komutundan önce reddettiği doğrulandı. | Desktop Linux motoru kapalı. Tek imaj ön kontrolü named pipe hatası aldı. Yeni imaj, Compose ağı ve Docker içindeki mantıksal geri yükleme doğrulanamadı. |

## Yeniden doğrulama

### Redis kesintisi ve analiz doğruluğu · 8 Aralık

- Gerçek Redis **7.4.11**, ayrı PostgreSQL geri yükleme kopyası ve iki Uvicorn API süreciyle sınandı. İki süreç aynı kotayı tüketti. Üçüncü istek 429 aldı. Redis bellek sınırı aşıldığında iki API de hem hazırlık hem korunan uçta 503 döndürdü. Redis dururken canlılık uçları 200 kaldı. AOF üzerinden yeniden başlatınca hazırlık 200'e döndü, dolu kota 429 vermeyi sürdürdü, yeni sayaç istek kabul etti.
- İlk bellek baskısı testi bir hata yakaladı. Redis hazırlık yazısını reddederken eski Lua betiği normal kota sonucu döndürebiliyordu. Betik Redis 7 Lua betiği olarak tanımlandıktan sonra aynı senaryo iki süreçle geçti. İzole Windows test ikilisi yayınlanan SHA-256 ile doğrulandı. Linux konteyneri içindeki prova Docker kabulüne dahildir.
- Fiyat alarmları için sıfır, negatif veya sonlu olmayan fiyatların ve geçersiz eşiklerin yanlış bildirim üretmesi engellendi. Beş yeni sınır vakası dahil 13 fiyat alarmı testi geçti.
- Redis tekrar komutu `python -m scripts.check_redis_recovery <redis-server.exe>`. İki HTTP kopyasını eklemek için `DERMAAI_QA_API_DATABASE_URL` ayrı bir loopback PostgreSQL veritabanındaki `dermaai_api` rolünü göstermeli, veritabanı adı `_test` ile bitmelidir.

### Operasyon ve açık kabul koşulları

- `python -m scripts.check_native_postgres backups/faz7-pg16/bin` yalnız yeni bir test kümesi oluşturur ve tatbikat sonunda kendi süreçlerini kapatır. Test yedekleri Git dışındaki `backups/` dizinindedir.
- Tarayıcı denetimleri için `node frontend/scripts/check-quality-demo.mjs` ve `node frontend/scripts/check-commercial-demo.mjs` mevcut izole demo adreslerini kullanır.
- Yayın öncesinde yeterli RAM bulunan izole bir Docker motorunda tek imajı derleyin. Compose üzerinde migration, uygulama başlangıcı, worker, Redis, ters vekil ve mantıksal geri yüklemeyi birlikte doğrulayın. Ölçülen boş fiziksel bellek yaklaşık 3,0–3,3 GiB idi.
- Üretim TLS/vekil zinciri, kimlik ve ödeme kayıtlarının tenant izolasyonu, ayrı denetim deposu, anahtar kurtarma, gerçek RTO/RPO hedefleri ve manuel erişilebilirlik onayı için önceki yayın kapıları geçerlidir. [Güvenlik kabulü](SECURITY_ACCEPTANCE.md) · [Ürün kalite raporu](PRODUCT_QUALITY_REPORT.md)


## Nihai kabul güncellemesi · 11 Aralık 2026 (Faz 3.0 satış zekâsı)

**Tamamlanan ve doğrulanan (izole ortamda, sentetik/sahte istemci):** tam pytest 258 geçti/4 atlandı; `check_native_postgres` (şema 0012, RLS, 100 bin ürün p95 ≈ 1 ms, soğuk geri yükleme); `qa_demo_env security-final`; `check-quality-demo.mjs` (390/1440/768 px, axe); `check-sales-tools.mjs`; React/TS derleme. Zincir (toplama → kâr → talep → reklam kalibrasyonu → aksiyon → haftalık rapor) `tests/test_entegrasyon_zinciri.py` ile doğrulandı. Bu oturumda 4 hata düzeltildi (bkz. PRODUCT_AUDIT.md).

**Tamamlanan, gerçek veriyle DOĞRULANMAMIŞ:** SKU aksiyon motoru, kâr/indirim hesabı, talep tahmini, reklam kalibrasyonu ve bütçe, satıcı bağlantı ekranı. Hiçbiri gerçek Trendyol verisiyle koşmadı; doğruluk iddiası yoktur.

**Eksik (güvenli ve küçük):** AI danışmanı ↔ aksiyon bağlantısı, komisyon/iade/finans mutabakatı, `api/main.py` kalan rotaların taşınması. Gerçek veri olmadan eklenmesi yanıltıcı olacağından bilinçli ertelendi.

**Dış bağımlılık nedeniyle ENGELLİ:** BLOCKERS.md (B1–B14, B16); kullanıcı işlemleri öncelik sırasıyla dosyanın sonunda. **Üretim kabulü hâlâ bekliyor.**

## Mühendislik kapanışı · 11 Aralık 2026

**Doğrulandı (izole, sentetik/sahte istemci; gerçek dış API çağrısı yok):** tam pytest **270 geçti, 4 atlandı**; `check_native_postgres` (+CSV içe aktarma yazma yolu RLS); `qa_demo_env security-final`; `check-quality-demo.mjs` (yeni bağımsız küme, TLS); `check-sales-tools.mjs`; **`check-e2e-customer.mjs`** (kayıt → rapor tek oturum); React derleme.
**Tamamlandı:** AI danışmanı ↔ aksiyon motoru; mutabakat altyapısı (matematik testli); CSV/Excel aktarımı (şablon, eşleştirme, önizleme, hata raporu, tekrar engeli); uçtan uca senaryo; bağımsız denetim rehberi ve anlık görüntü aracı.
**Gerçek veriyle DOĞRULANMADI:** tüm finansal hesaplar, mutabakat, tahminler, Trendyol istemcisi. **Bilinen tutarsızlık:** komisyon tabanı (kâr modeli KDV hariç, mutabakat varsayılanı KDV dahil) — pilotta çözülecek.
**Engelli (dış bağımlılık):** BLOCKERS.md'deki liste; üretim kabulü bekliyor. Yeni modül eklenmedi; kapsam sabit.
