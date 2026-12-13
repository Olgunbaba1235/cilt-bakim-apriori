#!/bin/sh
# Motor yığını veritabanı yedeği (yalnız bu yığının `db` hizmeti). Kullanım: al | dongu | saglik | dogrula DOSYA | yukle DOSYA
set -eu
D=/yedek
ARALIK=$((${DERMAAI_YEDEK_ARALIK_SAAT:-24} * 3600))
SAKLA=${DERMAAI_YEDEK_SAKLA_GUN:-14}
export PGHOST=db PGUSER=dermaai

son() { ls -1t "$D"/dermaai_*.dump 2>/dev/null | head -n 1; }
yas() { f=$(son); if [ -n "$f" ]; then echo $(($(date +%s) - $(stat -c %Y "$f"))); else echo 999999999; fi; }

denetle() {
  [ -f "$1" ] && [ -s "$1.sha256" ] && [ "$(cut -d' ' -f1 "$1.sha256")" = "$(sha256sum "$1" | cut -d' ' -f1)" ] ||
    { echo "Yedek ya da SHA-256 doğrulaması başarısız: $(basename "$1")" >&2; exit 1; }
}

al() {
  f="$D/dermaai_$(date -u +%Y%m%dT%H%M%SZ).dump"
  pg_dump -d dermaai -Fc -f "$f.tmp"
  pg_restore --list "$f.tmp" >/dev/null
  mv "$f.tmp" "$f"
  (cd "$D" && sha256sum "$(basename "$f")" >"$(basename "$f").sha256")
  # En yeni 3 yedek yaşına bakılmadan kalır.
  ls -1t "$D"/dermaai_*.dump | tail -n +4 | while read -r eski; do
    if [ -n "$(find "$eski" -mtime +"$SAKLA")" ]; then rm -f "$eski" "$eski.sha256"; fi
  done
  echo "Yedek: $(basename "$f")"
}

# Yedeği yeni bir veritabanına açar; hata olursa o veritabanı yarım kalır ama canlı veritabanına dokunulmaz.
ac() {
  dropdb --if-exists "$2"
  createdb "$2"
  pg_restore --exit-on-error -d "$2" "$1"
}

ozet() { psql -d "$1" -Atc "select 'sema=' || (select version_num from alembic_version) || ' tablo=' || count(*) from pg_tables where schemaname='public'"; }

case "${1:-}" in
  al) al ;;
  dongu)
    trap 'exit 0' TERM INT
    while true; do
      if [ "$(yas)" -ge "$ARALIK" ]; then sh "$0" al || echo "Yedek alınamadı" >&2; fi
      sleep 300 &
      wait $!
    done ;;
  saglik) [ "$(yas)" -lt $((ARALIK * 2)) ] ;;
  dogrula)
    denetle "$D/$2"
    trap 'dropdb --if-exists dermaai_dogrulama' EXIT
    ac "$D/$2" dermaai_dogrulama
    echo "Geri yükleme provası başarılı: $(ozet dermaai_dogrulama)" ;;
  yukle)
    denetle "$D/$2"
    ac "$D/$2" dermaai_yeni
    ozet dermaai_yeni
    eski="dermaai_onceki_$(date -u +%Y%m%d%H%M%S)"
    psql -d postgres -v ON_ERROR_STOP=1 -qAtc "select pg_terminate_backend(pid) from pg_stat_activity where datname = 'dermaai'" >/dev/null
    psql -d postgres -v ON_ERROR_STOP=1 -qc "alter database dermaai rename to $eski; alter database dermaai_yeni rename to dermaai"
    echo "Geri yüklendi. Önceki veritabanı silinmedi: $eski" ;;
  *) echo "Kullanım: al | dongu | saglik | dogrula DOSYA | yukle DOSYA" >&2; exit 2 ;;
esac
