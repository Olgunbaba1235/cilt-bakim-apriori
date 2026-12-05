#!/usr/bin/env bash
# Yedeği geri yükler. VERİTABANINDAKİ MEVCUT VERİNİN ÜZERİNE YAZAR.
# Kullanım: scripts/geri_yukle.sh backups/dermaai_....dump --evet
set -euo pipefail
DOSYA="${1:?yedek dosyası gerekli}"
[[ "${2:-}" == "--evet" ]] || { echo "Mevcut veritabanının üzerine yazılacak. Onay için ikinci argüman olarak --evet verin." >&2; exit 2; }
if [[ -f "$DOSYA.sha256" ]]; then sha256sum -c "$DOSYA.sha256"; fi
docker compose stop api ui worker landing
docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --single-transaction' < "$DOSYA"
docker compose run --rm migrate          # şema sürümü yedekten eskiyse güncelle
docker compose start api ui worker landing
echo "Geri yükleme tamamlandı: $DOSYA"
