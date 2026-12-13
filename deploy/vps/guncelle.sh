#!/usr/bin/env bash
# Güncelleme: önce yedek, sonra yeni sürüm. Sağlık denetimi geçmezse önceki sürüme (gerekirse yedekle) kendiliğinden döner.
#   sudo ./guncelle.sh dermaai-<sürüm>.tar.gz
source "$(dirname "$(readlink -f "$0")")/ortak.sh"
PAKET="${1:?paket gerekli}"
gereksinimler
ESKI=$(mevcut_surum) || hata "Kurulu sürüm yok; önce kur.sh."
YENI=$(umask 022; paketi_ac "$PAKET")
[ "$YENI" != "$ESKI" ] || hata "Bu sürüm zaten yayında: $YENI"

dc "$YENI" build api web                       # derleme başarısızsa yayındaki sürüme hiç dokunulmaz
YEDEK=$(yedek_al "$ESKI"); echo "Güncelleme öncesi yedek: $YEDEK"
dc "$ESKI" exec -T yedek sh /yedek.sh dogrula "$YEDEK"
ONCEKI_SEMA=$(sema "$ESKI")
dc "$ESKI" stop worker web api
if yayina_al "$YENI"; then
  surumu_isaretle "$YENI"
  echo "Güncellendi: $ESKI → $YENI"
  exit 0
fi
echo "Yeni sürüm sağlıklı değil; $ESKI sürümüne dönülüyor." >&2
dc "$YENI" stop worker web api || true
if [ "$(sema "$ESKI")" != "$ONCEKI_SEMA" ]; then
  dc "$ESKI" exec -T yedek sh /yedek.sh yukle "$YEDEK"       # mevcut veritabanı silinmez, yeniden adlandırılır
fi
yayina_al "$ESKI" || hata "Önceki sürüm de açılamadı. Yedek: $KOK/yedek/$YEDEK"
exit 1
