# DermaAI 3.0 satış istihbaratı yol haritası

İlke: *Maximum Intelligence, Minimum Complexity.* Kullanıcıya önce ticari sonuç ve yapılacak iş gösterilir, yöntem ayrıntısı isteğe bağlı açılır.
Veri kuralı: yalnız yetkili, izinli veya kullanıcının girdiği veri. Demo ve gerçek veri ayrı kalır. Ücretli servis ve yetkisiz toplama yok.

Referans platformlar (Spate, BeautyData AI, Merytics, KosIndex) için bu oturumda **web araştırması yapılmadı**; aşağıdaki kapsam kullanıcı brifine dayanır. Rakip karşılaştırma notları araştırma yapıldığında buraya kaynakla eklenmelidir.

| Hedef | Durum | Not |
|---|---|---|
| Satış ve kârlılık motoru | **Uygulandı** | `profit.py` (birim ekonomi, başabaş/taban/hedef fiyat) + `sku_actions.py` (SKU net satış, katkı marjı, zarar, kâr düşüşü, iade, stok kapsama/devir, çapraz satış, öncelikli aksiyon). Maliyet tablosu `seller_costs` (migration `0010`, RLS), `POST/GET /satis/maliyet`, `GET /satis/aksiyon`, React `/aksiyonlar`. Gerçek sipariş veya maliyet yoksa sonuç üretilmez. Kampanya indirimi bilgi amaçlıdır, kâra ikinci kez düşülmez; reklam gideri SKU bazında girilemez (varsayılan oran). |
| Akıllı fiyatlandırma | **Uygulandı** | Rakip medyan/çeyrek konumlu öneri, duyarlılık, SKU düzeltme önerisi. Otomatik fiyat güncelleme yok. |
| Yorum ve şikâyet analizi | **Uygulandı** | `reviews.py`, `POST /analiz/yorum-sikayet`. Sözlük tabanlı; yorum kaynağı bağlantısı (resmi API/dosya) yok, yorumlar elle yapıştırılır. |
| Karşılanmamış ihtiyaç / ürün fırsatı | **Uygulandı (ilk dilim)** | `ihtiyac_firsatlari`; ≥30 yorum ve eşik koşulu. |
| Ürün lansman asistanı | **Uygulandı** | `launch.py`, `POST /analiz/lansman`, React `/fiyat-kar` içinde. Şeffaf skor, eksik kanıt skora katılmaz. |
| Formülasyon istihbaratı | **Uygulandı (veri koşullu)** | `formulation.py`: benzer formül, kategori profili, planlanan formül farkı. Yalnız lisanslı beyanlı INCI; yoksa "yetersiz". Mevcut demo/gerçek veride beyanlı INCI yok, bu yüzden pratikte boş döner. |
| Otonom rakip radarı | **Uygulandı (gözlem tabanlı)** | `radar.py`, `GET /analiz/radar`: fiyat, yeni/kalkan ürün, kampanya, marka konumlandırma, önem puanı, takip listesi markaları öne çıkar. Veri, eldeki taramalardan gelir; "otonom" toplama yok (kamu toplama kapalı), bildirim e-postası yok (uygulama içi liste). |
| AI ticari karar danışmanı | Kısmen | "Bugün ne yapmalı" kural tabanlı aksiyonları birleştirir; LLM özeti mevcut danışmanda ayrı. |
| Talep ve stok analitiği | Kısmen | Stok kapsama günü, devir, yavaş/kritik stok var. Talep tahmini yok (yeterli satış geçmişi gerekir). |
| Otomatik yönetici raporu | Var (haftalık) | Aksiyon özetini rapora eklemek açık. |
| Gerçek veri sağlayıcıları | **Kalıcı altyapı hazır, bağlantı YOK** | Migration `0011`: `market_api_targets`, `market_api_observations`, `market_api_credit_ledger` (platform düzeyi; API yalnız okur, worker yazar). `services/market_store.py`: kalıcı kredi defteri (istekten önce yazılır, yeniden başlatmada sıfırlanmaz), günlük/aylık sert sınır, dinamik yenileme, artımlı yazım (değişmeyen veri yazılmaz/çekilmez), üstel geri çekilme + 5 hatada pasifleştirme, şüpheli fiyat işareti, kalite ölçümü. `providers/matching.py`: barkod/SKU ve kategori eşleştirme (güven puanlı). CLI: `market-target`, `market-sync`, `market-quality`. Roketfy yanıt şeması yayımlanmamış (bkz. COMPETITIVE_ANALYSIS.md §4), hak koşulları doğrulanamadı: `hazir=False`, canlı çağrı yapılmaz. MaviAPI: şema ve koşul doğrulanamadı, yalnız iskelet. |
| MaviAPI / Roketfy / Trendyol resmi API | Araştırıldı | [COMPETITIVE_ANALYSIS.md](COMPETITIVE_ANALYSIS.md). Resmi Trendyol API kendi verinizi verir, rakip verisi vermez. |

"Bugün ne yapmalı" artık merkezi ekran: menüde ilk sırada, açılınca otomatik hesaplanır; aksiyonlar Satış fırsatları / Kârlılık riskleri / Stok / Eksik veri olarak gruplanır, her birinde gerekçe, kaynak, veri tarihi, belirsizlik ve "gerçek satış / tahmin / varsayımsal" etiketi vardır. Rakip hareketleri aynı sayfadadır.

Sonraki dilimler: sağlayıcı gözlemlerini radar ve fiyat önerisine bağlama (SKU eşleştirme onay akışı), yorum kaynağı bağlantısı, haftalık rapora aksiyon özeti, SKU bazında reklam gideri, kampanya kârlılığı (kampanya başına ek maliyet verisi gerekir).

## 4. oturum güncellemesi (10 Aralık 2026)

- **Uygulandı**: SKU reklam/kampanya harcaması (migration `0012`, `POST /satis/harcama`), ROAS, başabaş ROAS, reklam sonrası katkı, `verimsiz_reklam` ve `zarar_kampanya` aksiyonları; harcaması girilmeyen SKU'da reklam sıfır sayılmaz, varsayım olarak işaretlenir.
- **Uygulandı**: pazar gözlemlerini radar ve fiyat önerisine bağlayan `market_context.py` (hak kapısı, onaylı eşleşme, tazelik, şüpheli gözlem koruması), `fiyat_firsati` / `fiyat_riski` / `eslesme_onayla` aksiyonları, eşleşme onay ekranı.
- **Uygulandı**: "Önce bu üçü" özeti; satış uçları `api/satis_router.py`'ye taşındı (`main.py` 1277 → 1125 satır).
- **Doğrulandı**: pytest 232 geçti, PostgreSQL 0012 tenant izolasyonu, tarayıcı testi 1440/390 px + axe.
- **Açık**: eşleşme güveninde ml/g ve kategori, gerçek sağlayıcı verisiyle uçtan uca deneme (anahtar ve hak teyidi gerekir), talep tahmini, haftalık rapora aksiyon özeti, Faz 7.5 üretim maddeleri.

