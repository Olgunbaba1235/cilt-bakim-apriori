# DermaAI ürün standardı

**Complex engineering, simple experience.** DermaAI, güzellik ve kişisel bakım ekiplerinin pazar, ürün ve fiyat kararlarını izlenebilir verilerle destekler. Veri mühendisliği, analiz ve güvenlik altyapısı gelişmiş olabilir. Kullanıcı deneyimi sade, anlaşılır ve amaca yönelik kalır.

## Ürün ve deneyim

- Her özellik belirli bir müşteri problemini çözer. Kapsamı müşteri değeri, veri yeterliliği ve bakım maliyeti belirler. Çalışan akışları koru. Geçici çözümler ve işlevsiz kontroller yerine küçük, tamamlanabilir değişiklikler yap.
- Lacivert, zümrüt ve nötr tonları, ikonları, tipografiyi ve boşlukları tutarlı kullan. Açık ve koyu tema, mobil düzen, klavye kullanımı, görünür odak ve okunabilir durum mesajları kabul kapsamındadır.
- Teknik olmayan kullanıcılar için sade Türkçe yaz. Modülleri görevlerine göre grupla. Önce sonucu ve kullanıcı için anlamını göster. Teknik ayrıntıları istenince aç. Grafiği ve tabloyu ancak karara katkı sağlıyorsa kullan.

## Sektöre özgü öncelikler

Ürün ve içerik trendleri, birim fiyat, tarihsel fiyat ve kampanya, marka ve rakip istihbaratı, kategori rekabet yoğunluğu, açıklanabilir fırsat skoru ve ürün segmentasyonu. Yeterli ve yetkili geçmiş varsa tahminler. Kanıta dayalı danışmanlık, yönetici raporları, kişisel takip listeleri ve anlamlı bildirimler.

Rakip araştırmasında ürün, tarih ve kaynak kaydedilir. Bir farklılaşma önerisi, doğrulanmış boşluğa ve müşteri kararına katkısına dayanır. Karşılaştırma yapılmadan benzersizlik iddiası kullanılmaz.

İlk masa başı taraması, 6 Aralık 2026. Prisync rakip fiyatı ve fiyat geçmişi sunuyor. BEAUTYSTREAMS ürün ve içerik veritabanları ile güzellik trendi öngörüleri sunuyor. DermaAI için araştırma hipotezi, Türkiye pazarında karşılaştırılabilir birim fiyatı, kategori rekabetini ve gözlem kanıtını aynı karar ekranında birleştirmenin faydasıdır. Bu hipotez, yetkili veri ve müşteri görüşmeleriyle doğrulanmayı bekliyor. [Prisync](https://prisync.com/industries/fashion-accessories/) · [BEAUTYSTREAMS](https://beautystreams.com/)

## Veri ve mühendislik

- Her analizde gözlem kaynağı, güncellik, kapsam, yöntem ve veri yeterliliği anlaşılır olmalı. Demo, gerçek satış, popülerlik ve tahmin ayrı işaretlenir. Yetersiz kapsama varsa sonuç yerine gerekçe ve gereken veri gösterilir. Yalnız izinli kaynaklar kullanılabilir.
- Katman sınırlarını, tip güvenliğini, veritabanı bütünlüğünü ve tenant izolasyonunu koru. Güvenli API, yapılandırılmış ve maskeli loglar, izlenebilir hatalar ve geri yükleme provası gerekir. Mevcut modülleri genişlet, somut ihtiyaç olmadan yeni servis ekleme.
- Performans ölçümünde veri büyüklüğü, örnek sayısı, donanım ve dağılım kaydedilir. Örnek başlangıç hedefleri pazar okuma API’sinde p95 ≤ 1 saniye ve 1.000 ürünlük izole model değerlendirmesinde ≤ 15 saniyedir. Bunlar yerel profillemeyle sınanacak hedeflerdir. Ağır analiz talep üzerine çalışır.

## Faz kabulü ve güvenli devretme

| Alan | Beklenen kanıt |
|---|---|
| İşlevsellik | Ana iş akışı, boş ve hata durumları |
| Tasarım tutarlılığı | Ortak bileşenler, açık ve koyu tema |
| Kullanıcı deneyimi | Temel görevin baştan sona tarayıcı doğrulaması |
| Veri doğruluğu | Kaynak, kapsam, yöntem, örnek sonuç ve yetersiz veri durumu |
| Güvenlik | İlgili izin, oturum, tenant ve veri modu kontrolleri |
| Performans | Ölçüm koşulları, hedef ve ölçülen değer |
| Erişilebilirlik | Klavye, odak, erişilebilir ad, kontrast ve mobil davranış |
| Kod kalitesi | Tip kontrolü, sade sınırlar ve ilgili diff incelemesi |
| Test kapsamı | Geçen, atlanan ve çalıştırılmayan kontroller |
| Ticari kullanılabilirlik | Hedef müşteri görevi, yetkili veri, operasyon ve açık engeller |

Kanıtlar [uygulama planına](IMPLEMENTATION_PLAN.md) ve [devir notuna](HANDOFF.md) yazılır. Açık kabul maddesi varken ilgili özellik tamamlandı sayılmaz. Kota düşükse son tutarlı değişiklik, çalıştırılan kontroller ve sıradaki doğrulama kaydedilir.
