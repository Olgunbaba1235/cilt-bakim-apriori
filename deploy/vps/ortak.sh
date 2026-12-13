#!/usr/bin/env bash
# kur/guncelle/geri-don/yedekle betiklerinin ortak işlevleri. Doğrudan çalıştırılmaz.
set -euo pipefail

KOK="${DERMAAI_KOK:-/opt/dermaai}"
EDGE="${DERMAAI_EDGE_KOK:-/opt/edge}"
PROJE="${DERMAAI_PROJE:-dermaai}"
ENVDOSYA="$KOK/shared/dermaai.env"

hata() { echo "HATA: $*" >&2; exit 1; }
deger() { sed -n "s/^$1=//p" "$ENVDOSYA" | head -n 1; }

# dc <sürüm> <compose argümanları...>
dc() {
  local surum="$1"; shift
  local dizin="$KOK/releases/$surum"
  [ -f "$dizin/docker-compose.yml" ] || hata "Sürüm klasörü yok: $dizin"
  DERMAAI_SURUM="$surum" docker compose -p "$PROJE" --project-directory "$dizin" --env-file "$ENVDOSYA" \
    -f "$dizin/docker-compose.yml" -f "$dizin/deploy/vps/compose.vps.yml" "$@"
}

gereksinimler() {
  command -v docker >/dev/null || hata "Docker yok. Ubuntu: apt-get install -y docker.io docker-compose-v2 (ya da kur.sh --docker-kur)."
  local v; v=$(docker compose version --short 2>/dev/null | sed 's/^v//') || hata "docker compose v2 yok."
  [ "$(printf '%s\n2.24.0\n' "$v" | sort -V | head -n 1)" = "2.24.0" ] || hata "docker compose 2.24 veya üstü gerekli (bulunan: $v)."
}

# Paketi SHA-256 ile doğrular, releases/<sürüm> altına açar ve sürüm adını yazdırır.
paketi_ac() {
  local paket="$1" ad surum
  [ -s "$paket" ] && [ -s "$paket.sha256" ] || hata "Paket veya $paket.sha256 eksik."
  [ "$(cut -d' ' -f1 "$paket.sha256")" = "$(sha256sum "$paket" | cut -d' ' -f1)" ] || hata "Paket SHA-256 doğrulaması başarısız."
  ad=$(basename "$paket" .tar.gz); surum=${ad#dermaai-}
  [[ "$surum" =~ ^[A-Za-z0-9._-]+$ ]] && [ "$surum" != "$ad" ] || hata "Paket adı dermaai-<sürüm>.tar.gz olmalı."
  if [ ! -d "$KOK/releases/$surum" ]; then
    mkdir -p "$KOK/releases/$surum"
    tar -xzf "$paket" -C "$KOK/releases/$surum" --strip-components=1
  fi
  [ ! -e "$KOK/releases/$surum/data/legacy" ] || hata "Paket karantina verisi içeriyor; kurulmadı."
  echo "$surum"
}

# Kısıtlı veritabanı rolleri (docs/DEPLOYMENT.md). Parolalar komut satırına değil stdin'e yazılır.
roller() {
  local surum="$1" cift rol anahtar var fiil
  for cift in dermaai_api:APP_DB_PASSWORD dermaai_worker:WORKER_DB_PASSWORD; do
    rol=${cift%%:*}; anahtar=${cift##*:}
    var=$(dc "$surum" exec -T db psql -U dermaai -d dermaai -Atc "select 1 from pg_roles where rolname='$rol'")  || return 1
    fiil=CREATE; [ "$var" = "1" ] && fiil=ALTER
    printf "%s ROLE %s LOGIN PASSWORD '%s';\n" "$fiil" "$rol" "$(deger "$anahtar")" |
      dc "$surum" exec -T db psql -q -v ON_ERROR_STOP=1 -U dermaai -d dermaai || return 1
  done
}

yayina_al() {   # sürümü ayağa kaldırır; göç `migrate` hizmetinde çalışır. Başarısızsa 1 döner.
  local surum="$1"
  dc "$surum" up -d --wait --wait-timeout 180 db redis &&
  roller "$surum" &&
  dc "$surum" up -d --wait --wait-timeout 300 api web &&
  dc "$surum" up -d worker yedek
}

sema() { dc "$1" exec -T db psql -U dermaai -d dermaai -Atc "select version_num from alembic_version" 2>/dev/null || true; }

yedek_al() {   # veritabanı yedeği + kaynak durdurma durumu; yedek dosya adını yazdırır
  local surum="$1" ad
  ad=$(dc "$surum" exec -T yedek sh /yedek.sh al | sed -n 's/^Yedek: //p')
  [ -n "$ad" ] || hata "Yedek alınamadı."
  dc "$surum" exec -T api cat /app/data/yonetisim/kaynak_durumu.json > "$KOK/yedek/${ad%.dump}.kaynak_durumu.json" 2>/dev/null ||
    rm -f "$KOK/yedek/${ad%.dump}.kaynak_durumu.json"
  echo "$ad"
}

mevcut_surum() { [ -L "$KOK/current" ] && basename "$(readlink "$KOK/current")"; }
surumu_isaretle() {
  local yeni="$1" eski
  eski=$(mevcut_surum || true)
  [ -n "$eski" ] && [ "$eski" != "$yeni" ] && echo "$eski" > "$KOK/shared/onceki_surum"
  ln -sfn "$KOK/releases/$yeni" "$KOK/current"
}
