"""SKU aksiyon motoru: elle hesaplanmış değerlerle doğruluk testleri."""
from __future__ import annotations

import pandas as pd
import pytest

from dermaai.analytics import sku_actions as sa

BITIS = pd.Timestamp("2026-12-01", tz="UTC")


def _satir(no, barkod, gun_once, adet, tutar, durum="delivered", ad=None, indirim=0.0):
    return {"siparis_no": str(no), "barkod": barkod, "urun_adi": ad or barkod, "durum": durum, "adet": adet, "satir_tutari": tutar,
            "indirim": indirim, "siparis_tarihi": BITIS - pd.Timedelta(days=gun_once, hours=1)}


V = {"komisyon": 0.10, "kargo": 0.0, "kdv": 0.20, "reklam": 0.0}


def _hesapla(satirlar, maliyetler, **k):
    return sa.hesapla(pd.DataFrame(satirlar), pd.DataFrame(maliyetler), BITIS, 28, V, **k)


def test_katki_kari_elle_hesap():
    # 10 adet x 120 TL (KDV dahil) → KDV hariç 100/adet. Komisyon %10 → 10. Maliyet 60 → net 30/adet → 300.
    r = _hesapla([_satir(i, "A", 3, 1, 120) for i in range(10)], [{"barkod": "A", "maliyet": 60}])
    u = r["urunler"][0]
    assert u["katki_kari"] == 300 and u["katki_marji_yuzde"] == 30.0 and r["ozet"]["katki_kari"] == 300


def test_iade_marji_ve_net_adedi_etkiler():
    s = [_satir(i, "A", 3, 1, 120) for i in range(9)] + [_satir(99, "A", 3, 1, 120, durum="returned")]
    c = [{"barkod": "A", "maliyet": 60, "kargo": 10}]
    u = _hesapla(s, c)["urunler"][0]
    assert u["iade_adet"] == 1 and u["net_adet"] == 9 and u["iade_orani_yuzde"] == 10.0
    temiz = _hesapla([_satir(i, "A", 3, 1, 120) for i in range(10)], c)["urunler"][0]
    assert u["katki_kari"] < temiz["katki_kari"]   # iade dönüş kargosu kaybettirir
    # elle: iade %10 → net_ciro 90, komisyon 9, maliyet 54, kargo 11 → 16/adet → 160
    assert u["katki_kari"] == pytest.approx(160.0, abs=0.1)
    # iptal edilen satır hiç sayılmaz
    u2 = _hesapla(s + [_satir(100, "A", 3, 5, 600, durum="cancelled")], c)["urunler"][0]
    assert u2["adet"] == 10


def test_zarar_eden_urun_kritik_aksiyon_ve_fiyat_dogrulugu():
    r = _hesapla([_satir(i, "Z", 2, 1, 90, ad="Zararlı") for i in range(8)], [{"barkod": "Z", "maliyet": 100}])
    a = r["aksiyonlar"][0]
    assert a["tur"] == "zarar" and a["oncelik"] == "kritik" and r["ozet"]["zarar_eden_sku"] == 1
    # önerilen taban fiyat gerçekten %10 net marj verir
    from dermaai.analytics import profit
    e = profit.birim_ekonomi(a["onerilen_fiyat"], profit.Varsayim(maliyet=100, komisyon=0.10, kdv=0.2))
    assert e["net_marj_yuzde"] == pytest.approx(10.0, abs=0.2)


def test_maliyet_yoksa_kar_uydurulmaz():
    r = _hesapla([_satir(i, "B", 2, 1, 100) for i in range(6)], [{"barkod": "BASKA", "maliyet": 10}])
    assert r["ozet"]["katki_kari"] is None and r["ozet"]["maliyet_kapsami_yuzde"] == 0 and r["uyari"]
    assert r["maliyeti_eksik"][0]["barkod"] == "B" and r["aksiyonlar"][0]["tur"] == "maliyet_gir"
    assert not sa.hesapla(pd.DataFrame(), None)["yeterli"]


def test_kar_dusuyor_ve_buyume():
    onceki = [_satir(i, "K", 35, 1, 150) for i in range(6)]                 # önceki dönem: yüksek fiyat
    guncel = [_satir(100 + i, "K", 2, 1, 110) for i in range(8)]            # fiyat düştü, satış arttı
    r = _hesapla(onceki + guncel, [{"barkod": "K", "maliyet": 60}])
    u = r["urunler"][0]
    assert u["onceki_adet"] == 6 and u["marj_degisimi_puan"] < -5
    assert "kar_dusuyor" in {a["tur"] for a in r["aksiyonlar"]}
    # büyüme: aynı fiyat, ×2 satış, yüksek marj
    r2 = _hesapla([_satir(i, "G", 35, 1, 200) for i in range(5)] + [_satir(50 + i, "G", 2, 1, 200) for i in range(10)],
                  [{"barkod": "G", "maliyet": 50}])
    assert "buyut" in {a["tur"] for a in r2["aksiyonlar"]}


def test_stok_kapsama_devir_ve_risk():
    # 28 günde 28 net adet = günde 1; stok 5 → 5 gün (kritik). Devir = 28/5.
    s = [_satir(i, "S", 3, 1, 200) for i in range(28)]
    r = _hesapla(s, [{"barkod": "S", "maliyet": 50, "stok": 5}])
    u = r["urunler"][0]
    assert u["stok_kapsama_gun"] == 5.0 and u["stok_devir_orani"] == 5.6
    a = [x for x in r["aksiyonlar"] if x["tur"] == "stok_riski"][0]
    assert a["oncelik"] == "kritik" and a["haftalik_etki_tl"] > 0
    atil = _hesapla(s, [{"barkod": "S", "maliyet": 50, "stok": 500}])
    assert "atil_stok" in {x["tur"] for x in atil["aksiyonlar"]}


def test_capraz_satis_lift_ve_kucuk_ornek():
    sepetler = []
    for i in range(40):                      # 40 sipariş; A+B 10 kez birlikte, kalanı rastgele tek
        if i < 10:
            sepetler += [_satir(i, "A", 1, 1, 10), _satir(i, "B", 1, 1, 10)]
        elif i < 25:
            sepetler.append(_satir(i, "A", 1, 1, 10))
        else:
            sepetler.append(_satir(i, "C", 1, 1, 10))
    d = pd.DataFrame(sepetler)
    d["siparis_tarihi"] = pd.to_datetime(d["siparis_tarihi"], utc=True)
    c = sa.capraz_satis(d)
    assert c and c[0]["barkod_a"] == "A" and c[0]["barkod_b"] == "B" and c[0]["birlikte"] == 10
    assert c[0]["lift"] == pytest.approx(10 * 40 / (25 * 10), abs=0.01)
    assert sa.capraz_satis(d[d["siparis_no"].astype(int) < 10]) == []   # <30 sipariş → boş


def test_kampanya_indirimi_karin_ustune_dusulmez():
    a = _hesapla([_satir(i, "A", 3, 1, 120, indirim=0) for i in range(10)], [{"barkod": "A", "maliyet": 60}])
    b = _hesapla([_satir(i, "A", 3, 1, 120, indirim=20) for i in range(10)], [{"barkod": "A", "maliyet": 60}])
    assert b["ozet"]["kampanya_indirimi"] == 200 and a["ozet"]["katki_kari"] == b["ozet"]["katki_kari"]


def test_her_aksiyonda_kanit_kaynak_tarih_belirsizlik():
    r = _hesapla([_satir(i, "Z", 2, 1, 90, ad="Zararlı") for i in range(8)] + [_satir(50 + i, "X", 2, 1, 100) for i in range(6)],
                 [{"barkod": "Z", "maliyet": 100, "komisyon": 0.1, "kargo": 5, "kdv": 0.2}])
    for a in r["aksiyonlar"]:
        assert {"kanit_turu", "kaynak", "veri_tarihi", "belirsizlik", "gerekce", "etki_turu"} <= set(a)
        assert a["veri_tarihi"] == "2026-12-01"
    z = [a for a in r["aksiyonlar"] if a["tur"] == "zarar"][0]
    assert z["kanit_turu"] == "gercek_satis" and z["etki_turu"] == "varsayimsal" and "Düşük güven" in z["belirsizlik"]   # n=8
    assert z["varsayimlar"] == ["reklam"]                       # komisyon/kargo/kdv SKU'da girilmiş; reklam varsayılan
    m = [a for a in r["aksiyonlar"] if a["tur"] == "maliyet_gir"][0]
    assert m["kanit_turu"] == "veri_eksik" and m["etki_turu"] == "yok" and "hesaplanamıyor" in m["belirsizlik"]


def _harcama(barkod, tur, bas, bit, tutar):
    return {"barkod": barkod, "tur": tur, "bas": pd.Timestamp(bas, tz="UTC"), "bit": pd.Timestamp(bit, tz="UTC"), "harcama": tutar}


def test_harcama_paylastirma_gun_orani():
    # 28 günlük pencere: 2026-11-03 → 2026-12-01. Harcama 20 gün, yarısı (10 gün) pencerede → yarısı.
    bas, bit = BITIS - pd.Timedelta(days=28), BITIS
    h = pd.DataFrame([_harcama("A", "reklam", "2026-10-24", "2026-11-12", 2000), _harcama("A", "kampanya", "2026-11-10", "2026-11-14", 500),
                      _harcama("A", "reklam", "2026-09-01", "2026-09-30", 999)])      # pencere dışı
    d = sa.harcama_ayir(h, bas, bit)["A"]
    assert d["reklam"] == pytest.approx(2000 * 10 / 20, abs=1.0) and d["kampanya"] == pytest.approx(500)
    assert sa.harcama_ayir(None, bas, bit) == {}


def test_roas_reklam_sonrasi_marj_ve_verimsiz_reklam():
    # 10 adet x 120 → KDV hariç ciro 1000; maliyet 600, komisyon 10% → reklam öncesi katkı 300 (%30). Başabaş ROAS = 1/0.30 = 3.33
    s = [_satir(i, "A", 3, 1, 120) for i in range(10)]
    c = [{"barkod": "A", "maliyet": 60}]
    h = pd.DataFrame([_harcama("A", "reklam", "2026-11-03", "2026-11-30", 400)])    # tüm pencere → 400 TL
    r = sa.hesapla(pd.DataFrame(s), pd.DataFrame(c), BITIS, 28, V, harcamalar=h)
    u = r["urunler"][0]
    assert u["reklam_harcama"] == pytest.approx(400, abs=1) and u["roas"] == pytest.approx(1000 / u["reklam_harcama"], abs=0.01)
    assert u["katki_kari"] == pytest.approx(300 - u["reklam_harcama"], abs=0.5)          # reklam sonrası katkı
    assert u["basabas_roas"] == pytest.approx(3.33, abs=0.01)
    assert u["katki_kari"] < 0 and "verimsiz_reklam" in {a["tur"] for a in r["aksiyonlar"]}   # ROAS 2.5 < 3.33
    ok = sa.hesapla(pd.DataFrame(s), pd.DataFrame(c), BITIS, 28, V,
                    harcamalar=pd.DataFrame([_harcama("A", "reklam", "2026-11-03", "2026-11-30", 200)]))
    assert ok["urunler"][0]["katki_kari"] > 0 and "verimsiz_reklam" not in {a["tur"] for a in ok["aksiyonlar"]}   # ROAS 5 > 3.33


def test_reklam_verisi_olmayan_sku_reklami_sifir_saymaz_isaretler():
    s = [_satir(i, "A", 3, 1, 120) for i in range(10)]
    r = sa.hesapla(pd.DataFrame(s), pd.DataFrame([{"barkod": "A", "maliyet": 60}]), BITIS, 28, V)
    assert r["urunler"][0]["reklam_verisi"] is False and "reklam_harcama" not in r["urunler"][0]
    assert r["ozet"]["reklam_verili_sku"] == 0
    # zarar senaryosunda belirsizlik metni reklam varsayımını söyler
    z = sa.hesapla(pd.DataFrame([_satir(i, "Z", 2, 1, 90) for i in range(8)]), pd.DataFrame([{"barkod": "Z", "maliyet": 100}]), BITIS, 28, V)
    a = [x for x in z["aksiyonlar"] if x["tur"] == "zarar"][0]
    assert "reklam" in a["varsayimlar"] and "reklam" in a["belirsizlik"]


def test_zarar_yazdiran_kampanya():
    s = [_satir(i, "A", 3, 1, 120) for i in range(10)]
    h = pd.DataFrame([_harcama("A", "kampanya", "2026-11-03", "2026-11-30", 450)])     # katkı 300 < kampanya 450
    r = sa.hesapla(pd.DataFrame(s), pd.DataFrame([{"barkod": "A", "maliyet": 60}]), BITIS, 28, V, harcamalar=h)
    assert "zarar_kampanya" in {a["tur"] for a in r["aksiyonlar"]}
