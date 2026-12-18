# Ubuntu VPS kurulumu (ortak ters vekil, TeklifFlow ile aynı sunucu)

## Yerleşim

```
/opt/edge/                  ortak ters vekil (Caddy, 80/443) — uygulamalardan bağımsız proje: edge-proxy
  compose.yml, Caddyfile, sites/dermaai.caddy
/opt/dermaai/
  releases/<sürüm>/         açılmış sürüm paketleri (silinmez; geri dönüş bunlardan yapılır)
  current -> releases/<sürüm>
  shared/dermaai.env        sırlar (yalnız root; bir kez üretilir, üzerine yazılmaz)
  yedek/                    veritabanı yedekleri
```

| Ağ | Üyeler | Not |
|---|---|---|
| `edge-dermaai` | Caddy, `web` | Başka uygulamanın kapsayıcıları bu ağa bağlanmaz |
| `dermaai_app` (iç) | `web`, `api` | |
| `dermaai_data` (iç) | `api`, `worker`, `db`, `redis`, `yedek` | Dışarı çıkışı ve girişi yok |
| `dermaai_egress` | `api`, `worker` | Giden istekler |

Dışarıya yalnız Caddy port açar. DermaAI kendi PostgreSQL'ini ve birimlerini kullanır. Varsayılan sınırlar: db 768 MB, redis 192 MB, api 1 GB, worker 768 MB, web 256 MB, yedek 256 MB, Caddy 256 MB (`dermaai.env` içinde `DERMAAI_<SERVİS>_BELLEK` ile değiştirilir). TeklifFlow ile birlikte **en az 8 GB** RAM'li sunucu önerilir (ölçülmedi, tahmindir).

Trendyol canlı toplama, bağımsız motor, eski Streamlit arayüzü ve tanıtım sayfası bu kurulumda **yayımlanmaz**.

## Ön hazırlık

1. Alt alan adının (ör. `dermaai.ornek.com`) A kaydı sunucuya yönlensin; sertifikayı Caddy kendisi alır.
2. Güvenlik duvarı (betik bunu kendiliğinden yapmaz): `ufw allow OpenSSH && ufw allow 80,443/tcp && ufw enable`. Docker'ın yayımladığı portlar ufw'yi atlar; bu kurulumda yalnız 80/443 yayımlanır.
3. 80/443 başka bir programda olmamalı. TeklifFlow kendi vekilini kullanıyorsa önce ortak vekile taşınması gerekir.

## Paket, kurulum, güncelleme

Geliştirme makinesinde (push gerekmez):

```bash
bash scripts/surum_paketi.sh            # dist/dermaai-<sürüm>.tar.gz + .sha256
scp dist/dermaai-<sürüm>.tar.gz* kullanici@sunucu:
```

Sunucuda:

```bash
tar -xzf dermaai-<sürüm>.tar.gz
sudo bash dermaai-<sürüm>/deploy/vps/kur.sh "$PWD/dermaai-<sürüm>.tar.gz" --alan dermaai.ornek.com --docker-kur   # yalnız ilk kez
sudo bash dermaai-<sürüm>/deploy/vps/guncelle.sh "$PWD/dermaai-<yeni>.tar.gz"                                  # sonraki sürümler
sudo bash /opt/dermaai/current/deploy/vps/yedekle.sh                                                            # elle yedek + prova
sudo bash /opt/dermaai/current/deploy/vps/geri-don.sh                                                           # önceki sürüm
sudo bash /opt/dermaai/current/deploy/vps/geri-don.sh --yedek dermaai_<zaman>.dump --evet                       # yedek yükle
```

`guncelle.sh` yeni imajı derleyemezse yayındaki sürüme dokunmaz; yeni sürüm sağlıklı açılmazsa öncekine, şema değiştiyse güncelleme öncesi yedekle döner. Geri yükleme mevcut veritabanını silmez, `dermaai_onceki_<zaman>` adıyla saklar.

**Sırlar:** `shared/dermaai.env` dosyasının bir kopyasını sunucu dışında saklayın; `FERNET_KEY` olmadan satıcı API anahtarları çözülemez. Yedekleri de sunucu dışına kopyalayın (betik kopyalamaz).

## İçerik kütüphanesi (Open Beauty Facts)

```bash
curl -L -o obf.csv.gz https://static.openbeautyfacts.org/data/en.openbeautyfacts.org.products.csv.gz
docker compose -p dermaai cp obf.csv.gz api:/tmp/obf.csv.gz
docker compose -p dermaai exec api python -m dermaai.cli acik-veri-aktar /tmp/obf.csv.gz
```

## TeklifFlow'u sonradan eklemek

`/opt/edge/compose.yml` içinde Caddy'ye `edge-teklifflow` ağını ekleyin, TeklifFlow'un web servisini o ağa benzersiz bir takma adla (`teklifflow-web`) bağlayın, `/opt/edge/sites/teklifflow.caddy` yazın ve `docker compose up -d`. DermaAI dosyalarında değişiklik gerekmez. DermaAI betikleri var olan `/opt/edge` yapılandırmasının üzerine yazmaz.

## Sınırlar

- **18 Aralık 2026 doğrulama kapsamı:** `kur.sh`, ortak Caddy (`edge-proxy`) + ikinci uygulama ağ izolasyonu, kaynak limitleri, gerçek istemci IP aktarımı, ODbL indirme/durdurma, `yedekle.sh`, `guncelle.sh` (başarılı yükseltme, bozuk derlemede kesintisiz ret, sağlıksız açılışta otomatik geri alma) ve `geri-don.sh` (bozuk yedek reddi, önceki sürüme dönüş, önceki veritabanını `dermaai_onceki_*` olarak koruyarak yedek yükleme) Ubuntu 24.04 test kapsayıcısında uçtan uca sınandı ve geçti.
- **Henüz gerçek ortamda sınanmayanlar:** Gerçek uzak VPS sunucusu, gerçek alan adı DNS A kaydı, Let's Encrypt sertifika alımı, `ufw` yapılandırması ve `--docker-kur` yolu (gerçek üretim kurulumunda ilk kez doğrulanır).
- Başlangıçta platform yöneticisi yoktur (`PLATFORM_ADMIN_USER_IDS`); SMTP, ödeme ve dış yapay zekâ kapalıdır.
- Hukuki uygunluk garantisi verilmez; bkz. `docs/KAYNAK_ARASTIRMASI.md`.
