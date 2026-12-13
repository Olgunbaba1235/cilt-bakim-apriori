"""Pazar gözlemlerinin radar/fiyat önerisine bağlanması: hak kapısı, onaylı eşleşme, tazelik, güvenilirlik, tenant izolasyonu."""
from __future__ import annotations

import datetime as dt

import pandas as pd
import pytest

from dermaai.analytics import sku_actions as sa
from dermaai.db.models import PazarApiGozlemi, SaticiUrunAnlik, Tarama
from dermaai.services import accounts, market_context as mc, sales_actions
from .conftest import plana_gecir

NOW = dt.datetime.now(dt.timezone.utc)


def _kur(s, eposta="a@firma.com"):
    k = accounts.kayit(s, "Firma", eposta, "cok-guclu-parola-1")
    plana_gecir(s, k)
    t = Tarama(kaynak="trendyol_seller_api", baslangic=NOW, durum="success", robots_uyumlu=True)
    s.add(t)
    s.flush()
    s.add(SaticiUrunAnlik(organizasyon_id=k.organizasyon_id, tarama_id=t.id, zaman=NOW, barkod="8691234567890", urun_adi="Derma Nemlendirici Krem 50 ml",
                          marka="Derma", satis_fiyati=100))
    s.add(SaticiUrunAnlik(organizasyon_id=k.organizasyon_id, tarama_id=t.id, zaman=NOW, barkod="222", urun_adi="Derma Güneş Koruyucu 100 ml",
                          marka="Derma", satis_fiyati=200))
    return k


def _gozlem(s, anahtar, fiyat, gun_once=0, ad="Derma Nemlendirici Krem 50ml", marka="Derma", kalite="ok", kampanya=None):
    s.add(PazarApiGozlemi(kaynak="roketfy", urun_anahtari=anahtar, zaman=NOW - dt.timedelta(days=gun_once), fiyat=fiyat, ad=ad, marka=marka,
                          istek_kimligi="roketfy-x", kalite=kalite, kampanyalar=kampanya or []))


def test_hak_kapisi_varsayilan_kapali(db_ortami, monkeypatch):
    monkeypatch.delenv("DERMAAI_MARKET_API_CUSTOMER_SOURCES", raising=False)
    with db_ortami.oturum() as s:
        k = _kur(s)
        _gozlem(s, "gtin:8691234567890", 150)
        assert mc.musteriye_sunulabilir() == []
        assert mc.piyasa_baglami(s, k.organizasyon_id)[0] == {} and mc.radar_gecmisi(s, "roketfy").empty
        assert mc.eslesmeleri_guncelle(s, k.organizasyon_id, "roketfy")["yeni"] == 0


def test_eslesme_onay_tazelik_supheli_ve_tenant(db_ortami, monkeypatch):
    monkeypatch.setenv("DERMAAI_MARKET_API_CUSTOMER_SOURCES", "roketfy")
    monkeypatch.setenv("ROKETFY_RIGHTS_VERIFIED", "true")
    with db_ortami.oturum() as s:
        k = _kur(s)
        k2 = _kur(s, "b@baska.com")
        _gozlem(s, "gtin:8691234567890", 150)                       # barkod eşit → kesin, otomatik onaylı
        _gozlem(s, "ad:guneskoruyucu", 260, ad="Derma Güneş Koruyucu 100ml")   # ad benzerliği → olası, onay bekler
        r = mc.eslesmeleri_guncelle(s, k.organizasyon_id, "roketfy", 0.5)
        assert r["yeni"] == 2 and r["onay_bekleyen"] == 1
        piyasa, uyari = mc.piyasa_baglami(s, k.organizasyon_id)
        assert set(piyasa) == {"8691234567890"} and piyasa["8691234567890"]["medyan"] == 150 and uyari["onay_bekleyen"] == 1
        # onaylanınca ikinci ürün de kullanılır
        olasi = [e for e in mc.eslesmeler(s, k.organizasyon_id) if not e["onayli"]][0]
        assert mc.eslesme_onayla(s, k.organizasyon_id, olasi["id"], True)
        assert set(mc.piyasa_baglami(s, k.organizasyon_id)[0]) == {"8691234567890", "222"}
        # başka kuruluş eşleşmeyi onaylayamaz / göremez
        assert not mc.eslesme_onayla(s, k2.organizasyon_id, olasi["id"], True) and mc.eslesmeler(s, k2.organizasyon_id) == []
        assert mc.piyasa_baglami(s, k2.organizasyon_id)[0] == {}
        # eski gözlem kullanılmaz, uyarı verir
        s.query(PazarApiGozlemi).filter_by(urun_anahtari="gtin:8691234567890").update({"zaman": NOW - dt.timedelta(days=20)})
        piyasa, uyari = mc.piyasa_baglami(s, k.organizasyon_id)
        assert "8691234567890" not in piyasa and uyari["eski_gozlem"] == 1
        # şüpheli işaretli gözlem kullanılmaz
        s.query(PazarApiGozlemi).filter_by(urun_anahtari="ad:guneskoruyucu").update({"kalite": "supheli"})
        assert mc.piyasa_baglami(s, k.organizasyon_id)[1]["supheli_gozlem"] == 1


def test_radar_kaynaklari_ayri_ve_etiketli(db_ortami, monkeypatch):
    monkeypatch.setenv("DERMAAI_MARKET_API_CUSTOMER_SOURCES", "roketfy")
    monkeypatch.setenv("ROKETFY_RIGHTS_VERIFIED", "true")
    with db_ortami.oturum() as s:
        _gozlem(s, "gtin:1", 100, gun_once=3)
        _gozlem(s, "gtin:1", 70, gun_once=1)
        s.flush()
        r = mc.radar_birlesik(s, pd.DataFrame(), [], 10)
        assert r["yeterli"] and r["bildirimler"][0]["kaynak"] == "roketfy" and "üçüncü taraf" in r["bildirimler"][0]["kaynak_etiketi"]
        assert {d["kaynak"] for d in r["kaynaklar"]} == {"katalog", "roketfy"} and not r["eski_veri"]
        assert [d for d in r["kaynaklar"] if d["kaynak"] == "katalog"][0]["yeterli"] is False


def _satirlar(adet, fiyat):
    bitis = pd.Timestamp("2026-12-01", tz="UTC")
    return pd.DataFrame([{"siparis_no": str(i), "barkod": "A", "urun_adi": "Krem", "durum": "delivered", "adet": 1, "satir_tutari": fiyat, "indirim": 0.0,
                          "siparis_tarihi": bitis - pd.Timedelta(days=2, hours=1)} for i in range(adet)]), bitis


def test_piyasa_fiyat_firsati_ve_belirsiz_veride_etki_gosterilmez():
    s, bitis = _satirlar(20, 100)
    m = pd.DataFrame([{"barkod": "A", "maliyet": 60, "komisyon": 0.1, "kargo": 0, "kdv": 0.2}])
    piyasa = {"A": {"medyan": 130.0, "gozlem": 2, "kaynaklar": ["roketfy"], "en_eski_gun": 2, "guven": 1.0, "tur": "kesin", "guvenilir": True}}
    r = sa.hesapla(s, m, bitis, 28, {"komisyon": 0.1, "kargo": 0, "kdv": 0.2, "reklam": 0}, piyasa=piyasa)
    a = [x for x in r["aksiyonlar"] if x["tur"] == "fiyat_firsati"][0]
    assert a["kanit_turu"] == "piyasa_gozlemi" and a["haftalik_etki_tl"] > 0 and "talep kaybı" in a["detay"] and "Eşleşme güveni %100" in a["belirsizlik"]
    guvensiz = {"A": {**piyasa["A"], "guven": 0.6, "guvenilir": False}}
    r2 = sa.hesapla(s, m, bitis, 28, {"komisyon": 0.1, "kargo": 0, "kdv": 0.2, "reklam": 0}, piyasa=guvensiz)
    assert [x for x in r2["aksiyonlar"] if x["tur"] == "fiyat_firsati"][0]["haftalik_etki_tl"] == 0.0     # güven düşükse TL etkisi gösterilmez
    pahali, pahali_bitis = _satirlar(20, 160)
    r3 = sa.hesapla(pahali, m, pahali_bitis, 28, {"komisyon": 0.1, "kargo": 0, "kdv": 0.2, "reklam": 0}, piyasa={"A": {**piyasa["A"], "medyan": 120.0}})
    assert "fiyat_riski" in {x["tur"] for x in r3["aksiyonlar"]}
    r4 = sa.hesapla(s, m, bitis, 28, {"komisyon": 0.1, "kargo": 0, "kdv": 0.2, "reklam": 0}, piyasa_uyari={"onay_bekleyen": 3, "eski_gozlem": 0, "supheli_gozlem": 0})
    assert "eslesme_onayla" in {x["tur"] for x in r4["aksiyonlar"]} and r4["piyasa_uyarilari"]["onay_bekleyen"] == 3
    assert sa.hesapla(s, m, bitis, 28)["piyasa_uyarilari"] is None


def test_harcama_servisi_tenant_ve_dogrulama(db_ortami):
    with db_ortami.oturum() as s:
        k = _kur(s)
        k2 = _kur(s, "b@baska.com")
        row = {"barkod": "A", "tur": "reklam", "bas": dt.date(2026, 11, 1), "bit": dt.date(2026, 11, 30), "harcama": 500.0}
        assert sales_actions.harcamalari_kaydet(s, k.organizasyon_id, [row, row])["tekrar_eden"] == 1
        assert sales_actions.harcamalari_kaydet(s, k.organizasyon_id, [{**row, "harcama": 600.0}])["guncellenen"] == 1
        assert list(sales_actions.harcamalari_getir(s, k.organizasyon_id)["harcama"]) == [600.0]
        assert sales_actions.harcamalari_getir(s, k2.organizasyon_id).empty
        with pytest.raises(ValueError):
            sales_actions.harcamalari_kaydet(s, k.organizasyon_id, [{**row, "bit": dt.date(2026, 10, 1)}])
