# Kaynak izin denetimi ve çok platformlu toplama (11 Aralık 2026)

Canlı toplama **kapalıdır**. Her kaynak için `DERMAAI_SCRAPE_LIVE`, `DERMAAI_SCRAPE_<KOD>_ETKIN` ve yazılı izin referansı (`DERMAAI_SCRAPE_<KOD>_IZIN_REFERANSI`) birlikte gerekir; ayrıca her istekte robots.txt okunur ve URL denetlenir (`dermaai/scraping/izin.py`, `motor.py`).

| Kaynak | robots.txt (bu oturumda tek GET ile okundu) | Kullanım koşulları | Sonuç |
|---|---|---|---|
| Trendyol | HTTP 200; kategori sayfaları izinli, `sst`/`q`/`pr` vb. sorgu parametreleri yasak | Yazılı toplama izni yok (BLOCKERS B-MI) | Kapalı |
| Amazon TR | HTTP 200; `Scrapy` ajanı tümden yasak, `/gp/offer-listing` kapalı | Yazılı izin yok; metin makineyle doğrulanamadı | Kapalı |
| Hepsiburada | HTTP 403 "Güvenlik" bot doğrulama sayfası; kurallar okunamadı, aşılmadı | Yazılı izin yok | Kapalı (fail-closed) |

Kararlar: Scrapy/BeautifulSoup/Playwright/RapidFuzz eklenmedi (sanal ortamda yok; stdlib + `requests`/httpx yeterli; Amazon `Scrapy` ajanını yasaklıyor). CAPTCHA/403/bot sayfası görülürse kaynak kalıcı durdurulur, yeniden denenmez, aşılmaz.

## Doğrulama durumu
Adaptörler **sentetik** HTML örnekleriyle (`tests/fixtures/scraping/`, gerçek sayfa kaydı DEĞİL) sınandı. Trendyol liste biçimi önceki oturumlarda gerçek veriyle doğrulanmış PROPS yapısıdır; Amazon/Hepsiburada/Trendyol ürün sayfası DOM seçicileri gerçek sayfayla doğrulanmadı. Sayfa yapısı değişirse `SayfaYapisiHatasi` fırlar veya kalite skoru düşer; sessiz boş kayıt yazılmaz.

## Eski Streamlit ↔ DermaAI karşılaştırması
Streamlit görünümleri (`dermaai/ui/views`: pazar, takip, satış, danışman, hesap) korunur, silinmedi. React'ta karşılıkları mevcut: genel özet, kategori, marka, ürün detayı/fiyat geçmişi, fiyat takibi/endeksi, danışman, haftalık rapor. Eksik/yeni: platform karşılaştırma ve teklif ekranı (API hazır: `/pazar/platformlar`, `/pazar/platform-karsilastirma`, `/pazar/teklifler`; React sayfası henüz YOK), müşteri yorum özeti ve içerik analizi çok platformlu veriye bağlanmadı.

> **13 Aralık 2026:** izinler artık `dermaai/governance/kaynaklar.json` kaydından uygulanır; yardımcı kaynak araştırması: [KAYNAK_ARASTIRMASI.md](KAYNAK_ARASTIRMASI.md).
