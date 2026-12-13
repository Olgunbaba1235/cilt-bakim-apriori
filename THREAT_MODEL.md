# DermaAI tehdit modeli

Güven sınırları tarayıcı, React vekili, FastAPI, PostgreSQL, Redis ve isteğe bağlı sağlayıcı çıkışıdır. Korunan varlıklar kuruluş kayıtları, özel fiyat ve satış verileri, oturumlar, sağlayıcı kimlik bilgileri, yüklenen dosyalar, denetim kayıtları ve yedeklerdir. Demo ile ana ortam ayrı bağlantı hedefleri ve kimlik yapılandırması kullanır.

| Öncelik | Senaryo | Uygulanan kontrol | Açık doğrulama veya karar |
| --- | --- | --- | --- |
| P0 | Başka kuruluşun nesnelerini okuma veya değiştirme | Sunucu tarafı rol, abonelik, nesne sahipliği ve iş tablolarında RLS | Üretim rolüne geçiş, kimlik ve ödeme tablolarının bağımsız kapsamı |
| P0 | Oturum hırsızlığı, yenileme tekrarı veya parola denemesi | Ayrı jeton anahtarları, yenileme rotasyonu, iptal, TOTP, tek kullanımlık kurtarma ve hız sınırı | WebAuthn, bütün faktörlerin kaybı ve üretim TLS testi |
| P0 | Yedek veya sağlayıcı sırrının açığa çıkması | Şifreli sağlayıcı kayıtları, demo geri yükleme tatbikatı, maskeli tarama | Anahtar rotasyonu ve üretim felaket kurtarma tatbikatı |
| P1 | CSRF, XSS veya sorgu enjeksiyonu | Origin kontrolü, çerez kapsamı, API güvenlik başlıkları, parametrik ORM ve metin render | Yayın vekilinin tarayıcı ve başlık denetimi |
| P1 | Dosya, analiz veya API maliyetinin tüketilmesi | İstek ve yükleme sınırları, analiz eşzamanlılık kotası, Redis | Dağıtık yük testi ve bağlantı sınırlarının yayın yapılandırması |
| P1 | Prompt injection, özel veri aktarımı veya sahte kanıt | Dış AI varsayılan kapalı, sabit anonim kanıt sözleşmesi, yerel atıf doğrulaması | Harici sağlayıcı açılırsa sözleşme, trafik ve gizlilik yeniden denetimi |
| P1 | Silme veya dışa aktarımın kötüye kullanılması | Kuruluş kapsamı, sahip rolü, gözden geçirilen talep ve ayrı bakım yolu | Hukuki saklama politikası, yedek ve harici sistemlere yayılım |
| P1 | Denetim kayıtlarının değiştirilmesi | API rolüne tenant kapsamlı okuma ve ekleme, değiştirme ve silmeye izin yok | Ayrı denetim deposu anahtarları, dış aktarım ve yönetici tehdidi |

RLS iş tablolarında eksik tenant filtresine karşı savunma sağlar. Oturumun tenant değeri doğrulanmış kullanıcıdan, işlem kapsamında alınır. Uygulama bağlantı kimliği veya uygulama içinde keyfî SQL yürütme yetkisi ele geçirilirse GUC değeri değiştirilebilir. Kimlik ve ödeme tabloları mevcut rekabet eden iş akışları nedeniyle uygulama kapsamına dayanır. Arka plan işlerinin kısıtlı API bağlantısından ayrılması dağıtım kapısıdır.

Denetim kapsamı için [OWASP API Security Top 10](https://api-security.owasp.org/editions/2023/en/0x11-t10/), yenileme rotasyonu için [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700.html), satır düzeyi yetki için [PostgreSQL RLS belgeleri](https://www.postgresql.org/docs/current/ddl-rowsecurity.html) referans alındı.
