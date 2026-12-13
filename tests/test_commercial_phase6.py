import hashlib
import hmac
import io
import json
from asyncio import run
from datetime import timedelta

from openpyxl import load_workbook

from .test_guvenlik_izolasyon import _hesap, _profesyonel, api  # noqa: F401


def test_login_session_is_committed_before_response(db_ortami):
    import httpx
    from sqlalchemy import func, select
    from dermaai.api.main import app
    from dermaai.db.models import KimlikOturumu

    async def request_sequence():
        async def observe(scope, receive, send):
            async def checked(message):
                if message["type"] == "http.response.start" and scope["path"] == "/auth/giris":
                    with db_ortami.oturum() as independent:
                        assert independent.scalar(select(func.count()).select_from(KimlikOturumu)) == 1
                await send(message)
            await app(scope, receive, checked)

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=observe), base_url="http://test") as client:
            credentials = {"eposta": "commit-check@example.invalid", "sifre": "sample-test-password"}
            assert (await client.post("/auth/kayit", json={**credentials, "organizasyon": "Sentetik"})).status_code == 201
            assert (await client.post("/auth/giris", json=credentials)).status_code == 200

    run(request_sequence())


def test_pending_payment_and_cancel_are_tenant_scoped(api, monkeypatch):
    monkeypatch.setenv("ODEME_WEBHOOK_SECRET", "local-" + __name__)
    owner = _hesap(api, "owner@example.invalid", "Örnek A")
    other = _hesap(api, "other@example.invalid", "Örnek B")
    body = {"plan_kodu": "profesyonel"}
    manual = api.post("/abonelik/talep", headers=owner, json=body).json()
    assert api.post("/odeme/webhook/hmac", content=(b"x" * 1024 for _ in range(9))).status_code == 413

    def webhook(reference, status):
        payload = json.dumps({"referans": reference, "durum": status}).encode()
        signature = hmac.new(("local-" + __name__).encode(), payload, hashlib.sha256).hexdigest()
        return api.post("/odeme/webhook/hmac", content=payload, headers={"X-DermaAI-Imza": signature})

    assert webhook(manual["referans"], "odendi").status_code == 400
    monkeypatch.setenv("ODEME_SAGLAYICI", "hmac")
    attempt = api.post("/abonelik/talep", headers=owner, json=body).json()
    assert attempt["test"] and attempt["odeme_url"] is None
    assert api.post("/abonelik/talep", headers=owner, json=body).json()["talep_id"] == attempt["talep_id"]
    assert webhook(attempt["referans"], "basarisiz").json()["durum"] == "basarisiz"
    assert webhook(attempt["referans"], "odendi").json()["durum"] == "basarisiz"
    retry = api.post("/abonelik/talep", headers=owner, json=body).json()
    assert retry["talep_id"] != attempt["talep_id"]
    assert api.get("/abonelik", headers=other).json()["talepler"] == []
    assert api.post("/abonelik/iptal", headers=owner).json()["durum"] == "sonlanacak"
    assert webhook(retry["referans"], "odendi").json()["durum"] == "iptal"
    subscription = api.get("/abonelik", headers=owner).json()
    assert subscription["etkin_plan"] == "baslangic" and subscription["kullanim"]["kullanici"]["kalan"] == 0
    assert api.get("/abonelik", headers=other).json()["abonelik_durumu"] == "deneme"
    upgrade = api.post("/abonelik/talep", headers=owner, json={"plan_kodu": "kurumsal"}).json()
    assert webhook(upgrade["referans"], "odendi").json()["test"]
    assert api.get("/abonelik", headers=owner).json()["etkin_plan"] == "kurumsal"
    downgrade = api.post("/abonelik/talep", headers=owner, json={"plan_kodu": "baslangic"}).json()
    assert webhook(downgrade["referans"], "odendi").json()["durum"] == "odendi"
    webhook(upgrade["referans"], "odendi").raise_for_status()
    assert api.get("/abonelik", headers=owner).json()["etkin_plan"] == "baslangic"


def test_invitation_acceptance_and_platform_access(api, db_ortami, monkeypatch):
    owner = _hesap(api, "owner@example.invalid", "Örnek A Yönetimi")
    other = _hesap(api, "other@example.invalid", "Örnek B Yönetimi")
    assert api.get("/yonetim/ozet", headers=owner).status_code == 403
    monkeypatch.setenv("PLATFORM_ADMIN_EMAILS", "owner@example.invalid")
    assert api.get("/yonetim/ozet", headers=owner).status_code == 403
    monkeypatch.setenv("PLATFORM_ADMIN_USER_IDS", str(api.get("/ben", headers=owner).json()["id"]))
    assert api.get("/yonetim/ozet", headers=owner).status_code == 200
    assert api.get("/yonetim/ozet", headers=other).status_code == 403
    body = {"eposta": "colleague@example.invalid", "rol": "izleyici"}
    assert api.post("/kullanicilar/davet", headers=owner, json=body).status_code == 402
    _profesyonel(db_ortami, "owner@example.invalid")
    issued = api.post("/kullanicilar/davet", headers=owner, json=body)
    assert issued.status_code == 201 and issued.headers["cache-control"] == "no-store"
    join = {"eposta": body["eposta"], "kod": issued.json()["kod"], "sifre": "sample-invite-password"}
    assert api.post("/auth/davet-kabul", json={**join, "eposta": "unknown@example.invalid"}).status_code == 400
    assert api.post("/auth/davet-kabul", json=join).status_code == 201
    assert api.post("/auth/davet-kabul", json=join).status_code == 400
    assert api.get("/abonelik", headers=owner).json()["kullanim"]["kullanici"]["kullanilan"] == 2
    assert api.get("/abonelik", headers=other).json()["kullanim"]["kullanici"]["kullanilan"] == 1
    message = {"konu": "Kuruluş desteği", "mesaj": "Sentetik destek açıklaması"}
    oid = api.get("/ben", headers=other).json()["organizasyon"]["id"]
    tid = api.post("/destek", headers=other, json=message).json()["id"]
    assert api.get("/destek", headers=owner).json() == []
    assert api.get(f"/yonetim/kuruluslar/{oid}/operasyon", headers=other).status_code == 403
    operations = api.get(f"/yonetim/kuruluslar/{oid}/operasyon", headers=owner)
    assert operations.status_code == 200 and operations.json()["destek"][0]["konu"] == message["konu"]
    wrong_oid = api.get("/ben", headers=owner).json()["organizasyon"]["id"]
    assert api.post(f"/yonetim/kuruluslar/{wrong_oid}/destek/{tid}/kapat", headers=owner).status_code == 404
    assert api.post(f"/yonetim/kuruluslar/{oid}/destek/{tid}/kapat", headers=owner).json()["durum"] == "kapali"


def test_report_branding_and_empty_real_summary(api, db_ortami, monkeypatch):
    from dermaai.api import main
    from dermaai.services import dataset, plans

    owner = _hesap(api, "owner@example.invalid", "Örnek <A>")
    with db_ortami.oturum() as s:
        tarama = plans._tz(dataset.aktif_tarama(s, "demo").baslangic)
    monkeypatch.setattr(main, "simdi", lambda: tarama + timedelta(days=1))
    response = api.get("/rapor", headers=owner, params={"mod": "demo", "donem": "haftalik"})
    assert response.status_code == 200
    assert response.headers["content-disposition"].endswith('"dermaai_haftalik_rapor.xlsx"')
    with io.BytesIO(response.content) as stream:
        book = load_workbook(stream, read_only=True)
        try:
            metadata = dict(list(book["Kapak"].values)[1:])
            assert metadata["Kuruluş"] == "Örnek <A>"
            assert "Haftalık yönetici raporu" in metadata["Kapsam"]
        finally:
            book.close()
    assert api.get("/analiz/haftalik-ozet", headers=owner).status_code == 404
    monkeypatch.setattr(main, "simdi", lambda: tarama + timedelta(days=8))
    assert api.get("/rapor", headers=owner, params={"mod": "demo", "donem": "haftalik"}).status_code == 404
