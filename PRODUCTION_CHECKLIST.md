# Üretim kontrol listesi

Durum: ☑ bu depoda doğrulandı (izole) · ☐ açık (kullanıcı/dış). Üretime yayın ayrıca kullanıcı onayı ister (B13).

## Kod ve test
- ☑ Tam pytest, React/TS derleme, tarayıcı testleri (mobil/masaüstü, axe), PostgreSQL RLS izolasyonu, `security-final`
- ☐ GitHub Actions (push gerekir, B8)
- ☐ Bağımsız sızma testi; manuel ekran okuyucu denetimi (B9)

## Altyapı
- ☐ Alan adı, TLS, ters vekil (B6); ☐ tek imaj Docker derlemesi (RAM yeterliyken, kullanıcı yetkisiyle)
- ☐ Ana veritabanında migration 0010–0012 **kullanıcı onayıyla** (B14); önce yedek + geri yükleme tatbikatı (`scripts/geri_yukle.sh`)
- ☐ `FERNET_KEY` ve tüm sırlar ortam değişkeni/sır yöneticisinde; repoda yok
- ☐ Roller: `dermaai_api` / `dermaai_worker` kısıtlı profil (scripts/security_app_grants.sql)
- ☐ Redis hız sınırı (çok süreçli), günlük `daily` ve `weekly-reports` zamanlayıcı
- ☐ Harici değiştirilemez denetim günlüğü (B7); yedek şifreleme ve RTO/RPO hedefleri

## Ticari / yasal
- ☐ Canlı ödeme (B10); ☐ KVKK, aydınlatma, sözleşme (B11); ☐ pilot (B12)
- ☐ Üçüncü taraf veri: yazılı hak teyidi olmadan `DERMAAI_MARKET_API_CUSTOMER_SOURCES` boş kalır (B1/B2)

## Yayın günü
Smoke: `/hazir`, giriş, bağlantı testi, ilk senkron, bir rapor. Geri dönüş: önceki imaj + veritabanı yedeği.
