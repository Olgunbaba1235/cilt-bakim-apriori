"""Kalıcılık: ürün/teklif ayrı tablolar, değişimde fiyat geçmişi, tekrar kayıt önleme, eşleştirme kararlılığı, karşılaştırma, kaynak durdurma."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from sqlalchemy import func, select

from dermaai.db.models import PazarFiyatGecmisi, PazarKategorisi, PazarTeklifi, PazarUrunu
from dermaai.scraping import ADAPTORLER
from dermaai.scraping.model import UrunGozlemi
from dermaai.scraping.motor import KaynakDurumu
from dermaai.services import pazar_teklif as pt

F = Path(__file__).parent / "fixtures" / "scraping"
GT = "3337875764315"


def g(platform, pid, fiyat, gun=0, ad="La Roche-Posay Anthelios UVMune SPF50 Güneş Kremi 50 ml", barkod=None, stok="stokta", miktar="50 ml", **kw):
    z = (dt.datetime(2026, 12, 1, 10, tzinfo=dt.timezone.utc) + dt.timedelta(days=gun)).isoformat()
    return UrunGozlemi(platform, pid, f"https://x.test/{platform}/{pid}", z, ad=ad, marka="La Roche-Posay", fiyat=fiyat, barkod=barkod, stok_durumu=stok,
                       puan=4.5, degerlendirme_sayisi=10, kalite=80.0, miktar_metni=miktar, **kw)


def test_urun_ve_teklif_ayri_tablolar_ve_fiyat_gecmisi_yalniz_degisimde(db_ortami):
    from dermaai.db.session import oturum
    with oturum() as s:
        assert pt.kaydet(s, [g("trendyol", "1", 649.9)])["yeni_fiyat_satiri"] == 1
        r = pt.kaydet(s, [g("trendyol", "1", 649.9, gun=1)])                      # aynı değerler: satır eklenmez
        assert r == {"yeni_teklif": 0, "guncellenen": 1, "yeni_fiyat_satiri": 0, "degismeyen": 1}
        assert pt.kaydet(s, [g("trendyol", "1", 599.9, gun=2)])["yeni_fiyat_satiri"] == 1
        t = s.scalar(select(PazarTeklifi))
        assert s.scalar(select(func.count()).select_from(PazarTeklifi)) == 1 and s.scalar(select(func.count()).select_from(PazarUrunu)) == 0
        assert [x["fiyat"] for x in pt.fiyat_gecmisi(s, t.id)] == [649.9, 599.9]
        assert t.son_gorulme.day == 3 and t.ilk_gorulme.day == 1


def test_eksik_veri_mevcut_bilgiyi_silmez(db_ortami):
    from dermaai.db.session import oturum
    with oturum() as s:
        pt.kaydet(s, [g("amazon_tr", "A", 700.0, barkod=GT, inci="Aqua, Glycerin, Dimethicone, Tocopherol")])
        x = g("amazon_tr", "A", 700.0, gun=1)
        x.marka = None
        pt.kaydet(s, [x])
        t = s.scalar(select(PazarTeklifi))
        assert t.barkod == GT and t.marka == "La Roche-Posay" and t.inci.startswith("Aqua")


def _uc_platform(s):
    pt.kaydet(s, [g("trendyol", "T1", 649.9, barkod=GT), g("amazon_tr", "A1", 689.0, barkod=GT), g("hepsiburada", "H1", 709.0),
                  g("trendyol", "T2", 999.0, ad="La Roche-Posay Anthelios UVMune SPF50 Güneş Kremi 100 ml", miktar="100 ml")])


def test_eslestirme_kararli_ve_karsilastirma_en_ucuzu_bulur(db_ortami):
    from dermaai.db.session import oturum
    with oturum() as s:
        _uc_platform(s)
        r = pt.eslestir(s)
        assert r["kume"] == 1 and r["yeni_urun"] == 1
        ilk = s.scalar(select(PazarUrunu.id))
        assert pt.eslestir(s)["yeni_urun"] == 0 and s.scalar(select(PazarUrunu.id)) == ilk            # tekrar çalıştırma yeni ürün yaratmaz
        k = pt.platform_karsilastirma(s)
        assert k["urun_sayisi"] == 1
        satir = k["satirlar"][0]
        assert [t["platform"] for t in satir["teklifler"]] == ["trendyol", "amazon_tr", "hepsiburada"] and satir["en_ucuz"] == "trendyol"
        assert satir["fark_tl"] == 59.1 and satir["fark_yuzde"] == 9.1
        assert "T2" not in str(satir) and "satış" in k["not"].lower()                                  # 100 ml ürün karışmadı
        assert pt.platform_karsilastirma(s, ["trendyol"])["urun_sayisi"] == 0                         # tek platformla karşılaştırma olmaz


def test_olasi_eslesme_varsayilan_gizli_onay_sonrasi_gorunur_ret_kalici(db_ortami):
    from dermaai.db.session import oturum
    with oturum() as s:
        a, b = g("trendyol", "T", 100.0, ad="Nemlendirici Serum Hyaluron"), g("amazon_tr", "A", 110.0, ad="Nemlendirici Serum Hyaluron")
        a.miktar_metni = b.miktar_metni = None                                                       # ölçü yok → olası (otomatik değil)
        pt.kaydet(s, [a, b])
        pt.eslestir(s)
        ta = s.scalar(select(PazarTeklifi).where(PazarTeklifi.platform == "trendyol"))
        assert ta.eslesme_durumu == "onay_bekler" and pt.platform_karsilastirma(s)["urun_sayisi"] == 0
        assert pt.platform_karsilastirma(s, olasi_dahil=True)["satirlar"][0]["olasi_eslesme_iceriyor"] is True
        pt.karar_ver(s, ta.id, True)
        tb = s.scalar(select(PazarTeklifi).where(PazarTeklifi.platform == "amazon_tr"))
        pt.karar_ver(s, tb.id, True)
        pt.eslestir(s)
        assert pt.platform_karsilastirma(s)["urun_sayisi"] == 1                                       # onaylı kararlar yeniden eşleştirmede korunur
        pt.karar_ver(s, tb.id, False)
        pt.eslestir(s)
        assert s.get(PazarTeklifi, tb.id).urun_id is None and s.get(PazarTeklifi, tb.id).eslesme_durumu == "reddedildi"


def test_stokta_olmayan_ve_fiyatsiz_teklif_karsilastirmaya_girmez(db_ortami):
    from dermaai.db.session import oturum
    with oturum() as s:
        pt.kaydet(s, [g("trendyol", "T1", 649.9, barkod=GT), g("amazon_tr", "A1", 500.0, barkod=GT, stok="tukendi")])
        pt.eslestir(s)
        assert pt.platform_karsilastirma(s)["urun_sayisi"] == 0


def test_kaynak_durdurma_kalici_ve_yalniz_elle_acilir_ozet_izin_gosterir(db_ortami):
    from dermaai.db.session import oturum
    with oturum() as s:
        d = pt.kaynak_durumu_yukle(s, "hepsiburada")
        d.durdur("bot doğrulama sayfası")
        pt.kaynak_durumu_kaydet(s, d)
    with oturum() as s:
        assert pt.kaynak_durumu_yukle(s, "hepsiburada").durduruldu
        ozet = {o["kod"]: o for o in pt.platform_ozeti(s, env={})}
        assert ozet["hepsiburada"]["durduruldu"] and ozet["hepsiburada"]["durdurma_nedeni"] == "bot doğrulama sayfası"
        assert not any(o["canli_izinli"] for o in ozet.values()) and ozet["trendyol"]["teklif_sayisi"] == 0 and ozet["trendyol"]["son_basarili_guncelleme"] is None
        pt.kaynagi_yeniden_ac(s, "hepsiburada")
        assert not pt.kaynak_durumu_yukle(s, "hepsiburada").durduruldu


def test_kayitli_html_den_uctan_uca_kayit(db_ortami):
    from dermaai.db.session import oturum
    z = "2026-12-11T10:00:00+00:00"
    ty = ADAPTORLER["trendyol"].urun_ayikla((F / "trendyol_urun.html").read_text(encoding="utf-8"), "https://www.trendyol.com/x-p-111222333", z)
    az = ADAPTORLER["amazon_tr"].urun_ayikla((F / "amazon_tr_urun.html").read_text(encoding="utf-8"), "https://www.amazon.com.tr/x/dp/B0AAAAAAA1", z)
    hb = ADAPTORLER["hepsiburada"].urun_ayikla((F / "hepsiburada_urun.html").read_text(encoding="utf-8"), "https://www.hepsiburada.com/x-p-HBCV00001ABCD", z)
    with oturum() as s:
        pt.kaydet(s, [ty, az, hb])
        assert pt.eslestir(s)["kume"] == 1
        satir = pt.platform_karsilastirma(s)["satirlar"][0]
        assert [t["fiyat"] for t in satir["teklifler"]] == [649.9, 689.0, 709.0] and satir["en_ucuz"] == "trendyol"
        assert {t["eslesme"]["durum"] for t in satir["teklifler"]} <= {"otomatik"}
        assert pt.katalog(s, "amazon_tr")["toplam"] == 1 and pt.katalog(s, arama="anthelios")["toplam"] == 3


def test_kategori_eklenebilir_tekrar_eklemek_cogaltmaz(db_ortami):
    from dermaai.db.session import oturum
    with oturum() as s:
        pt.kategori_ekle(s, "trendyol", "/gunes-urunu-x-c143835", "Güneş Ürünü", "güneş")
        pt.kategori_ekle(s, "trendyol", "/gunes-urunu-x-c143835", "Güneş Ürünleri", "güneş")
        assert s.scalar(select(func.count()).select_from(PazarKategorisi)) == 1
        try:
            pt.kategori_ekle(s, "bilinmeyen", "/x", "x")
        except ValueError:
            pass
        else:
            raise AssertionError("bilinmeyen platform kabul edildi")


def test_platform_api_uclari_yetki_filtre_ve_dogrulama(db_ortami):
    from fastapi.testclient import TestClient
    from dermaai.api.main import app
    from dermaai.db.session import oturum
    z = "2026-12-11T10:00:00+00:00"
    with oturum() as s:
        pt.kaydet(s, [ADAPTORLER["trendyol"].urun_ayikla((F / "trendyol_urun.html").read_text(encoding="utf-8"), "https://www.trendyol.com/x-p-111222333", z),
                      ADAPTORLER["amazon_tr"].urun_ayikla((F / "amazon_tr_urun.html").read_text(encoding="utf-8"), "https://www.amazon.com.tr/x/dp/B0AAAAAAA1", z)])
        pt.eslestir(s)
    c = TestClient(app)
    assert c.get("/pazar/platformlar").status_code in (401, 403)                      # kimlik doğrulamasız erişilemez
    assert c.post("/auth/kayit", json={"organizasyon": "Platform Org", "eposta": "pl@ornek.com", "sifre": "Guv3nli!Sifre"}).status_code == 201
    h = {"Authorization": "Bearer " + c.post("/auth/giris", json={"eposta": "pl@ornek.com", "sifre": "Guv3nli!Sifre"}).json()["access_token"]}
    p = {x["kod"]: x for x in c.get("/pazar/platformlar", headers=h).json()["platformlar"]}
    assert p["trendyol"]["teklif_sayisi"] == 1 and p["hepsiburada"]["teklif_sayisi"] == 0 and not p["trendyol"]["canli_izinli"]
    k = c.get("/pazar/platform-karsilastirma?platform=hepsi", headers=h).json()
    assert k["urun_sayisi"] == 1 and k["satirlar"][0]["en_ucuz"] == "trendyol"
    assert c.get("/pazar/platform-karsilastirma?platform=trendyol", headers=h).json()["urun_sayisi"] == 0
    assert c.get("/pazar/platform-karsilastirma?platform=bilinmeyen", headers=h).status_code == 422
    t = c.get("/pazar/teklifler?platform=amazon_tr", headers=h).json()
    assert t["toplam"] == 1 and c.get(f"/pazar/teklifler/{t['satirlar'][0]['teklif_id']}/fiyat-gecmisi", headers=h).json()["gecmis"][0]["fiyat"] == 689.0
