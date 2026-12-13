"""Satıcı API istemcisi, veri sağlayıcıları, tarihsel analiz ve Tur 3 güvenlik düzeltmeleri.

Satıcı API testleri dokümandaki biçime göre SAHTE HTTP kullanır; CSV ve satır içerikleri yalnız test verisidir,
ürüne gerçek veri olarak girmez.
"""
from __future__ import annotations

import datetime as dt
import os

import pytest

from dermaai.api.proxy import istemci_ip
from dermaai.collectors.trendyol_seller import (SaticiApiHatasi, SaticiKimligi, TrendyolSaticiIstemcisi,
                                                paket_satirlari, satici_id_dogrula, urun_satirlari)

from .conftest import ESKI, plana_gecir

UTC = dt.timezone.utc


# ------------------------------------------------------------------ satıcı API istemcisi
class _Yanit:
    def __init__(self, kod, govde=None, headers=None):
        self.status_code, self._g, self.headers = kod, govde or {}, headers or {}

    def json(self):
        return self._g


class _Http:
    def __init__(self, *yanitlar):
        self.yanitlar, self.istekler = list(yanitlar), []

    def get(self, url, params=None, **kw):
        self.istekler.append((url, dict(params or {}), kw))
        return self.yanitlar.pop(0) if self.yanitlar else _Yanit(200, {"content": [], "hasMore": False})


def _istemci(http, uykular=None):
    return TrendyolSaticiIstemcisi(SaticiKimligi("42", "a", "s"), http, siparis_araligi=0, urun_araligi=0,
                                   uyku=(uykular.append if uykular is not None else lambda _: None))


@pytest.mark.sahte_dis_servis
def test_satici_api_siparis_akisi_14_gunluk_pencere_ve_imlec():
    http = _Http(_Yanit(200, {"content": [], "hasMore": True, "nextCursor": "c1"}))
    bitis = dt.datetime(2026, 12, 1, tzinfo=UTC)
    list(_istemci(http).siparis_satirlari(bitis - dt.timedelta(days=200), bitis))
    url, ilk, kw = http.istekler[0]
    assert url == "https://apigw.trendyol.com/integration/order/sellers/42/orders/stream"
    assert kw["headers"]["User-Agent"] == "42 - SelfIntegration"
    assert http.istekler[1][1]["nextCursor"] == "c1"
    pencereler = [p for _, p, _ in http.istekler if "nextCursor" not in p]
    assert all(p["lastModifiedEndDate"] - p["lastModifiedStartDate"] <= 14 * 86_400_000 for p in pencereler)
    assert pencereler[0]["lastModifiedStartDate"] == int((bitis - dt.timedelta(days=90)).timestamp() * 1000)
    assert pencereler[-1]["lastModifiedEndDate"] == int(bitis.timestamp() * 1000)
    assert "startDate" not in ilk and ilk["size"] <= 200


@pytest.mark.sahte_dis_servis
def test_satici_api_429_bekleyip_tekrar_dener_401_denemez():
    uykular = []
    http = _Http(_Yanit(429, headers={"Retry-After": "7"}), _Yanit(200, {"content": []}))
    _istemci(http, uykular).baglanti_testi()
    assert uykular == [7.0] and len(http.istekler) == 2
    http = _Http(_Yanit(401))
    with pytest.raises(SaticiApiHatasi, match="401"):
        _istemci(http).baglanti_testi()
    assert len(http.istekler) == 1
    http = _Http(*[_Yanit(429)] * 10)
    with pytest.raises(SaticiApiHatasi, match="429"):
        _istemci(http).baglanti_testi()
    assert len(http.istekler) == 4


def test_satir_tutari_birim_brutten_degil_net_fiyat_carpi_adet():
    paket = {"orderNumber": "7", "shipmentPackageId": 5, "status": "Delivered", "lines": [
        {"barcode": "X", "quantity": 3, "lineUnitPrice": 80.0, "lineGrossAmount": 100.0, "contentId": 11},
        {"barcode": "X", "quantity": 1, "lineUnitPrice": 80.0}]}
    (s,) = paket_satirlari(paket)
    assert s["paket_id"] == 5 and s["urun_icerik_id"] == 11 and s["adet"] == 4 and s["satir_tutari"] == 320.0


def test_urun_satirlari_ve_satici_id_dogrulama():
    (u,) = urun_satirlari({"contentId": 1, "title": "Krem", "brand": {"name": "M"}, "category": {"name": "El Kremi"},
                           "variants": [{"barcode": "B", "price": {"salePrice": 90, "listPrice": 100}, "onSale": True},
                                        {"price": {}}]})
    assert u["satis_fiyati"] == 90 and u["marka"] == "M" and u["kategori"] == "El Kremi"
    for kotu in ("12/../34", "abc", "", "１２"):
        with pytest.raises(ValueError):
            satici_id_dogrula(kotu)


# ------------------------------------------------------------------ vekil güveni
def test_x_forwarded_for_yalniz_guvenilen_vekilden(monkeypatch):
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "true")
    monkeypatch.delenv("TRUSTED_PROXY_HOSTS", raising=False)
    assert istemci_ip("203.0.113.9", "1.2.3.4") == "203.0.113.9"
    monkeypatch.setenv("TRUSTED_PROXY_HOSTS", "10.0.0.2")
    assert istemci_ip("203.0.113.9", "1.2.3.4") == "203.0.113.9"
    assert istemci_ip("10.0.0.2", "6.6.6.6, 1.2.3.4") == "1.2.3.4"


# ------------------------------------------------------------------ Redis (gerçek sunucu)
@pytest.mark.skipif(not os.getenv("TEST_REDIS_URL"), reason="TEST_REDIS_URL yok: gerçek Redis testi")
def test_redis_hiz_siniri_gercek_sunucu_ve_kopyalar_arasi_ortak():
    pytest.importorskip("redis")
    from dermaai.api.ratelimit import RedisHizSiniri
    a, b = RedisHizSiniri(os.environ["TEST_REDIS_URL"]), RedisHizSiniri(os.environ["TEST_REDIS_URL"])
    from uuid import uuid4
    anahtar = "qa-" + uuid4().hex
    assert a.saglik()
    assert a.izin_ver(anahtar, 2, 60)[0] and b.izin_ver(anahtar, 2, 60)[0]
    izin, sonra = a.izin_ver(anahtar, 2, 60)
    assert not izin and 1 <= sonra <= 60


def test_redis_erisilemezse_bellek_sinirina_duser():
    pytest.importorskip("redis")
    from dermaai.api.ratelimit import RedisHizSiniri
    h = RedisHizSiniri("redis://127.0.0.1:1/0")
    assert not h.saglik()
    assert h.izin_ver("k", 1, 60)[0] and not h.izin_ver("k", 1, 60)[0]


# ------------------------------------------------------------------ lisanslı dosya + tarihsel analiz
def _csv(yol, carpan=1.0, n=120, bozuk=0):
    satirlar = ["urun_id,ad,marka,kategori,fiyat,puan,puan_sayisi"]
    satirlar += [f"{1000+i},Test Kremi {i} 50 ml,Marka{i % 3},El Kremi,{(100 + i) * carpan:.2f},4.5,{10 + i}" for i in range(n)]
    satirlar += ["abc,Bozuk,M,El Kremi,10,,"] * bozuk
    yol.write_text("\n".join(satirlar), encoding="utf-8")
    return yol


@pytest.mark.entegrasyon
def test_lisansli_dosya_aktarimi_ve_tarihsel_analiz(db_ortami, tmp_path):
    from dermaai import providers
    from dermaai.services import accounts, analysis, ingestion
    with db_ortami.oturum() as s:
        k = accounts.kayit(s, "Firma", "a@ornek.com", "cok-guclu-parola-1")
        durum = {d.kod: d for d in providers.durumlar(s, k.organizasyon_id)}
        assert not durum["licensed_file"].hazir and not durum["trendyol_public"].hazir
        assert any("API anahtarı yok" in e for e in durum["trendyol_seller_api"].eksikler)
        with pytest.raises(ValueError):
            ingestion.lisansli_dosya_aktar(s, _csv(tmp_path / "x.csv"), "Tedarikçi", "", "2026-11-01")
        for i, carpan in enumerate([1.0, 1.1, 1.1, 1.21]):
            t = ingestion.lisansli_dosya_aktar(s, _csv(tmp_path / f"{i}.csv", carpan), "Tedarikçi", "SOZ-1",
                                               f"2026-11-0{i + 1}T06:00:00+00:00")
            assert t.terfi and not t.karantina and t.parametreler["lisans"] == "SOZ-1"
        ayni = ingestion.lisansli_dosya_aktar(s, tmp_path / "3.csv", "Tedarikçi", "SOZ-1", "2026-11-04T06:00:00+00:00")
        assert ayni.id == t.id
        assert analysis.kaynak_bilgisi(s)["kaynak_adi"] == "Tedarikçi"

        for grup in ("bolge", "marka", "yaprak_kategori"):
            e = analysis.fiyat_endeksi(s, None, k.organizasyon_id, grup=grup)
            assert e["yeterli"] and e["egilim"]["son_endeks"].tolist() == pytest.approx([121.0] * len(e["egilim"]), abs=0.1)
        # Fiyat filtresi son duruma uygulanır: sınırı sonradan aşan ürünün geçmişi bölünmez
        r = analysis.fiyat_takibi(s, analysis.Filtre(fiyat_min=150), "gercek", k.organizasyon_id)
        assert r["tarama_sayisi"] == 4 and r["degisim"]["fiyat_degisim_yuzde"].tolist() == pytest.approx(
            [10.0] * len(r["degisim"]), abs=0.05)
        assert r["gecmis"].groupby("urun_id").size().eq(4).all()


@pytest.mark.entegrasyon
def test_eksik_satirli_dosya_terfi_etmez_ve_demo_tekrar_aktarilmaz(db_ortami, tmp_path):
    from dermaai.services import dataset, ingestion
    with db_ortami.oturum() as s:
        t = ingestion.lisansli_dosya_aktar(s, _csv(tmp_path / "b.csv", bozuk=60), "T", "L", "2026-11-01")
        assert t.durum == "partial" and not t.terfi and dataset.aktif_tarama(s) is None
        assert ingestion.eski_veriyi_aktar(s, ESKI).id == ingestion.eski_veriyi_aktar(s, ESKI).id


# ------------------------------------------------------------------ plan ve rol sınırları
@pytest.mark.guvenlik
def test_starter_tarihsel_veride_de_bolge_sinirini_asamaz(db_ortami):
    from dermaai.services import accounts, analysis, ingestion, plans
    with db_ortami.oturum() as s:
        ingestion.eski_veriyi_aktar(s, ESKI)
        k = accounts.kayit(s, "Firma", "a@ornek.com", "cok-guclu-parola-1")
        g = analysis.fiyat_takibi(s, None, "demo", k.organizasyon_id)["gecmis"]
        assert g["bolge"].nunique() == plans.BASLANGIC_BOLGE_LIMITI
        with pytest.raises(plans.PlanLimitiAsildi):
            analysis.satis_raporu(s, k.organizasyon_id)


@pytest.mark.guvenlik
def test_pasif_kullanici_acilarak_limit_asilamaz_ve_izleyici_yazamaz(db_ortami):
    from dermaai.services import accounts, plans
    with db_ortami.oturum() as s:
        sahip = accounts.kayit(s, "Firma", "a@ornek.com", "cok-guclu-parola-1")
        plana_gecir(s, sahip)
        u = [accounts.kullanici_ekle(s, sahip, f"u{i}@ornek.com", "cok-guclu-parola-2", "izleyici") for i in range(4)]
        accounts.kullanici_durumu(s, sahip, u[0].id, False)
        accounts.kullanici_ekle(s, sahip, "yeni@ornek.com", "cok-guclu-parola-2")
        with pytest.raises(plans.PlanLimitiAsildi):
            accounts.kullanici_durumu(s, sahip, u[0].id, True)
        with pytest.raises(accounts.YetkiHatasi):
            accounts.yazma_yetkisi(u[1])


@pytest.mark.guvenlik
def test_gunluk_is_aboneligi_kapsamayan_saticiyi_senkronlamaz(db_ortami):
    from dermaai.config import Ayarlar
    from dermaai.services import accounts, collection
    with db_ortami.oturum() as s:
        k = accounts.kayit(s, "Firma", "a@ornek.com", "cok-guclu-parola-1")
        collection.satici_baglantisi_kaydet(s, k.organizasyon_id, "1", "k", "s")
        assert collection.gunluk_guncelleme(s, Ayarlar(kamu_toplama_acik=False), gunluk=lambda m: None) == []


@pytest.mark.guvenlik
@pytest.mark.sahte_dis_servis
def test_satici_senkron_kismi_basari_ve_katalog_fiyat_gecmisi(db_ortami):
    from dermaai.services import accounts, analysis, collection

    class Istemci:
        def __init__(self, fiyat, siparis_hatasi=False):
            self.fiyat, self.hata = fiyat, siparis_hatasi

        def siparis_satirlari(self, bas, bit):
            yield {"siparis_no": "1", "paket_id": 1, "siparis_tarihi": bit, "durum": "Delivered", "urun_icerik_id": 1,
                   "barkod": "B", "urun_adi": "Krem", "adet": 1, "birim_fiyat": 10.0, "satir_tutari": 10.0, "indirim": 0}
            if self.hata:
                raise SaticiApiHatasi("Trendyol API HTTP 500 döndürdü.")

        def urunler(self):
            yield {"barkod": "B", "urun_icerik_id": 1, "stok_kodu": "S", "urun_adi": "Krem", "marka": "M",
                   "kategori": "El Kremi", "satis_fiyati": self.fiyat, "liste_fiyati": self.fiyat, "satista": True}

    with db_ortami.oturum() as s:
        k = accounts.kayit(s, "Satıcı", "s@ornek.com", "cok-guclu-parola-1")
        plana_gecir(s, k)
        collection.satici_baglantisi_kaydet(s, k.organizasyon_id, "9", "k", "s")
        t = collection.satici_senkron(s, k.organizasyon_id, istemci=Istemci(100.0, siparis_hatasi=True))
        assert t.durum == "partial" and t.hatalar[0].asama == "siparisler"
        assert analysis.satici_ozeti(s, k.organizasyon_id).empty  # yarım sipariş adımı geri alındı
        assert collection.satici_senkron(s, k.organizasyon_id, istemci=Istemci(120.0)).durum == "success"
        r = analysis.satis_raporu(s, k.organizasyon_id)
        assert r["senkron_sayisi"] == 2 and r["fiyat_degisimi"]["fiyat_degisim_yuzde"].tolist() == [20.0]
        assert collection.satici_baglantisi_sil(s, k.organizasyon_id)


# ------------------------------------------------------------------ API uçları
@pytest.fixture
def api(db_ortami):
    from fastapi.testclient import TestClient
    from dermaai.api.main import app, hiz
    from dermaai.services import ingestion
    hiz.sifirla()
    with db_ortami.oturum() as s:
        ingestion.eski_veriyi_aktar(s, ESKI)
    return TestClient(app)


@pytest.mark.guvenlik
def test_api_saglayici_durumu_endeks_ve_istek_kimligi(api):
    api.post("/auth/kayit", json={"organizasyon": "Test", "eposta": "x@ornek.com", "sifre": "cok-guclu-parola-1"})
    t = api.post("/auth/giris", json={"eposta": "x@ornek.com", "sifre": "cok-guclu-parola-1"}).json()["access_token"]
    h = {"Authorization": f"Bearer {t}"}
    k = {x["kod"]: x for x in api.get("/veri/saglayicilar", headers=h).json()}
    assert not k["trendyol_seller_api"]["hazir"] and k["legacy_browser_import"]["veri_turu"] == "demo"
    assert api.get("/fiyat/endeks", params={"mod": "demo", "grup": "marka"}, headers=h).json()["yeterli"] is False
    assert api.get("/satis/ozet", headers=h).status_code == 402
    bos = api.get("/analiz/genel", params={"mod": "demo", "fiyat_min": 10**9}, headers=h)
    assert bos.status_code == 404 and "filtre" in bos.json()["detail"]
    assert api.get("/saglik", headers={"X-Request-ID": "a b<script>"}).headers["X-Request-ID"] != "a b<script>"
    assert api.get("/saglik", headers={"X-Request-ID": "abc-123"}).headers["X-Request-ID"] == "abc-123"
    imzasiz = api.post("/odeme/webhook/hmac", content=b"x", headers={"x-dermaai-imza": "ç".encode("latin-1")})
    assert imzasiz.status_code == 400
