# DermaAI ürün denetimi

**11 Aralık 2026 · `dermaai-production` · commit yok (çalışma ağacı).** İki bakış: kıdemli mühendis ve ücret ödeyecek kozmetik marka yöneticisi. Puanlar yalnız **bu depoda koşulan test ve kodla** gösterilebilen kanıta dayanır. Hiçbir alana 10/10 verilmedi: gerçek müşteri verisiyle tek bir doğrulama yapılmadı (BLOCKERS B3), bu yüzden "ticari doğruluk" hiçbir alanda kanıtlanmış sayılamaz. Puan = yazılım kanıtı (10 üzerinden); "gerçek veri" sütunu ayrıdır.

## Doğrulama kanıtı (bu oturum, izole ortamlarda)
| Kontrol | Sonuç |
|---|---|
| Tam pytest | **270 geçti, 4 atlandı** (atlananlar: PostgreSQL/Redis ortam testleri; PG testleri aşağıda ayrıca koşuldu) |
| `check_native_postgres` | Geçti (tekrar, CSV içe aktarma yazma yolu RLS kontrolü eklendi): şema 0012, `seller_costs`/`seller_ad_spend`/`market_api_matches` RLS izolasyonu, 100 bin ürün p95 ≈ 1 ms, soğuk geri yükleme |
| `qa_demo_env security-final` | Geçti (geçici PostgreSQL kümesi, kısıtlı API rolü, `test_security_postgres_final.py`) |
| `check-quality-demo.mjs` | Geçti: yeni bağımsız QA kümesi + TLS Vite, 390 px açık 18 rota, 1440 px koyu 18 rota, 768 px 4 rota (axe, yatay taşma) |
| `check-sales-tools.mjs` | Geçti: 3 satış sayfası × 1440/390 px, işlevler, axe, yeni bağlantı formu, ilk-açılış yönlendirmesi |
| React/TypeScript derleme | Geçti |
| **Uçtan uca müşteri senaryosu** `check-e2e-customer.mjs` | Geçti (izole SQLite): kayıt → onboarding → CSV ile sipariş/maliyet/reklam (API bağlantısı yok) → aksiyon/kâr/kalibre reklam → rakip (boş durum) → AI danışmanı → hakediş mutabakatı → haftalık rapor indirme (4 sayfalı XLSX); dış istek yok; 1440 ve 390 px axe temiz. Plan yükseltme ödeme sağlayıcısı olmadığından arka plan yardımcısıyla (`billing.odeme_onayla`) yapıldı |
| Mock/sentetik vs gerçek | **Tüm testler sentetik veya sahte istemcilidir. Gerçek Trendyol/Roketfy/MaviAPI isteği hiç atılmadı.** |

## Alan değerlendirmesi
| Alan | Puan | Güçlü | Eksik / risk | Kanıt | Öneri |
|---|---|---|---|---|---|
| Mimari | 7 | Saf analitik modüller (`analytics/`), sağlayıcı adaptörleri, tenant+RLS, rol ayrımı | `api/main.py` hâlâ ~1100 satır; Streamlit ve React yan yana | `test_guvenlik_izolasyon`, PG kontrolleri | Kalan rotaları router'a taşı; kullanıcı onayıyla Streamlit'i kaldır |
| Backend | 7 | Plan yetkisi (402), girdi doğrulama, idempotent maliyet/harcama girişi, 12 migration | Canlı yük/ağ hatası altında satıcı API davranışı gerçek hesapla görülmedi | API testleri, zincir testi | Pilotta gerçek senkron günlüğü izle |
| Frontend | 7 | Sade menü, "Önce bu üçü", boş durumda sonraki adım, kopuk düğme taraması | Manuel ekran okuyucu denetimi yok (B9); büyük tablolar mobilde kaydırmalı | axe + 3 görünüm tarayıcı testleri | NVDA/VoiceOver turu |
| Veri mühendisliği | 6 | Kaynak izi, SHA-256, karantina, artımlı senkron; **CSV/Excel aktarımı** (şablon, sütun eşleştirme, önizleme, hatalı satır raporu, tekrar engeli); **mutabakat altyapısı** (sentetik doğrulandı) | Gerçek veride hiç koşmadı; Trendyol finans API'si alınmıyor; hakediş şeması bilinmiyor | Toplama testleri (sahte istemci) | Pilotta finans API ile komisyon mutabakatı |
| Satış analitiği | 7 | Net gelir (KDV hariç, iade/iptal hariç), haftalık seri, talep tahmini (aralıklı) | Ürün adı/barkod eşlemesi satıcı verisine bağlı | `test_sku_actions`, `test_demand` | Pilotta veriyle karşılaştır |
| Kârlılık | 7 | Maliyet yoksa hesap yok (sıfır sayılmaz), komisyon+kargo+KDV+reklam, indirim başabaş | Maliyetler elle; yanlış girilen maliyet yanlış sonuç verir | `test_sales_engine`, `test_sku_actions`, zincir testi (el hesabıyla) | Maliyet içe aktarımı için Excel şablonu |
| AI / ML | 6 | Birliktelik, segment, anomali; **danışman artık aksiyon motorunun çıktısını okur** (sayıyı kendisi üretmez; eksik veriyi söyler); özel veri dış modele gitmez; LLM kapalı/kotalı | Tahminler gerçek veride sınanmadı | `test_ml_analytics`, kota testleri | Danışmanı yalnız kanıtlı aksiyonlarla besle (pilot sonrası) |
| Rakip istihbaratı | 4 | Altyapı: gözlem tablosu, kredi defteri, onaylı eşleme, 7 gün tazelik | **Canlı veri yok**, sağlayıcılar kapalı (B1/B2) | `test_market_*` (sahte sağlayıcı) | Önce hak teyidi; yoksa ürünün çekirdeği bu değildir |
| Reklam optimizasyonu | 6 | Varsayım ve kalibre ayrımı açık, GA, zaman sıralı doğrulama, risk işareti | Korelasyon≠nedensellik; ≥10 hafta değişken harcama ister; sipariş bazlı eşleme yok (B16) | `test_ad_budget`, `test_ad_calibration` (yanlış kalibrasyon ≈ 1/200) | Pilotta tahmin↔gerçekleşen izleme |
| Kozmetik içerik | 4 | INCI risk/uyumluluk iskeleti, uydurmama kuralı | Lisanslı INCI verisi yok (B4) | `test_cosmetic_intel` | Veri lisansı gelmeden genişletme |
| Kullanım kolaylığı | 7 | Satıcı odaklı ilk ekran, tek "Bugün ne yapmalı", Excel/CSV yapıştırma | Maliyet girişi emek ister | Tarayıcı testleri | Pilot kullanılabilirlik gözlemi |
| Güvenlik | 8 | RLS, kısıtlı roller, şifreli anahtar, oturum gateway izin listesi, MFA, hız sınırı | Harici denetim deposu, üretim TLS, bağımsız pentest yok (B6/B7) | PG izolasyon, security-final | Pilot öncesi dış sızma testi |
| Performans | 7 | 3000 SKU / 150 bin sipariş analiz ≈ 6 s; 100 bin ürün sorgu p95 ≈ 1 ms | Gerçek yük/eşzamanlılık denenmedi | Benchmark, `check_native_postgres` | Pilot sonrası profil |
| Ticari değer | 5 | Rakiplerde açıkça anlatılmayan "kendi veri + maliyetle kâr aksiyonu" | **Kanıtlanmış müşteri sonucu yok**; hiçbir satış artışı vaadi verilemez | — | Pilot ölçümü (PILOT_CUSTOMER_PLAN.md) |
| Üretim hazırlığı | 4 | Docker/Compose, yedek-geri yükleme tatbikatı, rol ayrımı | Alan adı/TLS, ödeme, yasal belgeler, GitHub Actions, ana DB göçü açık | FINAL_ACCEPTANCE_REPORT | BLOCKERS.md sırası |

## Bu denetimde bulunup düzeltilen hatalar
0. (Kapanış turu) Danışmana eksik-veri içgörüsü eklenince mevcut test `veri_yok` anlamının bozulduğunu yakaladı → eksik-veri uyarısı içgörü sayılmaz; LLM yalnız gerçek pazar içgörüsü varken çağrılır.
0b. Aksiyon içgörüleri eklenince özel satış verisinin dış modele gitme kapısı kontrolü `tur != satis` idi → yalnız `ilgi/skor/pazar` içgörüleri varsa çağrılır.
1. Haftalık rapor yalnız katalog taramasıyla üretiliyordu: yalnız satıcı hesabı bağlayan marka rapor alamıyordu → `builder.satici_raporu` (testli).
2. React'ta satıcı hesabı bağlama ekranı yoktu (yalnız API/Streamlit) → Hesap → Veri bağlantıları.
3. Maliyeti eksik ürünler için forma geçiş yoktu → tek düğme; boş bırakılan barkod satırı artık atlanır, bozuk satır hâlâ hata verir.
4. Satıcı planlı kullanıcı ilk açılışta pazar özetine düşüyordu → oturum başında "Bugün ne yapmalı".

## Bilinen açık noktalar (düzeltilmedi, gerekçeli)
- **Komisyon tabanı tutarsızlığı:** kâr modeli (`profit.birim_ekonomi`) komisyonu KDV **hariç** cirodan, mutabakat varsayılanı KDV **dahil** tutardan hesaplar (seçilebilir). Trendyol'un gerçek tabanı doğrulanmadı; pilotta gerçek hakedişle belirlenip tek kurala indirilmeli. Yanlış taban kârı yaklaşık KDV oranı kadar yanlış gösterir.
- AI danışmanı yalnız kural tabanlı sunulur (dış LLM özel veriye kapalı).
- Komisyon oranı elle girilir; mutabakat yalnız yüklenen hakediş dosyasıyla çalışır, Trendyol finans API'si ile yapılmadı.
