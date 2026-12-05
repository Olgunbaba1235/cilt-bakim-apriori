"""Kurumsal renk paleti: koyu lacivert, beyaz, zümrüt yeşili."""

LACIVERT = "#0B1F3A"
LACIVERT_2 = "#16325C"
ZUMRUT = "#10B981"
ZUMRUT_KOYU = "#047857"
BEYAZ = "#FFFFFF"
GRI_ZEMIN = "#F5F7FA"
GRI_CIZGI = "#E2E8F0"
GRI_METIN = "#64748B"
UYARI = "#D97706"
HATA = "#DC2626"

# Kategorik seri sırası (renk körlüğüne dayanıklı, lacivert-zümrüt ağırlıklı)
SERI = [LACIVERT, ZUMRUT, "#3B82F6", "#F59E0B", "#8B5CF6", "#06B6D4", "#EF4444", "#84CC16", "#64748B", "#EC4899", "#14B8A6"]
SIRALI_ZUMRUT = [[0, "#ECFDF5"], [0.5, "#34D399"], [1, ZUMRUT_KOYU]]
SIRALI_LACIVERT = [[0, "#EFF6FF"], [0.5, "#60A5FA"], [1, LACIVERT]]
AYRISAN = [[0, HATA], [0.5, "#F8FAFC"], [1, ZUMRUT_KOYU]]
