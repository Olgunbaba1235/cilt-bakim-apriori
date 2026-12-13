"""DermaAI 3.0 satış motoru: kârlılık, fiyat önerisi ve yorum şikâyet analizi."""
from __future__ import annotations

import pytest

from dermaai.analytics import profit, reviews


def _v(**k):
    return profit.Varsayim(**{"maliyet": 100, "komisyon": 0.15, "kargo": 20, "kdv": 0.2, "reklam": 0.05, "iade": 0.05, **k})


def test_birim_ekonomi_elle_hesap():
    v = profit.Varsayim(maliyet=60, komisyon=0.10, kargo=10, kdv=0.20, reklam=0, iade=0)
    e = profit.birim_ekonomi(120, v)  # KDV hariç 100
    assert e["kdv_haric_ciro"] == 100 and e["gider"]["komisyon"] == 10
    assert e["net_kar"] == 20 and e["net_marj_yuzde"] == 20.0


def test_hedef_fiyat_marji_geri_uretir():
    v = _v()
    for marj in (0.0, 0.10, 0.25):
        f = profit.fiyat_hedef_marj(v, marj)
        assert profit.birim_ekonomi(f, v)["net_marj_yuzde"] == pytest.approx(marj * 100, abs=0.2)
    assert abs(profit.birim_ekonomi(profit.basabas_fiyati(v), v)["net_kar"]) < 0.05


def test_imkansiz_marj_uygulanamaz():
    sonuc = profit.fiyat_onerisi(_v(komisyon=0.5, reklam=0.3, iade=0.2), [100, 110, 120])
    assert sonuc["durum"] == "uygulanamaz"


def test_rakipsiz_ve_rakipli_oneri_durumlari():
    v = _v()
    assert profit.fiyat_onerisi(v, [200, 210])["durum"] == "rakipsiz"
    taban = profit.fiyat_hedef_marj(v, 0.10)
    hedef = profit.fiyat_hedef_marj(v, 0.25)
    assert profit.fiyat_onerisi(v, [taban * 0.6] * 5)["durum"] == "fiyat_savasi_riski"
    savas = profit.fiyat_onerisi(v, [taban * 0.6] * 5)
    assert savas["onerilen_fiyat"] == taban and savas["nokta"]["net_marj_yuzde"] >= 9.8
    assert profit.fiyat_onerisi(v, [(taban + hedef) / 2] * 5)["durum"] == "dar_marj"
    assert profit.fiyat_onerisi(v, [hedef * 1.2] * 5)["durum"] == "marj_firsati"
    assert profit.fiyat_onerisi(v, [hedef * 1.2] * 3 + [hedef * 2] * 3)["durum"] == "premium_firsati"


def test_gecersiz_girdiler_reddedilir():
    with pytest.raises(ValueError):
        profit.birim_ekonomi(100, profit.Varsayim(maliyet=0))
    with pytest.raises(ValueError):
        profit.birim_ekonomi(float("nan"), _v())
    with pytest.raises(ValueError):
        profit.fiyat_onerisi(_v(), None, min_marj=0.3, hedef_marj=0.2)
    assert len(profit.duyarlilik(_v(), 300)) == 5


def test_sikayet_temalari_ve_oncelik():
    y = ([{"metin": "Cildim tahriş oldu, kızarıklık yaptı", "puan": 1}] * 3
         + [{"metin": "Kargo çok geç geldi, kutu ezik", "puan": 2}] * 4
         + [{"metin": "Harika ürün, kargo hızlıydı", "puan": 5}] * 25
         + [{"metin": "Alerji yaptı ama yine de iyi", "puan": 5}])
    r = reviews.sikayet_analizi(y)
    assert r["yeterli"] and r["yorum"] == 33
    adlar = {t["tema"]: t for t in r["temalar"]}
    assert adlar["tahris"]["adet"] == 4  # 5 yıldızlı alerji bildirimi de güvenlik sinyali
    assert adlar["kargo"]["adet"] == 4   # 5 yıldızlı yorumdaki "kargo" şikâyet sayılmaz
    assert "Tahriş / alerji" in r["kritik"]
    assert r["temalar"][0]["tema"] == "tahris"


def test_az_yorum_uyari_verir_ve_sinir_vardir():
    r = reviews.sikayet_analizi([{"metin": "berbat, sahte çıktı", "puan": None}])
    assert not r["yeterli"] and r["uyari"] and r["temalar"][0]["tema"] == "orijinallik"
    assert not reviews.sikayet_analizi([{"metin": ""}])["yeterli"]
    with pytest.raises(ValueError):
        reviews.sikayet_analizi([{"metin": "x"}] * (reviews.MAKS_YORUM + 1))


def test_indirim_senaryosu_basabas_artis_elle_hesap():
    v = profit.Varsayim(maliyet=60, komisyon=0.1, kargo=0, kdv=0.2, reklam=0, iade=0, diger=0)
    # fiyat 120 → KDV hariç 100; komisyon 10, maliyet 60 → birim kâr 30. %10 indirim: fiyat 108 → 90 − 9 − 60 = 21
    s = {x["indirim_yuzde"]: x for x in profit.indirim_senaryolari(v, 120)}
    assert s[10.0]["eski_birim_kar"] == 30 and s[10.0]["birim_kar"] == 21 and s[10.0]["basabas_artis_yuzde"] == pytest.approx((30 / 21 - 1) * 100, abs=0.1)
    # %30 indirim: 84/1.2=70 → 70 − 7 − 60 = 3 (kârlı ama %900 artış gerekir); koşullu
    assert s[30.0]["birim_kar"] == 3 and s[30.0]["basabas_artis_yuzde"] == 900.0
    z = profit.indirim_senaryolari(profit.Varsayim(maliyet=75, komisyon=0.1, kdv=0.2), 120, indirimler=(0.2,))[0]   # 96/1.2=80−8−75 = −3
    assert z["durum"] == "zarar" and z["basabas_artis_yuzde"] is None
    zarar_eski = profit.indirim_senaryolari(profit.Varsayim(maliyet=95, komisyon=0.1, kdv=0.2), 120)[0]
    assert zarar_eski["durum"] == "hesaplanamaz"
    e = profit.indirim_senaryolari(v, 120, indirimler=(0.10,), esneklik=-2)[0]     # talep ×0,9^−2 = 1,2346; kâr 21×1,2346/30 = 0,8642
    assert e["varsayimsal_adet_degisimi_yuzde"] == pytest.approx(23.5, abs=0.1) and e["varsayimsal_kar_degisimi_yuzde"] == pytest.approx(-13.6, abs=0.1)
    assert "varsayimsal_kar_degisimi_yuzde" not in profit.indirim_senaryolari(v, 120)[0]
    with pytest.raises(ValueError):
        profit.indirim_senaryolari(v, 120, esneklik=1.0)
