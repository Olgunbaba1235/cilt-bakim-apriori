"""Pazar veri sağlayıcı altyapısı: bütçe, planlama, kalite, tekilleştirme, artımlı yazım. Ağ çağrısı yoktur."""
from __future__ import annotations

import datetime as dt

import pytest

from dermaai.providers import market_data as md

UTC = dt.timezone.utc
T0 = dt.datetime(2026, 12, 10, 9, 0, tzinfo=UTC)


class SahteRoketfy(md.RoketfySaglayici):
    esleme_dogrulandi = True            # yalnız bu testte; gerçek sınıf doğrulanmadan hazır olmaz
    ticari_haklar_dogrulandi = True


def _sag(butce=None, fiyatlar=None, etkin=True, anahtar="TEST-ANAHTAR"):
    cagrilar = []
    fiyatlar = fiyatlar or {}

    def tasima(yontem, url, basliklar, parametreler):
        cagrilar.append((url, dict(parametreler), basliklar))
        f = fiyatlar.get(parametreler["url"], 100.0)
        return (200, {"price": f, "name": "Serum", "brand": "A"}) if f != "hata" else (500, {})
    return SahteRoketfy(anahtar, butce or md.KrediBudcesi(10, 100), etkin, tasima), cagrilar


def test_varsayilan_saglayici_hazir_degil_ve_ag_cagrisi_yok():
    gercek = md.RoketfySaglayici(None, md.KrediBudcesi(0, 0), False, None)
    assert not gercek.hazir and len(gercek.eksikler()) >= 5
    with pytest.raises(md.SaglayiciHazirDegil):
        gercek.getir(md.Hedef("ty:1"), T0)
    durum = {d["kod"]: d for d in md.saglayici_durumlari({})}
    assert not durum["roketfy"]["hazir"] and not durum["maviapi"]["hazir"]
    assert any("doğrulanmadı" in e for e in durum["maviapi"]["eksikler"]) and durum["maviapi"]["kredi_basina"] == 5
    # Anahtar+bütçe+etkin olsa bile şema/hak doğrulanmadan hazır değil
    d2 = md.saglayici_durumlari({"roketfy_anahtar": "x", "roketfy_gunluk": 10, "roketfy_aylik": 100, "roketfy_etkin": True})
    assert not [d for d in d2 if d["kod"] == "roketfy"][0]["hazir"]


def test_butce_gunluk_aylik_siniri():
    b = md.KrediBudcesi(5, 8)
    b.harca(5, T0)
    with pytest.raises(md.ButceAsildi):
        b.harca(1, T0)                                        # gün doldu
    gun2 = T0 + dt.timedelta(days=1)
    assert b.kalan(gun2) == 3                                 # aylık: 8-5
    with pytest.raises(md.ButceAsildi):
        b.harca(4, gun2)
    b.harca(3, gun2)
    assert b.kalan(T0 + dt.timedelta(days=40)) == 5           # yeni ay + yeni gün
    assert not md.KrediBudcesi(0, 10).gecerli() and not md.KrediBudcesi(20, 10).gecerli()
    with pytest.raises(md.ButceAsildi):
        md.KrediBudcesi(0, 0).harca(1, T0)


def test_dinamik_aralik_ve_vade_sirasi():
    durgun = md.Hedef("a", son_cekim=T0, ardisik_degismeyen=10)
    hareketli = md.Hedef("b", son_cekim=T0, degisim_sayisi_30g=12)
    onemli = md.Hedef("c", son_cekim=T0, oncelik=3.0)
    assert md.yenileme_araligi_saat(hareketli) < md.yenileme_araligi_saat(md.Hedef("x")) < md.yenileme_araligi_saat(durgun)
    assert md.yenileme_araligi_saat(onemli) < 24 and 6 <= md.yenileme_araligi_saat(hareketli) <= 14 * 24
    sonra = T0 + dt.timedelta(hours=10)
    hedefler = [durgun, hareketli, onemli, md.Hedef("yeni")]
    sira = [h.anahtar for h in md.vadesi_gelenler(hedefler, sonra, 10)]
    assert sira[0] == "yeni" and "a" not in sira and set(sira) == {"yeni", "b", "c"}      # durgun ürün henüz vadesinde değil
    assert len(md.vadesi_gelenler(hedefler, sonra, 2)) == 2                              # kredi sınırı partiyi keser


def test_tekillestirme_anahtari():
    assert md.urun_anahtari(barkod="8691234567890") == "gtin:8691234567890"
    assert md.urun_anahtari(url="https://www.trendyol.com/marka/serum-p-123456") == "ty:123456"
    a = md.urun_anahtari(marka="İpek", ad="Nemlendirici  KREM 50ml")
    assert a == md.urun_anahtari(marka="ipek", ad="nemlendirici krem 50ml") and a.startswith("ad:")
    with pytest.raises(ValueError):
        md.urun_anahtari()


def _g(anahtar="ty:1", fiyat=100.0, zaman=T0, **k):
    return md.Gozlem("roketfy", anahtar, zaman, fiyat, istek_kimligi=k.pop("istek", "r1"), **k)


def test_kalite_kontrolu():
    r = md.kalite_kontrolu([_g(fiyat=0), _g("ty:2", fiyat=float("nan")), _g("ty:3", zaman=T0 + dt.timedelta(days=1)),
                            _g("ty:4", istek=None), _g("ty:5", fiyat=20.0), _g("ty:6", fiyat=100.0)], T0,
                           lambda k: 100.0 if k == "ty:5" else None)
    assert {a for a, _ in r.reddedilen} == {"ty:1", "ty:2", "ty:3", "ty:4"}
    assert [g.urun_anahtari for g in r.gecerli] == ["ty:5", "ty:6"] and r.supheli[0][0] == "ty:5"


def test_artimli_filtre_degismeyeni_yazmaz_ve_kalp_atisi():
    onceki = {"ty:1": _g("ty:1", 100.0, T0 - dt.timedelta(days=1)), "ty:2": _g("ty:2", 50.0, T0 - dt.timedelta(days=1)),
              "ty:3": _g("ty:3", 70.0, T0 - dt.timedelta(days=8))}
    yeni = [_g("ty:1", 100.0), _g("ty:2", 55.0), _g("ty:3", 70.0), _g("ty:4", 10.0), _g("ty:4", 12.0, T0 + dt.timedelta(minutes=1))]
    yaz = md.artimli_filtre(yeni, onceki.get)
    assert {g.urun_anahtari: g.fiyat for g in yaz} == {"ty:2": 55.0, "ty:3": 70.0, "ty:4": 12.0}  # ty:1 aynı → yazılmaz


def test_calistir_butce_hata_ve_kaynak_izi():
    sag, cagrilar = _sag(md.KrediBudcesi(3, 100), {"u2": "hata"})
    hedefler = [md.Hedef(f"ty:{i}", url=f"u{i}") for i in range(1, 6)]
    s = md.calistir(sag, hedefler, T0)
    assert s.istenen == 3 and len(cagrilar) == 3                 # günlük 3 kredi → yalnız 3 istek
    assert s.kullanilan_kredi == 3 and sag.butce.kalan(T0) == 0
    assert [h for h, _ in s.hatalar] == ["ty:2"] and len(s.yazilan) == 2
    assert all(g.istek_kimligi.startswith("roketfy-") and len(g.ham_ozet) == 64 for g in s.yazilan)
    assert cagrilar[0][2]["Authorization"] == "Bearer TEST-ANAHTAR"
    # bütçe bittikten sonra ikinci çalıştırma istek atmaz
    assert md.calistir(sag, hedefler, T0).istenen == 0 and len(cagrilar) == 3
