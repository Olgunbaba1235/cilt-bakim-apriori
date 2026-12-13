# Dağıtım ve Operasyon Kılavuzu

## 1. Docker Compose ile üretime yakın kurulum

```bash
cp .env.example .env
# .env içinde SECRET_KEY, FERNET_KEY, POSTGRES_PASSWORD ve iki ayrı servis DSN'sini tanımlayın.
docker compose config --quiet          # yapılandırmayı doğrula
docker compose up -d --wait db
# Yeni bir kurulumda aşağıdaki rol hazırlığını bu aşamada tamamlayın.
docker compose up -d --build
docker compose ps                       # tüm servisler "healthy" olmalı
docker compose run --rm migrate python -m dermaai.cli import-legacy   # isteğe bağlı: DEMO veri
```

| Servis | Görev | Sağlık kontrolü |
|---|---|---|
| `db` | PostgreSQL 16 (port dışarı açılmaz) | `pg_isready` |
| `migrate` | `alembic upgrade head` (tek seferlik) | çıkış kodu 0 |
| `api` | FastAPI · `:8000` | `GET /hazir`: veritabanı ve şema sürümü |
| `ui` | Streamlit · `:8501`, API'ye HTTP ile bağlanır | `/_stcore/health` |
| `worker` | Günlük güncelleme (yalnız yetkili kaynaklar) | — |
| `landing` | nginx · `:8080`; yalnız `/api/planlar` ve `/api/demo-talebi` uçlarını API'ye vekiller | `/healthz` |

**Uç noktalar:**
- `GET /saglik`: canlılık. Süreç ayakta mı? Veritabanına bakmaz.
- `GET /hazir`: hazırlık. Veritabanı erişilebilir mi, şema sürümü ne? Erişilemezse 503 döner.

## 2. Üretim kontrol listesi

- [ ] Yetkili DBA her veritabanı kümesinde `CREATE ROLE dermaai_api LOGIN` ve `CREATE ROLE dermaai_worker LOGIN` ile iki boş rol açar. psql içinde her biri için `\password` ile farklı parola belirler. Rol üyeliği ve nesne sahipliği vermeyin. Tam DSN'leri sırasıyla `DERMAAI_APP_DATABASE_URL` ve `DERMAAI_WORKER_DATABASE_URL` olarak yapılandırın. Migration servisi şema göçünden sonra `python -m dermaai.db.runtime_roles` ile izinleri tek işlemde uygular. Fazla yetki varsa dağıtım durur. [Güvenlik kabul koşulları](../SECURITY_ACCEPTANCE.md)
- [ ] Migration öncesi güncel bir yedek alın. Boş ve dolu izole kopyada `alembic upgrade head`, `alembic check`, API sağlığı ve tenant negatif testleri çalıştırın. `0009` geriye göçü rapor ve tercih tablolarını kaldırır. Gerekirse önce rapor verisini koruyun ve şema ile birlikte önceki uygulama imajını geri yükleyin.
- [ ] Kullanıcı ve bakım rolleriyle negatif testleri çalıştırın. `/hazir` yanıtında veritabanı, Redis ve beklenen şemayı yayın sürümüyle karşılaştırın. 429 ve 5xx oranını, uçların p95 süresini, API/worker RSS değerini ve PostgreSQL bağlantı sayısını takip edin. Yetkili erişim kanıtı ve geri yükleme ölçümü yoksa yayın açık kalır.
- [ ] TLS sonlandırma (Caddy, Traefik ya da bulut yük dengeleyici) API, arayüz ve landing'in önüne konur. 8000/8501 portları doğrudan internete açılmaz.
- [ ] Vekil arkasında `TRUST_PROXY_HEADERS=true` yapılır. Hız sınırı gerçek istemci IP'sine göre çalışır.
- [ ] `SECRET_KEY`, `FERNET_KEY` ve `POSTGRES_PASSWORD` gizli yönetimde (Vault, bulut secret manager) saklanır. `FERNET_KEY` kaybedilirse kayıtlı satıcı API anahtarları çözülemez.
- [ ] Günlük yedek (bkz. §4) ve haftalık geri yükleme provası yapılır.
- [ ] Loglar (JSON, stdout) merkezi bir sisteme (Loki, CloudWatch…) aktarılır. Loglar maskelenir: parola, jeton, API anahtarı, e-posta ve telefon yazılmaz.
- [ ] `TRENDYOL_PUBLIC_COLLECTION_ENABLED=false` kalır (bkz. §5).
- [ ] Üretim API'si etkin hız sınırı ve `REDIS_URL` gerektirir. Ortak sayaca erişim kesilirse korunan istekler 503 döner. Redis bellek sınırı ve yazma hataları için alarm kurun. `/hazir` süreli bir Redis anahtarı yazmayı ve Alembic sürümünü kontrol eder. AOF saniyede bir diske eşitlenir. Ani güç kaybında son yazılar kaybedilebilir.
- [ ] Ters vekil kullanıyorsanız `TRUSTED_PROXY_HOSTS` değerine yalnız o vekili yazın.
- [ ] Portlar varsayılan olarak 127.0.0.1'e bağlıdır; dışarıya TLS sonlandıran vekil üzerinden açın.

## 3. Yönetici komutları

Haftalık raporlar kuruluş sahibinin onayıyla uygulama içinde yayınlanır. `python -m dermaai.cli weekly-reports` yalnız rapor işini çalıştırır. Mevcut günlük işte bu adımı planlamak için `DERMAAI_WEEKLY_REPORTS_ENABLED=true` kullanılır. API rolüne raporu okuma, iş rolüne üretme yetkisi verilir. İş rolü kuruluşları tararken her tenant bağlamını ayrı işlemde bağlar. Harici e-posta ve gerçek ödeme sağlayıcısı kapalı kalır.

```bash
docker compose run --rm api python -m dermaai.cli payment-requests            # bekleyen plan talepleri
docker compose run --rm api python -m dermaai.cli confirm-payment REF --evet  # ödeme alındıktan SONRA
docker compose run --rm api python -m dermaai.cli demo-requests               # landing demo talepleri
docker compose run --rm api python -m dermaai.cli create-account --organizasyon "Firma" --eposta kisi@firma.com
```

## 4. Yedekleme ve geri yükleme

Felaket kurtarma provasını uygulama ağına bağlı olmayan yeni PostgreSQL veritabanında yapın. Yedek bütünlüğünü, tarama ve kayıt sayılarını, yabancı anahtarları, tenant kapsamı ve örnek rapor indirmeyi doğrulayın. Şifreleme anahtarlarını veritabanı yedeğinden ayrı koruyun. Kurtarma süresi ve veri kaybı hedeflerini iş sahibiyle kayda alın. Üretime yönlendirme ancak bu kontrollerden sonra yapılır.

```bash
./scripts/yedekle.sh backups                       # pg_dump -Fc + okunabilirlik kontrolü + SHA-256; 14 gün saklama
./scripts/geri_yukle.sh backups/dermaai_YYYYMMDDTHHMMSSZ.dump --evet
```

- **Yedek:** Mantıksal yedektir. Uygulama çalışırken alınabilir. `YEDEK_SAKLAMA_GUN` saklama süresini belirler.
- **Geri yükleme:** Önce SHA-256 doğrulanır, uygulama servisleri durdurulur, `pg_restore --clean --single-transaction` çalışır (ya hep ya hiç), ardından şema `alembic upgrade head` ile güncellenir ve servisler başlatılır.
- **Ham tarama dosyaları** (`rawdata` volume) ayrıca yedeklenmelidir: `docker run --rm -v cilt-bakim-apriori_rawdata:/d -v $PWD:/y alpine tar czf /y/raw.tgz -C /d .`
- **Doğrulama:** CI'daki "Docker Compose uçtan uca" işi her PR'da şu turu çalıştırır: yedekle → veri ekle → geri yükle → kayıt sayısının yedekteki değere döndüğünü doğrula.
- **Öneri:** Yedekleri sunucu dışında, şifreli bir depoda tutun (ör. S3 + SSE, `restic`).

## 5. Veri kaynakları ve uyumluluk

| Kaynak | Varsayılan | Not |
|---|---|---|
| Trendyol satıcı API'si | Müşteri bağlarsa | Satıcının kendi verisi. Anahtarlar Fernet ile şifreli saklanır. |
| Trendyol kamu sayfaları | **Kapalı** | Trendyol kullanım koşulları ve veri kullanım izni yazılı olarak doğrulanmadan açılmaz. Açık olsa bile robots.txt her taramada denetlenir; engel (403/429) aşılmaya çalışılmaz. |
| Eski 864 ürünlük tarama | Karantinada | Silinmedi. Ticari analizlerde kullanılmaz, yalnız "Demo" modunda etiketli gösterilir. |

## 6. Olay müdahalesi (özet)

| Belirti | İlk kontrol |
|---|---|
| `/hazir` 503 dönüyor | `docker compose logs db api`, disk doluluğu, bağlantı sayısı |
| Çok sayıda 429 | Saldırı mı, meşru trafik mi? `RATE_LIMIT_*` değerleri |
| Satıcı senkronu `failed` | Hesap ayarları → Veri kaynakları → tarama hata kaydı. 401 ise müşteri anahtarını yenilemeli. |
| LLM hataları | Hesap ayarları → AI kullanımı. Kural tabanlı danışman çalışmaya devam eder. |

Her API yanıtında bir `X-Request-ID` başlığı vardır. Kullanıcıya gösterilen hata mesajı bu kimliği içerir ve aynı kimlik loglarda aranabilir.
