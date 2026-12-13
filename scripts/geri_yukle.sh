#!/usr/bin/env bash
# Yedeği geri yükler. VERİTABANINDAKİ MEVCUT VERİNİN ÜZERİNE YAZAR.
# Kullanım: scripts/geri_yukle.sh backups/dermaai_....dump --evet
set -euo pipefail
DOSYA="${1:?yedek dosyası gerekli}"
[[ "${2:-}" == "--evet" ]] || { echo "Mevcut veritabanının üzerine yazılacak. Onay için ikinci argüman olarak --evet verin." >&2; exit 2; }
[[ -s "$DOSYA" && -s "$DOSYA.sha256" ]] || { echo "Yedek veya SHA-256 kaydı eksik." >&2; exit 1; }
read -r BEKLENEN _ < "$DOSYA.sha256"
GERCEK=$(sha256sum < "$DOSYA")
[[ "$BEKLENEN" =~ ^[[:xdigit:]]{64}$ && "${GERCEK%% *}" == "$BEKLENEN" ]] ||
  { echo "Yedek SHA-256 doğrulaması başarısız." >&2; exit 1; }
docker compose stop api ui worker landing
docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --single-transaction' < "$DOSYA"
docker compose run --rm migrate          # şema sürümü yedekten eskiyse güncelle
docker compose start api ui worker landing
echo "Geri yükleme tamamlandı: $DOSYA"
