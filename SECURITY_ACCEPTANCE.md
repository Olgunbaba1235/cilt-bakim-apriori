# Faz 5 güvenlik kabul raporu

6 Aralık 2026 · `dermaai-production` · HEAD `1b8bc81` ve çalışma ağacı.

**İzole ortam teknik doğrulaması tamamlandı. Üretim kabulü açık.** Ana veritabanı `0003`, standart demo `0005`. `0006` yalnız yeni sentetik PostgreSQL test veritabanına ve geri yükleme kopyasına uygulandı. Gerçek müşteri verisi kullanılmadı.

| Kontrol | Kanıt |
| --- | --- |
| RLS ve kısıtlı rol | PostgreSQL üzerinde tenant bağlamı yokken boş sonuç, doğru tenant için erişim, diğer tenant satırını silme ve ekleme engeli, satıcı taraması ayrımı ve bağlantının sonraki işleminde bağlam temizliği doğrulandı. HTTPS test API’sinin `dermaai_final_test_app` ile bağlandığı `pg_stat_activity` üzerinden görüldü. |
| Denetim kayıtları | Uygulama rolü kendi tenant’ına kayıt ekledi. `UPDATE`, `DELETE` ve `TRUNCATE` gerçek PostgreSQL’de `42501` ile reddedildi. Yönetici ve ayrı depolama tehditleri açık. |
| MFA | Parola ve tek kullanımlık anahtarlı özet ile kurtarma, yanlış parola ve tekrar kullanım reddi, eski oturum iptali test edildi. React’te doğrulama kurulumu ve kod girişi sade bir hesap ayarındadır. |
| Veri yaşam döngüsü | Sahip dışa aktarımı ve ayrık kuruluş erişimi test edildi. Onaylı bakım yolu sadece sentetik kuruluşun ilişkili satırlarını ve satıcı taramasını sildi. Diğer kuruluş ve süreli denetim kayıtları korundu. Saklama işlemi geçmiş test olayını temizledi. |
| Negatif API kontrolleri | Oturum çerezi, CSRF, başka tenant’ın oturumu ve listesi, paket yükseltme, hatalı ek dosya uzantısı ve `Content-Length` olmadan sınırı geçen içe aktarım doğrulandı. Ortak güvenlik koşusunda 23 vaka geçti. İlk PostgreSQL silme vakasındaki ORM kısıt hatası düzeltildi. Son PostgreSQL ve ETL koşusunda 2 vaka geçti. |
| Tarayıcı ve erişilebilirlik | Chromium ve WebKit HTTPS üzerinde kayıt, giriş, yenileme, oturum listesi, CSRF ve sunucu iptalini geçti. WebKit mobil hesap ayarlarında klavye açılımı ve açık/koyu tema için WCAG 2.0 A/AA ve 2.1 AA axe kuralları geçti. Manuel ekran okuyucu ve üretim vekili testleri açık. Vite üretim derlemesi geçti. |
| Migration ve kurtarma | Sentetik veritabanında yükseltme, `0006 → 0005 → 0006` ve özel format `pg_dump` / işlemsel `pg_restore` doğrulandı. Geri yüklenen kopyada `0006`, 12 politika, 4 kuruluş ve 4 olay görüldü. İkinci rollback ve yükseltmede kuruluş ve olay sayıları korundu, `alembic check` geçti. Downgrade kurtarma kodu tablosunu kaldırır. Yeniden yükseltmede rol izinleri tekrar uygulanmalı ve kodlar yeniden üretilmeli veya onaylı yedekten geri gelmelidir. |
| Taramalar | Yerel Python ve npm denetiminde bilinen bulgu çıkmadı. Geçmişteki iki maskeli uyarı CI ve pytest imzalama fikstürüydü. Yapılandırılmış yerel anahtarla eşleşmedi. Güncel sabit test değerleri rastgele üretimle değiştirildi. İki kesin geçmiş parmak iziyle maskeli Git taraması ve kaynak kopyası Gitleaks taraması temiz. GitHub Actions çalıştırılmadı. |

## Üretime geçiş koşulları

- Üretim dağıtımı ayrı ve kısıtlı uygulama rolüyle açılmalı. Ayrı migration ve bakım rolleri kullanılmalı. Kimlik ve ödeme tabloları uygulama yetkilerine dayanıyor. Arka plan işleri ve ödeme akışı ayrı rollerle test edilmeli. Tenant GUC’si keyfî SQL yürütebilen bir uygulama hesabına karşı güven sınırı oluşturmaz.
- Dış, yönetimden ayrılmış denetim deposu ve düzenli bütünlük incelemesi planlanmalı. Bu testlerin kanıtı uygulama rolünün tarihçeyi değiştirememesidir. Yetkili bakım işlemleri ve ayrıcalıklı yöneticiler denetim kayıtlarını etkileyebilir.
- Saklama eşiği ve silme talebi incelemesi kurum tarafından onaylanmalı. Ödeme, bağımsız demo talepleri, harici sistemler ve yedekler için yayılım ve saklama politikaları hukuk incelemesini gerektiriyor. Üretimde silme çalıştırılmadı.
- Tüm doğrulama araçlarını kaybetmiş kullanıcılar için operatör doğrulaması ve WebAuthn açık. Üretim TLS, gerçek vekil, manuel erişilebilirlik, yük ve felaket kurtarma hedefleri ayrı doğrulanmalı.
- Tarihsel fikstür değerlerinden herhangi biri başka ortamda kullanılmışsa o ortamın imzalama anahtarı iptal edilmeli, yeni anahtar dağıtılmalı ve mevcut oturumlar sonlandırılmalı. MFA şifreleme anahtarıyla bağı kontrol edilmeli. İncelenen yerel yapılandırma için eşleşme görülmedi ve Git geçmişine müdahale edilmedi.

10 Aralık 2026: `tests/test_security_postgres_final.py` yeni, geçici PostgreSQL kümesinde (şema 0012, kısıtlı `NOLOGIN` rol, API izin profili) geçti. `check_native_postgres` yeni `seller_ad_spend` ve `market_api_matches` tablolarında tenant izolasyonunu doğruladı. Üretim ortamı doğrulaması değildir.
