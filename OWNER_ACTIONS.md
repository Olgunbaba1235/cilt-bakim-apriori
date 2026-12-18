# DermaAI — Ürün Sahibi Eylem Listesi (OWNER_ACTIONS)

Bu dosya **yalnızca ürün sahibinin** (harici yetki, sunucu, hukuk, ödeme ve ticari karar gerektiren) gerçekleştirebileceği adımları listeler. Teknik hazırlık ve yerel doğrulamalar tamamlanmıştır (`FINAL_RELEASE_REPORT.md`).

---

## Öncelik 1 — Ortak VPS Kurulumu (Üretim Ortamı)
1. **Sunucu ve DNS hazırlığı:**
   - Ortak Ubuntu 24.04 VPS (TeklifFlow ile birlikte en az 8 GB RAM önerilir) üzerinde alt alan adının (ör. `dermaai.<alanadiniz>`) **A kaydını** sunucu IP'sine yönlendirin.
   - Güvenlik duvarını açın (yalnız SSH + 80/443): `ufw allow OpenSSH && ufw allow 80,443/tcp && ufw enable`.
   - 80/443 portlarını kullanan başka bir ters vekil varsa önce ortak `/opt/edge` Caddy yapısına taşıyın (`docs/VPS_KURULUM.md`).
2. **Sürüm paketini sunucuya aktarıp kurun:**
   - Yerelde üretilen `dist/dermaai-<surum>.tar.gz` ve `.sha256` dosyalarını sunucuya kopyalayın (`scp`).
   - İlk kurulum: `sudo bash dermaai-<surum>/deploy/vps/kur.sh "$PWD/dermaai-<surum>.tar.gz" --alan dermaai.<alanadiniz> --docker-kur`.
   - Gerçek alan adında HTTPS sertifikasını (Let's Encrypt) ve `/api/hazir` yanıtını doğrulayın.
3. **Sırlar ve sunucu dışı yedekleme:**
   - Kurulumda üretilen `/opt/dermaai/shared/dermaai.env` dosyasının şifreli bir kopyasını sunucu dışında güvenli saklayın (`FERNET_KEY` kaybolursa kayıtlı satıcı API anahtarları çözülemez).
   - `/opt/dermaai/yedek/` klasörü için sunucu dışı otomatik yedek kopyalama (ör. S3/object storage veya harici yedek sunucusu) yapılandırın.
4. **İlk platform yöneticisi ve Open Beauty Facts aktarımı (isteğe bağlı):**
   - İlk hesabı oluşturun: `docker compose -p dermaai exec api python -m dermaai.cli create-account --organizasyon "<ad>" --eposta "<eposta>"`.
   - İstenirse `PLATFORM_ADMIN_USER_IDS` ve `PLATFORM_ADMIN_EMAILS` alanlarını `/opt/dermaai/shared/dermaai.env` içinde tanımlayın.
   - İçerik kütüphanesi için resmi Open Beauty Facts dışa aktarımını `docs/VPS_KURULUM.md` komutlarıyla aktarın.

## Öncelik 2 — Hukuki Belgeler ve Pilot Müşteri
5. **Hukuki inceleme (B11, B-V3-5):**
   - KVKK aydınlatma metni, pilot müşteri sözleşmesi, üçüncü taraf veri saklama politikası ve Open Beauty Facts ODbL 1.0 uyum/atıf metni için hukuk görüşü alın.
6. **İlk pilot müşteri yetkilendirmesi (B12, B3):**
   - Pilot müşteriden yazılı veri işleme yetkisi alın.
   - Satıcı hesabı olmadan pazar/içerik incelemesi yapılabilir; satış/kâr/hakediş doğrulaması için pilot müşteriden CSV/Excel şablonlarıyla veya resmi Trendyol Satıcı API anahtarıyla sipariş, maliyet, stok, reklam ve **hakediş** verisi alın (komisyon KDV tabanı bu hakedişle kesinleşir — `B-R3`).

## Öncelik 3 — Harici Veri Kullanım İzinleri (Canlı Pazar Verisi)
7. **Trendyol yazılı izni ve koşulları (B-V3-1, B-MI, B-CX1):**
   - Trendyol kamusal web taraması için yazılı izin ve kullanım koşulları teyidi alınmadan `TRENDYOL_PUBLIC_COLLECTION_ENABLED`, `DERMAAI_SCRAPE_LIVE` ve bağımsız motor canlı modu **açılmamalıdır**.
   - İzin alındığında ilgili `DERMAAI_KAYNAK_TRENDYOL_WEB_SURUM` ve `DERMAAI_KAYNAK_TRENDYOL_WEB_ALANLAR` beyanları operatör tarafından girilir.
8. **İsteğe bağlı yardımcı / üçüncü taraf kaynaklar (B1, B2, B-V3-2, B-V3-3):**
   - **MaviAPI / Roketfy:** Yalnız yazılı ticari kullanım + saklama hakkı teyidi gelirse etkinleştirin ve önce `provider_probe` ile şemayı doğrulayın.
   - **CosIng / AB Safety Gate:** Resmi lisans/yeniden kullanım teyidi alınmadan kapalı kalır.
   - **Türkiye barkod (`869`) INCI kapsamı:** Open Beauty Facts'te `869` barkodlu yalnız 414 ürün vardır; daha geniş Türkiye kapsamı için üretici/distribütör veri lisansı gerekir.
   - **Ürün görselleri (`gorsel_url`, B-V1):** Gösterim/depolama kullanım hakkı kararını verin.

## Öncelik 4 — Ticari Lansman ve Operasyonel Tamamlama
9. **Git push ve CI doğrulaması (B8):**
   - Yerel checkpoint commit'lerini inceledikten sonra uygun gördüğünüzde uzak repoya (`git push`) gönderin ve GitHub Actions akışını bir kez tetikleyin.
10. **Üretim sertleştirme ve abonelik (B7, B9, B10, B14):**
    - Harici değiştirilemez denetim günlüğü deposu (B7) seçin.
    - Manuel ekran okuyucu denetimi (NVDA/VoiceOver, B9) yaptırın.
    - Ticari tahsilat için canlı ödeme sağlayıcısı sözleşmesi (B10) yapın (pilot ücretsizse ertelenebilir).
    - Eski yerel ana veritabanı (`cilt-bakim-apriori_pgdata`) kullanılacaksa migration `0010–0016` onayı verin (yeni VPS kurulumu doğrudan `0016` ile başlar).
    - Karantinadaki `data/legacy/` dosyalarının Git geçmişinden tamamen silinip silinmeyeceğine karar verin (üretim imajlarından ve sürüm paketinden çıkarılmıştır — `B-V3-4`).
