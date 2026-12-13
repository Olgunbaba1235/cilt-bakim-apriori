#!/usr/bin/env bash
# Elle yedek + geri yükleme provası (canlı veritabanına dokunmaz). Günlük otomatik yedeği `yedek` hizmeti alır.
#   sudo ./yedekle.sh
source "$(dirname "$(readlink -f "$0")")/ortak.sh"
gereksinimler
SURUM=$(mevcut_surum) || hata "Kurulu sürüm yok."
AD=$(yedek_al "$SURUM")
dc "$SURUM" exec -T yedek sh /yedek.sh dogrula "$AD"
echo "Yedek: $KOK/yedek/$AD — sunucu dışına da kopyalayın."
