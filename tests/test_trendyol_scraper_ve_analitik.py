"""Trendyol web scraper geliştirmeleri (kategori keşfi, çoklu satıcı teklifi, izinli yorum özeti, katalog köprüsü)
ve analitik/API testleri (duygu analizi, ürün benzerliği, satıcı hesapsız pazar danışmanı, toplayıcı durumu)."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from fastapi.testclient import TestClient

from dermaai.analytics import advisor, pricing, reviews
from dermaai.scraping import ADAPTORLER, zamanlayici
from dermaai.services import pazar_teklif as pt

from .conftest import YONETISIM

F = Path(__file__).parent / "fixtures" / "scraping"
ZAMAN = "2026-12-11T12:00:00+00:00"


def oku(ad: str) -> str:
    return (F / ad).read_text(encoding="utf-8")


# ------------------------------------------------------------------ 1. Trendyol scraper: dinamik kategori keşfi, teklif ayrımı, yorum özeti
def test_trendyol_dinamik_kategori_kesfi_ve_sorgu_temizligi():
    adaylar = ADAPTORLER["trendyol"].kategorileri_kesfet(oku("trendyol_kategori.html"))
    yollar = {a.yol: a for a in adaylar}
    assert "/cilt-bakimi-x-c85" in yollar and "/yuz-bakim-x-c143992" in yollar
    assert "/yuz-serumu-x-c103246" in yollar and "/yuz-nemlendirici-x-c103240" in yollar
    assert "/gunes-urunu-x-c143835" in yollar and "/goz-bakimi-x-c101380" in yollar and "/dudak-bakimi-x-c104101" in yollar
    assert all("?" not in y and "sst=" not in y and "q=" not in y for y in yollar)          # robots-yasak sorgular taşınmaz
    assert yollar["/yuz-serumu-x-c103246"].ust_yol == "/yuz-bakim-x-c143992"
    assert yollar["/goz-bakimi-x-c101380"].grup == "Göz Çevresi"
    assert yollar["/dudak-bakimi-x-c104101"].grup == "Dudak"


def test_trendyol_coklu_satici_teklifi_ve_izinli_yorum_ozeti():
    g = ADAPTORLER["trendyol"].urun_ayikla(oku("trendyol_urun_zengin.html"), "https://www.trendyol.com/cerave/losyon-p-555666777", ZAMAN)
    assert g.platform_urun_id == "555666777" and g.fiyat == 489.9 and g.onceki_fiyat == 599.9
    assert g.kategori_yolu == ["Cilt Bakımı", "Vücut Losyonu"]                               # DOM breadcrumb fallback
    assert [t["satici"] for t in g.satici_teklifleri] == ["Resmi Dermo Mağaza", "Eczane Plus", "Kozmetik Market"]
    assert [t["fiyat"] for t in g.satici_teklifleri] == [489.9, 515.0, 540.0]
    assert g.satici_teklifleri[0]["satici_puani"] == 4.8 and g.satici_teklifleri[2]["stokta"] is False
    # İzinli yorum özeti: yalnız toplu sayılar ve temalar; ham yorum ve yazar adı SAKLANMAZ
    assert g.yorum_ozeti is not None and g.yorum_ozeti["yorum"] == 3
    assert g.yorum_ozeti["olumlu_yorum"] == 1 and g.yorum_ozeti["notr_yorum"] == 1 and g.yorum_ozeti["olumsuz_yorum"] == 1
    assert "Gizli Yazar" not in str(g.yorum_ozeti) and "pompa kırık" not in str(g.yorum_ozeti)


def test_scraper_kayit_katalog_koprusu_ve_platform_filtresi(db_ortami):
    from dermaai.config import ayarlar
    from dermaai.db.session import oturum
    from dermaai.services import dataset
    from dataclasses import replace

    g1 = ADAPTORLER["trendyol"].urun_ayikla(oku("trendyol_urun.html"), "https://www.trendyol.com/lrp/anthelios-p-111222333", ZAMAN)
    g2 = ADAPTORLER["trendyol"].urun_ayikla(oku("trendyol_urun_zengin.html"), "https://www.trendyol.com/cerave/losyon-p-555666777", ZAMAN)
    with oturum() as s:
        pt.kaydet(s, [g1, g2])
        kat = pt.katalog(s, "trendyol")
        assert kat["toplam"] == 2
        cerave = next(r for r in kat["satirlar"] if r["marka"] == "CeraVe")
        assert len(cerave["satici_teklifleri"]) == 3 and cerave["yorum_ozeti"]["yorum"] == 3
        assert "__satici_teklifleri" not in cerave["ozellikler"]
        # Katalog köprüsü: standart DermaAI analiz kataloğuna aktar
        tarama = pt.kataloga_aktar(s, "trendyol", kaynak_adi="Test Toplayıcı", lisans="TEST-1", cfg=replace(ayarlar(), min_urun=2))
        assert tarama.terfi and tarama.tekil_urun == 2
        df = dataset.aktif_veri(s, mod="gercek")
        z = dataset.zengin_alanlar(s, mod="gercek")
        assert set(df["urun_id"]) == {111222333, 555666777}
        satir_c = z[z["urun_id"] == 555666777].iloc[0]
        assert len(satir_c["teklifler"]) == 3 and satir_c["yorum_ozeti"]["olumlu_yorum"] == 1


def test_zamanlayici_sadece_trendyol_ve_kategori_kesfi(db_ortami):
    from dermaai.db.session import oturum

    class Yanit:
        def __init__(self, kod, metin):
            self.status_code, self.text, self.headers = kod, metin, {}

    class Oturum:
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def get(self, url, **kw):
            if url.endswith("/robots.txt"):
                return Yanit(200, "User-agent: *\nDisallow: /*?sst=\n")
            if "-x-c" in url:
                return Yanit(200, oku("trendyol_kategori.html") if "cilt-bakimi" in url else oku("trendyol_liste.html"))
            return Yanit(200, oku("trendyol_urun.html"))

    env = {"DERMAAI_SCRAPE_AUTOSYNC": "true", "DERMAAI_SCRAPE_LIVE": "true", "DERMAAI_SCRAPE_TRENDYOL_ETKIN": "true",
           "DERMAAI_SCRAPE_TRENDYOL_IZIN_REFERANSI": "TEST", "DERMAAI_SCRAPE_PLATFORMLAR": "trendyol",
           "DERMAAI_SCRAPE_KATEGORI_KESIF": "true", "DERMAAI_SCRAPE_KATEGORI_SAYFA": "1", **YONETISIM}
    with oturum() as s:
        pt.kategori_ekle(s, "trendyol", "/cilt-bakimi-x-c85", "Cilt Bakımı", "Yüz")
        r = zamanlayici.tur(s, env, lambda: Oturum(), simdi=dt.datetime(2026, 12, 11, 12, tzinfo=dt.timezone.utc), uyku=lambda x: None)
        assert "kapsam dışı" in r["kaynaklar"]["amazon_tr"]["atlandi"]
        assert "kapsam dışı" in r["kaynaklar"]["hepsiburada"]["atlandi"]
        assert r["kaynaklar"]["trendyol"]["kesfedilen_kategori"] >= 4
        assert len(pt.kategoriler(s, "trendyol")) >= 5


# ------------------------------------------------------------------ 2. Analitik: duygu analizi, ürün benzerliği, pazar danışmanı
def test_yorum_duygu_dagilimi_ve_olumlu_temalar():
    yorumlar = [
        {"puan": 5, "metin": "Harika nemlendiriyor, hızlı emiliyor ve çok memnun kaldım"},
        {"puan": 5, "metin": "Fiyatına göre çok etkili, özenli paketleme ve hızlı kargo"},
        {"puan": 3, "metin": "İdare eder, normal bir ürün"},
        {"puan": 1, "metin": "Cildimi tahriş etti ve kargo geç geldi"},
        {"metin": "Çok beğendim, yumuşacık yaptı"},
        {"metin": "Berbat, asla tavsiye etmem"},
    ]
    r = reviews.sikayet_analizi(yorumlar)
    assert r["yorum"] == 6 and r["olumlu_yorum"] == 3 and r["notr_yorum"] == 1 and r["olumsuz_yorum"] == 2
    assert r["duygu_dagilimi"] == {"olumlu": 3, "notr": 1, "olumsuz": 2}
    assert r["olumlu_oran_yuzde"] == 50.0 and r["olumsuz_oran_yuzde"] == 33.3
    assert any(t["tema"] == "nemlendirme" for t in r["olumlu_temalar"])
    assert any(t["tema"] == "tahris" for t in r["temalar"])


def test_cok_faktorlu_urun_benzerligi(gercek_df):
    ilk_id = int(gercek_df["urun_id"].iloc[0])
    r = pricing.benzer_urunler(gercek_df, ilk_id, limit=5)
    assert r["urun_id"] == ilk_id and len(r["benzerler"]) >= 1
    assert all(0 <= b["benzerlik_skoru"] <= 100 and b["urun_id"] != ilk_id for b in r["benzerler"])
    assert "eşdeğer" in r["uyari"].lower()


def test_pazar_sorulari_satici_hesabi_olmadan(gercek_df):
    kartlar = advisor.pazar_sorulari(gercek_df, "Test Tarama", soru="fiyat ve kampanya durumu nasıl?")
    assert len(kartlar) >= 2
    assert kartlar[0]["anahtar"] == "fiyat"                                                  # soruya göre en ilgili kart başa gelir
    assert all(k["sonuc"] and k["belirsizlik"] and k["kaynak"] for k in kartlar)


# ------------------------------------------------------------------ 3. API entegrasyonu (satıcı hesabı OLMADAN)
def test_api_yeni_pazar_uclari_satici_hesabi_olmadan(db_ortami, ham_kayitlar):
    from dermaai.api.main import app
    from dermaai.collectors.trendyol_public import TaramaSonucu
    from dermaai.config import ayarlar
    from dermaai.db.session import oturum
    from dermaai.services import ingestion
    from dataclasses import replace

    with oturum() as s:
        sonuc = TaramaSonucu("trendyol_public", "2026-12-11T09:00:00+00:00", "2026-12-11T09:05:00+00:00",
                             "success", True, 1, 1, len(ham_kayitlar))
        assert ingestion.taramayi_kaydet(s, sonuc, ham_kayitlar, cfg=replace(ayarlar(), min_urun=10)).terfi
    c = TestClient(app)
    assert c.post("/auth/kayit", json={"organizasyon": "Pazar Org", "eposta": "pazar@ornek.com", "sifre": "Guv3nli!Sifre"}).status_code == 201
    tok = c.post("/auth/giris", json={"eposta": "pazar@ornek.com", "sifre": "Guv3nli!Sifre"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}

    # Satıcı hesabı yok: /ben bunu açıkça bildirir
    ben = c.get("/ben", headers=h).json()
    assert ben["satici_verisi_var"] is False

    # Toplayıcı durumu salt okunur ve Trendyol odaklı
    td = c.get("/pazar/toplayici-durumu", headers=h)
    assert td.status_code == 200
    body = td.json()
    assert body["etkin_platform"] == "trendyol" and body["trendyol"]["canli_izinli"] is False
    assert set(body["ertelenen_platformlar"]) == {"amazon_tr", "hepsiburada"}

    # Ürün detayında ve ayrı uçta çok faktörlü benzer ürünler
    urunler = c.get("/urunler", headers=h).json()
    uid = urunler[0]["urun_id"]
    detay = c.get(f"/urunler/{uid}/detay", headers=h).json()
    assert "benzer_urunler" in detay and isinstance(detay["benzer_urunler"]["benzerler"], list)
    assert {"gozlem", "en_dusuk", "en_yuksek", "degisim"} <= set(detay["fiyat_ozeti"]) and "ozellikler" in detay["urun"]
    assert body["kontrol"] is not None and body["kontrol"]["turlar"] == [] and body["kontrol"]["zamanlayici"]["acik"] is False
    b = c.get(f"/urunler/{uid}/benzer", headers=h)
    assert b.status_code == 200 and b.json()["urun_id"] == uid

    # AI pazar danışmanı: satıcı hesabı olmadan pazar soruları döner
    dan = c.get("/analiz/danisman?llm=false&soru=fiyat", headers=h)
    assert dan.status_code == 200 and len(dan.json()["pazar_sorulari"]) >= 2

    # Yorum + duygu + fırsatlar
    yor = c.post("/analiz/yorum-sikayet", headers=h, json={"yorumlar": [{"puan": 5, "metin": "Harika nemlendiriyor"}, {"puan": 1, "metin": "Kargo geç geldi"}]}).json()
    assert yor["olumlu_yorum"] == 1 and yor["olumsuz_yorum"] == 1 and "ihtiyac_firsatlari" in yor
