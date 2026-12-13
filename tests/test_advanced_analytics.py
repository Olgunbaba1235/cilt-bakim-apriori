"""Faz 4 doğrulamaları. Tarihsel örnekler yalnız test içindir."""

import numpy as np
import pandas as pd
import pytest

from dermaai.analytics import ingredients, market, pricing
from dermaai.ml import anomaly, segmentation, timeseries


def _gecmis(n=14, fiyat=lambda i: 100 * 1.02 ** i):
    return pd.DataFrame([
        {"zaman": zaman, "tarama_id": i + 1, "kaynak": "fixture", "kaynak_adi": None, "bolge": "Yüz",
         "urun_id": uid, "ad": "Ürün", "fiyat": fiyat(i) + uid * 0.01,
         "icerikler": ["Gliserin", "Gliserin"] if uid < (10 if i == 0 else 15) else []}
        for i, zaman in enumerate(pd.date_range("2026-01-01", periods=n, freq="2D", tz="UTC"))
        for uid in range(30)
    ])


def _tahmin(gecmis):
    return timeseries.endeks_tahmini(gecmis, timeseries.fiyat_endeksi(gecmis), "bolge")


def test_tahmin_yalniz_zaman_sirali_testte_tabani_gecerse_yayinlanir():
    gecmis = _gecmis()
    sonuc = _tahmin(gecmis)
    satir = sonuc["gruplar"][0]
    assert sonuc["yeterli"] and satir["mae"] < satir["taban_mae"] * 0.1
    assert satir["deneme"] == 8
    assert satir["zaman"] == gecmis["zaman"].max() + pd.Timedelta(days=2)
    assert satir["tahmin"] == pytest.approx(100 * 1.02 ** 14, rel=0.002)


@pytest.mark.parametrize("senaryo", ["kisa", "duzensiz", "kaynak", "degismiyor", "eslesme_yok"])
def test_tahmin_yetersizligi_sayisal_sonuc_vermez(senaryo):
    gecmis = _gecmis(1 if senaryo == "kisa" else 14, lambda i: 100 if senaryo == "degismiyor" else 100 * 1.02 ** i)
    son = gecmis["zaman"] == gecmis["zaman"].max()
    if senaryo == "duzensiz":
        gecmis.loc[son, "zaman"] += pd.Timedelta(days=1)
    if senaryo == "kaynak":
        gecmis.loc[son, "kaynak"] = "farkli"
    if senaryo == "eslesme_yok":
        gecmis.loc[son, "urun_id"] += 100
    sonuc = _tahmin(gecmis)
    assert not sonuc["yeterli"] and sonuc["gerekce"]
    assert all("tahmin" not in satir for satir in sonuc["gruplar"])


def test_icerik_trendi_ortak_urun_payini_kullanir():
    gecmis = _gecmis(2)
    r = ingredients.trend(gecmis)
    assert r["yeterli"] and r["eslesen_urun"] == 30
    assert r["satirlar"][0] == {"icerik": "Gliserin", "once_urun": 10, "son_urun": 15,
                               "once_pay": 33.33, "son_pay": 50.0, "fark_puan": 16.67}
    gecmis.loc[gecmis["tarama_id"] == 2, "kaynak"] = "farkli"
    assert not ingredients.trend(gecmis)["yeterli"]


def test_lisansli_inci_gozlemleri_basliktan_ayri_db_uzerinden_okunur(db_ortami):
    from dataclasses import replace

    from dermaai.config import ayarlar
    from dermaai.providers.licensed_file import oku_icerik
    from dermaai.services import accounts, analysis, ingestion

    cfg = replace(ayarlar(), min_urun=1)
    with db_ortami.oturum() as session:
        owner = accounts.kayit(session, "İzole test", "inci@example.invalid", "sadece-izole-test-2026")
        for day in (1, 2):
            header = "urun_id,ad,marka,kategori,fiyat,inci"
            records = [f"{i},Test ürünü,M,El Kremi,50,AQUA" + ("; Glycerin ; GLYCERIN" if day == 2 else "")
                       for i in range(1, 31)]
            ingestion.dosya_etl(session, *oku_icerik("\n".join([header, *records]).encode(),
                                "test.csv", "test", "fixture", f"2026-01-0{day}"), cfg=cfg)
        assert not analysis.icerik_trendi(session, analysis.Filtre(), owner.organizasyon_id, "gercek")["yeterli"]
        r = analysis.icerik_trendi(session, analysis.Filtre(), owner.organizasyon_id, "gercek", formulasyon=True)
        assert r["yeterli"] and r["eslesen_urun"] == 30 and r["satirlar"][0]["icerik"] == "glycerin"
        assert r["satirlar"][0]["fark_puan"] == 100 and len(r["gozlemler"]) == 2
        assert not analysis.icerik_trendi(session, analysis.Filtre(), owner.organizasyon_id, "demo", formulasyon=True)["yeterli"]


def test_birim_fiyat_kendi_emsali_degil_ve_ml_gram_ayri():
    df = pd.DataFrame([
        {"urun_id": i, "ad": "Ürün", "marka": "M", "yaprak_kategori": "K", "birim": "ml" if i <= 4 else "g",
         "birim_fiyat_100": fiyat}
        for i, fiyat in enumerate([10, 20, 30, 40, 100, 200, 300], start=1)
    ])
    r = pricing.birim_fiyat_karsilastir(df).set_index("urun_id")
    assert set(r.index) == {1, 2, 3, 4}
    assert r.loc[1, "emsal_medyan"] == 30 and r.loc[4, "emsal_medyan"] == 20
    assert r.loc[4, "emsal_fark_yuzde"] == 100 and r.loc[4, "emsal_urun"] == 3


def test_kume_yetersizliginde_metrik_uretilmez(gercek_df):
    df = gercek_df.head(100).assign(fiyat=10, puan=4.2, puan_sayisi=20)
    d, meta = segmentation.segmentle(df, k=8)
    assert d.empty and not meta["yeterli"] and "siluet" not in meta


def test_cogunluk_degismezken_buyuk_fiyat_sapmasi_isaretlenir():
    degisim = pd.DataFrame({"fiyat_degisim_yuzde": [0] * 22 + [1, -30]})
    sonuc = anomaly.degisim_anomalileri(degisim)
    assert sonuc["fiyat_degisim_yuzde"].tolist() == [-30]
    assert sonuc["z"].isna().all()


def test_kapsami_dusuk_hhi_ve_tek_kategori_firsati_gosterilmez(gercek_df):
    df = gercek_df.head(20).assign(yaprak_kategori="Tek kategori")
    df.loc[df.index[3:], "puan_sayisi"] = np.nan
    kategori = market.kategori_ozeti(df)
    assert kategori.iloc[0]["rekabet_kapsami"] <= 0.15
    assert pd.isna(kategori.iloc[0]["degerlendirme_yogunlasmasi_hhi"])
    assert market.kategori_firsat_skoru(kategori).empty
