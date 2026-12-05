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
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..collectors.trendyol_public import TaramaSonucu
from ..config import Ayarlar, ayarlar
from ..db.models import Tarama, TaramaHatasiKaydi, Urun, UrunAnlik
from ..processing.normalize import kayitlari_normalize
from ..processing.quality import kalite_olc, terfi_karari

_URUN_ALANLARI = ["grup_id", "ad", "marka", "marka_id", "yaprak_kategori_id", "yaprak_kategori", "bolge", "url",
                  "birim_miktar", "birim", "paket_adedi", "icerikler"]


def _tarih(x: str | None) -> dt.datetime | None:
    if not x:
        return None
    d = dt.datetime.fromisoformat(x)
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def taramayi_kaydet(s: Session, sonuc: TaramaSonucu, kayitlar: list[dict], eski_aktarim: bool = False,
                    notlar: str | None = None, cfg: Ayarlar | None = None) -> Tarama:
    cfg = cfg or ayarlar()
    urunler, anliklar, atlanan = kayitlari_normalize(kayitlar)
    A = pd.DataFrame(anliklar) if anliklar else pd.DataFrame(columns=["urun_id", "fiyat", "liste_fiyati", "puan", "reklam"])
    U = pd.DataFrame(list(urunler.values())) if urunler else None
    kalite = kalite_olc(A, U)

    tarama = Tarama(
        kaynak=sonuc.kaynak, baslangic=_tarih(sonuc.baslangic), bitis=_tarih(sonuc.bitis), durum=sonuc.durum,
        robots_uyumlu=sonuc.robots_uyumlu, planlanan_sayfa=sonuc.planlanan_sayfa, basarili_sayfa=sonuc.basarili_sayfa,
        kapsama=sonuc.kapsama, kayit_sayisi=len(kayitlar), tekil_urun=len(urunler),
        kalite=kalite.sozluk(), parametreler={**sonuc.parametreler, "atlanan_kayit": atlanan},
        ham_dosya=sonuc.ham_dosya, ham_sha256=sonuc.ham_sha256, notlar=notlar,
    )
    for h in sonuc.hatalar:
        tarama.hatalar.append(TaramaHatasiKaydi(zaman=_tarih(h.zaman), url=h.url, asama=h.asama, tur=h.tur, mesaj=h.mesaj))
    s.add(tarama)
    s.flush()

    karar = terfi_karari(sonuc.durum, sonuc.kapsama, sonuc.robots_uyumlu, kalite, cfg.min_kapsama, cfg.min_urun,
                         cfg.max_eksik_fiyat_orani, eski_aktarim=eski_aktarim)
    if eski_aktarim and _uyumlu_aktif_var(s):
        karar.terfi = False
        karar.gerekceler.append("Robots uyumlu aktif bir tarama zaten var; eski aktarım terfi ettirilmedi.")
    tarama.terfi = karar.terfi
    tarama.terfi_gerekceleri = karar.gerekceler

    mevcut = {u.id: u for u in s.scalars(select(Urun).where(Urun.id.in_(list(urunler))))} if urunler else {}
    for uid, veri in urunler.items():
        nesne = mevcut.get(uid)
        if nesne is None:
            nesne = Urun(id=uid, ilk_tarama_id=tarama.id)
            s.add(nesne)
        for alan in _URUN_ALANLARI:
            yeni = veri.get(alan)
            if yeni is not None or getattr(nesne, alan) is None:
                setattr(nesne, alan, yeni)
        nesne.son_tarama_id = tarama.id
    s.flush()
    s.add_all(UrunAnlik(tarama_id=tarama.id, **a) for a in anliklar)
    s.flush()
    return tarama


def _uyumlu_aktif_var(s: Session) -> bool:
    return s.scalar(select(Tarama.id).where(Tarama.terfi.is_(True), Tarama.robots_uyumlu.is_(True)).limit(1)) is not None


def eski_veriyi_aktar(s: Session, yol: Path, cfg: Ayarlar | None = None) -> Tarama:
    """Robots uyumsuz yöntemle toplanmış eski taramayı açık etiketle içe aktarır."""
    yol = Path(yol)
    govde = yol.read_bytes()
    kayitlar = [json.loads(l) for l in govde.decode("utf-8").splitlines() if l.strip()]
    for k in kayitlar:
        k.setdefault("siralama", "BEST_SELLER (sst, robots.txt'de yasak)")
    zaman = kayitlar[0]["zaman"] if kayitlar else dt.datetime.now(dt.timezone.utc).isoformat()
    zaman_tz = zaman if "+" in zaman or zaman.endswith("Z") else zaman + ":00+03:00"
    sayfalar = {(k["kategori_id"], k["sayfa"]) for k in kayitlar}
    sonuc = TaramaSonucu(kaynak="legacy_browser_import", baslangic=zaman_tz, bitis=zaman_tz, durum="success",
                         robots_uyumlu=False, planlanan_sayfa=len(sayfalar), basarili_sayfa=len(sayfalar),
                         ham_dosya=str(yol), ham_sha256=hashlib.sha256(govde).hexdigest(),
                         parametreler={"siralama": "sst=BEST_SELLER", "yontem": "tarayici fetch"})
    return taramayi_kaydet(
        s, sonuc, kayitlar, eski_aktarim=True, cfg=cfg,
        notlar="4 Aralık 2026'da tarayıcıdan sst=BEST_SELLER parametresiyle toplandı. Bu parametre Trendyol "
               "robots.txt'de yasaktır. Robots uyumlu ilk başarılı tarama terfi edince bu veri pasif kalır.")
