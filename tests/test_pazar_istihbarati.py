"""Satıcı hesabından BAĞIMSIZ pazar istihbaratı: kategori ağacı/detayı, ürün detayı, teklifler, yorum özeti, kalite, yeni ürün. SENTETİK veri (gerçek değildir)."""
from __future__ import annotations

import csv
import io
import json

import pandas as pd
import pytest

from dermaai.analytics import market_intel, pricing
from dermaai.providers import licensed_file
from dermaai.services import accounts, analysis, dataset, ingestion
from .test_guvenlik_izolasyon import _hesap, _profesyonel, api  # noqa: F401  (api fixture'ı)

KATS = [("Yüz Bakımı > Güneş Koruyucu", "Güneş Kremi"), ("Yüz Bakımı > Serum", "Yüz Serumu"), ("Saç Bakımı > Şampuan", "Şampuan"), ("Vücut Bakımı > Losyon", "Vücut Losyonu")]


def _csv(n: int, carpan: float = 1.0, ekstra: int = 0) -> bytes:
    cikti = io.StringIO()
    w = csv.writer(cikti, lineterminator="\n")
    w.writerow(["urun_id", "ad", "marka", "kategori", "fiyat", "liste_fiyati", "puan", "puan_sayisi", "url", "kategori_yolu", "satici_id", "teklifler", "yorum_ozeti"])
    for i in range(1, n + ekstra + 1):
        yol, kat = KATS[i % 4]
        teklif = json.dumps([{"satici": "A Mağaza", "fiyat": 100 + i, "stokta": True}, {"satici": "B Mağaza", "fiyat": 110 + i, "stokta": False}]) if i % 10 == 0 else ""
        yorum = json.dumps({"yorum": 40, "olumsuz_yorum": 8, "ortalama_puan": 4.1, "temalar": [{"tema": "koku", "etiket": "Koku", "adet": 5}]}) if i % 5 == 0 else ""
        w.writerow([5000 + i, f"Ürün {i} 50 ml", f"Marka{i % 9}", kat, round((50 + i * 2) * carpan, 2), round((60 + i * 2) * carpan, 2), 4.2, 10 + i,
                    f"https://www.trendyol.com/m/u-p-{5000 + i}", yol, 700 + i % 6, teklif, yorum])
    return cikti.getvalue().encode()


def _yukle(s, n=120, carpan=1.0, gun="2026-12-01", ekstra=0):
    sonuc, kayit = licensed_file.oku_icerik(_csv(n, carpan, ekstra), "t.csv", "Test (SENTETİK)", "test", f"{gun}T06:00:00+00:00")
    return ingestion.dosya_etl(s, sonuc, kayit)


def test_zengin_alanlar_dogrulanir_gecersiz_satir_reddedilir():
    kotu = _csv(3).decode().replace('"[{', '"[{').replace("A Mağaza", "")
    s, k = licensed_file.oku_icerik(b"urun_id,ad,marka,kategori,fiyat,teklifler\n1,A,M,K,10,notjson\n2,B,M,K,10,\"[{\"\"satici\"\":\"\"X\"\",\"\"fiyat\"\":-5}]\"\n3,C,M,K,10,\n", "x.csv", "t", "l", "2026-12-01")
    assert len(k) == 1 and s.durum == "partial" and len(s.hatalar) == 2
    s2, k2 = licensed_file.oku_icerik(b"urun_id,ad,marka,kategori,fiyat,kategori_yolu,satici_id\n1,A,M,K,10,A > B,12\n2,B,M,K,10,,x\n", "x.csv", "t", "l", "2026-12-01")
    assert len(k2) == 1 and k2[0]["urun"]["kategori_yolu"] == ["A", "B"] and k2[0]["urun"]["merchantId"] == 12


@pytest.mark.entegrasyon
def test_pazar_istihbarati_satici_hesabi_olmadan_uctan_uca(db_ortami):
    with db_ortami.oturum() as s:
        k = accounts.kayit(s, "Pazar Kullanicisi", "pazar-mi@ornek.com", "cok-guclu-parola-1")
        from .conftest import plana_gecir
        plana_gecir(s, k)
        for gun, carpan, ekstra in (("2026-12-01", 1.0, 0), ("2026-12-02", 1.1, 0), ("2026-12-03", 1.1, 8)):
            assert _yukle(s, 120, carpan, gun, ekstra).terfi
        oid = k.organizasyon_id
        d = market_intel.birlestir(analysis.veri(s, analysis.Filtre(), oid, "gercek"), dataset.zengin_alanlar(s, "gercek"))
        gecmis = analysis.filtreli_gecmis(s, analysis.Filtre(), oid, "gercek")
        assert len(d) == 128 and d["urun_id"].is_unique
        # MI2: kategori ağacı alt kategorileri üst kategoriye sayar
        agac = {x["yol"]: x for x in market_intel.kategori_agaci(d)["dugumler"]}
        assert agac["Yüz Bakımı"]["urun"] == agac["Yüz Bakımı > Güneş Koruyucu"]["urun"] + agac["Yüz Bakımı > Serum"]["urun"]
        assert agac["Yüz Bakımı > Serum"]["ust"] == "Yüz Bakımı" and agac["Yüz Bakımı"]["ust"] is None
        # MI6: kategori detayı
        det = market_intel.kategori_detay(d, gecmis, "Yüz Bakımı")
        assert det["urun"] == agac["Yüz Bakımı"]["urun"] and det["satici"] == 6 and det["fiyat"]["dagilim"] and det["marka_rekabeti"] and det["populer_urunler"]
        assert det["fiyat_degisimi"]["yeterli"] and det["yeni_urunler"]["yeterli"] and len(det["yeni_urunler"]["urunler"]) <= 8
        assert det["sikayetler"]["kapsam_urun"] > 0 and det["sikayetler"]["temalar"][0]["tema"] == "koku" and "değildir" in det["uyari"]
        with pytest.raises(LookupError):
            market_intel.kategori_detay(d, gecmis, "Olmayan")
        # MI3: aynı ürünün satıcı teklifleri tek ürün; fiyat farkı ayrı
        satir = d[d["urun_id"] == 5010].iloc[0].to_dict()
        t = market_intel.teklif_ozeti(satir)
        assert t["var"] and t["satici_sayisi"] == 2 and t["fark_yuzde"] == round((120 / 110 - 1) * 100, 1) and (d["urun_id"] == 5010).sum() == 1
        assert not market_intel.teklif_ozeti(d[d["urun_id"] == 5011].iloc[0].to_dict())["var"]
        # MI5: kalite ve yeni ürün
        q = market_intel.veri_kalitesi(d, dataset.aktif_tarama(s, "gercek").baslangic)
        assert 0 < q["skor"] <= 100 and q["alan_doluluk_yuzde"]["fiyat"] == 100 and "dogrulanmis_inci" in q["eksik_alanlar"]
        eski = market_intel.veri_kalitesi(d, dataset.aktif_tarama(s, "gercek").baslangic.replace(year=2025))
        assert eski["skor"] < q["skor"] and eski["guncellik_carpani"] == 0.4
        assert market_intel.yeni_urunler(gecmis[gecmis["zaman"] == gecmis["zaman"].min()])["yeterli"] is False
        # Kategori bazlı ML ve danışman: filtre kategoriye daraltır, yeterlilik kapıları kendi kuralıyla çalışır
        alt = analysis.veri(s, analysis.Filtre(kategoriler=["Güneş Kremi"]), oid, "gercek")
        assert len(alt) == 32 and set(alt["yaprak_kategori"]) == {"Güneş Kremi"}
        assert isinstance(analysis.yz_analizi(s, alt, oid), dict) and "icgoruler" in analysis.danisman(s, alt, oid)
        # Satıcı hesabına bağımlılık YOK: karşılaştırma ve ürün detayı bağlantısız hesapla çalışır
        assert analysis.satici_satirlari(s, oid).empty
        kars = pricing.urun_karsilastir(d, [5001, 5002, 5003])
        assert kars
        pd_ = pricing.urun_detay(d, gecmis, 5004)
        assert pd_["gecmis_yeterli"] and pd_["urun"]["url"].startswith("https://www.trendyol.com/")


def test_pazar_uclari_api_yetki_ve_bos_veri(api, db_ortami):
    h = _hesap(api, "mi@pazar-api.com", "Pazar Api")
    for yol, params in (("/pazar/kategori-agaci", {}), ("/pazar/veri-kalitesi", {}), ("/pazar/kategori-detay", {"yol": "X"}), ("/urunler/1/detay", {})):
        assert api.get(yol, params=params).status_code == 401
        assert api.get(yol, params=params, headers=h).status_code in (200, 404)           # boş gerçek veri: uydurma yok
    r = api.get("/pazar/kategori-agaci", headers=h)
    assert r.status_code == 404 and "katalo" in r.json()["detail"]                    # gerçek katalog yokken uydurma ağaç yok
    assert api.get("/pazar/kategori-detay", params={"yol": ""}, headers=h).status_code == 422


# ------------------------------------------------------------------ MI8: zamanlayıcı (SAHTE taşıma; canlı istek yok)
def _env(**ek):
    e = {"MAVIAPI_API_KEY": "gizli", "MAVIAPI_ENABLED": "true", "MAVIAPI_DAILY_CREDITS": "500", "MAVIAPI_MONTHLY_CREDITS": "500",
         "MAVIAPI_SCHEMA_VERIFIED": "true", "MAVIAPI_RIGHTS_VERIFIED": "true"}
    e.update(ek)
    return e


def _kart(i):
    return {"id": 9000 + i, "name": f"Ürün {i} 50 ml", "brand": f"M{i % 8}", "category": ["Güneş Kremi", "Yüz Serumu", "Saç Şampuanı", "Vücut Losyonu"][i % 4],
            "price": 100.0 + i, "original_price": 130.0 + i, "rating": 4.4, "rating_count": 20 + i, "group_id": 100 + i, "merchant_id": 300 + i % 5,
            "url": f"https://www.trendyol.com/m/u-p-{9000 + i}"}


def test_zamanlayici_varsayilan_kapali_ve_hazir_degilse_istek_atmaz(db_ortami):
    from dermaai.services import market_scheduler
    import datetime as dt
    cagri = []
    t = lambda *a: cagri.append(a) or (200, {})
    simdi = dt.datetime(2026, 12, 11, 8, tzinfo=dt.timezone.utc)
    with db_ortami.oturum() as s:
        assert market_scheduler.tur(s, simdi, {}, t)["calisti"] is False
        assert market_scheduler.tur(s, simdi, {"DERMAAI_MARKET_AUTOSYNC": "false", **_env()}, t)["calisti"] is False
        r = market_scheduler.tur(s, simdi, {"DERMAAI_MARKET_AUTOSYNC": "true", **_env(MAVIAPI_RIGHTS_VERIFIED="false")}, t)
        assert r["calisti"] and any("hakları" in e for e in r["saglayicilar"]["maviapi"]["atlandi"])
    assert cagri == []                                                                                        # izin bayrağı yokken tek istek yok


def test_zamanlayici_katalog_yorum_teklif_butce_ve_vade(db_ortami):
    from dermaai.services import market_scheduler
    import datetime as dt
    cagri = []

    def t(yontem, url, basliklar, p):
        cagri.append(url.rsplit("/", 1)[1])
        if url.endswith("search_products"):
            sayfa = p["page"]
            return 200, {"products": [_kart(i) for i in range((sayfa - 1) * 36, min(sayfa * 36, 130))], "has_next": sayfa < 4}
        if url.endswith("get_product_reviews"):
            return 200, {"reviews": [{"rating": 1, "comment": "kokusu çok kötü ve cildimi tahriş etti"}] * 35 + [{"rating": 5, "comment": "harika"}] * 5}
        return 200, {"id": p["product_id"], "name": "x", "price": 100, "seller": {"name": "A"}, "other_sellers": [{"name": "B", "price": 120}, {"name": "C"}]}
    simdi = dt.datetime(2026, 12, 11, 8, tzinfo=dt.timezone.utc)
    env = {"DERMAAI_MARKET_AUTOSYNC": "true", **_env(MAVIAPI_CATALOG_QUERIES="güneş kremi,serum", MAVIAPI_CATALOG_PAGES="4", MAVIAPI_ENRICH_PRODUCTS="2", MAVIAPI_DAILY_CREDITS="500", MAVIAPI_MONTHLY_CREDITS="500")}
    with db_ortami.oturum() as s:
        r = market_scheduler.tur(s, simdi, env, t)["saglayicilar"]["maviapi"]
        assert r["katalog"]["urun"] == 130 and r["katalog"]["tarama_terfi"] and r["katalog"]["kredi"] == 40      # 2 sorgu × 4 sayfa × 5 kredi; tekrar eden kartlar tekilleşir
        assert r["zenginlestirme"]["yorum"] == 2 and r["zenginlestirme"]["teklif"] == 2 and not r["zenginlestirme"]["butce_durdu"]
        d = market_intel.birlestir(analysis.veri(s, analysis.Filtre(), None, "gercek"), dataset.zengin_alanlar(s, "gercek"))
        z = d[d["yorum_ozeti"].map(lambda x: isinstance(x, dict))]
        assert len(z) == 2 and z.iloc[0]["yorum_ozeti"]["olumsuz_yorum"] >= 35 and market_intel.teklif_ozeti(z.iloc[0].to_dict())["satici_sayisi"] == 2
        kapsam = market_intel.yorum_toplami(d)
        assert kapsam["kapsam_urun"] == 2 and kapsam["yeterli"]
        onceki = len(cagri)
        r2 = market_scheduler.tur(s, simdi + dt.timedelta(hours=3), env, t)["saglayicilar"]["maviapi"]       # 24 saatlik kategori vadesi dolmadı
        assert r2["katalog"] == {"atlandi": "vadesi gelmedi"} and r2["zenginlestirme"]["yorum"] == 0 and len(cagri) == onceki   # eksik alan yok → istek yok
        # bütçe: günlük sınır 5 kredi → tek çağrıdan sonra güvenli dur
        dar = {**env, "MAVIAPI_DAILY_CREDITS": "5", "MAVIAPI_MONTHLY_CREDITS": "5"}
        r3 = market_scheduler.tur(s, simdi + dt.timedelta(days=30), dar, t)["saglayicilar"]["maviapi"]
        assert r3["katalog"].get("kredi", 0) <= 5


def test_guncelleme_politikasi_varsayilan_ve_ortamdan_ayarlanir():
    from dermaai.providers import market_data as md
    assert md.guncelleme_politikasi({}) == {"takip": 6.0, "populer": 12.0, "kategori": 24.0, "yeni_urun": 24.0, "yorum": 60.0, "icerik": 168.0}
    p = md.guncelleme_politikasi({"DERMAAI_REFRESH_TAKIP_H": "3", "DERMAAI_REFRESH_YORUM_H": "bozuk", "DERMAAI_REFRESH_ICERIK_H": "99999"})
    assert p["takip"] == 3.0 and p["yorum"] == 60.0 and p["icerik"] == 720.0
    from dermaai.providers.market_data import Hedef, yenileme_araligi_saat
    import datetime as dt
    h = Hedef("ty:1", 8.0, None, None, 12, 0, None, 0, None)
    assert yenileme_araligi_saat(h) == 6.0 and yenileme_araligi_saat(h, alt_sinir=2.0) < 6.0
