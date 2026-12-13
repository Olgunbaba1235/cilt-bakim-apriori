"""Trendyol salt okunur şema yoklaması (pilot DB'deki şifreli bağlantıyla). YALNIZ HTTP kodu, alan adı/türü ve sayılar yazılır; değer/kimlik yok.
Kullanım: python -m scripts.trendyol_probe <eposta> — her uç noktaya en çok 1 GET (7 istek)."""
from __future__ import annotations

import datetime as dt
import sys

import requests

from scripts import pilot_env


def sema(v, derinlik=0):
    if isinstance(v, dict):
        return {k: sema(x, derinlik + 1) if derinlik < 2 else type(x).__name__ for k, x in list(v.items())[:40]}
    if isinstance(v, list):
        return [f"liste({len(v)})", sema(v[0], derinlik + 1) if v and derinlik < 2 else None]
    return type(v).__name__


def main():
    pilot_env._ortam()
    from sqlalchemy import select
    from dermaai.collectors.trendyol_seller import PROD_TABAN, SaticiKimligi
    from dermaai.db import session as dbs
    from dermaai.db.models import Kullanici, SaticiBaglantisi
    from dermaai.services.collection import sifre_coz
    with dbs.oturum() as s:
        k = s.scalar(select(Kullanici).where(Kullanici.eposta == sys.argv[1].lower()))
        b = s.scalar(select(SaticiBaglantisi).where(SaticiBaglantisi.organizasyon_id == k.organizasyon_id))
        kim = SaticiKimligi(b.satici_id, sifre_coz(b.api_anahtari_sifreli), sifre_coz(b.api_sirri_sifreli))
    simdi = dt.datetime.now(dt.timezone.utc)
    ms = lambda g: int((simdi - dt.timedelta(days=g)).timestamp() * 1000)
    sid = kim.satici_id
    istekler = [
        ("urunler/approved", f"/integration/product/sellers/{sid}/products/approved", {"size": 5, "page": 0}),
        ("urunler/tum", f"/integration/product/sellers/{sid}/products", {"size": 5, "page": 0}),
        ("siparis/stream", f"/integration/order/sellers/{sid}/orders/stream", {"lastModifiedStartDate": ms(10), "lastModifiedEndDate": ms(0), "size": 5}),
        ("siparis/orders", f"/integration/order/sellers/{sid}/orders", {"startDate": ms(10), "endDate": ms(0), "size": 5, "page": 0}),
        ("iade/claims", f"/integration/order/sellers/{sid}/claims", {"startDate": ms(10), "endDate": ms(0), "size": 5, "page": 0}),
        ("finans/settlements", f"/integration/finance/che/sellers/{sid}/settlements", {"startDate": ms(10), "endDate": ms(0), "transactionType": "Sale", "page": 0, "size": 500}),
        ("finans/otherfinancials", f"/integration/finance/che/sellers/{sid}/otherfinancials", {"startDate": ms(10), "endDate": ms(0), "transactionType": "Stoppage", "page": 0, "size": 500}),
    ]
    for ad, yol, params in istekler:
        try:
            r = requests.get(PROD_TABAN + yol, params=params, timeout=30, allow_redirects=False, auth=(kim.api_anahtari, kim.api_sirri),
                             headers={"User-Agent": f"{sid} - SelfIntegration", "Accept": "application/json"})
            try:
                govde = r.json()
            except ValueError:
                govde = None
            print(ad, r.status_code, sema(govde) if r.status_code == 200 else (sorted(govde)[:8] if isinstance(govde, dict) else ""))
        except Exception as e:
            print(ad, "HATA", type(e).__name__)


if __name__ == "__main__":
    main()
