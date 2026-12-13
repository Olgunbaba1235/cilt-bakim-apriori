# DermaAI güvenlik işletimi

Güvenlik bildirimlerini depo yöneticisine özel kanaldan iletin. Bildirime etkilenen sürümü, zamanı ve maskelenmiş istek kimliğini ekleyin. Anahtar, parola, jeton veya müşteri verisi eklemeyin.

## Kimlik ve yetki

- API, etkin oturumu ve üyeliği veritabanından doğrular. Rol ve abonelik yetkileri sunucuda uygulanır. Hesap ve veri talepleri oturumun kuruluşuyla sınırlıdır.
- Erişim jetonu en fazla 15 dakika, yenileme ailesi en fazla 7 gün geçerlidir. Yenileme sırasında eski jeton tüketilir. Tekrar kullanım aileyi iptal eder. Kullanıcı etkin oturumlarını görebilir ve iptal edebilir.
- TOTP kurulum sırrı şifrelenir. Etkinleştirme oturumları iptal eder ve tekrar kullanılan kodlar reddedilir. Sekiz kurtarma kodu bir kez gösterilir, kullanıcıya özel anahtarlı özetle saklanır ve girişte atomik olarak tüketilir. Kurtarma, eski oturumları iptal eder ve TOTP etkin kalır. Kod oluşturma ve yenileme doğrulama uygulaması gerektirir. TOTP anahtarı ve bütün kurtarma kodları kaybolursa operatör doğrulama süreci henüz yoktur. WebAuthn ayrı bir yayın hedefidir.
- React vekilinde HttpOnly ve SameSite=Strict çerezler ile mutasyonlarda Origin doğrulaması uygulanır. Yenileme çerezi `/api/session` ile sınırlıdır. Yayında TLS, kesin origin listesi ve ters vekil güven sınırı yapılandırılmalıdır.

## Altyapı, AI ve denetim

- Üretimde Redis sayacı kullanılamıyorsa korunan istekler 503 alır. Süreç içi yedek sayaç geliştirme ortamına özgüdür. Ağ kenarında gövde boyutu ve bağlantı zaman aşımı ayarları yayın kapısıdır.
- AI varsayılan olarak dış sağlayıcıya kapalıdır. Etkinleştirilirse dışarıya yalnız sayısal, izinli pazar kanıtı ve konu sınıfı gönderilir. Kanıt kimlikleri yerel kayıtla doğrulanır. Kuruluş kotası sunucuda uygulanır.
- Uygulama rolü kuruluş kapsamındaki denetim kayıtlarını okuyabilir ve ekleyebilir. `UPDATE`, `DELETE` ve `TRUNCATE` izinleri yoktur. Ayrı, kontrollü bakım yetkisi saklama politikasını uygular. Veritabanı yöneticisi ve dış denetim deposu için ayrı koruma gerekir.
- Kuruluş sahibi kuruluş profilini, üyeleri, takipleri ve alarmları dışa aktarabilir ve inceleme talebi açabilir. Ayrı ve yetkili bakım süreci `python -m dermaai.cli privacy-erase-organization TALEP_ID KURULUS_ID --inceleme-onayli` ile kuruluş ve bağlı kayıtlarını işlemsel olarak silebilir. Satıcı taramaları da kaldırılır. `privacy-retention ISO_8601_ESIK --politika-onayli` süresi dolmuş oturumları ve onaylanan eşikten eski denetim olaylarını temizler. Komutları çalıştıran yetkili bakım rolü API rolünden ayrılmalıdır. Hukuki inceleme, yedeklerde saklama, ödeme kayıtları ve bağımsız demo talepleri için politika üretim öncesi açık.

## PostgreSQL rolü

`dermaai_api` ve `dermaai_worker` ayrı LOGIN rolleridir. Şema sahibi, uygulama izni tanımını `python -m dermaai.db.runtime_roles` ile uygular. API ve worker başlangıçta bağlantı kimliğini, sahipliği, üyelikleri ve tablo izinlerini denetler. Worker kuruluşun tenant bağlamını her işlem için yeniden bağlar. Kimlik ve ödeme tabloları için uygulama katmanı izolasyonu ve harici denetim deposu üretim kabulünde ayrıca değerlendirilir. [Kurulum ve roller](docs/DEPLOYMENT.md)

## Yedek ve yayın kapısı

İzole demo yedeği yeni bir PostgreSQL veritabanına tek işlemle geri yüklenerek doğrulandı. Üretimde şifreli ve erişimi sınırlandırılmış ayrı ortam yedekleri, anahtar kurtarma, RPO/RTO hedefleri ve düzenli felaket kurtarma tatbikatı gerekir. Demo yedeğini ana veritabanına uygulamayın.

Git geçmişi, Python ortamı ve npm bağımlılıkları güvenlik taramasına tabidir. Bulguların konumu ve durumu HANDOFF.md içinde tutulur. Güvenlik bulguları kapatılana kadar yayın onayı açık kalır.
