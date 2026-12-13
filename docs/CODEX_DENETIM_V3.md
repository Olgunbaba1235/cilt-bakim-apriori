# V3 bağımsız denetim notu (13 Aralık 2026)

## Kapsam

Taban: uygulama deposu `5585ac5` (V3 öncesi checkpoint), dal `dermaai-production`. İncelenecek fark: `git diff 5585ac5`. Motor deposu (`dermaai-trendyol-engine`) kodu V3'te değişmedi.

| Alan | Dosyalar |
|---|---|
| Kaynak kaydı ve fail-closed kapı | `dermaai/governance/{kaynaklar.json,motor.py,ozellikler.py}` |
| Kapının uygulandığı yerler | `scraping/{izin,motor}.py`, `providers/market_data.py`, `services/{ingestion,collection,dataset,analysis,market_context,teklif_analiz,motor_aktarim}.py`, `api/main.py` |
| Açık lisanslı kütüphane | `dermaai/acik_veri/obf.py`, `api/yonetisim_router.py` |
| Durdurma | `cli.py`, `services/motor_durum.py` |
| KVKK dışa aktarım | `services/privacy.py`, `GET /hesap/veri-disa-aktar` |
| Arayüz | `frontend/src/{governance-pages.tsx,main.tsx,components/analytics.tsx}` |
| Dağıtım | `docker-compose.yml`, `Dockerfile`, `.env.example` |

## Denetçinin özellikle zorlaması gereken noktalar

1. Kapıyı atlayan bir okuma veya yazma yolu kalmış mı (rapor, dışa aktarım, danışman, ML önbelleği)?
2. `kaynak-durdur` sonrası: kayıtlı haftalık raporların indirilmesi 403 olur (rapor kaynağını saklamadığı için topluca kapatılır); satış aksiyonu önbelleği en çok 30 sn eski kalabilir. Başka saklanmış türev var mı (indirilmiş dosyalar geri alınamaz)?
3. `kosullu` kaynaklar (`trendyol_web`, `licensed_file`) için mevcut verinin gösterilmesine izin veriliyor; toplama ayrıca kapalı. Bu ayrım kabul edilebilir mi?
4. `trendyol_seller_api` kullanım koşulları doğrulanmadığı hâlde yalnız kendi kuruluşunda çalışır durumda bırakıldı.
5. `synthetic` için kayıt girdisi yok; demo/test ayrımı mevcut mekanizmaya dayanıyor.
6. `privacy.musteri_verisi` kuruluşa bağlı bir tabloyu atlıyor mu (ör. ileride eklenen)?
7. Kalıcı durdurma dosyası bozulursa tüm kaynaklar durur (bilinçli).

## Doğrulama (bu oturum, Windows)

| Sınama | Sonuç |
|---|---|
| pytest, SQLite | V3 kapıları sonrası 474 geçti, 4 atlandı |
| pytest, geçici PostgreSQL 16 + Redis 7.4 (tüm paket, son kod) | 476 geçti, 2 atlandı (`test_postgres.py` yalnız CI; güvenlik testi ayrıca koşuldu) |
| `scripts.qa_demo_env security-final` (kısıtlı roller) | 1 geçti |
| `scripts.check_native_postgres` (göç, RLS, roller, soğuk geri yükleme) | geçti, şema 0016 |
| Motor `unittest` | 56/56 |
| `tsc --noEmit`, `npm run build` | temiz (paket boyutu uyarısı var) |
| `npm audit --omit=dev` | 0 açık |
| Compose yapılandırması (dört birleşim, `config -q`) | geçerli |
| Tarayıcı: quality, security, analysis (axe açık), market-intel, market-journey, offers (gerçek+demo), sales-tools, action-manager, e2e-customer | geçti |

Bu turda düzeltilen, V3 öncesinden kalan kusurlar: ısı haritası 390 px'te klavyeyle kaydırılamıyordu; bir PostgreSQL testi saat dilimi varsayıyordu; iki tarayıcı betiği eski arayüz metnine/davranışına bakıyordu; KVKK dışa aktarımı müşterinin yüklediği veriyi içermiyordu.

## Koşulmayanlar

- Docker imaj derlemesi ve kapsayıcı içi sınama (derleme yetkisi yok). Yeni `yonetisim` birimi ancak yeniden derlenen imajla doğru sahiplikte olur.
- `check-commercial-demo.mjs`, `check-motor-catalog-journey.mjs` (ayrı yönetici/etiketli veri kurulumu ister).
- `gitleaks` (makinede yok); yerine depo dosyaları bilinen gizli değerler ve anahtar kalıpları için tarandı.
- Manuel ekran okuyucu denetimi, üretim TLS, yük testi.
