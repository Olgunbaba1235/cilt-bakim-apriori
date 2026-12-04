"""Trendyol cilt bakımı veri hattı: toplama → işleme → analiz → görselleştirme."""
from pathlib import Path

PROJE_KOKU = Path(__file__).resolve().parent.parent
HAM_KLASOR = PROJE_KOKU / "veri" / "ham"
ISLENMIS_KLASOR = PROJE_KOKU / "veri" / "islenmis"
