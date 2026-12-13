# Bağımsız denetim rehberi (Codex / Gemini / insan denetçi)

Bu rehber, kodu yazan ajandan bağımsız bir denetçinin **tüm değişiklikleri görmesi, çalıştırması ve çürütmeye çalışması** içindir. Denetçi yazarın iddialarına değil kanıta güvenmelidir: her "doğrulandı" ifadesinin altında bir test komutu vardır.

## 0. Neyi göreceksiniz (Git durumu)
- Dal: `dermaai-production`, temel commit `1b8bc81`. **Hiçbir şey commit/push edilmedi.** Çalışma ağacında ~55 değiştirilmiş izlenen dosya ve ~125 izlenmeyen yeni dosya vardır (yeni modüller, testler, `frontend/`, belgeler). `git diff` tek başına **izlenmeyen dosyaları göstermez**.
- Hepsini görmek için: `python -m scripts.audit_snapshot` → `backups/audit-snapshot/<zaman>/` (Git indeksini değiştirmez, gizli değer taraması yapar):
  `tracked.patch` (HEAD'e göre fark), `untracked-files.txt` + `untracked.zip` (yeni dosyalar), `STATUS.txt`, `SHA256SUMS.txt`. İzlenen farkı uygulamak için `git apply tracked.patch`, yeni dosyalar için zip'i açın.
- Satır sonu uyarıları (CRLF→LF) yalnız Windows çalışma kopyası kaynaklıdır, davranışı etkilemez.

## 1. Sistem mimarisi (kısa)
FastAPI (`dermaai/api/main.py`, satış uçları `api/satis_router.py`) · SQLAlchemy 2 + Alembic 0001–0012 · PostgreSQL RLS (kiracı = `organizasyon_id`, `set_config('dermaai.tenant')`) · kısıtlı roller `dermaai_api`/`dermaai_worker` (`db/runtime_roles.py`, `scripts/security_app_grants.sql`) · SQLite yalnız testte · React/TS/Vite (`frontend/`) ve oturum geçidi (`frontend/session-gateway.ts`; tarayıcı JWT görmez, yazma izin listesi) · eski Streamlit (`dermaai/ui/`, korunuyor).
Saf hesap modülleri (veritabanı yok, önce bunları okuyun): `analytics/profit.py`, `sku_actions.py`, `ad_budget.py`, `ad_calibration.py`, `demand.py`, `reconciliation.py`, `radar.py`, `advisor.py`.
Akış: veri (API senkronu `services/collection.py` **veya** CSV/Excel `services/seller_import.py`) → `analysis.satici_satirlari` → `sales_actions.haftalik_aksiyon` → `sku_actions.hesapla` → AI danışmanı (`advisor.aksiyon_icgoruleri`, yalnız okur) / haftalık rapor (`weekly_reports.py`).

## 2. İncelenecek kritik dosyalar (öncelik sırası)
1. `analytics/sku_actions.py`, `profit.py` — net gelir (KDV hariç, iade/iptal hariç), katkı kârı, komisyon/kargo, reklam, eksik maliyet (sıfır sayılmaz).
2. `analytics/ad_calibration.py`, `ad_budget.py` — OLS + GA, aykırı değer, zaman sıralı doğrulama; varsayım ↔ kalibre ayrımı.
3. `analytics/reconciliation.py` — beklenen/gerçekleşen net, durum sınıfları.
4. `services/seller_import.py`, `api/satis_router.py` (`/satis/aktar`) — dosya ayrıştırma, doğrulama, tekrar engeli, boyut sınırı.
5. `services/collection.py`, `collectors/trendyol_seller.py` — anahtar saklama (Fernet), hız sınırı/tekrar.
6. `db/models.py`, `alembic/versions/0010–0012`, `db/runtime_roles.py` — RLS politikaları, hak profili.
7. `api/main.py` (kimlik, plan yetkisi `plans.ozellik_gerekli`, middleware gövde sınırı), `frontend/session-gateway.ts`.
8. `services/analysis.py` (`danisman`) — özel veri dış modele gitmez.

## 3. Finansal algoritmalar ve denetçinin doğrulaması gereken varsayımlar
| Konu | Kural | Nerede | Şüpheli nokta |
|---|---|---|---|
| Net gelir | KDV hariç; iade, iptal, `unpacked` hariç | `sku_actions._sku_donem`, `analysis.IPTAL_DURUMLARI` | Kısmi iade ve bölünmüş paket |
| Katkı kârı | brüt=fiyat/(1+KDV); net = brüt·(1−iade) − **komisyon·brüt**·(1−iade) − reklam − maliyet·(1−iade) − kargo·(1+iade) | `profit.birim_ekonomi` | Komisyon tabanı KDV **hariç** alınıyor. Trendyol'un gerçek tabanı doğrulanmadı; `reconciliation` aynı tabanı seçilebilir yapar (varsayılan KDV dahil) — **iki modül arasındaki bu tutarsızlık pilotta gerçek hakedişle çözülmeli** |
| Reklam ROAS/β | R=a·R0·(s/S0)^β, 9'lu (β,a) ızgara; kalibrasyonda OLS eğimi ve GA | `ad_budget.py`, `ad_calibration.py` | Korelasyon≠nedensellik; ≥10 hafta değişken harcama; t kritik değer Cornish-Fisher yaklaşıklığı |
| Talep tahmini | Haftalık doğrusal trend, %50 sönümlü, %80 aralık | `demand.py` | Mevsimsellik yok; kısa seri |
| Mutabakat | beklenen = brüt − komisyon − kargo; tolerans 0,5 TL; tür başına işaret önemsiz | `reconciliation.py` | Trendyol gerçek hakediş şeması **bilinmiyor**; gerçek veriyle hiç koşmadı |
| Eksik değer | Maliyet/komisyon/kargo yoksa hesap yok, "hesaplanamadı" | her yerde | Herhangi bir `fillna(0)` bulursanız hata sayın |

Elle hesap örnekleri testlerdedir: `tests/test_reconciliation.py`, `test_ad_calibration.py`, `test_sku_actions.py`, `test_sales_engine.py`.

## 4. Güvenlik sınırları ve kiracı izolasyonu
- Her kiracı tablosu RLS ile korunur; API rolü sahip değildir ve `BYPASSRLS` yoktur. Test: `tests/test_security_postgres_final.py` (gerçek PostgreSQL), `scripts/check_native_postgres.py`.
- Plan yetkisi: satıcı özellikleri Starter'da 402. Test: `tests/test_guvenlik_izolasyon.py`.
- Dosya aktarımı: ≤5 MiB, yalnız `.csv/.xlsx`, formül hücreleri reddedilir, başlıkta formül reddi, sunucu tarafı doğrulama, `Yazar` yetkisi.
- AI: özel satış/aksiyon verisi **dış modele gönderilmez** (`analysis.danisman`: yalnız `ilgi/skor/pazar` içgörüleri); LLM kapalı varsayılan.
- Gizli değerler repoda yok (anlık görüntü aracı tarar; `.gitleaksignore` incelenmeli).
- Denetçinin deneyebileceği saldırılar: başka kiracının barkod/sipariş verisini `/satis/*` ile okuma, `/satis/aktar` ile büyük/bozuk/formüllü dosya, gateway izin listesi dışı yol, CSV enjeksiyonu (`=`,`+`,`@` ile başlayan hücre → reddedilir; XLSX rapor çıktısında `strings_to_formulas=False`).

## 5. Migration yapısı
`alembic/versions/0001…0012`; 0010 `seller_costs`, 0011 pazar API (platform düzeyi), 0012 `seller_ad_spend` + `market_api_matches`. **Ana veritabanına uygulanmadı.** Yeni tablo yok (bu turdaki CSV aktarımı mevcut tabloları kullanır). Yalnızca izole küme: `python -m scripts.check_native_postgres backups/faz7-pg16/bin`.

## 6. Test komutları (hepsi izole)
```
python -m pytest -q -p no:cacheprovider --basetemp backups/t-all          # 270+ test
python -m scripts.check_native_postgres backups/faz7-pg16/bin              # PG RLS + yük + geri yükleme
python -m scripts.qa_demo_env security-final                               # kısıtlı rolle PG güvenlik testi
python -m scripts.qa_demo_env start|stop + frontend/scripts/check-quality-demo.mjs   # demo, TLS, 3 görünüm, axe
cd frontend && npm run build
python -m scripts.sales_preview <db> 18010 ; node frontend/scripts/check-sales-tools.mjs
python -m scripts.e2e_customer_env serve <db> 18011 ; E2E_DB=<db> node frontend/scripts/check-e2e-customer.mjs   # kayıt→rapor
```
Ayrıntı ve ortam değişkenleri: `HANDOFF.md`. Tarayıcı betikleri Playwright-core ve yerel Chromium kullanır.

## 7. Bilinen riskler ve doğrulanmamış özellikler
- **Gerçek veriyle hiçbir hesap doğrulanmadı** (BLOCKERS B3). Doğruluk yalnız sentetik/elle hesaplı testlerle kanıtlıdır.
- Mutabakat gerçek Trendyol hakediş formatını bilmeden yazıldı; kullanıcı dosyası `siparis_no;tur;tutar` biçimindedir.
- Trendyol API istemcisi yalnız sahte istemciyle test edildi; canlı yanıt şeması ve hız sınırları denenmedi.
- Roketfy/MaviAPI: iskelet, **kapalı**; hak teyidi ve şema yok (B1/B2).
- Rakip radarı/fiyat önerisi yalnız sentetik gözlemle test edildi.
- Reklam kalibrasyonu nedensellik kanıtlamaz; sipariş bazlı reklam eşlemesi yok (B16).
- Üretim: TLS, harici denetim deposu, ödeme, GitHub Actions, ekran okuyucu denetimi, bağımsız sızma testi **yapılmadı**.
- `api/main.py` hâlâ ~1100 satır; Streamlit ve React yan yana (kullanıcı onayı bekliyor).

## 8. Dış bağımlılıklar
Trendyol satıcı API anahtarı ve müşteri izni, Roketfy/MaviAPI yazılı hak teyidi ve kredi, alan adı/TLS, ödeme sağlayıcısı, hukuki görüş, harici denetim deposu — hepsi `BLOCKERS.md`'de öncelik sırasıyla.

## 9. Denetçiden beklenen çıktı
Bulguları **önem (kritik/yüksek/orta/düşük)**, **dosya:satır**, **tekrarlanabilir kanıt** (komut veya test) ile listeleyin; "doğrulanamadı" olanları ayrı işaretleyin. Yazarın raporlarındaki bir iddiayı çürütürseniz belirtin: `PRODUCT_AUDIT.md`, `FINAL_ACCEPTANCE_REPORT.md`.

---
Son güncelleme: 11 Aralık 2026 (gün sonu). En güncel anlık görüntü: `backups/audit-snapshot/20261210T220757Z/` (klasör adı UTC; öncekiler eskidir, yok sayın; denetimden önce `python -m scripts.audit_snapshot` ile yenileyin). Son doğrulama: pytest 270 geçti/4 atlandı; PostgreSQL, güvenlik, kalite, satış ve uçtan uca tarayıcı testleri geçti. Öncelikli denetim konusu: komisyon tabanı tutarsızlığı (§3).
