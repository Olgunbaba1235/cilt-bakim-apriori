# Özellik boşluk matrisi (11 Aralık 2026)

Durum: **V** var ve doğrulandı (sentetik/izole test) · **E** var ama eksik · **G** geliştirilmeli · **D** dış veri/yetki gerekir · **X** düşük değer, ertelendi · **?** doğrulanamadı. "V" gerçek müşteri verisiyle doğrulandı anlamına GELMEZ. Kaynak: [GLOBAL_BENCHMARK.md](GLOBAL_BENCHMARK.md) (ikincil, arama özetleri).

| Alan | Referans | DermaAI | Durum | Ticari değer | Görev |
|---|---|---|---|---|---|
| SKU katkı kârı, iade/reklam dahil | Sellerboard | `sku_actions`, `profit` | V | Yüksek | — |
| Gelir-gider dökümü, dönem karşılaştırması, kâr köprüsü, genel gider dağıtımı | Sellerboard (birincil sayfalar okundu) | `sku_actions.kar_dokumu`, `/satis/kar-dokumu`, React `ProfitBreakdown` | V (sentetik, elle hesap testli) | Yüksek | R3 ✔ |
| Kalıcı dolaylı gider kaydı (sıklık, amortisman, ürüne atama), P&L zaman sütunları | Sellerboard | Yok (gider tek seferlik girilir) | G | Orta | R3b |
| Hizmet bedeli / desi kargo kalemi | TR blogları | `diger` alanı; ayrı kalem yok | G | Orta | R2 |
| Hakediş mutabakatı | Şikâyet kalıbı | `reconciliation` | E (gerçek veri yok) | Yüksek | 8k |
| Komisyon KDV tabanı | TR blogları çelişkili | Seçilebilir, varsayım yazılı | ? | Yüksek | 8h |
| Reklam: iadeli ROAS, zararlı yüksek-ROAS | Triple Whale | `ad_budget`, `ad_calibration` | V (sentetik) | Yüksek | — |
| Sipariş bazlı reklam atribüsyonu | Triple Whale | Yok | D | Orta | B16 |
| Açıklanabilir fırsat skoru | Helium 10 | `scoring` + gerekçe | V | Orta | — |
| Gerçek rakip satış adedi | Helium 10 | Yok (etiketli tahmin) | D | Yüksek | B2 |
| Trend (arama/sosyal) | Spate | Yok; uydurulmaz | D | Yüksek | B2 |
| Rakip fiyat gözlemi + onaylı eşleşme | Price2Spy | Var | V | Yüksek | — |
| Fiyat geçmişi grafiği, değişim bildirimi | Keepa | Veri var, grafik yok | E | Orta | R4 |
| "Bugün ne yapmalı" durum/not/öncelik/önce-sonra gözlemi | Hedef ürün | `aksiyon_yonetimi` (0013) | V (izole PG + tarayıcı; gerçek veri yok) | Yüksek | R5 ✔ |
| AI karar motoru: sabit iş soruları | Hedef ürün | `advisor.karar_sorulari` | V (sentetik) | Orta | R6 ✔ |
| Ürün karşılaştırma (birim/kategori denetimli) | Helium 10/Price2Spy | `pricing.urun_karsilastir` | V (demo veri) | Orta | R9 ✔ |
| CSV/Excel aktarım, önizleme, hata raporu | Pilot ihtiyacı | `seller_import` | V | Yüksek | — |
| Kişisel veri/tenant güvenliği | Kurumsal | RLS, RBAC, denetim | V (izole PG) | Kritik | — |
| Tam kapsamlı INCI/ürün bakımı zekâsı | Kozmetik | Kısmen (kategori/INCI sinyalleri) | E | Orta | R7 |
