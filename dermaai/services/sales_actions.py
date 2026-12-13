"""Satıcı maliyet tablosu ve haftalık SKU aksiyon raporu (organizasyon kapsamlı)."""
from __future__ import annotations

import threading
import time

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..analytics import sku_actions
from ..db.models import Organizasyon, SaticiHarcamasi, SaticiMaliyeti, simdi
from . import analysis, market_context, plans

MAKS_SATIR = 5000

# Danışman gibi sık çağrılan okuyucular için KISA ömürlü, KURULUŞ ANAHTARLI sonuç önbelleği (süreç içi). Anahtar yalnız organizasyon_id'dir;
# kuruluşlar birbirinin sonucunu göremez. Yazma yolları (maliyet, harcama, dosya/API aktarımı) kuruluşun girdisini siler. Çok süreçli çalışmada
# başka süreçteki girdi en çok ONBELLEK_SN saniye eski kalabilir (kabul edilen sınır).
ONBELLEK_SN = 30
ONBELLEK_MAKS = 256
_onbellek: dict[int, tuple[float, dict]] = {}
_onbellek_kilidi = threading.Lock()


def onbellegi_temizle(organizasyon_id: int | None = None) -> None:
    with _onbellek_kilidi:
        if organizasyon_id is None:
            _onbellek.clear()
        else:
            _onbellek.pop(organizasyon_id, None)


def haftalik_aksiyon_onbellekli(s: Session, organizasyon_id: int) -> dict:
    """Varsayılan parametrelerle `haftalik_aksiyon`; plan yetkisi HER çağrıda denetlenir (önbellek yetkiyi atlamaz). Dönen sözlük salt-okunurdur."""
    _yetki(s, organizasyon_id)
    simdi_mono = time.monotonic()
    with _onbellek_kilidi:
        girdi = _onbellek.get(organizasyon_id)
        if girdi and simdi_mono - girdi[0] < ONBELLEK_SN:
            return girdi[1]
    sonuc = haftalik_aksiyon(s, organizasyon_id)
    with _onbellek_kilidi:
        if len(_onbellek) >= ONBELLEK_MAKS:
            _onbellek.pop(min(_onbellek, key=lambda k: _onbellek[k][0]), None)
        _onbellek[organizasyon_id] = (simdi_mono, sonuc)
    return sonuc


def _yetki(s: Session, organizasyon_id: int):
    plans.ozellik_gerekli(s.get(Organizasyon, organizasyon_id), "satici_api",
                          "Satış aksiyonları Professional ve Enterprise planlarda vardır.")


def maliyetleri_getir(s: Session, organizasyon_id: int) -> pd.DataFrame:
    r = s.execute(select(SaticiMaliyeti.barkod, SaticiMaliyeti.maliyet, SaticiMaliyeti.komisyon, SaticiMaliyeti.kargo,
                         SaticiMaliyeti.kdv, SaticiMaliyeti.stok, SaticiMaliyeti.guncelleme)
                  .where(SaticiMaliyeti.organizasyon_id == organizasyon_id).order_by(SaticiMaliyeti.barkod))
    return pd.DataFrame(r.fetchall(), columns=list(r.keys()))


def maliyetleri_kaydet(s: Session, organizasyon_id: int, satirlar: list[dict]) -> dict:
    """Barkod başına ekle/güncelle. Doğrulama API şemasında; burada yineleme ve sınır denetlenir."""
    _yetki(s, organizasyon_id)
    onbellegi_temizle(organizasyon_id)
    if len(satirlar) > MAKS_SATIR:
        raise ValueError(f"Tek istekte en fazla {MAKS_SATIR} satır yüklenir.")
    son: dict[str, dict] = {}
    for x in satirlar:
        son[x["barkod"].strip()] = x            # aynı barkod tekrarlanırsa son satır geçerli
    mevcut = {m.barkod: m for m in s.scalars(select(SaticiMaliyeti).where(
        SaticiMaliyeti.organizasyon_id == organizasyon_id, SaticiMaliyeti.barkod.in_(list(son))))}
    yeni = guncel = 0
    for barkod, x in son.items():
        alanlar = {k: x.get(k) for k in ("maliyet", "komisyon", "kargo", "kdv", "stok")}
        m = mevcut.get(barkod)
        if m is None:
            s.add(SaticiMaliyeti(organizasyon_id=organizasyon_id, barkod=barkod, **alanlar))
            yeni += 1
        else:
            for k, v in alanlar.items():
                setattr(m, k, v)
            m.guncelleme = simdi()
            guncel += 1
    return {"eklenen": yeni, "guncellenen": guncel, "toplam_gonderilen": len(satirlar), "tekrar_eden_barkod": len(satirlar) - len(son)}


def harcamalari_getir(s: Session, organizasyon_id: int) -> pd.DataFrame:
    r = s.execute(select(SaticiHarcamasi.barkod, SaticiHarcamasi.tur, SaticiHarcamasi.bas, SaticiHarcamasi.bit, SaticiHarcamasi.harcama)
                  .where(SaticiHarcamasi.organizasyon_id == organizasyon_id).order_by(SaticiHarcamasi.bas, SaticiHarcamasi.barkod))
    return pd.DataFrame(r.fetchall(), columns=list(r.keys()))


def harcamalari_kaydet(s: Session, organizasyon_id: int, satirlar: list[dict]) -> dict:
    """Aynı (barkod, tür, başlangıç, bitiş) anahtarı güncellenir. Harcama KDV hariç TL'dir."""
    _yetki(s, organizasyon_id)
    onbellegi_temizle(organizasyon_id)
    if len(satirlar) > MAKS_SATIR:
        raise ValueError(f"Tek istekte en fazla {MAKS_SATIR} satır yüklenir.")
    for x in satirlar:
        if x["bit"] < x["bas"] or (x["bit"] - x["bas"]).days > 366:
            raise ValueError(f"{x['barkod']}: tarih aralığı geçersiz (bitiş başlangıçtan önce ya da 1 yıldan uzun).")
    son = {(x["barkod"].strip(), x["tur"], x["bas"], x["bit"]): x for x in satirlar}
    mevcut = {(m.barkod, m.tur, m.bas, m.bit): m for m in s.scalars(select(SaticiHarcamasi).where(
        SaticiHarcamasi.organizasyon_id == organizasyon_id, SaticiHarcamasi.barkod.in_([k[0] for k in son])))}
    yeni = guncel = 0
    for anahtar, x in son.items():
        m = mevcut.get(anahtar)
        if m is None:
            s.add(SaticiHarcamasi(organizasyon_id=organizasyon_id, barkod=anahtar[0], tur=x["tur"], bas=x["bas"], bit=x["bit"], harcama=x["harcama"]))
            yeni += 1
        else:
            m.harcama, m.guncelleme = x["harcama"], simdi()
            guncel += 1
    return {"eklenen": yeni, "guncellenen": guncel, "tekrar_eden": len(satirlar) - len(son)}


def haftalik_aksiyon(s: Session, organizasyon_id: int, pencere: int = 28, varsayilan: dict | None = None, butce: float | None = None) -> dict:
    _yetki(s, organizasyon_id)
    satirlar = analysis.satici_satirlari(s, organizasyon_id)
    piyasa, uyari = market_context.piyasa_baglami(s, organizasyon_id)
    return sku_actions.hesapla(satirlar, maliyetleri_getir(s, organizasyon_id), pencere=pencere, varsayilan=varsayilan,
                               harcamalar=harcamalari_getir(s, organizasyon_id), piyasa=piyasa, piyasa_uyari=uyari, butce=butce)
