"""CSV/Excel ile satıcı verisi aktarımı (API bağlantısı olmadan pilot): eşleştirme, önizleme, hata raporu, tekrar engeli, mutabakat."""
import io

import pytest
from openpyxl import Workbook

from dermaai.services import accounts, sales_actions, seller_import as si
from .conftest import plana_gecir

SIPARIS = ("Sipariş Numarası;Sipariş Tarihi;Barkod;Ürün Adı;Adet;Satış Fiyatı;Sipariş Durumu\n"
           "1001;05.11.2026 14:30;KREM;Krem 50 ml;2;149,90;Teslim Edildi\n"
           "1002;2026-11-06;KREM;Krem 50 ml;1;1.149,50;İade Edildi\n"
           "1003;2026-11-07;SERUM;Serum;3;99,00;Teslim Edildi\n"
           "1003;2026-11-07;SERUM;Serum;3;99,00;Teslim Edildi\n"          # dosyada tekrar
           "1004;bozuk-tarih;KREM;Krem;1;100;Teslim Edildi\n"              # hatalı satır
           "1005;2026-11-08;KREM;Krem;0;100;Teslim Edildi\n"               # adet 0
           "1006;2026-11-08;KREM;Krem;1;100;Bilinmeyen Durum\n").encode("utf-8")


@pytest.fixture
def org(db_ortami):
    with db_ortami.oturum() as s:
        k = accounts.kayit(s, "Aktarim Marka", "aktarim@ornek.com", "cok-guclu-parola-1")
        plana_gecir(s, k)
        yield s, k.organizasyon_id


def test_siparis_onizleme_yazmaz_ve_hatalari_raporlar(org):
    s, oid = org
    r = si.isle(s, oid, "siparis", SIPARIS, "siparis.csv", "onizle")
    assert r["yazildi"] is False and r["gecerli_satir"] == 3 and r["hatali_satir"] == 3 and r["tekrar_dosyada"] == 1
    assert r["eslesme"]["satir_tutari"] == "Satış Fiyatı" or r["eslesme"]["birim_fiyat"] == "Satış Fiyatı"      # takma ad otomatik eşleşti
    assert {h["satir"] for h in r["hatalar"]} == {6, 7, 8}                                                        # dosya satır numarası (başlık=1)
    assert "tarih okunamadı" in r["hatalar"][0]["mesaj"] and "durum tanınmadı" in r["hatalar"][2]["mesaj"]
    assert sales_actions.analysis.satici_satirlari(s, oid).empty                                                  # önizleme yazmadı


def test_siparis_uygula_idempotent_ve_iade_durumu_guncellenir(org):
    s, oid = org
    r = si.isle(s, oid, "siparis", SIPARIS, "siparis.csv", "uygula")
    assert r["yazildi"] and r["sonuc"] == {"eklenen": 3, "guncellenen": 0, "zaten_var": 0}
    d = sales_actions.analysis.satici_satirlari(s, oid).set_index("siparis_no")
    assert d.loc["1002", "durum"] == "returned" and d.loc["1002", "satir_tutari"] == pytest.approx(1149.5)       # 1.149,50 → binlik+ondalık
    assert d.loc["1001", "satir_tutari"] == pytest.approx(299.8) and d.loc["1001", "adet"] == 2                    # birim → satır tutarı
    again = si.isle(s, oid, "siparis", SIPARIS, "siparis.csv", "uygula")
    assert again["sonuc"] == {"eklenen": 0, "guncellenen": 0, "zaten_var": 3}                                      # tekrar kayıt yok
    iade = SIPARIS.replace(b"1001;05.11.2026 14:30;KREM;Krem 50 ml;2;149,90;Teslim Edildi", b"1001;05.11.2026 14:30;KREM;Krem 50 ml;2;149,90;Iade")
    assert si.isle(s, oid, "siparis", iade, "siparis2.csv", "uygula")["sonuc"]["guncellenen"] == 1
    assert sales_actions.analysis.satici_satirlari(s, oid).set_index("siparis_no").loc["1001", "durum"] == "returned"


def test_maliyet_stok_harcama_ve_kullanici_eslestirmesi(org):
    s, oid = org
    mal = "Barkod;Birim Maliyet;Komisyon;Kargo;KDV;Stok\nKREM;42,5;15;18;20;120\nSERUM;;15;;;\nKOT;-5;;;;\n".encode()
    r = si.isle(s, oid, "maliyet", mal, "m.csv", "uygula")
    assert r["hatali_satir"] == 2 and r["sonuc"]["eklenen"] == 1                                                    # maliyeti boş/negatif satır yazılmaz
    m = sales_actions.maliyetleri_getir(s, oid).iloc[0]
    assert m["maliyet"] == 42.5 and m["komisyon"] == pytest.approx(0.15) and m["kdv"] == pytest.approx(0.2) and m["stok"] == 120   # % → oran
    st = si.isle(s, oid, "stok", "barkod;stok\nKREM;80\nYOK;5\n".encode(), "s.csv", "uygula")["sonuc"]
    assert st["guncellenen"] == 1 and st["maliyeti_olmayan_barkod"] == ["YOK"]                                      # maliyetsiz ürüne stok yazılmaz
    assert sales_actions.maliyetleri_getir(s, oid).iloc[0]["stok"] == 80
    hr = "barkod;tur;bas;bit;harcama\nKREM;Reklam;2026-11-02;2026-11-08;350,00\nKREM;reklam;2026-11-09;2026-10-01;10\nKREM;banner;2026-11-02;2026-11-08;5\n".encode()
    r = si.isle(s, oid, "harcama", hr, "h.csv", "uygula")
    assert r["sonuc"]["eklenen"] == 1 and r["hatali_satir"] == 2
    farkli = "Ürün Kodu;Maliyet TL\nKREM;50\n".encode()                                                              # başlık tanınmıyor → kullanıcı eşleştirir
    r = si.isle(s, oid, "maliyet", farkli, "x.csv", "onizle")
    assert "Barkod" in r["eksik_sutun"] and r["gecerli_satir"] == 0
    r = si.isle(s, oid, "maliyet", farkli, "x.csv", "uygula", {"barkod": "Ürün Kodu", "maliyet": "Maliyet TL"})
    assert r["yazildi"] and r["sonuc"]["guncellenen"] == 1 and sales_actions.maliyetleri_getir(s, oid).iloc[0]["maliyet"] == 50


def test_xlsx_formul_ve_uzanti_guvenligi(org):
    s, oid = org
    wb = Workbook(); ws = wb.active
    ws.append(["barkod", "maliyet"]); ws.append(["KREM", 40]); ws.append(["=HYPERLINK(\"http://x\")", 10])
    b = io.BytesIO(); wb.save(b)
    r = si.isle(s, oid, "maliyet", b.getvalue(), "m.xlsx", "uygula")
    assert r["gecerli_satir"] == 1 and r["hatali_satir"] == 1                                                       # formül hücresi satırı reddedildi
    with pytest.raises(ValueError, match="csv veya .xlsx"):
        si.isle(s, oid, "maliyet", b"x", "m.exe", "onizle")
    with pytest.raises(ValueError, match="başlık"):
        si.isle(s, oid, "maliyet", b"barkod;maliyet\n", "m.csv", "onizle")


def test_hakedis_mutabakat_yazmadan_hesaplanir(org):
    s, oid = org
    si.isle(s, oid, "siparis", SIPARIS, "siparis.csv", "uygula")
    si.isle(s, oid, "maliyet", "barkod;maliyet;komisyon;kargo\nKREM;40;15;10\nSERUM;30;15;10\n".encode(), "m.csv", "uygula")
    hak = ("siparis_no;tur;tutar\n1001;hakedis;299,80\n1001;komisyon;44,97\n1001;kargo;20,00\n1002;hakedis;1149,50\n1002;iade;1149,50\n").encode()
    r = si.isle(s, oid, "hakedis", hak, "h.csv", "onizle")
    assert "mutabakat" not in r and r["gecerli_satir"] == 5
    r = si.isle(s, oid, "hakedis", hak, "h.csv", "uygula", komisyon_tabani="kdv_dahil")["mutabakat"]
    d = {x["siparis_no"]: x for x in r["satirlar"]}
    assert r["yapildi"] and d["1001"]["durum"] == "uyumlu" and d["1002"]["durum"] == "uyumlu" and d["1003"]["durum"] == "hakedis_yok"
    assert d["1001"]["beklenen_net"] == pytest.approx(299.8 - 44.97 - 20)                                            # 2 adet × 10 TL kargo
    assert sales_actions.analysis.satici_satirlari(s, oid).shape[0] == 3                                             # hakediş siparişleri değiştirmedi


def test_aktarilan_veriden_aksiyon_uretilir(org):
    """API bağlantısı olmadan: dosya → aksiyon motoru zinciri çalışır."""
    s, oid = org
    satirlar = ["siparis_no;tarih;barkod;adet;satir_tutari;durum"]
    import datetime as dt
    bugun = dt.date.today()
    for i in range(60):
        satirlar.append(f"S{i};{(bugun - dt.timedelta(days=i % 25)).isoformat()};KREM;1;120;Teslim Edildi")
    si.isle(s, oid, "siparis", "\n".join(satirlar).encode(), "s.csv", "uygula")
    si.isle(s, oid, "maliyet", "barkod;maliyet;komisyon\nKREM;110;15\n".encode(), "m.csv", "uygula")
    r = sales_actions.haftalik_aksiyon(s, oid)
    assert r["yeterli"] and r["urunler"][0]["katki_kari"] < 0 and any(a["tur"] == "zarar" for a in r["aksiyonlar"])


def test_belirsiz_sayi_ve_yuzde_hatalari_sessizce_yanlis_yazilmaz(org):
    s, oid = org
    r = si.isle(s, oid, "maliyet", "barkod;maliyet;komisyon;kdv\nA;1.234;15;20\nB;50;0,15;20\nC;50;15;0,2\nD;1.234,50;15;0\n".encode(), "m.csv", "uygula")
    msg = " ".join(h["mesaj"] for h in r["hatalar"])
    assert r["hatali_satir"] == 3 and r["sonuc"]["eklenen"] == 1                      # A: 1.234 belirsiz, B/C: oran yüzde yazılmamış
    assert "belirsiz sayı" in msg and "yüzde olarak yazın" in msg
    m = sales_actions.maliyetleri_getir(s, oid).set_index("barkod")
    assert m.loc["D", "maliyet"] == pytest.approx(1234.5) and m.loc["D", "kdv"] == 0       # %0 KDV korunur
    assert list(m.index) == ["D"]


def test_dev_dosya_bellege_alinmaz_ve_kaynaklar_arasi_tekrar_olmaz(org):
    s, oid = org
    with pytest.raises(ValueError, match="20.000"):
        si.isle(s, oid, "stok", ("barkod;stok\n" + "A;1\n" * 20_005).encode(), "b.csv", "onizle")
    # API senkronundan gelmiş satır (paket 777) ile aynı sipariş no + barkod CSV'de paket no'suz gelirse ikinci kez yazılmaz
    from dermaai.db.models import SaticiSiparisSatiri
    import datetime as dt
    s.add(SaticiSiparisSatiri(organizasyon_id=oid, siparis_no="9001", paket_id="777", barkod="KREM", durum="delivered", adet=1, satir_tutari=100.0,
                              siparis_tarihi=dt.datetime.now(dt.timezone.utc)))
    s.flush()
    r = si.isle(s, oid, "siparis", "siparis_no;tarih;barkod;adet;satir_tutari;durum\n9001;2026-11-05;KREM;1;100;Teslim Edildi\n".encode(), "x.csv", "uygula")
    assert r["sonuc"] == {"eklenen": 0, "guncellenen": 0, "zaten_var": 1}
    assert len(sales_actions.analysis.satici_satirlari(s, oid)) == 1                  # ciro iki kez sayılmadı
