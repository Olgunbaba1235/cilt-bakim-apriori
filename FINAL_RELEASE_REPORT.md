# DermaAI — Nihai Sürüm Raporu (Final Release Report)

**Tarih:** 18 Aralık 2026 (doğrulama serisi: 13–18 Aralık 2026)  
**Ana depo dalı:** `dermaai-production` (yerel checkpoint; `main` birleştirmesi ve `git push` yapılmadı)  
**Bağımsız scraper deposu:** `C:\Users\dagde\dermaai-trendyol-engine` (`main`, yerel checkpoint; `git push` yapılmadı)  
**Hedef:** DermaAI'nin ortak Ubuntu VPS + merkezi Caddy ters vekili üzerinde kurulmayı bekleyen güvenli, kararlı ve doğrulanmış teknik sürümü.

---

## 1. Beş Ayrı Hazırlık Durumu

| Alan | Durum | Özet ve Sınır |
|---|---|---|
| **1. Teknik hazırlık** | **HAZIR (yerel + izole Linux doğrulamalı)** | Tüm çekirdek analiz, ML, teklif/varyant, yönetişim (fail-closed), OBF açık veri kütüphanesi, PostgreSQL 16 / Redis 7.4, ortak Caddy VPS betikleri (`kur`/`guncelle`/`yedekle`/`geri-don`), bağımsız motor `ENGINE_EXTERNAL_STOP`, pilot/demo başlatma betikleri ve 11 tarayıcı kabul akışı doğrulandı. |
| **2. Güvenlik hazırlığı** | **HAZIR (düzeltilebilir HIGH/CRITICAL = 0)** | Üç üretim Docker imajında (`dermaai-app:local`, `dermaai-motor-react:local`, `dermaai-motor:local`) Trivy düzeltilebilir HIGH/CRITICAL açık sayısı **0**, gizli sızıntı **0**; Gitleaks (iki repo) **0**; `pip-audit` (iki repo) **0**; `npm audit` (tam + üretim) **0**. Kısıtlı PostgreSQL rolleri + RLS + kalıcı silme doğrulandı. Üretim TLS sertifikası ve harici değiştirilemez denetim günlüğü gerçek sunucu adımında tamamlanır. |
| **3. Pilot müşteri hazırlığı** | **KOŞULLU / SAHİP EYLEMİ BEKLİYOR** | Teknik pilot ortamı (`frontend/run-pilot-api.ps1`, `backups/pilot/pilot.db` şema `0016`) ve satıcı CSV/Excel + resmi Trendyol Satıcı API entegrasyonu hazır. Gerçek pilot müşteri yetkilendirmesi, hukuki belgeler (KVKK/sözleşme) ve gerçek sipariş/hakediş verisiyle doğrulama henüz yok (`OWNER_ACTIONS.md`). |
| **4. Gerçek üretim dağıtımı** | **BEKLİYOR (gerçek sunucu henüz kurulmadı)** | Ubuntu 24.04 kapsayıcısı üzerinde `kur.sh`, ortak Caddy + ikinci uygulama izolasyonu, `yedekle.sh`, `guncelle.sh` (yükseltme + bozuk derleme reddi + sağlıksız açılışta otomatik geri alma) ve `geri-don.sh` uçtan uca doğrulandı. **Gerçek uzak VPS, gerçek alan adı DNS A kaydı, Let's Encrypt sertifikası, `ufw` ve `--docker-kur` gerçek sunucuda henüz çalıştırılmadı** — yerel doğrulama gerçek üretim doğrulamasının yerine geçmez. |
| **5. Veri kullanım izinleri** | **KAPALI / HARİCİ ENGEL** | Trendyol canlı web taraması, MaviAPI, Roketfy, CosIng ve AB Safety Gate **KAPALI**dır (`TRENDYOL_PUBLIC_COLLECTION_ENABLED=false`, `DERMAAI_MOTOR_AUTOSYNC=false`). Open Beauty Facts (ODbL 1.0) yardımcı içerik kütüphanesi olarak atıflı, ayrı SQLite dosyasında ve müşteri verisinden tam izole durumdadır. |

---

## 2. Docker Güvenlik Denetimi ve Trivy Raporu

### 2.1 Uygulanan Sertleştirmeler
- **`Dockerfile` (`dermaai-app:local` / `dermaai-motor-app:local`):**
  - `apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*` (Debian 13 `libc6`, `libc-bin`, `openssl`, `libssl3t64`, `openssl-provider-legacy`, `libzstd1` yamaları).
  - `setuptools>=78.1.1` yükseltmesi (`setuptools 84.2.1`) ve derleme sonrası çalışma zamanında gerekmeyen `pip` paketinin kaldırılması (`python -m pip uninstall -y pip` — `pip/_vendor/bom.cdx.json` içindeki `setuptools@70.3.0` / `CVE-2025-47273` kalıntısını giderir).
- **`frontend/Dockerfile` (`dermaai-motor-react:local` / `dermaai-web:*`):**
  - Çalışma zamanı katmanında `apk upgrade --no-cache` (`busybox`, `libssl3`, `libcrypto3`, `ssl_client` yamaları).
  - Çalışma zamanında kullanılmayan `npm` ve `corepack` paketlerinin kaldırılması (`/usr/local/lib/node_modules/npm`, `/usr/local/lib/node_modules/corepack`, `/usr/local/bin/npm|npx|corepack`) — CRITICAL `cross-spawn` (`CVE-2026-137199`) dahil 35 `node-pkg` açığını tamamen ortadan kaldırdı.
- **`C:\Users\dagde\dermaai-trendyol-engine\Dockerfile` (`dermaai-motor:local`):**
  - `apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*` (9 Debian HIGH açığı giderildi).

### 2.2 Sertleştirme Öncesi / Sonrası Trivy Özeti (`HIGH,CRITICAL`)

| İmaj | Önce (Düzeltilebilir) | Sonra (Düzeltilebilir) | Sonra (Düzeltmesiz) | CRITICAL | Gizli Sızıntı | Karantina Verisi (`data/legacy`, `arsiv`) | Sağlık Kontrolü |
|---|---:|---:|---:|---:|---:|---|---|
| `dermaai-app:local` | 10 (9 Debian + 1 `setuptools`) | **0** | 47 paket satırı (11 benzersiz CVE) | **0** | **0** | **YOK** (doğrulandı) | `GET /saglik` -> **200** |
| `dermaai-motor-react:local` | 42 (7 Alpine + 35 `npm`) | **0** | **0** | **0** | **0** | **YOK** (`npm` de yok) | `GET /` -> **200** |
| `dermaai-motor:local` | 9 (Debian) | **0** | 47 paket satırı (11 benzersiz CVE) | **0** | **0** | **YOK** | 57/57 birim testi + `health` OK |

### 2.3 Düzeltmesi Bulunmayan (Unfixed) Üst Akış Debian 13 CVE Envanteri
`dermaai-app:local` ve `dermaai-motor:local` imajları (`python:3.12-slim` / Debian 13.8) aynı 11 benzersiz düzeltmesiz `HIGH` Debian CVE'sini paylaşır (**0 `CRITICAL`**):

| CVE | Paket(ler) & Sürüm | Önem | İstismar Edilebilirlik Değerlendirmesi | Risk Azaltma Yöntemi |
|---|---|---|---|---|
| `CVE-2026-76642` | `util-linux` ailesi (`2.41.5-0+deb13u1`) | HIGH | **Çok düşük / uygulanamaz.** Ayrıcalıklı `mount` dış yardımcısı (`X-mount`) gerektirir. | Kapsayıcı root dışı (`USER dermaai`, uid 10001), `no-new-privileges:true`, `CAP_SYS_ADMIN` yok. |
| `CVE-2026-78408` | `util-linux` ailesi (`2.41.5-0+deb13u1`) | HIGH | **Çok düşük / uygulanamaz.** `nsenter --join-cgroup` ayrıcalıklı cgroup geçişi gerektirir. | Kapsayıcı root dışı, etkileşimsiz, cgroup yazma yetkisi yok. |
| `CVE-2026-78409` | `util-linux` ailesi (`2.41.5-0+deb13u1`) | HIGH | **Çok düşük / uygulanamaz.** `X-mount.subdir` mount işlemi gerektirir. | Kapsayıcı içinde mount çağrısı yapılmaz, root yetkisi yok. |
| `CVE-2026-78410` | `util-linux` ailesi (`2.41.5-0+deb13u1`) | HIGH | **Çok düşük / uygulanamaz.** Kısıtlı bind-mount yeniden yönlendirmesi gerektirir. | Kapsayıcı root dışı; bind-mount işlemi yalnız ana makine Docker daemon'ı tarafından yönetilir. |
| `CVE-2026-119373` | `libsqlite3-0` (`3.46.1-7+deb13u2`) | HIGH | **Düşük.** SQLite FTS5 uzantısında yığın taşması (DoS). | Üretim veritabanı PostgreSQL 16'dır. OBF kütüphanesi ve motor `catalog.sqlite3` FTS5 kullanmaz; kullanıcıdan ham SQLite dosyası kabul edilmez. |
| `CVE-2026-119374` | `libsqlite3-0` (`3.46.1-7+deb13u2`) | HIGH | **Düşük.** Bozuk/kötü amaçlı FTS5 dizini gerektirir. | FTS5 kullanılmaz; OBF SQLite dosyası yalnız yönetici CLI (`acik-veri-aktar`) ile doğrulanmış CSV/TSV'den üretilir. |
| `CVE-2026-119379` | `libsqlite3-0` (`3.46.1-7+deb13u2`) | HIGH | **Uygulanamaz.** SQLite session changeset işleme gerektirir. | Uygulama ve motor SQLite session/changeset API'sini kullanmaz. |
| `CVE-2026-54369` | `libacl1` (`2.3.2-2+b1`) | HIGH | **Çok düşük.** Yerel POSIX ACL sembolik bağ yetki yükseltmesi. | Kapsayıcı root dışı (`uid 10001`), `no-new-privileges:true`, ana dosya sistemi bağlı değil. |
| `CVE-2025-69720` | `ncurses` (`6.5+20250216-2`) | HIGH | **Uygulanamaz.** Kötü amaçlı `terminfo`/TTY girişi gerektirir. | Başsız (headless) web API, worker ve motor servisi; dışarıdan etkileşimli TTY erişimi yok. |
| `CVE-2026-16742` | `libsystemd0`, `libudev1` (`257.13-1~deb13u1`) | HIGH | **Uygulanamaz.** `systemd-homed` yerel yetki yükseltmesi. | Docker kapsayıcısında `systemd` ve `systemd-homed` kurulu/çalışır değildir. |
| `CVE-2026-9538` | `perl-base` (`5.40.1-6+deb13u1`, `fix_deferred`) | HIGH | **Uygulanamaz.** Perl `Archive::Tar` DoS. | Uygulama ve motor Perl veya `Archive::Tar` çalıştırmaz. |

*(Not: Debian `trixie-security` bu paketler için yama yayımladığında bir sonraki `docker build` katmanı `apt-get upgrade` ile güncellemeleri otomatik alacaktır.)*

### 2.4 Diğer Güvenlik Taramaları
- **Gitleaks (`zricethezav/gitleaks`):** Ana depo (36 commit, 4,66 MB) → **0 sızıntı**; Motor deposu (4 commit, 160,5 KB) → **0 sızıntı**.
- **`pip-audit` (2.10.1):** DermaAI `.venv` → **0 açık**; Motor `requirements.txt` → **0 açık**.
- **`npm audit`:** `frontend` üretim (`--omit=dev`) ve tam tarama → **0 açık**.

---

## 3. Nihai Regresyon ve Doğrulama Matrisi

| Test Paketi | Ortam | Sonuç | Not |
|---|---|---|---|
| Tam `pytest` paketi | İzole PostgreSQL 16 + Redis 7.4 | **480 geçti, 2 atlandı** | `test_etl.py` PG danışma kilidi ve `test_saglayicilar_guvenlik.py` gerçek Redis testi geçti |
| `tests/test_postgres.py` (`DERMAAI_TEST_PG=1`) | İzole PostgreSQL 16 (`0016` + legacy) | **1 geçti** | Yukarıdaki atlanan #1 ayrıca doğrulandı |
| `scripts.qa_demo_env security-final` | İzole PostgreSQL 16, kısıtlı `dermaai_final_test_app` rolü | **1 geçti** | Yukarıdaki atlanan #2 (RLS + kalıcı silme) ayrıca doğrulandı |
| Son yama sonrası `pytest` (SQLite) | Windows `.venv` | **479 geçti, 4 atlandı** | Yeni eklenen `test_imaj_sertlestirme_ve_pilot_demo_baslatma_betikleri` dahil (toplam **483** benzersiz testin tamamı doğrulandı) |
| `scripts.check_native_postgres` | İzole PostgreSQL 16 | **GEÇTİ** | Şema `0016`, roller, RLS, motor V2 autosync, 100k ürün p95 **2,3 ms**, soğuk geri yükleme (1191 dosya) |
| `scripts.check_redis_recovery` | İzole Redis 7.4.11 | **GEÇTİ** | Ortak kota, bellek baskısı (`maxmemory`), kesinti, AOF yeniden başlatma |
| Bağımsız motor (`dermaai-trendyol-engine`) | `dermaai-motor:local` kapsayıcı içi | **57/57 geçti** | `test_external_stop`, `test_lease`, `test_docker_guard`, `test_automation`, `test_engine` |
| Frontend TypeScript (`tsc --noEmit`) | `frontend/` | **Temiz (0 hata)** | `npm run build` Docker imaj derlemesinde temiz geçti |
| Tarayıcı: `check-motor-catalog-journey.mjs` | İzole API + Vite (`gercek` mod, sentetik) | **GEÇTİ** | 1440/390 px, axe WCAG 2.1 AA, 0 konsol hatası (teklif, varyant, kardeş varyant, kategori CSV, ML ratingCount/K-Means/regresyon, danışman) |
| Tarayıcı: `check-commercial-demo.mjs` | İzole Demo API + `commercial_preview` + TLS Vite | **GEÇTİ** | 1440/390 px, axe, 0 hata (tanıtım, demo talebi, karşılama, takip, hesap, destek, Excel indirme, >7 gün dürüst boş haftalık özet, yönetim 403) |
| Önceki 9 tarayıcı akışı (Oturum 17) | İzole ortam (değişmeyen UI kodları) | **9/9 GEÇTİ** | `quality`, `security`, `analysis`, `market-intel`, `market-journey`, `offers`, `sales-tools`, `action-manager`, `e2e-customer` |
| Pilot & Demo başlatma denetimleri | Yerel (`-CheckOnly`) | **GEÇTİ** | `run-pilot-api.ps1 -CheckOnly` (`pilot.db` 0016), `run-demo-api.ps1 -ClusterDir backups\codex-demo-1797103813061 -CheckOnly` (0016, geçici PG temiz kapandı) |

### Atlanan Testlerin Gerekçeleri (SQLite Koşusunda 4 Atlanan)
1. `tests/test_etl.py:113` — PostgreSQL danışma kilidi testi (`sqlite` üzerinde çalışmaz; **izole PG16 koşusunda GEÇTİ**).
2. `tests/test_postgres.py:12` — `DERMAAI_TEST_PG=1` gerektirir (**izole PG16 koşusunda GEÇTİ**).
3. `tests/test_saglayicilar_guvenlik.py:106` — `TEST_REDIS_URL` gerektirir (**izole Redis 7.4 koşusunda GEÇTİ**).
4. `tests/test_security_postgres_final.py:19` — `DERMAAI_FINAL_PG` kısıtlı rol kümesi gerektirir (**`qa_demo_env security-final` koşusunda GEÇTİ**).

---

## 4. Linux VPS, Ortak Sunucu (Caddy) ve Docker Yönetişim Doğrulaması

- **Ubuntu 24.04 VPS testi (`dermaai-vpstest-host`):**
  - `deploy/vps/kur.sh`: Sıfırdan kurulum geçti (`4ba7939f4bc3`). DermaAI kapsayıcılarında **0 yayımlanan port** (yalnız `edge-proxy-caddy-1` 18080/18443).
  - **Kaynak limitleri doğrulandı (`docker inspect`):** `db` 768 MB / 1.0 CPU, `redis` 192 MB / 0.25 CPU, `api` 1 GB / 1.5 CPU, `worker` 768 MB / 1.0 CPU, `web` 256 MB / 0.5 CPU, `yedek` 256 MB / 0.5 CPU, `caddy` 256 MB / 0.5 CPU.
  - **Ağ izolasyonu ve gerçek istemci IP'si:** `web` → `db:5432` ve `redis:6379` engelli; uyuşmayan `Host` başlığı `421 Misdirected Request`; Caddy → `web` → `api` üzerinden gelen isteklerde Redis hız sınırı anahtarı gerçek istemci IP'sini (`192.168.16.4`) kaydetti (`web` veya `caddy` IP'si değil).
  - **Ortak sunucu (TeklifFlow simülasyonu):** Aynı `edge-proxy` Caddy arkasında ayrı `edge-ortaktest` ağıyla `ortaktest.localhost` birlikte 200 döndü; iki uygulama arasında ağ erişimi engelli; DermaAI yükseltmesi `/opt/edge/compose.yml` ve `ortaktest.caddy` dosyalarına dokunmadı (SHA-256 doğrulandı).
  - **Yaşam döngüsü betikleri:**
    - `yedekle.sh`: Yedek + geri yükleme provası (`sema=0016 tablo=40`) + `kaynak_durumu.json` kopyalama geçti.
    - `guncelle.sh`: (1) Başarılı sürüm yükseltme (`4ba7939f4bc3 → 4ba7939f4bc3-v2`) geçti; (2) bozuk Dockerfile derlemesi yayındaki API'yi durdurmadan reddedildi; (3) sağlıksız açılan sürüm otomatik algılanıp önceki sağlıklı sürüme geri döndü.
    - `geri-don.sh`: (1) Bozuk yedek servisleri durdurmadan reddedildi; (2) elle önceki sürüme dönüş geçti; (3) `--yedek <dump> --evet` ile veritabanı geri yüklendi ve önceki veritabanı silinmeyip `dermaai_onceki_20261213213759` olarak korundu.
- **Docker Yönetişim & Motor `ENGINE_EXTERNAL_STOP` (`dermaai-motor-v3test`, `fixture` modu):**
  - `yonetisim` birimi `api`/`worker` için yazılabilir (`uid=10001 dermaai`), `motor` için salt okunur (`/yonetisim:ro`) doğrulandı.
  - `kaynak-durdur trendyol_web` → `/app/data/yonetisim/motor.STOP` yazıldı → `worker` durdurmayı gördü → `motor` `stop_requested=true`, `running:healthy` kalarak `tick` görevini atladı.
  - `kaynak-ac trendyol_web` → kaynak açıldı, **`motor.STOP` korundu** (motor kendiliğinden başlamadı).
  - `motor-durdurma-kaldir` → `motor.STOP` kalktı, motor `stop_requested=false` oldu.
- **Open Beauty Facts (ODbL 1.0):**
  - Hem VPS yığınında hem `dermaai-motor-v3test` React geçidinde doğrulandı: atıf ve ODbL lisans bağlantıları sunuluyor; `/acik-veri/dagitim` SQLite kopyası yalnız `{'urun', 'meta'}` tablolarını içeriyor (sıfır müşteri verisi); `kaynak-durdur open_beauty_facts` anında **403** döndürüyor.
- **Temizlik:** Geçici tüm test kapsayıcıları (`dermaai-vpstest-*`, `edge-proxy-caddy-1`, `ortaktest-web`, `dermaai-motor-v3test-*`) durduruldu, veriler ve birimler silinmedi; Docker Desktop temizce durduruldu. Diğer projelere (`TeklifFlow`, `AjanFlow`, `b2b-v22`) dokunulmadı.

---

## 5. Ürün Deneyimi ve Düzeltilen Teknik Kusurlar
1. **`frontend/scripts/check-commercial-demo.mjs`:** 4 Aralık karantina demo arşivi 7 günden eski olduğunda `/analiz/haftalik-ozet`'in dürüstçe döndürdüğü `"Son 7 günde uygun bir gözlem bulunamadı."` durumunu zaman aşımına düşmeden doğrulayacak şekilde düzeltildi (7 gün içi gözlem varsa haftalık Excel indirmesi yine zorunlu sınanır).
2. **`scripts/qa_demo_env.py` ve `frontend/run-demo-api.ps1`:** `-CheckOnly` sırasında başlatılan geçici PostgreSQL sürecinin kontrol sonunda temizce durdurulması sağlandı; `-Stop` anahtarı eklendi.
3. **`scripts/pilot_env.py` ve `frontend/run-pilot-api.ps1`:** Pilot API başlatıcısı eklendi (`-CheckOnly` destekli), mevcut `pilot.db` için göç uygulamadan şema başı doğrulaması eklendi ve kabuktan sızabilecek `TRENDYOL_PUBLIC_COLLECTION_ENABLED` / `DERMAAI_EXTERNAL_AI_ENABLED` / `DERMAAI_FILE_IMPORT_MODE` değişkenlerine karşı sertleştirildi.
4. **`landing/index.html` ve `.env.example`:** Tanıtım sayfasının canlı bağlantıların kapalı olduğu, Trendyol ile ortaklık bulunmadığı ve demo verisinin ticari karar verisi olmadığı beyanlarıyla tutarlı olduğu doğrulandı.
