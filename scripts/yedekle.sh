#!/usr/bin/env bash
# PostgreSQL mantıksal yedeği (pg_dump, özel biçim). Kullanım: scripts/yedekle.sh [hedef_klasör]
# Saklama: YEDEK_SAKLAMA_GUN (varsayılan 14) günden eski yedekler silinir.
set -euo pipefail
HEDEF="${1:-backups}"
SAKLAMA="${YEDEK_SAKLAMA_GUN:-14}"
mkdir -p "$HEDEF"
DOSYA="$HEDEF/dermaai_$(date -u +%Y%m%dT%H%M%SZ).dump"
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc --no-owner' > "$DOSYA"
test -s "$DOSYA" || { echo "Yedek boş!" >&2; rm -f "$DOSYA"; exit 1; }
docker compose exec -T db pg_restore --list < "$DOSYA" > /dev/null   # yedeğin okunabildiğini doğrula
sha256sum "$DOSYA" > "$DOSYA.sha256"
find "$HEDEF" -name 'dermaai_*.dump*' -mtime +"$SAKLAMA" -delete
echo "Yedek: $DOSYA ($(du -h "$DOSYA" | cut -f1))"
