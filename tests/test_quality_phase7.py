import datetime as dt

from .test_guvenlik_izolasyon import _hesap, api  # noqa: F401


def test_catalog_pagination_contract(api):
    owner = _hesap(api, "catalog@example.invalid")
    params = {"mod": "demo", "sirala": "fiyat", "limit": 10}
    first = api.get("/urunler", headers=owner, params=params).json()
    second = api.get("/urunler", headers=owner, params={**params, "offset": 10}).json()
    assert len(first) == len(second) == 10
    assert {p["urun_id"] for p in first}.isdisjoint(p["urun_id"] for p in second)
    assert first[-1]["fiyat"] <= second[0]["fiyat"]
    assert api.get("/urunler", headers=owner, params={"mod": "demo", "offset": 1}).status_code == 422
    categories = api.get("/urunler/kategoriler", headers=owner, params={"mod": "demo"}).json()
    records = api.get("/urunler", headers=owner, params={**params, "kategori": categories[0]}).json()
    assert records and all(p["yaprak_kategori"] == categories[0] for p in records)
    totals = api.get("/analiz/fiyat-dagilimi", headers=owner, params={"mod": "demo"}).json()
    assert 0 < totals["fiyatli"] <= totals["kapsam"]
    assert sum(row["adet"] for row in totals["araliklar"]) == totals["fiyatli"]


def test_weekly_inbox_opt_in_idempotence_and_isolation(api, db_ortami):
    from dermaai.services import dataset, plans, weekly_reports

    owner = _hesap(api, "reports@example.invalid")
    other = _hesap(api, "other-reports@example.invalid")
    oid = api.get("/ben", headers=owner).json()["organizasyon"]["id"]
    with db_ortami.oturum() as s:
        reference = plans._tz(dataset.aktif_tarama(s, "demo").baslangic) + dt.timedelta(days=1)
    with db_ortami.oturum() as s:
        assert not weekly_reports.hazirla(s, oid, mod="demo", now=reference)
    assert api.post("/rapor/haftalik", headers=owner, json={"etkin": True}).json()["etkin"]
    with db_ortami.oturum() as s:
        assert not weekly_reports.hazirla(s, oid, now=reference)
        assert weekly_reports.hazirla(s, oid, mod="demo", now=reference)
        assert not weekly_reports.hazirla(s, oid, mod="demo", now=reference)
    week = weekly_reports.hafta(reference).isoformat()
    assert api.get("/rapor/haftalik", headers=owner).json()["haftalar"] == [week]
    owner_report = api.get(f"/rapor/haftalik/{week}", headers=owner)
    assert owner_report.status_code == 200 and owner_report.content.startswith(b"PK")
    assert api.get(f"/rapor/haftalik/{week}", headers=other).status_code == 404


def test_weekly_report_includes_action_sheet_only_with_seller_plan(api, db_ortami):
    import io

    import pandas as pd
    from dermaai.reports import builder
    from dermaai.services import dataset, plans, weekly_reports
    from .test_guvenlik_izolasyon import _profesyonel

    # saf tablo: dürüst boş durum ve sıralama
    assert builder.aksiyon_tablosu(None) is None
    bos = builder.aksiyon_tablosu({"yeterli": False, "mesaj": "Gerçek satış verisi yok."})
    assert len(bos) == 1 and "Gerçek satış verisi yok" in bos.iloc[0]["Aksiyon"] and bos.iloc[0]["Haftalık etki (TL)"] is None
    dolu = builder.aksiyon_tablosu({"yeterli": True, "aksiyonlar": [
        {"oncelik": "kritik", "baslik": "Zarar ediyor: A", "gerekce": "g", "haftalik_etki_tl": 120.5, "etki_turu": "varsayimsal", "kanit_etiketi": "Gerçek satış verisi",
         "kaynak": "Satıcı siparişleri", "veri_tarihi": "2026-12-01T00:00:00", "belirsizlik": "b"}]})
    assert dolu.iloc[0]["Öncelik"] == "Kritik" and dolu.iloc[0]["Veri tarihi"] == "2026-12-01" and dolu.iloc[0]["Haftalık etki (TL)"] == 120.5

    def sayfalar(eposta, plan_var):
        owner = _hesap(api, eposta)
        oid = api.get("/ben", headers=owner).json()["organizasyon"]["id"]
        api.post("/rapor/haftalik", headers=owner, json={"etkin": True})
        if plan_var:
            _profesyonel(db_ortami, eposta)
        with db_ortami.oturum() as s:
            ref = plans._tz(dataset.aktif_tarama(s, "demo").baslangic) + dt.timedelta(days=1)
            assert weekly_reports.hazirla(s, oid, mod="demo", now=ref)
            hafta = weekly_reports.hafta(ref).isoformat()
        return pd.ExcelFile(io.BytesIO(api.get(f"/rapor/haftalik/{hafta}", headers=owner).content)).sheet_names

    assert "Bugün ne yapmalı" in sayfalar("pro-rapor@example.invalid", True)     # satıcı verisi yok → dürüst boş satır sayfası
    assert "Bugün ne yapmalı" not in sayfalar("starter-rapor@example.invalid", False)
