"""Veri yönetişimi: merkezi kaynak kaydı (`kaynaklar.json`) ve fail-closed karar motoru."""
from .motor import (ALANLAR, KaynakEngellendi, alan_suz_gozlem, alan_suz_satir, canli_eksikler, durdur, durdurulanlar, gosterilebilir_tarama_kodlari,
                    izinli_alanlar, karar, kayit, kayitlar, sart_kos, ac)

__all__ = ["ALANLAR", "KaynakEngellendi", "alan_suz_gozlem", "alan_suz_satir", "canli_eksikler", "durdur", "durdurulanlar",
           "gosterilebilir_tarama_kodlari", "izinli_alanlar", "karar", "kayit", "kayitlar", "sart_kos", "ac"]
