"""Faz 3 doğrulamaları. Dosyalar ve HTTP servisleri yalnız test verisidir."""

import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from io import BytesIO

import pytest
import requests
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from dermaai.config import ayarlar
from dermaai.db.models import Tarama, Urun, UrunAnlik
from dermaai.providers.licensed_file import oku_icerik
from dermaai.services import dataset, ingestion

pytestmark = pytest.mark.entegrasyon

HEADER = "urun_id,ad,marka,kategori,fiyat"


def _dosya(body: str, tarih="2026-01-01", kaynak="Yerel test"):
    return oku_icerik(f"{HEADER}\n{body}".encode(), "test.csv", kaynak, "FIXTURE", tarih)


def _cfg():
    return replace(ayarlar(), min_urun=1)


def test_excel_kalite_duplikasyon_ve_kaynak_izi(db_ortami):
    kitap = Workbook()
    kitap.active.append(HEADER.split(","))
    kitap.active.append([1000, "Krem", "Marka", "El Kremi", 10.5])
    kitap.active.append([1000, "Krem", "Marka", "El Kremi", 15])
    kitap.active.append([1001, "=2+3", "Marka", "El Kremi", 5])
    tampon = BytesIO()
    kitap.save(tampon)
    args = (tampon.getvalue(), "kaynak.xlsx", "Test", "FIXTURE", "2026-01-01")
    sonuc, kayit = oku_icerik(*args)
    onizleme = ingestion.dosyayi_incele(sonuc, kayit, _cfg())
    assert onizleme["kalite"]["skor"] == 66.67 and onizleme["kalite"]["tekrar_eden"] == 1
    assert onizleme["hatalar"][0]["satir"] == "Satır 4"
    with db_ortami.oturum() as s:
        assert s.scalar(select(func.count()).select_from(Tarama)) == 0
        t = ingestion.dosya_etl(s, sonuc, kayit, cfg=replace(_cfg(), min_kapsama=0.6))
        assert t.terfi and t.tekil_urun == 1 and t.ham_dosya == "kaynak.xlsx"
        assert t.parametreler["bicim"] == "xlsx" and len(t.ham_sha256) == 64
        assert ingestion.dosya_etl(s, *oku_icerik(*args), cfg=_cfg()).id == t.id
        assert dataset.aktif_veri(s).iloc[0]["fiyat"] == 10.5


def test_reddedilen_girdi_ve_yukleme_rollback_mevcut_gozlemi_korur(db_ortami, monkeypatch):
    with db_ortami.oturum() as s:
        ilk = ingestion.dosya_etl(s, *_dosya("1,İlk,M,El Kremi,10"), cfg=_cfg())
        reddedilen = ingestion.dosya_etl(s, *_dosya("1,Değiştirme,M,El Kremi,", "2026-01-02"), cfg=_cfg())
        assert not reddedilen.terfi
        assert s.scalar(select(func.count()).select_from(UrunAnlik)) == 1
        assert dataset.aktif_veri(s).iloc[0]["ad"] == "İlk"

        def hata(*_):
            raise IntegrityError("insert", {}, Exception("fixture"))

        monkeypatch.setattr(ingestion, "alarmlari_degerlendir", hata)
        basarisiz = ingestion.dosya_etl(s, *_dosya("2,Yeni,M,El Kremi,20", "2026-01-03"), cfg=_cfg())
        assert basarisiz.durum == "failed" and basarisiz.hatalar[0].asama == "yukleme"
        assert s.get(Urun, 2) is None and dataset.aktif_tarama(s).id == ilk.id
    with db_ortami.oturum() as s:
        assert s.scalar(select(func.count()).select_from(Tarama)) == 3
        assert s.scalar(select(func.count()).select_from(UrunAnlik)) == 1


def test_gozlem_bilgisi_tarih_ve_modlar_arasinda_sabit(db_ortami):
    with db_ortami.oturum() as s:
        ingestion.dosya_etl(s, *_dosya("7,Eski,M,El Kremi,10"), cfg=_cfg())
        ingestion.dosya_etl(s, *_dosya("7,Son,M,El Kremi,12", "2026-01-03"), cfg=_cfg())
        ingestion.dosya_etl(s, *_dosya("7,Demo,D,El Kremi,99", "2026-01-04"), demo=True, cfg=_cfg())
        assert dataset.aktif_veri(s, mod="gercek").iloc[0]["ad"] == "Son"
        assert dataset.aktif_veri(s, mod="demo").iloc[0]["ad"] == "Demo"
        assert dataset.fiyat_gecmisi(s).sort_values("zaman")["ad"].tolist() == ["Eski", "Son"]
        assert dataset.fiyat_gecmisi(s).sort_values("zaman")["fiyat"].tolist() == [10, 12]


def test_csv_metinleri_excel_raporunda_formul_olmaz(db_ortami):
    from dermaai.reports.builder import excel_raporu
    with db_ortami.oturum() as s:
        t = ingestion.dosya_etl(s, *_dosya("1,=1+1,M,El Kremi,10"), cfg=_cfg())
        assert t.terfi
        dosya = excel_raporu(dataset.aktif_veri(s), {"kaynak": "test"})
    with BytesIO(dosya) as tampon:
        kitap = load_workbook(tampon, read_only=True)
        try:
            assert kitap["Ürünler"]["B2"].value == "=1+1"
            assert kitap["Ürünler"]["B2"].data_type == "s"
        finally:
            kitap.close()


def test_ust_islem_iptalinde_savepoint_kalici_olmaz(db_ortami):
    with pytest.raises(RuntimeError, match="iptal"):
        with db_ortami.oturum() as s:
            assert ingestion.dosya_etl(s, *_dosya("1,İptal,M,El Kremi,10"), cfg=_cfg()).terfi
            raise RuntimeError("iptal")
    with db_ortami.oturum() as s:
        assert s.scalar(select(func.count()).select_from(Tarama)) == 0
        assert s.scalar(select(func.count()).select_from(Urun)) == 0


def test_es_zamanli_ayni_dosya_postgresql(db_ortami):
    if db_ortami.motor().dialect.name != "postgresql":
        pytest.skip("PostgreSQL aktarım kilidi testi")
    cfg = _cfg()

    def aktar(_):
        with db_ortami.oturum() as s:
            return ingestion.dosya_etl(s, *_dosya("1,Paralel,M,El Kremi,10"), cfg=cfg).id

    with ThreadPoolExecutor(max_workers=2) as executor:
        ids = list(executor.map(aktar, range(2)))
    with db_ortami.oturum() as s:
        assert ids[0] == ids[1]
        assert s.scalar(select(func.count()).select_from(UrunAnlik)) == 1


def test_api_yetki_onizleme_aktarim_ve_iz(db_ortami, monkeypatch):
    from dermaai.api.main import app
    monkeypatch.setenv("DERMAAI_FILE_IMPORT_MODE", "gercek")
    monkeypatch.setenv("PLATFORM_ADMIN_EMAILS", "platform@example.com")
    monkeypatch.setenv("SCAN_MIN_PRODUCTS", "1")
    ayarlar.cache_clear()
    api = TestClient(app)

    def kayit(eposta):
        kimlik = {"eposta": eposta, "sifre": "test-aktarim-parolasi"}
        assert api.post("/auth/kayit", json={"organizasyon": "Test Alanı", **kimlik}).status_code == 201
        return {"Authorization": "Bearer " + api.post("/auth/giris", json=kimlik).json()["access_token"]}

    admin, uye = kayit("platform@example.com"), kayit("uye@example.com")
    params = {"dosya": "test.csv", "kaynak": "T", "lisans": "FIXTURE", "veri_tarihi": "2026-01-01"}
    content = f"{HEADER}\n10,Krem,M,El Kremi,12".encode()
    assert api.post("/veri/aktarim", params=params, headers=uye, content=content).status_code == 403
    assert api.post("/veri/aktarim", params=params, headers=admin, content=content).json()["terfi"]
    assert api.get("/taramalar", headers=admin).json() == []
    assert api.post("/veri/aktarim", params={**params, "islem": "aktar"}, headers=admin, content=content).status_code == 422
    params.update(islem="aktar", hak_onayi="true")
    ilk = api.post("/veri/aktarim", params=params, headers=admin, content=content)
    assert ilk.status_code == 200 and ilk.json()["terfi"]
    tarama_id = ilk.json()["tarama_id"]
    assert api.post("/veri/aktarim", params=params, headers=admin, content=content).json()["tarama_id"] == tarama_id
    assert api.get(f"/taramalar/{tarama_id}", headers=admin).json()["iz"]["lisans"] == "FIXTURE"
    assert "lisans" not in api.get(f"/taramalar/{tarama_id}", headers=uye).json()["iz"]
    bozuk = api.post("/veri/aktarim", params=params, headers=admin, content=b"kolon\nbozuk")
    assert bozuk.status_code == 200 and bozuk.json()["durum"] == "failed"
    assert api.get(f"/taramalar/{bozuk.json()['tarama_id']}", headers=admin).json()["hatalar"][0]["asama"] == "dosya"
    assert api.post("/veri/aktarim", params=params, headers=admin, content=b"x" * (5 * 1024 * 1024 + 1)).status_code == 413
    gereksiz = (b"x" * (1024 * 1024) for _ in range(6))
    assert api.post("/veri/aktarim", params=params, headers=admin, content=gereksiz).status_code == 413
    assert api.post("/veri/aktarim", params={**params, "dosya": "test.csv.exe"}, headers=admin, content=content).status_code == 422


def test_satici_zaman_asiminda_tekrar_ve_uzun_retry_after():
    from dermaai.collectors.trendyol_seller import SaticiApiHatasi, SaticiKimligi, TrendyolSaticiIstemcisi

    class Yanıt:
        status_code = 429
        headers = {"Retry-After": "120"}

    class Http:
        def __init__(self):
            self.sayac = 0

        def get(self, *args, **kwargs):
            assert kwargs["timeout"] == 30 and not kwargs["allow_redirects"]
            self.sayac += 1
            if self.sayac == 1:
                raise requests.Timeout()
            return Yanıt()

    bekleme, http = [], Http()
    istemci = TrendyolSaticiIstemcisi(SaticiKimligi("42", "mock", "mock"), http, urun_araligi=0, uyku=bekleme.append)
    with pytest.raises(SaticiApiHatasi, match="daha uzun"):
        istemci.baglanti_testi()
    assert http.sayac == 2 and bekleme == [2.0]


def test_satici_artimli_imlec_ve_hatali_adim(db_ortami):
    from dermaai.collectors.trendyol_seller import SaticiApiHatasi
    from dermaai.services import accounts, collection

    class Istemci:
        def siparis_satirlari(self, baslangic, bitis):
            assert dt.timedelta(days=2) < bitis - baslangic < dt.timedelta(days=4)
            raise SaticiApiHatasi("Test hatası")

        def urunler(self):
            return []

    with db_ortami.oturum() as s:
        user = accounts.kayit(s, "Test", "test@example.com", "test-aktarim-parolasi")
        baglanti = collection.satici_baglantisi_kaydet(s, user.organizasyon_id, "42", "key", "secret")
        imlec = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)
        baglanti.son_senkron = imlec
        t = collection.satici_senkron(s, user.organizasyon_id, istemci=Istemci(), artimli=True)
        assert t.durum == "partial" and t.hatalar[0].asama == "siparisler"
        kayitli = baglanti.son_senkron
        # SQLite dilimsiz UTC, PostgreSQL oturum diliminde dilimli değer döndürür.
        assert (kayitli if kayitli.tzinfo else kayitli.replace(tzinfo=dt.timezone.utc)) == imlec
