"""Çok platformlu otomatik güncelleme turu. VARSAYILAN KAPALI (`DERMAAI_SCRAPE_AUTOSYNC=true` gerekir) ve her kaynak ayrıca izin kapısından
(`izin.py`) geçer; izin doğrulanana kadar HİÇBİR istek atılmaz.

Bir tur: (1) vadesi gelen aktif kategorileri tarar, veritabanında olmayan ürün kimliklerini YENİ ÜRÜN olarak bulur; (2) güncellemesi
eskiyen teklifleri en eskiden başlayarak yeniler (artımlı: taze teklif yeniden çekilmez); (3) sonuçları tekrarsız yazar, (4) eşleştirmeyi
günceller. Sıklıklar ortamdan ayarlanır:
  DERMAAI_SCRAPE_YENILEME_SAAT (varsayılan 24) · DERMAAI_SCRAPE_<KOD>_YENILEME_SAAT · DERMAAI_SCRAPE_KATEGORI_SAAT (168)
  DERMAAI_SCRAPE_TUR_LIMITI (50 ürün/kaynak/tur) · DERMAAI_SCRAPE_KATEGORI_SAYFA (2) · DERMAAI_SCRAPE_KATEGORI_LIMITI (3 kategori/kaynak/tur)
Engel (CAPTCHA/403) ya da art arda hata kaynağı durdurur; durdurma veritabanında kalıcıdır ve yalnız elle açılır."""
from __future__ import annotations

import datetime as dt
import os
from contextlib import nullcontext
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import ayarlar
from ..db.models import PazarKategorisi, PazarTeklifi, PazarTurKaydi
from . import ADAPTORLER
from .izin import izin_durumu
from .kilit import ToplayiciMesgul, korumali_oturum, trendyol_kilidi
from .motor import KaynakDurduruldu, Toplayici

ACIK = {"1", "true", "evet"}


def _sayi(env, ad: str, varsayilan: float, alt: float = 0) -> float:
    try:
        return max(alt, float(env.get(ad, varsayilan)))
    except (TypeError, ValueError):
        return varsayilan


def yenileme_saati(kod: str, env) -> float:
    return _sayi(env, f"DERMAAI_SCRAPE_{kod.upper()}_YENILEME_SAAT", _sayi(env, "DERMAAI_SCRAPE_YENILEME_SAAT", 24.0, 1.0), 1.0)


def _utc(x):
    return x if x is None or x.tzinfo else x.replace(tzinfo=dt.timezone.utc)


def _bagimsiz_motor_engeli(env) -> str | None:
    """Canlı Trendyol kaynağı bağımsız motorsa (ya da motor erişim engeli aldıysa) uygulama içi toplayıcı istek atmaz."""
    from ..services import motor_aktarim
    a = motor_aktarim.ayarlar(env)
    if a["klasor"] and (Path(a["klasor"]) / "state" / "live" / "ACCESS_STOP").is_file():
        return "bağımsız motor erişim engeli aldı (ACCESS_STOP); toplayıcı değiştirerek aşılmaz"
    if a["acik"] and a["mod"] == "live":
        return "canlı kaynak bağımsız motor (DERMAAI_MOTOR_MOD=live); iki toplayıcı birlikte kullanılmaz"
    return None


def tur(s: Session, env=None, oturum_fabrikasi=None, simdi: dt.datetime | None = None, uyku=None, onbellek: Path | None = None) -> dict:
    from ..services import pazar_teklif as pt
    env = os.environ if env is None else env
    simdi_gercek = simdi is None
    simdi = simdi or dt.datetime.now(dt.timezone.utc)
    if str(env.get("DERMAAI_SCRAPE_AUTOSYNC", "")).lower() not in ACIK:
        return {"calisti": False, "neden": "Çok platformlu otomatik güncelleme kapalı (DERMAAI_SCRAPE_AUTOSYNC)."}
    if oturum_fabrikasi is None:
        import requests
        oturum_fabrikasi = requests.Session
    cfg = ayarlar()
    limit = int(_sayi(env, "DERMAAI_SCRAPE_TUR_LIMITI", 50, 1))
    kesif_acik = str(env.get("DERMAAI_SCRAPE_KATEGORI_KESIF", "")).lower() in ACIK
    platform_filtre = {p.strip().lower() for p in str(env.get("DERMAAI_SCRAPE_PLATFORMLAR", "")).split(",") if p.strip()}
    sonuc: dict = {"calisti": True, "kaynaklar": {}}
    for kod, adaptor in ADAPTORLER.items():
        if platform_filtre and kod not in platform_filtre:
            sonuc["kaynaklar"][kod] = {"atlandi": "kapsam dışı (DERMAAI_SCRAPE_PLATFORMLAR)"}
            continue
        izin = izin_durumu(kod, env)
        durum = pt.kaynak_durumu_yukle(s, kod)
        if not izin.canli_izinli:
            sonuc["kaynaklar"][kod] = {"atlandi": "izin yok", "eksikler": izin.eksikler}
            continue
        if durum.durduruldu:
            sonuc["kaynaklar"][kod] = {"atlandi": f"durduruldu: {durum.neden}"}
            continue
        if kod == "trendyol" and (engel := _bagimsiz_motor_engeli(env)):
            sonuc["kaynaklar"][kod] = {"atlandi": engel}
            continue
        try:
            with trendyol_kilidi(env) if kod == "trendyol" else nullcontext() as kira:
                r = {"yeni_urun_kesfi": 0, "yenilenen": 0, "hata": 0, "durduruldu": False}
                baslangic, hata_listesi = simdi, []
                with oturum_fabrikasi() as o:
                    kw = {"uyku": uyku} if uyku else {}
                    t = Toplayici(adaptor, korumali_oturum(o, kira), env, cfg.kullanici_ajani, durum, onbellek, min_aralik=cfg.istek_bekleme_min, simdi=lambda: simdi, **kw)
                    try:
                        vade = simdi - dt.timedelta(hours=_sayi(env, "DERMAAI_SCRAPE_KATEGORI_SAAT", 168.0, 1.0))
                        kategoriler = [k for k in s.scalars(select(PazarKategorisi).where(PazarKategorisi.platform == kod, PazarKategorisi.aktif.is_(True))
                                                            .order_by(PazarKategorisi.son_tarama.is_(None).desc(), PazarKategorisi.son_tarama))
                                       if k.son_tarama is None or _utc(k.son_tarama) <= vade][:int(_sayi(env, "DERMAAI_SCRAPE_KATEGORI_LIMITI", 3, 1))]
                        bilinen = set(s.scalars(select(PazarTeklifi.platform_urun_id).where(PazarTeklifi.platform == kod)))
                        yeni_url: list[str] = []
                        kesfedilen_kat = 0
                        for k in kategoriler:
                            if kesif_acik:
                                kesfedilen_kat += pt.kategorileri_kaydet(s, kod, t.kategorileri_kesfet(k.yol))["eklenen"]
                            for kart in t.kategori_tara(k.yol, int(_sayi(env, "DERMAAI_SCRAPE_KATEGORI_SAYFA", 2, 1))):
                                if kart.platform_urun_id not in bilinen and kart.url not in yeni_url:
                                    yeni_url.append(kart.url)
                            k.son_tarama = simdi
                        yeni_url = yeni_url[:limit]
                        vade_g = simdi - dt.timedelta(hours=yenileme_saati(kod, env))
                        eski = [x.url for x in s.scalars(select(PazarTeklifi).where(PazarTeklifi.platform == kod, PazarTeklifi.aktif.is_(True),
                                                                                    PazarTeklifi.son_basarili_guncelleme <= vade_g)
                                                         .order_by(PazarTeklifi.son_basarili_guncelleme).limit(max(0, limit - len(yeni_url))))]
                        gozlemler, hatalar = t.urunleri_topla(yeni_url + eski)
                        hata_listesi = [{"url": u[:300], "neden": n[:200]} for u, n in hatalar[:20]]
                        pt.kaydet(s, gozlemler)
                        r.update(yeni_urun_kesfi=len(set(yeni_url) & {g.url for g in gozlemler}), yenilenen=len(gozlemler) - len(set(yeni_url) & {g.url for g in gozlemler}),
                                 kesfedilen_kategori=kesfedilen_kat, hata=len(hatalar),
                                 kalite_ortalama=round(sum(g.kalite for g in gozlemler) / len(gozlemler), 1) if gozlemler else None,
                                 istek=t.istek_sayisi, onbellek_isabeti=t.onbellek_isabeti)
                    except KaynakDurduruldu as e:
                        r.update(durduruldu=True, neden=str(e)[:200])
                    pt.kaynak_durumu_kaydet(s, durum, simdi)
                    s.add(PazarTurKaydi(platform=kod, baslangic=baslangic, bitis=dt.datetime.now(dt.timezone.utc) if simdi_gercek else simdi,
                                        durum="durduruldu" if r["durduruldu"] else "tamamlandi", yeni_urun=r["yeni_urun_kesfi"], guncellenen=r["yenilenen"],
                                        hata_sayisi=r["hata"], istek=t.istek_sayisi, onbellek_isabeti=t.onbellek_isabeti, kalite_ortalama=r.get("kalite_ortalama"),
                                        neden=r.get("neden"), hatalar=hata_listesi or None))
                    s.flush()
                sonuc["kaynaklar"][kod] = r
        except ToplayiciMesgul as e:
            sonuc["kaynaklar"][kod] = {"atlandi": str(e)}
    if any(v.get("yeni_urun_kesfi") or v.get("yenilenen") for v in sonuc["kaynaklar"].values()):
        sonuc["eslestirme"] = pt.eslestir(s)
    return sonuc
