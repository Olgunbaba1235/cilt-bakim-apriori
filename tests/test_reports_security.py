"""Raporlama ve güvenlik yardımcıları."""
from __future__ import annotations

import datetime as dt
import io

import jwt
import openpyxl
import pytest

from dermaai.reports.builder import TERIM_NOTU, excel_raporu, pdf_raporu
from dermaai.services import plans
from dermaai.services.security import sifre_dogrula, sifre_ozeti, token_coz, token_uret

KAYNAK = {"kaynak": "legacy_browser_import", "tarama_id": 1, "tarih": "2026-12-04 20:10", "robots_uyumlu": False}


def test_excel_raporu(gercek_df):
    kitap = openpyxl.load_workbook(io.BytesIO(excel_raporu(gercek_df, KAYNAK)))
    assert kitap.sheetnames[0] == "Kapak" and "Ürünler" in kitap.sheetnames
    kapak = {r[0]: r[1] for r in kitap["Kapak"].iter_rows(min_row=2, values_only=True)}
    assert kapak["Not"] == TERIM_NOTU and kapak["Robots uyumlu"] == "Hayır"
    assert kitap["Ürünler"].max_row == len(gercek_df) + 1


def test_pdf_raporu(gercek_df):
    govde = pdf_raporu(gercek_df, KAYNAK)
    assert govde[:4] == b"%PDF" and len(govde) > 10_000


def test_parola_ozeti():
    ozet = sifre_ozeti("cok-guclu-parola-123")
    assert sifre_dogrula("cok-guclu-parola-123", ozet) and not sifre_dogrula("yanlis-parola-123", ozet)
    with pytest.raises(ValueError):
        sifre_ozeti("kisa")


def test_jwt_gidis_donus_ve_sure():
    yuk = token_coz(token_uret(7, 3, "analist"))
    assert yuk["sub"] == "7" and yuk["org"] == 3
    with pytest.raises(jwt.ExpiredSignatureError):
        token_coz(token_uret(7, 3, "analist", dakika=-1))


def _org(durum="aktif", plan="profesyonel", gun=10):
    from types import SimpleNamespace
    return SimpleNamespace(abonelik_durumu=durum, plan_kodu=plan,
                           abonelik_bitis=dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=gun))


def test_plan_limitleri():
    plans.limit_kontrol(_org(), "takip", 249)
    with pytest.raises(plans.PlanLimitiAsildi):
        plans.limit_kontrol(_org(plan="baslangic"), "takip", 25)
    plans.limit_kontrol(_org(plan="kurumsal"), "takip", 10**6)
    assert not plans.ozellik_var_mi(_org(plan="baslangic"), "pdf_rapor") and plans.ozellik_var_mi(_org(), "pdf_rapor")


def test_etkin_plan_odeme_olmadan_ucretli_olmaz():
    assert plans.etkin_plan_kodu(_org("deneme", "kurumsal")) == "baslangic"  # deneme yalnız Starter verir
    assert plans.etkin_plan_kodu(_org("deneme", gun=-1)) is None
    assert plans.etkin_plan_kodu(_org("aktif", "kurumsal", gun=-1)) is None  # süresi dolmuş ödeme
    assert plans.etkin_plan_kodu(_org("iptal", "kurumsal")) is None
    with pytest.raises(plans.AbonelikGerekli):
        plans.etkin(_org("deneme", gun=-1))


def test_plan_fiyati_ortamdan(monkeypatch):
    monkeypatch.delenv("PLAN_FIYAT_BASLANGIC", raising=False)
    assert plans.plan("baslangic").aylik_fiyat is None
    monkeypatch.setenv("PLAN_FIYAT_BASLANGIC", "abc")
    assert plans.plan("baslangic").aylik_fiyat is None
    monkeypatch.setenv("PLAN_FIYAT_BASLANGIC", "1500")
    assert plans.plan("baslangic").aylik_fiyat == 1500.0


def test_log_maskeleme_birim():
    from dermaai.logging_config import maskele
    m = maskele("Bearer eyJa.eyJb.c api_key=ABC ali@x.com 0543 111 22 33 sk-ant-xyz")
    for g in ["eyJa", "ABC", "ali@x.com", "111 22 33", "sk-ant-xyz"]:
        assert g not in m
    assert maskele({"api_sirri": "S", "ic": {"password": "P"}, "durum": 1}) == {"api_sirri": "***", "ic": {"password": "***"}, "durum": 1}


def test_hiz_siniri_birim():
    from dermaai.api.ratelimit import HizSiniri, kural
    h = HizSiniri()
    assert [h.izin_ver("ip", 2, 60)[0] for _ in range(3)] == [True, True, False]
    assert h.izin_ver("baska-ip", 2, 60)[0]
    assert kural("/auth/giris")[0] == "/auth/" and kural("/urunler")[0] == "/"


def test_webhook_imzasi_birim():
    pytest.importorskip("sqlalchemy")
    import hashlib, hmac as _h
    from dermaai.services.billing import HmacWebhookSaglayici, OdemeHatasi
    sg = HmacWebhookSaglayici(gizli="g")
    govde = b'{"referans": "r1", "durum": "odendi"}'
    assert sg.webhook_dogrula(govde, {"X-DermaAI-Imza": _h.new(b"g", govde, hashlib.sha256).hexdigest()}) == ("r1", "odendi")
    with pytest.raises(OdemeHatasi):
        sg.webhook_dogrula(govde, {"X-DermaAI-Imza": "yanlis"})
    with pytest.raises(OdemeHatasi):
        HmacWebhookSaglayici(gizli="").webhook_dogrula(govde, {})
