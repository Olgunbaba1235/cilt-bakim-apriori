"""Pazar verisi otomatik güncelleme turu (worker). VARSAYILAN KAPALI: `DERMAAI_MARKET_AUTOSYNC=true`, sağlayıcının tüm hazırlık koşulları
(anahtar, etkin, kredi sınırı, hak teyidi, şema teyidi) ve vadesi gelen iş gerekir. Her istek öncesi kalıcı kredi defteri düşer; bütçe bitince durur.
Sıklıklar `providers.market_data.guncelleme_politikasi` ile ayarlanır. Hata bir sonraki işi engellemez; yalnız sayılar/sınıf adları döner."""
from __future__ import annotations

import datetime as dt
import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Tarama, UrunAnlik
from ..providers import market_data as md, maviapi_katalog, maviapi_zengin
from . import dataset, market_store

ACIK_DEGERLER = {"1", "true", "evet"}


def _utc(x):
    return x if x is None or x.tzinfo else x.replace(tzinfo=dt.timezone.utc)


def son_katalog_zamani(s: Session, kaynak_adi_onek: str = "MaviAPI") -> dt.datetime | None:
    for t in s.scalars(select(Tarama).where(Tarama.terfi.is_(True), Tarama.karantina.is_(False)).order_by(Tarama.baslangic.desc()).limit(20)):
        if str((t.parametreler or {}).get("kaynak_adi", "")).startswith(kaynak_adi_onek):
            return _utc(t.baslangic)
    return None


def zenginlestir(s: Session, sag: md.MaviApiSaglayici, simdi: dt.datetime, en_fazla: int) -> dict:
    """Aktif MaviAPI kataloğunun en çok değerlendirilen ürünlerinden yorum özeti ve satıcı tekliflerini (5 kredi/çağrı) tamamlar."""
    t = dataset.aktif_tarama(s, "gercek")
    sonuc = {"yorum": 0, "teklif": 0, "hata": 0, "butce_durdu": False}
    if t is None or en_fazla <= 0 or not str((t.parametreler or {}).get("kaynak_adi", "")).startswith("MaviAPI"):
        return sonuc
    df = dataset.aktif_veri(s).merge(dataset.zengin_alanlar(s)[["urun_id", "teklifler", "yorum_ozeti"]], on="urun_id", how="left")
    for r in df.sort_values("puan_sayisi", ascending=False, na_position="last").head(en_fazla).itertuples():
        satir = s.scalar(select(UrunAnlik).where(UrunAnlik.tarama_id == t.id, UrunAnlik.urun_id == r.urun_id))
        bilgi = dict(satir.urun_bilgisi or {})
        try:
            if not isinstance(r.yorum_ozeti, dict):
                d, g = maviapi_zengin.istek(sag, "/get_product_reviews", {"product_id": str(r.urun_id), "page": 1, "page_size": 50}, simdi)
                if d == 200 and (oz := maviapi_zengin.yorum_ozeti(g)):
                    bilgi["yorum_ozeti"] = {**oz, "tarih": simdi.isoformat()}
                    sonuc["yorum"] += 1
                elif d != 200:
                    sonuc["hata"] += 1
            if not isinstance(r.teklifler, list):
                d, g = maviapi_zengin.istek(sag, "/get_product", {"product_id": str(r.urun_id)}, simdi)
                if d == 200 and (tk := maviapi_zengin.teklifler(g)):
                    bilgi["teklifler"] = tk
                    sonuc["teklif"] += 1
                elif d != 200:
                    sonuc["hata"] += 1
        except md.ButceAsildi:
            sonuc["butce_durdu"] = True
            satir.urun_bilgisi = bilgi
            break
        except Exception:
            sonuc["hata"] += 1
        satir.urun_bilgisi = bilgi                     # JSON sütunu yeniden atanır (yerinde değişiklik izlenmez)
    s.flush()
    return sonuc


def tur(s: Session, simdi: dt.datetime | None = None, env=None, tasima=None) -> dict:
    """Tek bir otomatik güncelleme turu. Kapalıysa hiçbir şey yapmaz."""
    env = os.environ if env is None else env
    simdi = simdi or dt.datetime.now(dt.timezone.utc)
    if str(env.get("DERMAAI_MARKET_AUTOSYNC", "")).lower() not in ACIK_DEGERLER:
        return {"calisti": False, "neden": "Otomatik pazar güncellemesi kapalı (DERMAAI_MARKET_AUTOSYNC)."}
    politika = md.guncelleme_politikasi(env)
    sonuc: dict = {"calisti": True, "politika_saat": politika, "saglayicilar": {}}
    for kod in ("maviapi", "roketfy"):
        pre = kod.upper()
        say = lambda ad: int(env.get(f"{pre}_{ad}", "0") or 0) if str(env.get(f"{pre}_{ad}", "0")).isdigit() else 0
        gunluk, aylik = say("DAILY_CREDITS"), say("MONTHLY_CREDITS")
        sag = md.saglayici_olustur(kod, market_store.DefterliButce(s, kod, gunluk, aylik, simdi), env, tasima)
        if e := sag.eksikler():
            sonuc["saglayicilar"][kod] = {"atlandi": e}
            continue
        r: dict = {}
        try:                                                           # 1) izlenen ürünler (dinamik sıklık, geri çekilme, artımlı yazım)
            c = market_store.senkronize_et(s, sag, gunluk, aylik, simdi)
            r["izlenen"] = {"istenen": c.istenen, "cekilen": c.cekilen, "yazilan": len(c.yazilan), "hata": len(c.hatalar), "kredi": c.kullanilan_kredi}
        except md.SaglayiciHazirDegil as exc:
            r["izlenen"] = {"atlandi": str(exc)}
        except Exception as exc:
            r["izlenen"] = {"hata": type(exc).__name__}
        if kod == "maviapi":
            sorgular = [q.strip() for q in str(env.get("MAVIAPI_CATALOG_QUERIES", "")).split(",") if q.strip()][:12]
            son = son_katalog_zamani(s)
            vade = son is None or (simdi - son) >= dt.timedelta(hours=politika["kategori"])
            if sorgular and vade:                                      # 2) kategori listeleri / yeni ürün keşfi
                try:
                    sayfa = max(1, min(int(env.get("MAVIAPI_CATALOG_PAGES", "3") or 3), 10))
                    k, tarama = maviapi_katalog.katalog_aktar(s, sag, sorgular, sayfa, simdi, int(env.get("MAVIAPI_CATALOG_TARGET", "300") or 300))
                    r["katalog"] = {"cagri": k.cagri, "kredi": k.kredi, "urun": len(k.satirlar), "tarama_terfi": bool(tarama and tarama.terfi), "hata": k.hatalar}
                except Exception as exc:
                    r["katalog"] = {"hata": type(exc).__name__}
            else:
                r["katalog"] = {"atlandi": "sorgu yok" if not sorgular else "vadesi gelmedi"}
            n = int(env.get("MAVIAPI_ENRICH_PRODUCTS", "0") or 0)       # 3) yorum özeti + satıcı teklifleri (varsayılan 0 = kapalı)
            r["zenginlestirme"] = zenginlestir(s, sag, simdi, min(n, 50)) if n > 0 else {"atlandi": "MAVIAPI_ENRICH_PRODUCTS=0"}
        sonuc["saglayicilar"][kod] = r
    return sonuc
