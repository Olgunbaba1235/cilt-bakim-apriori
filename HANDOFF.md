# Oturum 19 (14–18 Aralık 2026) — Final Release Gate tamamlandı (Antigravity)

**Durum:** Teknik sürüm kapısı (Final Release Gate) **TAMAMLANDI**. Tüm geçici test kapsayıcıları (`dermaai-vpstest-*`, `edge-proxy-caddy-1`, `ortaktest-web`, `dermaai-motor-v3test-*`) ve Docker Desktop temizce durduruldu; pilot (18020/5173) ve demo (18002/5174, PG 15461) kapalı bırakıldı. Diğer projelere (`TeklifFlow`, `AjanFlow`, `b2b-v22`), ana veritabanına ve verilere dokunulmadı; push/merge yapılmadı.

**Tamamlanan teknik işler ve düzeltmeler:**
1. **Docker güvenliği & imaj sertleştirme:** `Dockerfile` (`apt-get upgrade`, `setuptools>=78.1.1`, çalışma zamanı `pip` kaldırma), `frontend/Dockerfile` (`apk upgrade`, kullanılmayan `npm`/`corepack` temizliği), `dermaai-trendyol-engine/Dockerfile` (`apt-get upgrade`). Üç imaj yeniden derlendi ve sağlık kontrolleri doğrulandı (`dermaai-app:local` `/saglik` 200, `dermaai-motor-react:local` `/` 200, `dermaai-motor:local` 57/57 birim testi). Karantinadaki 864 eski ürün (`data/legacy`, `arsiv`) hiçbir imajda yok.
2. **Güvenlik taramaları:** Trivy `HIGH,CRITICAL` düzeltilebilir açık: `dermaai-app:local` **0**, `dermaai-motor-react:local` **0** (düzeltmesiz de **0**), `dermaai-motor:local` **0**; gizli sızıntı **0** (11 benzersiz düzeltmesiz Debian 13 HIGH CVE envanteri `FINAL_RELEASE_REPORT.md` içinde). Gitleaks iki repo **0**; `pip-audit` iki repo **0**; `npm audit` (tam + üretim) **0**.
3. **Ubuntu 24.04 VPS & ortak sunucu (`dermaai-vpstest-host`):** `kur.sh`, sıfır yayımlanan DermaAI portu, kaynak limitleri (`docker inspect`), ağ izolasyonu (`web` → `db`/`redis` engelli), gerçek istemci IP (Redis anahtarında `192.168.16.4`), paylaşımlı Caddy + izole ikinci uygulama (`ortaktest.localhost`, iki yönlü ağ izolasyonu, yükseltmede `/opt/edge` değişmedi), ODbL indirme/durdurma, `yedekle.sh`, `guncelle.sh` (başarılı yükseltme, bozuk derleme kesintisiz ret, sağlıksız açılışta otomatik geri alma), `geri-don.sh` (bozuk yedek reddi, sürüm dönüşü, `--yedek --evet` ile `dermaai_onceki_*` koruyarak geri yükleme) uçtan uca geçti.
4. **Docker yönetişim & motor `ENGINE_EXTERNAL_STOP` (`dermaai-motor-v3test`, `fixture` modu):** `yonetisim` birimi izinleri (`api`/`worker` yazılabilir, `motor` `:ro`), `kaynak-durdur trendyol_web` → `motor.STOP` (`motor` `stop_requested=true`, `running:healthy`, `tick` atlandı), `kaynak-ac` sonrası `motor.STOP` korunumu, `motor-durdurma-kaldir` ve React geçidi ODbL doğrulandı.
5. **PostgreSQL 16 + Redis 7.4 tam regresyon:** Tam `pytest` **480 geçti / 2 atlandı** + `tests/test_postgres.py` **1 geçti** + `qa_demo_env security-final` **1 geçti** (toplam **482/482**, sıfır hata); `check_native_postgres` (0016, motor V2 autosync, 100k p95 2,3 ms, soğuk geri yükleme 1191 dosya); `check_redis_recovery` (ortak kota, bellek baskısı, kesinti, AOF); son yama sonrası SQLite `pytest` (479 geçti / 4 atlandı + 1 yeni dağıtım testi = **483** toplam) ve `tsc --noEmit` temiz.
6. **Kalan tarayıcı kabul testleri:** `check-motor-catalog-journey.mjs` ve `check-commercial-demo.mjs` (1440/390 px, axe, 0 hata) geçti. `check-commercial-demo.mjs` 7 günden eski karantina arşivi için dürüst boş durum kontrolüyle güncellendi.
7. **Pilot & demo başlatma betikleri:** `frontend/run-pilot-api.ps1` eklendi; `scripts/pilot_env.py` şema doğrulaması (`--check`) ve ortam sızıntısı korumalarıyla güncellendi; `scripts/qa_demo_env.py` `--check` sonrası geçici PG'yi temiz kapatır; `frontend/run-demo-api.ps1 -Stop` eklendi. `run-pilot-api.ps1 -CheckOnly` (`pilot.db` 0016) ve `run-demo-api.ps1 -ClusterDir backups\codex-demo-1797103813061 -CheckOnly` (0016) geçti.
8. **Nihai belgeler:** `FINAL_RELEASE_REPORT.md`, `OWNER_ACTIONS.md`, `docs/VPS_KURULUM.md`, `HANDOFF.md`, `TASK_QUEUE.md`, `BLOCKERS.md`, `MASTER_PLAN.md` güncellendi.

**Kalan dış/sahip eylemleri:** `OWNER_ACTIONS.md` ve `BLOCKERS.md` (gerçek VPS/DNS/Let's Encrypt kurulumu, pilot müşteri ve hukuk, Trendyol yazılı izin, push/CI, harici denetim günlüğü, canlı ödeme).


# Oturum 18 (13 Aralık 2026) — kalan teknik eksikler; BELLEK YETMEDİĞİ İÇİN YARIDA (Claude Code)

**Durum:** Claude Code, bellek kritik azaldığı için Ubuntu kurulum sınamasını durdurdu. Kullanıcı istemeden yeniden başlatılmaz. **Pilot (18020/5173) ve demo (18002/5174, PostgreSQL 15461) KAPALI** (bellek açmak için oturumun başında durduruldu).

**Tamam (commit `4ba7939`, motor `c42623f`)**
- Gitleaks 8.30.1: iki depo, tüm geçmiş ve güncel dosyalar, sızıntı yok.
- `data/legacy` ve `arsiv` imaja ve sürüm paketine girmez; depoda/geçmişte korunur.
- `frontend/run-demo-api.ps1` güncel şemaya uyumlu (`qa_demo_env serve`, göç uygulamaz); mevcut kümede `-CheckOnly` geçti.
- Konteynerde motor durdurma işareti; proxy arkasında gerçek istemci IP'si; ODbL atıf + kopya indirme; `deploy/vps/`, `scripts/surum_paketi.sh`, `docs/VPS_KURULUM.md`.
- Testler: pytest 478 geçti / 4 atlandı (SQLite); motor 57/57; tsc temiz; ShellCheck temiz; birleşik Compose'da yayımlanan port yok.

**YAPILMADI**
1. İmajlar: yalnız `dermaai-web:4ba7939f4bc3` derlendi. Uygulama imajı, motor imajları (`dermaai-motor*`) ve `dermaai-app:local` derlenmedi; eski yerel imajlar hâlâ eski veriyi içeriyor.
2. VPS betiklerinin uçtan uca sınaması (kur/güncelle/yedek/geri dön).
3. Docker'da yönetişim, kaynak durdurma ve motor STOP doğrulaması.
4. `check-motor-catalog-journey`, `check-commercial-demo` (çalıştırıcı yazıldı, koşulmadı).
5. PostgreSQL+Redis tam paketi bu son değişikliklerle yeniden koşulmadı.

**Demo hesapları (silinmedi):** `dermaai_qa` içinde 13 Aralık'ta açılan altı sentetik hesap kimlik 4–9 (`@example.invalid`; 4: "Sentetik Demo Kontrol", 5: "Sentetik Faz 7", 6: "Faz 5 Test", 7–9: "Faz 4 demo testi"). Kimlik 1–3 önceki hesaplar; dokunulmadı.

**Sürdürme (boş bellek en az ~3 GB iken, sırayla):** `dermaai-vpstest-host` kapsayıcısı durduruldu (silinmedi), birimi `dermaai-vpstest-kok` duruyor: `docker start dermaai-vpstest-host`, sonra `/root/kurulum` içinde `kur.sh` yeniden (tekrar çalıştırmaya uygundur). Yeni commit varsa önce `surum_paketi.sh`.


# Oturum 17 (13 Aralık 2026) — V3: kaynak yönetişimi, açık veri kütüphanesi (Claude Code)

**Kullanıcı kararı:** V3 strateji düzeltmesi: ana pazar kaynağı Trendyol kalır, bağımsız motor korunur, Amazon/Hepsiburada işi yapılmaz, satıcı mağazası zorunlu değildir, mevcut özellikler kaldırılmaz.

**Yapıldı**
- Güvenli noktalar: uygulama `5585ac5` (V3 öncesi), motor deposu Git'e alındı (`6ae8a71`). Push yok.
- Kaynak kaydı ve fail-closed kapı (`dermaai/governance/`): lisans, koşul, otomatik erişim, ticari kullanım, saklama, alanlar, istek sınırı, son inceleme, durum. Kayıtta olmayan/incelenmemiş kaynak engellenir; kayıt güncellenince eski onay geçersizleşir.
- `python -m dermaai.cli kaynak-durum | kaynak-durdur <kod> <neden> | kaynak-ac <kod> | acik-veri-aktar <dosya>`. Trendyol durdurulunca bağımsız motora da `STOP` yazılır; `kaynak-ac` motoru başlatmaz.
- Open Beauty Facts içerik kütüphanesi (ayrı SQLite, ODbL atfı). Gerçek resmi dışa aktarım yüklendi: 53.896 ürün, 23.518 içerikli; `869` barkodlu yalnız 414.
- Arayüz: analiz ekranlarında kaynak/güncellik/kapsam/eksik satırı; "İçerik kütüphanesi" ve "Veri kaynakları ve haklar" sayfaları.
- Özellik bayrakları (`DERMAAI_KAPALI_OZELLIKLER`), kayıtlı haftalık rapor kapısı, KVKK dışa aktarımına müşteri verisi, Compose'a yönetişim ayarları ve `yonetisim` birimi.

**Davranış değişikliği:** Trendyol canlı toplama artık iki beyan daha ister: `DERMAAI_KAYNAK_TRENDYOL_WEB_SURUM` ve `..._ALANLAR` (bkz. `.env.example`). Canlı toplama KAPALI.

**Doğrulama:** ayrıntı `docs/CODEX_DENETIM_V3.md`. PostgreSQL 16 + Redis üzerinde 476 geçti / 2 atlandı; kısıtlı rol güvenlik testi ve soğuk geri yükleme geçti; motor 56/56; tsc/build temiz; dokuz tarayıcı betiği geçti.

**Çalışır bırakıldı:** pilot API 18020 + 5173, demo API 18002 + 5174 (yeni kodla yeniden başlatıldı), demo PostgreSQL 15461. Demo kütüphanesi: `data/acik_lisans/` (Git ve Docker dışında). Demo `dermaai_qa` içinde bugün toplam 6 sentetik hesap oluştu (tarayıcı betikleri çalışan demo API'sine kayıt açtı); silinmedi.

**Açık:** Docker imajı yeniden derlenmedi (yetki yok); `check-commercial-demo`, `check-motor-catalog-journey` koşulmadı; `gitleaks` yok; `frontend/run-demo-api.ps1` hâlâ eski. Dış engeller: `BLOCKERS.md` "V3".


# Oturum 16f (13 Aralık 2026) — V3 planı alındı (EKSİK), başlangıç denetimi (Claude Code)

- Kullanıcının "DERMAAI V3 — Ethical Data Intelligence Master Plan" metni 3. bölümde ("- K") kesik geldi. Kalanı gelene kadar V3 uygulaması BAŞLAMADI.
- Yeniden doğrulandı: uygulama pytest **458 geçti, 4 atlandı**; motor **56/56**; `tsc --noEmit` temiz; dört `/hazir` 200.
- Risk: uygulama deposunda 203 satır commit'siz değişiklik (HEAD `1b8bc81`); motor klasörü Git deposu değil.


# Oturum 16e (13 Aralık 2026) — pilot ve demo yeniden açıldı, demo ekranları tarayıcıda doğrulandı (Claude Code)

**Çalışıyor (bilerek açık bırakıldı):** pilot API http://127.0.0.1:18020 + arayüz 5173 (gerçek mod); demo API http://127.0.0.1:18002 + arayüz 5174; demo PostgreSQL 15461. Dört `/hazir` ucu: şema 0016. Kamu toplama `false`, motor otomatik aktarımı `false`.
**Demo veritabanı:** `backups/codex-demo-1797103813061` kümesindeki `dermaai_qa` (0016; 864 ürün). Göç uygulanmadı. Mevcut 3 kullanıcıya dokunulmadı; kontrol için 1 sentetik hesap eklendi (kuruluş "Sentetik Demo Kontrol", parola saklanmadı).
**ESKİ TALİMAT GEÇERSİZ:** `frontend/run-demo-api.ps1` ve Docker `dermaai_demo` güncel kodla uyumsuz (veritabanı 0005, betik 0009 bekliyor; 14 kullanıcı duruyor, dokunulmadı). `cilt-bakim-apriori-db-1`/`redis-1` yalnız inceleme için açıldı, sonra durduruldu; demo için gerekmiyor.

**Yeniden açma (depo kökünden, Docker gerekmez):**
1. `backups\faz7-pg16\bin\pg_ctl.exe -D backups\codex-demo-1797103813061\data -l backups\codex-demo-1797103813061\postgres.log -o "-p 15461 -h 127.0.0.1" -w start`
2. `.venv\Scripts\python.exe backups\codex-demo-1797103813061\start-demo-api.py` (18002)
3. `.venv\Scripts\python.exe -m scripts.pilot_env serve 18020`
4. `frontend`: ayrı kabuklarda `$env:DERMAAI_FRONTEND_API="http://127.0.0.1:18020"; npm run dev` (5173) ve `$env:DERMAAI_FRONTEND_ENV="demo"; npm run dev` (5174)

**Tarayıcıda doğrulandı (1440 px, demo):** katalog, veri görselleştirme, kategori analizi (+kategori ayrıntısı, ~2,6 sn), makine öğrenmesi (regresyon, korelasyon, Apriori, K-Means); bu ekranlarda API 4xx/sayfa hatası yok. Starter planı 3 bölge gösterdiği için 268 ürün kapsamda. Fiyat sapmaları "kayıt yok", zaman serisi "1 tarama, 4 gerekli". 5173 yalnız girişsiz görünümle denetlendi.
**Koşulmadı:** pytest, React build, mobil/axe (kod değişmedi); pilot hesabıyla giriş (parola bende yok).
**Not:** Docker Desktop açılınca TeklifFlow yığını ve `ajanflow-kopru-api-1` kendi yeniden başlatma politikalarıyla otomatik başladı; dokunulmadı. TeklifFlow API 8000 portunu tutuyor (DermaAI ana API'si de 8000 ister). Commit/push yok.


# Oturum 16d (13 Aralık 2026, gün sonu) — ortak kilit, Docker işletimi; TÜM DermaAI süreçleri DURDURULDU (Claude Code)

**Yapıldı (commit yok, push yok):**
- Toplayıcı kilidi artık Windows ↔ kapsayıcı arasında da geçerli: ortak klasörde kalp atışlı `lease.N` (`scraping/kilit.py` = motorun `lease.py` protokolü); her istekten önce doğrulanıyor. SQLite kilit dosyası kullanımı kalktı.
- `compose.motor-konteyner.yml`: motor healthcheck + `--wait-on-stop`, `yedek` hizmeti (`scripts/db_yedek.sh`, `.gitattributes` LF), ortak kilit bağlaması. Arayüz: yerel `compose.motor-react-yerel.yml` (http://localhost:5180), üretim `compose.react.yml` (HTTPS); `frontend/server.mjs` düz HTTP'yi yalnız döngü adresinde kabul ediyor. Panelde "Motor çalışmıyor" durumu.
- `scripts/motor_docker.ps1`: `account`, `backup`, `verify-backup`, `restore -File -Evet`, `autostart-install/remove`, `boot` eklendi.

**Doğrulandı:** tam pytest 458 geçti/4 atlandı (sonradan eklenen/güncellenen kilit+dağıtım testleri ayrıca 13/13); motor 56/56; React build; boş PostgreSQL'de alembic upgrade/check/downgrade; `-m postgres` 1; RLS/kalıcı silme 1; gerçek Redis dosyası 14; `check_native_postgres` (0016, soğuk geri yükleme). Geçici `dermaai-motor-kabul` yığınında (sonra birimleriyle silindi): kilit yarışı (235 alım, 0 ihlal), otomatik yeniden başlatma ve devralma, healthcheck, React masaüstü+mobil, HTTPS, yedek/prova/geri yükleme/bozuk yedek reddi/saklama, otomatik açılış görevi.

**KOŞULMADI:** `test_etl.py` PostgreSQL kilit testi; `check-market-journey`/diğer tarayıcı betiklerinin yeni koddan sonra tekrarı; `check-security-demo`; gizli taraması (gitleaks); `npm audit`; imaj içerik denetimi; motor testlerinin kilit değişikliğinden sonra imaj içinde tekrarı; gerçek bilgisayar/Docker yeniden başlatma.
**Belge borcu:** motor klasöründeki `DERMAAI_INTEGRATION.md`, `AUTOMATION_GUIDE.md`, `BLOCKERS.md` ve buradaki `BLOCKERS.md` (B-CX8) bu turdaki değişiklikleri HENÜZ yansıtmıyor (eski "dosya kilidi çalışmaz / React yok / zamanlı yedek yok" ifadeleri geçersiz). Codex denetim notu yazılmadı.

**Durum (kapatıldı):** pilot API 18020, pilot arayüzü 5173, demo PostgreSQL 15461 (`backups/codex-demo-1797103813061`), `cilt-bakim-apriori-db-1` ve `-redis-1` durduruldu. Demo 5174/18002 zaten kapalıydı. Zamanlanmış DermaAI görevi ve motor süreci yok. Veritabanları, birimler ve dosyalar silinmedi. TeklifFlow ve AjanFlow'a dokunulmadı.

**Yarın — ilk iş: demo ortamını 5174'te açmak (istendi, yapılmadı).**
1. `docker start cilt-bakim-apriori-db-1 cilt-bakim-apriori-redis-1`
2. `powershell -File frontend\run-demo-api.ps1` (API 18002, `dermaai_demo`; betik şema 0009 bekliyor — güncel ekranların bu şemayla açıldığı doğrulanmadı)
3. `cd frontend; $env:DERMAAI_FRONTEND_ENV="demo"; npm run dev` (5174) → katalog, grafikler, ML ekranları tarayıcıda denetlenecek.
**Pilot (gerçek veri) yeniden açma:** `.venv\Scripts\python.exe -m scripts.pilot_env serve 18020`; ayrı kabukta `cd frontend; $env:DERMAAI_FRONTEND_API="http://127.0.0.1:18020"; npm run dev` (5173). Demo değişkenlerini bu kabuğa taşımayın.


# Oturum 16c (13 Aralık 2026) — Docker yönetimi, tek toplayıcı koruması, pilot ayarları (Claude Code)

**Pilot:** `backups/pilot/.env.local` sonuna `DERMAAI_MOTOR_KLASOR`, `_MOD=live`, `_AUTOSYNC=false` eklendi (eski içerik aynen; yedek `.env.local.bak-20261213`). API ortam değişkeni verilmeden yeniden başlatıldı ve ayarları dosyadan aldı. http://127.0.0.1:18020 + http://127.0.0.1:5173.
**Docker (ana dağıtım):** `scripts/motor_docker.ps1 -Action start|stop|status|restart|resume|logs`; `compose.motor*.yml` artık ayrı `name:` ve `dermaai-motor-app:local` imajı; motor etiketi; işçide `init`; `tests/test_motor_docker.py`.
**ÖNEMLİ DÜZELTME:** Oturum 16b'de belgelenen `-p`siz compose komutu `cilt-bakim-apriori` projesine bağlanır, `cilt-bakim-apriori_pgdata` üzerinde migration çalıştırırdı. Komut çalıştırılmadı (testler `-p dermaai-motor-izole` ileydi); `name:` eklenerek kapatıldı.
**Doğrulandı (`dermaai-motor-kabul`, sonra birimleriyle silindi):** tek komut kurulum + roller; Windows görevi ve süreci varken start reddi; kapsayıcı çalışırken Windows turu ve görev kaydı reddi; restart yedeği + veri + STOP korunumu; resume; durdurma 2 sn. Tam pytest **449 geçti, 4 atlandı**; motor 45/45.
**Açık:** BLOCKERS B-CX8. Ana DB'ye 0016 uygulanmadı; canlı kapalı; kalıcı `dermaai-motor` yığını henüz kurulmadı (ilk `start` kullanıcıda). Commit/push yok.


# Oturum 16b (13 Aralık 2026) — pilot yeniden başlatma + Docker motor bağlantısı (Claude Code)

**Pilot (çalışır):** API http://127.0.0.1:18020 yeni kodla (`DERMAAI_MOTOR_KLASOR=C:\Users\dagde\dermaai-trendyol-engine`, `DERMAAI_MOTOR_MOD=live`, `DERMAAI_MOTOR_AUTOSYNC=false`; değişkenler yalnız sürece verildi, yeniden başlatırken tekrar verilmeli), arayüz http://127.0.0.1:5173. Önce yedek: `backups/pilot/pilot.db.bak-20261213-oncesi-restart`; kullanıcı/kuruluş/bağlantı/ödeme/tarama satırları aynı. Günlük: `backups/pilot/api-16*.log`.
**Docker:** `compose.motor-konteyner.yml` (motor kapsayıcıda, ortak kilit birimi), `compose.motor.yml` (motor Windows'ta, salt okunur bağlama + `acks/`; uygulama Trendyol toplayıcıları zorla kapalı), `Dockerfile` `/kilit` dizini. **Ölçüldü:** Windows ↔ kapsayıcı dosya kilidi ÇALIŞMIYOR.
**Doğrulandı (izole proje `dermaai-motor-izole`, sonra birim ve imajlarıyla silindi):** 0016'ya migration; üretimde sentetik reddi; 13 satır manifestli aktarım; tekrar yok; işçi döngüsü ikinci paketi kendisi aktardı; onaylar; API salt okunur; kilit iki yönde; `compose.motor.yml` yazma sınırları. Panel 1280 + 390 px (Docker yığını ve pilot DB KOPYASI). Motor 40/40; React build.
**Açık:** pilot hesabıyla (gerçek parola) oturum açılmadı — panel kopyada doğrulandı; gerçek izinli veri yok; canlı kapalı; ana DB'ye dokunulmadı. Commit/push yok.


# Oturum 16 (13 Aralık 2026) — Trendyol motoru V2 bağlantısı (Claude Code)

**Yeni/değişen:** `services/motor_durum.py` (status.json → süzülmüş `motor_dosya`), `scraping/kilit.py` (motorla ortak toplayıcı kilidi), `services/motor_aktarim.py` (manifest doğrulaması, aynı tur/aynı içerik tekrar koruması, PG danışma kilidi, commit sonrası `acks/`, üretimde sentetik reddi, arşivlenen turu geçme), `scraping/zamanlayici.py` (motor canlı kaynakken/ACCESS_STOP varken Trendyol atlanır), `services/collection.py` (kamu taraması da kilitli), `cli.py` worker döngüsünde otomatik motor aktarımı (`DERMAAI_MOTOR_AUTOSYNC`), `/pazar/toplayici-durumu` → `motor_dosya`, React `engine-status.tsx` paneli, `check_native_postgres.check_motor_v2_autosync`, `check-market-journey.mjs` panel adımı, `tests/test_motor_v2.py` + `tests/fixtures/motor/v2/` (motorun gerçek sentetik çıktısı; `.gitattributes -text` bayt özetlerini korur), `test_motor_aktarim.py` yardımcıya manifest eklendi.
**Doğrulandı:** tam pytest **445 geçti, 4 atlandı**; React build; `check_native_postgres` (V2 manifest + iki eşzamanlı aktarıcı + onay; şema 0016; soğuk geri yükleme); geçici PostgreSQL'de motor/teklif/zamanlayıcı testleri 59 geçti; `check-market-journey.mjs` (`MI_EXPECT_ENGINE=1`, 1440+390, axe, konsol hatasız); motor kendi testleri 40/40. Hepsi sentetik.
**Açık:** gerçek izinli çıktı yok; canlı kapalı; ana DB'ye 0016 uygulanmadı (B14); pilot API (18020) eski kodla çalışıyor, yeni panel için yeniden başlatılmalı; Docker'da motor klasörü/kilit bağlanmadı; `check-quality-demo`, `check-sales-tools`, `security-final` bu turda koşulmadı.
**Süreçler:** 18041 (mi_preview) ve 5175 (Vite) açıp DURDURDUM; 18020/5173 pilotuna dokunmadım. Commit/push yok.


# Oturum 15d (13 Aralık 2026) — kardeş varyantlar, fırsat/ratingCount, hedonik fiyat, CSV paritesi (Claude Code)

**Teknik (gerçek veri gerektirmeyen) — TAMAM:**
1. **Kardeş varyantlar:** `pricing.kardes_varyantlar` + `urun_detay` (`varyant`, `kardes_varyantlar`); React "Aynı ürünün diğer varyantları" paneli. Fiyatlar birleştirilmez. Birim + tarayıcı testli.
2. **Fırsat skoru ratingCount yokken:** `urun_firsat_skoru`/`kategori_firsat_skoru` boş döner (ilgi bileşeni uydurulmaz, reviewCount'a düşülmez); `alan_kapsami.firsat.calisir=False`; Fırsatlar sayfasında açık bildirim. Test: ratingCount gelince skor üretilir, benzerlik gibi ilgisiz analizler engellenmez.
3. **Alternatif regresyon (hedef DEĞİŞMEDİ):** `regression.hedonik_fiyat` (log(fiyat) ~ kategori+marka+bölge+puan+miktar; ürün ailesine göre gruplu CV, taban model; indirim/liste fiyatı sızıntı olmasın diye dışarıda). Yalnız ilgi regresyonu ratingCount yüzünden "yetersiz" ise `yz_analizi` sonucuna `hedonik_fiyat` eklenir; ML sayfasında ayrı panel; mevcut hedefin yerine geçmez. Testler: sinyal varken taban model aşılır, sinyal yokken R² uydurulmaz, az veride reddeder. `degerlendir` ratingCount kontrolü `ozellik_tablosu` öncesine alındı (aksi hâlde `indirim_orani` KeyError).
4. **ratingCount veri sözleşmesi:** Motor v1 çıktısı (`parse_catalog.py`) ratingCount ALANI VERMEZ; yalnız `yorum_sayisi` (schema.org `reviewCount`). Köprü: satırda isteğe bağlı `degerlendirme_sayisi` (negatif olmayan tamsayı; bool/float/str/negatif reddedilir) varsa YALNIZ o `puan_sayisi` olur; yoksa None. Aktarım yanıtında `rating_count_satir`/`review_count_satir`. Test: ratingCount=500 ile reviewCount=2 karışmadı.
5. **Streamlit son denetim:** önceki "eski kodda CSV yok" bulgusu yanlıştı (`pages/` taranmamıştı). `pages/1_Kategori_Analizi.py` ve `pages/2_Analiz.py` birer `download_button` içeriyordu → `DataTable csvName` ile "CSV indir" (BOM'lu UTF-8, `= + - @` kaçışı) Apriori ve kategori popüler ürünler tablolarına eklendi; `docs/STREAMLIT_TASIMA.md` düzeltildi.
**Doğrulama:** tam pytest **429 geçti, 4 atlandı**; izole PostgreSQL 16 (geçici küme 15533, durduruldu): motor/teklif/ML/fiyat/zamanlayıcı 90 + API/UI/DB servisleri/güvenlik-izolasyon/pazar 70 test geçti; `check_native_postgres` geçti (şema 0016, motor yazma yolu, p95 3,0 ms, soğuk geri yükleme); `qa_demo_env security-final` geçti; React build; `check-motor-catalog-journey` (1440+390, axe, konsol hatasız; kardeş varyant + kategori CSV indirme + ML bildirimi) geçti. Tarayıcı DB'si: sentetik `backups/qa-r/r.db`; süreçler durduruldu.
**GERÇEK VERİ/DIŞ KARAR GEREKTİRENLER (teknik görevlerden ayrı):** gerçek izinli Trendyol motor çıktısı (B-CX1/B-MP1); ratingCount kaynağı (B-CX5: motor v1 vermiyor → motor sözleşmesine eklenmeli ya da MaviAPI/izinli kaynak); 0016'nın ana DB'ye uygulanması (B14, yasak/onaysız); teklif tablosuna `source` sütunu (şema değişikliği; ana DB göçü gerekir); ürün görseli kararı (B-V1); pilot hesabıyla oturum (parola kullanıcıda).
**Pilot (çalışır):** API http://127.0.0.1:18020 (yeni kodla yeniden başlatıldı, `/hazir` şema 0016), arayüz http://127.0.0.1:5173 (gerçek mod). Commit/push yok.


# Oturum 15c (12 Aralık 2026) — Pilot DB 0016, varyantlı katalog, ratingCount sınırlaması, varyant alarmı (Claude Code)

**Pilot DB (kullanıcı onaylı, yalnız `backups/pilot/pilot.db`):** hedef doğrulandı (1 kullanıcı/1 kuruluş/1 Trendyol bağlantısı/1 ödeme talebi; `alembic_version` yoktu, şema 0013 ile sütun düzeyinde BİREBİR eşleşti) → tutarlı SQLite `backup()` yedeği `backups/pilot/pilot.db.bak-20261212-oncesi-0016` (integrity ok, geçici dosyaya geri yükleme testi + tablo sayıları eşit) → pilot API durduruldu → `alembic stamp 0013` + `upgrade head` → 0016. Sonrası: integrity ok, sayılar aynı, 11 `market_*` tablosu eklendi, `sema_surumu=0016`. Geri alma: pilot API'yi durdur, yedeği `pilot.db` üzerine kopyala.
**Yeni/değişen:** `ml/kapsam.py` (`alan_kapsami`; `analiz_izi` çıktısına `alan_kapsami` eklendi → `/analiz/yz` ve `/analiz/danisman`); `segmentation.py` ve `anomaly.py` ratingCount hiç yoksa fiyat+puanla çalışır, `regression.py` açık gerekçeyle sınırlanır (reviewCount KULLANILMAZ; `yorum_sayisini_degerlendirme_say` seçeneği koddan KALDIRILDI); `processing/normalize.py` ortalama puanı `totalCount` yoksa da alır (sayı 0 ise almaz); `motor_aktarim.katalog_urun_id` (varyantlı satır için 10^15+48 bit özet, `grup_id`=Trendyol ürün kimliği; varyantsız: ürün kimliği); `pazar_teklif.kataloga_aktar` varyantları ayrı kataloğa ekler, fiyatsız (çok satıcılı/TRY dışı) varyantları `dislanan` olarak raporlar, sentetiği dışlar, terfi sonrası kuruluş alarmlarını değerlendirir (önceden bu yolda alarm değerlendirilmiyordu), `zaman` parametresi; teklif satırlarında `katalog_urun_id`; `ml/regression.py` tam Spearman korelasyon matrisi (`korelasyon_matrisi`) + React ısı haritası (`Heatmap signed/digits`); ML sayfasında "Eksik alan: ratingCount" bildirimi ve analiz bazlı kapsam listesi; teklif ayrıntısında "Ürün kataloğunda aç".
**Karar (alarm modeli):** yeni tablo AÇILMADI. Mevcut kuruluş-kapsamlı RLS'li `price_alerts` varyant katalog kimliğiyle çalışır (varyant = katalog ürünü); test: yalnız F2-L alarmı tetiklenir, kardeş varyant ve başka kuruluş etkilenmez.
**Doğrulandı:** tam pytest **424 geçti, 4 atlandı**; `check_native_postgres` (şema 0016, motor yazma yolu, p95 1,3 ms, soğuk geri yükleme); `qa_demo_env security-final` geçti; React build; tarayıcı (1440+390, axe, konsol hatası yok): yeni `check-motor-catalog-journey.mjs` (teklif→varyant→katalog→ürün detayı→ML bildirimi→danışman), `check-market-journey`, `check-offers-journey` (gerçek + demo), `check-quality-demo` (19 rota×3), `check-sales-tools`. Streamlit parite: tam korelasyon matrisi eksikti, eklendi; "apriori CSV indirme" eski kodda YOKTU (boşluk değil).
**Açık/doğrulanmadı:** gerçek Trendyol çıktısı yok (B-CX1); ratingCount kaynağı yok (B-CX5; yalnız hedefe bağlı regresyon/fırsat ilgi bileşeni sınırlı); 0016 ana DB'ye uygulanmadı (B14); ürün detayında kardeş varyant listesi yok (`grup_id` ile eklenebilir); motor/teklif tablosunda `source` sütunu yok (kaynak `__motor` meta verisinde); test DB'lerinde "authorized_live" etiketi yalnız izole testtir, gerçek izin değil; `check-quality-demo` SQLite demo ortamında koşuldu (PG kümesi 15461/18002 başkasına ait görünüyor, dokunulmadı).
**Pilot (çalışır):** API http://127.0.0.1:18020 (PID bu turda başlatıldı, `pilot_env serve`), arayüz http://127.0.0.1:5173 (gerçek mod). Pilot hesabıyla oturum açılmadı (parola bende yok). Başlattığım diğer tüm süreçler durduruldu. Commit/push yok.


# Oturum 15b (12 Aralık 2026) — MP5: motor tekliflerinin analiz ekranlarına bağlanması (Claude Code)

**Yeni:** `dermaai/services/teklif_analiz.py` (ürün→varyant→satıcı gruplama, kategori/alt kategori + marka/rakip özeti, fiyat değişimleri [SQL pencere işlevi, gelecek tarihli gözlem dışlanır], içgörü kartları); API `GET /pazar/teklifler`, `/pazar/teklifler/{urun_id}`, `/pazar/teklif-analizi` (`mod=gercek|demo`); React `frontend/src/offers.tsx` + rota `/teklifler` ("Trendyol teklifleri"); `check_native_postgres.check_motor_write_path`; tarayıcı betiği `check-offers-journey.mjs`; `check-quality-demo` rota listesine `/teklifler`, kaynak adresi `DERMAAI_PREVIEW_ORIGIN` ile ayarlanabilir; testler `tests/test_teklif_analiz.py` (5).
**Karar:** Motor teklifleri analiz kataloğuna (`Urun`/`UrunAnlik`, demo=karantina arşivi) KARIŞTIRILMADI: sentetik çıktı demo arşivinin yerini alırdı. Ayrı "Teklifler" katmanı: demo modu = yalnız sentetik (test), gerçek mod = yalnız izinli canlı etiketli teklifler. Varyantlar ayrı satır; çok satıcıda ürün fiyatı seçilmez; `yorum_sayisi` (reviewCount) ve `degerlendirme_sayisi` (ratingCount) ayrı gösterilir ve eşlenmez. Katalog köprüsü sentetik/çok varyantlıyı dışlamaya devam eder.
**Doğrulandı:** tam pytest (son tam koşu 421 geçti + 1 hata düzeltildi; sonra teklif+motor 33 geçti), React build; `check_native_postgres` (şema 0016, 0016→0013→head, worker yazar/API reddedilir, idempotans, SKU'lar ezilmez, p95 2,1 ms, soğuk geri yükleme); `qa_demo_env security-final` 1 geçti; `check-sales-tools` geçti; `check-quality-demo` geçti (kendi izole SQLite demo ortamım: 19 rota×3 görünüm, `/teklifler` dahil); `check-offers-journey` demo + gerçek mod (1440/390, axe, konsol hatası yok; gerçek modda sentetik veri GÖRÜNMEZ); `check-market-journey` geçti.
**Pilot:** bu turda yeniden başlatıldı (yalnız `pilot_env serve 18020` ve gerçek mod Vite 5173 durdurulup başlatıldı): API http://127.0.0.1:18020, arayüz http://127.0.0.1:5173 (gerçek mod). Misafir görünümü tarayıcıda doğrulandı. Pilot DB (`backups/pilot/pilot.db`) pazar tablolarını (0014–0016) İÇERMEZ; şemasına dokunulmadı, uçlar boş durum döner. Pilot hesabıyla oturum açılmadı (parola bende yok).
**Doğrulanmadı / açık:** gerçek Trendyol çıktısı yok (B-MP1/B-CX1); 0016 ana DB'ye uygulanmadı (B14); ML hedefi (ratingCount) motor çıktısında yok → ML/danışman teklif katmanında çalışmaz, yalnız `icgoruler` kartları var (analiz kataloğu üzerinden ML değişmedi); fiyat değişim bildirimi platform düzeyi bir akış (kuruluş bazlı alarm tablosu teklif kimliğine bağlanmadı: şema kararı); başka kişilere ait görünen süreçler (5184 Vite, 18031 API, 18002/15461 QA demo) DOKUNULMADI; `check-quality-demo` için kendi 18041/5194 sürecimi durdurdum, 5174/5175/18030 de kapalı. Commit/push yok.
**Sıradaki:** alarmları teklif düzeyine bağlama (şema kararı), ML için ratingCount kaynağı, gerçek izinli örnek HTML kabulü, pilot DB'ye 0014–0016 (yalnız kullanıcı onayıyla). Komutlar: `python -m pytest tests/test_teklif_analiz.py tests/test_motor_aktarim.py`; `DERMAAI_FRONTEND_PORT=5175 DERMAAI_FRONTEND_ENV=demo ... npm run dev` + `node scripts/check-offers-journey.mjs`.


# Oturum 15 (12 Aralık 2026) — Codex Trendyol motoru entegrasyonu (Claude Code)

**Aktif geliştirici:** Claude Code. Codex'in bağımsız motoru `C:\Users\dagde\dermaai-trendyol-engine` (README/DERMAAI_INTEGRATION/HANDOFF/BLOCKERS okundu; motor kodu DEĞİŞTİRİLMEDİ, yeniden yazılmadı). Sınır: motor ayrı süreç; DermaAI yalnız `products.json|csv|parquet` + salt-okunur `catalog.sqlite3 jobs` okur. Ağ isteği yok.
**Yeni:** `dermaai/services/motor_aktarim.py` (doğrulama, JSON/CSV/Parquet tutarlılığı, dönüştürme, `aktar`, `dosyadan_aktar`, `klasorden_aktar`, `durum`); model `PazarAktarimKaydi` (`market_import_batches`) + migration `0016_motor_aktarim_defteri.py` + `runtime_roles` (API SELECT; worker SELECT/INSERT); CLI `motor-import`, `motor-aktar`; `pazar_teklif.kontrol_merkezi` → `motor` bölümü; React kontrol merkezi "Bağımsız Trendyol motoru aktarımı" paneli; `tests/test_motor_aktarim.py` (25 test) + `tests/fixtures/motor/tur_ornek/` (motorun sentetik çıktısı); `check_native_postgres` (0016, rol ve çift-parti 23505); `check-market-journey.mjs` motor paneli adımı; sürüm betikleri 0016.
**Kararlar:** (1) Teklif anahtarı varyantlıda `ürün:varyant` (şema değişmeden SKU'lar ezilmez); katalog köprüsü çok varyantlı ürünü ve `synthetic` kaynağı DIŞLAR (ürün düzeyi fiyat seçilmez, sentetik gerçek kataloğa girmez). (2) Satıcı teklifleri teklif içinde ayrı liste (`__satici_teklifleri`); çok satıcıda ürün fiyatı boş kalır. (3) İdempotans: defter (platform, kaynak, tur, dosya özeti) tekil; satır düzeyinde eski/aynı zamanlı gözlem atlanır (son_gorulme geri gitmez); fiyat geçmişi yalnız değişimde. (4) `authorized_live` etiketi izin kanıtı değil: `izin_durumu` açık değilse parti reddedilir; `synthetic` yalnız `sentetik_izinli`/`DERMAAI_MOTOR_SENTETIK_IZIN` ile. (5) `yorum_sayisi` (reviewCount) varsayılan olarak `degerlendirme_sayisi`'na EŞLENMEZ (ratingCount farklı); ML uyumu testinde bayrakla eşlendi. (6) Yorum metni/yazar/ham HTML aktarılmaz; TRY dışı fiyat aktarılmaz (inceleme kuyruğu). (7) Otomatik aktarım varsayılan KAPALI: `DERMAAI_MOTOR_AUTOSYNC`, `DERMAAI_MOTOR_KLASOR`, `DERMAAI_MOTOR_MOD` (fixture|live), `DERMAAI_MOTOR_LIMITED_KABUL`; yalnız `completed` turlar, tur kimliği 32 hex, `.partial`/başarı kaydı olmayan klasör kabul edilmez.
**Doğrulandı:** tam pytest **414 geçti, 4 atlandı**; React build; `check_native_postgres` (şema 0016, rol izinleri, çift parti reddi, soğuk geri yükleme 1190 dosya, p95 3,5 ms); `check-market-journey.mjs` (1440+390 px, axe, motor paneli, sentetik) geçti. Motor kendi testi (13/13) Codex'te geçmişti, bu turda yeniden koşulmadı.
**Doğrulanmadı / açık:** gerçek Trendyol çıktısı yok (yazılı izin yok → B-MP1/B-MI); migration 0016 ana DB'ye UYGULANMADI (B14); toplayıcı/motor yazma yolu PostgreSQL üzerinde çalıştırılmadı (yalnız SQLite + PG şema/rol); React katalog/kategori/karşılaştırma ekranları analiz kataloğunu (`Urun`) okur, motor teklifleri yalnız kontrol merkezinde ve `/pazar/*` uçlarında görünür (sentetik zaten kataloğa girmez); ürün görseli (`gorsel_url`) `__motor` içinde saklanır, arayüzde gösterilmez (kullanım hakkı kararı B-V1); motor Windows zamanlayıcısı kurulmadı; `check-quality-demo`, `check-sales-tools`, `security-final` koşulmadı.
**Süreçler:** başlattığım 18030 (mi_preview) ve 5173 (Vite) PID ile DURDURULDU. Önizleme DB'si `backups/mi-qa/mi.db` yalnız sentetik; motor partisi eklendi (`motor_hazirla.py`). Commit/push yok.
**Sıradaki:** motor teklifi → kanonik ürün eşleştirme sonrası React platform karşılaştırma sayfası (MP5); motor+MaviAPI teklif verisini ML'e bağlama (MP6); gerçek izinli örnek HTML ile motor ayrıştırıcısı kabulü; PG üzerinde `motor_aktarim.aktar` doğrulaması. Komutlar: `python -m dermaai.cli motor-import tests/fixtures/motor/tur_ornek/products.json --sentetik` (yalnız izole test DB'si); `python -m dermaai.cli motor-aktar`.


# Oturum 14 (12 Aralık 2026) — Devralma, parite, kontrol merkezi, PG ve tarayıcı doğrulaması (Claude Code)

**Aktif geliştirici:** Claude Code. **Doğrulandı:** tam pytest **389 geçti, 4 atlandı** (PG/Redis ortam testleri); React build; `check_native_postgres` (şema 0015, geri alma 0015→0013→head, roller, RLS, soğuk geri yükleme); tarayıcı `check-market-journey.mjs` + `check-market-intel.mjs` (sentetik, 1440/390 px, axe).
**Yeni/değişen:** `docs/STREAMLIT_TASIMA.md`; `ml/regression.py` (korelasyon), `analytics/pricing.py` (`fiyat_ozeti`, ürün özellikleri), migration `0015_toplama_tur_kaydi.py` + model `PazarTurKaydi` + `runtime_roles` (API SELECT, worker SELECT/INSERT), `scraping/zamanlayici.py` (tur kaydı), `services/pazar_teklif.kontrol_merkezi`, `/pazar/toplayici-durumu`; React `pages.tsx` (favori anahtarı, korelasyon, ısı haritası, kontrol merkezi), `product-detail.tsx`, `components/analytics.tsx` (`Heatmap`); sürüm 0015: `check_native_postgres.py`, `e2e_smoke.py`, `check-quality-demo.mjs` (öteki betikler 0015'i de kabul eder). Yeni testler: `test_fiyat_ozeti.py`, zamanlayıcı +2, ML +1.
**Mimari kararlar:** yalnız Trendyol; Amazon/Hepsiburada kodu korunur, genişletilmez. Tur kaydı yalnız fiilen çalışan/engelle duran turlar için yazılır. Fiyat değişimi geçmiş yoksa `None` (uydurulmaz).
**Doğrulanmadı / açık:** migration 0015 ana DB'ye UYGULANMADI (B14); ürün görseli/açıklaması veri modelinde yok; korelasyon tablosu tarayıcıda yalnız yetersiz-veri yolunda görüldü (sentetik veri); canlı Trendyol toplama izin yok (B-MI, B-MP1) → kapalı; PG üzerinde toplayıcı yazma yolu çalıştırılmadı; `check-quality-demo`, `check-sales-tools`, `security-final` bu turda koşulmadı. Mevcut `backups/mi-qa/mi.db` Alembic'siz oluşturulmuştu; yeni tablo için `create_all` ile tamamlandı (veri silinmedi).
**Süreçler:** başlattığım 18030 (mi_preview API) ve 5173 (Vite) DURDURULDU. Commit/push yok.
**Sıradaki:** TASK_QUEUE "Oturum 14" sonu (R4, R10, MP5/MP6, görsel/açıklama şeması). Komutlar: `python -m scripts.mi_preview serve 18030`; `cd frontend; $env:DERMAAI_FRONTEND_API='http://127.0.0.1:18030'; npm run dev`; `$env:MI_PREVIEW_PASSWORD_FILE='../backups/mi-qa/pw.txt'; node scripts/check-market-journey.mjs`; `python -m scripts.check_native_postgres backups/faz7-pg16/bin`.

# Oturum 13 (11 Aralık 2026) — Çok platformlu toplama motoru

**Doğrulandı:** tam pytest **383 geçti, 4 atlandı** (yeni: 57 `test_scraping_*`). Her şey sentetik/kayıtlı örnek; gerçek sayfa veya canlı istek YOK (yalnız 3 robots.txt GET'i). PostgreSQL 0014, tarayıcı/React doğrulaması yapılmadı.
**Yeni:** `dermaai/scraping/` (html, model, adaptor, 3 adaptör, izin, motor, eslestirme, zamanlayici), `services/pazar_teklif.py`, `api/platform_router.py`, migration 0014 (+`runtime_roles.ACCESS`, sürüm denetimleri 0014'e çekildi), CLI `scrape-*`, `docs/KAYNAK_IZIN_DENETIMI.md`.
**Dikkat:** paralel bir oturum aynı dosyalara (`pazar_teklif.py`, `trendyol.py`, `main.py`, `pages.tsx`, `test_trendyol_scraper_ve_analitik.py`) Trendyol-öncelikli eklemeler yaptı; testler birlikte geçti. Commit/push yok, ana DB'ye dokunulmadı.
**Açık:** React platform sayfası, ML bağlama (MP6), gerçek veri (B-MP1..4). Sonraki: MP5 React, MP6.

# Oturum 12 (11 Aralık 2026) — Araştırma güdümlü geliştirme (R5, R3, R6, R9)

**Doğrulandı (bu oturumda çalıştırıldı):** tam pytest **294 geçti, 4 atlandı**; `check_native_postgres` (izole PG: şema 0013, RLS, olay günlüğü değiştirilemez/silinemez, eşzamanlı tekil kısıt, soğuk geri yükleme); `qa_demo_env security-final` 1 geçti; SQLite migration 0013→0012→0013; React build; tarayıcı: `check-sales-tools.mjs`, `check-action-manager.mjs`, `check-quality-demo.mjs` (izole PG demo, 18 rota × 3 görünüm + karşılaştırma), `check-e2e-customer.mjs` — hepsi geçti. Hepsi sentetik/izole; gerçek müşteri verisiyle doğrulama YOK. PG tarafında migration geri alma (downgrade) çalıştırılmadı (yalnız SQLite).
**Yeni:** R5 aksiyon yönetimi (0013 `seller_actions`, `seller_action_events`; durum/not/öncelik/uygulama tarihi/önce-sonra gözlemi, nedensel iddia yok); R3 gelir-gider dökümü + kâr köprüsü + genel gider dağıtımı (doğrudan katkı ile ayrı); R6 sabit iş soruları; R9 ürün karşılaştırma. Kod/test kanıtları TASK_QUEUE.md'de.
**Araştırma:** Sellerboard yardım (3) ve Spate (4 sayfa) birincil okundu; Helium 10 KB 403 verdi (B-R4); videolar izlenmedi.
**Dikkat:** `scripts/qa_demo_env start` için eski `backups/qa-demo` klasörü silinmeden `backups/qa-demo-prev-*` olarak yeniden adlandırıldı (silme yapılmadı; elle temizlenebilir). Başlattığım tüm süreçler (5173/5184/18002/18010/18011) durduruldu. Ana DB'ye migration uygulanmadı; push/commit yok.
**Açık:** R3b, R4, R5b (haftalık rapor), R7, R8, R10, R11, R12, 8h, 8k; BLOCKERS B-R1..B-R4. **Sonraki görev:** R3b veya R10.

# Oturum 11 (11 Aralık 2026) — kapanış maddeleri + küresel araştırma

- Doğrulandı: tam pytest **277 geçti, 4 atlandı**; `qa_demo_env security-final` geçti; `check-sales-tools.mjs` geçti. `check-quality-demo.mjs` bu turda YENİDEN ÇALIŞTIRILMADI (önceki geçiş denetim düzeltmelerinden öncesine ait).
- Kod: Türkiye günü (UTC+3) `demand.yerel_gun` (demand/sku_actions/ad_calibration); `/satis/aktar` gövdesi 60 sn zaman sınırıyla yuva dışında okunur, yuva yalnız işlem için alınır (429 testli); danışman aksiyon önbelleği (30 sn, kuruluş anahtarlı, yazma/aktarım/senkronda geçersiz, plan yetkisi her çağrıda); `tests/conftest.py` önbelleği her testte temizler.
- Belgeler: GLOBAL_BENCHMARK, VIDEO_RESEARCH (video İZLENMEDİ), FEATURE_GAP_MATRIX, CUSTOMER_PAIN_POINTS, UI_UX_BENCHMARK (tasarım referansı İNCELENMEDİ). Araştırma yalnız arama özetleriyle yapıldı (ikincil kaynak).
- Açık: TASK_QUEUE R1–R8, 8h, 8k; BLOCKERS B-R1..B-R3. Gerçek veri doğrulaması yok. Hiçbir şey commit/push edilmedi, ana DB'ye dokunulmadı.

# DermaAI oturum devri

## Onuncu oturum (11 Aralık 2026): bağımsız denetim ve düzeltmeler

`INDEPENDENT_AUDIT_REPORT.md` (14 bulgu; 1 kritik, 4 yüksek). Düzeltilenler: `seller_file` tarama sızıntısı (`SATICI_TARAMA_KAYNAKLARI`), CSV `1.234`/`0,15` belirsizliği, kaynaklar arası çift sipariş, `kdv=0`, okuma sınırı, küçük df t tablosu; mutabakat varsayılanı KDV hariç + "komisyona KDV ekle" seçeneği (API/UI). Doğrulandı: pytest 274/4 atlandı, `check_native_postgres`, React derleme, `check-e2e-customer.mjs`. Yeniden koşulmadı: `security-final`, `check-quality-demo.mjs`, `check-sales-tools.mjs`. Açık: komisyon tabanı (gerçek hakediş), danışman önbelleği, yükleme semaforu, B1–B14, B16. Bu denetim yazarla aynı model ailesindendir; dış denetimin yerine geçmez. Commit/push yok.

## Dokuzuncu oturum (11 Aralık 2026): mühendislik kapanışı

Doğrulandı (izole): pytest **270/4 atlandı**; `check_native_postgres`, `qa_demo_env security-final`, `check-quality-demo.mjs`, `check-sales-tools.mjs`, `check-e2e-customer.mjs`, React derleme. Gerçek dış API yok. `backups/qa-demo` yeniden oluşturulup durduruldu (elle silinebilir).
- Yeni: `analytics/reconciliation.py`, `services/seller_import.py`, `/satis/aktar` + `/satis/sablon/{tur}` (satis_router), `frontend/src/data-import.tsx`, `advisor.aksiyon_icgoruleri` (+analysis.danisman), `scripts/e2e_customer_env.py`, `scripts/audit_snapshot.py`, `INDEPENDENT_AUDIT_GUIDE.md`, `PRODUCT_AUDIT.md` güncellendi.
- Bağımsız denetçi için: `python -m scripts.audit_snapshot` (izlenen fark + izlenmeyen dosyalar; indeksi değiştirmez).
- Açık: komisyon tabanı tutarsızlığı (kâr modeli KDV hariç ↔ mutabakat varsayılanı KDV dahil); B1–B14, B16. Commit/push yok.

## Sekizinci oturum (11 Aralık 2026): nihai teknik doğrulama + ürün denetimi + pilot belgeleri

Doğrulandı (izole): tam pytest **258 geçti, 4 atlandı**; `check_native_postgres`; `qa_demo_env security-final`; yeni QA kümesi + TLS Vite ile `check-quality-demo.mjs`; `check-sales-tools.mjs`; React derlemesi. Tümü sentetik/sahte istemci; gerçek bağlantı testi yok. Süreçler durduruldu (`qa_demo_env stop`; `backups/qa-demo` elle silinebilir).
- Yeni: `PRODUCT_AUDIT.md`, `PILOT_CUSTOMER_PLAN.md`, `CUSTOMER_ONBOARDING.md`, `DEMO_SCRIPT.md`, `PRODUCTION_CHECKLIST.md`; `GERCEK_VERI_KONTROL_LISTESI.md` uygulama rehberiyle genişletildi; BLOCKERS sonuna öncelikli kullanıcı işleri; FINAL_ACCEPTANCE_REPORT güncellendi.
- Test: `test_yeni_satici_bos_durumda_sonraki_adimi_gorur` (guvenlik_izolasyon). Tarayıcıda uçtan uca "kayıt→rapor" tek akış olarak koşulmadı: parçalar ayrı testlerle (API boş durum, zincir testi, 3 sayfa tarayıcı) kapsanıyor.
- Açık: B1–B14, B16. Commit/push yok.

## Yedinci oturum (11 Aralık 2026): kalibrasyon, entegrasyon denetimi, gerçek veri hazırlığı

Doğrulandı: tam pytest **257 geçti, 4 atlandı**; React derlemesi; `check-sales-tools.mjs` (1440/390 px, axe; yeni bağlantı formu ve ilk-açılış yönlendirmesi dahil) geçti. Bu oturumda ÇALIŞTIRILMAYAN: `check_native_postgres`, `qa_demo_env security-final`, `check-quality-demo.mjs` (son geçişleri altıncı oturumda; sonradan yalnız analitik/React/servis değişti, tekrar koşulmalı).
- `analytics/ad_calibration.py`: ROAS/β veriden kalibrasyonu (haftalık OLS, %95 GA, MAD aykırı, expanding-window doğrulama; yetersizse "Varsayım" etiketi). UI'da Model sütunu + tahmin↔gerçekleşen tablosu.
- Entegrasyon: `weekly_reports.hazirla` katalog taraması olmadan da güncel satıcı verisinden rapor üretir (`builder.satici_raporu`); veri yoksa rapor üretilmez. `tests/test_entegrasyon_zinciri.py` toplama→işleme→kâr→talep→kalibrasyon→aksiyon→rapor zincirini doğrular.
- React: Hesap → "Veri bağlantıları" (satıcı API kaydet/test/senkron/sil; gateway izin listesine eklendi; anahtar ekranda tekrar gösterilmez). Satıcı planlı kullanıcı oturum başında /aksiyonlar'a yönlenir, satıcı odaklı karşılama rehberi, eksik maliyetli barkodları forma ekleme düğmesi.
- `GERCEK_VERI_KONTROL_LISTESI.md`: gerçek veri için tek liste (Trendyol anahtarı, maliyet, reklam, Roketfy/MaviAPI hak teyidi).
- Açık: B1–B14, B16; test/senkron düğmeleri gerçek Trendyol isteği atar, tarayıcı testinde kullanılmadı. Ürün denetim belgesi (PRODUCT_AUDIT) ayrıca yazılmadı. Commit/push yok.

## Altıncı oturum (10 Aralık 2026): reklam bütçesi optimizasyonu + bağımsız QA ortamı

Doğrulandı: tam pytest **247 geçti, 4 atlandı**; React derlemesi; `check-sales-tools.mjs` (1440/390 px, axe) ve **`check-quality-demo.mjs` geçti** (yeni QA ortamında).
- `analytics/ad_budget.py`: SKU reklam bütçesi dağılımı. Model R_ad(s)=a·R0·(s/S0)^β (a=0,5 reklam payı, β=0,6 azalan getiri; 9 varsayımlı ızgarada duyarlılık). Marjinal getiri, SKU başına 0,5–2× sınırı, stok kapasitesi sınırı, marjinal getiri bitince bütçenin harcanmaması, alternatif bütçe senaryoları, varsayım aralığı (en kötü/en iyi), `riskli` bayrağı (kötüleşme olasılığında TL etkisi gösterilmez), portföy sınıfları. Aksiyonlar: `reklam_durdur` (reklam öncesi marj ≤ 0), `reklam_butcesi`. `/satis/aksiyon?butce=TL`. Geçmiş ROAS garanti değildir uyarısı arayüzde ve belirsizlik metninde.
- Arayüz: "Bugün ne yapmalıyım?" sayfasında açılır "Reklam bütçesi ve portföy" (tek ek alan: kendi bütçeniz). `.stack` ızgarası `minmax(0,1fr)` yapıldı (açık geniş tablo 390 px'te sayfayı taşırıyordu).
- Bağımsız QA ortamı: `python -m scripts.qa_demo_env start` (yeni PostgreSQL kümesi, yeni rastgele parola, port 15461; migration head; karantina demo arşivi; demo API 18002) ve `stop`. Arayüz: `DERMAAI_FRONTEND_ENV=demo DERMAAI_LOCAL_TLS_CERT=... DERMAAI_LOCAL_TLS_KEY=... npm run dev` (5184), `NODE_EXTRA_CA_CERTS=<cert> node scripts/check-quality-demo.mjs`. Eski `faz5-webkit.pem` süresi dolmuş: `openssl req -x509 -newkey rsa:2048 -nodes -days 7 -subj "//CN=127.0.0.1" -addext "subjectAltName=IP:127.0.0.1,DNS:localhost"`. Ortam kapatıldı ve `backups/qa-demo` silindi. Eski QA kümesine (15447) kimlik doğrulama atlatılmadı.
- `python -m scripts.qa_demo_env security-final`: atlanan `test_security_postgres_final.py` geçici PostgreSQL kümesinde (API rol profiliyle kısıtlı rol) **geçti**; küme silinir. Atlanan test sayısı pytest'te yine 4 görünür (ortam değişkeni gerektirir).
- Açık: TASK_QUEUE 8b (ROAS/β kalibrasyonu), B1–B14, B16. Commit/push yok.

## Beşinci oturum (10 Aralık 2026): kalıcı geliştirme sistemi + görevler

Yeni: `MASTER_PLAN.md`, `TASK_QUEUE.md`, `BLOCKERS.md` (AGENTS/CLAUDE/GEMINI.md'ye "Kalıcı geliştirme sistemi" bölümü eklendi). Yeni oturum önce bu üçünü okusun; kuyruktan devam etsin.

Tamamlanan ve doğrulanan (tam pytest **240 geçti, 4 atlandı**; React derlemesi + `check-sales-tools.mjs` 1440/390 px geçti):
- `matching.py`: ölçü (ml/g/adet, 2x50 ml) ve kategori kontrolü; ml≠g ve farklı paket boyutu reddedilir, ölçü bir tarafta yoksa güven ×0,85; barkod eşitliği değişmedi.
- Haftalık XLSX raporuna "Bugün ne yapmalı" sayfası (satıcı planı varsa, yoksa sayfa yok).
- `analytics/demand.py`: haftalık eğilimli talep tahmini (≥6 hafta, ≥20 adet; %80 aralık), stok tükenme günü aralığı `stok_riski` aksiyonunda.
- `profit.indirim_senaryolari`: başabaş satış artışı (varsayımsız) + isteğe bağlı esneklik varsayımı.
- Performans: `_haftalik_seriler` vektörel; 3000 SKU/150 bin sipariş 19,7→6,4 sn.

Kalan/engelli: bkz. TASK_QUEUE.md ve BLOCKERS.md (B15: demo kalite testi için QA kümesi kimlik bilgisi/kurulum eksik; QA kümesini başlatıp kapattım, veri değişmedi; B16: sipariş bazlı reklam eşlemesi). Sıradaki: portföy optimizasyonu, Faz 7.5 yerel doğrulamaları. Commit/push yok.

## Dördüncü oturum — devam (kullanım limiti nedeniyle durdu, 10 Aralık 2026)

Tamamlanan ve doğrulanan: tam pytest **232 geçti, 4 atlandı**; `security_app_grants.sql` yeni iki tablo bloğu (yalnız SELECT/INSERT/UPDATE/DELETE, api rolü); `/satis/harcama` ve `/satis/eslesme*` API testi (plan 402, tenant izolasyonu, doğrulama); `check_native_postgres` şema 0012 geçti; React derlemesi geçti; `sales-tools.tsx`: "Önce bu üçü" özeti, harcama giriş formu, eşleşme onay paneli, yeni aksiyon türleri; `check-sales-tools.mjs` (1440 + 390 px, axe) **geçti**; `scripts/sales_preview.py` sentetik pazar eşleşmesi ekledi.

Hâlâ açık: sağlayıcı değerlendirme matrisi (`COMPETITIVE_ANALYSIS.md`) ve `SALES_INTELLIGENCE_ROADMAP.md` güncellemesi; eşleşmede ml/g ve kategori güveni; `check-quality-demo.mjs` ortamı; Faz 7.5 üretim maddeleri (ekran okuyucu, TLS, harici denetim günlüğü, GitHub Actions). Commit/push yapılmadı. Sunucular (18010/5173) kapatıldı.

## Dördüncü Claude Code oturumu — YARIM KALDI (10 Aralık 2026, kullanıcı isteğiyle güvenli noktada durduruldu)

Görev: "Sales Intelligence Engine Finalization" (sağlayıcı gözlemlerini radar/fiyat önerisine bağla, SKU reklam/kampanya/ROAS, aksiyon motoru, main.py modülerleştirme). Hiçbir şey commit/push edilmedi; tüm değişiklikler çalışma ağacında.

### Tamamlanan ve doğrulanan
- `dermaai/analytics/sku_actions.py`: `harcamalar` girdisi (`harcama_ayir`: tarih aralığı pencereyle gün oranında paylaştırılır), reklam sonrası katkı, ROAS, başabaş ROAS, yeni aksiyonlar `verimsiz_reklam`, `zarar_kampanya`. Reklam verisi olmayan SKU'da reklam sıfır sayılmaz; `reklam` varsayım olarak işaretlenir. `tests/test_sku_actions.py` **13 geçti**.
- Migration `alembic/versions/0012_harcama_ve_eslesme.py` (tablolar `seller_ad_spend`, `market_api_matches`, ikisi de RLS), modeller `SaticiHarcamasi`, `PazarApiEslesmesi`, `runtime_roles.ACCESS` (yalnız api rolü SELECT/INSERT/UPDATE/DELETE). **`python -m scripts.check_native_postgres backups/faz7-pg16/bin` geçti (şema 0012, iki yeni tablonun tenant izolasyonu gerçek PostgreSQL'de doğrulandı)**. Ana veritabanına migration uygulanmadı.
- `dermaai/services/market_context.py`: hak kapısı (`DERMAAI_MARKET_API_CUSTOMER_SOURCES`, varsayılan BOŞ → hiçbir üçüncü taraf kaynak müşteriye sunulmaz), onaylı eşleşme (barkod = otomatik, ad benzerliği = onay bekler), 7 günden eski veya şüpheli gözlem kullanılmaz, radarda katalog ve pazar kaynakları ayrı etiketli. `tests/test_market_context.py` **5 geçti**.
- `sales_actions.py`: `harcamalari_getir/kaydet`, `haftalik_aksiyon` artık harcama + piyasa bağlamını geçiriyor. `radar.py`: metin kimlik desteği, `veri_yasi_gun`, `eski_veri`.
- `main.py` 1277 → 1125 satır: satış/radar/kozmetik uçları `dermaai/api/satis_router.py`'ye taşındı (main.py sonunda `include_router`). Yeni uçlar: GET/POST `/satis/harcama`, GET `/satis/eslesme`, POST `/satis/eslesme/{id}?onay=`, POST `/satis/eslesme-guncelle`. `frontend/session-gateway.ts` izin listesi güncellendi.
- Taşıma sonrası `tests/test_api_ui.py` + `tests/test_guvenlik_izolasyon.py`: **43 geçti**.

### Yarım kalan / doğrulanmamış
- **Tam pytest bu değişikliklerden sonra çalıştırılmadı** (başlatılmıştı, kullanıcı isteğiyle durduruldu). Son tam sonuç öncesi: 222 geçti, 4 atlandı. İlk iş: `python -m pytest -q -p no:cacheprovider --basetemp backups/t-all`.
- Sürüm "0011"→"0012" güncellemesi `scripts/e2e_smoke.py` ve `frontend/scripts/check-*.mjs` için sed ile yapıldı ama sonucu doğrulanmadı (`grep -n 0012` ile kontrol edin; testlerde sabit "0011" aranmadı).
- Arayüz YOK: harcama girişi formu, eşleşme onay ekranı, "Bugün ne yapmalı" ilk üç aksiyon özeti ve yeni aksiyon türleri (`verimsiz_reklam`, `zarar_kampanya`, `fiyat_firsati`, `fiyat_riski`, `eslesme_onayla`) için `frontend/src/sales-tools.tsx` güncellenmedi; React derlemesi ve `check-sales-tools.mjs` (390/1440 px) çalıştırılmadı.
- API düzeyi testi yok: `/satis/harcama`, `/satis/eslesme*` uçları (plan/yetki, 403 gateway) için test eklenmeli.
- `scripts/security_app_grants.sql` içinde yeni iki tablo bloğu eklenmedi (seller_costs gibi).
- Eşleşmede miktar (ml/g) ve kategori eşitliği güven hesabına henüz ayrıca katılmıyor (yalnız `matching.sku_eslestir`'in mevcut mantığı).
- Radar yeni ürün/kampanya tespiti pazar kaynağı için kodlandı, gerçek sağlayıcı verisiyle denenmedi (Roketfy/MaviAPI kapalı; anahtar yok).
- Sağlayıcı değerlendirme matrisi (doğruluk, kapsam, tazelik, ürün başı maliyet, saklama/ticari/müşteriye sunma hakkı) `COMPETITIVE_ANALYSIS.md`'ye henüz eklenmedi; `SALES_INTELLIGENCE_ROADMAP.md` güncellenmedi.
- Faz 7.5 açık maddeleri değişmedi (manuel ekran okuyucu denetimi, üretim TLS, harici denetim günlüğü, GitHub Actions — push gerektirir; `check-quality-demo.mjs` ortamı kurulmadı).

### Sonraki adımlar (sırayla)
1. Tam pytest; hata varsa önce düzelt.
2. `/satis/harcama` ve `/satis/eslesme*` API testleri; `security_app_grants.sql` bloğu.
3. `sales-tools.tsx`: harcama girişi (barkod;tür;başlangıç;bitiş;tutar), eşleşme onayı, ilk üç aksiyon özeti; `npm.cmd run build -- --configLoader runner`; `check-sales-tools.mjs`.
4. Sağlayıcı matrisi + ROADMAP + bu dosya güncellemesi.

### Durum
Arka plan süreci çalışmıyor (18010/5173 kapalı, testler durduruldu). Docker/diğer projelere dokunulmadı. Push/merge yok. Geçici `backups/t-*` test klasörleri silindi.

## Güncel çalışma durumu (10 Aralık 2026, üçüncü Claude Code oturumu)

- **Kalıcı sağlayıcı altyapısı:** migration `0011` (3 platform tablosu), `services/market_store.py`, `providers/matching.py`, `market_data.httpx_tasima`, CLI `market-target|market-sync|market-quality`. `dermaai_api` bu tablolarda yalnız SELECT, `dermaai_worker` SELECT/INSERT (+ hedef ve defter UPDATE). Canlı çağrı yapılmadı ve yapılamaz: Roketfy yanıt şeması yayımlanmamış, saklama/yeniden dağıtım koşulları doğrulanamadı, anahtar yok. `market-sync` hazır değilse çıkış kodu 2 ile reddeder.
- **Bugün ne yapmalı** merkezi ekran oldu (menüde "Satış" grubu en üstte). Aksiyonlara `gerekce`, `kaynak`, `veri_tarihi`, `belirsizlik`, `kanit_turu` (gercek_satis/veri_eksik), `etki_turu` (varsayimsal/tahmin) eklendi.
- **Doğrulama:** `check_native_postgres` (gerçek PostgreSQL 16) geçti: şema `0011`, rol izin profili birebir, `seller_costs` tenant izolasyonu (çapraz yazma/okuma/taşıma reddi), API'nin kredi defterine yazamaması, soğuk geri yükleme 1125 dosya. Tam pytest **222 geçti, 4 ortam testi atlandı**. Tarayıcı: `check-sales-tools.mjs` 1440 ve 390 px geçti. `0009` bekleyen betiklerin sürüm listelerine `0010`/`0011` eklendi.
- **Hâlâ doğrulanmadı:** `check-quality-demo.mjs` (34+3 rota) izole HTTPS demo ortamı (PostgreSQL `dermaai_demo` + Docker DB) kurulmadığı için koşulmadı; yeni rotalar listede. Faz 7.5 açıkları değişmedi ve bu ortamda kapatılamaz: manuel ekran okuyucu turu, yayın TLS/vekil zinciri, dış denetim deposu, GitHub Actions (push gerektirir, yapılmadı). Reklam gideri SKU bazında girilemez, kampanya kârlılığı için kampanya maliyet verisi yok, sağlayıcı gözlemleri henüz radara/fiyat önerisine bağlı değil.

### Önceki oturum (3.0 uygulaması)

- **DermaAI 3.0 uygulandı** ([yol haritası](SALES_INTELLIGENCE_ROADMAP.md), [rakip ve sağlayıcı araştırması](COMPETITIVE_ANALYSIS.md)). Yeni: `analytics/sku_actions.py`, `radar.py`, `formulation.py`, `launch.py`, `profit.py`, `reviews.py`; `services/sales_actions.py`; `providers/market_data.py`; migration `0010_satici_maliyetleri` (`seller_costs`, RLS, `dermaai_api` izinleri `runtime_roles.py` ve `scripts/security_app_grants.sql` içinde). Uçlar: `/satis/maliyet`, `/satis/aksiyon`, `/analiz/karlilik`, `/analiz/yorum-sikayet`, `/analiz/lansman`, `/analiz/radar`, `/analiz/formul-benzer`, `/analiz/formul-profil`. React: `/aksiyonlar` (Bugün ne yapmalı, radar ve maliyet yükleme dahil), `/fiyat-kar` (lansman puanı dahil), `/yorum-analizi`. Oturum geçidi izin listesine üç yeni POST yolu eklendi.
- **Doğrulama:** tam pytest **216 geçti, 4 ortam testi atlandı**. İzole taşınabilir PostgreSQL 16 kümesinde `check_native_postgres` geçti: `0010`, rol izin profili, soğuk geri yükleme (1109 dosya), 100.000 ürün p95 5,0 ms. `npm run build` geçti. `frontend/scripts/check-sales-tools.mjs` Chromium'da 1440 ve 390 px, üç sayfa, gerçek akışlar ve axe geçti (sentetik SQLite API `python -m scripts.sales_preview`, parola `SALES_PREVIEW_PASSWORD`). Matematik testleri elle hesaplanmış değerlerle (`test_sku_actions.py`, `test_radar.py`, `test_market_data.py`, `test_cosmetic_intel.py`, `test_sales_engine.py`).
- **Doğrulanmayanlar / açık:** `seller_costs` için PostgreSQL tenant (RLS) negatif testi koşulmadı, yalnız SQLite API izolasyon testi var. `check-quality-demo.mjs` yeni üç rota ve `0010` ile güncellendi ama izole demo ortamı kurulmadığı için bu oturumda koşulmadı. Diğer üç denetim betiği hâlâ `0009` bekleyen ortamlar içindir. Ücretli sağlayıcı bağlantısı yok: adaptörler `hazir=False`, sağlayıcı koşulları ve yanıt şeması doğrulanamadı; gözlem kalıcılığı ve kredi defteri DB'de yok. Merytics sitesi bot doğrulaması arkasında olduğundan okunamadı. Faz 7.5: manuel erişilebilirlik, yayın TLS, dış denetim deposu, GitHub Actions açık. Docker Desktop açık bırakıldı (diğer projelerin konteynerleri kendi politikalarıyla çalışıyor), DermaAI Compose yığını durduruldu.

### Önceki oturum (10 Aralık, Faz 7.5 Docker ve 3.0 ilk dilim)

- **Faz 7.5 Docker maddeleri geçti.** Docker Desktop açıldı (8 GiB motor, ~4,1 GiB boş RAM). Mevcut izole `dermaai-final-62c52014` Compose projesi (imaj `dermaai-final-qa:local`) sağlıklı: API `/hazir` şema `0009`, Redis ve veritabanı ok, `dermaai_api` ve `dermaai_worker` süper kullanıcı olmayan roller, worker çalışıyor, UI/landing/React TLS vekili 200. Aynı yığında `pg_dump -Fc` → yeni veritabanına `pg_restore --single-transaction` başarılı (şema `0009`, 2 kuruluş). Geçici veritabanı silindi. Ana veritabanına ve diğer projelerin konteynerlerine dokunulmadı. Docker açılışında diğer projelerin konteynerleri kendi yeniden başlatma politikasıyla başladı. Manuel erişilebilirlik, yayın TLS, dış denetim deposu, GitHub Actions açık.
- **DermaAI 3.0 ilk dilim.** [Yol haritası](SALES_INTELLIGENCE_ROADMAP.md). Yeni: `dermaai/analytics/profit.py` (birim ekonomi, başabaş/taban/hedef fiyat, rakip konumlu fiyat önerisi, duyarlılık), `dermaai/analytics/reviews.py` (sözlük tabanlı şikâyet teması), `POST /analiz/karlilik`, `POST /analiz/yorum-sikayet`, React `frontend/src/sales-tools.tsx` (`/fiyat-kar`, `/yorum-analizi`). Girdi dışında veri toplamaz, yorum saklamaz, migration yok.
- Doğrulama: tam pytest **190 geçti, 4 ortam testi atlandı** (yeni: `tests/test_sales_engine.py` 7 test, `test_api_ui.py` içinde 1 API testi). `npm.cmd run build -- --configLoader runner` geçti. Yeni iki React sayfası tarayıcıda gezilmedi, mevcut rota denetim betikleri (34 rota) yeni rotalarla güncellenmedi. Spate, BeautyData AI, Merytics ve KosIndex araştırması yapılmadı. MaviAPI/Roketfy/Trendyol resmi API entegrasyonu eklenmedi (yetkili anahtar gerekir).

### Önceki durum (8 Aralık)

- **8 Aralık 2026, Faz 7.5.** Güncel kabul ve tekrar komutları [son kabul raporunda](FINAL_ACCEPTANCE_REPORT.md). Sahip hesabına dönüş kaldırıldı. API ve worker sabit ayrı rol ve izin profili ister. Sentetik PostgreSQL 16.16 tam küme geri yüklemesi 1.104 dosya ve gerçek XLSX ile geçti. 100.000 ürün, dört okuyucu ve 100 sorguda p95 2,8 ms ölçüldü.
- **Redis tamamlandı.** İzole 7.4.11 ve iki Uvicorn süreciyle ortak kota, bellek baskısı, hizmet kesintisi ve AOF üzerinden toparlanma geçti. Yeni hazırlık kontrolü süreli yazma yapar. Fiyat alarmındaki geçersiz değerler düzeltildi, 13 hedefli test geçti. Son tam pytest 175 geçti ve dört ortam testi atlandı. Daha sonra iki eksik bağlantı testi ayrıca geçti. React 34 rota/ekran kontrolü, Streamlit giriş alanı ve mobil/masaüstü ticari tur doğrulandı.
- **Devam noktası.** Docker Desktop Linux motoru kapalı, son kontrolde yaklaşık 3,38 GiB fiziksel bellek boştu. İzole ve yeterli kaynaklı motorda iki LOGIN rolü hazırlanarak Compose imajı, servis ağı ve mantıksal geri yükleme doğrulanmalı. CI yapılandırması güncellendi. GitHub Actions çalıştırılmadı. Manuel ekran okuyucu, yayın TLS ve dış denetim deposu açık. Ana ortam ve standart demo için migration yapılmadı.

### Önceki Faz 7.5 kontrol noktası

- **Faz 7.5, ilk güvenlik dilimi.** Üretim API'sinde Redis yapılandırması ve etkin hız sınırı zorunlu. Sayaç hatasında korunan istek 503 döner. Hazırlık kontrolü Redis ping yanıtı veya Alembic sürümü uygun değilse 503 verir. Compose Redis bellek politikası `noeviction`. Redis entegrasyon testi artık kendi benzersiz, süreli anahtarını kullanır.
- PostgreSQL uygulama izin betiği veritabanının, public şemasının veya bu şemadaki bir ilişkinin sahibi olan hesabı reddeder. Geçici gerçek PostgreSQL 16 üzerinde kısıtlı rol kabulü, tablo sahibi reddi ve veritabanı sahibi reddi doğrulandı. İzole küme test sonunda kapatıldı. Mevcut QA API'si şema `0009` bildirdi.
- Docker UI servisinin ortamı iki ayarla sınırlandı. Uygulama imajına kopyalanan kaynaklar açıkça listelendi. Beş hedefli pytest geçti. Compose çözümlemesinde UI ortamı ve Redis bellek politikası doğrulandı. Docker Desktop Linux motorunun named pipe'ı bulunamadı. Yeni imaj ve canlı Redis kesinti/kurtarma turu açık.
- **Sonraki adım:** API ve worker için ayrı PostgreSQL rolleriyle gerçek iş akışlarını doğrula, Compose'taki sahip rolüne dönüşü ve bu iki servise toplu `.env` aktarımını kaldır. İzole gerçek Redis üzerinde iki API kopyasıyla sayaç, bellek baskısı ve toparlanmayı test et. Önceki Faz 7 kanıtları aşağıdadır.

- **Faz 7.** `dermaai-production`, HEAD `1b8bc81`. [Kabul raporunda](PRODUCT_QUALITY_REPORT.md) modül testleri, performans, rakip kaynakları ve yayın engelleri var. İzole PostgreSQL 16.16’da Faz 6 `0008` tenant politikaları, `0009` migration ve rollback, katalog COPY geri yüklemesi ve haftalık rapor teslimi doğrulandı. Ana ortamda migration yapılmadı.
- Tam pytest 172 geçti, 4 ortam testi atlandı. Üç PostgreSQL senaryosu ayrı geçti, gerçek Redis bu oturumda koşulmadı. Son katalog ve alarm değişiklikleri için 3 hedefli test geçti. Chromium 34 rota kontrolü, klavye, axe ve masaüstü/mobil ticari tur geçti. TypeScript ve Vite derlemesi geçti. Üretim Docker imajı ve GitHub Actions çalışmadı.
- İzole adresler `https://127.0.0.1:5184`, `http://127.0.0.1:18006/hazir`, `http://127.0.0.1:18007/tanitim`. Yerel PostgreSQL yalnız `127.0.0.1:15447`, ayrı QA cluster. Uygulama rolü kısıtlı. Haftalık rapor işini yalnız izole ortamda `python -m dermaai.cli weekly-reports` ile sınayın. Varsayılan iş yetkili gerçek veri yoksa rapor üretmez. E-posta ve ödeme kapalı. Faz 8 başlamadı.
- Docker motoru kapalıyken doğrulama için `backups/faz7-pg16` altındaki taşınabilir PostgreSQL 16.16 kullanıldı. `dermaai_phase7_test` tarayıcı ve katalog, `dermaai_phase7_restore_test` ayrı geri yükleme kopyasıdır. Bu test cluster’ı ve kimlik bilgileri yayın ortamına taşınmamalıdır.

### Faz 6 kabul kaydı

- **Faz 6 ticari ürün doğrulaması.** `dermaai-production` üzerinde değişiklikler çalışma ağacında. İlk kullanım rehberi, ekip daveti, plan hakları ve iptal, güvenli test webhook'u, markalı rapor ve haftalık Excel, takip etiketleri, tanıtım ve ayrı platform destek ekranı mevcut. [Faz 6 kabul matrisi](IMPLEMENTATION_PLAN.md#faz-6-ticari-ürün-doğrulaması) kapsamı ve açık işleri listeler.
- Windows'ta izole SQLite `0008` ve karantina arşiviyle Chromium 1440 / 390 px, axe, demo formu, onboarding, kota, güncel ve haftalık Excel, erişim reddi ve destek kaydı doğrulandı. Son yerel tanıtım DOMContentLoaded 39 / 13 ms tekil ölçümdür. Üretim yükü ölçümü yapılmadı. Vite TypeScript ve derleme geçti. Windows kısıtları altında Vite için `npm.cmd run build -- --configLoader runner`, pytest için `-p no:cacheprovider --basetemp backups/<benzersiz-dizin>` kullanıldı.
- Son ticari, kimlik güvenliği ve API regresyonu 32 başarılı. Haftalık rapor tarih ve kapsamı, ödeme yükseltme/düşürme, destek izolasyonu ve cevap başlamadan oturum commit’i doğrulandı. SQLite loopback tek istemcide her uç için 1 ısınma ve 12 ölçümle haftalık özet p95 216 ms, abonelik p95 6 ms. `0008` için son PostgreSQL doğrulaması açık, Docker motoru bu oturumda erişilebilir değildi. Gerçek tahsilat, otomatik haftalık dağıtım, resmî fatura, dış veri ve üretim onayı açık. Faz 7 başlamadı.

### Faz 5 kabul kaydı

- **Faz 5 final sertleştirme doğrulaması.** `0006`, RLS ve kısıtlı PostgreSQL uygulama rolüyle sadece sentetik test ortamında doğrulandı. Tenant negatifleri, audit `UPDATE` / `DELETE` / `TRUNCATE` reddi, MFA kurtarma ve oturum iptali, kontrollü silme ve saklama, arşiv/rollback ile WebKit HTTPS ve axe geçti. [Güvenlik kabul raporu](SECURITY_ACCEPTANCE.md) komut kapsamını, kanıtı ve üretim kapılarını içerir.
- İki geçmiş anahtar uyarısı test fikstürü olarak sınıflandırıldı. Kaynak kopyası ve kesin geçmiş istisnalarıyla Git taraması temiz. GitHub Actions çalıştırılmadı. Ana API `0003` ve standart demo `0005` çalışıyor. `0006` kodunu standart demoda başlatmak için önce ayrı demo bakımında şema yükseltilmeli. Faz 6 başlamadı.

### Önceki Faz 5 oturumu

- Dal `dermaai-production`, HEAD `1b8bc81`. Faz 5 güvenlik değişiklikleri worktree’de. [Standart React demo](http://127.0.0.1:5174/) ve [izole API](http://127.0.0.1:18002/hazir) şema `0005` üzerinde sağlıklı. Ana API `:8000` şema `0003` ve Redis ile sağlıklı. Demo süreç içi sınır kullanır, dağıtık Redis ayrı testte doğrulandı.
- Oturum iptali, erişim ve yenileme ayrımı, rotasyon ve tekrar tespiti, TOTP, IP ve hesap sınırı, React Origin kontrolü, kuruluş kapsamlı denetim, kullanıcı verisi dışa aktarma ve silme talebi hazır. Dış AI kapalıdır. Olası entegrasyonda yalnız sayısal, anonim pazar kanıtı çıkabilir. Kanıt kimlikleri yerelde doğrulanır.
- Genel pytest koşusu 165 geçti, 3 ortam vakası atlandı. PostgreSQL arşiv ve dağıtık Redis vakaları ayrı koşuda geçti. Yeni PostgreSQL test veritabanında beş güvenlik testi ve eşzamanlı ETL testi geçti. React derlemesi ve Chromium oturum/CSRF testi başarılı. Grafik paket boyutu ve Starlette/httpx uyarıları sürüyor.
- Devam oturumunda beklenmeyen hata logları ve SQL parametre gizleme sıkılaştırıldı. Kuruluşlar arası katalog, rapor ve sağlayıcı senaryoları genişletildi. Son hedefli koşu 7 geçti. Log değişiklikleri worktree’de ve otomatik testte doğrulandı. Çalışan demo API bir sonraki yetkili yeniden başlatmada bu son değişiklikleri alır.
- Demo yedeği `dermaai_restore_p5_test` veritabanına geri yüklendi. Kaynak ve kopyada 1 tarama, 864 ürün ve 864 anlık kayıt eşleşti. Kopyada `0005` ve `alembic check` doğrulandı. Kopya salt okunur arşiv testinde kullanıldı.
- Yerel Python ortamında pip 26.3 yükseltmesi sonrası pip-audit bulgu vermedi. npm audit temiz. Maskeli Git geçmişi taramasındaki iki `generic-api-key` uyarısı `.github/workflows/testler.yml:22` (`6b5cb0c`) ve `tests/conftest.py:18` (`db47d1e`) konumlarında. Sınıflandırma ve gerekiyorsa rotasyon açık. Tarama adımları CI’a eklendi, CI çalıştırılmadı.
- Faz 4’ün kalan doğrulamalarında Chromium ve Firefox geçti. Koyu mobil danışman ekranı Chromium axe denetiminden geçti. WebKit yerel HTTP akışında kayıt sonrasında oturumu doğrulayamadı. HTTPS doğrulaması açık. Faz 5 demo üzerinde 268 ürün için pazar özeti p95 144 ms (20 ölçüm), ML API 1,92–2,16 sn (3 ölçüm). Tek taramayla dolu tahmin, geçmiş fiyat anomalisi ve beyan edilmiş INCI trendi doğrulanamadı. Yetersizlik davranışı geçti.
- Üretim kabulü açık. Kısıtlı PostgreSQL rolü ve RLS, MFA kurtarma ve WebAuthn, değiştirilemez harici denetim, KVKK ve kalıcı silme, HTTPS/WebKit, genişletilmiş tenant senaryoları ve üretim felaket kurtarma tatbikatı [güvenlik işletiminde](SECURITY.md) ve [tehdit modelinde](THREAT_MODEL.md) ayrıntılıdır. Faz 6 başlamadı.

## Önceki fazların oturum kayıtları

- **Faz 4 teknik teslimi demo üzerinde doğrulandı.** [İzole Faz 4 demo](http://127.0.0.1:5176/) API `:18004` ve `dermaai_demo` şema `0004` ile çalışıyor. Ana API `:8000` şema `0003` üzerinde çalışmaya devam ediyor. Faz 5 başlamadı.
- Fırsat skor bileşenleri, rekabet kapsamı, gram/mililitreye göre emsal medyanı, fiyat sapmaları, K-Means kalite ölçümleri, Apriori, gruplu regresyon ve danışman kanıtı React’te izlenebilir. İçerik trendinde ürün adı işareti ve lisanslı dosyada beyan edilen `inci` ayrı seçimlerdir. Tahmin yalnız düzenli geçmiş, aynı kaynak, ürün eşleşmesi ve taban modele karşı zaman sıralı hata eşiği geçilirse üretilir. Demo arşivi yeterli geçmişe sahip olmadığı için tahmin göstermez.
- 160 pytest geçti, varsayılan koşuda 3 ortama bağlı vaka atlandı. Atlanan PostgreSQL arşiv vakası salt okunur demo bağlantısıyla ayrıca geçti. TypeScript/Vite ve Chromium geçti. Pazar özeti p95 144 ms, 20 ölçüm ve 268 ürün. Model API’si 2,39–2,48 sn, üç ölçüm. Çevrimdışı 1.000 satır değerlendirmesi medyan 4,07 sn, üç ölçüm. Kanıt, açık kriterler ve tekrar komutları [uygulama planında](IMPLEMENTATION_PLAN.md#faz-4-teknik-teslim-ve-kabul-kanıtı).
- Önceki demo API `:18002` durdu. Aynı API’yi yeniden başlatma komutu otomatik onay incelemesinde reddedildi. `:5174` Vite açık ancak API sağlık isteği 500 dönüyor. Ayrı doğrulama örneği `:5176` kullanılabilir. Standart demo adresinin geri yüklenmesi için yeniden başlatma onayı gerekiyor.
- [Ürün standardı](PRODUCT_VISION.md) Claude Code ve Codex kurallarıyla [uygulama planına](IMPLEMENTATION_PLAN.md) bağlı. Canlı veri ve INCI doğrulaması, çoklu tarayıcı, kapsamlı erişilebilirlik ve üretim yük testi açık.
- İlk teslim worktree’de hazır. İlgi regresyonu aynı ürün ailesinin bir doğrulama turunda hem eğitim hem test kümesine düşmesini engelliyor. Veri yetersizse gerekçe döndürüyor. React ekranı API’den gelen kaynak ve kapsam bilgisini öne alıyor. Çalışan API süreçleri yeniden başlatılmadı. Ana ortam şeması `0003`, izole demo şeması `0004`.
- 28 hedefli ML/API testi geçti. API’ye kaynak ve kapsam doğrulaması eklenince ilgili test tekrar geçti. TypeScript/Vite derlemesi geçti. Tarayıcı, erişilebilirlik ve üretim performans ölçümü bu dilimde yapılmadı. Bilinen inşa uyarısı grafik paketinde, test uyarısı Starlette/httpx uyumluluğunda.
- Sonraki doğrulama: standart demo adresinin devreye alınması, tarayıcı ve erişilebilirlik kapsamının genişletilmesi ile yetkili kaynak ve müşteri kabulü. Ana veritabanına göç, ücretli kullanım ve canlı kaynak bağlantısı ertelendi.
- **DermaAI 2.0 Faz 3.** [İzole demo React](http://127.0.0.1:5174/veri-toplama) ve demo API `:18002`, `dermaai_demo` üzerinde şema `0004` ile çalışıyor. CSV/XLSX doğrulama ekranı, kalite ve satır hataları, tarama geçmişi ve kaynak izi mevcut. Demo dosya önizlemesi veri yazmaz. Ana API `:8000` ve ana veritabanı `0003` üzerinde çalışmayı sürdürüyor. Streamlit süreçleri korunuyor.
- Dosya aktarımı için rol ve kullanım hakkı denetimi, idempotency, ürün tekilleştirme, işlem geri alma ve gözlem bazlı ürün geçmişi eklendi. Lisanslı dosya akışı ile mevcut Trendyol sağlayıcısı birbirinden ayrı. Trendyol artımlı okuma ve retry davranışı test istemcileriyle doğrulandı. Canlı kaynak çağrısı veya yeni veri toplama yapılmadı. Faz 4 başlamadı.
- Faz 3 doğrulaması: SQLite odaklı pakette 58 geçti, 2 atlandı. İzole PostgreSQL paketinde 21 geçti, Redis vakası seçilmedi. Ek Excel/formül ve rapor koşusunda 11 geçti. TypeScript/Vite derlemesi ve mobil Chromium dosya önizleme akışı geçti. Rapor ve PostgreSQL koşuları bazı testleri yeniden kapsar.
- **DermaAI 2.0 Faz 2 geçmişi.** [Gerçek React](http://127.0.0.1:5173/) mevcut FastAPI `:8000` üzerinde. Yetkili gerçek veri bağlantısı ertelendi.
- React Router’a taşınan 14 sayfa, [planın Faz 2 bölümünde](IMPLEMENTATION_PLAN.md#faz-2-teslim-kapsamı) belgeleniyor. Kayıt ve giriş mevcut FastAPI’yi kullanıyor. Yerel vekil oturumu HttpOnly, Secure ve SameSite=Strict çerezinde tutuyor. Demo ve gerçek ortam farklı JWT imzaları kullanıyor. Tarayıcıya JWT JSON yanıtı verilmez.
- Chromium’da 14 sayfanın tamamı, mobil menü, koyu tema, breadcrumb ve doğrudan URL yenileme doğrulandı. Demo kayıt/giriş/çıkış, çerez devamlılığı, ortam ayrımı, takip ekleme/çıkarma, alarm oluşturma/kapatma, Excel indirme ve Starter PDF reddi geçti. Demo satış grafiği boş durum gösterdi. Fiyat endeksi için arşivde yeterli tarama yok.
- **DermaAI 2.0 Faz 0–1 geçmişi.** [Uygulama planı ve kabul kriterleri](IMPLEMENTATION_PLAN.md) hazırlandı. Bağımsız React/TypeScript/Tailwind arayüzü mevcut FastAPI’ye aynı kökenli Vite vekiliyle bağlandı.
- Faz 1’de giriş/çıkış, profil, fiyat alarmı bildirimleri, açık/koyu tema, klavye araması, kaynak özeti, KPI, etkileşimli bölge grafiği ve sıralanabilir, filtrelenebilir, sayfalı katalog var. Yükleme, boş veri ve hata durumları API sonuçlarını yansıtır.
- `npm run build` ve Chromium kontrolleri geçti. Masaüstü ve 390 px mobil görünüm, tema kalıcılığı, klavye, giriş/çıkış, ayrı demo DB üzerinden grafik/katalog ve gerçek veri boş durumu doğrulandı. Geçici 503 ve yeniden deneme tarayıcıda kontrollü olarak test edildi. Önceki 141 pytest ve 11 E2E bu oturumda yeniden koşulmadı.
- DermaAI yerelde çalışıyor. Bu güncellemede dashboard ve landing sağlık uçları `ok`, API `/hazir` ucu PostgreSQL ve Redis için `ok` ve şema sürümü için `0003` döndürdü. Test takımı yeniden çalıştırılmadı.
- Tam Docker derlemesi RAM kısıtı nedeniyle ertelendi. Aşağıdaki başlatma ve derleme komutları gelecekteki yetkili bakım içindir.
- Claude Code ve Codex için ortak kuralların kaynağı [AGENTS.md](AGENTS.md). [CLAUDE.md](CLAUDE.md) aynı kuralları Claude Code’a aktarır.
- 6 Aralık 2026 takip doğrulamasında [dashboard](http://localhost:8501/), [landing](http://localhost:8088/) ve [API Swagger UI](http://localhost:8000/docs) HTTP 200 döndürdü. Landing’in beş bölüm bağlantısı ve paket vekili, API’nin ReDoc ve OpenAPI sayfaları ve servis sağlık uçları da doğrulandı. PostgreSQL ve Redis sağlıklı, şema sürümü `0003`.
- Dashboard giriş akışı ve yedi görünüm, izole Streamlit AppTest ortamında doğrulandı. Demo ve gerçek veri modları dâhil 15 hedefli test geçti. Bu takipte canlı veritabanına test kaydı yazılmadı ve tam test takımı yeniden çalıştırılmadı.

## Dal, commit ve tamamlanan geliştirmeler

- Mevcut dal `dermaai-production`, HEAD `1b8bc8104e96f18a3e145581023c0f014808bd1d` (Hesap ayarları → Veri kaynakları düzeltmesi). Worktree’de commit edilmemiş Claude ve Codex değişiklikleri var.
- Worktree’de sağlayıcı katmanı, Trendyol satıcı senkronu, `0003` şema göçü, Redis hız sınırı, güvenilen vekiller, hesap ve plan kontrolleri ile ödeme onayı akışı bulunuyor. Yerel kurulum ve sağlık kontrolleri doğrulandı. Dockerfile’a paket indirmesini sürdürme ve pip cache desteği eklendi.
- [README](README.md), [Kurulum](docs/KURULUM.md), [Dağıtım](docs/DEPLOYMENT.md), [Mimari](docs/MIMARI.md) ve [Tur 3 denetimi](docs/DENETIM.md) projenin mevcut yapısını ve açık riskleri belgeliyor. Yetkili Trendyol hesabıyla canlı senkron doğrulaması bekliyor.
- `.env` yerel yapılandırmadır. Bu makinede API `8000`, dashboard `8501`, landing `8088` portunda ve bağlama adresi `127.0.0.1`. PostgreSQL ve Redis Compose ağı içinde erişilir.

## Düşük kaynakla başlatma

Makinede yaklaşık 15,7 GiB fiziksel RAM ve Docker Engine’de 7,6 GiB bellek göründü. İlk ölçümlerde Windows’ta yaklaşık 0,6–0,9 GiB boş RAM vardı. BuildKit arşivindeki dört önceki DermaAI denemesi pip indirmeleri sırasında iptal edilmişti.

Derleme yeniden yetkilendirildiğinde önce imajın varlığını ve boş RAM’i kontrol edin. Derleme gerekiyorsa `migrate` üzerinden tek imajı derleyin. BuildKit varsayılan olarak cache’i kullanır. `api` ve `ui` aynı imajı paylaşır.

```powershell
docker compose config --quiet
docker image ls dermaai-app
docker compose --parallel 1 build migrate
docker compose up -d --no-build --wait db redis api ui landing
docker compose ps -a
```

Boş RAM düşükse ağır yerel uygulamaları kapatıp tek imaj derlemesini tekrar değerlendirin. `docker buildx history ls` ve `docker buildx history logs <id>` indirme, iptal ve derleme hatalarını ayırt etmek için kullanılabilir.

## Veri ve doğrulama

- Normal kullanımda dashboard gerçek veri modunda açılır. Yetkili kaynak bağlanana kadar bu mod boş görünebilir. Arşiv taraması yalnız açıkça etiketlenen Demo modunda kullanılır.
- `scripts/e2e_smoke.py`, PostgreSQL’e test hesabı ve demo talebi yazar ve arşiv demo verisinin yüklenmesini bekler. Ayrı bir Compose projesinde çalıştırın ve `E2E_LANDING=http://127.0.0.1:8088` veya test projesinin kullandığı landing adresini verin.

## Açık güvenlik riskleri

- E-posta doğrulama, parola sıfırlama, 2FA ve sunucu tarafı JWT iptali eksik. Plan düşüşünde mevcut kullanıcı sayısına kota geriye dönük uygulanmıyor.
- Git geçmişinde kişisel veri bulunuyor. Demo formu ve satıcı verisi işleme için KVKK belgeleri eksik. Git geçmişini yeniden yazmak bu oturumun kapsamı dışında.
- Bağımlılık kilidi ve düzenli güvenlik taraması, merkezi izleme ve şifreli sunucu dışı yedekleme açık. Ayrıntılar [Tur 3 denetiminde](docs/DENETIM.md) bulunur.
- Canlı ödeme sağlayıcısı bulunmuyor. Satıcı senkronu yetkili gerçek hesapla henüz doğrulanmadı. Kamu toplama kapalı tutuluyor.

## Doğrulama bekleyen işler

- Faz 2 önizlemesi yereldir. Oturum sayfa yenilemesini karşılar. Üretim HTTPS dağıtımı, sunucu tarafı JWT iptali, çoklu tarayıcı ve kapsamlı erişilebilirlik denetimi bekliyor. Bildirim merkezi mevcut fiyat alarmlarını okur. Katalog yerel filtreleri API’nin ilk 200 kaydında çalışır. Global ürün/marka araması API’ye gider.
- Gerçek satış ve yeterli geçmişle zaman serisinin dolu durumları bu ortamda doğrulanmadı. Dosya aktarımı izole testlerde doğrulandı. Harici dil modeli çağrısı başlatılmadı. Kullanıcı ve satıcı kimlik bilgisi düzenlemeleri için Streamlit kullanılabilir.
- Ana ortamı yükseltmek için yetkili bakımda ana PostgreSQL bağlantısını doğrulayın, `python -m alembic upgrade head` çalıştırın ve API’yi yeni kodla devreye alın. Dosya yükleme varsayılan kapalıdır. Gerçek aktarımı açmak için `DERMAAI_FILE_IMPORT_MODE=gercek` ve platform yönetici izin listesi gerekir. Demo başlatıcı `0004` sürümünü ve ayrı veritabanını doğrular.
- Faz 2 TypeScript/Vite derlemesi ve 4 hedefli FastAPI regresyon testi geçti. Derlemede React Router yönerge uyarısı ve ihtiyaç anında yüklenen grafik parçası için boyut uyarısı var. Testlerde mevcut Starlette/httpx kullanım uyarısı görüldü. Tam backend paketi yeniden koşturulmadı.
- Tam Compose imajının çalışma zamanı, yetkili bir hesapla Trendyol satıcı senkronu ve yerel yedekleme/geri yükleme provası doğrulama bekliyor.
- Duman testi, abonelik talebinin ücretli yetkiyi kendiliğinden açmadığını doğruladı. İmzalı webhook ve tekrar gönderim otomatik entegrasyon testlerinde kapsanıyor. Tarayıcıdan talep oluşturup yönetici onayı sonrası planın arayüzde etkinleştiğini gösteren ayrı bir doğrulama kaydı bulunmuyor.

## 6 Aralık 2026 sonucu

- Önceki oturumdan kalan tek imaj derlemesi, SciPy indirmesinin yaklaşık 30/35,3 MB’da kesilmesinden sonra pip SHA-256 doğrulamasında durdu. İmaj etiketi oluşmadı. Dockerfile artık BuildKit pip cache bağlaması ve pip’in yarım indirmeleri sürdürme seçeneğini kullanıyor. SHA-256 doğrulaması etkin. `docker compose --parallel 1 build --check migrate` uyarısız geçti. Son ölçümde yaklaşık 0,83 GiB boş RAM vardı. Tam imaj derlemesi için yukarıdaki tek servisli komutu yeterli RAM ve kararlı bağlantı varken çalıştırın.
- Çalışan yerel kurulumda PostgreSQL ve Redis Compose’ta, API ve dashboard Windows’taki mevcut `.venv` üzerinden, landing ise `dermaai-handoff-landing` nginx konteynerinde çalışıyor. Landing vekili Windows API’sine `host.docker.internal:8000` ile erişiyor. Worker başlatılmadı.
- Dashboard [127.0.0.1:8501](http://127.0.0.1:8501/), landing [127.0.0.1:8088](http://127.0.0.1:8088/), API [127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). `/hazir` PostgreSQL ve Redis için `ok`, şema için `0003` döndürdü. `/saglik`, `/_stcore/health`, `/healthz` ve nginx üzerinden `/api/planlar` doğrulandı.
- **141 pytest testi başarılı.** İlk koşuda 139 test geçti. Ortam değişkeni gerektiren iki test ayrı bir gerçek PostgreSQL ve Redis ortamında geçti. **11 uçtan uca kontrol başarılı.** `e2e_smoke.py` Windows API ve dashboard’u kullandı. Test hesabı, demo talebi ve arşiv demo verisi izole `dermaai-handoff-e2e` projesinde kaldı.

### Bu makinede yerel kurulumu yeniden başlatma

React önizlemesi için, mevcut FastAPI çalışırken depo kökünden:

```powershell
Set-Location frontend
npm ci
npm run dev
```

`npm run build` TypeScript kontrolü ile statik derleme yapar. Vite varsayılan olarak `http://127.0.0.1:8000` API’sine bağlanır. İzole bir test API’si için süreç ortamında `DERMAAI_FRONTEND_API` kullanılabilir. Demo arşivi ayrı `dermaai_demo` veritabanında ve mevcut Streamlit demo ekranı [127.0.0.1:8502](http://127.0.0.1:8502/) üzerindedir.

İzole React demo için, mevcut DermaAI PostgreSQL çalışırken iki terminal kullanın. Depo kökünde `.\frontend\run-demo-api.ps1` komutuyla yalnız mevcut demo veritabanını kullanan API’yi başlatın. Diğer terminalde:

```powershell
Set-Location frontend
$env:DERMAAI_FRONTEND_ENV = 'demo'
npm run dev
```

Demo hesabını `127.0.0.1:5174` üzerindeki kayıt ekranında oluşturun. Gerçek ortam hesapları bu veritabanında yer almaz.

`backups/handoff-local.ps1` ve `backups/handoff-nginx.conf` makineye özel dosyalardır. API/dashboard süreç kimlikleri ve logları `backups/cilt-bakim-apriori-*` altında bulunur. Aşağıdaki komutları depo kökünde, yerel API ve dashboard süreçleri kapalıyken çalıştırın. PostgreSQL ve Redis portları yalnız loopback’e bağlanır.

```powershell
@'
services:
  db:
    ports: ["127.0.0.1:15433:5432"]
  redis:
    ports: ["127.0.0.1:16379:6379"]
'@ | docker compose -f docker-compose.yml -f - up -d --no-build --wait db redis
.\backups\handoff-local.ps1 -Project cilt-bakim-apriori -PgPort 15433 -RedisPort 16379
docker start dermaai-handoff-landing
```

Tam Compose kurulumuna geçerken önce 8000 ve 8501 portlarını kullanan yerel DermaAI süreçlerini kapatın ve `docker stop dermaai-handoff-landing` ile 8088’i boşaltın. Ardından normal Compose komutlarıyla başlayın. Aynı DermaAI PostgreSQL volume’u kullanılır ve geçici loopback port eşlemeleri kaldırılır.

## Oturum 13 — DermaAI 3.0 gerçek veri hazırlığı (11 Aralık 2026)
Eklenen: gerçek `MaviApiSaglayici` + `sema_raporu`, `providers/maviapi_katalog.py`, CLI `mavi-katalog` ve `market-*` için `maviapi`, `scripts/provider_probe.py`, `scripts/pilot_env.py`, Trendyol `finans_kayitlari`/`hakedis_satirlari`, `POST /satici/hakedis-mutabakat`, `GET /veri/baglanti-merkezi`, arayüz `frontend/src/data-center.tsx` (Hesap → Veri bağlantıları), `.env.example` değişkenleri, GERCEK_VERI_KONTROL_LISTESI adımları.
Doğrulama: tam pytest 307 passed, 4 skipped (hepsi sahte taşıma). React build başarılı; tarayıcı kontrolü ve PG kontrolü bu dilimde ÇALIŞTIRILMADI (şema/rol değişmedi).
Açık: BLOCKERS B-RD. Gerçek API çağrısı yok. Otomatik senkron kapalı. Çalışan süreçlerim: 5173, 5174, 18010, 18002, PG 15461.
Oturum 13 devam: kullanıcının MaviAPI anahtarı hazır, Trendyol satıcı hesabı YOK. `backups/pilot/.env.local` şablonu oluşturuldu (anahtar boş, günlük/aylık 20 kredi, bayraklar false). Canlı istek yapılmadı; izin teyidi bekleniyor.
Oturum 13 (izin bekleme): anahtar `backups/pilot/.env.local` içinde (doğrulandı, değer gösterilmedi); bayraklar kapalı. Eklenen: katalog kategori normalizasyonu + group_id tekilleştirme, uçtan uca sahte gerçek-mod testi, `kampanya_ozeti` boş kampanya hatası düzeltmesi, haftalık rapor karar filtresi, API testi `/veri/baglanti-merkezi` + `/satici/hakedis-mutabakat`, belge hizalama. Doğrulama: tam pytest 312 passed, 4 skipped (sahte taşıma). Çalıştırılmadı: tarayıcı kontrolü (Veri durumu paneli), PG kontrolü. Otomatik toplama: `market-sync`/`mavi-katalog` yalnız elle; zamanlayıcı pazar API'sini çağırmaz.
Oturum 13 (Trendyol hazırlık): `scripts/pilot_env.py connect-trendyol`, salt okunur `finans_kayitlari`/`iade_talepleri` (kişisel veri okunmaz), `GET /satici/iade-ozeti`, `POST /satici/hakedis-mutabakat`, veri merkezinde eksik maliyet/reklam sayıları. pytest 315 passed, 4 skipped (sahte). Canlı Trendyol isteği YOK; yetki beyanı bekleniyor. Tarayıcıda gerçek veri arayüzü açılmadı (bağlantı yok).
Pilot ortamı AÇIK (benim başlattığım): API 127.0.0.1:18020 (`pilot_env serve`, SQLite backups/pilot/pilot.db, harici AI zorla kapalı), UI Vite 5173 gerçek mod → 18020 (eski 5173 önizlemesi kapatıldı; 18010 API ve demo 5174/18002/PG 15461 duruyor). Pilot hesabı/bağlantı kullanıcı komutlarını bekliyor; canlı Trendyol isteği yok.
Trendyol canlı doğrulama (salt okunur): senkron başarılı ama veri boş (0 sipariş/90 gün, 0 onaylı ürün, 16 onaysız ürün, 0 hakediş/iade). Düzeltme: iade `content: null` → boş liste. Yeni: `scripts/trendyol_probe.py` (yalnız şema), `pilot_env sync-trendyol`. Bayraklar/MaviAPI kapalı, otomatik senkron yok. Pilot UI 5173 → API 18020 çalışıyor.
Trendyol teşhis: `scripts/trendyol_teshis.py` (yalnız kod/sayı). Sonuç: bağlantı ve sorgular doğru, mağaza veri açısından boş (16 ürün onay bekliyor, sipariş/hakediş/iade yok). Adaptör V2 `/products/approved` kullanıyor (doğru). Pilot UI 5173 → 18020 değişmedi; kodda/arayüzde değişiklik yok.
Oturum 13 son: (1) Trendyol bağlantı/boş mağaza düzeltmeleri: `magaza_durumu` (onaylı/onay bekleyen/reddedilen sayıları), bağlantı testi ve senkron mesajları açıklayıcı, Veri durumu paneline "Satıcı hesabı" bölümü + teşhis, karşılama rehberi bağlantı varken artık yeniden bağlamayı istemiyor, genel pazar kataloğu boş mesajı satıcı verisinden ayrımı söylüyor. (2) MI1 ürün detay ekranı. pytest 319 passed, 4 skipped; React build ok. Tarayıcıda yeni ekranlar denenmedi (giriş gerektirir). Pilot API 18020 yeniden başlatıldı (yeni kodla), UI 5173.
Oturum 13 MI turu: MI2–MI8 uygulandı (bkz. TASK_QUEUE "MI güncelleme"). Yeni: `analytics/market_intel.py`, `providers/maviapi_zengin.py`, `services/market_scheduler.py`, `scripts/mi_preview.py` (sentetik, `backups/mi-qa/`), React `category-explorer.tsx`/`product-detail.tsx`, `/pazar/*` uçları. Doğrulama: pytest 325 passed, 4 skipped (son tam koşu), React build ok, `check-market-intel.mjs` geçti (sentetik). PG/RLS kontrolü ÇALIŞTIRILMADI (şema/rol değişmedi). Çalışan süreçlerim: pilot API 18020 + Vite 5173 (pilot), demo 5174/18002/PG 15461, 18010. Zamanlayıcı ve MaviAPI KAPALI.

## Oturum 14 — Antigravity Devir Turu: Trendyol Web Scraper + Streamlit→React Eşleme (12 Aralık 2026)
- **Devir durumu:** Claude Code'un bıraktığı `dermaai/scraping/` (374 geçen test) ve `alembic/versions/0014_cok_platformlu_pazar.py` korundu; geri alma yapılmadı, eski Streamlit uygulaması silinmedi, ana DB'ye migration uygulanmadı, karantinadaki 864 ürün gerçek kataloğa aktarılmadı.
- **Trendyol Web Scraper tamamlama (şimdilik yalnız Trendyol; Amazon TR & Hepsiburada erteli, MaviAPI kapalı alternatif):**
  - `dermaai/scraping/model.py`, `adaptor.py`, `trendyol.py`, `motor.py`, `zamanlayici.py`: dinamik kategori ve alt kategori keşfi (`kategorileri_kesfet`, PROPS + BreadcrumbList + DOM, robots-yasak `?sst=`/`?q=`/`?pr=` temizliği, üst kategori bölge kalıtımı), çoklu satıcı tekliflerinin ayrılması (`satici_teklifleri`, tekil ürün korunur), izinli yorum özeti (`yorum_ozeti`, ham yorum ve yazar PII saklanmaz), DOM breadcrumb/puan/değerlendirme yedekleri, `DERMAAI_SCRAPE_PLATFORMLAR` ve `DERMAAI_SCRAPE_KATEGORI_KESIF` seçenekleri.
  - `dermaai/services/pazar_teklif.py`, `dermaai/cli.py`, `dermaai/api/main.py`: `kategorileri_kaydet`, `kategoriler`, `kataloga_aktar` (kalite kapısıyla DermaAI analiz kataloğuna köprü), CLI `scrape-discover` / `scrape-promote`, salt okunur `GET /pazar/toplayici-durumu` (0014 öncesi DB'lerde de güvenle çalışır).
- **Eski Streamlit → Yeni React özellik eşlemesi ve Pazar İstihbaratı deneyimi:**
  - `dermaai/analytics/pricing.py` + `api/main.py` + `frontend/src/product-detail.tsx`: çok faktörlü açıklanabilir ürün benzerliği (`benzer_urunler`, `GET /urunler/{id}/benzer`, ürün detayında "Benzer ürünler" paneli).
  - `dermaai/analytics/reviews.py` + `api/satis_router.py` + `frontend/src/sales-tools.tsx`: duygu analizi (`olumlu`/`notr`/`olumsuz` dağılımı + grafik + `olumlu_temalar` + `ihtiyac_firsatlari`).
  - `dermaai/analytics/advisor.py` + `services/analysis.py` + `frontend/src/pages.tsx`: satıcı hesabı olmadan `pazar_sorulari` karar kartları, odak bölgesi + serbest soru + hazır pazar soruları; `MLPage` (bölge/güven filtresi, Regresyon katsayı grafiği, K-Means dağılım grafiği, Apriori/sepet); `CompetitorsPage` (6 markaya kadar çoklu karşılaştırma ve detaylı rakip tablosu); `CollectionPage` (Trendyol web toplayıcı durum paneli).
  - `api/main.py` (`/ben` `satici_verisi_var`) + `frontend/src/api.ts` + `frontend/src/main.tsx`: satıcı hesabı olmayan kullanıcılar doğrudan Pazar özetinde (`/`) başlar.
- **Yeni testler ve fikstürler:** `tests/fixtures/scraping/trendyol_kategori.html`, `trendyol_urun_zengin.html`, `tests/test_trendyol_scraper_ve_analitik.py` (8 test), genişletilmiş `frontend/scripts/check-market-intel.mjs`.
- **Doğrulama sonuçları:**
  - Tam pytest: **382 passed, 4 skipped** (0 failed).
  - React derleme (`npm run build` / `tsc --noEmit && vite build`): **geçti**.
  - Tarayıcı E2E (`frontend/scripts/check-market-intel.mjs`, sentetik `mi-preview`, satıcı hesabı yok, 1440px + 390px mobil + WCAG 2.1 AA `axe-core`): **geçti** (`check-market-intel: tamam`).
  - Çevrimdışı CLI dumanı (`scrape-discover trendyol tests/fixtures/scraping/trendyol_kategori.html`): **geçti**.
  - Yerel pilot ortamı: `127.0.0.1:18020` (`pilot_env serve`) + `127.0.0.1:5173` (Vite gerçek mod) çalışır durumda, MaviAPI ve canlı scraper KAPALI.
- **Açık kalan engeller:** Canlı Trendyol veri toplama ve MaviAPI için yazılı izin (BLOCKERS `B-MI`, `B-MI2`, `B-SCRAPE`), ana DB göçleri `0010–0014` kullanıcı onayı (`B14`), pilot Trendyol mağazasında onaylı ürün + ilk sipariş (`B-TY3`).


## 27.12.2026 • Akademik teslim

codex/dermaai-akademik-final dalında 0fdd6ef tabanından ayrı OBF araştırma merkezi açıldı. Kaynak depoda python -m akademik.aktar, belge ortamında python -m akademik.belge ve python -m akademik.paketle kullanılır. DERMAAI_ODEV_FINAL klasörü ve ZIP yerelde üretilir. Ana DB, main ve karantina değişmedi. 53.896 katalog, 23.518 beyan, 21.068 analiz, 7.749 etiketli. 67 test geçti, Playwright 10 ekran ile PDF indirmesini doğruladı. Sınırlamalar ve Windows kapanış uyarısı akademik/TESTLER.md içinde. Satıcı kimliği ve dağıtım hakkı doğrulanamadığı için Trendyol canlı veri kullanılmadı.


## 27.12.2026 • Kapsam değişikliği, yalnız Trendyol

Önceki teslim bu ödev için geçerli değil. Aktif giriş akademik/BASLAT.bat. Önceki kaynaklar akademik/onceki_kapsam altında pasif. Eski DB ve ZIP dosyaları korunuyor. Motor 5bdf486 salt okunur incelendi. Kaynak ve izin kontrolleri, ayrı SQLite, tarama ilerlemesi ve on soru kodlandı. Yazılı izin doğrulanamadı. Canlı komut kod 2 ile ilk istek öncesi durdu. Toplanan ve analiz edilen ürün 0. Yeni PDF, sunum ve paket yok. Sekiz koruma testi ile Playwright üzerinde beş bölüm ve on soru geçti. Gerçek ürün ayrıştırma, dolu DB ve model sonuçları doğrulanmadı. Ayrıntılar akademik/TARAMA_NOTU.md içinde.

## 28.12.2026 • Trendyol arşiv ödevi
GitHub duzeltme/satilabilir-surum 1b8bc81, yerel d000683 geçmişinin sekiz commit gerisinde. Yedek backup/odev-2812 ve backups/odev2812. Geliştirme gelistirme/trendyol-odev-2812 dalında. Önceki akademik, ticari ve izlenmeyen dosyalar korunuyor. Bu teslimin girişi odev/BASLAT.cmd, adresi http://127.0.0.1:8654. DermaAI-Odev-Final.zip yerel teslim, SHA256 984C8A8972E16DF591F13FA41C5F9EDEBD7C787862298A105A250F420D43F11C. Python 3.13 x64 bağımlılıkları ZIP içinde. Ticari Docker bağlamından hariç tutuldu.
04.12.2026 arşivi 864 kimlik, 290 marka, 45 alt kategori, sıfır geçersiz satır, bir ortak marka/ad çifti. odev/tarayici.cjs Chromium ile beş sayfa, altı grafik, filtreler, arama, sıralama, eşikler ve iki indirmeyi geçti. Üç arşiv kaydıyla yükleme ve bozuk dosyada geri dönüş gözlendi. odev/kontrol.py 335 grup, yedi kural, fiyat, puan, fayda, korelasyon, PDF metni, Excel, rapor, slayt yapısı ve soru sayısını doğruladı. Sunum PowerPoint içinde görsel olarak sınanmadı. ZIP ayrı dizinde pip --no-index ile kuruldu, pip check ve AppTest 864 geçti. Test bağlantısı kapandığında Windows 10054 günlüğü görüldü, hizmet sağlıklı. Edge açık. Canlı kaynak ve iki eski demo dosyası BLOCKERS.md içinde. Ana DB, Docker ve main değişmedi.
