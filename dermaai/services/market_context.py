"""Pazar API gözlemlerini rakip radarına ve fiyat önerisine bağlayan katman (kuruluş kapsamlı eşleşmelerle).

Güvenlik/doğruluk kuralları:
- HAK KAPISI: yalnız `DERMAAI_MARKET_API_CUSTOMER_SOURCES` içinde yazan kaynaklar müşteriye sunulur. Varsayılan boştur;
  saklama, yeniden dağıtım ve müşteriye analiz sunma hakkı yazılı doğrulanmadan kaynak eklenmemelidir.
- Resmi Trendyol satıcı verisi (kuruluşun kendi siparişleri) ile üçüncü taraf pazar gözlemi AYRI tutulur; çıktılar etiketlidir.
- Yalnız ONAYLI eşleşmeler (barkod eşitliği otomatik onaylıdır) fiyat önerisinde kullanılır; olası eşleşmeler kullanıcıya onay için sorulur.
- Eski (varsayılan >7 gün) ve şüpheli işaretli gözlemler öneride kullanılmaz.
"""
from __future__ import annotations

from .. import governance

import datetime as dt
import os
import statistics

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..analytics import radar as radar_motoru
from ..db.models import PazarApiEslesmesi, PazarApiGozlemi, SaticiUrunAnlik
from ..providers import matching

AZAMI_YAS_GUN = 7


def musteriye_sunulabilir() -> list[str]:
    return [x.strip() for x in os.getenv("DERMAAI_MARKET_API_CUSTOMER_SOURCES", "").split(",") if x.strip()]


def _utc(x: dt.datetime) -> dt.datetime:
    return x if x.tzinfo else x.replace(tzinfo=dt.timezone.utc)


def _son_gozlemler(s: Session, kaynaklar: list[str]) -> dict[tuple[str, str], PazarApiGozlemi]:
    son: dict[tuple[str, str], PazarApiGozlemi] = {}
    kaynaklar = [k for k in kaynaklar if governance.karar(k, "ticari_gosterim")[0]]     # durdurulan kaynak müşteriye sunulmaz
    for o in s.scalars(select(PazarApiGozlemi).where(PazarApiGozlemi.kaynak.in_(kaynaklar)).order_by(PazarApiGozlemi.zaman)):
        son[(o.kaynak, o.urun_anahtari)] = o
    return son


def eslesmeleri_guncelle(s: Session, organizasyon_id: int, kaynak: str, min_guven: float = 0.75) -> dict:
    """Kuruluşun SKU'larını (son senkron) pazar gözlemleriyle eşleştirir. Barkod eşitliği otomatik onaylıdır; ad benzerliği onay bekler."""
    if kaynak not in musteriye_sunulabilir():
        return {"yeni": 0, "mesaj": "Kaynak müşteriye sunulmak üzere etkinleştirilmemiş."}
    urunler = {}
    for r in s.execute(select(SaticiUrunAnlik.barkod, SaticiUrunAnlik.urun_adi, SaticiUrunAnlik.marka, SaticiUrunAnlik.kategori, SaticiUrunAnlik.zaman)
                       .where(SaticiUrunAnlik.organizasyon_id == organizasyon_id).order_by(SaticiUrunAnlik.zaman)):
        urunler[r.barkod] = {"barkod": r.barkod, "urun_adi": r.urun_adi, "marka": r.marka, "kategori": r.kategori}
    gozlem = {k[1]: {"ad": o.ad, "marka": o.marka, "kategori": o.kategori} for k, o in _son_gozlemler(s, [kaynak]).items()}
    yeni = 0
    mevcut = {(m.barkod, m.urun_anahtari): m for m in s.scalars(select(PazarApiEslesmesi).where(
        PazarApiEslesmesi.organizasyon_id == organizasyon_id, PazarApiEslesmesi.kaynak == kaynak))}
    for e in matching.sku_eslestir(gozlem, list(urunler.values()), min_guven):
        if (e["barkod"], e["urun_anahtari"]) in mevcut:
            continue
        s.add(PazarApiEslesmesi(organizasyon_id=organizasyon_id, barkod=e["barkod"], kaynak=kaynak, urun_anahtari=e["urun_anahtari"],
                                guven=e["guven"], tur=e["tur"], onayli=e["tur"] == "kesin"))
        yeni += 1
    s.flush()
    bekleyen = s.scalars(select(PazarApiEslesmesi).where(PazarApiEslesmesi.organizasyon_id == organizasyon_id,
                                                          PazarApiEslesmesi.kaynak == kaynak, PazarApiEslesmesi.onayli.is_(False))).all()
    return {"yeni": yeni, "onay_bekleyen": len(bekleyen)}


def eslesme_onayla(s: Session, organizasyon_id: int, eslesme_id: int, onay: bool) -> bool:
    m = s.scalar(select(PazarApiEslesmesi).where(PazarApiEslesmesi.id == eslesme_id, PazarApiEslesmesi.organizasyon_id == organizasyon_id))
    if m is None:
        return False
    if onay:
        m.onayli, m.tur = True, ("kesin" if m.tur == "kesin" else "elle")
    else:
        s.delete(m)
    s.flush()
    return True


def eslesmeler(s: Session, organizasyon_id: int) -> list[dict]:
    return [{"id": m.id, "barkod": m.barkod, "kaynak": m.kaynak, "urun_anahtari": m.urun_anahtari, "guven": m.guven, "tur": m.tur, "onayli": m.onayli}
            for m in s.scalars(select(PazarApiEslesmesi).where(PazarApiEslesmesi.organizasyon_id == organizasyon_id).order_by(PazarApiEslesmesi.id))]


def piyasa_baglami(s: Session, organizasyon_id: int, simdi: dt.datetime | None = None, azami_yas: int = AZAMI_YAS_GUN) -> tuple[dict, dict]:
    """(barkod → piyasa özeti, uyarılar). Yalnız onaylı eşleşme, izinli kaynak, taze ve şüpheli olmayan gözlem."""
    simdi = simdi or dt.datetime.now(dt.timezone.utc)
    kaynaklar = musteriye_sunulabilir()
    uyari = {"onay_bekleyen": 0, "eski_gozlem": 0, "supheli_gozlem": 0}
    if not kaynaklar:
        return {}, uyari
    son = _son_gozlemler(s, kaynaklar)
    gruplar: dict[str, list[tuple[PazarApiGozlemi, PazarApiEslesmesi]]] = {}
    for m in s.scalars(select(PazarApiEslesmesi).where(PazarApiEslesmesi.organizasyon_id == organizasyon_id, PazarApiEslesmesi.kaynak.in_(kaynaklar))):
        if not m.onayli:
            uyari["onay_bekleyen"] += 1
            continue
        o = son.get((m.kaynak, m.urun_anahtari))
        if o is None:
            continue
        if (simdi - _utc(o.zaman)).days > azami_yas:
            uyari["eski_gozlem"] += 1
            continue
        if o.kalite != "ok":
            uyari["supheli_gozlem"] += 1
            continue
        gruplar.setdefault(m.barkod, []).append((o, m))
    sonuc = {}
    for barkod, liste in gruplar.items():
        fiyatlar = [o.fiyat for o, _ in liste]
        guven = min(m.guven for _, m in liste)
        sonuc[barkod] = {"medyan": round(statistics.median(fiyatlar), 2), "gozlem": len(fiyatlar), "kaynaklar": sorted({o.kaynak for o, _ in liste}),
                         "en_eski_gun": max((simdi - _utc(o.zaman)).days for o, _ in liste), "guven": round(guven, 2),
                         "tur": "kesin" if all(m.tur == "kesin" for _, m in liste) else "olasi/onaylı", "guvenilir": guven >= 0.75}
    return sonuc, uyari


def radar_gecmisi(s: Session, kaynak: str) -> pd.DataFrame:
    """Pazar gözlemlerini radarın beklediği tarihsel tabloya çevirir (kimlik = ürün anahtarı)."""
    if kaynak not in musteriye_sunulabilir():
        return pd.DataFrame()
    satir = [{"urun_id": o.urun_anahtari, "zaman": pd.Timestamp(_utc(o.zaman)), "fiyat": o.fiyat, "ad": o.ad or o.urun_anahtari, "marka": o.marka,
              "yaprak_kategori": o.kategori, "kampanyalar": o.kampanyalar or []}
             for o in s.scalars(select(PazarApiGozlemi).where(PazarApiGozlemi.kaynak == kaynak, PazarApiGozlemi.kalite == "ok").order_by(PazarApiGozlemi.zaman))]
    return pd.DataFrame(satir)


def radar_birlesik(s: Session, katalog_gecmisi: pd.DataFrame, izlenen: list[str], limit: int) -> dict:
    """Katalog taramaları ve izinli pazar API gözlemleri AYRI radar çalıştırmaları olarak yürür; çıktılar kaynak etiketiyle birleşir."""
    kaynaklar = [("katalog", "Katalog taraması", katalog_gecmisi)]
    kaynaklar += [(k, f"Pazar gözlemi ({k}, üçüncü taraf)", radar_gecmisi(s, k)) for k in musteriye_sunulabilir()]
    tum, durum = [], []
    for kod, etiket, g in kaynaklar:
        r = radar_motoru.radar(g, izlenen, limit=limit)
        durum.append({"kaynak": kod, "etiket": etiket, "yeterli": r["yeterli"], "mesaj": r.get("mesaj"), "eski_veri": r.get("eski_veri", False),
                      "veri_yasi_gun": r.get("veri_yasi_gun")})
        tum += [{**b, "kaynak": kod, "kaynak_etiketi": etiket} for b in r["bildirimler"]]
    tum.sort(key=lambda b: (-b["onem"], b["kaynak"], str(b["urun_id"])))
    ilk = next((d for d in durum if d["yeterli"]), None)
    return {"yeterli": any(d["yeterli"] for d in durum), "mesaj": None if ilk else durum[0]["mesaj"], "bildirimler": tum[:limit],
            "toplam_bildirim": len(tum), "kaynaklar": durum, "eski_veri": any(d["eski_veri"] for d in durum)}
