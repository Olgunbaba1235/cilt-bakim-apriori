"""Ürün fiyat özeti: elle hesaplanmış değerler; olmayan geçmiş uydurulmaz."""
import pandas as pd

from dermaai.analytics.pricing import fiyat_ozeti


def _seri(*satirlar):
    return pd.DataFrame({"zaman": pd.to_datetime([z for z, _ in satirlar]), "fiyat": [f for _, f in satirlar]})


def test_degisim_ve_uc_degerler_elle_hesap():
    g = _seri(("2026-11-01 00:00", 100.0), ("2026-11-24 00:00", 120.0), ("2026-11-30 00:00", 90.0), ("2026-12-01 00:00", 80.0))
    o = fiyat_ozeti(g)
    assert (o["gozlem"], o["en_dusuk"], o["en_yuksek"]) == (4, 80.0, 120.0)
    assert o["degisim"]["gunluk"]["onceki_fiyat"] == 90.0 and o["degisim"]["gunluk"]["yuzde"] == -11.1       # 80/90-1
    assert o["degisim"]["haftalik"]["onceki_fiyat"] == 120.0 and o["degisim"]["haftalik"]["yuzde"] == -33.3  # 80/120-1
    assert o["degisim"]["aylik"]["onceki_fiyat"] == 100.0 and o["degisim"]["aylik"]["tl"] == -20.0


def test_yeterince_eski_gozlem_yoksa_degisim_uydurulmaz():
    o = fiyat_ozeti(_seri(("2026-12-01 00:00", 80.0), ("2026-12-01 12:00", 85.0)))
    assert o["degisim"] == {"gunluk": None, "haftalik": None, "aylik": None}
    assert o["en_dusuk"] == 80.0 and o["en_yuksek"] == 85.0


def test_bos_veya_fiyatsiz_seri():
    assert fiyat_ozeti(pd.DataFrame(columns=["zaman", "fiyat"]))["gozlem"] == 0
    assert fiyat_ozeti(_seri(("2026-12-01 00:00", None)))["en_dusuk"] is None
