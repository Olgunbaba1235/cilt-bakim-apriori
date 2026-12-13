"""Trendyol salt okunur kapsamlı teşhis: yalnız HTTP kodu, kayıt sayısı ve alan türü yazılır (anahtar, kimlik, müşteri/ürün değeri yazılmaz).
Kullanım: python -m scripts.trendyol_teshis <eposta>"""
from __future__ import annotations

import datetime as dt
import sys
import time

import requests

from scripts import pilot_env

TABAN = "https://apigw.trendyol.com"


def main():
    pilot_env._ortam()
    from sqlalchemy import select
    from dermaai.db import session as dbs
    from dermaai.db.models import Kullanici, SaticiBaglantisi
    from dermaai.services.collection import sifre_coz
    with dbs.oturum() as s:
        k = s.scalar(select(Kullanici).where(Kullanici.eposta == sys.argv[1].lower()))
        b = s.scalar(select(SaticiBaglantisi).where(SaticiBaglantisi.organizasyon_id == k.organizasyon_id))
        sid, a, c = b.satici_id, sifre_coz(b.api_anahtari_sifreli), sifre_coz(b.api_sirri_sifreli)
    H = {"User-Agent": f"{sid} - SelfIntegration", "Accept": "application/json"}
    simdi = dt.datetime.now(dt.timezone.utc)
    ms = lambda g: int((simdi - dt.timedelta(days=g)).timestamp() * 1000)

    def get(etiket, yol, p=None, say=None):
        time.sleep(0.4)
        try:
            r = requests.get(TABAN + yol, params=p, auth=(a, c), headers=H, timeout=30, allow_redirects=False)
        except Exception as e:
            print(f"{etiket:<46} HATA {type(e).__name__}"); return None
        g = None
        if r.status_code == 200:
            try: g = r.json()
            except ValueError: g = None
        ek = ""
        if isinstance(g, dict):
            ic = g.get("content")
            ek = f"toplam={g.get('totalElements')} sayfa_kaydı={len(ic) if isinstance(ic, list) else ic}"
            if say and isinstance(ic, list):
                ek += " " + say(ic)
        print(f"{etiket:<46} HTTP {r.status_code} {ek}")
        return g

    V = f"/integration/product/sellers/{sid}"
    O = f"/integration/order/sellers/{sid}"
    print("== Satıcı kimliği (path'te kullanılan ID ile yetki eşleşmesi)")
    get("adresler (kimlik/yetki testi)", f"/sellers/{sid}/addresses")
    get("adresler (/integration önekli)", f"/integration/sellers/{sid}/addresses")
    print("== Ürünler V2")
    def varyant_say(ic):
        v = sum(len(x.get("variants") or []) for x in ic if isinstance(x, dict))
        return f"varyant={v}"
    get("V2 onaylı (filtresiz)", f"{V}/products/approved", {"page": 0, "size": 100}, varyant_say)
    for st in ("onSale", "archived", "locked", "blacklisted"):
        get(f"V2 onaylı status={st}", f"{V}/products/approved", {"page": 0, "size": 100, "status": st}, varyant_say)
    for dq in ("VARIANT_CREATED_DATE", "VARIANT_MODIFIED_DATE"):
        get(f"V2 onaylı {dq} 365g", f"{V}/products/approved", {"page": 0, "size": 100, "dateQueryType": dq, "startDate": ms(365), "endDate": ms(0)}, varyant_say)
    get("V2 onaysız (filtresiz)", f"{V}/products/unapproved", {"page": 0, "size": 1000})
    for st in ("pendingApproval", "rejected"):
        get(f"V2 onaysız status={st}", f"{V}/products/unapproved", {"page": 0, "size": 1000, "status": st})
    print("== Ürünler V1 (15 Ekim 2026'da kullanım dışı ilan edildi)")
    for etiket, p in (("V1 filtresiz", {}), ("V1 approved=true", {"approved": "true"}), ("V1 approved=false", {"approved": "false"}), ("V1 onSale=true", {"onSale": "true"}),
                      ("V1 archived=true", {"archived": "true"}), ("V1 rejected=true", {"rejected": "true"})):
        get(etiket, f"{V}/products", {"page": 0, "size": 100, **p},
            lambda ic: "durumlar=" + str({f: sum(1 for x in ic if x.get(f) is True) for f in ("approved", "onSale", "archived", "locked", "blacklisted")}))
    print("== Siparişler")
    for gun in (7, 30, 90, 180, 365):
        get(f"orders son {gun}g (startDate/endDate)", f"{O}/orders", {"startDate": ms(gun), "endDate": ms(0), "size": 50, "page": 0})
    get("orders tarihsiz", f"{O}/orders", {"size": 50, "page": 0})
    for st in ("Created", "Picking", "Shipped", "Delivered", "Cancelled", "Returned", "Awaiting"):
        get(f"orders status={st} 90g", f"{O}/orders", {"startDate": ms(90), "endDate": ms(0), "size": 50, "page": 0, "status": st})
    for bas, bit in ((14, 0), (28, 14), (42, 28), (56, 42)):
        g = get(f"stream {bas}-{bit}g", f"{O}/orders/stream", {"lastModifiedStartDate": ms(bas), "lastModifiedEndDate": ms(bit), "size": 50})
        if isinstance(g, dict):
            print(f"{'':<46} hasMore={g.get('hasMore')}")
    get("stream tarihsiz", f"{O}/orders/stream", {"size": 50})
    print("== Finans / iade")
    for bas, bit in ((14, 0), (29, 14)):
        get(f"settlements Sale {bas}-{bit}g", f"/integration/finance/che/sellers/{sid}/settlements", {"startDate": ms(bas), "endDate": ms(bit), "transactionType": "Sale", "page": 0, "size": 500})
    get("settlements Return 14g", f"/integration/finance/che/sellers/{sid}/settlements", {"startDate": ms(14), "endDate": ms(0), "transactionType": "Return", "page": 0, "size": 500})
    get("claims 90g", f"{O}/claims", {"startDate": ms(90), "endDate": ms(0), "size": 50, "page": 0})
    get("claims tarihsiz", f"{O}/claims", {"size": 50, "page": 0})


if __name__ == "__main__":
    main()
