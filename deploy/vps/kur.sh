#!/usr/bin/env bash
# İlk kurulum. Var olan sır dosyasını, ortak vekili ve veri birimlerini DEĞİŞTİRMEZ; hiçbir şey silmez.
#   sudo ./kur.sh dermaai-<sürüm>.tar.gz --alan dermaai.ornek.com [--koken https://...] [--tls internal] [--docker-kur]
source "$(dirname "$(readlink -f "$0")")/ortak.sh"

PAKET="${1:?paket gerekli}"; shift
ALAN=""; KOKEN=""; TLS=""; DOCKER_KUR=0
while [ $# -gt 0 ]; do
  case "$1" in
    --alan) ALAN="$2"; shift 2 ;;
    --koken) KOKEN="$2"; shift 2 ;;
    --tls) TLS="$2"; shift 2 ;;
    --docker-kur) DOCKER_KUR=1; shift ;;
    *) hata "Bilinmeyen seçenek: $1" ;;
  esac
done
[[ "$ALAN" =~ ^[A-Za-z0-9.-]+$ ]] || hata "--alan <alt alan adı> gerekli."
KOKEN="${KOKEN:-https://$ALAN}"
if [ "$DOCKER_KUR" = 1 ]; then apt-get update && apt-get install -y docker.io docker-compose-v2 openssl; fi
gereksinimler
command -v openssl >/dev/null || hata "openssl gerekli."

umask 077
mkdir -p "$KOK/shared" "$KOK/releases" "$KOK/yedek"
SURUM=$(umask 022; paketi_ac "$PAKET")

if [ ! -f "$ENVDOSYA" ]; then
  if docker volume inspect "${PROJE}_pgdata" >/dev/null 2>&1; then
    hata "Veritabanı birimi var ama sır dosyası yok ($ENVDOSYA). Sırlar yeniden üretilmez; dosyayı yedekten geri koyun."
  fi
  hex() { openssl rand -hex 24; }
  APP=$(hex); WRK=$(hex)
  cat > "$ENVDOSYA" <<SIR
POSTGRES_PASSWORD=$(hex)
APP_DB_PASSWORD=$APP
WORKER_DB_PASSWORD=$WRK
DERMAAI_APP_DATABASE_URL=postgresql+psycopg://dermaai_api:$APP@db:5432/dermaai
DERMAAI_WORKER_DATABASE_URL=postgresql+psycopg://dermaai_worker:$WRK@db:5432/dermaai
SECRET_KEY=$(openssl rand -hex 48)
FERNET_KEY=$(openssl rand -base64 32 | tr '+/' '-_')
DERMAAI_PUBLIC_ORIGIN=$KOKEN
DERMAAI_YEDEK_KLASORU=$KOK/yedek
TRENDYOL_PUBLIC_COLLECTION_ENABLED=false
DERMAAI_EXTERNAL_AI_ENABLED=false
SIR
  echo "Sırlar üretildi: $ENVDOSYA  (ayrıca, sunucu DIŞINDA güvenli bir yere kopyalayın; yedekler bu olmadan açılsa da satıcı anahtarları çözülemez)"
fi

# Ortak vekil: yalnız yoksa kurulur; var olan yapılandırmaya dokunulmaz.
docker network inspect edge-dermaai >/dev/null 2>&1 || docker network create edge-dermaai >/dev/null
if [ ! -f "$EDGE/compose.yml" ]; then
  mkdir -p "$EDGE/sites"; chmod 755 "$EDGE" "$EDGE/sites"
  cp "$KOK/releases/$SURUM/deploy/vps/proxy/compose.yml" "$KOK/releases/$SURUM/deploy/vps/proxy/Caddyfile" "$EDGE/"
  chmod 644 "$EDGE/compose.yml" "$EDGE/Caddyfile"
fi
SITE="$EDGE/sites/dermaai.caddy"
if [ ! -f "$SITE" ]; then
  { echo "$ALAN {"; [ -n "$TLS" ] && echo "    tls $TLS"; echo "    encode gzip"; echo "    reverse_proxy dermaai-web:8443"; echo "}"; } > "$SITE"
  chmod 644 "$SITE"
fi

dc "$SURUM" build api web
yayina_al "$SURUM" || hata "Servisler hazır olmadı. Günlük: docker compose -p $PROJE logs"
surumu_isaretle "$SURUM"
docker compose --project-directory "$EDGE" -f "$EDGE/compose.yml" up -d
echo "Kuruldu: $SURUM  ·  $KOKEN"
echo "İlk hesap: docker compose -p $PROJE exec api python -m dermaai.cli create-account --organizasyon <ad> --eposta <e-posta>"
