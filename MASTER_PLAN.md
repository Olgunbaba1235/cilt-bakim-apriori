> **Oturum 19 — Final Release Gate (18 Aralık 2026):** Tüm kalan teknik eksikler kapatıldı. Sertleştirilmiş Docker imajları (Trivy düzeltilebilir HIGH/CRITICAL = 0, karantina verisi yok), Ubuntu 24.04 VPS + ortak Caddy + yaşam döngüsü betikleri (`kur`/`guncelle`/`yedekle`/`geri-don`), Docker içi yönetişim ve `ENGINE_EXTERNAL_STOP`, PostgreSQL 16 + Redis 7.4 tam test paketi (482/482 + `check_native_postgres` + `check_redis_recovery`), motor 57/57, tüm tarayıcı testleri (`check-motor-catalog-journey` + `check-commercial-demo` dahil 11/11), pilot/demo başlatma betikleri ve güvenlik taramaları (`gitleaks`, `pip-audit`, `npm audit`, Trivy) tamamlandı. Kalan maddeler yalnız dış bağımlılık ve ürün sahibi eylemleridir (`FINAL_RELEASE_REPORT.md`, `OWNER_ACTIONS.md`, `BLOCKERS.md`).


> **Oturum 15d:** kardeş varyantlar, ratingCount'suz fırsat davranışı, alternatif hedonik regresyon (ilgi hedefi korunur) ve Streamlit CSV paritesi tamam. Kalan işlerin tümü gerçek veri / ana DB / ürün kararı gerektirir (BLOCKERS.md).


> **Oturum 15c:** motor varyantları analiz kataloğuna ayrı kimlikle bağlandı; ratingCount yokluğu yalnız ona bağlı analizi sınırlıyor (reviewCount asla eşlenmez); varyant bazlı alarm mevcut RLS'li modelle çalışıyor; pilot DB 0016. Kalan: gerçek izinli veri, ratingCount kaynağı.


> **Oturum 15b:** MP5 tamam — motor teklifleri ayrı "Teklifler" katmanında (ürün/varyant/satıcı, kategori, marka, fiyat değişimi), demo/gerçek ayrımı korunarak. ML/danışman bağlantısı (MP6) ve teklif düzeyi alarm açık.


> **Oturum 15 (12 Aralık 2026):** Codex'in bağımsız Trendyol motoru DermaAI'ye `motor_aktarim.py` köprüsüyle bağlandı (doğrulama, varyant/satıcı ayrımı, idempotans, izin kapısı, kontrol merkezi, migration 0016). Gerçek veri ve canlı tarama kapalı; sentetik doğrulama tamam. Ayrıntı: HANDOFF.md "Oturum 15".


# DermaAI Master Planı

Kozmetik ve kişisel bakım için satış ve kârlılık odaklı B2B SaaS. İlke: **Maximum Intelligence, Minimum Complexity, Maximum Commercial Value.**
Ürün/deneyim standardı [PRODUCT_VISION.md](PRODUCT_VISION.md), faz kapsamı [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md), canlı durum [HANDOFF.md](HANDOFF.md), kalan işler [TASK_QUEUE.md](TASK_QUEUE.md), dış bağımlılıklar [BLOCKERS.md](BLOCKERS.md), rakip araştırması [COMPETITIVE_ANALYSIS.md](COMPETITIVE_ANALYSIS.md).

## V3 stratejisi (13 Aralık 2026)

Ana pazar kaynağı Trendyol; bağımsız motor korunur. Her veri akışı kaynak kaydından geçer (belirsizse kapalı). Satıcı mağazası zorunlu değildir; hakkı olmayan analizler silinmez, veri gelene kadar kapalı/boş durumda kalır. Kanıt: `docs/CODEX_DENETIM_V3.md`, `docs/KAYNAK_ARASTIRMASI.md`.

## Değişmez kurallar
Gerçek satış, tahmin, demo ve pazar gözlemi ayrı etiketlenir. Eksik maliyet sıfır sayılmaz. Veri yoksa sonuç uydurulmaz. Tenant izolasyonu (RLS) ve plan yetkileri korunur. Yetkisiz veri toplama, ücretli servis, ana veritabanına migration, AjanFlow'a müdahale, push/merge/force-push ve onaysız üretim yayını yok.

## Hedef alanlar ve durum
Durum: ✅ uygulandı · 🟡 kısmen · ⬜ yok · 🔒 dış bağımlılık (bkz. BLOCKERS.md)

| # | Alan | Durum | Not / kanıt |
|---|---|---|---|
| 1 | Satış istihbaratı | ✅ | `sku_actions.py`, "Bugün ne yapmalı" (`/satis/aksiyon`), ilk üç aksiyon özeti |
| 2 | Kârlılık ve akıllı fiyatlandırma | ✅ | `profit.py`: birim ekonomi, başabaş/taban/hedef fiyat, duyarlılık; piyasa fiyat fırsatı/riski |
| 3 | Otonom rakip radarı | 🟡 | `radar.py` + `market_context.py`; katalog taramasıyla çalışır, üçüncü taraf kaynak kapalı 🔒 |
| 4 | Reklam ve kampanya analitiği | ✅ | SKU harcaması (0012), ROAS, başabaş ROAS, reklam sonrası katkı, zararlı kampanya; bütçe dağılımı: marjinal getiri, azalan getiri, stok sınırı, senaryolar, risk aralığı (`ad_budget.py`); portföy sınıfları. Sipariş bazlı eşleme yok 🔒 |
| 5 | Gerçek veri entegrasyonu | 🔒 | Resmi Trendyol satıcı API çalışır; MaviAPI/Roketfy altyapısı hazır, kapalı |
| 6 | Otomatik veri toplama, maliyet optimizasyonu | ✅ (altyapı) | Kredi defteri, tavanlar, dinamik sıklık, artımlı yazım, geri çekilme. Canlı toplama 🔒 |
| 7 | Kozmetik içerik/formülasyon istihbaratı | 🟡 | `formulation.py`; lisanslı INCI verisi yoksa "yetersiz" 🔒 |
| 8 | Yorum ve şikâyet analizi | 🟡 | `reviews.py` sözlük tabanlı; yorum kaynağı bağlantısı yok (elle yapıştırma) |
| 9 | Ürün fırsat motoru | 🟡 | `ihtiyac_firsatlari`; yorum kaynağına bağlı |
| 10 | Ürün lansman asistanı | ✅ | `launch.py`, `/analiz/lansman` |
| 11 | Stok ve talep tahmini | ✅ | `demand.py` haftalık eğilim tahmini, %80 aralık, tükenme günü aralığı; yetersiz veride üretilmez |
| 12 | AI ticari karar motoru | 🟡 | Kural tabanlı aksiyon motoru + LLM danışmanı ayrı |
| 13 | Günlük/haftalık yönetici raporları | ✅ | Haftalık XLSX'te "Bugün ne yapmalı" sayfası (satıcı planı); günlük özet = ana ekran |
| 14 | Kurumsal güvenlik | 🟡 | RLS, roller, oturum, denetim günlüğü var; harici denetim günlüğü, üretim TLS 🔒 |
| 15 | Performans ve ölçeklenebilirlik | ✅ (yerel) | 100k ürün p95 ≈ 11 ms (PostgreSQL); yük testi üretimde 🔒 |
| 16 | Abonelik ve ödeme | 🟡 | Plan/limit/ödeme onay akışı var; canlı ödeme sağlayıcısı 🔒 |
| 17 | Premium, minimalist arayüz | ✅ | React; erişilebilirlik otomatik denetimi (axe); manuel denetim 🔒 |
| 18 | Pilot müşteri ve lansman hazırlığı | 🔒 | Yasal belgeler, canlı ödeme, pilot müşteri, üretim TLS |

## Aşamalar
1. **Temel (tamam)**: Faz 0–7: veri, ML, güvenlik, ticari çekirdek.
2. **Satış istihbaratı (tamam, sentetik doğrulandı)**: Faz 3.0: SKU aksiyonları, radar, kozmetik istihbaratı, sağlayıcı altyapısı, reklam/ROAS + kalibrasyon.
3. **Karar derinliği (tamam, 11 Aralık)**: talep tahmini, yönetici raporu, AI danışmanı ↔ aksiyon motoru, mutabakat altyapısı, CSV/Excel aktarımı, uçtan uca senaryo. **Kapsam sabit; yeni modül yok.** Sıradaki: bağımsız denetim (Codex), gerçek veriyle doğrulama (pilot). Bkz. TASK_QUEUE 8h.
4. **Üretim sertleştirme (Faz 7.5)**: kısmen yerel, çoğu 🔒.
5. **Pilot ve lansman**: yalnız kullanıcı yetkisi ve dış kaynaklarla 🔒.

## Rakip referansları (doğrulanmış çıkarımlar için COMPETITIVE_ANALYSIS.md §1, §3)
Spate (talep sinyali), BeautyData AI, Merytics, KosIndex'ten alınan fikirler: tüketici talebi + içerik + rakip/pazar + lansman + açıklanabilir karar desteğinin tek yerde birleşmesi. Üstünlük iddiası yok; kendi satış/maliyet verisine dayalı, kanıt etiketli kâr kararı farkımızdır.


## Araştırma stratejisi (11 Aralık 2026)
Küresel kıyaslama: önce arama özetleri (ikincil), sonra birincil sayfa/yardım okuma; video "izlendi" yazılmaz; web metni güvenilmez veri sayılır. Çıktılar: GLOBAL_BENCHMARK, VIDEO_RESEARCH, FEATURE_GAP_MATRIX, CUSTOMER_PAIN_POINTS, UI_UX_BENCHMARK. Öncelik ticari değere göre; görevler TASK_QUEUE R1–R8. Mevcut modüller genişletilir, yeni modül açılmaz.

Güncelleme (11 Aralık 2026): Öncelik satıcı hesabından bağımsız pazar istihbaratı (MaviAPI pilot). Sıra: anahtar+izin teyidi → ≤10 kredilik şema yoklaması → pilot katalog (≤300 ürün) → analiz modüllerine bağlama → yorum analizi. Satıcı verisi yalnız CSV/Excel ile; satış/kâr uydurulmaz.
Durum (11 Aralık 2026): teknik hazırlık tamam (adaptör, kredi defteri, tekilleştirme, normalizasyon, analiz bağlama sahte veriyle doğrulandı). Canlı aşama yalnız MaviAPI yazılı izin teyidinden sonra.

## KALICI ÜRÜN STRATEJİSİ — Canlı Trendyol Pazar İstihbaratı (11 Aralık 2026 direktifi)
1. Ana ürün: Trendyol kozmetik/kişisel bakım pazarını kategori ve ürün bazında canlı analiz etmek. Satıcı hesabı/satış verisi ZORUNLU DEĞİL; satıcı API'si isteğe bağlı, ayrı "Satış analitiği" çalışma alanıdır.
2. Ticari pazar verisi yalnız Trendyol kaynaklıdır (MaviAPI, Roketfy, izinli kamu toplama, lisanslı Trendyol dosyası). Open Beauty Facts, Amazon, Hepsiburada vb. ana pazar kataloğuna GİRMEZ. Karantinadaki 864 eski ürün canlı veri değildir.
3. Sağlayıcılar bağımsızdır: Trendyol kamu toplayıcı (varsayılan KAPALI, yazılı izin + robots.txt; CAPTCHA/bot koruması aşılmaz), MaviAPI, Roketfy → genel pazar; resmi satıcı API → kullanıcının kendi işletmesi.
4. Her istekten önce kredi bütçesi; bütçe bitince dur. Satış adedi gözlenmiyorsa uydurulmaz; katalog kapsamı pazar büyüklüğü sayılmaz; öznitelik birlikteliği sepet analizi değildir.
5. Kabul: satıcı hesabı olmayan kullanıcı gerçek Trendyol kataloğunu inceleyip kategori/ürün/marka analizi, karşılaştırma, fiyat geçmişi ve AI danışmanını kullanabilmeli. İzinli gerçek veri bağlanmadan bu kriterler TAMAMLANDI SAYILMAZ.
Yol haritası: bkz. TASK_QUEUE.md "MI" bölümü.
Durum (11 Aralık 2026, MI turu): satıcı hesabından bağımsız pazar istihbaratı altyapısı (kategori ağacı, kategori/ürün detayı, teklifler, yorum özeti, kalite, yeni ürün, kapalı zamanlayıcı) sentetik veriyle uçtan uca doğrulandı. Gerçek Trendyol verisi izne bağlı (BLOCKERS B-MI, B-MI2).
Durum (12 Aralık 2026, Antigravity devir turu): Trendyol odaklı web scraper modülü tamamlandı (dinamik kategori/alt kategori keşfi, çoklu satıcı teklifi ayrımı, izinli yorum özeti, katalog köprüsü, `DERMAAI_SCRAPE_PLATFORMLAR=trendyol`, salt okunur `/pazar/toplayici-durumu` durumu; Amazon TR/Hepsiburada ertelendi, MaviAPI kapalı alternatif olarak korundu). Eski Streamlit → React özellik eşlemesi kapatıldı (çok faktörlü ürün benzerliği, yorum duygu dağılımı + olumlu yönler + ürün fırsatları, K-Means dağılım grafiği + Regresyon katsayı grafiği + bölge/güven filtresi, çoklu marka karşılaştırma, satıcı hesabı olmadan AI pazar danışmanı karar soruları ve odak/soru formu). Doğrulama: pytest 382 passed / 4 skipped, React build ok, Playwright `check-market-intel.mjs` (1440px + 390px + axe, satıcı hesabı yok) geçti. Canlı Trendyol toplama hâlâ yazılı izne bağlıdır (BLOCKERS B-MI).


## Çok platformlu pazar toplama (11 Aralık 2026 kullanıcı direktifi)
Bu direktif, yukarıdaki "ticari pazar verisi yalnız Trendyol" kuralını GENİŞLETİR: Amazon TR ve Hepsiburada adaptörleri kullanıcı kararıyla eklendi, ayrı kaynak olarak etiketlenir. Değişmeyenler: izin doğrulanmadan canlı toplama yok, CAPTCHA/bot koruması aşılmaz, eksik veri uydurulmaz, satış adedi/ciro tahmini gerçek gibi gösterilmez, 864 karantina ürünü canlı sayılmaz. Durum: motor, eşleştirme, kalıcılık, zamanlayıcı, API sentetik örneklerle doğrulandı; canlı veri BLOKE (BLOCKERS B-MP1..4). Ayrıntı: TASK_QUEUE "MP".

## Oturum 14 durumu (12 Aralık 2026)
Yön: yalnız Trendyol, satıcı hesabından bağımsız pazar istihbaratı. Eski Streamlit parite boşlukları kapatıldı (docs/STREAMLIT_TASIMA.md), ürün detayına gözlenen fiyat aralığı/değişim ve özellikler eklendi, veri kaynağı kontrol merkezi (tur/hata geçmişi, istek sayısı, kapsam; migration 0015) tamamlandı, izole PostgreSQL ve tarayıcı doğrulaması sentetik veriyle geçti. Canlı Trendyol verisi izne bağlı; gerçek veri kabul kriterleri TAMAMLANDI SAYILMAZ.
