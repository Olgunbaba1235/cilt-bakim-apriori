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


def test_plan_limitleri():
    plans.limit_kontrol("profesyonel", "takip", 249)
    with pytest.raises(plans.PlanLimitiAsildi):
        plans.limit_kontrol("baslangic", "takip", 25)
    plans.limit_kontrol("kurumsal", "takip", 10**6)
    assert not plans.ozellik_var_mi("baslangic", "pdf_rapor") and plans.ozellik_var_mi("profesyonel", "pdf_rapor")


def test_plan_fiyati_ortamdan(monkeypatch):
    assert plans.plan("baslangic").aylik_fiyat is None
    monkeypatch.setenv("PLAN_FIYAT_BASLANGIC", "1500")
    assert plans.plan("baslangic").aylik_fiyat == 1500.0
