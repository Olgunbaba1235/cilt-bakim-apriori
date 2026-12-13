from __future__ import annotations

import pandas as pd
import pytest

from dermaai.analytics import formulation as fo, launch, profit, reviews


def test_benzerlik_sira_agirlikli_ve_simetrik():
    a = ["Aqua", "Glycerin", "Niacinamide", "Panthenol"]
    assert fo.benzerlik(a, a) == 1.0
    assert fo.benzerlik(a, ["Parfum", "Alcohol"]) == 0.0 and fo.benzerlik(a, []) == 0.0
    yakin = ["aqua", "GLYCERIN", "Niacinamide", "Parfum"]
    uzak = ["Parfum", "Alcohol", "Aqua", "Glycerin"]
    assert 0 < fo.benzerlik(a, yakin) < 1 and fo.benzerlik(a, yakin) == fo.benzerlik(yakin, a)
    assert fo.benzerlik(a, yakin) > fo.benzerlik(a, uzak)        # ortak içerik başta ise daha benzer
    assert fo.normalize_inci(["Aqua", " aqua ", "", "Glycerin"]) == ["aqua", "glycerin"]


def _urunler(n=40):
    satirlar = []
    for i in range(n):
        inci = ["Aqua", "Glycerin"] + (["Niacinamide"] if i % 2 == 0 else []) + (["Bakuchiol"] if i < 3 else []) + [f"Ozel{i}"]
        satirlar.append({"urun_id": i, "ad": f"U{i}", "marka": "M", "fiyat": 100.0, "yaprak_kategori": "Serum", "inci_beyan": inci})
    return pd.DataFrame(satirlar)


def test_benzer_formul_ve_kategori_profili_yeterlilik():
    df = _urunler()
    b = fo.benzer_formuller(df, 0, n=3)
    assert b["yeterli"] and b["benzerler"][0]["benzerlik"] >= b["benzerler"][-1]["benzerlik"]
    assert not fo.benzer_formuller(df.assign(inci_beyan=None), 0)["yeterli"]          # beyan yoksa uydurma yok
    p = fo.kategori_profili(df, "Serum")
    assert p["yeterli"] and {x["icerik"] for x in p["standart"]} == {"aqua", "glycerin", "niacinamide"}
    assert "bakuchiol" in {x["icerik"] for x in p["farklilastirici"]}
    assert not fo.kategori_profili(df.head(10), "Serum")["yeterli"]
    fark = fo.formul_farki(["Aqua", "Bakuchiol"], p)
    assert fark["eksik_standart"] == ["glycerin", "niacinamide"] and fark["farklilastirici_iceren"] == ["bakuchiol"]


def _yorumlar():
    return ([{"metin": "Cildim tahriş oldu", "puan": 1}] * 5 + [{"metin": "Çok yapışkan bir doku, yağlı", "puan": 2}] * 4
            + [{"metin": "Güzel ürün", "puan": 5}] * 30)


def test_ihtiyac_firsatlari_esik_ve_yetersizlik():
    f = reviews.ihtiyac_firsatlari(reviews.sikayet_analizi(_yorumlar()))
    assert f["yeterli"] and {x["tema"] for x in f["firsatlar"]} == {"tahris", "doku"}
    assert not reviews.ihtiyac_firsatlari(reviews.sikayet_analizi(_yorumlar()[:5]))["yeterli"]    # 30 altı


def test_lansman_skoru_seffaf_ve_eksik_kanitta_uydurmaz():
    v = profit.Varsayim(maliyet=80, komisyon=0.15, kargo=15, reklam=0.05, iade=0.03)
    bos = launch.degerlendir(v, 250, None, None)
    assert bos["bilesenler"]["rekabet"]["puan"] is None and set(bos["eksik_kanit"]) == {"rekabet", "fiyat_konumu", "farklilasma"}
    assert bos["skor_kapsami_yuzde"] == 40 and 0 <= bos["skor"] <= 100
    zarar = launch.degerlendir(v, 90, [200, 210, 220], {"urun": 40, "marka": 20, "hhi": 800})
    assert any(k["seviye"] == "kritik" for k in zarar["kontrol_listesi"]) and zarar["bilesenler"]["marj"]["puan"] == 0
    iyi = launch.degerlendir(v, 260, [240, 255, 270, 300], {"urun": 40, "marka": 20, "hhi": 800},
                             reviews.ihtiyac_firsatlari(reviews.sikayet_analizi(_yorumlar())))
    assert iyi["skor"] > zarar["skor"] and iyi["skor_kapsami_yuzde"] == 100
    assert any(k["seviye"] == "firsat" for k in iyi["kontrol_listesi"])
