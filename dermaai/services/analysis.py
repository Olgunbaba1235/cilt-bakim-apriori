"""Analiz servisleri: aktif veri setini okuyup analiz/ML katmanına verir. API ve arayüz bunu çağırır.

Veri modu:
  * "gercek" (varsayılan): terfi etmiş, karantinada olmayan taramalar. Ticari analizler bunu kullanır.
  * "demo": karantinadaki eski veri. Her çıktı `mod="demo"` olarak işaretlenir ve arayüz DEMO etiketi gösterir.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, replace

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import governance
from ..analytics import advisor, ingredients, market, pricing
from ..analytics.methods import SURUMLER
from ..config import ayarlar
from ..db.models import Organizasyon, SaticiSiparisSatiri, SaticiUrunAnlik, Tarama
from ..ml import anomaly, apriori, regression, segmentation, timeseries
from ..ml.kapsam import alan_kapsami
from ..reports import builder
from . import dataset, llm_usage, plans

log = logging.getLogger(__name__)


@dataclass
class Filtre:
    bolgeler: list[str] | None = None
    kategoriler: list[str] | None = None
    markalar: list[str] | None = None
    fiyat_min: float | None = None
    fiyat_max: float | None = None
    min_degerlendirme: int | None = None

    def uygula(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return df
        m = pd.Series(True, index=df.index)
        if self.bolgeler:
            m &= df["bolge"].isin(self.bolgeler)
        if self.kategoriler:
            m &= df["yaprak_kategori"].isin(self.kategoriler)
        if self.markalar:
            m &= df["marka"].isin(self.markalar)
        if self.fiyat_min is not None:
            m &= df["fiyat"] >= self.fiyat_min
        if self.fiyat_max is not None:
            m &= df["fiyat"] <= self.fiyat_max
        if self.min_degerlendirme:
            m &= df["puan_sayisi"] >= self.min_degerlendirme
        return df[m]


def kaynak_bilgisi(s: Session, mod: str = "gercek", tarama_id: int | None = None) -> dict | None:
    t = dataset.aktif_tarama(s, mod) if tarama_id is None else s.get(Tarama, tarama_id)
    if t is None or not t.terfi or t.karantina != (mod == "demo") or (mod != "demo" and t.kaynak not in governance.gosterilebilir_tarama_kodlari()):
        return None
    return {"tarama_id": t.id, "kaynak": t.kaynak, "tarih": t.baslangic.strftime("%Y-%m-%d %H:%M") if t.baslangic else None,
            "robots_uyumlu": t.robots_uyumlu, "karantina": t.karantina, "mod": mod, "kapsama": t.kapsama,
            "tekil_urun": t.tekil_urun, "notlar": t.notlar, "kaynak_adi": (t.parametreler or {}).get("kaynak_adi"), "siralama": (t.parametreler or {}).get("siralama")}


def analiz_izi(s: Session, df: pd.DataFrame, mod: str, *yontemler: str) -> dict:
    tarama = int(df["tarama_id"].iloc[0]) if len(df) and "tarama_id" in df else None
    return {"kapsam": {"mod": mod, "urun": int(df["urun_id"].nunique()) if "urun_id" in df else len(df),
                       "kaynak": kaynak_bilgisi(s, mod, tarama)},
            "yontem_surumleri": {ad: SURUMLER[ad] for ad in yontemler}, "alan_kapsami": alan_kapsami(df)}


def _gozlem_izi(gecmis: pd.DataFrame) -> list[dict]:
    alanlar = ["tarama_id", "zaman", "kaynak", "kaynak_adi"]
    return gecmis[alanlar].drop_duplicates().sort_values("zaman").to_dict(orient="records")


def veri(s: Session, f: Filtre | None = None, organizasyon_id: int | None = None, mod: str = "gercek") -> pd.DataFrame:
    f = f or Filtre()
    org = s.get(Organizasyon, organizasyon_id) if organizasyon_id is not None else None
    p = plans.etkin(org) if org is not None else None  # deneme bittiyse AbonelikGerekli
    df = dataset.aktif_veri(s, mod=mod)
    f = _bolge_siniri(f, p, df)
    if not df.empty:
        df = df.assign(fiyat_bandi=market.fiyat_bandi(df))
    return f.uygula(df)


def _bolge_siniri(f: Filtre, plan: plans.Plan | None, df: pd.DataFrame) -> Filtre:
    """Planı tüm bölgeleri kapsamayan organizasyon için filtreyi en fazla N bölgeye indirger."""
    if plan is None or plan.bolge_tumu or df.empty:
        return f
    secim = f.bolgeler or sorted(df["bolge"].dropna().unique())
    return replace(f, bolgeler=list(secim)[: plans.BASLANGIC_BOLGE_LIMITI])


def filtreli_gecmis(s: Session, f: Filtre | None = None, organizasyon_id: int | None = None,
                    mod: str = "gercek") -> pd.DataFrame:
    """Tarihsel veri. Filtre ürünün SON durumuna uygulanır ve seçilen ürünlerin tüm geçmişi döner;
    satır bazında uygulansaydı fiyat filtresinin sınırını geçen ürün karşılaştırmadan düşerdi."""
    f = f or Filtre()
    org = s.get(Organizasyon, organizasyon_id) if organizasyon_id is not None else None
    p = plans.etkin(org) if org is not None else None
    g = dataset.fiyat_gecmisi(s, mod=mod)
    if g.empty:
        return g
    son = g.sort_values(["zaman", "tarama_id"]).drop_duplicates("urun_id", keep="last")
    secilen = _bolge_siniri(f, p, son).uygula(son)
    return g[g["urun_id"].isin(secilen["urun_id"])]


ENDEKS_GRUPLARI = ("bolge", "marka", "yaprak_kategori")


def fiyat_endeksi(s: Session, f: Filtre | None = None, organizasyon_id: int | None = None, mod: str = "gercek",
                  grup: str = "bolge") -> dict:
    if grup not in ENDEKS_GRUPLARI:
        raise ValueError("Grup bolge, marka ya da yaprak_kategori olmalı.")
    gecmis = filtreli_gecmis(s, f, organizasyon_id, mod)
    endeks = timeseries.fiyat_endeksi(gecmis, grup)
    return {**endeks, "tahmin": timeseries.endeks_tahmini(gecmis, endeks, grup),
            **analiz_izi(s, gecmis[gecmis["zaman"] == gecmis["zaman"].max()], mod, "fiyat_endeksi", "endeks_tahmini"),
            "gozlemler": _gozlem_izi(gecmis), "kapsamdaki_urun": int(gecmis["urun_id"].nunique())}


def icerik_trendi(s: Session, f: Filtre, organizasyon_id: int, mod: str, formulasyon: bool = False) -> dict:
    gecmis = filtreli_gecmis(s, f, organizasyon_id, mod)
    iz = _gozlem_izi(gecmis)[-2:]
    son = gecmis[gecmis["zaman"] == iz[-1]["zaman"]] if iz else gecmis
    return {**ingredients.trend(gecmis, formulasyon=formulasyon), **analiz_izi(s, son, mod, "icerik_trendi"), "gozlemler": iz}


def genel_bakis(df: pd.DataFrame) -> dict:
    return {
        "urun": len(df), "marka": int(df["marka"].nunique()) if len(df) else 0,
        "alt_kategori": int(df["yaprak_kategori"].nunique()) if len(df) else 0,
        "toplam_degerlendirme": float(df["puan_sayisi"].sum(min_count=1)) if len(df) else None,
        "medyan_fiyat": float(df["fiyat"].median()) if len(df) else None,
        "agirlikli_puan": market.agirlikli_puan(df) if len(df) else None,
        "bolge_ozeti": market.kategori_ozeti(df, "bolge") if len(df) else pd.DataFrame(),
    }


def kategori_analizi(df: pd.DataFrame, grup: str = "yaprak_kategori") -> dict:
    oz = market.kategori_ozeti(df, grup)
    return {"ozet": oz, "firsat": market.kategori_firsat_skoru(oz) if grup == "yaprak_kategori" else pd.DataFrame(),
            "icerik": market.icerik_yayginligi(df, "bolge"), "kampanya": pricing.kampanya_ozeti(df, "bolge")}


def urun_analizi(df: pd.DataFrame) -> dict:
    return {"firsat": market.urun_firsat_skoru(df), "anomali": anomaly.fiyat_anomalileri(df)}


def marka_analizi(df: pd.DataFrame, rakipler: list[str] | None = None) -> dict:
    return {"ozet": market.marka_ozeti(df), "rakip": market.rakip_karsilastir(df, rakipler) if rakipler else None}


def yz_analizi(s: Session, df: pd.DataFrame, organizasyon_id: int | None = None, favori_dahil: bool = False,
               min_support: float = 0.01, min_confidence: float = 0.2, k: int | None = None, mod: str = "gercek",
               f: Filtre | None = None) -> dict:
    kur, kmeta = apriori.ozellik_birlikteligi(df, min_support=min_support, min_confidence=min_confidence)
    seg, smeta = segmentation.segmentle(df, k=k)
    sonuc = {
        **analiz_izi(s, df, mod, "apriori", "segmentasyon", "regresyon", "anomali", "fiyat_endeksi", "endeks_tahmini"),
        "apriori": kur, "apriori_meta": kmeta, "segment": seg, "segment_meta": smeta,
        "regresyon": regression.degerlendir(df, favori_dahil=favori_dahil),
        "anomali": anomaly.fiyat_anomalileri(df), "cok_degiskenli_anomali": anomaly.cok_degiskenli(df),
        "zaman_serisi": fiyat_endeksi(s, f, organizasyon_id, mod),
    }
    if not sonuc["regresyon"]["yeterli"] and "ratingCount" in str(sonuc["regresyon"].get("gerekce", "")):
        sonuc["hedonik_fiyat"] = regression.hedonik_fiyat(df)       # ayrı soru (fiyat yapısı); ilgi hedefli regresyonun yerine GEÇMEZ
    if organizasyon_id is not None and mod == "gercek" and satis_yetkisi(s, organizasyon_id):
        satirlar = satici_satirlari(s, organizasyon_id)
        if not satirlar.empty:
            sonuc["sepet"], sonuc["sepet_meta"] = apriori.sepet_birlikteligi(satirlar, min_support=min_support,
                                                                               min_confidence=min_confidence)
    return sonuc


def danisman(s: Session, df: pd.DataFrame, organizasyon_id: int, kullanici_id: int | None = None, bolge: str | None = None,
             llm: bool = False, soru: str | None = None, mod: str = "gercek", oturum_http=None) -> dict:
    """Yalnız (a) ortak pazar verisi ve (b) çağıran organizasyonun KENDİ satıcı verisi kullanılır."""
    iz = analiz_izi(s, df, mod, "danisman", "rekabet", "firsat_kategori", "firsat_urun")
    kb = iz["kapsam"]["kaynak"] or {}
    kaynak = f"Tarama #{kb.get('tarama_id')} · {kb.get('tarih')}" + (" · DEMO" if mod == "demo" else "")
    liste = advisor.icgoruler(df, kaynak, bolge) if not df.empty else []
    if mod == "gercek" and satis_yetkisi(s, organizasyon_id):
        liste += advisor.satis_icgoruleri(satici_ozeti(s, organizasyon_id), "Bağlı Trendyol satıcı hesabınız")
        try:  # aksiyon motoru çıktısı (kâr, talep/stok, reklam, rakip): danışman hesap yapmaz, motoru okur
            from . import aksiyon_yonetimi, sales_actions
            rapor = aksiyon_yonetimi.filtrele(sales_actions.haftalik_aksiyon_onbellekli(s, organizasyon_id), aksiyon_yonetimi.kayitlar(s, organizasyon_id))   # ertelenen/reddedilen öneri tekrar sunulmaz
            liste += advisor.aksiyon_icgoruleri(rapor, "Satış aksiyon motoru (sizin verileriniz)")
        except Exception as e:  # plan/veri hatası danışmanı düşürmez
            log.info("danisman_aksiyon_atlandi", extra={"hata_turu": type(e).__name__})
    gercek = [i for i in liste if i.tur != "veri_eksik"]   # eksik-veri uyarıları içgörü sayılmaz
    sorular = advisor.pazar_sorulari(df, kaynak, bolge, soru) if not df.empty else []
    sonuc = {"icgoruler": liste, "pazar_sorulari": sorular, "llm": None, "llm_hata": None, "mod": mod, "veri_yok": not gercek, **iz}
    if not llm:
        return sonuc
    if not gercek:
        sonuc["llm_hata"] = "Analiz edilecek veri yok; dil modeli çağrılmadı."
        return sonuc
    cfg = ayarlar()
    org = s.scalar(select(Organizasyon).where(Organizasyon.id == organizasyon_id).with_for_update())
    llm_usage.kota_kontrol(s, org)  # plan + aylık kota; aşılırsa PlanLimitiAsildi
    if not cfg.harici_llm_acik and oturum_http is None:
        sonuc["llm_hata"] = "Harici model kapalı; kural tabanlı içgörüler gösteriliyor."
        return sonuc
    if not any(i.tur in {"ilgi", "skor", "pazar"} for i in liste):  # özel satış/aksiyon verisi dış modele gitmez
        sonuc["llm_hata"] = "Özel satış verileri yalnız yerel kurallarla işlenir."
        return sonuc
    if not cfg.llm_api_anahtari:
        sonuc["llm_hata"] = "Dil modeli yapılandırılmamış; yalnız kural tabanlı içgörüler gösteriliyor."
        llm_usage.kaydet(s, organizasyon_id, kullanici_id, cfg.llm_model, "reddedildi", hata="api anahtarı yok")
        return sonuc
    bas = time.monotonic()
    try:
        metin, kullanim = advisor.llm_ozeti(liste, cfg.llm_api_anahtari, cfg.llm_model, oturum=oturum_http, soru=soru)
        llm_usage.kaydet(s, organizasyon_id, kullanici_id, cfg.llm_model, "basarili", kullanim.get("giris"),
                         kullanim.get("cikis"), int((time.monotonic() - bas) * 1000))
        if metin:
            sonuc["llm"] = metin
        else:
            sonuc["llm_hata"] = "Modelin kanıt seçimi doğrulanamadı. Kural tabanlı içgörüler gösteriliyor."
    except Exception as e:  # yalnız hata türü kaydedilir; mesaj anahtar/müşteri verisi içerebilir
        log.warning("llm_hatasi", extra={"organizasyon_id": organizasyon_id, "hata_turu": type(e).__name__})
        llm_usage.kaydet(s, organizasyon_id, kullanici_id, cfg.llm_model, "hata",
                         sure_ms=int((time.monotonic() - bas) * 1000), hata=type(e).__name__)
        sonuc["llm_hata"] = "Dil modeli şu an yanıt vermiyor; kural tabanlı içgörüler gösteriliyor."
    return sonuc


def fiyat_takibi(s: Session, f: Filtre | None = None, mod: str = "gercek", organizasyon_id: int | None = None) -> dict:
    g = filtreli_gecmis(s, f, organizasyon_id, mod)
    gozlemler = _gozlem_izi(g)[-2:]
    kaynak_degisti = len({(i["kaynak"], i["kaynak_adi"]) for i in gozlemler}) > 1
    degisim = pd.DataFrame() if kaynak_degisti else pricing.fiyat_degisimleri(g)
    return {"gecmis": g, "degisim": degisim,
            "degisim_anomalisi": anomaly.degisim_anomalileri(degisim) if not degisim.empty else pd.DataFrame(),
            "tarama_sayisi": int(g["tarama_id"].nunique()) if not g.empty else 0,
            "gozlemler": gozlemler, "gerekce": "Son iki gözlem farklı kaynaklardan geliyor." if kaynak_degisti else None,
            **analiz_izi(s, g[g["zaman"] == g["zaman"].max()], mod, "anomali")}


def satis_yetkisi(s: Session, organizasyon_id: int) -> bool:
    return plans.ozellik_var_mi(s.get(Organizasyon, organizasyon_id), "satici_api")


def satis_raporu(s: Session, organizasyon_id: int) -> dict:
    """Satış analitiği ve kendi katalog fiyat geçmişi. Plan satıcı API'sini kapsamıyorsa PlanLimitiAsildi."""
    plans.ozellik_gerekli(s.get(Organizasyon, organizasyon_id), "satici_api",
                          "Satış analitiği Professional ve Enterprise planlarda vardır.")
    return {"urunler": satici_ozeti(s, organizasyon_id), "gunluk": satis_zaman_serisi(s, organizasyon_id),
            **satici_fiyat_gecmisi(s, organizasyon_id)}


def satici_fiyat_gecmisi(s: Session, organizasyon_id: int) -> dict:
    """Satıcının KENDİ kataloğu: son iki ürün senkronu arasındaki fiyat değişimi ve marka/kategori özeti."""
    U = SaticiUrunAnlik
    r = s.execute(select(U.tarama_id, U.zaman, U.barkod, U.urun_adi, U.marka, U.kategori, U.satis_fiyati)
                  .where(U.organizasyon_id == organizasyon_id))
    d = pd.DataFrame(r.fetchall(), columns=list(r.keys()))
    if d.empty:
        return {"fiyat_degisimi": pd.DataFrame(), "marka_ozeti": pd.DataFrame(), "kategori_ozeti": pd.DataFrame(),
                "senkron_sayisi": 0}
    d["satis_fiyati"] = pd.to_numeric(d["satis_fiyati"], errors="coerce")
    idler = d.sort_values(["zaman", "tarama_id"])["tarama_id"].unique()
    son = d[d["tarama_id"] == idler[-1]]

    def _ozet(kolon):
        return (son.groupby(kolon, dropna=False).agg(urun=("barkod", "count"), medyan_fiyat=("satis_fiyati", "median"))
                .reset_index().sort_values("urun", ascending=False))

    degisim = pd.DataFrame()
    if len(idler) >= 2:
        once = d[d["tarama_id"] == idler[-2]][["barkod", "satis_fiyati"]].rename(columns={"satis_fiyati": "onceki_fiyat"})
        m = son.merge(once, on="barkod").rename(columns={"satis_fiyati": "fiyat"})
        m = m[(m["onceki_fiyat"] > 0) & m["fiyat"].notna() & (m["fiyat"] != m["onceki_fiyat"])]
        degisim = (m.assign(fiyat_degisim_yuzde=((m["fiyat"] / m["onceki_fiyat"] - 1) * 100).round(2))
                   [["barkod", "urun_adi", "marka", "kategori", "onceki_fiyat", "fiyat", "fiyat_degisim_yuzde"]])
    return {"fiyat_degisimi": degisim, "marka_ozeti": _ozet("marka"), "kategori_ozeti": _ozet("kategori"),
            "senkron_sayisi": len(idler)}


def satici_satirlari(s: Session, organizasyon_id: int) -> pd.DataFrame:
    r = s.execute(select(SaticiSiparisSatiri.siparis_no, SaticiSiparisSatiri.siparis_tarihi, SaticiSiparisSatiri.durum,
                         SaticiSiparisSatiri.urun_icerik_id, SaticiSiparisSatiri.barkod, SaticiSiparisSatiri.urun_adi,
                         SaticiSiparisSatiri.adet, SaticiSiparisSatiri.birim_fiyat, SaticiSiparisSatiri.satir_tutari)
                  .where(SaticiSiparisSatiri.organizasyon_id == organizasyon_id))
    return pd.DataFrame(r.fetchall(), columns=list(r.keys()))


# "unpacked": paket bölünmüş, satırlar yeni paketlerde yeniden gelir; sayılırsa ciro iki kez yazılır
IPTAL_DURUMLARI = {"cancelled", "unsupplied", "returned", "undelivered", "unpacked"}


def satici_ozeti(s: Session, organizasyon_id: int) -> pd.DataFrame:
    """GERÇEK satış: yalnız bu organizasyonun kendi sipariş satırları. İptal/iade hariç."""
    d = satici_satirlari(s, organizasyon_id)
    if d.empty:
        return d
    d = d[~d["durum"].fillna("").str.lower().isin(IPTAL_DURUMLARI)]
    return (d.groupby(["urun_icerik_id", "urun_adi"], dropna=False)
            .agg(siparis=("siparis_no", "nunique"), adet=("adet", "sum"), ciro=("satir_tutari", "sum"))
            .reset_index().sort_values("ciro", ascending=False))


def satis_zaman_serisi(s: Session, organizasyon_id: int) -> pd.DataFrame:
    d = satici_satirlari(s, organizasyon_id)
    if d.empty or d["siparis_tarihi"].isna().all():
        return pd.DataFrame(columns=["gun", "siparis", "adet", "ciro"])
    d = d[~d["durum"].fillna("").str.lower().isin(IPTAL_DURUMLARI)].dropna(subset=["siparis_tarihi"])
    d["gun"] = pd.to_datetime(d["siparis_tarihi"], utc=True).dt.date
    return d.groupby("gun").agg(siparis=("siparis_no", "nunique"), adet=("adet", "sum"), ciro=("satir_tutari", "sum")).reset_index()


def rapor(s: Session, df: pd.DataFrame, bicim: str, kapsam: str, organizasyon_id: int | None = None, mod: str = "gercek",
          aksiyonlar: pd.DataFrame | None = None) -> bytes:
    kb = kaynak_bilgisi(s, mod) or {}
    org = s.get(Organizasyon, organizasyon_id) if organizasyon_id is not None else None
    kurulus = org.ad if org else None
    if mod == "demo":
        kapsam = f"DEMO VERİ · {kapsam}"
    if bicim == "xlsx":
        return builder.excel_raporu(df, kb, kapsam, kurulus=kurulus, aksiyonlar=aksiyonlar)
    if bicim == "pdf":
        if organizasyon_id is not None:
            plans.ozellik_gerekli(org, "pdf_rapor",
                                  "PDF rapor Professional ve Enterprise planlarda vardır.")
        return builder.pdf_raporu(df, kb, kapsam, icgoruler=advisor.icgoruler(df, f"Tarama #{kb.get('tarama_id')}"), kurulus=kurulus)
    raise ValueError("Biçim xlsx ya da pdf olmalı.")
