"""Çok platformlu pazar verisinin kalıcılığı: ürün/teklif ayrı tablolar, değişimde fiyat geçmişi, eşleştirme, kaynak durumu, karşılaştırma.

Her şey platform düzeyindedir (tenant verisi değil). Satış adedi/ciro tutulmaz. Eşleşmesi onaylanmamış/olası teklifler karşılaştırmada
yalnız istenirse ve etiketli gösterilir."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import PazarFiyatGecmisi, PazarKategorisi, PazarKaynakDurumu, PazarTeklifi, PazarUrunu
from ..scraping import ADAPTORLER, PLATFORM_ADLARI
from ..scraping.eslestirme import Aday, kumele
from ..scraping.izin import izin_durumu
from ..scraping.model import UrunGozlemi
from ..scraping.motor import KaynakDurumu

GUVENILIR = ("otomatik", "onaylandi")


def _utc(x: dt.datetime | None) -> dt.datetime | None:
    return x if x is None or x.tzinfo else x.replace(tzinfo=dt.timezone.utc)


def _zaman(g: UrunGozlemi) -> dt.datetime:
    return dt.datetime.fromisoformat(g.zaman)


# ------------------------------------------------------------------ kaynak durumu (durdurma anahtarı)
def kaynak_durumu_yukle(s: Session, kod: str) -> KaynakDurumu:
    r = s.get(PazarKaynakDurumu, kod)
    return KaynakDurumu(kod, bool(r and r.durduruldu), r.neden if r else None, r.ardisik_hata if r else 0, _utc(r.son_basarili) if r else None)


def kaynak_durumu_kaydet(s: Session, d: KaynakDurumu, simdi: dt.datetime | None = None) -> None:
    r = s.get(PazarKaynakDurumu, d.kaynak)
    if r is None:
        r = PazarKaynakDurumu(kaynak=d.kaynak)
        s.add(r)
    r.durduruldu, r.neden, r.ardisik_hata, r.son_basarili = d.durduruldu, (d.neden or None), d.ardisik_hata, d.son_basarili
    r.guncelleme = simdi or dt.datetime.now(dt.timezone.utc)
    s.flush()


def kaynagi_yeniden_ac(s: Session, kod: str) -> None:
    """Yalnız elle (CLI/yönetici): engel nedeni giderilip izin yeniden doğrulandıktan sonra çağrılır."""
    kaynak_durumu_kaydet(s, KaynakDurumu(kod, False, None, 0, kaynak_durumu_yukle(s, kod).son_basarili))


# ------------------------------------------------------------------ kayıt (tekrarsız, artımlı)
def _son_fiyat_satiri(s: Session, teklif_id: int) -> PazarFiyatGecmisi | None:
    return s.scalar(select(PazarFiyatGecmisi).where(PazarFiyatGecmisi.teklif_id == teklif_id).order_by(PazarFiyatGecmisi.id.desc()).limit(1))


def kaydet(s: Session, gozlemler: list[UrunGozlemi]) -> dict:
    """Gözlemleri yazar. Teklif (platform, platform_urun_id) ile tekilleştirilir; fiyat/stok/puan DEĞİŞMEDİYSE geçmişe satır eklenmez,
    yalnız `son_gorulme` ilerler. Kimlik alanları yalnız yeni değer doluysa güncellenir (eksik veri mevcut bilgiyi silmez)."""
    sonuc = {"yeni_teklif": 0, "guncellenen": 0, "yeni_fiyat_satiri": 0, "degismeyen": 0}
    for g in gozlemler:
        z = _zaman(g)
        t = s.scalar(select(PazarTeklifi).where(PazarTeklifi.platform == g.platform, PazarTeklifi.platform_urun_id == g.platform_urun_id))
        if t is None:
            t = PazarTeklifi(platform=g.platform, platform_urun_id=g.platform_urun_id, url=g.url, eslesme_durumu="yok", ilk_gorulme=z, son_gorulme=z,
                             son_basarili_guncelleme=z, kalite=g.kalite)
            s.add(t)
            sonuc["yeni_teklif"] += 1
        else:
            sonuc["guncellenen"] += 1
        for alan in ("ad", "marka", "barkod", "miktar_metni", "kategori_yolu", "inci", "satici_adi", "satici_puani"):
            if (v := getattr(g, alan)):
                setattr(t, alan, v)
        oz = dict(t.ozellikler or {})
        if g.ozellikler:
            oz.update(g.ozellikler)
        if g.satici_teklifleri:
            oz["__satici_teklifleri"] = g.satici_teklifleri
        if g.yorum_ozeti:
            oz["__yorum_ozeti"] = g.yorum_ozeti
        if oz:
            t.ozellikler = oz
        t.url, t.aktif, t.kalite = g.url, True, g.kalite
        t.son_gorulme = t.son_basarili_guncelleme = z
        s.flush()
        son = _son_fiyat_satiri(s, t.id)
        yeni = (g.fiyat, g.onceki_fiyat, g.stok_durumu, g.puan, g.degerlendirme_sayisi)
        if son is None or (son.fiyat, son.onceki_fiyat, son.stok_durumu, son.puan, son.degerlendirme_sayisi) != yeni:
            s.add(PazarFiyatGecmisi(teklif_id=t.id, zaman=z, fiyat=g.fiyat, onceki_fiyat=g.onceki_fiyat, indirim_orani=g.indirim_orani,
                                    stok_durumu=g.stok_durumu, puan=g.puan, degerlendirme_sayisi=g.degerlendirme_sayisi, kalite=g.kalite,
                                    kaynak_ozet=g.kaynak_ozet))
            sonuc["yeni_fiyat_satiri"] += 1
        else:
            sonuc["degismeyen"] += 1
    s.flush()
    return sonuc


# ------------------------------------------------------------------ eşleştirme
def eslestir(s: Session) -> dict:
    """Aktif tekliflerden kanonik ürün kümeleri üretir. Elle onaylanan/reddedilen kararlar korunur; ürün kimlikleri yeniden çalıştırmada kararlıdır."""
    teklifler = list(s.scalars(select(PazarTeklifi).where(PazarTeklifi.aktif.is_(True), PazarTeklifi.eslesme_durumu != "reddedildi")))
    by_key = {(t.platform, t.platform_urun_id): t for t in teklifler}
    adaylar = [Aday((t.platform, t.platform_urun_id), t.ad, t.marka, t.barkod, t.miktar_metni, list(t.kategori_yolu or []), t.kalite) for t in teklifler]
    kumeler = kumele(adaylar)
    uyeler: set[tuple] = set()
    sayi = {"kume": len(kumeler), "otomatik": 0, "onay_bekler": 0, "yeni_urun": 0}
    for k in kumeler:
        ts = [by_key[a] for a in k["uyeler"]]
        uyeler.update(k["uyeler"])
        kok = next((t.urun_id for t in ts if t.eslesme_durumu == "onaylandi" and t.urun_id), None) or next((t.urun_id for t in ts if t.urun_id), None)
        en = max(ts, key=lambda t: (t.kalite, bool(t.barkod)))
        urun = s.get(PazarUrunu, kok) if kok else None
        if urun is None:
            urun = PazarUrunu(ad=en.ad or "", marka=en.marka, barkod=next((t.barkod for t in ts if t.barkod), None), miktar_metni=en.miktar_metni,
                              kategori_yolu=list(en.kategori_yolu or []))
            s.add(urun)
            s.flush()
            sayi["yeni_urun"] += 1
        for t in ts:
            t.urun_id = urun.id
            if t.eslesme_durumu != "onaylandi":
                t.eslesme_durumu, t.eslesme_guveni, t.eslesme_yontemi = k["durum"], k["guven"], k["yontem"]
                t.eslesme_gerekce = k["gerekce"] + k["uyarilar"]
        sayi[k["durum"]] += 1
    for key, t in by_key.items():
        if key not in uyeler and t.eslesme_durumu != "onaylandi":
            t.urun_id, t.eslesme_durumu, t.eslesme_guveni, t.eslesme_yontemi, t.eslesme_gerekce = None, "yok", None, None, None
    s.flush()
    return sayi


def karar_ver(s: Session, teklif_id: int, onayla: bool) -> PazarTeklifi:
    """Platform işletmecisi kararı (CLI). Onay mevcut kanonik ürüne bağlı kalır; ret bağı koparır ve teklif yeniden eşleştirmeye girmez."""
    t = s.get(PazarTeklifi, teklif_id)
    if t is None:
        raise KeyError(teklif_id)
    if onayla and t.urun_id is None:
        raise ValueError("Onaylanacak bir eşleşme önerisi yok.")
    t.eslesme_durumu = "onaylandi" if onayla else "reddedildi"
    if not onayla:
        t.urun_id = None
    s.flush()
    return t


# ------------------------------------------------------------------ okuma
def _son_fiyatlar(s: Session, teklif_idleri: list[int]) -> dict[int, PazarFiyatGecmisi]:
    if not teklif_idleri:
        return {}
    idler = select(func.max(PazarFiyatGecmisi.id)).where(PazarFiyatGecmisi.teklif_id.in_(teklif_idleri)).group_by(PazarFiyatGecmisi.teklif_id)
    return {r.teklif_id: r for r in s.scalars(select(PazarFiyatGecmisi).where(PazarFiyatGecmisi.id.in_(idler)))}


def _katalog_kimligi(pid: str, vid: str | None) -> int:
    from .motor_aktarim import katalog_urun_id
    return katalog_urun_id(pid, vid)


def _teklif_sozlugu(t: PazarTeklifi, f: PazarFiyatGecmisi | None) -> dict:
    oz = dict(t.ozellikler or {})
    teklifler = oz.pop("__satici_teklifleri", None) or []
    yorum_ozeti = oz.pop("__yorum_ozeti", None)
    motor = oz.pop("__motor", None) or {}
    return {"teklif_id": t.id, "varyant_id": motor.get("varyant_id"), "veri_kaynagi": motor.get("kaynak"), "yorum_sayisi": motor.get("yorum_sayisi"),
            "gorsel_url": motor.get("gorsel_url"),
            "katalog_urun_id": (_katalog_kimligi(str(t.platform_urun_id).split(":")[0], motor.get("varyant_id"))
                                if motor and motor.get("kaynak") != "synthetic" and f is not None and f.fiyat is not None else None), "platform": t.platform, "platform_adi": PLATFORM_ADLARI.get(t.platform, t.platform), "url": t.url, "ad": t.ad,
            "marka": t.marka, "satici": t.satici_adi, "satici_puani": t.satici_puani, "satici_teklifleri": teklifler,
            "yorum_ozeti": yorum_ozeti, "ozellikler": oz, "miktar_metni": t.miktar_metni, "kategori_yolu": list(t.kategori_yolu or []),
            "fiyat": f.fiyat if f else None, "onceki_fiyat": f.onceki_fiyat if f else None,
            "indirim_orani": f.indirim_orani if f else None, "stok": f.stok_durumu if f else None, "puan": f.puan if f else None,
            "degerlendirme_sayisi": f.degerlendirme_sayisi if f else None, "kalite": t.kalite, "son_guncelleme": _utc(t.son_basarili_guncelleme).isoformat(),
            "eslesme": {"durum": t.eslesme_durumu, "guven": t.eslesme_guveni, "yontem": t.eslesme_yontemi}}


def platform_karsilastirma(s: Session, platformlar: list[str] | None = None, olasi_dahil: bool = False, limit: int = 100) -> dict:
    """Aynı ürünün platformlardaki güncel fiyatları. Varsayılan: yalnız otomatik/onaylı eşleşmeler. En az iki platformda fiyatı olan ürünler."""
    durumlar = GUVENILIR + (("onay_bekler",) if olasi_dahil else ())
    sorgu = select(PazarTeklifi).where(PazarTeklifi.aktif.is_(True), PazarTeklifi.urun_id.is_not(None), PazarTeklifi.eslesme_durumu.in_(durumlar))
    if platformlar:
        sorgu = sorgu.where(PazarTeklifi.platform.in_(platformlar))
    teklifler = list(s.scalars(sorgu))
    fiyatlar = _son_fiyatlar(s, [t.id for t in teklifler])
    gruplar: dict[int, list[dict]] = {}
    for t in teklifler:
        d = _teklif_sozlugu(t, fiyatlar.get(t.id))
        if d["fiyat"] is not None and d["stok"] != "tukendi":
            gruplar.setdefault(t.urun_id, []).append(d)
    satirlar = []
    for urun_id, ts in gruplar.items():
        if len({x["platform"] for x in ts}) < 2:
            continue
        ucuz, pahali = min(ts, key=lambda x: x["fiyat"]), max(ts, key=lambda x: x["fiyat"])
        u = s.get(PazarUrunu, urun_id)
        satirlar.append({"urun_id": urun_id, "ad": u.ad, "marka": u.marka, "miktar": u.miktar_metni, "teklifler": sorted(ts, key=lambda x: x["fiyat"]),
                         "en_ucuz": ucuz["platform"], "fark_tl": round(pahali["fiyat"] - ucuz["fiyat"], 2),
                         "fark_yuzde": round((pahali["fiyat"] - ucuz["fiyat"]) / ucuz["fiyat"] * 100, 1),
                         "olasi_eslesme_iceriyor": any(x["eslesme"]["durum"] == "onay_bekler" for x in ts)})
    satirlar.sort(key=lambda r: -r["fark_yuzde"])
    return {"urun_sayisi": len(satirlar), "satirlar": satirlar[:limit], "yalniz_guvenilir_eslesme": not olasi_dahil,
            "not": "Stokta olmayan ve fiyatı bilinmeyen teklifler dışlanır. Satış adedi/ciro bu kaynaklarda gözlenmez ve gösterilmez."}


def fiyat_gecmisi(s: Session, teklif_id: int) -> list[dict]:
    return [{"zaman": _utc(r.zaman).isoformat(), "fiyat": r.fiyat, "onceki_fiyat": r.onceki_fiyat, "indirim_orani": r.indirim_orani, "stok": r.stok_durumu,
             "puan": r.puan, "degerlendirme_sayisi": r.degerlendirme_sayisi}
            for r in s.scalars(select(PazarFiyatGecmisi).where(PazarFiyatGecmisi.teklif_id == teklif_id).order_by(PazarFiyatGecmisi.zaman, PazarFiyatGecmisi.id))]


def katalog(s: Session, platform: str | None = None, arama: str | None = None, limit: int = 50, offset: int = 0) -> dict:
    sorgu = select(PazarTeklifi).where(PazarTeklifi.aktif.is_(True))
    if platform:
        sorgu = sorgu.where(PazarTeklifi.platform == platform)
    if arama:
        sorgu = sorgu.where(PazarTeklifi.ad.ilike(f"%{arama}%") | PazarTeklifi.marka.ilike(f"%{arama}%"))
    toplam = s.scalar(select(func.count()).select_from(sorgu.subquery()))
    ts = list(s.scalars(sorgu.order_by(PazarTeklifi.id).limit(max(1, min(limit, 200))).offset(max(0, offset))))
    f = _son_fiyatlar(s, [t.id for t in ts])
    return {"toplam": toplam, "satirlar": [_teklif_sozlugu(t, f.get(t.id)) for t in ts]}


def platform_ozeti(s: Session, env=None) -> list[dict]:
    """Kaynak başına: teklif sayısı, ortalama veri kalitesi, son başarılı güncelleme, durdurma durumu ve canlı izin durumu."""
    sonuc = []
    for kod, a in ADAPTORLER.items():
        n, kalite, son = s.execute(select(func.count(), func.avg(PazarTeklifi.kalite), func.max(PazarTeklifi.son_basarili_guncelleme))
                                   .where(PazarTeklifi.platform == kod, PazarTeklifi.aktif.is_(True))).one()
        esli = s.scalar(select(func.count()).where(PazarTeklifi.platform == kod, PazarTeklifi.eslesme_durumu.in_(GUVENILIR))) or 0
        d, izin = kaynak_durumu_yukle(s, kod), izin_durumu(kod, env)
        sonuc.append({"kod": kod, "ad": a.ad, "teklif_sayisi": n, "eslesen_teklif": esli, "ortalama_kalite": round(kalite, 1) if kalite is not None else None,
                      "son_basarili_guncelleme": _utc(son).isoformat() if son else None, "durduruldu": d.durduruldu, "durdurma_nedeni": d.neden,
                      "canli_izinli": izin.canli_izinli, "izin_eksikleri": izin.eksikler, "robots": izin.robots_notu, "kosullar": izin.kosullar_notu,
                      "veri_turu": "kayitli_ornek_veya_izinli_dosya" if not izin.canli_izinli else "canli_izinli"})
    return sonuc


def kategori_ekle(s: Session, platform: str, yol: str, ad: str, grup: str | None = None, kaynak: str = "elle") -> PazarKategorisi:
    if platform not in ADAPTORLER:
        raise ValueError(f"Bilinmeyen platform: {platform}")
    k = s.scalar(select(PazarKategorisi).where(PazarKategorisi.platform == platform, PazarKategorisi.yol == yol))
    if k is None:
        k = PazarKategorisi(platform=platform, yol=yol, ad=ad, grup=grup, kaynak=kaynak)
        s.add(k)
    else:
        k.ad, k.grup, k.aktif = ad, grup or k.grup, True
    s.flush()
    return k


def kategorileri_kaydet(s: Session, platform: str, adaylar) -> dict:
    """Keşfedilen kategori ve alt kategorileri tekrarsız kaydeder (`kaynak='kesif'`)."""
    if platform not in ADAPTORLER:
        raise ValueError(f"Bilinmeyen platform: {platform}")
    eklenen = mevcut = 0
    for a in adaylar:
        k = s.scalar(select(PazarKategorisi).where(PazarKategorisi.platform == platform, PazarKategorisi.yol == a.yol))
        if k is None:
            s.add(PazarKategorisi(platform=platform, yol=a.yol, ad=a.ad[:200], grup=(a.grup or None), kaynak="kesif"))
            eklenen += 1
        else:
            mevcut += 1
    s.flush()
    return {"eklenen": eklenen, "mevcut": mevcut}


def kategoriler(s: Session, platform: str | None = None) -> list[dict]:
    q = select(PazarKategorisi).where(PazarKategorisi.aktif.is_(True))
    if platform:
        q = q.where(PazarKategorisi.platform == platform)
    return [{"id": k.id, "platform": k.platform, "yol": k.yol, "ad": k.ad, "grup": k.grup, "kaynak": k.kaynak,
             "son_tarama": _utc(k.son_tarama).isoformat() if k.son_tarama else None}
            for k in s.scalars(q.order_by(PazarKategorisi.platform, PazarKategorisi.ad))]


def kataloga_aktar(s: Session, platform: str = "trendyol", kaynak_adi: str = "Trendyol Web Toplayıcı",
                   lisans: str = "izinli", cfg=None, karantina: bool = False, zaman: dt.datetime | None = None):
    """`market_offers` + son `market_offer_prices` kayıtlarını standart DermaAI analiz kataloğuna (`Tarama`/`Urun`/`UrunAnlik`)
    aktarır. Yalnız sayısal Trendyol ürün kimlikleri alınır; kalite ve terfi kapıları aynen uygulanır."""
    from dataclasses import replace
    from urllib.parse import urlsplit
    from ..collectors.trendyol_public import TaramaSonucu
    from ..config import ayarlar
    from . import ingestion
    if platform != "trendyol":
        raise ValueError("Katalog aktarımı şu an yalnız Trendyol için etkindir.")
    from . import motor_aktarim
    tum = list(s.scalars(select(PazarTeklifi).where(PazarTeklifi.platform == platform, PazarTeklifi.aktif.is_(True)).order_by(PazarTeklifi.id)))
    # Sentetik motor çıktısı gerçek analiz kataloğuna ASLA aktarılmaz.
    ts = [t for t in tum if ((t.ozellikler or {}).get("__motor") or {}).get("kaynak") != "synthetic"]
    fiyatlar = _son_fiyatlar(s, [t.id for t in ts])
    simdi = (zaman or dt.datetime.now(dt.timezone.utc)).replace(microsecond=0).isoformat()
    kayitlar, dislanan = [], {"fiyatsiz": 0}
    for sira, t in enumerate(ts, start=1):
        pid = str(t.platform_urun_id).split(":")[0]
        if not pid.isdigit():
            continue
        motor = (t.ozellikler or {}).get("__motor")
        if motor and (fiyatlar.get(t.id) is None or fiyatlar[t.id].fiyat is None):
            dislanan["fiyatsiz"] += 1                      # ürün düzeyi fiyatı olmayan (çok satıcılı / TRY dışı) varyant: fiyat uydurulmaz, kataloğa girmez
            continue
        f = fiyatlar.get(t.id)
        if f is None:
            continue
        oz = dict(t.ozellikler or {})
        teklifler = oz.pop("__satici_teklifleri", None) or []
        yorum_ozeti = oz.pop("__yorum_ozeti", None)
        oz.pop("__motor", None)
        yol = list(t.kategori_yolu or [])
        yaprak = yol[-1] if yol else None
        urun = {
            "id": motor_aktarim.katalog_urun_id(pid, motor.get("varyant_id")) if motor else int(pid), "name": t.ad, "brand": t.marka,
            "category": {"name": yaprak} if yaprak else {},
            "price": {"discountedPrice": f.fiyat, "originalPrice": f.onceki_fiyat or f.fiyat},
            "ratingScore": {"averageRating": f.puan, "totalCount": f.degerlendirme_sayisi} if f.puan is not None or f.degerlendirme_sayisi is not None else None,
            "url": urlsplit(t.url).path if t.url else None,
            "productCardAttributes": {"attributes": [{"attributeName": k, "attributeValueName": str(v)} for k, v in oz.items()]
                                          + ([{"attributeName": "Varyant", "attributeValueName": str(motor["varyant_id"])}] if motor and motor.get("varyant_id") else [])},
            **({"groupId": int(pid)} if motor else {}),
            "kategori_yolu": yol or None, "satici": t.satici_adi, "teklifler": teklifler or None, "yorum_ozeti": yorum_ozeti,
        }
        kayit = {"zaman": _utc(f.zaman).isoformat(), "kaynak_url": t.url, "siralama": "toplayici", "kategori": yaprak, "sira": sira, "reklam": False, "urun": urun}
        if t.inci:
            kayit["inci_beyan"] = [x.strip() for x in t.inci.split(",") if x.strip()]
        kayitlar.append(kayit)
    sonuc = TaramaSonucu(kaynak="trendyol_scraper", baslangic=simdi, bitis=simdi, durum="success" if kayitlar else "failed",
                         robots_uyumlu=True, planlanan_sayfa=max(1, len(kayitlar)), basarili_sayfa=len(kayitlar), kayit_sayisi=len(kayitlar),
                         parametreler={"kaynak_adi": kaynak_adi, "lisans": lisans, "platform": platform, "dislanan": dislanan})
    ayar = cfg or ayarlar()
    tarama = ingestion.taramayi_kaydet(s, sonuc, kayitlar, cfg=ayar, karantina=karantina, notlar=f"Trendyol toplayıcı aktarımı ({lisans})")
    if tarama.terfi and not tarama.karantina:
        from .commercial import alarmlari_degerlendir      # kuruluş alarmları (ürün/varyant kimliğiyle) yeni terfi eden taramada otomatik değerlendirilir
        alarmlari_degerlendir(s, tarama)
    return tarama


def kontrol_merkezi(s: Session, kod: str = "trendyol", env=None, simdi: dt.datetime | None = None) -> dict:
    """Veri kaynağı kontrol merkezi özeti: kapsam, gözlem sayıları, zamanlayıcı ayarı, tur ve hata geçmişi. Salt okunur; canlı istek atmaz.
    Sayılar yalnız veritabanındaki kayıtlardır; kayıt yoksa 0/None döner (uydurulmaz)."""
    import os
    from ..db.models import PazarTurKaydi
    from ..scraping.zamanlayici import ACIK, yenileme_saati
    env = os.environ if env is None else env
    simdi = simdi or dt.datetime.now(dt.timezone.utc)

    def say(*kosul):
        return s.scalar(select(func.count()).select_from(PazarTeklifi).where(PazarTeklifi.platform == kod, *kosul)) or 0
    g1, g7 = simdi - dt.timedelta(hours=24), simdi - dt.timedelta(days=7)
    turlar = list(s.scalars(select(PazarTurKaydi).where(PazarTurKaydi.platform == kod).order_by(PazarTurKaydi.id.desc()).limit(20)))
    toplam_istek = s.scalar(select(func.coalesce(func.sum(PazarTurKaydi.istek), 0)).where(PazarTurKaydi.platform == kod, PazarTurKaydi.baslangic >= g1)) or 0
    from sqlalchemy import inspect
    from . import motor_aktarim
    motor_durumu = motor_aktarim.durum(s, env) if kod == "trendyol" and inspect(s.get_bind()).has_table("market_import_batches") else None
    kats = []
    for k in s.scalars(select(PazarKategorisi).where(PazarKategorisi.platform == kod).order_by(PazarKategorisi.ad)):
        kats.append({"yol": k.yol, "ad": k.ad, "grup": k.grup, "aktif": k.aktif, "kaynak": k.kaynak, "son_tarama": _utc(k.son_tarama).isoformat() if k.son_tarama else None})
    return {
        "toplam_teklif": say(PazarTeklifi.aktif.is_(True)), "yeni_24s": say(PazarTeklifi.ilk_gorulme >= g1), "yeni_7g": say(PazarTeklifi.ilk_gorulme >= g7),
        "guncellenen_24s": say(PazarTeklifi.son_basarili_guncelleme >= g1, PazarTeklifi.ilk_gorulme < g1), "istek_24s": int(toplam_istek),
        "aktif_kategori": sum(1 for k in kats if k["aktif"]), "taranmamis_kategori": sum(1 for k in kats if k["aktif"] and k["son_tarama"] is None), "kategoriler": kats,
        "zamanlayici": {"acik": str(env.get("DERMAAI_SCRAPE_AUTOSYNC", "")).lower() in ACIK, "yenileme_saat": yenileme_saati(kod, env),
                        "kategori_saat": float(env.get("DERMAAI_SCRAPE_KATEGORI_SAAT", 168) or 168), "tur_limiti": int(float(env.get("DERMAAI_SCRAPE_TUR_LIMITI", 50) or 50)),
                        "not": "Hedef sıklıklar yapılandırılabilir; gerçek çalışma izin, kapasite ve istek sınırlarına bağlıdır."},
        "turlar": [{"id": t.id, "baslangic": _utc(t.baslangic).isoformat(), "bitis": _utc(t.bitis).isoformat(), "durum": t.durum, "yeni_urun": t.yeni_urun,
                    "guncellenen": t.guncellenen, "hata_sayisi": t.hata_sayisi, "istek": t.istek, "onbellek_isabeti": t.onbellek_isabeti,
                    "kalite_ortalama": t.kalite_ortalama, "neden": t.neden} for t in turlar],
        "motor": motor_durumu,
        "hata_gecmisi": [{"zaman": _utc(t.baslangic).isoformat(), "tur_id": t.id, **h} for t in turlar for h in (t.hatalar or [])][:30],
    }
