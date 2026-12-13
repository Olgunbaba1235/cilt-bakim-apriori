import pandas as pd
import pytest

from dermaai.analytics import reconciliation as rc

SIP = pd.DataFrame([
    {"siparis_no": "1", "barkod": "A", "adet": 2, "satir_tutari": 200.0, "durum": "Delivered"},
    {"siparis_no": "2", "barkod": "A", "adet": 1, "satir_tutari": 100.0, "durum": "Delivered"},
    {"siparis_no": "3", "barkod": "A", "adet": 1, "satir_tutari": 100.0, "durum": "Returned"},
    {"siparis_no": "4", "barkod": "B", "adet": 1, "satir_tutari": 50.0, "durum": "Delivered"},      # maliyet/komisyon yok
    {"siparis_no": "5", "barkod": "A", "adet": 1, "satir_tutari": 100.0, "durum": "Delivered"},      # hakediş yok
    {"siparis_no": "6", "barkod": "A", "adet": 1, "satir_tutari": 100.0, "durum": "Cancelled"},      # iptal: beklenmez
])
MAL = pd.DataFrame([{"barkod": "A", "komisyon": 0.15, "kargo": 10.0}])
H = pd.DataFrame([
    {"siparis_no": "1", "tur": "hakedis", "tutar": 200}, {"siparis_no": "1", "tur": "komisyon", "tutar": 30}, {"siparis_no": "1", "tur": "kargo", "tutar": 20},   # tam uyumlu: 200-30-20=150
    {"siparis_no": "2", "tur": "hakedis", "tutar": 100}, {"siparis_no": "2", "tur": "komisyon", "tutar": -18}, {"siparis_no": "2", "tur": "kargo", "tutar": 10},   # komisyon 3 TL fazla (işaret önemsiz)
    {"siparis_no": "2", "tur": "kampanya", "tutar": 5},
    {"siparis_no": "3", "tur": "iade", "tutar": 100}, {"siparis_no": "3", "tur": "hakedis", "tutar": 100},
    {"siparis_no": "4", "tur": "hakedis", "tutar": 50},
    {"siparis_no": "9", "tur": "hakedis", "tutar": 70},                                               # siparişi yok
    {"siparis_no": "1", "tur": "bilinmeyen", "tutar": 5}, {"siparis_no": "1", "tur": "komisyon", "tutar": "abc"},   # geçersiz
])


def _d(r):
    return {x["siparis_no"]: x for x in r["satirlar"]}


def test_matematik_ve_durumlar():
    r = rc.mutabakat(SIP, MAL, H, reklam_girilen=100, komisyon_tabani="kdv_dahil")
    d = _d(r)
    assert d["1"]["durum"] == "uyumlu" and d["1"]["beklenen_net"] == 150 and d["1"]["fark"] == 0
    assert d["2"]["durum"] == "fark" and d["2"]["beklenen_net"] == 75        # 100 - 15 - 10
    assert d["2"]["gerceklesen_net"] == 67 and d["2"]["fark"] == -8          # 100-18-10-5
    assert d["2"]["fark_komisyon"] == 3 and d["2"]["fark_kargo"] == 0
    assert d["3"]["durum"] == "uyumlu"                                       # iade + kesinti var
    assert d["4"]["durum"] == "beklenen_hesaplanamadi" and "komisyon" in d["4"]["aciklama"]   # sıfır sayılmadı
    assert d["5"]["durum"] == "hakedis_yok" and "6" not in d                  # iptal beklenmez
    assert d["9"]["durum"] == "siparis_yok"
    assert r["maliyeti_eksik_barkod"] == ["B"] and r["gecersiz_hakedis_satiri"] == 2
    assert r["toplam_fark_hesaplanabilen"] == -8
    assert r["hakedis_toplam"]["komisyon"] == 48                              # 30+18 (geçersiz 'abc' satırı sayılmaz)
    assert r["reklam"] == {"girilen": 100.0, "hakedis": 0.0, "fark": -100.0}  # hakedişte reklam kesintisi yok → fark görünür


def test_iade_kesintisiz_ve_toleransi():
    h = pd.DataFrame([{"siparis_no": "3", "tur": "hakedis", "tutar": 100}, {"siparis_no": "1", "tur": "hakedis", "tutar": 200},
                      {"siparis_no": "1", "tur": "komisyon", "tutar": 30.3}, {"siparis_no": "1", "tur": "kargo", "tutar": 20}])
    d = _d(rc.mutabakat(SIP, MAL, h, komisyon_tabani="kdv_dahil"))
    assert d["3"]["durum"] == "iade_eslesmedi"
    assert d["1"]["durum"] == "uyumlu" and d["1"]["fark"] == pytest.approx(-0.3)   # ≤ 0,5 TL tolerans


def test_veri_yoksa_mutabakat_yapilmadi():
    for h in (None, pd.DataFrame(columns=["siparis_no", "tur", "tutar"])):
        r = rc.mutabakat(SIP, MAL, h)
        assert r["yapildi"] is False and "yapılmadı" in r["mesaj"]
    assert rc.mutabakat(pd.DataFrame(), MAL, H)["yapildi"] is False


def test_komisyon_tabani_secilebilir_ve_kar_modeliyle_tutarli():
    sip = pd.DataFrame([{"siparis_no": "1", "barkod": "A", "adet": 1, "satir_tutari": 120.0, "durum": "Delivered"}])
    mal = pd.DataFrame([{"barkod": "A", "komisyon": 0.10, "kargo": 0.0, "kdv": 0.20}])
    h = pd.DataFrame([{"siparis_no": "1", "tur": "hakedis", "tutar": 120}, {"siparis_no": "1", "tur": "komisyon", "tutar": 10}])   # KDV hariç 100 × %10
    dahil = rc.mutabakat(sip, mal, h, komisyon_tabani="kdv_dahil")["satirlar"][0]
    haric = rc.mutabakat(sip, mal, h)["satirlar"][0]      # varsayılan = KDV hariç (kâr modeliyle tutarlı)
    assert dahil["beklenen_komisyon"] == 12 and dahil["durum"] == "fark"           # yanlış taban sistematik fark üretir (≈ KDV oranı)
    assert haric["beklenen_komisyon"] == 10 and haric["durum"] == "uyumlu"
    from dermaai.analytics import profit
    e = profit.birim_ekonomi(120, profit.Varsayim(maliyet=1, komisyon=0.10, kargo=0, kdv=0.20))
    assert e["gider"]["komisyon"] == haric["beklenen_komisyon"]                    # kâr modeli = kdv_haric tabanı
    with pytest.raises(ValueError):
        rc.mutabakat(sip, mal, h, komisyon_tabani="x")


def test_kdv_sifir_gecerli_ve_komisyona_kdv_eklenebilir():
    sip = pd.DataFrame([{"siparis_no": "1", "barkod": "A", "adet": 1, "satir_tutari": 100.0, "durum": "Delivered"}])
    h = pd.DataFrame([{"siparis_no": "1", "tur": "hakedis", "tutar": 100}, {"siparis_no": "1", "tur": "komisyon", "tutar": 10}])
    sifir = pd.DataFrame([{"barkod": "A", "komisyon": 0.10, "kargo": 0.0, "kdv": 0.0}])
    assert rc.mutabakat(sip, sifir, h)["satirlar"][0]["beklenen_komisyon"] == 10          # %0 KDV varsayılan %20'ye düşmemeli (eski hata: `or`)
    mal = pd.DataFrame([{"barkod": "A", "komisyon": 0.10, "kargo": 0.0, "kdv": 0.20}])
    ek = rc.mutabakat(sip, mal, h, komisyona_kdv_ekle=True)["satirlar"][0]
    assert ek["beklenen_komisyon"] == pytest.approx(100 / 1.2 * 0.10 * 1.2)             # KDV hariç taban × oran × (1+KDV) = 10
