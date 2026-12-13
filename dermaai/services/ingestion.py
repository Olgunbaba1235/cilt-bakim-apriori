"""Tarama kaydı, ürün tekilleştirme/yazma ve aktif veri setine terfi.

Kural: Terfi kapılarını geçmeyen tarama veritabanına teşhis için yazılır ama AKTİF veri setini
değiştirmez. Aktif veri seti = terfi etmiş en son tarama.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

import pandas as pd
from sqlalchemy import select, text
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from .. import governance
from ..collectors.trendyol_public import TaramaSonucu
from ..config import Ayarlar, ayarlar
from ..db.models import Tarama, TaramaHatasiKaydi, Urun, UrunAnlik
from ..processing.normalize import kayitlari_normalize
from ..processing.quality import kalite_olc, terfi_karari
from ..providers import licensed_file
from .commercial import alarmlari_degerlendir

_URUN_ALANLARI = ["grup_id", "ad", "marka", "marka_id", "yaprak_kategori_id", "yaprak_kategori", "bolge", "url",
                  "birim_miktar", "birim", "paket_adedi", "icerikler"]


def _tarih(x: str | None) -> dt.datetime | None:
    if not x:
        return None
    d = dt.datetime.fromisoformat(x)
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def _degerlendir(sonuc: TaramaSonucu, kayitlar: list[dict], cfg: Ayarlar, *, dosya=False, eski_aktarim=False):
    urunler, anliklar, atlanan = kayitlari_normalize(kayitlar)
    A = pd.DataFrame(anliklar) if anliklar else pd.DataFrame(columns=["urun_id", "fiyat", "liste_fiyati", "puan", "reklam"])
    U = pd.DataFrame(list(urunler.values())) if urunler else None
    kalite = kalite_olc(A, U)
    kalite.tekrar_eden = len(kayitlar) - atlanan - len(anliklar)
    rapor = kalite.sozluk()
    rapor["skor"] = round(100 * sonuc.kapsama * (1 - kalite.eksik_oranlari["fiyat"]), 2)
    rapor["gecersiz_satir"] = max(0, sonuc.planlanan_sayfa - sonuc.basarili_sayfa) if dosya else atlanan
    karar = terfi_karari(sonuc.durum, sonuc.kapsama, sonuc.robots_uyumlu, kalite, cfg.min_kapsama, cfg.min_urun,
                         cfg.max_eksik_fiyat_orani, eski_aktarim=eski_aktarim)
    return urunler, anliklar, rapor, karar, atlanan


def dosyayi_incele(sonuc: TaramaSonucu, kayitlar: list[dict], cfg: Ayarlar | None = None) -> dict:
    urunler, _, kalite, karar, _ = _degerlendir(sonuc, kayitlar, cfg or ayarlar(), dosya=True)
    return {"durum": sonuc.durum, "tekil_urun": len(urunler), "terfi": karar.terfi, "gerekceler": karar.gerekceler,
            "kalite": kalite, "hatalar": [{"satir": h.url, "asama": h.asama, "mesaj": h.mesaj} for h in sonuc.hatalar]}


def _yukleme_kilidi(s: Session):
    if s.get_bind().dialect.name == "postgresql":
        s.execute(text("SELECT pg_advisory_xact_lock(44942103)"))


def taramayi_kaydet(s: Session, sonuc: TaramaSonucu, kayitlar: list[dict], eski_aktarim: bool = False,
                    notlar: str | None = None, cfg: Ayarlar | None = None,
                    aktarim_anahtari: str | None = None, karantina: bool = False) -> Tarama:
    governance.sart_kos(sonuc.kaynak, "demo" if eski_aktarim or karantina else "aktarim")
    urunler, anliklar, rapor, karar, atlanan = _degerlendir(
        sonuc, kayitlar, cfg or ayarlar(), dosya=aktarim_anahtari is not None, eski_aktarim=eski_aktarim)
    _yukleme_kilidi(s)

    tarama = Tarama(
        kaynak=sonuc.kaynak, baslangic=_tarih(sonuc.baslangic), bitis=_tarih(sonuc.bitis), durum=sonuc.durum,
        robots_uyumlu=sonuc.robots_uyumlu, planlanan_sayfa=sonuc.planlanan_sayfa, basarili_sayfa=sonuc.basarili_sayfa,
        kapsama=sonuc.kapsama, kayit_sayisi=len(kayitlar), tekil_urun=len(urunler),
        kalite=rapor, parametreler={**sonuc.parametreler, "atlanan_kayit": atlanan},
        ham_dosya=sonuc.ham_dosya, ham_sha256=sonuc.ham_sha256, notlar=notlar, aktarim_anahtari=aktarim_anahtari,
    )
    for h in sonuc.hatalar:
        tarama.hatalar.append(TaramaHatasiKaydi(zaman=_tarih(h.zaman), url=h.url, asama=h.asama, tur=h.tur, mesaj=h.mesaj))
    s.add(tarama)
    s.flush()

    # Robots uyumsuz eski aktarım karantinadadır: silinmez, ticari analizlerde kullanılmaz, yalnız "Demo" modunda görünür.
    tarama.karantina = bool(eski_aktarim or karantina)
    tarama.terfi = karar.terfi
    tarama.terfi_gerekceleri = karar.gerekceler

    if not karar.terfi:
        return tarama
    mevcut = {}
    kimlikler = list(urunler)
    for i in range(0, len(kimlikler), 500):
        mevcut.update({u.id: u for u in s.scalars(select(Urun).where(Urun.id.in_(kimlikler[i:i + 500])))})
    for uid, veri in urunler.items():
        nesne = mevcut.get(uid)
        if nesne is None:
            nesne = Urun(id=uid, ilk_tarama_id=tarama.id, **{alan: veri.get(alan) for alan in _URUN_ALANLARI})
            s.add(nesne)
        nesne.son_tarama_id = tarama.id
    s.flush()
    s.add_all(UrunAnlik(tarama_id=tarama.id, urun_bilgisi=urunler[a["urun_id"]], **a) for a in anliklar)
    s.flush()
    return tarama


def _ayni_dosya(s: Session, kaynak: str, sha: str, veri_zamani: dt.datetime | None = None) -> Tarama | None:
    """Aynı içerik farklı veri tarihiyle gelirse (fiyatlar değişmemiş) bu ayrı bir gözlemdir."""
    for t in s.scalars(select(Tarama).where(Tarama.kaynak == kaynak, Tarama.ham_sha256 == sha)):
        kayitli = t.baslangic if t.baslangic.tzinfo else t.baslangic.replace(tzinfo=dt.timezone.utc)
        if veri_zamani is None or kayitli == veri_zamani:
            return t
    return None


def lisansli_dosya_aktar(s: Session, yol: Path, kaynak_adi: str, lisans: str, veri_tarihi: str,
                         cfg: Ayarlar | None = None) -> Tarama:
    """CLI girdisini web aktarımıyla aynı ETL ve idempotency yoluna al."""
    sonuc, kayitlar = licensed_file.oku(yol, kaynak_adi, lisans, veri_tarihi)
    return dosya_etl(s, sonuc, kayitlar, cfg=cfg)


def dosya_etl(s: Session, sonuc: TaramaSonucu, kayitlar: list[dict], *, demo: bool = False,
              cfg: Ayarlar | None = None) -> Tarama:
    if not demo and s.get_bind().url.database == "dermaai_demo":
        raise ValueError("Demo veritabanına gerçek dosya aktarılamaz.")
    if demo:
        sonuc.kaynak = "demo_file"
    sonuc.bitis = dt.datetime.now(dt.timezone.utc).isoformat()
    kimlik = [sonuc.kaynak, sonuc.ham_sha256, sonuc.baslangic, sonuc.parametreler["kaynak_adi"],
              sonuc.parametreler["lisans"], sonuc.parametreler["bicim"]]
    anahtar = hashlib.sha256(json.dumps(kimlik).encode()).hexdigest()
    # Farklı dosyalar aynı ürün kimliklerini içerebilir. Yükleme bölümü tek işlemde seri ilerler.
    _yukleme_kilidi(s)
    mevcut = s.scalar(select(Tarama).where(Tarama.aktarim_anahtari == anahtar))
    if mevcut is not None:
        return mevcut
    for eski in s.scalars(select(Tarama).where(Tarama.kaynak == sonuc.kaynak, Tarama.ham_sha256 == sonuc.ham_sha256,
                                               Tarama.baslangic == _tarih(sonuc.baslangic), Tarama.aktarim_anahtari.is_(None))):
        if eski.durum in {"success", "partial"} and all((eski.parametreler or {}).get(k) == sonuc.parametreler[k] for k in ("kaynak_adi", "lisans")):
            return eski
    try:
        with s.begin_nested():
            t = taramayi_kaydet(s, sonuc, kayitlar, cfg=cfg, aktarim_anahtari=anahtar, karantina=demo,
                               notlar="Karantina · demo dosyası" if demo else "Lisanslı dosya")
            if t.terfi and not demo and s.scalar(select(Tarama.id).where(
                Tarama.terfi.is_(True), Tarama.karantina.is_(False), Tarama.baslangic > t.baslangic
            ).limit(1)) is None:
                alarmlari_degerlendir(s, t)
            return t
    except (IntegrityError, DataError):
        mevcut = s.scalar(select(Tarama).where(Tarama.aktarim_anahtari == anahtar))
        if mevcut is not None:
            return mevcut
        hata = Tarama(kaynak=sonuc.kaynak, baslangic=_tarih(sonuc.baslangic), bitis=_tarih(sonuc.bitis),
                      durum="failed", robots_uyumlu=True, karantina=demo, ham_sha256=sonuc.ham_sha256,
                      ham_dosya=sonuc.ham_dosya, parametreler=sonuc.parametreler,
                      terfi_gerekceleri=["Veritabanı doğrulaması başarısız; yükleme geri alındı."])
        hata.hatalar.append(TaramaHatasiKaydi(asama="yukleme", tur="veritabani", mesaj=hata.terfi_gerekceleri[0]))
        s.add(hata)
        s.flush()
        return hata


def eski_veriyi_aktar(s: Session, yol: Path, cfg: Ayarlar | None = None) -> Tarama:
    """Robots uyumsuz yöntemle toplanmış eski taramayı açık etiketle içe aktarır."""
    yol = Path(yol)
    govde = yol.read_bytes()
    mevcut = _ayni_dosya(s, "legacy_browser_import", hashlib.sha256(govde).hexdigest())
    if mevcut is not None:
        return mevcut
    kayitlar = [json.loads(l) for l in govde.decode("utf-8").splitlines() if l.strip()]
    for k in kayitlar:
        k.setdefault("siralama", "BEST_SELLER (sst)")
    zaman = kayitlar[0]["zaman"] if kayitlar else dt.datetime.now(dt.timezone.utc).isoformat()
    zaman_tz = zaman if "+" in zaman or zaman.endswith("Z") else zaman + ":00+03:00"
    sayfalar = {(k["kategori_id"], k["sayfa"]) for k in kayitlar}
    sonuc = TaramaSonucu(kaynak="legacy_browser_import", baslangic=zaman_tz, bitis=zaman_tz, durum="success",
                         robots_uyumlu=False, planlanan_sayfa=len(sayfalar), basarili_sayfa=len(sayfalar),
                         ham_dosya=str(yol), ham_sha256=hashlib.sha256(govde).hexdigest(),
                         parametreler={"siralama": "sst=BEST_SELLER", "yontem": "tarayici fetch"})
    return taramayi_kaydet(
        s, sonuc, kayitlar, eski_aktarim=True, cfg=cfg,
        notlar="KARANTİNA · 4 Aralık 2026'da tarayıcıdan sst=BEST_SELLER parametresiyle toplandı; bu parametre Trendyol "
               "robots.txt'de yasaktır. Silinmedi; ticari analizlerde kullanılmaz, yalnız açıkça seçilen Demo modunda gösterilir.")
