#!/usr/bin/env bash
# Commit edilmiş HEAD'den VPS sürüm paketi üretir (push gerekmez). Karantina verisi ve arşiv .gitattributes export-ignore ile dışarıda kalır.
#   bash scripts/surum_paketi.sh   → dist/dermaai-<sürüm>.tar.gz(.sha256)
set -euo pipefail
cd "$(dirname "$0")/.."
git diff --quiet HEAD || { echo "Commit edilmemiş değişiklik var; paket yalnız commit'ten üretilir." >&2; exit 1; }
SURUM=$(git rev-parse --short=12 HEAD)
mkdir -p dist
PAKET="dist/dermaai-$SURUM.tar.gz"
git -c core.autocrlf=false archive --format=tar.gz --prefix="dermaai-$SURUM/" -o "$PAKET" HEAD
! tar -tzf "$PAKET" | grep -E "/(data/legacy|arsiv)/." || { echo "Paket karantina verisi içeriyor!" >&2; rm -f "$PAKET"; exit 1; }
(cd dist && sha256sum "$(basename "$PAKET")" > "$(basename "$PAKET").sha256")
echo "$PAKET"
