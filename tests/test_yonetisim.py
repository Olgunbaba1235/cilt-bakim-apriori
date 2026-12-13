"""Veri yönetişimi: yetkisiz kaynak, lisans değişikliği, durdurma, alan hakları, hatalı veri, sentetik/gerçek ayrımı, açık veri kütüphanesi."""
from __future__ import annotations

import copy
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from dermaai import governance
from dermaai.acik_veri import obf
from dermaai.db.models import PazarTeklifi, Tarama
from dermaai.governance import motor as gm
from dermaai.scraping.izin import izin_durumu
from dermaai.scraping.model import UrunGozlemi
from dermaai.services import dataset, ingestion, teklif_analiz

from .conftest import ESKI, YONETISIM

IZINLI = {"DERMAAI_SCRAPE_LIVE": "true", "DERMAAI_SCRAPE_TRENDYOL_ETKIN": "true", "DERMAAI_SCRAPE_TRENDYOL_IZIN_REFERANSI": "TEST", **YONETISIM}


def test_kayitta_olmayan_ve_incelenmemis_kaynak_engellenir():
    assert not governance.karar("uydurma_kaynak", "ticari_gosterim", {})[0]
    with pytest.raises(governance.KaynakEngellendi):
        governance.sart_kos("uydurma_kaynak", "aktarim", {})
    for kod in ("cosing", "eu_safety_gate", "titck", "amazon_tr", "hepsiburada", "legacy_browser_import"):
        for amac in ("toplama", "aktarim", "ticari_gosterim", "yeniden_dagitim"):
            assert not governance.karar(kod, amac, {})[0], (kod, amac)
    # müşteri verisi ortak ticari kataloğa hiç giremez
    for kod in ("seller_file", "trendyol_seller_api"):
        assert not governance.karar(kod, "ticari_gosterim", {})[0]
        assert kod not in governance.gosterilebilir_tarama_kodlari({})


def test_hak_teyidi_olmayan_saglayici_musteriye_sunulmaz():
    assert not governance.karar("maviapi", "ticari_gosterim", {})[0]
    assert governance.karar("maviapi", "ticari_gosterim", {"MAVIAPI_RIGHTS_VERIFIED": "true"})[0]


def test_kayit_her_kaynakta_zorunlu_alanlari_tasir():
    for r in governance.kayitlar():
        for alan in ("adres", "lisans", "otomatik_erisim", "ticari_kullanim", "saklama", "yeniden_dagitim", "istek_siniri", "son_inceleme",
                     "inceleme_surumu", "durum", "dogrulama", "izinli_alanlar"):
            assert alan in r, (r["kod"], alan)
        # resmî metin okunamadıysa kaynak "onaylı" olamaz
        if r["dogrulama"] == "dogrulanamadi":
            assert r["durum"] != "onayli", r["kod"]


def test_canli_toplama_guncel_kosul_onayi_ve_alan_beyani_ister():
    assert izin_durumu("trendyol", IZINLI).canli_izinli
    for eksik in YONETISIM:
        env = {k: v for k, v in IZINLI.items() if k != eksik}
        assert not izin_durumu("trendyol", env).canli_izinli, eksik
    assert not izin_durumu("amazon_tr", {**IZINLI, "DERMAAI_SCRAPE_AMAZON_TR_ETKIN": "true", "DERMAAI_SCRAPE_AMAZON_TR_IZIN_REFERANSI": "x"}).canli_izinli


def test_kosullar_degisince_eski_onay_akisi_durdurur(monkeypatch):
    degismis = copy.deepcopy(gm._yukle())
    degismis["trendyol_web"]["inceleme_surumu"] = "2027-03-01"
    monkeypatch.setattr(gm, "_yukle", lambda: degismis)
    durum = izin_durumu("trendyol", IZINLI)
    assert not durum.canli_izinli and any("koşul incelemesi" in e for e in durum.eksikler)


def test_durdurma_dosyasi_ve_bozuk_dosya_fail_closed(tmp_path):
    env = {"DERMAAI_KAYNAK_DURUM_DOSYASI": str(tmp_path / "d.json")}
    assert governance.karar("licensed_file", "ticari_gosterim", env)[0]
    governance.durdur("licensed_file", "lisans sona erdi", env)
    izinli, neden = governance.karar("licensed_file", "ticari_gosterim", env)
    assert not izinli and "lisans sona erdi" in neden[0]
    governance.ac("licensed_file", env)
    assert governance.karar("licensed_file", "ticari_gosterim", env)[0]
    (tmp_path / "d.json").write_text("{bozuk", encoding="utf-8")
    assert not governance.gosterilebilir_tarama_kodlari(env)
    with pytest.raises(governance.KaynakEngellendi):
        governance.durdur("yok", "x", {"DERMAAI_KAYNAK_DURUM_DOSYASI": str(tmp_path / "e.json")})


def test_izin_disi_alanlar_silinir_uydurulmaz():
    alanlar = frozenset({"urun_adi", "baglanti", "marka"})
    g = UrunGozlemi(platform="trendyol", platform_urun_id="1", url="u", zaman="2026-12-13T00:00:00+00:00", ad="Krem", marka="M", fiyat=10.0,
                    inci="Aqua", ozellikler={"a": "b"}, satici_teklifleri=[{"fiyat": 1}], puan=4.5)
    governance.alan_suz_gozlem(g, alanlar)
    assert (g.ad, g.marka, g.url) == ("Krem", "M", "u")
    assert g.fiyat is None and g.inci is None and g.puan is None and g.ozellikler == {} and g.satici_teklifleri == []
    r = governance.alan_suz_satir({"ad": "Krem", "fiyat": 10, "yorum_sayisi": 3, "gorsel_url": "x", "url": "u", "kategori_yolu": ["a"]}, alanlar)
    assert r["ad"] == "Krem" and r["url"] == "u" and r["fiyat"] is None and r["yorum_sayisi"] is None and r["gorsel_url"] is None and r["kategori_yolu"] == []


def test_durdurulan_kaynagin_verisi_silinmez_ama_gercek_analizden_duser(db_ortami, ham_kayitlar, monkeypatch, tmp_path):
    with db_ortami.oturum() as s:
        t = ingestion.eski_veriyi_aktar(s, ESKI)
        t.karantina, t.kaynak, t.terfi = False, "licensed_file", True     # sentetik senaryo: lisanslı kaynak
        s.flush()
        assert dataset.aktif_tarama(s, "gercek").id == t.id and len(dataset.aktif_veri(s))
        assert not dataset.gosterilemeyen_veri_var(s)
        monkeypatch.setenv("DERMAAI_KAYNAK_DURDUR", "licensed_file")
        assert dataset.aktif_tarama(s, "gercek") is None and dataset.aktif_veri(s).empty and dataset.fiyat_gecmisi(s).empty
        assert dataset.gosterilemeyen_veri_var(s)                       # kayıtlı haftalık raporların indirilmesi de kapanır
        assert s.scalar(select(func.count()).select_from(Tarama)) == 1                       # kayıt korunur
        with pytest.raises(governance.KaynakEngellendi):
            ingestion.lisansli_dosya_aktar(s, _dosya(tmp_path), "Tedarikçi", "SOZ-1", "2026-12-12")


def _dosya(tmp_path):
    yol = tmp_path / "k.csv"
    yol.write_text("urun_id,ad,marka,kategori,fiyat\n1,Krem,M,Yüz Kremi,100\n", encoding="utf-8")
    return yol


def test_karantinadaki_eski_veri_kaynak_etiketi_degisse_de_gercek_moda_giremez(db_ortami):
    with db_ortami.oturum() as s:
        ingestion.eski_veriyi_aktar(s, ESKI)
        assert dataset.aktif_tarama(s, "gercek") is None
        assert dataset.aktif_tarama(s, "demo") is not None
    assert "legacy_browser_import" not in governance.gosterilebilir_tarama_kodlari({})


def test_bilinmeyen_kaynak_aktarilamaz(db_ortami):
    from dermaai.collectors.trendyol_public import TaramaSonucu
    sonuc = TaramaSonucu(kaynak="bilinmeyen_saglayici", baslangic="2026-12-13T00:00:00+03:00", bitis="2026-12-13T00:00:00+03:00", durum="success",
                         robots_uyumlu=True, planlanan_sayfa=1, basarili_sayfa=1)
    with db_ortami.oturum() as s:
        with pytest.raises(governance.KaynakEngellendi):
            ingestion.taramayi_kaydet(s, sonuc, [])
        assert s.scalar(select(func.count()).select_from(Tarama)) == 0


def test_hatali_satirli_parti_terfi_etmez_ve_gercek_analize_girmez(db_ortami, tmp_path):
    yol = tmp_path / "hatali.csv"
    yol.write_text("urun_id,ad,marka,kategori,fiyat\n1,Krem,M,Yüz Kremi,-5\nx,,,,abc\n", encoding="utf-8")
    with db_ortami.oturum() as s:
        t = ingestion.lisansli_dosya_aktar(s, yol, "Tedarikçi", "SOZ-1", "2026-12-12")
        assert t.terfi is False and t.terfi_gerekceleri
        assert dataset.aktif_tarama(s, "gercek") is None


def test_durdurulan_trendyol_teklifleri_gercek_modda_gorunmez(monkeypatch):
    t = PazarTeklifi(platform="trendyol", platform_urun_id="1", ozellikler={"__motor": {"kaynak": "authorized_live"}})
    s = PazarTeklifi(platform="trendyol", platform_urun_id="2", ozellikler={"__motor": {"kaynak": "synthetic"}})
    assert teklif_analiz._modda(t, "gercek") and not teklif_analiz._modda(s, "gercek") and teklif_analiz._modda(s, "demo")
    monkeypatch.setenv("DERMAAI_KAYNAK_DURDUR", "trendyol_web")
    assert not teklif_analiz._modda(t, "gercek") and teklif_analiz._modda(s, "demo")


_OBF_BASLIK = "code\tproduct_name\tbrands_en\tcategories_en\tingredients_text\turl\tlast_modified_t\n"
_OBF = [("8690000000005", "Nem Kremi", "A", "Creams", "Aqua, Glycerin, Niacinamide, Parfum (Linalool, Limonene)"),
        ("4006381333931", "Serum", "B", "Serums", "Aqua, Glycerin, Niacinamide, Panthenol"),
        ("5901234123457", "Yağ", "C", "Oils", "Cocos Nucifera Oil, Tocopherol, Parfum"),
        ("123", "Geçersiz barkod", "D", "", "Aqua"), ("4012345678901", "", "E", "", "Aqua")]


def _obf_dosya(tmp_path):
    yol = tmp_path / "obf.csv"
    yol.write_text(_OBF_BASLIK + "".join(f"{b}\t{a}\t{m}\t{k}\t{i}\thttps://world.openbeautyfacts.org/product/{b}\t1760000000\n" for b, a, m, k, i in _OBF),
                   encoding="utf-8")
    return yol


def test_obf_kutuphanesi_ayri_dosyada_atifli_ve_durdurulabilir(tmp_path, monkeypatch):
    monkeypatch.setenv("DERMAAI_ACIK_VERI_DB", str(tmp_path / "obf.sqlite3"))
    assert obf.durum()["yuklu"] is False
    r = obf.ice_aktar(_obf_dosya(tmp_path))
    assert (r["urun"], r["atlanan"]) == (3, 2)
    d = obf.durum()
    assert "ODbL" in d["lisans"] and "Open Beauty Facts" in d["atif"] and len(d["dosya_sha256"]) == 64
    u = obf.urun("8690000000005")
    assert len(u["inci"]) == 4                               # parantez içi virgül ayırmaz
    assert obf.inci_ayir("Aqua (and) Niacinamide (AND) Glycerin") == ["aqua", "niacinamide", "glycerin"]
    assert [b["barkod"] for b in obf.benzer("8690000000005")][0] == "4006381333931"
    assert obf.ara("serum")[0]["barkod"] == "4006381333931" and obf.ara("%") == []
    monkeypatch.setenv("DERMAAI_KAYNAK_DURDUR", "open_beauty_facts")
    with pytest.raises(governance.KaynakEngellendi):
        obf.ara("serum")


def test_obf_bozuk_dosya_mevcut_kutuphaneyi_bozmaz(tmp_path, monkeypatch):
    monkeypatch.setenv("DERMAAI_ACIK_VERI_DB", str(tmp_path / "obf.sqlite3"))
    obf.ice_aktar(_obf_dosya(tmp_path))
    kotu = tmp_path / "kotu.csv"
    kotu.write_text("a\tb\n1\t2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        obf.ice_aktar(kotu)
    assert obf.durum()["urun"] == 3


def test_api_kaynak_kaydi_veri_durumu_acik_veri_ve_ozellik_bayragi(db_ortami, tmp_path, monkeypatch):
    from dermaai.api.main import app
    monkeypatch.setenv("DERMAAI_ACIK_VERI_DB", str(tmp_path / "obf.sqlite3"))
    obf.ice_aktar(_obf_dosya(tmp_path))
    with TestClient(app) as c:
        for yol in ("/kaynaklar", "/veri-durumu", "/acik-veri/ara?q=serum"):
            assert c.get(yol).status_code == 401, yol
        r = c.post("/auth/kayit", json={"organizasyon": "Sentetik", "eposta": "y@example.invalid", "sifre": "Parola-12345-xyz"})
        assert r.status_code < 300, r.text
        g = c.post("/auth/giris", json={"eposta": "y@example.invalid", "sifre": "Parola-12345-xyz"})
        h = {"Authorization": f"Bearer {g.json()['access_token']}"}
        kayit = c.get("/kaynaklar", headers=h).json()
        assert {k["kod"] for k in kayit["kaynaklar"]} >= {"trendyol_web", "open_beauty_facts", "legacy_browser_import"}
        assert "IZIN_REFERANSI" not in json.dumps(kayit)
        assert c.get("/veri-durumu", headers=h).json() == {"mod": "gercek", "veri_var": False, "durdurulan": []}
        with db_ortami.oturum() as s:
            ingestion.eski_veriyi_aktar(s, ESKI)
        d = c.get("/veri-durumu?mod=demo", headers=h).json()
        assert d["veri_var"] and d["son_guncelleme"].startswith("2026-12-04") and d["eksik_alanlar"]
        assert d["urun"] == c.get("/analiz/genel?mod=demo", headers=h).json()["urun"]      # plan kapsamıyla aynı sayı
        u = c.get("/acik-veri/urun/8690000000005", headers=h).json()
        assert u["benzerler"] and "tıbbi" in u["not"]
        assert c.get("/acik-veri/urun/0000000000000", headers=h).status_code == 404
        monkeypatch.setenv("DERMAAI_KAPALI_OZELLIKLER", "ml,acik_veri")
        assert c.get("/analiz/yz?mod=demo", headers=h).status_code == 403
        assert c.get("/acik-veri/durum", headers=h).status_code == 403
        assert c.get("/analiz/genel?mod=demo", headers=h).status_code == 200


def test_kaynak_durdurma_bagimsiz_motoru_da_durdurur(tmp_path, monkeypatch, capsys):
    from dermaai import cli
    motor = tmp_path / "motor"
    motor.mkdir()
    monkeypatch.setenv("DERMAAI_MOTOR_KLASOR", str(motor))
    cli.main(["kaynak-durdur", "trendyol_web", "izin sona erdi"])
    assert (motor / "state" / "live" / "STOP").is_file() and "STOP" in capsys.readouterr().out
    cli.main(["kaynak-ac", "trendyol_web"])
    assert (motor / "state" / "live" / "STOP").is_file()              # motor kendiliğinden yeniden başlamaz
    assert governance.karar("trendyol_web", "ticari_gosterim")[0]
