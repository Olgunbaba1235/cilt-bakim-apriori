"""Toplama orkestrasyonu: kamu taraması, eski veri aktarımı, satıcı API senkronu, günlük güncelleme."""
from __future__ import annotations

import datetime as dt

import pandas as pd

import requests
from cryptography.fernet import InvalidToken
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import governance
from ..collectors import trendyol_public
from ..scraping.izin import izin_durumu
from ..collectors.trendyol_public import TaramaHatasi, TaramaSonucu
from ..scraping.kilit import ToplayiciMesgul, korumali_oturum, trendyol_kilidi
from ..collectors.trendyol_seller import (SaticiApiHatasi, SaticiKimligi, TrendyolSaticiIstemcisi,
                                          satici_id_dogrula)
from ..config import Ayarlar, ayarlar
from ..db.session import oturum as db_oturumu, tenant_bagla
from ..db.models import (Organizasyon, SaticiBaglantisi, SaticiSiparisSatiri, SaticiUrunAnlik, Tarama,
                         TaramaHatasiKaydi)
from . import plans
from .commercial import alarmlari_degerlendir
from .ingestion import taramayi_kaydet
from .security import sifre_coz, sifrele


class ToplamaDevreDisi(Exception):
    pass


# Bu toplayıcı ham ürün kartını saklar; aşağıdaki alanların TAMAMI izin kapsamında değilse çalışmaz.
KAMU_TOPLAYICI_ALANLARI = ("urun_adi", "marka", "kategori", "baglanti", "fiyat", "puan", "degerlendirme_sayisi", "ozellikler", "satici")


def kamu_taramasi(s: Session, cfg: Ayarlar | None = None, sayfa: int | None = None, kategoriler=None,
                  gunluk=print, oturum=None) -> Tarama:
    cfg = cfg or ayarlar()
    if not cfg.kamu_toplama_acik:
        raise ToplamaDevreDisi(
            "Kamu sayfası toplama kapalı (TRENDYOL_PUBLIC_COLLECTION_ENABLED=false). Trendyol kullanım koşullarını "
            "inceleyip izin verdiğinizden emin olduktan sonra açın; yetkili satıcı verisi için satıcı API bağlantısını kullanın.")
    izin = izin_durumu("trendyol")
    eksik_alan = set(KAMU_TOPLAYICI_ALANLARI) - governance.izinli_alanlar("trendyol")
    if not izin.canli_izinli or eksik_alan:
        raise ToplamaDevreDisi("Kaynak kaydı canlı toplamaya izin vermiyor: " + "; ".join(
            izin.eksikler + ([f"İzin kapsamında olmayan alanlar: {', '.join(sorted(eksik_alan))}."] if eksik_alan else [])))
    try:
        with trendyol_kilidi() as kira, (oturum or requests.Session()) as o:
            sonuc, kayitlar = trendyol_public.topla(korumali_oturum(o, kira), sayfa or cfg.kamu_sayfa_sayisi, kategoriler, ajan=cfg.kullanici_ajani,
                                                   bekleme=(cfg.istek_bekleme_min, cfg.istek_bekleme_max),
                                                   ham_klasor=cfg.ham_klasor, gunluk=gunluk)
    except ToplayiciMesgul as e:
        raise ToplamaDevreDisi(str(e)) from e
    tarama = taramayi_kaydet(s, sonuc, kayitlar, cfg=cfg)
    if tarama.terfi:
        alarmlari_degerlendir(s, tarama)
    gunluk(f"Tarama #{tarama.id}: {tarama.durum}, kapsama %{tarama.kapsama*100:.0f}, "
           f"{'aktif veri setine alındı' if tarama.terfi else 'aktif veri seti DEĞİŞMEDİ: ' + '; '.join(tarama.terfi_gerekceleri or [])}")
    return tarama


def satici_baglantisi_kaydet(s: Session, organizasyon_id: int, satici_id: str, api_anahtari: str, api_sirri: str) -> SaticiBaglantisi:
    satici_id = satici_id_dogrula(satici_id)
    if not api_anahtari.strip() or not api_sirri.strip():
        raise ValueError("API anahtarı ve API sırrı boş olamaz.")
    b = _baglanti(s, organizasyon_id)
    if b is None:
        b = SaticiBaglantisi(organizasyon_id=organizasyon_id, satici_id=satici_id, api_anahtari_sifreli="", api_sirri_sifreli="")
        s.add(b)
    b.satici_id = satici_id
    b.api_anahtari_sifreli = sifrele(api_anahtari.strip())
    b.api_sirri_sifreli = sifrele(api_sirri.strip())
    b.son_senkron = None
    s.flush()
    return b


def _baglanti(s: Session, organizasyon_id: int) -> SaticiBaglantisi | None:
    return s.scalar(select(SaticiBaglantisi).where(SaticiBaglantisi.organizasyon_id == organizasyon_id))


def satici_baglantisi_sil(s: Session, organizasyon_id: int) -> bool:
    """Saklanan API anahtarlarını siler. Daha önce çekilmiş sipariş verisi organizasyonda kalır."""
    b = _baglanti(s, organizasyon_id)
    if b is None:
        return False
    s.delete(b)
    s.flush()
    return True


def _istemci_kur(b: SaticiBaglantisi, oturum=None) -> TrendyolSaticiIstemcisi:
    try:
        kimlik = SaticiKimligi(b.satici_id, sifre_coz(b.api_anahtari_sifreli), sifre_coz(b.api_sirri_sifreli))
    except InvalidToken as e:
        raise ToplamaDevreDisi("Saklanan API anahtarı çözülemiyor (FERNET_KEY değişmiş). Bağlantıyı yeniden kaydedin.") from e
    return TrendyolSaticiIstemcisi(kimlik, oturum or requests.Session())


def satici_baglanti_testi(s: Session, organizasyon_id: int, oturum=None, istemci=None) -> dict:
    b = _baglanti(s, organizasyon_id)
    if b is None:
        raise ToplamaDevreDisi("Bu organizasyon için Trendyol satıcı API bağlantısı yok. API anahtarı girilmemiş.")
    try:
        ist = istemci or _istemci_kur(b, oturum)
        ist.baglanti_testi()
    except (SaticiApiHatasi, requests.RequestException) as e:
        mesaj = str(e) if isinstance(e, SaticiApiHatasi) else "Trendyol API'sine ulaşılamadı."
        return {"basarili": False, "mesaj": mesaj}
    magaza = _magaza_durumu(ist)
    return {"basarili": True, "mesaj": "Trendyol API kimlik doğrulaması başarılı." + (" " + magaza_aciklamasi(magaza) if magaza else ""), "magaza": magaza}


def _magaza_durumu(istemci) -> dict | None:
    """En iyi çaba: sayılar alınamazsa None (kimlik doğrulaması yine başarılıdır)."""
    try:
        return istemci.magaza_durumu() if hasattr(istemci, "magaza_durumu") else None
    except (SaticiApiHatasi, requests.RequestException):
        return None


def magaza_aciklamasi(m: dict | None, siparis: int | None = None) -> str:
    """Bağlantı başarılı ama veri yokken nedenini anlaşılır söyler; veri uydurmaz."""
    if not m:
        return ""
    onayli, bekleyen, red = (m.get(a) or 0 for a in ("onayli", "onay_bekleyen", "reddedilen"))
    parca = [f"Mağazada {onayli} onaylı, {bekleyen} onay bekleyen, {red} reddedilen ürün var."]
    if onayli == 0 and (bekleyen or red):
        parca.append("Onay bekleyen ürünler satışta olmadığından satış ve fiyat analizine girmez.")
    if onayli == 0 and not (bekleyen or red):
        parca.append("Mağazada henüz ürün görünmüyor.")
    if siparis == 0:
        parca.append("Seçilen dönemde sipariş yok.")
    return " ".join(parca)


def _siparisleri_yaz(s: Session, organizasyon_id: int, tarama_id: int, satirlar) -> int:
    sayi = 0
    for satir in satirlar:
        paket = str(satir["paket_id"]) if satir["paket_id"] is not None else None
        mevcut = s.scalar(select(SaticiSiparisSatiri).where(
            SaticiSiparisSatiri.organizasyon_id == organizasyon_id,
            SaticiSiparisSatiri.siparis_no == satir["siparis_no"],
            SaticiSiparisSatiri.paket_id == paket,
            SaticiSiparisSatiri.barkod == satir["barkod"]))
        veri = {**satir, "paket_id": paket}
        if mevcut is None:
            s.add(SaticiSiparisSatiri(organizasyon_id=organizasyon_id, tarama_id=tarama_id, **veri))
        else:
            for k, v in veri.items():
                setattr(mevcut, k, v)
        sayi += 1
    return sayi


def _urunleri_yaz(s: Session, organizasyon_id: int, tarama_id: int, zaman: dt.datetime, satirlar) -> int:
    gorulen: set[str] = set()
    for satir in satirlar:
        if satir["barkod"] in gorulen:
            continue
        gorulen.add(satir["barkod"])
        s.add(SaticiUrunAnlik(organizasyon_id=organizasyon_id, tarama_id=tarama_id, zaman=zaman, **satir))
    return len(gorulen)


def satici_senkron(s: Session, organizasyon_id: int, gun: int = 30, oturum=None, istemci=None, *,
                   artimli: bool = False) -> Tarama:
    """Siparişler (satış analitiği) ve onaylı ürün fiyatları (tarihsel fiyat) ayrı adımlardır."""
    b = s.scalar(select(SaticiBaglantisi).where(SaticiBaglantisi.organizasyon_id == organizasyon_id)
                 .with_for_update().execution_options(populate_existing=True))
    if b is None:
        raise ToplamaDevreDisi("Bu organizasyon için Trendyol satıcı API bağlantısı yok. API anahtarı girilmemiş.")
    istemci = istemci or _istemci_kur(b, oturum)
    bitis = dt.datetime.now(dt.timezone.utc)
    baslangic = bitis - dt.timedelta(days=max(1, min(gun, 90)))
    if artimli and b.son_senkron:
        imlec = b.son_senkron if b.son_senkron.tzinfo else b.son_senkron.replace(tzinfo=dt.timezone.utc)
        baslangic = max(baslangic, min(imlec, bitis) - dt.timedelta(days=2))
    tarama = Tarama(kaynak="trendyol_seller_api", baslangic=bitis, durum="running", robots_uyumlu=True, planlanan_sayfa=2,
                    parametreler={"gun": gun, "organizasyon_id": organizasyon_id, "artimli": artimli,
                                  "siparis_pencere_baslangici": baslangic.isoformat(), "siparis_pencere_bitisi": bitis.isoformat()})
    s.add(tarama)
    s.flush()
    adimlar = [("siparisler", lambda: _siparisleri_yaz(s, organizasyon_id, tarama.id, istemci.siparis_satirlari(baslangic, bitis))),
               ("urunler", lambda: _urunleri_yaz(s, organizasyon_id, tarama.id, bitis, istemci.urunler()))]
    sayilar, basarili = {}, 0
    for asama, adim in adimlar:
        try:
            with s.begin_nested():  # yarım kalan adım geri alınır, diğeri korunur
                sayilar[asama] = adim()
            basarili += 1
        except (SaticiApiHatasi, requests.RequestException) as e:
            mesaj = str(e)[:500] if isinstance(e, SaticiApiHatasi) else "Trendyol API'sine ulaşılamadı."
            tarama.hatalar.append(TaramaHatasiKaydi(url="trendyol satici api", asama=asama, tur=type(e).__name__, mesaj=mesaj))
    magaza = _magaza_durumu(istemci)
    if magaza:
        tarama.parametreler = {**(tarama.parametreler or {}), "magaza": magaza}
    tarama.basarili_sayfa, tarama.kapsama = basarili, basarili / len(adimlar)
    tarama.durum = {0: "failed", 1: "partial", 2: "success"}[basarili]
    if tarama.durum == "success":
        b.son_senkron = bitis
    tarama.kayit_sayisi = sayilar.get("siparisler", 0)
    tarama.tekil_urun = sayilar.get("urunler", 0)
    tarama.bitis = dt.datetime.now(dt.timezone.utc)
    from . import sales_actions
    sales_actions.onbellegi_temizle(organizasyon_id)
    tarama.terfi = False  # satıcı verisi kamu veri setinin yerine geçmez; ayrı tablolardadır
    s.flush()
    return tarama


def hakedis_mutabakat(s: Session, organizasyon_id: int, gun: int = 14, oturum=None, istemci=None, *, komisyon_tabani: str = "kdv_haric",
                      komisyona_kdv_ekle: bool = False) -> dict:
    """SALT OKUNUR: Trendyol cari hesap ekstresi (settlements) son `gun` günü çekilir, mutabakat o anda hesaplanır; hakediş SAKLANMAZ.
    Eşleme ve komisyon tabanı gerçek hakedişle doğrulanmadığından sonuç 'doğrulanmamış' etiketiyle döner."""
    from ..analytics import reconciliation
    from ..collectors.trendyol_seller import hakedis_satirlari
    from . import analysis, sales_actions
    sales_actions._yetki(s, organizasyon_id)
    b = _baglanti(s, organizasyon_id)
    if b is None:
        raise ToplamaDevreDisi("Bu organizasyon için Trendyol satıcı API bağlantısı yok. API anahtarı girilmemiş.")
    if not 1 <= gun <= 30:
        raise ValueError("Mutabakat penceresi 1–30 gün olmalıdır.")
    istemci = istemci or _istemci_kur(b, oturum)
    bitis = dt.datetime.now(dt.timezone.utc)
    kayitlar = list(istemci.finans_kayitlari(bitis - dt.timedelta(days=gun), bitis))
    hakedis, atlanan = hakedis_satirlari(kayitlar)
    if not hakedis:
        return {"yapildi": False, "mesaj": "Seçilen dönemde hakediş kaydı yok.", "kayit": len(kayitlar), "atlanan": atlanan}
    sonuc = reconciliation.mutabakat(analysis.satici_satirlari(s, organizasyon_id), sales_actions.maliyetleri_getir(s, organizasyon_id),
                                     pd.DataFrame(hakedis), komisyon_tabani=komisyon_tabani, komisyona_kdv_ekle=komisyona_kdv_ekle)
    return {**sonuc, "kayit": len(kayitlar), "atlanan": atlanan, "dogrulama": "DOĞRULANMAMIŞ: şema ve komisyon tabanı gerçek hakedişle teyit edilmedi."}


def iade_ozeti(s: Session, organizasyon_id: int, gun: int = 30, oturum=None, istemci=None) -> dict:
    """SALT OKUNUR: son `gun` günün iade talepleri durum/neden/ürün bazında özetlenir. Hiçbir şey saklanmaz; kişisel veri okunmaz.
    İade tutarı API'de olmadığından 'etkilenen satır fiyatı' yalnızca büyüklük göstergesidir."""
    from . import sales_actions
    sales_actions._yetki(s, organizasyon_id)
    b = _baglanti(s, organizasyon_id)
    if b is None:
        raise ToplamaDevreDisi("Bu organizasyon için Trendyol satıcı API bağlantısı yok. API anahtarı girilmemiş.")
    if not 1 <= gun <= 90:
        raise ValueError("İade penceresi 1–90 gün olmalıdır.")
    istemci = istemci or _istemci_kur(b, oturum)
    bitis = dt.datetime.now(dt.timezone.utc)
    satirlar = list(istemci.iade_talepleri(bitis - dt.timedelta(days=gun), bitis))
    if not satirlar:
        return {"yapildi": False, "mesaj": "Seçilen dönemde iade talebi yok.", "talep_satiri": 0}
    df = pd.DataFrame(satirlar)
    say = lambda kolon: {str(k): int(v) for k, v in df[kolon].fillna("(belirtilmemiş)").value_counts().head(10).items()}
    urun = df.dropna(subset=["barkod"]).groupby("barkod").agg(talep=("talep_id", "nunique"), etkilenen_satir_fiyati=("satir_fiyati", "sum")).sort_values("talep", ascending=False).head(10)
    return {"yapildi": True, "talep_satiri": len(df), "talep_sayisi": int(df["talep_id"].nunique()), "durumlar": say("durum"), "nedenler": say("neden"),
            "en_cok_iade_edilen": [{"barkod": i, **{k: (round(float(v), 2) if k != "talep" else int(v)) for k, v in r.items()}} for i, r in urun.iterrows()],
            "dogrulama": "DOĞRULANMAMIŞ: şema gerçek hesapla denenmedi; iade tutarı API'de yok, satır fiyatı büyüklük göstergesidir."}


def zamanlanmis_guncelleme():
    cfg = ayarlar()
    with db_oturumu() as s:
        tarama = kamu_taramasi(s, cfg) if cfg.kamu_toplama_acik else None
        tarama_id = tarama.id if tarama and tarama.terfi else None
        ids = list(s.scalars(select(Organizasyon.id).order_by(Organizasyon.id)))
    for oid in ids:
        with db_oturumu() as s:
            tenant_bagla(s, oid)
            if tarama_id is not None:
                alarmlari_degerlendir(s, s.get(Tarama, tarama_id))
            _saticilari_guncelle(s, print, oid)


def gunluk_guncelleme(s: Session, cfg: Ayarlar | None = None, gunluk=print) -> list[Tarama]:
    """Yetkilendirilmiş kaynaklar için günlük iş. Hiçbir kaynak yetkili değilse hiçbir şey yapmaz."""
    cfg = cfg or ayarlar()
    sonuc = []
    if cfg.kamu_toplama_acik:
        sonuc.append(kamu_taramasi(s, cfg, gunluk=gunluk))
    else:
        gunluk("Kamu toplama kapalı; atlandı.")
    sonuc.extend(_saticilari_guncelle(s, gunluk))
    if not sonuc:
        gunluk("Yetkili veri kaynağı yok; günlük güncelleme bir şey toplamadı.")
    return sonuc


def _saticilari_guncelle(s: Session, gunluk, oid: int | None = None):
    sonuc = []
    query = select(SaticiBaglantisi)
    if oid is not None:
        query = query.where(SaticiBaglantisi.organizasyon_id == oid)
    for b in s.scalars(query):
        if not plans.ozellik_var_mi(s.get(Organizasyon, b.organizasyon_id), "satici_api"):
            gunluk(f"Org {b.organizasyon_id}: aboneliği satıcı API kapsamıyor; atlandı.")
            continue
        try:
            with s.begin_nested():  # bir satıcının hatası diğerlerini ve oturumu bozmasın
                sonuc.append(satici_senkron(s, b.organizasyon_id, artimli=True))
        except Exception as e:
            gunluk(f"Satıcı senkronu hatası (org {b.organizasyon_id}): {type(e).__name__}")
    return sonuc


__all__ = ["kamu_taramasi", "satici_baglantisi_kaydet", "satici_senkron", "gunluk_guncelleme", "ToplamaDevreDisi",
           "TaramaHatasi"]
