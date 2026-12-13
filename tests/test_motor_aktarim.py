"""Bağımsız Trendyol motoru çıktısının DermaAI'ye aktarımı: sözleşme, varyant/satıcı ayrımı, tekrar ve eski kayıt koruması, izin kapısı,
katalog köprüsü, kontrol merkezi, otomatik aktarım. Yalnız SENTETİK çıktı kullanılır; ağ isteği yoktur."""
from __future__ import annotations

import copy
import datetime as dt
import json
import shutil
import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import func, select

from dermaai.db.models import PazarAktarimKaydi, PazarFiyatGecmisi, PazarTeklifi
from dermaai.services import motor_aktarim as ma
from dermaai.services import pazar_teklif as pt

from .conftest import YONETISIM

ORNEK = Path(__file__).parent / "fixtures" / "motor" / "tur_ornek"
IZINLI = {"DERMAAI_SCRAPE_LIVE": "true", "DERMAAI_SCRAPE_TRENDYOL_ETKIN": "true", "DERMAAI_SCRAPE_TRENDYOL_IZIN_REFERANSI": "TEST-REF", **YONETISIM}


def satirlar() -> list[dict]:
    return json.loads((ORNEK / "products.json").read_text("utf-8"))


def aktar(s, rows, tur="a" * 32, kaynak="synthetic", **kw):
    kw.setdefault("sentetik_izinli", kaynak == "synthetic")
    return ma.aktar(s, rows, kaynak=kaynak, tur_id=tur, ozet=tur, **kw)


# ------------------------------------------------------------------ sözleşme ve biçimler
def test_ornek_cikti_dogrulanir_ve_uc_bicim_tutarli():
    assert len(ma.json_oku(ORNEK / "products.json", "synthetic")) == 13
    assert ma.bicim_tutarliligi(ORNEK)["csv"] == 13


def test_bicim_uyusmazligi_reddedilir(tmp_path):
    d = tmp_path / "tur"
    shutil.copytree(ORNEK, d)
    metin = (d / "products.csv").read_text("utf-8").replace("129.9", "139.9", 1)
    (d / "products.csv").write_text(metin, "utf-8")
    with pytest.raises(ma.AktarimHatasi, match="CSV"):
        ma.bicim_tutarliligi(d)


@pytest.mark.parametrize("degistir,beklenen", [
    (lambda r: r[0].update(schema_version=2), "şema sürümü"),
    (lambda r: r[0].update(source="authorized_live"), "kaynak etiketi"),
    (lambda r: r[0].update(platform="hepsiburada"), "yalnız Trendyol"),
    (lambda r: r[0].update(platform_urun_id="98001"), "URL"),
    (lambda r: r[0].update(zaman="2026-12-12T18:00:00"), "UTC"),
    (lambda r: r[0].update(zaman="2026-12-12T18:00:00+03:00"), "UTC"),
    (lambda r: r[0].update(barkod="4006381333932"), "GTIN"),
    (lambda r: r[0].update(fiyat=-5), "fiyat"),
    (lambda r: r[0].update(fiyat=float("inf")), "fiyat"),
    (lambda r: r[0].update(url="https://ornek-trendyol.com/x/y-p-98000"), "HTTPS"),
    (lambda r: r[0].update(satici_teklifleri=[None]), "satıcı"),
    (lambda r: r.append(copy.deepcopy(r[0])), "yinelenen"),
    (lambda r: r[0].pop("kaynak_ozet"), "eksik alan"),
    (lambda r: r[0].update(url="http://www.trendyol.com/x/y-p-98000"), "HTTPS"),
])
def test_bozuk_parti_tamamen_reddedilir(db_ortami, degistir, beklenen):
    rows = satirlar()
    degistir(rows)
    with db_ortami.oturum() as s:
        with pytest.raises(ma.AktarimHatasi, match=beklenen):
            aktar(s, rows)
        assert s.scalar(select(func.count()).select_from(PazarTeklifi)) == 0
        assert s.scalar(select(func.count()).select_from(PazarAktarimKaydi)) == 0


# ------------------------------------------------------------------ kimlik, varyant, satıcı
def test_ayni_urunun_varyantlari_birbirini_ezmez_ve_saticilar_ayri_kalir(db_ortami):
    with db_ortami.oturum() as s:
        r = aktar(s, satirlar())
        assert r["durum"] == "aktarildi" and r["satir"] == 13 and r["yeni_teklif"] == 13
        anahtarlar = set(s.scalars(select(PazarTeklifi.platform_urun_id)))
        assert {"98002:F2", "98002:F2-L"} <= anahtarlar                       # aynı ürün, iki SKU → iki teklif
        iki_saticili = pt.katalog(s, "trendyol", arama=None, limit=50)["satirlar"]
        t = next(x for x in iki_saticili if x["varyant_id"] == "F1")
        assert [o["satici"] for o in t["satici_teklifleri"]] == ["Örnek mağaza", "Örnek B"]
        assert [o["fiyat"] for o in t["satici_teklifleri"]] == [129.9, 155.0]
        assert t["fiyat"] is None                                              # çok satıcıda ürün düzeyi fiyat seçilmez
        assert "__motor" not in t["ozellikler"] and t["veri_kaynagi"] == "synthetic"
        assert r["inceleme"] >= 2                                              # fiyatsız satır + çok varyantlı ürün incelemede


def test_tekrar_parti_ve_degismeyen_fiyat_gecmisi_cogaltmaz(db_ortami):
    with db_ortami.oturum() as s:
        aktar(s, satirlar())
        n = s.scalar(select(func.count()).select_from(PazarFiyatGecmisi))
        r2 = aktar(s, satirlar())                                             # aynı (kaynak, tur, özet)
        assert r2["durum"] == "atlandi_tekrar"
        yeni = satirlar()                                                     # yeni tur, aynı gözlem zamanı → eski/aynı sayılır
        r3 = aktar(s, yeni, tur="b" * 32)
        assert r3["eski_atlanan"] == 13 and r3["yeni_fiyat_satiri"] == 0
        assert s.scalar(select(func.count()).select_from(PazarFiyatGecmisi)) == n
        # daha yeni zaman, aynı fiyat → son_gorulme ilerler, geçmiş çoğalmaz
        ileri = satirlar()
        for x in ileri:
            x["zaman"] = "2026-12-13T09:00:00+00:00"
        r4 = aktar(s, ileri, tur="c" * 32)
        assert r4["degismeyen"] == 13 and r4["yeni_fiyat_satiri"] == 0
        assert s.scalar(select(func.count()).select_from(PazarFiyatGecmisi)) == n


def test_fiyat_degisimi_mevcut_fiyat_gecmisine_baglanir_ve_eski_tarih_geri_yazmaz(db_ortami):
    with db_ortami.oturum() as s:
        aktar(s, satirlar())
        yeni = satirlar()
        yeni[0].update(fiyat=119.9, zaman="2026-12-14T09:00:00+00:00")
        r = aktar(s, yeni, tur="d" * 32)
        assert r["yeni_fiyat_satiri"] == 1
        t = s.scalar(select(PazarTeklifi).where(PazarTeklifi.platform_urun_id == "98000:F0"))
        assert [h["fiyat"] for h in pt.fiyat_gecmisi(s, t.id)] == [129.9, 119.9]
        eski = satirlar()
        eski[0].update(fiyat=99.9, zaman="2026-12-10T09:00:00+00:00")
        r = aktar(s, eski, tur="e" * 32)
        assert r["eski_atlanan"] >= 1
        assert [h["fiyat"] for h in pt.fiyat_gecmisi(s, t.id)] == [129.9, 119.9]
        assert pt._utc(s.get(PazarTeklifi, t.id).son_gorulme).date() == dt.date(2026, 12, 14)


def test_yabanci_para_birimi_ve_indirim_kurali(db_ortami):
    rows = satirlar()
    rows[2].update(para_birimi="USD", fiyat=9.0)
    rows[3].update(onceki_fiyat=100.0)                                         # önceki < güncel → sahte indirim üretilmez
    with db_ortami.oturum() as s:
        aktar(s, rows)
        usd = s.scalar(select(PazarTeklifi).where(PazarTeklifi.platform_urun_id == "98002:F2"))
        assert pt._son_fiyatlar(s, [usd.id])[usd.id].fiyat is None
        e = s.scalar(select(PazarTeklifi).where(PazarTeklifi.platform_urun_id == "98002:F2-L"))
        assert pt._son_fiyatlar(s, [e.id])[e.id].indirim_orani is None
        d = s.scalar(select(PazarTeklifi).where(PazarTeklifi.platform_urun_id == "98000:F0"))
        assert pt._son_fiyatlar(s, [d.id])[d.id].indirim_orani == 13.3


# ------------------------------------------------------------------ izin ve ayrım
def test_sentetik_acik_izin_ister_ve_canli_etiketi_izin_kapisiz_reddedilir(db_ortami):
    rows = satirlar()
    with db_ortami.oturum() as s:
        with pytest.raises(ma.AktarimHatasi, match="Sentetik"):
            ma.aktar(s, rows, kaynak="synthetic", tur_id="x", ozet="x")
        live = [dict(r, source="authorized_live") for r in rows]
        with pytest.raises(ma.AktarimHatasi, match="izin kapısı"):
            ma.aktar(s, live, kaynak="authorized_live", tur_id="x", ozet="x", env={})
        r = ma.aktar(s, live, kaynak="authorized_live", tur_id="y" * 32, ozet="y", env=IZINLI, izin_referansi="TEST-REF")
        assert r["durum"] == "aktarildi"
        assert s.scalar(select(PazarAktarimKaydi.izin_referansi)) == "TEST-REF"


def test_sentetik_veri_gercek_kataloga_aktarilmaz(db_ortami):
    from dataclasses import replace
    from dermaai.config import ayarlar
    with db_ortami.oturum() as s:
        aktar(s, satirlar())
        tarama = pt.kataloga_aktar(s, "trendyol", cfg=replace(ayarlar(), min_urun=1))
        assert tarama.tekil_urun == 0                                          # sentetik teklifler köprüden dışlandı


def test_gercek_etiketli_varyantlar_kataloga_ayri_kimlikle_gider_fiyatsiz_dislanir(db_ortami):
    from dataclasses import replace
    from dermaai.config import ayarlar
    from dermaai.services import dataset
    live = [dict(r, source="authorized_live") for r in satirlar()]
    with db_ortami.oturum() as s:
        ma.aktar(s, live, kaynak="authorized_live", tur_id="z" * 32, ozet="z", env=IZINLI)
        ok = pt.kataloga_aktar(s, "trendyol", cfg=replace(ayarlar(), min_urun=1))
        assert ok.terfi and ok.tekil_urun == 12                                # 13 satır − 1 fiyatsız (çok satıcılı F1)
        assert ok.parametreler["dislanan"] == {"fiyatsiz": 1}
        df = dataset.aktif_veri(s, mod="gercek")
        v1, v2 = ma.katalog_urun_id("98002", "F2"), ma.katalog_urun_id("98002", "F2-L")
        assert v1 != v2 and {v1, v2} <= set(df["urun_id"])                    # iki SKU kataloğa iki ayrı satır
        assert set(df[df["urun_id"].isin([v1, v2])]["grup_id"]) == {98002}     # aile kimliği = Trendyol ürün kimliği
        assert ma.katalog_urun_id("98001", "F1") not in set(df["urun_id"])
        assert all(i >= 10**15 for i in df["urun_id"]) and df["urun_id"].is_unique
        assert df["puan_sayisi"].isna().all()                                  # reviewCount ratingCount'a eşlenmedi


def test_katalog_kimligi_kararli_ve_varyantsiz_urun_kimligi_korunur():
    assert ma.katalog_urun_id("98000", "F0") == ma.katalog_urun_id("98000", "F0")
    assert ma.katalog_urun_id("98000", None) == 98000
    assert ma.katalog_urun_id("98000", "F0") != ma.katalog_urun_id("98000", "F1")


# ------------------------------------------------------------------ otomatik aktarım ve kontrol merkezi
def manifest_yaz(klasor: Path, kaynak: str = "synthetic") -> None:
    """Otomatik aktarım manifest ister; eski örnek dosyalardan motorun biçiminde üretilir."""
    rows = json.loads((klasor / "products.json").read_text("utf-8"))
    (klasor / "manifest.json").write_text(json.dumps({
        "manifest_version": 1, "schema_version": 1, "batch_id": klasor.name, "source": kaynak,
        "data_mode": "fixture" if kaynak == "synthetic" else "live", "variant_count": len(rows),
        "product_count": len({r["platform_urun_id"] for r in rows}),
        "files": {ad: {"sha256": ma.dosya_ozeti(klasor / ad), "bytes": (klasor / ad).stat().st_size} for ad in ma.PAKET_DOSYALARI},
    }), "utf-8")


def _motor_klasoru(tmp_path: Path, durum: str = "completed") -> tuple[Path, str]:
    tur = "f" * 32
    state = tmp_path / "motor" / "state" / "fixture"
    (state / tur).mkdir(parents=True)
    for ad in ("products.json", "products.csv", "products.parquet"):
        shutil.copy(ORNEK / ad, state / tur / ad)
    manifest_yaz(state / tur)
    con = sqlite3.connect(state / "catalog.sqlite3")
    con.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY, started TEXT, finished TEXT, status TEXT, pages INTEGER, records INTEGER, detail TEXT)")
    con.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?)", (tur, "2026-12-12T18:00:00+00:00", "2026-12-12T18:01:00+00:00", durum, 26, 13, "{}"))
    con.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?)", ("0" * 32, "2026-12-12T19:00:00+00:00", None, "running", 0, 0, None))
    con.commit()
    con.close()
    return tmp_path / "motor", tur


def test_otomatik_aktarim_varsayilan_kapali_ve_yalniz_tamamlanan_turu_isler(db_ortami, tmp_path):
    klasor, tur = _motor_klasoru(tmp_path)
    env = {"DERMAAI_MOTOR_KLASOR": str(klasor), "DERMAAI_MOTOR_MOD": "fixture"}
    with db_ortami.oturum() as s:
        assert ma.klasorden_aktar(s, env)["durum"] == "kapali"
        env["DERMAAI_MOTOR_AUTOSYNC"] = "true"
        assert ma.klasorden_aktar(s, env)["turlar"][0]["durum"] == "reddedildi"      # sentetik izni yok
        env["DERMAAI_MOTOR_SENTETIK_IZIN"] = "true"
        r = ma.klasorden_aktar(s, env)
        assert [t["tur_id"] for t in r["turlar"]] == [tur] and r["turlar"][0]["durum"] == "aktarildi"   # running tur atlandı
        assert ma.klasorden_aktar(s, env)["turlar"] == []                              # ikinci çalışma: işlenmiş tur yok
        assert s.scalar(select(func.count()).select_from(PazarTeklifi)) == 13


def test_kesintili_cikti_kabul_edilmez(db_ortami, tmp_path):
    klasor, tur = _motor_klasoru(tmp_path)
    (klasor / "state" / "fixture" / tur / "products.json").unlink()
    env = {"DERMAAI_MOTOR_KLASOR": str(klasor), "DERMAAI_MOTOR_AUTOSYNC": "1", "DERMAAI_MOTOR_SENTETIK_IZIN": "1"}
    with db_ortami.oturum() as s:
        r = ma.klasorden_aktar(s, env)
        assert r["turlar"][0]["durum"] == "reddedildi" and s.scalar(select(func.count()).select_from(PazarTeklifi)) == 0


def test_kontrol_merkezi_motor_durumunu_gosterir(db_ortami):
    with db_ortami.oturum() as s:
        bos = pt.kontrol_merkezi(s, "trendyol", env={})["motor"]
        assert bos["toplam_parti"] == 0 and bos["partiler"] == [] and bos["canli_izinli"] is False
        aktar(s, satirlar())
        m = pt.kontrol_merkezi(s, "trendyol", env={})["motor"]
        assert m["toplam_parti"] == 1 and m["partiler"][0]["satir"] == 13 and m["partiler"][0]["kaynak"] == "synthetic"
        assert m["partiler"][0]["inceleme"]


# ------------------------------------------------------------------ analitik/ML uyumu
def test_motor_verisi_ratingcount_olmadan_ml_ve_danisman_sinirli_ama_calisir(db_ortami):
    from dataclasses import replace
    from dermaai.config import ayarlar
    from dermaai.ml import anomaly, kapsam, regression, segmentation
    from dermaai.analytics import advisor
    from dermaai.services import dataset
    base = satirlar()[0]
    rows = []
    for i in range(120):
        r = copy.deepcopy(base)
        r.update(platform_urun_id=str(97000 + i), varyant_id=f"V{i}", url=f"https://www.trendyol.com/m/u{i}-p-{97000 + i}", barkod=None,
                 ad=f"Sentetik Ürün {i}", marka=f"Marka{i % 6}", fiyat=100.0 + (i * 7) % 90, onceki_fiyat=(150.0 + i if i % 4 == 0 else None),
                 puan=3.0 + (i % 20) / 10, yorum_sayisi=10 + i * 3, kategori_yolu=["Cilt Bakımı", "Serum" if i % 2 else "Nemlendirici"])
        rows.append(dict(r, source="authorized_live"))
    with db_ortami.oturum() as s:
        ma.aktar(s, rows, kaynak="authorized_live", tur_id="9" * 32, ozet="9", env=IZINLI)
        assert pt.kataloga_aktar(s, "trendyol", cfg=replace(ayarlar(), min_urun=10)).tekil_urun == 120
        df = dataset.aktif_veri(s, mod="gercek")
        assert df["puan_sayisi"].isna().all() and df["puan"].notna().all()
        k = kapsam.alan_kapsami(df)
        assert k["rating_count_var"] is False and "reviewCount" in k["uyari"] and "KULLANILMAZ" in k["uyari"]
        assert k["analizler"]["regresyon"]["calisir"] is False and k["analizler"]["regresyon"]["eksik_alanlar"] == ["puan_sayisi"]
        assert k["analizler"]["segmentasyon"]["calisir"] is True and k["analizler"]["segmentasyon"]["istege_bagli_eksik"] == ["puan_sayisi"]
        assert k["analizler"]["apriori"]["calisir"] is True
        r = regression.degerlendir(df)                                           # yalnız hedefe bağlı analiz sınırlanır, açık nedenle
        assert r["yeterli"] is False and "ratingCount" in r["gerekce"] and "reviewCount" in r["gerekce"]
        seg, meta = segmentation.segmentle(df)                                   # ilgi boyutu olmadan fiyat+puanla çalışır
        assert meta["yeterli"] is True and meta["ozellikler"] == ["fiyat", "puan"] and "ilgi" not in " ".join(seg["segment"].unique())
        assert "ratingCount" in meta["not"]
        assert isinstance(anomaly.cok_degiskenli(df), type(df))                  # çökmez
        assert advisor.icgoruler(df, "test", None) is not None and advisor.pazar_sorulari(df, "test") is not None


def test_varyant_bazli_fiyat_alarmi_kuruluslar_arasi_izole_ve_otomatik_tetiklenir(db_ortami):
    """Alarm modeli mevcut kuruluş-kapsamlı `price_alerts`'tir; varyant katalog kimliğiyle çalışır, yeni tablo gerekmez."""
    from dataclasses import replace
    from dermaai.config import ayarlar
    from dermaai.services import accounts, commercial
    cfg = replace(ayarlar(), min_urun=1)
    with db_ortami.oturum() as s:
        k1 = accounts.kayit(s, "Alarm Bir", "a1@ornek.com", "Guv3nli!Sifre")
        k2 = accounts.kayit(s, "Alarm Iki", "a2@ornek.com", "Guv3nli!Sifre")
        live = [dict(r, source="authorized_live") for r in satirlar() if r["varyant_id"] in ("F2", "F2-L", "F0")]
        ma.aktar(s, live, kaynak="authorized_live", tur_id="1" * 32, ozet="1", env=IZINLI, simdi=dt.datetime(2026, 12, 12, tzinfo=dt.timezone.utc))
        pt.kataloga_aktar(s, "trendyol", cfg=cfg, zaman=dt.datetime(2026, 12, 12, 8, tzinfo=dt.timezone.utc))
        v_l = ma.katalog_urun_id("98002", "F2-L")
        tek = next(x for x in pt.katalog(s, "trendyol")["satirlar"] if x["varyant_id"] == "F2-L")
        assert tek["katalog_urun_id"] == v_l                                   # arayüz alarm için doğru kimliği alır
        org1 = k1[0].id if isinstance(k1, tuple) else k1.organizasyon_id
        a = commercial.alarm_ekle(s, org1, v_l, "yuzde_dusus", 10.0)           # yalnız F2-L varyantı için
        yeni = [dict(r, source="authorized_live") for r in satirlar() if r["varyant_id"] in ("F2", "F2-L", "F0")]
        for r in yeni:
            r["zaman"] = "2026-12-14T09:00:00+00:00"
            if r["varyant_id"] == "F2-L":
                r["fiyat"] = 100.0                                             # 129.9 → 100.0 (%23 düşüş)
            if r["varyant_id"] == "F2":
                r["fiyat"] = 90.0                                              # kardeş varyant da düştü ama alarm yok
        ma.aktar(s, yeni, kaynak="authorized_live", tur_id="2" * 32, ozet="2", env=IZINLI)
        pt.kataloga_aktar(s, "trendyol", cfg=cfg, zaman=dt.datetime(2026, 12, 14, 9, tzinfo=dt.timezone.utc))
        olaylar = commercial.alarm_olaylari(s, org1)
        assert len(olaylar) == 1 and float(olaylar.iloc[0]["yeni_fiyat"]) == 100.0 and float(olaylar.iloc[0]["onceki_fiyat"]) == 129.9
        org2 = k2[0].id if isinstance(k2, tuple) else k2.organizasyon_id
        assert len(commercial.alarm_olaylari(s, org2)) == 0                    # başka kuruluş görmez


def test_firsat_skoru_ratingcount_yokken_bos_doner_ve_nedeni_bildirilir():
    import pandas as pd
    from dermaai.analytics import market
    from dermaai.ml import kapsam
    d = pd.DataFrame({"urun_id": range(1, 41), "ad": [f"Ürün {i}" for i in range(40)], "marka": [f"M{i % 8}" for i in range(40)], "yaprak_kategori": ["Serum"] * 20 + ["Krem"] * 20,
                      "fiyat": [100.0 + i for i in range(40)], "puan": [4.0 + (i % 10) / 10 for i in range(40)], "puan_sayisi": [None] * 40,
                      "birim": ["ml"] * 40, "birim_fiyat_100": [50.0 + i for i in range(40)], "bolge": ["Yüz"] * 40, "favori_sayisi": [None] * 40,
                      "kampanyalar": [[]] * 40, "indirim_orani": [0.0] * 40, "resmi_satici": [False] * 40, "kargo_bedava": [False] * 40, "url": ["https://www.trendyol.com/x"] * 40})
    assert market.urun_firsat_skoru(d).empty                                   # ilgi bileşeni uydurulmaz, reviewCount'a düşülmez
    assert market.kategori_firsat_skoru(market.kategori_ozeti(d)).empty
    k = kapsam.alan_kapsami(d)
    assert k["analizler"]["firsat"]["calisir"] is False and k["analizler"]["firsat"]["eksik_alanlar"] == ["puan_sayisi"]
    assert k["analizler"]["benzerlik"]["calisir"] is True                       # ilgisiz analizler engellenmez
    d["puan_sayisi"] = [10 + i for i in range(40)]                              # ratingCount sağlanınca skor üretilir
    assert not market.urun_firsat_skoru(d).empty and kapsam.alan_kapsami(d)["analizler"]["firsat"]["calisir"] is True


def test_ratingcount_sozlesmesi_yalniz_acik_alandan_gelir_reviewcount_ile_karismaz(db_ortami):
    from dataclasses import replace
    from dermaai.config import ayarlar
    from dermaai.services import dataset
    ratingsiz = satirlar()
    assert all("degerlendirme_sayisi" not in r for r in ratingsiz)           # motor v1 çıktısı ratingCount taşımaz (sözleşme tespiti)
    g = ma.gozleme_donustur(ratingsiz[0])
    assert g.degerlendirme_sayisi is None and ratingsiz[0]["yorum_sayisi"] == 2   # reviewCount ratingCount'a dönüşmez
    for kotu in (-1, 2.5, "7", True):
        rows = satirlar()
        rows[0]["degerlendirme_sayisi"] = kotu
        with pytest.raises(ma.AktarimHatasi, match="ratingCount"):
            ma.dogrula(rows, "synthetic")
    live = []
    for r in satirlar():
        if r["varyant_id"] == "F1":
            continue
        live.append(dict(r, source="authorized_live", degerlendirme_sayisi=500 if r["varyant_id"] == "F0" else None))
    with db_ortami.oturum() as s:
        res = ma.aktar(s, live, kaynak="authorized_live", tur_id="r" * 32, ozet="r", env=IZINLI)
        assert res["rating_count_satir"] == 1 and res["review_count_satir"] == 1
        pt.kataloga_aktar(s, "trendyol", cfg=replace(ayarlar(), min_urun=1))
        df = dataset.aktif_veri(s, mod="gercek").set_index("urun_id")
        assert df.loc[ma.katalog_urun_id("98000", "F0"), "puan_sayisi"] == 500       # ratingCount=500, reviewCount=2 ile karışmadı
        assert df["puan_sayisi"].notna().sum() == 1


def test_kardes_varyantlar_ayni_grup_id_fiyatlar_birlestirilmez():
    import pandas as pd
    from dermaai.analytics import pricing
    d = pd.DataFrame({"urun_id": [1, 2, 3, 4], "grup_id": ["G1", "G1", "G1", "G2"], "ad": "x", "fiyat": [10.0, 20.0, 30.0, 99.0], "puan": [4.0] * 4,
                      "puan_sayisi": [None] * 4, "ozellikler": [{"Varyant": "30 ml"}, {"Varyant": "50 ml"}, {"Varyant": ["100 ml"]}, {}]})
    k = pricing.kardes_varyantlar(d, 1)
    assert [x["urun_id"] for x in k] == [2, 3] and [x["fiyat"] for x in k] == [20.0, 30.0]       # fiyatlar tek tek; ortalama/birleşik yok
    assert k[1]["varyant"] == "100 ml" and all(x["puan_sayisi"] is None for x in k)                # ratingCount uydurulmaz
    assert pricing.kardes_varyantlar(d, 4) == []                                                    # tek üyeli aile
    assert pricing.kardes_varyantlar(d.drop(columns="grup_id"), 1) == []
