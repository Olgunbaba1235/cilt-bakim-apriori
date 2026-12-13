"""Çok platformlu pazar toplama motoru: adaptörler (ayrıştırma), izin kapısı, kibar toplayıcı, eşleştirme.

Varsayılan: CANLI TOPLAMA KAPALI. Adaptörler kayıtlı HTML ile çalışır; canlı istek yalnız `izin.py` koşulları sağlanırsa atılır."""
from .amazon_tr import AmazonTrAdaptoru
from .hepsiburada import HepsiburadaAdaptoru
from .trendyol import TrendyolAdaptoru

ADAPTORLER = {a.kod: a for a in (TrendyolAdaptoru(), AmazonTrAdaptoru(), HepsiburadaAdaptoru())}
PLATFORM_ADLARI = {k: a.ad for k, a in ADAPTORLER.items()}
