# Küresel kıyaslama kaydı

**Araştırma tarihi: 11 Aralık 2026.** Yöntem ve SINIRLAR (önce okuyun): Bu oturumda yalnız **web arama özetleri** okundu (7 sorgu). Tam sayfa getirme aracı kullanılamadı; hiçbir ürün hesabı açılmadı, video izlenmedi, ücretli/engelli içerik aşılmadı. Satıcı pazarlama sayfaları ve üçüncü taraf özet/liste siteleri ikincil kanıttır. Bulgular **"gözlenen"** (arama özetinde yazan) ile **"çıkarım"** diye ayrılmıştır. Daha önce okunan Spate/BeautyData AI/KosIndex/Merytics bulguları [COMPETITIVE_ANALYSIS.md](COMPETITIVE_ANALYSIS.md)'dedir ve tekrarlanmadı.

## Gruplama (hepsi doğrudan rakip değildir)
| Grup | Platformlar | DermaAI ile ilişki |
|---|---|---|
| Kozmetik istihbaratı | Spate, BeautyData AI, KosIndex, Merytics (erişilemedi), Mintel GNPD, BEAUTYSTREAMS, WGSN | Talep/trend/içerik; **kurumsal, lisanslı veri**; DermaAI çekirdeği değil, tamamlayıcı |
| Satıcı finansal analitik | Sellerboard, Triple Whale | **En yakın ürün sınıfı** (kâr + reklam + karar) |
| Ürün/pazar araştırma | Helium 10, Jungle Scout, Particl | Fırsat motoru; Amazon odaklı, veri hakkı sağlayıcıda |
| Fiyat izleme | Keepa, Price2Spy | Rakip radarı ve eşleştirme referansı |
| Tasarım referansı | Linear, Stripe, Shopify Analytics, Vercel, Notion, Attio | Bu oturumda **araştırılmadı** (bkz. UI_UX_BENCHMARK.md) |
| Araştırılmadı (zaman/araç sınırı) | Mintel GNPD, BEAUTYSTREAMS, WGSN, Jungle Scout, DataHawk, Similarweb, Exploding Topics, Particl | Görev: TASK_QUEUE R1 |

## Kaynak kayıtları
Alanlar: gözlenen özellik → kullanıcı problemi → ticari fayda → kullanım kolaylığı → DermaAI karşılığı / eksik → maliyet · veri bağımlılığı · güvenilirlik.

| # | Platform · kaynak (tür; erişilen) | Gözlenen | Problem → fayda | DermaAI karşılığı / eksik | Maliyet · veri · güven |
|---|---|---|---|---|---|
| 1 | **Sellerboard** · G2/Capterra/Trustpilot arama özetleri (kullanıcı yorumu özeti) | SKU bazında tüm maliyet kalemleri (komisyon, reklam, COGS, kargo, iade, promosyon) tek panoda; yorumlar "net marjı SKU'ya kadar görüyoruz" diyor; şikâyet az: yükleme hızı, stok bakiyesi hesabı, yeni kullanıcıya rapor çokluğu; bir mağaza yorumu "Seller Central ile uyuşmuyor" diyor | "Gerçek kâr nedir?" → karar güveni | Var: SKU katkı kârı, reklam, iade, başabaş; **Eksik:** gelir-gider **dökümü** ekranı ve "kârlılık değişim bileşenleri"; hakediş mutabakatı gerçek veride doğrulanmadı | Orta · sipariş+maliyet+API · orta (ikincil) |
| 2 | **Triple Whale** · G2/Trustpilot/Shopify yorum özetleri | Tek pano; en sık şikâyet **atribüsyon doğruluğu**, destek, fiyat; bir G2 yorumu iadeler yansımadığı için satış/ROAS'ın şişkin görünmesini anlatıyor | Reklam kararına güven → bütçe | DermaAI iadeyi düşer, ROAS'ı tek başına başarı saymaz, kalibrasyon yoksa "Varsayım" der (**güçlü yön**); sipariş bazlı atribüsyon yok (B16) | Yüksek (atribüsyon) · pikseller/API · orta |
| 3 | **Helium 10** · resmî blog/KB arama başlıkları | Black Box filtreli ürün arama; tahmini aylık gelir, fiyat, yorum sayısı, liste kalitesi; "Opportunity Score" (0–100, ağırlıklı) — **formülü yayımlı değil** | Ne satmalıyım? → keşif | DermaAI fırsat skoru açıklanabilir ve katalog gözlemine dayalı; **gerçek rakip satış adedi yok** (etiketli tahmin) | Yüksek · pazar verisi lisansı · düşük-orta |
| 4 | **Spate** · resmî sayfalar/üçüncü taraf (özet) | Google arama, TikTok, Instagram, Reddit sinyalleri; izleme listeleri, güven skoru (hesabı açıklanmıyor), AI asistan, rapor oluşturucu; rakamlar şirket beyanı | Trend erken yakalama | Trend altyapısı **yok** (lisans/izin gerektirir); güven skoru açıklaması DermaAI'nin fark yaratabileceği alan | Çok yüksek · lisanslı sosyal/arama verisi · şirket beyanı |
| 5 | **Keepa / Price2Spy** · arama özetleri | Fiyat geçmişi grafikleri, hedef fiyat/stok uyarısı; Price2Spy **eşleştirme servisi**, varyant takibi, stok dışı dönem gösterimi, kanıt görüntüsü | Rakip fiyat hareketi → fiyat kararı | Var: gözlem, onaylı eşleşme, 7 gün tazelik, ml/g birim fiyat; **Eksik:** tarihsel fiyat grafiği ekranı, değişim bildirimi (altyapı kısmen var) | Orta · sağlayıcı verisi (kapalı) · orta |
| 6 | **Trendyol satıcı topluluğu/blogları** · Paraşüt, Faturaport, Ticimax, Birfatura, İkas, Ideasoft, ecomcalctools, Şikayetvar | Kâr formülü: fiyat − maliyet − komisyon − hizmet bedeli − kargo (desi) − net KDV; başabaş formülleri; komisyon tabanı çoğunlukla KDV hariç + komisyona ayrıca KDV; kullanıcı yorumları: hakediş beklenenden az, iade/iptal, çift kargo ücreti (**doğrulanmamış bireysel şikâyetler**) | Gerçek kâr + hakediş güveni | Hesap makinesi var; **mutabakat var ama gerçek veriyle doğrulanmadı**; "hizmet bedeli" kalemi modelde yok | Düşük · kullanıcı girdisi · düşük (ticari bloglar) |

## Çıkarımlar (kanıt düzeyiyle)
1. Satıcı finans araçlarında güven, **veri doğruluğuna ve mutabakata** bağlı (Sellerboard "uyuşmuyor", Triple Whale "iade yansımıyor"). DermaAI'nin açık etiket ve eksik-veri dürüstlüğü doğru yönde; **kanıt yalnız sentetik**.
2. Ürün araştırma araçlarının skoru **kapalı kutu**; açıklanabilir skor bir fark olabilir (iddia değil, fırsat).
3. Rakip fiyat izlemede asıl değer **eşleştirme kalitesi** (Price2Spy "matching service"); DermaAI'de onaylı eşleşme ve güven sınıfı mevcut.
4. Trend istihbaratı lisanslı büyük veri ister; DermaAI bunu yapay üretmemeli (direktifle uyumlu).

## Birincil kaynak okuması (11 Aralık 2026, ikinci tur) — HTTP ile okunan sayfalar
Okuma yöntemi: alt ajan ile genel erişime açık sayfalar (sayfa metni güvenilmez veri sayıldı, talimat izlenmedi). Videolar yine İZLENMEDİ.

| Kaynak | Durum | Doğrulanan (sayfadan) | DermaAI'ye etkisi |
|---|---|---|---|
| Sellerboard `help/tiles-view` | Okundu | Dönem ön ayarları, "önceki dönemle karşılaştır", ürün/SKU/etiket filtresi, kutuya "More" ile tam maliyet kırılımı, P&L görünümü (ay/hafta/gün), Trends (ürün satırı) | Dönem karşılaştırması + kalem kırılımı **uygulandı** (`kar_dokumu`, "Fiyat ve kâr" sayfası); P&L zaman sütunları ve etiket filtresi yok → R3b |
| Sellerboard `2-1-4-indirect-expenses` | Okundu | Dolaylı gider: başlık, tutar, sıklık (tek sefer/haftalık/aylık), kategori, **elle** ürün/pazar yeri ataması, günlük amortisman, CSV/Excel içe aktarım; Brüt kâr = satış − COGS − iade − reklam − komisyon − kargo (− KDV); Net kâr = brüt − giderler | Bizde de doğrudan katkı ile genel gider ayrı; **otomatik dağıtım** (ciro/adet/eşit) ek olarak var, sayfada otomatik dağıtım anlatılmıyor. Eksik: kalıcı gider kaydı, sıklık, amortisman → R3b |
| Sellerboard `general-settings` | Okundu | Hesaplama mantığı seçenekleri (KDV geri alınabilir mi, bekleyen iadeler satılamaz mı, net satışla marj, ertelenmiş iade vb.), hesap başına ayar | Bizde komisyon tabanı seçilebilir; bekleyen iade/net satış marj seçenekleri ayar olarak yok → R3b |
| Helium 10 KB (3 sayfa) | **403 — okunamadı** | — | Hiçbir Helium 10 ayrıntısı doğrulanmadı; önceki arama özeti geçerli kalır (ikincil). BLOCKERS B-R4 |
| Spate `teams/sales`, `industries/beauty-personal-care` | Okundu | Kaynaklar Google, TikTok, Instagram, Reddit; TikTok/Instagram haftalık, arama aylık yenileme; içerik düzeyinde takip; 6–12 ay tahmin; **"satış verisinin yerini almaz"** | Trend modülü yalnız lisanslı kaynakla; kendi satış verisi ayrı tutulur (mevcut tasarımla uyumlu) |
| Spate raporları (2) | Kısmen (form arkasında) | Whitespace = hızlı büyüyen + düşük/orta marka rekabeti; her sinyal rekabet için puanlanır; Google ve TikTok **ayrı** raporlanır; formül/ölçek açıklanmıyor | Platform metrikleri aynı ölçekte toplanmaz (direktifle uyumlu); yöntem doğrulanamadı |
