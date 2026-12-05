"""ML ve analiz katmanı (gerçek Trendyol taraması üzerinde)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from sklearn.pipeline import Pipeline

from dermaai.analytics import advisor, market, pricing
from dermaai.ml import anomaly, apriori, regression, segmentation, timeseries


def test_regresyon_pipeline_ve_capraz_dogrulama(gercek_df):
    r = regression.degerlendir(gercek_df)
    assert r["yeterli"] and r["kat"] == 5
    p = r["performans"].set_index("model")
    assert {"Taban (ortalama)", "Ridge regresyon", "Random Forest"} <= set(p.index)
    assert p.loc["Taban (ortalama)", "r2_ort"] <= 0.05   # taban modelin anlamlı açıklama gücü yok
    assert p.loc["Random Forest", "r2_ort"] > p.loc["Taban (ortalama)", "r2_ort"]
    assert np.isfinite(p["mae_ort"]).all()


def test_regresyonda_olcekleme_pipeline_icinde():
    boru = regression._boru(regression.Ridge(), regression.SAYISAL)
    assert isinstance(boru, Pipeline) and list(boru.named_steps) == ["on_isleme", "model"]


def test_regresyon_sizinti_yok(gercek_df):
    """Hedefle aynı bilgiyi taşıyan sütun yoksa test R² eğitim R²'sinden belirgin yüksek olamaz."""
    X, y, _ = regression.ozellik_tablosu(gercek_df)
    assert "puan_sayisi" not in X.columns and "log_favori" not in X.columns


def test_eksik_hedefli_urunler_disarida_kalir(gercek_df):
    d = gercek_df.copy()
    d.loc[d.index[:50], "puan_sayisi"] = np.nan
    X, y, disarida = regression.ozellik_tablosu(d)
    assert disarida >= 50 and len(X) == len(y)


def test_apriori_ozellik_birlikteligi_etiketi(gercek_df):
    kur, meta = apriori.ozellik_birlikteligi(gercek_df)
    assert "sepeti değildir" in meta["tur"]
    assert len(kur) > 0 and (kur["lift"] > 0).all()
    ilk = kur.iloc[0]
    assert ilk["support"] * meta["islem"] == pytest.approx(ilk["birlikte"], abs=1)


def test_apriori_dogrulugu_kaba_kuvvetle():
    k = pd.DataFrame({"islem": [1, 1, 2, 2, 3, 3, 3, 4], "kalem": ["a", "b", "a", "b", "a", "b", "c", "c"]})
    kur = apriori.kurallar(k, "islem", min_support=0.1, min_confidence=0.1, min_adet=1)
    r = kur[(kur["oncul"] == "a") & (kur["sonuc"] == "b")].iloc[0]
    assert r["birlikte"] == 3 and r["confidence"] == 1.0 and r["support"] == 0.75
    assert r["lift"] == pytest.approx(1.0 / 0.75, rel=1e-3)


def test_segmentasyon_siluet(gercek_df):
    d, meta = segmentation.segmentle(gercek_df)
    assert meta["yeterli"] and -1 <= meta["siluet"] <= 1 and 2 <= meta["k"] <= 8
    assert d["segment"].notna().all()


def test_anomaliler(gercek_df):
    fa = anomaly.fiyat_anomalileri(gercek_df)
    assert (fa["z"].abs() >= 3.5).all()
    cd = anomaly.cok_degiskenli(gercek_df)
    assert 0 < len(cd) <= int(len(gercek_df) * 0.05)


def test_zaman_serisi_yetersiz_veride_calismaz(gercek_df):
    r = timeseries.fiyat_endeksi(gercek_df.assign(zaman=pd.Timestamp("2026-12-04")))
    assert r == {"yeterli": False, "mevcut_tarama": 1, "gerekli_tarama": timeseries.MIN_TARAMA}


def test_zaman_serisi_zincirleme_endeks():
    zaman = pd.date_range("2026-12-01", periods=4, freq="D")
    satirlar = [{"urun_id": u, "zaman": z, "fiyat": 100 * (1.1 ** i), "bolge": "Yüz"} for i, z in enumerate(zaman) for u in range(6)]
    r = timeseries.fiyat_endeksi(pd.DataFrame(satirlar))
    assert r["yeterli"] and r["endeks"]["endeks"].iloc[-1] == pytest.approx(133.1, rel=1e-3)


def test_kategori_ozeti_eksigi_sifir_saymaz(gercek_df):
    d = gercek_df.copy()
    d["puan_sayisi"] = np.nan
    oz = market.kategori_ozeti(d, "bolge")
    assert oz["toplam_degerlendirme"].isna().all() and oz["lider_marka"].isna().all()


def test_firsat_skorlari(gercek_df):
    f = market.kategori_firsat_skoru(market.kategori_ozeti(gercek_df))
    assert f["firsat_skoru"].between(0, 1).all() and (f["urun"] >= 5).all()
    uf = market.urun_firsat_skoru(gercek_df)
    assert uf["urun_firsat_skoru"].between(0, 1).all()


def test_rakip_karsilastirma(gercek_df):
    markalar = market.marka_ozeti(gercek_df)["marka"].head(3).tolist()
    r = market.rakip_karsilastir(gercek_df, markalar)
    assert set(r["ozet"]["marka"]) == set(markalar)
    assert market.marka_ozeti(gercek_df)["degerlendirme_payi"].sum() == pytest.approx(1.0)


def test_fiyat_bandi_kategori_icinde(gercek_df):
    b = market.fiyat_bandi(gercek_df)
    d = gercek_df.assign(b=b).dropna(subset=["b"])
    for _, g in d.groupby("yaprak_kategori"):
        if len(g) >= 8:
            sira = [b for b in ["Ekonomik", "Orta", "Üst-orta", "Premium"] if b in set(g["b"])]
            assert g.groupby("b")["fiyat"].max().reindex(sira).is_monotonic_increasing


@pytest.mark.parametrize("kural,esik,once,simdi,beklenen", [
    ("altina_duserse", 90, 100, 89, True), ("altina_duserse", 90, 85, 80, False), ("altina_duserse", 90, None, 80, True),
    ("yuzde_dusus", 10, 100, 90, True), ("yuzde_dusus", 10, 100, 91, False), ("yuzde_artis", 5, 100, 106, True),
    ("yuzde_dusus", 10, None, 50, False), ("yuzde_dusus", 10, 100, None, False),
])
def test_alarm_kurallari(kural, esik, once, simdi, beklenen):
    assert pricing.alarm_tetiklendi_mi(kural, esik, once, simdi) is beklenen


def test_fiyat_degisimleri():
    g = pd.DataFrame({"urun_id": [1, 2, 1, 2], "zaman": ["a", "a", "b", "b"], "fiyat": [100, 50, 90, 50],
                      "ad": "x", "marka": "m", "bolge": "Yüz", "yaprak_kategori": "k", "puan_sayisi": [10, 5, 12, 5],
                      "kampanyalar": [[], [], ["2. ürün"], []]})
    d = pricing.fiyat_degisimleri(g).set_index("urun_id")
    assert d.loc[1, "fiyat_degisim_yuzde"] == -10 and d.loc[1, "kampanya_degisti"] and d.loc[1, "yeni_degerlendirme"] == 2


def test_danisman_icgoruleri_kanitli(gercek_df):
    liste = advisor.icgoruler(gercek_df, "Tarama #1")
    assert liste and all(i.kanit and i.kaynak == "Tarama #1" for i in liste)
    assert {i.tur for i in liste} <= {"ilgi", "skor", "pazar"}  # kamu verisinden asla "satis" üretilmez


def test_satis_icgorusu_yalniz_satis_verisiyle():
    assert advisor.satis_icgoruleri(pd.DataFrame(), "x") == []
    oz = pd.DataFrame({"urun_adi": ["Krem", "Serum"], "adet": [8, 1], "siparis": [6, 1], "ciro": [800.0, 100.0]})
    liste = advisor.satis_icgoruleri(oz, "Bağlı hesap")
    assert all(i.tur == "satis" for i in liste) and liste[0].kanit["ciro_payi"] == pytest.approx(0.889, abs=1e-3)


def test_danisman_llm_yalniz_kanit_gonderir(gercek_df):
    gonderilen = {}

    class O:
        def post(self, url, **kw):
            gonderilen.update(kw)

            class R:
                def raise_for_status(self): pass
                def json(self): return {"content": [{"type": "text", "text": "özet"}], "usage": {"input_tokens": 10, "output_tokens": 5}}
            return R()
    metin, kullanim = advisor.llm_ozeti(advisor.icgoruler(gercek_df, "T#1"), "anahtar", "model-x", oturum=O())
    assert metin == "özet" and kullanim == {"giris": 10, "cikis": 5}
    assert "satış DEĞİLDİR" in gonderilen["json"]["system"] and gonderilen["headers"]["x-api-key"] == "anahtar"
