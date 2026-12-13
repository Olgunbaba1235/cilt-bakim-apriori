"""Kalıcı pazar API gözlemleri, kredi defteri, yeniden deneme ve eşleştirme (ağ çağrısı yok)."""
from __future__ import annotations

import datetime as dt

import pytest
from sqlalchemy import select

from dermaai.db.models import PazarApiGozlemi, PazarApiHedefi, PazarApiKrediDefteri
from dermaai.providers import market_data as md, matching
from dermaai.services import market_store as ms

T0 = dt.datetime(2026, 12, 10, 9, 0, tzinfo=dt.timezone.utc)


class Sahte(md.RoketfySaglayici):
    esleme_dogrulandi = ticari_haklar_dogrulandi = True      # yalnız test


def _sag(fiyatlar):
    cagri = []

    def tasima(yontem, url, basliklar, p):
        cagri.append(p["url"])
        f = fiyatlar[p["url"]]
        return (500, {}) if f == "hata" else (200, {"price": f, "name": "Serum", "brand": "A"})
    return Sahte("ANAHTAR", md.KrediBudcesi(1, 1), True, tasima), cagri


def test_kalici_senkron_defter_artimli_ve_degismeyen(db_ortami):
    fiyat = {"u1": 100.0, "u2": 50.0}
    with db_ortami.oturum() as s:
        for i in (1, 2):
            ms.hedef_ekle(s, "roketfy", f"ty:{i}", f"u{i}")
        sag, cagri = _sag(fiyat)
        r = ms.senkronize_et(s, sag, 10, 100, T0)
        assert r.cekilen == 2 and len(r.yazilan) == 2 and r.kullanilan_kredi == 2
        assert s.scalar(select(PazarApiKrediDefteri.id).where(PazarApiKrediDefteri.durum == "beklemede")) is None   # hepsi sonuçlandı
        assert {k.durum for k in s.scalars(select(PazarApiKrediDefteri))} == {"ok"}
        # 12 saat sonra yeniden çek: fiyat aynı → vadesi gelse de yeni gözlem YAZILMAZ, sayaç artar
        sag2, cagri2 = _sag(fiyat)
        r2 = ms.senkronize_et(s, sag2, 10, 100, T0 + dt.timedelta(hours=30))
        assert r2.cekilen == 2 and r2.yazilan == []
        assert s.scalar(select(PazarApiHedefi).where(PazarApiHedefi.urun_anahtari == "ty:1")).ardisik_degismeyen == 1
        # fiyat değişince yazılır ve dinamik sıklık sayacı artar
        fiyat["u1"] = 80.0
        sag3, _ = _sag(fiyat)
        r3 = ms.senkronize_et(s, sag3, 10, 100, T0 + dt.timedelta(days=3))
        assert [g.fiyat for g in r3.yazilan] == [80.0]
        h = s.scalar(select(PazarApiHedefi).where(PazarApiHedefi.urun_anahtari == "ty:1"))
        assert h.degisim_sayisi_30g == 1 and h.ardisik_degismeyen == 0
        assert s.scalar(select(PazarApiGozlemi.istek_kimligi).limit(1)).startswith("roketfy-")
        k = ms.kalite_olcumu(s, "roketfy", T0 + dt.timedelta(days=3))
        assert k["gozlem"] == 3 and k["bu_ay_kredi"] == 6 and k["tamlik_yuzde"]["marka"] == 100.0 and k["tamlik_yuzde"]["puan"] == 0.0


def test_butce_kalicidir_yeniden_baslatmada_sifirlanmaz(db_ortami):
    with db_ortami.oturum() as s:
        ms.hedef_ekle(s, "roketfy", "ty:1", "u1")
        sag, cagri = _sag({"u1": 10.0})
        ms.senkronize_et(s, sag, 1, 1, T0)
        assert len(cagri) == 1
    with db_ortami.oturum() as s:                              # yeni oturum = süreç yeniden başlatma
        sag, cagri = _sag({"u1": 11.0})
        r = ms.senkronize_et(s, sag, 1, 1, T0 + dt.timedelta(hours=30))   # yeni gün ama aylık 1 kredi bitti
        assert cagri == [] and r.istenen == 0


def test_hata_geri_cekilme_ve_pasiflestirme(db_ortami):
    with db_ortami.oturum() as s:
        ms.hedef_ekle(s, "roketfy", "ty:1", "u1")
        t = T0
        for n in range(1, 6):
            sag, cagri = _sag({"u1": "hata"})
            r = ms.senkronize_et(s, sag, 10, 100, t)
            h = s.scalar(select(PazarApiHedefi))
            assert r.hatalar == [("ty:1", "RuntimeError")] and h.hata_sayisi == n
            t += dt.timedelta(days=2)
        assert h.aktif is False                                 # 5 hatadan sonra pasif
        assert {k.durum for k in s.scalars(select(PazarApiKrediDefteri))} == {"hata"}       # hatalı istek de kredi harcar
        # geri çekilme: 1. hatadan hemen sonra tekrar denenmez
        ms.hedef_ekle(s, "roketfy", "ty:2", "u2")
        sag, _ = _sag({"u2": "hata"})
        ms.senkronize_et(s, sag, 10, 100, t)
        sag, cagri = _sag({"u2": 5.0})
        assert ms.senkronize_et(s, sag, 10, 100, t + dt.timedelta(minutes=10)).istenen == 0 and cagri == []


def test_hazir_olmayan_saglayici_hicbir_sey_yazmaz(db_ortami):
    with db_ortami.oturum() as s:
        ms.hedef_ekle(s, "roketfy", "ty:1", "u1")
        gercek = md.RoketfySaglayici("x", md.KrediBudcesi(1, 1), True, lambda *a: (200, {}))   # şema/hak doğrulanmadı
        with pytest.raises(md.SaglayiciHazirDegil):
            ms.senkronize_et(s, gercek, 10, 100, T0)
        assert s.scalar(select(PazarApiKrediDefteri.id)) is None and s.scalar(select(PazarApiGozlemi.id)) is None
        assert ms.kalite_olcumu(s, "roketfy")["yeterli"] is False


def test_sku_ve_kategori_eslestirme():
    satici = [{"barkod": "8691234567890", "urun_adi": "Nemlendirici Krem 50 ml", "marka": "Derma"},
              {"barkod": "111", "urun_adi": "Güneş Koruyucu SPF50 100 ml", "marka": "Derma"}]
    g = {"gtin:8691234567890": {"ad": "x", "marka": "y"}, "ad:abc": {"ad": "Derma Nemlendirici Krem 50ml", "marka": "Derma"},
         "ad:zzz": {"ad": "Başka bir şey", "marka": "Derma"}, "ad:marka": {"ad": "Güneş Koruyucu SPF50 100 ml", "marka": "Diğer"}}
    m = {x["urun_anahtari"]: x for x in matching.sku_eslestir(g, satici, 0.5)}
    assert m["gtin:8691234567890"]["tur"] == "kesin" and m["gtin:8691234567890"]["guven"] == 1.0
    assert "ad:zzz" not in m and "ad:marka" not in m               # eşik altı / farklı marka eşleşmez
    assert m["ad:abc"]["barkod"] == "8691234567890" and m["ad:abc"]["tur"] == "olasi"
    bilinen = ["Serum", "Nemlendirici", "Güneş Koruyucu"]
    assert matching.kategori_esle("Kozmetik > Cilt Bakımı > Serum", bilinen)["kategori"] == "Serum"
    assert matching.kategori_esle("Elektronik > Kulaklık", bilinen)["kategori"] is None
    assert matching.kategori_esle(None, bilinen)["kategori"] is None


def test_eslesme_miktar_ve_kategori_kurallari():
    ml = matching.miktar
    assert ml("Krem 50ml") == ("hacim", 50) and ml("Şampuan 1 lt") == ("hacim", 1000) and ml("Serum 2x50 ml") == ("hacim", 100)
    assert ml("Krem 100 gr") == ("agirlik", 100) and ml("Sabun 0,5 kg") == ("agirlik", 500) and ml("Krem") is None
    assert matching.miktar_uyumu("Krem 50 ml", "Krem 50 g")[0] is False           # ml ≠ g: dönüştürülemez
    assert matching.miktar_uyumu("Krem 50 ml", "Krem 100 ml")[0] is False         # farklı paket boyutu
    assert matching.miktar_uyumu("Şampuan 1 lt", "Şampuan 1000 ml")[:2] == (True, 1.0)   # aynı sınıf, dönüştürülür
    assert matching.miktar_uyumu("Krem 50 ml", "Krem")[:2] == (True, 0.85)         # biri bilinmiyor: güven düşer
    gozlem = {"ad:a": {"ad": "Derma Nemlendirici Krem 50ml", "marka": "Derma", "kategori": "Kozmetik > Yüz Kremi"}}
    sku = [{"barkod": "1", "urun_adi": "Derma Nemlendirici Krem 100 ml", "marka": "Derma", "kategori": "Yüz Kremi"},
           {"barkod": "2", "urun_adi": "Derma Nemlendirici Krem 50 g", "marka": "Derma", "kategori": "Yüz Kremi"},
           {"barkod": "3", "urun_adi": "Derma Nemlendirici Krem 50 ml", "marka": "Derma", "kategori": "Saç Bakımı"}]
    assert matching.sku_eslestir(gozlem, sku, 0.5) == []                          # boyut, birim ve kategori uyuşmuyor
    ok = matching.sku_eslestir(gozlem, sku + [{"barkod": "4", "urun_adi": "Derma Nemlendirici Krem 50 ml", "marka": "Derma", "kategori": "Yüz Kremi"}], 0.5)
    assert [x["barkod"] for x in ok] == ["4"] and ok[0]["guven"] == 1.0 and ok[0]["uyarilar"] == []
    eksik = matching.sku_eslestir(gozlem, [{"barkod": "5", "urun_adi": "Derma Nemlendirici Krem", "marka": "Derma", "kategori": "Yüz Kremi"}], 0.5)
    assert eksik[0]["guven"] < 0.9 and "doğrulanamadı" in eksik[0]["uyarilar"][0]
    assert matching.sku_eslestir({"gtin:9": {"ad": "x"}}, [{"barkod": "9", "urun_adi": "y"}])[0]["tur"] == "kesin"   # barkod eşitliği değişmez
