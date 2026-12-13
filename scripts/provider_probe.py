"""MaviAPI şema yoklaması: EN ÇOK 2 istek (10 kredi). Yanıtın yalnız ALAN ADLARINI ve TÜRLERİNİ raporlar; değer, anahtar ve ham yanıt yazılmaz.

Kullanım (anahtarı ortam değişkeninden okur, ekrana yazmaz):
    $env:MAVIAPI_API_KEY = "<anahtar>"        # PowerShell; kalıcı dosyaya/kaynak koda/git'e yazmayın
    python -m scripts.provider_probe maviapi --sorgu "güneş kremi" --evet
--evet: MaviAPI hesabımın koşullarını kabul ettiğimi ve bu yoklamanın 10 krediye kadar harcayabileceğini anlıyorum.
Rapor: backups/provider-probe/maviapi-<zaman>.json (git dışı). Rapor temiz çıkarsa operatör MAVIAPI_SCHEMA_VERIFIED=true yazabilir;
bu betik bayrağı kendisi açmaz ve veritabanına hiçbir şey yazmaz."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

from dermaai.providers import market_data as md, maviapi_katalog as mk

KOK = Path(__file__).resolve().parents[1]
ARAMA_ALANLARI = ("id", "name", "brand", "category", "price", "original_price", "rating", "rating_count", "url")


def yokla(anahtar: str, sorgu: str, tasima=None, simdi: dt.datetime | None = None) -> dict:
    simdi = simdi or dt.datetime.now(dt.timezone.utc)
    sag = md.MaviApiSaglayici(anahtar, md.KrediBudcesi(10, 10), True, tasima or md.httpx_tasima(), sema_dogrulandi=True, haklar_dogrulandi=True)
    rapor: dict = {"zaman": simdi.isoformat(), "kaynak": "maviapi", "kredi_tavani": 10, "cagrilar": []}
    sag.butce.harca(sag.kredi_basina, simdi)
    durum, govde = sag._tasima("GET", sag.ARAMA, sag.basliklar(), {"q": sorgu[:80], "page": 1})
    arama = {"uc_nokta": "search_products", "http": durum}
    if durum == 200 and isinstance(govde, dict):
        arama["ust_duzey_alanlar"] = {k: type(v).__name__ for k, v in govde.items()}
        kartlar = mk._liste(govde)
        arama["kart_sayisi"] = len(kartlar)
        if kartlar:
            arama["kart_semasi"] = md.sema_raporu(kartlar[0], ARAMA_ALANLARI)
            gecerli = sum(1 for k in kartlar if mk.kart_satiri(k))
            arama["gecerli_kart"] = gecerli
        arama["liste_anahtari_bulundu"] = bool(kartlar)
    rapor["cagrilar"].append(arama)
    if durum == 200 and arama.get("kart_sayisi"):
        kart = mk._liste(govde)[0]
        sag.butce.harca(sag.kredi_basina, simdi)
        d2, g2 = sag._tasima("GET", sag.URUN, sag.basliklar(), {"product_id": str(kart.get("id", ""))})
        urun = {"uc_nokta": "get_product", "http": d2}
        if d2 == 200 and isinstance(g2, dict):
            urun["urun_semasi"] = md.sema_raporu(g2, md.MaviApiSaglayici.BEKLENEN_URUN_ALANLARI)
        rapor["cagrilar"].append(urun)
    rapor["kullanilan_kredi"] = sag.butce.kullanim(simdi)[1]
    eksikler = [e for c in rapor["cagrilar"] for e in (c.get("kart_semasi", {}).get("eksik", []) + c.get("urun_semasi", {}).get("eksik", []))]
    rapor["sonuc"] = "TEMIZ" if rapor["cagrilar"][0].get("liste_anahtari_bulundu") and not eksikler else "INCELE"
    rapor["not"] = "Alan adı/tür raporudur. Fiyat alanlarının anlamı (price/selling_price/original_price) sağlayıcı dokümanıyla ayrıca teyit edilmelidir."
    return rapor


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("saglayici", choices=["maviapi"])
    p.add_argument("--sorgu", required=True)
    p.add_argument("--evet", action="store_true")
    a = p.parse_args(argv)
    if not a.evet:
        raise SystemExit("En çok 10 kredi harcanır; koşulları kabul ettiğinizi --evet ile onaylayın.")
    anahtar = os.environ.get("MAVIAPI_API_KEY", "").strip()
    if not anahtar:
        raise SystemExit("MAVIAPI_API_KEY ortam değişkeni yok; hiçbir istek atılmadı.")
    rapor = yokla(anahtar, a.sorgu)
    klasor = KOK / "backups" / "provider-probe"
    klasor.mkdir(parents=True, exist_ok=True)
    yol = klasor / f"maviapi-{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%S}.json"
    yol.write_text(json.dumps(rapor, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Sonuç: {rapor['sonuc']} · kredi {rapor['kullanilan_kredi']} · rapor: {yol}")
    if rapor["sonuc"] != "TEMIZ":
        sys.exit(1)


if __name__ == "__main__":
    main()
