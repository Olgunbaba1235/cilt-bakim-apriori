#!/usr/bin/env bash
# Elle geri dönüş.
#   sudo ./geri-don.sh                                   # önceki sürüme döner (veritabanı olduğu gibi kalır)
#   sudo ./geri-don.sh --yedek dermaai_....dump --evet   # ayrıca yedeği yükler; mevcut veritabanı silinmez, yeniden adlandırılır
source "$(dirname "$(readlink -f "$0")")/ortak.sh"
YEDEK=""; EVET=0
while [ $# -gt 0 ]; do
  case "$1" in
    --yedek) YEDEK="$(basename "$2")"; shift 2 ;;
    --evet) EVET=1; shift ;;
    *) hata "Bilinmeyen seçenek: $1" ;;
  esac
done
gereksinimler
SIMDI=$(mevcut_surum) || hata "Kurulu sürüm yok."
HEDEF=$(cat "$KOK/shared/onceki_surum" 2>/dev/null || true)
[ -n "$HEDEF" ] || { [ -n "$YEDEK" ] && HEDEF="$SIMDI"; } || hata "Kayıtlı önceki sürüm yok."
if [ -n "$YEDEK" ]; then
  [ "$EVET" = 1 ] || hata "Yedek yükleme için --evet gerekir."
  dc "$SIMDI" exec -T yedek sh /yedek.sh dogrula "$YEDEK"      # bozuk yedek, hizmetler durmadan reddedilir
  echo "Yükleme öncesi yedek: $(yedek_al "$SIMDI")"
fi
dc "$SIMDI" stop worker web api
if [ -n "$YEDEK" ]; then dc "$SIMDI" exec -T yedek sh /yedek.sh yukle "$YEDEK"; fi
yayina_al "$HEDEF" || hata "Sürüm açılamadı: $HEDEF"
surumu_isaretle "$HEDEF"
echo "Yayında: $HEDEF"
