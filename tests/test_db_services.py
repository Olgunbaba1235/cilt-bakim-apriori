"""Veritabanı + servis katmanı (SQLAlchemy gerekir; yoksa atlanır)."""
from __future__ import annotations

import datetime as dt

import pytest

pytest.importorskip("sqlalchemy")

from dermaai.categories import KATEGORILER  # noqa: E402
from dermaai.collectors import trendyol_public as tp  # noqa: E402
from dermaai.config import Ayarlar  # noqa: E402
from dermaai.services import accounts, analysis, collection, commercial, dataset, ingestion, plans  # noqa: E402

from .conftest import ESKI, props_html  # noqa: E402
from .test_collectors import SahteOturum, Yanit  # noqa: E402


def _sonuc(durum, basarili, planlanan, zaman, robots=True):
    return tp.TaramaSonucu(kaynak="trendyol_public", baslangic=zaman, bitis=zaman, durum=durum, robots_uyumlu=robots,
                           planlanan_sayfa=planlanan, basarili_sayfa=basarili)


def _kayitlar(ham, zaman, fiyat_carpani=1.0, n=None):
    sonuc = []
    for k in ham[:n]:
        k = {**k, "zaman": zaman, "siralama": "varsayilan", "urun": {**k["urun"], "price": dict(k["urun"].get("price") or {})}}
        for alan in ("current", "discountedPrice", "originalPrice"):
            if k["urun"]["price"].get(alan) is not None:
                k["urun"]["price"][alan] = round(k["urun"]["price"][alan] * fiyat_carpani, 2)
        sonuc.append(k)
    return sonuc


def test_eski_veri_aktarimi_etiketli_ve_aktif(db_ortami):
    with db_ortami.oturum() as s:
        t = ingestion.eski_veriyi_aktar(s, ESKI)
        assert t.terfi and not t.robots_uyumlu and t.kaynak == "legacy_browser_import" and t.tekil_urun == 864
        assert "robots.txt" in t.notlar
    with db_ortami.oturum() as s:
        df = dataset.aktif_veri(s)
        assert len(df) == 864
        assert df["siparis_rozeti_min"].isna().sum() > 0 and not (df["siparis_rozeti_min"] == 0).any()


def test_basarisiz_ve_kismi_tarama_aktif_veriyi_ezmez(db_ortami, ham_kayitlar):
    with db_ortami.oturum() as s:
        ingestion.eski_veriyi_aktar(s, ESKI)
        aktif = dataset.aktif_tarama(s).id
        t1 = ingestion.taramayi_kaydet(s, _sonuc("failed", 0, 24, "2026-12-05T06:00:00+00:00"), [])
        t2 = ingestion.taramayi_kaydet(s, _sonuc("partial", 5, 24, "2026-12-05T07:00:00+00:00"),
                                       _kayitlar(ham_kayitlar, "2026-12-05T07:00:00+00:00", n=150))
        assert not t1.terfi and not t2.terfi
        assert any("Kapsama" in g for g in t2.terfi_gerekceleri)
        assert dataset.aktif_tarama(s).id == aktif


def test_uyumlu_tarama_eski_veriyi_devralir_ve_alarm_tetikler(db_ortami, ham_kayitlar):
    with db_ortami.oturum() as s:
        ingestion.eski_veriyi_aktar(s, ESKI)
        k = accounts.kayit(s, "Test A.Ş.", "sahip@ornek.com", "cok-guclu-parola-1", plan_kodu="profesyonel")
        urun_id = ham_kayitlar[0]["urun"]["id"]
        commercial.alarm_ekle(s, k.organizasyon_id, urun_id, "yuzde_dusus", 5)
        t = ingestion.taramayi_kaydet(s, _sonuc("success", 24, 24, "2026-12-06T06:00:00+00:00"),
                                      _kayitlar(ham_kayitlar, "2026-12-06T06:00:00+00:00", fiyat_carpani=0.9))
        assert t.terfi and dataset.aktif_tarama(s).id == t.id
        assert commercial.alarmlari_degerlendir(s, t) == 1
        assert commercial.alarmlari_degerlendir(s, t) == 0  # aynı tarama için tekrar olay yazılmaz
        olay = commercial.alarm_olaylari(s, k.organizasyon_id).iloc[0]
        assert olay["yeni_fiyat"] == pytest.approx(olay["onceki_fiyat"] * 0.9, rel=0.01)
        d = analysis.fiyat_takibi(s)
        assert d["tarama_sayisi"] == 2 and (d["degisim"]["fiyat_degisim_yuzde"].round(0) == -10).mean() > 0.9
        # Robots uyumlu aktif varken eski aktarım tekrar terfi etmez
        t_eski = ingestion.eski_veriyi_aktar(s, ESKI)
        assert not t_eski.terfi


def test_urunler_id_ile_tekil(db_ortami, ham_kayitlar):
    from sqlalchemy import func, select
    from dermaai.db.models import Urun, UrunAnlik
    with db_ortami.oturum() as s:
        ingestion.eski_veriyi_aktar(s, ESKI)
        ingestion.taramayi_kaydet(s, _sonuc("success", 24, 24, "2026-12-06T06:00:00+00:00"),
                                  _kayitlar(ham_kayitlar, "2026-12-06T06:00:00+00:00") * 2)
        assert s.scalar(select(func.count()).select_from(Urun)) == 864
        assert s.scalar(select(func.count()).select_from(UrunAnlik)) == 864 * 2


def test_kamu_toplama_varsayilan_kapali(db_ortami):
    with db_ortami.oturum() as s, pytest.raises(collection.ToplamaDevreDisi):
        collection.kamu_taramasi(s, Ayarlar(kamu_toplama_acik=False))


def test_kamu_taramasi_uctan_uca(db_ortami, robots_metni, ham_kayitlar, tmp_path):
    urunler = [k["urun"] for k in ham_kayitlar[:36]]
    o = SahteOturum(robots_metni, lambda url: Yanit(200, props_html(urunler)))
    o.__enter__ = lambda: o
    cfg = Ayarlar(kamu_toplama_acik=True, istek_bekleme_min=0, istek_bekleme_max=0, ham_klasor=tmp_path, min_urun=10)

    class Oturum(SahteOturum):
        def __enter__(self): return self
        def __exit__(self, *a): return False
    o2 = Oturum(robots_metni, lambda url: Yanit(200, props_html(urunler)))
    with db_ortami.oturum() as s:
        t = collection.kamu_taramasi(s, cfg, sayfa=1, kategoriler=KATEGORILER[:2], gunluk=lambda m: None, oturum=o2)
        assert t.durum == "success" and t.robots_uyumlu and t.terfi and t.ham_sha256
        assert all("sst" not in u for u in o2.istenenler)


def test_kullanici_ve_plan_limitleri(db_ortami):
    with db_ortami.oturum() as s:
        sahip = accounts.kayit(s, "Firma", "a@ornek.com", "cok-guclu-parola-1")
        with pytest.raises(plans.PlanLimitiAsildi):
            accounts.kullanici_ekle(s, sahip, "b@ornek.com", "cok-guclu-parola-2")  # başlangıç: 1 kullanıcı
        accounts.plan_degistir(s, sahip, "profesyonel")
        analist = accounts.kullanici_ekle(s, sahip, "b@ornek.com", "cok-guclu-parola-2")
        with pytest.raises(accounts.YetkiHatasi):
            accounts.kullanici_ekle(s, analist, "c@ornek.com", "cok-guclu-parola-3")
        with pytest.raises(accounts.YetkiHatasi):
            accounts.giris(s, "a@ornek.com", "yanlis-parola-00")
        with pytest.raises(ValueError):
            accounts.kayit(s, "Firma2", "a@ornek.com", "cok-guclu-parola-1")


def test_takip_listesi_limiti(db_ortami):
    with db_ortami.oturum() as s:
        k = accounts.kayit(s, "Firma", "a@ornek.com", "cok-guclu-parola-1")
        for i in range(25):
            commercial.takip_ekle(s, k.organizasyon_id, "marka", f"Marka {i}")
        commercial.takip_ekle(s, k.organizasyon_id, "marka", "Marka 0")  # tekrar: yeni kayıt değil
        with pytest.raises(plans.PlanLimitiAsildi):
            commercial.takip_ekle(s, k.organizasyon_id, "marka", "Marka 99")


def test_baslangic_plani_bolge_sinirlamasi(db_ortami):
    with db_ortami.oturum() as s:
        ingestion.eski_veriyi_aktar(s, ESKI)
        k = accounts.kayit(s, "Firma", "a@ornek.com", "cok-guclu-parola-1")
        df = analysis.veri(s, analysis.Filtre(), k.organizasyon_id)
        assert df["bolge"].nunique() == plans.BASLANGIC_BOLGE_LIMITI


def test_satici_senkron_ve_gercek_satis(db_ortami):
    class SahteIstemci:
        def siparis_satirlari(self, bas, bit):
            yield {"siparis_no": "1", "paket_id": 10, "siparis_tarihi": dt.datetime.now(dt.timezone.utc), "durum": "Delivered",
                   "urun_icerik_id": 5, "barkod": "A", "urun_adi": "Krem", "adet": 2, "birim_fiyat": 100.0, "satir_tutari": 200.0}
            yield {"siparis_no": "1", "paket_id": 10, "siparis_tarihi": None, "durum": "Delivered", "urun_icerik_id": 6,
                   "barkod": "B", "urun_adi": "Serum", "adet": 1, "birim_fiyat": 300.0, "satir_tutari": 300.0}
            yield {"siparis_no": "2", "paket_id": 11, "siparis_tarihi": None, "durum": "Cancelled", "urun_icerik_id": 5,
                   "barkod": "A", "urun_adi": "Krem", "adet": 9, "birim_fiyat": 100.0, "satir_tutari": 900.0}
    with db_ortami.oturum() as s:
        k = accounts.kayit(s, "Satıcı", "s@ornek.com", "cok-guclu-parola-1", plan_kodu="profesyonel")
        collection.satici_baglantisi_kaydet(s, k.organizasyon_id, "123", "anahtar", "sir")
        t = collection.satici_senkron(s, k.organizasyon_id, istemci=SahteIstemci())
        assert t.durum == "success" and t.kayit_sayisi == 3 and not t.terfi
        oz = analysis.satici_ozeti(s, k.organizasyon_id).set_index("urun_adi")
        assert oz.loc["Krem", "adet"] == 2 and oz.loc["Krem", "ciro"] == 200  # iptal hariç
        from dermaai.db.models import SaticiBaglantisi
        b = s.query(SaticiBaglantisi).one()
        assert "anahtar" not in b.api_anahtari_sifreli
