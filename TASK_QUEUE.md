# Oturum 19 — Final Release Gate (18 Aralık 2026, Antigravity)

- [x] Sertleştirilmiş Docker imajları (`dermaai-app:local`, `dermaai-motor-app:local`, `dermaai-motor-react:local`, `dermaai-motor:local`) yeniden derlendi; karantina verisi (`data/legacy`, `arsiv`) yok; sağlık kontrolleri geçti; Trivy düzeltilebilir HIGH/CRITICAL = **0**, gizli = **0** (11 benzersiz düzeltmesiz Debian 13 HIGH CVE envanteri `FINAL_RELEASE_REPORT.md`'de).
- [x] Ubuntu 24.04 VPS kurulumu (`kur.sh`), ortak Caddy + ikinci uygulama ağ izolasyonu, kaynak limitleri, gerçek istemci IP, ODbL indirme/durdurma, `yedekle.sh`, `guncelle.sh` (yükseltme + bozuk derleme reddi + sağlıksız otomatik geri alma) ve `geri-don.sh` (bozuk yedek reddi + sürüm dönüşü + `dermaai_onceki_*` koruyarak yedek yükleme) uçtan uca doğrulandı.
- [x] Docker içi yönetişim (`yonetisim` birimi izinleri, `kaynak-durdur trendyol_web` → `motor.STOP`, `ENGINE_EXTERNAL_STOP`, `kaynak-ac` sonrası kendiliğinden başlamama, `motor-durdurma-kaldir`, React geçidi ODbL) doğrulandı.
- [x] PostgreSQL 16 + Redis 7.4 tam paketi (**482/482**: 480 + `test_postgres.py` + `qa_demo_env security-final`), `check_native_postgres` (0016, 100k p95 2,3 ms, soğuk geri yükleme), `check_redis_recovery`, son yama SQLite `pytest` (479/4) ve motor kapsayıcı içi **57/57** testi geçti.
- [x] Kalan tarayıcı testleri (`check-motor-catalog-journey.mjs`, `check-commercial-demo.mjs` — 7 gün üstü karantina arşivi dürüst boş durum düzeltmesiyle) 1440/390 px, axe, 0 hata ile geçti.
- [x] Güvenlik denetimleri: Gitleaks iki repo (0), `pip-audit` iki repo (0), `npm audit` (0), Trivy (0 düzeltilebilir HIGH/CRITICAL).
- [x] Pilot & demo başlatma betikleri güncellendi (`frontend/run-pilot-api.ps1`, `scripts/pilot_env.py`, `frontend/run-demo-api.ps1`, `scripts/qa_demo_env.py`) ve `-CheckOnly` + birim testle doğrulandı.
- [x] Nihai belgeler (`FINAL_RELEASE_REPORT.md`, `OWNER_ACTIONS.md`, `HANDOFF.md`, `TASK_QUEUE.md`, `BLOCKERS.md`, `MASTER_PLAN.md`, `docs/VPS_KURULUM.md`) ve iki repo yerel Git checkpoint'i.
- [B] Harici/sahip eylemleri (`OWNER_ACTIONS.md`, `BLOCKERS.md`): gerçek VPS/DNS/Let's Encrypt kurulumu, pilot müşteri & hukuki belgeler, Trendyol yazılı izin ve API koşulları, canlı ödeme/harici denetim/manuel ekran okuyucu.


# Oturum 17 — V3 (13 Aralık 2026)

- [x] Güvenli yerel checkpoint (iki depo) · [x] kaynak kaydı + fail-closed kapı · [x] yardımcı kaynak araştırması · [x] Open Beauty Facts gerçek veri entegrasyonu · [x] kaynak/kapsam satırı ve iki yeni sayfa · [x] özellik bayrakları · [x] durdurma (motor ve kayıtlı raporlar dahil) · [x] KVKK dışa aktarım tamamlandı · [x] PostgreSQL/Redis/tarayıcı/güvenlik testleri · [x] Codex denetim notu
- [x] Docker imajını yeniden derleyip `yonetisim` birimini kapsayıcıda sına (Oturum 19)
- [x] `check-commercial-demo`, `check-motor-catalog-journey` (Oturum 19) · [x] `frontend/run-demo-api.ps1` güncelle (Oturum 18–19) · [x] gitleaks (Oturum 18–19)
- [ ] İçerik kütüphanesi barkodu ↔ katalog ürünü eşlemesi (katalogda barkod yok; motor/satıcı barkodu gelince)
- [B] CosIng/Safety Gate lisans teyidi · [B] Trendyol yazılı izin ve API koşulları · [B] gerçek Trendyol verisiyle uçtan uca


# Oturum 16d — gün sonu (13 Aralık 2026): sıradaki işler
- [x] 1) Demo ortamı 5174/18002 açıldı (15461 `dermaai_qa`, 0016); katalog + grafik + kategori + ML tarayıcıda doğrulandı (16e)
- [ ] 1b) `frontend/run-demo-api.ps1` eski (Docker `dermaai_demo` 0005): güncelle ya da kaldır
- [ ] 2) Belge borcu: DERMAAI_INTEGRATION / AUTOMATION_GUIDE / BLOCKERS (iki depo) ortak kilit, React, yedek, healthcheck için güncellenecek
- [ ] 3) Kalan regresyon/güvenlik: etl PG kilit testi, tarayıcı betikleri, check-security-demo, gitleaks, npm audit, imaj denetimi
- [ ] 4) Codex bağımsız denetimi için kapsam ve değişen dosya notu
- [x] Ortak kilit · motor healthcheck · zamanlı yedek/geri yükleme · Docker React (yerel + HTTPS) · otomatik açılış yapılandırması
- [B] gerçek izinli çıktı (B-CX1) · [B] ana DB'ye 0016 (B14) · [B] kapsayıcıda canlı

# Oturum 16 — Motor V2 bağlantısı (13 Aralık 2026)
- [x] Docker yönetim betiği ve tek toplayıcı başlangıç denetimleri · [x] pilot motor ayarları kalıcı · [ ] yedek planı ve geri yükleme provası · [ ] motor sağlık denetimi · [B] kapsayıcıda canlı (izin + gerçek ortak kilit)
- [x] status.json → kontrol merkezi paneli · [x] manifest doğrulamalı otomatik aktarım · [x] tekrar koruması ve onay · [x] ortak toplayıcı kilidi · [x] arşivleme politikası (motor) · [x] geçici PostgreSQL doğrulaması
- [x] pilot API'nin yeni kodla yeniden başlatılması · [x] Docker'da motor klasörü/kilit bağlama (izole sınandı) · [B] gerçek izinli çıktı (B-CX1) · [B] ana DB'ye 0016 (B14)

# Oturum 15d

- [x] ürün detayında kardeş varyantlar · [x] fırsat skoru ratingCount'suz davranış+test · [x] hedonik fiyat (alternatif regresyon) · [x] ratingCount sözleşmesi doğrulandı (motor v1 vermiyor) · [x] PG izole demo/katalog testleri · [x] Streamlit son denetim (CSV paritesi eklendi) · [x] tam regresyon+güvenlik · [x] pilot çalışır
- [B] gerçek izinli çıktı · [B] ratingCount kaynağı · [B] teklif `source` sütunu (şema/ana DB) · [B] ürün görseli kararı

---


# Oturum 15c

- [x] Pilot DB 0016 (yedek+geri yükleme testi+stamp+upgrade) · [x] motor varyantları kataloğa (ayrı kimlik, grup_id) · [x] ürün karşılaştırma/kategori analizi ortak katalog üzerinden · [x] ratingCount kapsamı + ML/danışman sınırlaması (reviewCount eşlenmez) · [x] varyant bazlı alarm (mevcut RLS modeli) + kataloga_aktar alarm değerlendirmesi · [x] Streamlit parite (korelasyon matrisi) · [x] pytest/PG/security-final/tarayıcı · [x] pilot çalışır
- [ ] ürün detayında kardeş varyantlar (`grup_id`) · [ ] ratingCount kaynağı (B-CX5) · [ ] teklif tablosuna `source` sütunu (şema kararı) · [B] gerçek izinli çıktı

---


# Oturum 15b — MP5 teklif katmanı (12 Aralık 2026)

- [x] MP5a teklif listesi/ayrıntı API · [x] MP5b kategori/alt kategori + marka/rakip özeti · [x] MP5c varyant ve satıcı gösterimi, fiyat geçmişi grafiği · [x] MP5d fiyat değişimi akışı · [x] MP5e içgörü kartları · [x] PG yazma yolu + 0016 · [x] security-final, check-sales-tools, check-quality-demo · [x] pilot yeniden başlatma
- [ ] MP5f teklif düzeyi kuruluş alarmı (şema kararı) · [ ] MP6 ML/danışmanı teklif verisine bağlama (ratingCount kaynağı gerekir) · [B] gerçek izinli çıktı (B-CX1)

---


# Oturum 15 — Codex motor entegrasyonu (12 Aralık 2026)

- [x] CX1 Motor çıktısı sözleşmesi (JSON/CSV/Parquet) doğrulama + biçim tutarlılığı · [x] CX2 varyant/SKU ve satıcı teklifi ayrımı · [x] CX3 idempotans, eski gözlem koruması, fiyat geçmişine bağlama · [x] CX4 kalite ve izin kapısı (sentetik/canlı ayrımı) · [x] CX5 katalog köprüsü (sentetik ve çok varyantlı dışlama) · [x] CX6 kontrol merkezi (backend + React) · [x] CX7 yapılandırılabilir otomatik aktarım (varsayılan kapalı) · [x] CX8 migration 0016 + rol + PG doğrulaması · [x] CX9 ML uyumu (60 ürün, regresyon/korelasyon çalışır) · [x] CX10 tarayıcı kabulü
- [ ] CX11 React katalog/karşılaştırma ekranlarında motor teklifi (varyant, satıcı listesi) gösterimi — MP5 ile · [ ] CX12 PG üzerinde `aktar` yazma yolu · [B] CX13 gerçek izinli çıktı kabulü (B-MP1) · [ ] CX14 `gorsel_url` şema/kullanım kararı (B-V1)

---


# Görev kuyruğu (bağımlılık ve öncelik sırasıyla)

Durum: [x] bitti · [~] sürüyor · [ ] sırada · [B] BLOCKERS.md'ye bağlı. Her görev: kod + test + kabul. Bitenleri tekrarlama.

## Bitenler (özet; ayrıntı HANDOFF.md)
- [x] SKU aksiyon motoru, maliyet/stok, radar, kozmetik istihbaratı, sağlayıcı altyapısı (0010–0011)
- [x] Reklam/kampanya harcaması, ROAS, piyasa bağlamı, eşleşme onayı (0012); `main.py` bölünmesi; "Önce bu üçü"
- [x] Matris ve strateji (COMPETITIVE_ANALYSIS §5)

## Sırada
1. [x] Eşleşme güveninde miktar ve kategori (`matching.miktar_uyumu`; ml≠g, farklı boyut reddedilir, bilinmeyen ölçü güveni ×0,85)
2. [x] Haftalık rapora "Bugün ne yapmalı" sayfası (satıcı planı varsa; yoksa sayfa yok)
3. [x] İzole demo ortamı: `scripts/qa_demo_env.py` (yeni küme, yeni parola, migration head, karantina demo arşivi, API 18002) + TLS'li Vite 5184; `check-quality-demo.mjs` geçti. B15 çözüldü
4. [x] Günlük yönetici özeti: ayrı uç gerekmedi; "Bugün ne yapmalı" + "Önce bu üçü" günlük özettir, haftalık rapora da girdi
5. [x] Talep tahmini (`analytics/demand.py`: 6 hafta + 20 adet koşulu, sönümlü eğilim, %80 aralık) → stok tükenme günü aralığı aksiyonda
6. [x] İndirim senaryosu: varsayımsız başabaş satış artışı (`profit.indirim_senaryolari`), isteğe bağlı esneklik varsayımı etiketli; `/analiz/karlilik` yanıtında `indirim`, arayüzde açılır tablo
7. [B] Sipariş bazlı reklam eşlemesi → B16 (reklam platformu raporu gerekir)
7a. [x] Reklam bütçesi dağılımı + portföy (`analytics/ad_budget.py`): marjinal getiri, azalan getiri, stok sınırı, 9 varsayımlı ızgarada risk, bütçe senaryoları, `reklam_durdur`/`reklam_butcesi` aksiyonları, arayüzde açılır bölüm
8. [x] Performans ölçüldü: 3000 SKU / 150 bin sipariş 19,7 sn → 6,4 sn (talep serisi vektörel). Tipik 500 SKU ≈ 1 sn. Kalan süre mevcut `groupby`/döngü mantığında; 10 bin SKU üstü için arka plan işi gerekir
8a. [x] `test_security_postgres_final.py` gerçek PostgreSQL'de geçti: `python -m scripts.qa_demo_env security-final` (geçici küme, kısıtlı rol, sonra silinir)
8b. [x] ROAS/β kalibrasyonu (11 Aralık): `ad_calibration.py`; haftalık net gelir~reklam OLS, %95 GA, MAD aykırı, zaman sıralı doğrulama. Sınır: korelasyon≠nedensellik; ≥10 hafta değişken harcama, β için ≥16 hafta; aksi halde 'Varsayım' etiketi
8c. [x] Entegrasyon zinciri testi (`tests/test_entegrasyon_zinciri.py`), katalog taramasız satıcı haftalık raporu, React'ta satıcı bağlantı ekranı (Hesap → Veri bağlantıları), satıcı planı ilk açılışı 'Bugün ne yapmalı', eksik maliyet barkodlarını forma ekleme, `GERCEK_VERI_KONTROL_LISTESI.md`
8c. [x] Reklam bütçesi aksiyonu (`reklam_butcesi`, `reklam_durdur`) aksiyon listesinde olduğundan haftalık rapor sayfasına otomatik girer
9. [B] Gerçek sağlayıcı uçtan uca (B1, B2); gerçek veriyle radar doğrulaması
10. [B] Faz 7.5 üretim maddeleri (B6–B9); abonelik/ödeme (B10); lansman (B11–B13)

## Kural
Her görev sonrası: bu dosya + HANDOFF.md güncellenir; pytest, ilgili tarayıcı testi çalışır; tamamlanmamış iş tamamlandı yazılmaz.
8d. [x] AI danışmanı ↔ aksiyon motoru (`advisor.aksiyon_icgoruleri`; sayıyı motor üretir, eksik veri açıkça söylenir; özel veri dış modele gitmez)
8e. [x] Finansal mutabakat altyapısı (`analytics/reconciliation.py`, sentetik doğrulandı; gerçek hakediş ile DOĞRULANMADI)
8f. [x] CSV/Excel aktarımı (`services/seller_import.py`, `/satis/aktar`, `/satis/sablon/{tur}`, React DataImport): sipariş, maliyet, stok, reklam, hakediş
8g. [x] Uçtan uca tarayıcı senaryosu (`frontend/scripts/check-e2e-customer.mjs`, `scripts/e2e_customer_env.py`), `INDEPENDENT_AUDIT_GUIDE.md`, `scripts/audit_snapshot.py`
8h. [ ] Komisyon tabanı (KDV dahil/hariç) tek kurala indirilsin — gerçek hakediş verisi gerekir (BLOCKERS B3/B12)
8i. [x] Bağımsız denetim (`INDEPENDENT_AUDIT_REPORT.md`): kritik tenant sızıntısı (`seller_file` taramaları), CSV sayı/yüzde belirsizliği, kaynaklar arası çift sipariş, KDV=0 hatası, bellek sınırı, küçük df t değeri DÜZELTİLDİ (274 test)
8j. [ ] Danışman sonuç önbelleği (tenant anahtarlı) ve /satis/aktar gövdesini ağır-istek semaforu dışında okuma (denetim #9, #10)
8k. [ ] Mutabakatı gerçek hakediş dosyasıyla uyarla; kargo/kampanya/reklam kalemleri (denetim #5, #11) — pilot verisi gerekir

## Araştırma kaynaklı görevler (11 Aralık 2026)
R1. [ ] Video/yardım sayfası/KB içeriklerini araç elverdiğinde oku (VIDEO_RESEARCH.md); Mintel/WGSN/Jungle Scout/DataHawk/Exploding Topics/Particl taranmadı
R2. [ ] Trendyol hizmet bedeli ve desi kargo kalemini kâr modeline ayrı kalem ekle (kaynak doğrulaması gerek)
R3. [x] Kalem kalem gelir-gider dökümü ekranı (mevcut `profit`/`sku_actions` verisinden; yeni modül yok)
R4. [ ] Rakip fiyat geçmişi grafiği ve değişim bildirimi (mevcut gözlemlerden)
R5. [x] "Bugün ne yapmalı" aksiyon yaşam döngüsü: tamamlandı/ertele/sonucu değerlendir (tenant tablosu + RLS + migration 0013; yalnız izole DB'de; ana DB'ye uygulanmaz)
R6. [x] AI karar motoru: sabit iş sorularına sonuç/gerekçe/kaynak/aksiyon/belirsizlik/etki şablonu (sayıyı motor üretir, LLM değil)
R7. [ ] Kozmetik/INCI zekâsı kapsam genişletme (saç/vücut/el/ayak/güneş/dudak)
R8. [ ] Masaüstü/tablet/mobil ekran görüntüsü ve tasarım referansı incelemesi (UI_UX_BENCHMARK.md)
8j. [x] Danışman önbelleği (kuruluş anahtarlı, 30 sn, yazmada geçersiz) ve /satis/aktar gövdesini yuvadan önce zaman sınırıyla okuma — testli
8l. [x] Gün/hafta sınırları Türkiye gününe (UTC+3) göre (`demand.yerel_gun`); komisyon KDV tabanı açıklaması `profit.py`'de "doğrulanmamış varsayım" olarak düzeltildi
R5 kanıt: `services/aksiyon_yonetimi.py`, migration 0013 (`seller_actions`, `seller_action_events`; RLS+FORCE, API rolü olay günlüğüne yalnız SELECT/INSERT), `POST /satis/aksiyon-karar|aksiyon-sonuc`, `GET /satis/aksiyon-gecmis`, React `action-manager.tsx`. Testler: `tests/test_aksiyon_yonetimi.py` (5) + API testi; izole PG (`check_native_postgres`: RLS, olay günlüğü değiştirilemez/silinemez, eşzamanlı tekil kısıt); SQLite rollback 0013→0012→0013; tarayıcı `check-action-manager.mjs` (masaüstü+mobil, axe, kalıcılık). Bilinen sınır: danışman/haftalık rapor ham öneri listesini kullanır (ertelenen/reddedilen öneriler orada hâlâ görünebilir) → R5b.
R5b. [~] Danışman ve haftalık rapor da karar durumunu (ertelenen/reddedilen) dikkate alsın
R3 kanıt: `analytics/sku_actions.py` (`kar_dokumu`, `genel_gider_dagit`), `GET /satis/kar-dokumu`, `frontend/src/profit-breakdown.tsx`; `tests/test_kar_dokumu.py` (4, elle hesap: kalem + hacim/birim köprüsü tam toplamlı), API testi, `check-sales-tools.mjs` döküm adımı (masaüstü+mobil, axe).
R3b. [ ] Kalıcı dolaylı gider (başlık/tutar/sıklık/amortisman/ürün ataması, tenant tablosu), P&L hafta/gün sütunları, bekleyen iade/net satış marj ayarları (Sellerboard general-settings referansı)
R5b durum: danışman artık ertelenen/reddedilen öneriyi sunmaz (test: `test_danisman_reddedilen_oneriyi_tekrar_sunmaz`); haftalık yönetici raporu hâlâ ham listeyi kullanır (açık).
R6 kanıt: `advisor.karar_sorulari` + `GET /satis/karar-sorulari` (7 sabit soru; sonuç/gerekçe/kaynak/aksiyon/belirsizlik/finansal etki; LLM ve dış veri yok), React `decision-questions.tsx`; testler `test_aksiyon_yonetimi.py`, `check-sales-tools.mjs`.
R9. [x] Ürün karşılaştırma (Ürün kataloğu içinde, 2–4 ürün): `pricing.urun_karsilastir`, `GET /urunler/karsilastir`, React `product-compare.tsx`; birim farklıysa birim fiyat kıyaslanmaz, kategori farkı/az yorum uyarılır, satış adedi uydurulmaz. Testler `tests/test_urun_karsilastirma.py` (4), `check-quality-demo.mjs` (izole PG demo, masaüstü+mobil). Eksik: kâr potansiyeli (katalog ↔ SKU maliyet eşlemesi yok).
R10. [ ] Helium 10 referanslı keşif: kaydedilebilir filtreler, favoriler/izleme listeleri (mevcut `watchlist_items` üstüne), araştırma geçmişi — kapsam kararı: fiyat takibi sayfasındaki mevcut takip listesi ile çakışmadan
R11. [ ] Spate referanslı kozmetik istihbaratı: yalnız izinli kaynak bağlanınca; çok kaynaklı modüler altyapı (kaynak başına ayrı ölçek, birleştirme yok) — lisanslı kaynak yok (B2)
R12. [ ] Landing/PILOT/DEMO belgelerini yeni özelliklerle (aksiyon yönetimi, döküm, karşılaştırma, iş soruları) hizala
Sonraki uygulanabilir görev: R3b (kalıcı dolaylı gider) veya R10 (kayıtlı filtre/favori); sonra R4, R7, R8.

## RD — Satıcı hesabından bağımsız gerçek pazar verisi (11 Aralık 2026)
- RD1 ✔ (hazırlık) Anahtar yerel `backups/pilot/.env.local` şablonu, kredi sınırı 20/20 (aşama 1).
- RD2 BEKLİYOR: kullanıcı anahtarı yazar + MaviAPI/Trendyol izin teyidi (BLOCKERS B-RD) → `provider_probe` (≤10 kredi).
- RD3 BEKLİYOR: pilot katalog (`mavi-katalog`), kategoriler: güneş kremi, serum, nemlendirici, yüz temizleyici, saç, vücut, el-ayak, dudak; 1.000 kredilik ücretsiz sınırın altında.
- RD4 AÇIK: satıcı hesabı olmayan kullanıcı için satış ekranlarında CSV/Excel yükleme yönlendirmesi denetimi; yorum analizi (get_product_reviews) bağlayıcısı.

### Güncelleme 11 Aralık 2026 (izin bekleme dönemi)
- RD1 ✔ anahtar yerelde mevcut (değer gösterilmedi); RIGHTS/SCHEMA bayrakları false; canlı istek yok.
- RD-mock ✔ `tests/test_maviapi.py`: kategori normalizasyonu, varyant (group_id) ve id tekilleştirme, kredi sınırı, hata/sızıntı, uçtan uca (sahte kartlar → CSV → ingestion → gerçek mod analizleri: genel bakış, kategori, ürün, marka, fiyat takibi/endeksi, ML, danışman, ürün karşılaştırma; demo ayrı; satıcı verisi yokken satış/kâr yok). Bu testle `pricing.kampanya_ozeti` kampanya bildirmeyen kaynakta çöküyordu → düzeltildi.
- R5b ✔ haftalık rapor da karar durumunu uygular (`weekly_reports._aksiyon`).
- R12 ✔ PILOT_CUSTOMER_PLAN, CUSTOMER_ONBOARDING, DEMO_SCRIPT hizalandı.
- R7: INCI altyapısı kategoriden bağımsız (`formulation.py`); MaviAPI aramasında INCI doğrulanmadı, uydurulmaz → lisanslı INCI kaynağı bekliyor (B2).
- R3b (dolaylı gider/P&L): satıcı verisi gerektirir, satıcı hesabı yok → ertelendi. R4 (ürün bazlı fiyat geçmişi grafiği + değişim bildirimi): açık (alarm ve fiyat endeksi mevcut; ürün detay grafiği yok). R8 (ekran görüntüsü incelemesi), R10 (kayıtlı filtre/favori): açık. R11: kaynak yok (B2).
- Açık doğrulama: yeni "Veri durumu" paneli tarayıcıda DENENMEDİ (yalnız React build + API testi).
- Sonraki: izin gelince → `provider_probe` → pilot katalog → yorum analizi bağlayıcısı (get_product_reviews, kredi planıyla).
- TY1 ✔ iade okuma (getClaims) + özet; TY2 BEKLİYOR: yetki beyanı → pilot hesap → bağlantı testi → 30 gün senkron → arayüzde açma.

## MI — Canlı Trendyol pazar istihbaratı (11 Aralık 2026 direktifi; denetim sonucu)
Mevcut: kategori/ürün/marka analizi, karşılaştırma, fiyat takibi/endeksi, ML, danışman, kredi defteri (`market_store`), dinamik yenileme (`yenileme_araligi_saat`), kamu toplayıcı (robots uyumlu, varsayılan kapalı), MaviAPI adaptörü + katalog pilotu (izin bekliyor), kalite kapıları, tenant/RLS.
- MI1 ✔ Ürün bazlı analiz ekranı: `GET /urunler/{id}/detay` + React `/urun/:id` (fiyat geçmişi, kategori konumu, yakın fiyatlı ürünler, eksik alanlar, Trendyol bağlantısı; katalog tablosundan link). Testli (sahte veri).
- MI2 AÇIK: Kategori ağacı (üst/alt ilişkisi) PostgreSQL tablosu + MaviAPI `get_categories` ile keşif (alembic 0014; yalnız izole ortamda; canlı çağrı izne bağlı).
- MI3 AÇIK: Satıcı teklifleri ayrımı (`other_sellers`) — ürün/teklif tabloları; şu an seller tek alan.
- MI4 AÇIK: Yorum analizi bağlayıcısı (`get_product_reviews`, kredi planıyla) + şikâyet temaları; `analytics/reviews.py` mevcut.
- MI5 AÇIK: Veri kalite skoru (ürün/kategori), yeni ürün tespiti, popülerlik sıralaması gözlemi.
- MI6 AÇIK: Kategori sayfasında kategori-başına özet metrikler (satıcı sayısı, birim fiyat dağılımı, yükselen özellikler) — denetle.
- MI7 AÇIK: Pazar odaklı ana menü ve satış analitiğini ayrı çalışma alanı yapma; her ekranda güncellik/kapsam şeridi.
- MI8 AÇIK: Zamanlayıcı → pazar API yenileme (6/12/24/48-72 sa/7 g hedefleri) yapılandırılabilir, varsayılan KAPALI.
- MI9 BLOKE: canlı veri akışı (MaviAPI yazılı izin; kamu toplayıcı yazılı izin).

### MI güncelleme (11 Aralık 2026, uygulama turu)
- MI2 ✔ Dinamik kategori ağacı: `analytics/market_intel.kategori_agaci`, `GET /pazar/kategori-agaci`; yol `kategori_yolu` (lisanslı dosya/MaviAPI) yoksa bölge→yaprak türetilir ve açıkça belirtilir. Kalıcı `categories` tablosu YAPILMADI (ürün anlık kaydındaki yol PostgreSQL'de saklanır; migration gerekmedi). MaviAPI `get_categories` ayrıştırıcısı: `providers/maviapi_zengin.kategori_yollari` (sahte yanıtla, canlı doğrulanmadı).
- MI3 ✔ Satıcı teklifleri: `teklifler` alanı (ürün anlık JSON), tek ürün olarak sayılır; `teklif_ozeti`; ürün detayında tablo. Kaynak: lisanslı dosya `teklifler` JSON kolonu veya MaviAPI `get_product` (seller/other_sellers, tahmini şema).
- MI4 ✔ Yorum: `yorum_ozeti` (yalnız tema/sayı; ham yorum ve yazar SAKLANMAZ), kategori toplamı `yorum_toplami`, ürün detayı ve kategori sayfası; çekici `maviapi_zengin.yorum_ozeti` + `market_scheduler.zenginlestir` (varsayılan kapalı, canlı doğrulanmadı).
- MI5 ✔ Kalite skoru (0–100, güncellik çarpanı), yeni ürün tespiti (≥2 gözlem), güncellik/kapsam şeridi (`FreshnessStrip`), eksik alan listesi: `GET /pazar/veri-kalitesi`.
- MI6 ✔ Kategori gezgini (`category-explorer.tsx`): özet, fiyat dağılımı, segmentler, marka rekabeti, popüler ürünler, fırsat, fiyat değişimi, yeni ürünler, şikâyetler, kalite; ürün karşılaştırma katalogda (satıcı hesabı gerekmez, testli). Kategori bazlı ML/danışman filtre ile çalışır (testli).
- MI7 ✔ Menü: "Pazar istihbaratı" (özet, kategori, rakip, katalog, fiyat takibi, fırsat, ML, danışman, yorum) / "Satış analitiği (isteğe bağlı)" / "Veri ve yönetim"; karşılama rehberi satıcı bağlamayı zorlamaz.
- MI8 ✔ `services/market_scheduler.py`: varsayılan KAPALI (`DERMAAI_MARKET_AUTOSYNC`), kalıcı kredi defteri, günlük/aylık sınır, izlenen ürün senkronu (dinamik sıklık/geri çekilme/artımlı), vadeye bağlı katalog yenileme, yorum/teklif zenginleştirme; worker saatlik kontrol; `guncelleme_politikasi` ortamdan ayarlanır. Fiyat geçmişi: gözlemler birikir (`fiyat_gecmisi`).
- Tarayıcı kabulü: `frontend/scripts/check-market-intel.mjs` (SENTETİK veri, satıcı hesabı bağlı değil; menü, pazar özeti, kategori gezgini, ürün detayı, karşılaştırma, axe, 390/1440) geçti. Gerçek Trendyol kataloğu üzerinde ÇALIŞTIRILMADI (izin yok).
- Bu turda bulunan/ düzeltilen hatalar: kategori sorgu parametresi `kategori` filtre bağımlılığıyla çakışıyordu (→ `yol`); ürün bağlantıları sayı biçimlendirmesi yüzünden `/urun/5.010` oluyordu; ürün sayfası "Sayfa bulunamadı" başlığı gösteriyordu.
- Açık: MI9 canlı akış (izin); `categories` kalıcı tablosu (gerek görülürse); MaviAPI şemalarının (kategori/yorum/teklif) gerçek yanıtla doğrulanması; ürün-kategori eşleşmesi için `get_categories` ile katalog kartlarının kategori yoluna bağlanması.

## Oturum 14 — Antigravity Devir Turu: Trendyol Web Scraper & Streamlit→React Eşleme (12 Aralık 2026)
- [x] **TR-S1 Dinamik kategori/alt kategori keşfi:** `TrendyolAdaptoru.kategorileri_kesfet` (PROPS + BreadcrumbList + DOM; `?sst=`/`?q=`/`?pr=` temizlenir, üst kategori bölge kalıtımı), `Toplayici.kategorileri_kesfet`, `pazar_teklif.kategorileri_kaydet`/`kategoriler`, CLI `scrape-discover`, zamanlayıcı `DERMAAI_SCRAPE_KATEGORI_KESIF` ve `DERMAAI_SCRAPE_PLATFORMLAR=trendyol` filtresi.
- [x] **TR-S2 Satıcı teklif ayrımı ve izinli yorum özeti:** `UrunGozlemi.satici_teklifleri` (JSON-LD çoklu `offers` + DOM `.other-merchant`/`.pr-mb-w`, fiyata göre sıralı ve tekil ürün korunur) ve `UrunGozlemi.yorum_ozeti` (yalnız toplu duygu/tema özeti, ham yorum ve yazar PII SAKLANMAZ); DOM breadcrumb/puan/değerlendirme yedek ayrıştırıcıları.
- [x] **TR-S3 Katalog köprüsü ve toplayıcı durumu:** `pazar_teklif.kataloga_aktar`, CLI `scrape-promote`, salt okunur `GET /pazar/toplayici-durumu` (0014 öncesi DB'lerde de güvenli çalışır) ve React Veri toplama ekranı paneli. Amazon TR / Hepsiburada ertelendi; MaviAPI kapalı alternatif olarak korundu.
- [x] **SR-1 Çok faktörlü ürün benzerliği:** `pricing.benzer_urunler` (kategori %30, içerik/INCI %30, özellik+ad %20, fiyat yakınlığı %20; eşdeğerlik iddiası yok), `GET /urunler/{id}/benzer`, `GET /urunler/{id}/detay` entegrasyonu ve React `ProductDetailPage` "Benzer ürünler" paneli.
- [x] **SR-2 Yorum ve duygu analizi:** `reviews.sikayet_analizi` genişletildi (`olumlu`/`notr`/`olumsuz` dağılımı + `olumlu_temalar`), `/analiz/yorum-sikayet` `ihtiyac_firsatlari` döndürür, React `ReviewsPage` duygu dağılımı grafiği + olumlu yönler + ürün geliştirme fırsatları eklendi.
- [x] **SR-3 ML (Apriori, K-Means, Regresyon) & Marka & AI Pazar Danışmanı:** React `MLPage`'e bölge/güven filtresi, Regresyon standart etki grafiği+tablosu, K-Means dağılım grafiği ve satıcı sepet tablosu; `CompetitorsPage`'e 6 markaya kadar karşılaştırma + detaylı rakip tablosu; `AdvisorPage` + `advisor.pazar_sorulari` ile satıcı hesabı olmadan odak bölgesi, serbest soru ve pazar karar soruları; `/ben` `satici_verisi_var` bayrağıyla satıcı hesapsız kullanıcılar doğrudan Pazar özetinde başlar.
- [B] **TR-S4 Canlı Trendyol toplama:** Yazılı izin ve koşul teyidi bekliyor (`BLOCKERS B-MI`). Kayıtlı sentetik HTML örnekleri ve izole test ortamıyla doğrulandı (`tests/test_trendyol_scraper_ve_analitik.py`, 382 passed / 4 skipped, `check-market-intel.mjs` 1440px+390px+axe geçti).

## MP — Çok platformlu toplama motoru (11 Aralık 2026 direktifi)
- MP1 ✔ İzin/robots denetimi ve belge (`docs/KAYNAK_IZIN_DENETIMI.md`); eski Streamlit korundu.
- MP2 ✔ Üç bağımsız adaptör (`dermaai/scraping/{trendyol,amazon_tr,hepsiburada}.py`, stdlib HTML ayrıştırıcı, JSON-LD öncelikli) — sentetik örneklerle; canlı doğrulama yok.
- MP3 ✔ Normalizasyon + eşleştirme (`eslestirme.py`: GTIN doğrulama, marka, ölçü/varyant/derişim sertlikleri, güven skoru, kümeleme); farklı boyut/formül asla eşleşmez (testli).
- MP4 ✔ Kalıcılık (0014: `market_products`, `market_offers` AYRI, `market_offer_prices` yalnız değişimde satır, `market_source_state`, `market_scrape_categories`), kibar toplayıcı (robots, hız sınırı, üstel geri çekilme, önbellek, CAPTCHA'da kalıcı durdurma), zamanlayıcı (varsayılan kapalı, yapılandırılabilir sıklık, yeni ürün keşfi, artımlı), CLI `scrape-*`.
- MP5 [~] API ✔ (`/pazar/platformlar|platform-karsilastirma|teklifler`); React sayfası AÇIK (platform filtresi + karşılaştırma; paralel oturum `/pazar/toplayici-durumu` sayfasını ekledi).
- MP6 [ ] ML motorlarını (Apriori, K-Means, regresyon, anomali, fırsat) çok platformlu teklif verisine bağlama + yetersiz veri korumaları; yorum/INCI analizi bağlama.
- MP7 [B] Gerçek veri hedefleri 100→1.000→10.000 (B-MP1..3); PostgreSQL 0014 doğrulaması; güvenlik/performans uçtan uca.
Kanıt: tam pytest 383 geçti, 4 atlandı (sentetik; gerçek veri yok).

## Oturum 14 (12 Aralık 2026) — Trendyol odaklı tamamlama
- P1 ✔ Eski Streamlit boşlukları: içerik ısı haritası (`Heatmap`), regresyonda hedefle Spearman korelasyonu, favori anahtarı. `docs/STREAMLIT_TASIMA.md`. Test: `test_ml_analytics.py` (+1).
- P2 ✔ Ürün detayı: `pricing.fiyat_ozeti` (gözlenen min/max, günlük/haftalık/aylık değişim; yeterli eski gözlem yoksa `None`, geçmiş uydurulmaz), ürün özellikleri, doğrulanmış INCI, kampanya. Test: `tests/test_fiyat_ozeti.py` (3, elle hesap). AÇIK: ürün görseli ve açıklaması veri modelinde yok (arayüz bunu açıkça yazar); satıcı teklif/yorum alanları önceki turdan.
- P3 ✔ Veri kaynağı kontrol merkezi: migration 0015 `market_scrape_runs` (tur geçmişi, istek sayısı, hata geçmişi; platform düzeyi, kişisel veri yok), `zamanlayici.tur` fiilen çalışan/engelle duran turu yazar (izin yoksa yazmaz), `pt.kontrol_merkezi`, `/pazar/toplayici-durumu` → `kontrol`, React "Toplama kontrolü / Kategori kapsamı / Görev geçmişi / Hata geçmişi". Testler: `test_scraping_zamanlayici.py` (+2), API testi.
- P4 ✔ PostgreSQL: `check_native_postgres` geçti (şema 0015; 0015→0013 geri alma ve yeniden yükleme gerçek PG'de; API `market_scrape_runs`'a yazamaz, worker yazar; RLS/soğuk geri yükleme 1182 dosya; 100 bin ürün p95 2,3 ms). Sınır: PG üzerinde toplayıcı yazma yolu (`pt.kaydet`) bu betikte çalıştırılmadı.
- P5 ✔ Tarayıcı: `frontend/scripts/check-market-journey.mjs` (sentetik veri; giriş → özet → kategori + ısı haritası → katalog → ürün detayı → ML → danışman → kontrol merkezi; 1440 ve 390 px, axe, konsol hatası yok) ve `check-market-intel.mjs` geçti. Sınır: sentetik veride regresyon için uygun ürün yok → korelasyon tablosu tarayıcıda görülmedi (yalnız yetersiz-veri mesajı); karşılaştırma ve fiyat geçmişi grafiği bu betikte gezilmedi (`check-market-intel`/`check-quality-demo` kapsar).
- Sıradaki: R4 (ürün bazlı fiyat geçmişi bildirimi), R10, R7, R8; ürün görseli/açıklaması için şema kararı; MP5 React platform karşılaştırma sayfası; MP6 ML bağlama.


- [x] 27.12.2026 Akademik OBF merkezi, yeniden üretim, rapor ve paket doğrulandı. Kanıt akademik/TESTLER.md.


- [x] 27.12.2026 • Trendyol motoru ve izin denetimi. Önceki akademik kaynağı izole etme ve engelli durum testleri tamamlandı.
- [ ] DSM yazılı kapsamı doğrulanırsa izinli tarama, veri doğrulama, analiz ve sonuçlar. Doğrulama öncesi teslim üretimi yok.

## 28.12.2026 • Trendyol ödevi
- [x] Ayrı odev uygulaması, 864 kayıt, beş ekran, ikili Apriori, raporlar ve teslim belgeleri.
- [x] Chromium sayfa ve filtre denemeleri, indirme ve içerik kontrolleri.
- [ ] İki eski demo dosyası ve yetkili canlı kaynak sağlandığında uyumluluğu doğrula.
