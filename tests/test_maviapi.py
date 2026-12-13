"""MaviAPI adaptörü ve katalog pilotu: SAHTE taşıma (gerçek ağ/kredi yok). Bu testler gerçek API doğrulaması DEĞİLDİR."""
from __future__ import annotations

import datetime as dt

import pytest

from dermaai.providers import licensed_file, maviapi_katalog as mk, market_data as md

T0 = dt.datetime(2026, 12, 11, 10, 0, tzinfo=dt.timezone.utc)
ANAHTAR = "mavi-test-anahtari-GIZLI-123"


def _kart(i, **ek):
    k = {"id": 1000 + i, "name": f"Güneş Kremi {i}", "brand": f"M{i % 3}", "category": "Güneş Kremi", "price": 100.0 + i, "original_price": 120.0 + i,
         "rating": 4.5, "rating_count": 50 + i, "url": f"https://www.trendyol.com/m/gunes-p-{1000 + i}", "sponsored": False}
    k.update(ek)
    return k


class Sahte:
    def __init__(self, sayfalar, durum=200):
        self.sayfalar, self.durum, self.cagrilar = sayfalar, durum, []

    def __call__(self, yontem, url, basliklar, parametreler):
        self.cagrilar.append((url, dict(basliklar), dict(parametreler)))
        if self.durum != 200:
            return self.durum, {}
        s = parametreler.get("page", 1)
        return 200, {"products": self.sayfalar.get(s, []), "has_next": s in self.sayfalar and s + 1 in self.sayfalar}


def _sag(tasima, gunluk=100, aylik=100, sema=True, haklar=True, etkin=True, anahtar=ANAHTAR):
    return md.MaviApiSaglayici(anahtar, md.KrediBudcesi(gunluk, aylik), etkin, tasima, sema_dogrulandi=sema, haklar_dogrulandi=haklar)


def test_varsayilan_hazir_degil_ve_bayraklar_yalniz_operator_beyaniyla_acilir():
    assert not _sag(Sahte({}), sema=False).hazir and any("şeması" in e for e in _sag(Sahte({}), sema=False).eksikler())
    assert not _sag(Sahte({}), haklar=False).hazir and any("hakları" in e for e in _sag(Sahte({}), haklar=False).eksikler())
    assert not _sag(Sahte({}), gunluk=0, aylik=0).hazir and not _sag(Sahte({}), etkin=False).hazir and not _sag(Sahte({}), anahtar=None).hazir
    assert _sag(Sahte({})).hazir
    d = {x["kod"]: x for x in md.saglayici_durumlari({"maviapi_anahtar": "x", "maviapi_etkin": True, "maviapi_gunluk": 50, "maviapi_aylik": 500,
                                                      "maviapi_sema": True, "maviapi_haklar": True})}
    assert d["maviapi"]["kredi_basina"] == 5 and d["maviapi"]["aylik_kredi"] == 500 and d["maviapi"]["eksikler"] == ["Ağ taşıması bağlı değil."]


def test_urun_normalizasyonu_yalniz_yanitta_olan_alanlari_yazar_ve_5_kredi_harcar():
    govde = {"id": 1, "name": "Serum", "brand": "A", "category": "Yüz Serumu", "price": 90.0, "selling_price": 80.0, "original_price": 120.0, "rating": 4.2,
             "rating_count": 10, "seller": {"id": 5, "name": "Mağaza"}, "in_stock": True, "promotions": ["Sepette %10"]}
    t = Sahte({})
    t2 = lambda *a: (200, govde)
    s = _sag(t2)
    g = s.getir(md.Hedef("ty:1"), T0)
    assert (g.fiyat, g.ad, g.marka, g.kategori, g.satici, g.stokta, g.puan, g.degerlendirme_sayisi, g.kampanyalar) == (
        80.0, "Serum", "A", "Yüz Serumu", "Mağaza", True, 4.2, 10, ("Sepette %10",))
    assert s.butce.kullanim(T0) == (5, 5)
    eksik = _sag(lambda *a: (200, {"id": 2, "name": "X"})).getir(md.Hedef("ty:2"), T0)           # fiyat yoksa uydurulmaz
    assert eksik.fiyat is None and eksik.marka is None and eksik.puan is None and eksik.stokta is None
    assert md.kalite_kontrolu([eksik], T0).reddedilen                                           # fiyatsız gözlem reddedilir
    with pytest.raises(ValueError):
        _sag(Sahte({})).getir(md.Hedef("ad:abc"), T0)                                          # kimliği olmayan hedef çağrı yapmaz


def test_katalog_cekme_sponsorlu_gecersiz_ve_tekrarli_kartlari_ayiklar_ve_krediyi_sayar():
    sayfalar = {1: [_kart(1), _kart(2, sponsored=True), _kart(3, price=None), _kart(1), _kart(4, brand="")], 2: [_kart(5), _kart(6)]}
    t = Sahte(sayfalar)
    s = _sag(t, gunluk=100, aylik=100)
    r = mk.katalog_cek(s, ["güneş kremi"], 3, T0)
    assert sorted(r.satirlar) == ["1001", "1005", "1006"] and r.atlanan == 2 and r.cagri == 2 and r.kredi == 10   # 3. sayfa has_next=False ile çağrılmadı
    assert all(c[1]["Authorization"] == f"Bearer {ANAHTAR}" and c[0].endswith("/search_products") for c in t.cagrilar)
    assert r.satirlar["1001"]["liste_fiyati"] == "121.00" and r.satirlar["1001"]["puan_sayisi"] == "51"


def test_kredi_siniri_asilirsa_durur_ve_hazir_degilse_hic_istek_yok():
    t = Sahte({1: [_kart(1)], 2: [_kart(2)], 3: [_kart(3)]})
    r = mk.katalog_cek(_sag(t, gunluk=10, aylik=10), ["a"], 5, T0)
    assert r.cagri == 2 and r.kredi == 10 and "kredi sınırı doldu" in r.hatalar                  # 3. çağrı 5 kredi daha ister
    t2 = Sahte({1: [_kart(1)]})
    with pytest.raises(md.SaglayiciHazirDegil):
        mk.katalog_cek(_sag(t2, haklar=False), ["a"], 1, T0)
    assert t2.cagrilar == []
    with pytest.raises(ValueError):
        mk.katalog_cek(_sag(t2), ["a"], 11, T0)


def test_hata_durumlari_partiyi_guvenli_sonlandirir_ve_anahtar_sizmaz():
    r = mk.katalog_cek(_sag(Sahte({}, durum=429)), ["a"], 2, T0)
    assert r.hatalar == ["HTTP 429"] and not r.satirlar

    def patlayan(*a):
        raise RuntimeError(f"baglanti hatasi {ANAHTAR}")
    r2 = mk.katalog_cek(_sag(patlayan), ["a"], 2, T0)
    assert r2.hatalar == ["RuntimeError"] and ANAHTAR not in repr(r2.__dict__)                    # ham hata metni saklanmaz
    assert ANAHTAR not in repr(_sag(Sahte({})).eksikler()) and ANAHTAR not in repr(md.saglayici_durumlari({"maviapi_anahtar": ANAHTAR}))
    r3 = mk.katalog_cek(_sag(lambda *a: (200, {"hatali": 1})), ["a"], 2, T0)
    assert r3.sema_uyarilari and not r3.satirlar


def test_katalog_csv_licensed_file_semasina_uyar_ve_inci_uydurulmaz():
    r = mk.katalog_cek(_sag(Sahte({1: [_kart(i) for i in range(1, 6)]})), ["a"], 1, T0)
    sonuc, kayit = licensed_file.oku_icerik(mk.csv_bayt(list(r.satirlar.values())), "maviapi.csv", "MaviAPI", "test sözleşmesi", T0.isoformat())
    assert sonuc.durum == "success" and len(kayit) == 5 and all(k["inci_beyan"] is None for k in kayit)
    assert all(k["urun"]["price"]["current"] > 0 for k in kayit)


def test_sema_raporu_deger_icermez():
    govde = {"id": 7, "name": "GİZLİ-AD", "price": 9.5, "yeni_alan": [1]}
    r = md.sema_raporu(govde, md.MaviApiSaglayici.BEKLENEN_URUN_ALANLARI)
    assert r["alanlar"]["name"] == "str" and "GİZLİ-AD" not in repr(r) and "brand" in r["eksik"] and r["ek_alanlar"] == ["yeni_alan"]


def test_probe_en_cok_iki_istek_atar_ve_rapor_deger_icermez():
    from scripts import provider_probe as pp
    cagri = []

    def t(yontem, url, basliklar, parametreler):
        cagri.append(url)
        if url.endswith("search_products"):
            return 200, {"products": [_kart(1)], "has_next": False}
        return 200, {"id": 1001, "name": "GİZLİ-AD", "brand": "M", "category": "K", "price": 5.0, "rating": 4.0, "rating_count": 3, "seller": {"name": "S"},
                     "url": "https://www.trendyol.com/x-p-1", "promotions": []}
    r = pp.yokla(ANAHTAR, "güneş kremi", t, T0)
    assert len(cagri) == 2 and r["kullanilan_kredi"] == 10 and r["sonuc"] == "TEMIZ"
    assert "GİZLİ-AD" not in repr(r) and ANAHTAR not in repr(r)
    r2 = pp.yokla(ANAHTAR, "x", lambda *a: (200, {"foo": []}), T0)
    assert r2["sonuc"] == "INCELE" and r2["kullanilan_kredi"] == 5


def test_kategori_normalizasyonu_ve_varyant_tekillestirme():
    assert {mk.kategori_normalize(x) for x in ("Güneş Kremi", " güneş  kremleri ", "GÜNEŞ KORUYUCU")} == {"Güneş Kremi"}
    assert mk.kategori_normalize("Yüz Temizleme Jeli") == "Yüz Temizleyici" and mk.kategori_normalize("ŞAMPUAN") == "Saç Bakım"
    assert mk.kategori_normalize("Parfüm  Seti") == "Parfüm Seti"
    kartlar = [_kart(1, group_id=7), _kart(2, group_id=7), _kart(3, group_id=8), _kart(1, group_id=7)]
    r = mk.katalog_cek(_sag(Sahte({1: kartlar})), ["a"], 1, T0)
    assert sorted(r.satirlar) == ["1001", "1003"] and r.varyant_tekrari == 1


@pytest.mark.entegrasyon
def test_sahte_mavi_katalogu_gercek_modda_butun_analizlere_baglanir_demodan_ayri(db_ortami):
    """UÇTAN UCA (SAHTE taşıma): MaviAPI kartları → CSV → ingestion → gerçek mod analizleri. İki gözlem tarihiyle fiyat takibi de çalışır."""
    from dataclasses import replace
    from dermaai.config import ayarlar
    from dermaai.services import accounts, analysis, dataset, ingestion

    kats = ["Güneş Kremi", "Yüz Serumu", "Nemlendirici Krem", "Yüz Temizleme Jeli", "Saç Bakım Şampuan", "Vücut Losyonu", "El Kremi", "Dudak Bakımı"]

    def sayfalar(carpan):
        kartlar = [_kart(i, category=kats[i % 8], price=round((50 + i * 3) * carpan, 2), original_price=round((70 + i * 3) * carpan, 2),
                         group_id=500 + i, name=f"Ürün {i} {kats[i % 8]} 50 ml", brand=f"Marka{i % 12}") for i in range(1, 161)]
        kartlar += [_kart(1, group_id=501), _kart(900, price=None), _kart(901, sponsored=True)]          # tekrar, geçersiz, reklam
        return {p + 1: kartlar[p * 36:(p + 1) * 36] for p in range(0, 6)}

    cfg = replace(ayarlar(), min_urun=100)
    with db_ortami.oturum() as s:
        from .conftest import plana_gecir
        k = accounts.kayit(s, "Pazar A", "pazar@ornek.com", "cok-guclu-parola-1")
        plana_gecir(s, k)                                                                            # Starter bölge sınırı kapsam testini daraltır
        for gun, carpan in (("2026-12-01", 1.0), ("2026-12-02", 1.1), ("2026-12-03", 1.1), ("2026-12-04", 1.21)):
            r = mk.katalog_cek(_sag(Sahte(sayfalar(carpan)), gunluk=1000, aylik=1000), ["kozmetik"], 6, T0, hedef_urun=300)
            assert len(r.satirlar) == 160 and r.atlanan == 1 and r.kredi == 30
            sonuc, kayit = licensed_file.oku_icerik(mk.csv_bayt(list(r.satirlar.values())), "maviapi.csv", "MaviAPI (test)", "test", f"{gun}T06:00:00+00:00")
            t = ingestion.dosya_etl(s, sonuc, kayit, cfg=cfg)
            assert t.terfi and not t.karantina
        assert analysis.kaynak_bilgisi(s, "gercek")["tekil_urun"] == 160 and analysis.kaynak_bilgisi(s, "demo") is None
        df = analysis.veri(s, analysis.Filtre(), k.organizasyon_id, "gercek")
        assert len(df) == 160 and df["urun_id"].is_unique and set(df["yaprak_kategori"]) >= {"Güneş Kremi", "Yüz Serumu", "Dudak Bakım"}
        assert analysis.genel_bakis(df) and analysis.kategori_analizi(df) and analysis.urun_analizi(df) and analysis.marka_analizi(df)
        takip = analysis.fiyat_takibi(s, analysis.Filtre(), "gercek", k.organizasyon_id)
        assert takip["tarama_sayisi"] == 4 and takip["degisim"]["fiyat_degisim_yuzde"].tolist() == pytest.approx([10.0] * 160, abs=0.1)
        assert analysis.fiyat_endeksi(s, None, k.organizasyon_id, grup="yaprak_kategori")["yeterli"]
        yz = analysis.yz_analizi(s, df, k.organizasyon_id)
        assert isinstance(yz, dict) and yz                                                           # ML modülü çökmeden çalışır (yeterlilik kendi kapılarında)
        d = analysis.danisman(s, df, k.organizasyon_id)
        assert isinstance(d, dict) and d
        from dermaai.analytics import pricing
        assert len(pricing.urun_karsilastir(df, [int(x) for x in df["urun_id"].head(3)])) >= 1
        gecmis = analysis.filtreli_gecmis(s, analysis.Filtre(), k.organizasyon_id, "gercek")
        uid = int(df["urun_id"].iloc[3])
        det = pricing.urun_detay(df, gecmis, uid)
        assert det["gozlem_sayisi"] == 4 and det["gecmis_yeterli"] and det["urun"]["url"].startswith("https://www.trendyol.com/")
        assert det["konum"]["kategori_urun_sayisi"] >= 5 and "fiyat_yuzdelik" in det["konum"] and "dogrulanmis_inci" in det["urun"] and det["urun"]["dogrulanmis_inci"] is None
        assert all(b["urun_id"] != uid for b in det["yakin_fiyatli_urunler"]) and "doğrulanmış_içerik (INCI)" in det["eksik_alanlar"]
        with pytest.raises(LookupError):
            pricing.urun_detay(df, gecmis, 999999999)
        assert dataset.aktif_tarama(s, "demo") is None                                               # demo/karantina ile karışmaz
        assert analysis.satici_satirlari(s, k.organizasyon_id).empty                                 # satıcı verisi yok → satış/kâr üretilmez
