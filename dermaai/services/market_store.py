"""Pazar API gözlemlerinin PostgreSQL/SQLite'ta kalıcı saklanması, kredi defteri ve senkronizasyon (platform düzeyi)."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import PazarApiGozlemi, PazarApiHedefi, PazarApiKrediDefteri
from ..providers import market_data as md


def _utc(x: dt.datetime | None) -> dt.datetime | None:
    return x if x is None or x.tzinfo else x.replace(tzinfo=dt.timezone.utc)


class DefterliButce(md.KrediBudcesi):
    """Bellekteki bütçe + kalıcı defter: harcama istekten ÖNCE defterde `beklemede` yazılır (çökme harcamayı silemez)."""

    def __init__(self, s: Session, kaynak: str, gunluk: int, aylik: int, simdi: dt.datetime):
        super().__init__(gunluk, aylik)
        self._s, self._kaynak, self._anahtar = s, kaynak, None
        ay_basi = simdi.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        for z, k in s.execute(select(PazarApiKrediDefteri.zaman, PazarApiKrediDefteri.kredi).where(
                PazarApiKrediDefteri.kaynak == kaynak, PazarApiKrediDefteri.zaman >= ay_basi)):
            self.harcamalar.append((_utc(z), k))
        self.son_satir: PazarApiKrediDefteri | None = None

    def harca(self, kredi: int, simdi: dt.datetime) -> None:
        super().harca(kredi, simdi)
        self.son_satir = PazarApiKrediDefteri(kaynak=self._kaynak, zaman=simdi, kredi=kredi, urun_anahtari=self._anahtar, durum="beklemede")
        self._s.add(self.son_satir)
        self._s.flush()


def hedef_ekle(s: Session, kaynak: str, urun_anahtari: str, url: str | None = None, oncelik: float = 1.0) -> PazarApiHedefi:
    h = s.scalar(select(PazarApiHedefi).where(PazarApiHedefi.kaynak == kaynak, PazarApiHedefi.urun_anahtari == urun_anahtari))
    if h is None:
        h = PazarApiHedefi(kaynak=kaynak, urun_anahtari=urun_anahtari, url=url, oncelik=oncelik)
        s.add(h)
    else:
        h.url, h.oncelik, h.aktif = url or h.url, oncelik, True
    s.flush()
    return h


def _hedefler(s: Session, kaynak: str) -> list[md.Hedef]:
    return [md.Hedef(h.urun_anahtari, h.oncelik, _utc(h.son_cekim), _utc(h.son_degisim), h.degisim_sayisi_30g, h.ardisik_degismeyen, h.url,
                     h.hata_sayisi, _utc(h.sonraki_deneme))
            for h in s.scalars(select(PazarApiHedefi).where(PazarApiHedefi.kaynak == kaynak, PazarApiHedefi.aktif.is_(True)))]


def onceki_gozlem(s: Session, kaynak: str):
    def _oku(anahtar: str) -> md.Gozlem | None:
        o = s.scalar(select(PazarApiGozlemi).where(PazarApiGozlemi.kaynak == kaynak, PazarApiGozlemi.urun_anahtari == anahtar)
                     .order_by(PazarApiGozlemi.zaman.desc()).limit(1))
        return None if o is None else md.Gozlem(o.kaynak, o.urun_anahtari, _utc(o.zaman), o.fiyat, o.ad, o.marka, o.kategori, o.satici, o.stokta,
                                                o.puan, o.degerlendirme_sayisi, tuple(o.kampanyalar or ()), o.istek_kimligi)
    return _oku


def senkronize_et(s: Session, saglayici: md.PazarSaglayici, gunluk: int, aylik: int, simdi: dt.datetime | None = None) -> md.CalismaSonucu:
    """Bir senkron turu: vadesi gelen hedefleri bütçe dahilinde çek, kalite/tekilleştirme/artımlı filtreden geçir, kalıcı yaz.

    Sağlayıcı hazır değilse (anahtar, bütçe, hak, şema, taşıma) `SaglayiciHazirDegil` fırlatır; hiçbir şey yazılmaz."""
    simdi = simdi or dt.datetime.now(dt.timezone.utc)
    butce = DefterliButce(s, saglayici.kod, gunluk, aylik, simdi)
    saglayici.butce = butce
    kaynak = saglayici.kod
    hedefler = {h.anahtar: h for h in _hedefler(s, kaynak)}
    kayitlar = {h.urun_anahtari: h for h in s.scalars(select(PazarApiHedefi).where(PazarApiHedefi.kaynak == kaynak))}
    onceki = onceki_gozlem(s, kaynak)
    sonuc = md.CalismaSonucu()
    e = saglayici.eksikler()
    if e:
        raise md.SaglayiciHazirDegil("; ".join(e))
    sira = md.vadesi_gelenler(list(hedefler.values()), simdi, butce.kalan(simdi), saglayici.kredi_basina)
    sonuc.istenen = len(sira)
    once_gun = butce.kullanim(simdi)[0]
    ham = []
    for h in sira:
        butce._anahtar = h.anahtar
        kayit = kayitlar[h.anahtar]
        try:
            g = saglayici.getir(h, simdi)
            butce.son_satir.durum = "ok"
            kayit.hata_sayisi, kayit.sonraki_deneme = 0, None
            ham.append(g)
            sonuc.cekilen += 1
        except md.ButceAsildi:
            sonuc.butce_nedeniyle_atlanan += 1
            break
        except Exception as exc:
            if butce.son_satir is not None and butce.son_satir.urun_anahtari == h.anahtar:
                butce.son_satir.durum = "hata"
            kayit.hata_sayisi += 1
            kayit.sonraki_deneme, pasif = md.geri_cekilme(kayit.hata_sayisi, simdi)
            kayit.aktif = not pasif
            sonuc.hatalar.append((h.anahtar, type(exc).__name__))
        kayit.son_cekim = simdi
    sonuc.kullanilan_kredi = butce.kullanim(simdi)[0] - once_gun
    sonuc.kalite = md.kalite_kontrolu(ham, simdi, lambda k: (o.fiyat if (o := onceki(k)) else None))
    supheli = {a for a, _ in sonuc.kalite.supheli}
    sonuc.yazilan = md.artimli_filtre(sonuc.kalite.gecerli, onceki)
    yazilan = {g.urun_anahtari for g in sonuc.yazilan}
    # Önceki fiyatlar, yeni gözlemler oturuma eklenmeden ÖNCE okunur (aksi halde sorgu yeni kaydı "önceki" sanar).
    onceki_fiyat = {g.urun_anahtari: (o.fiyat if (o := onceki(g.urun_anahtari)) else None) for g in sonuc.kalite.gecerli}
    for g in sonuc.yazilan:
        s.add(PazarApiGozlemi(kaynak=g.kaynak, urun_anahtari=g.urun_anahtari, zaman=g.zaman, fiyat=g.fiyat, ad=g.ad, marka=g.marka,
                              kategori=g.kategori, satici=g.satici, stokta=g.stokta, puan=g.puan, degerlendirme_sayisi=g.degerlendirme_sayisi,
                              kampanyalar=list(g.kampanyalar), istek_kimligi=g.istek_kimligi, ham_ozet=g.ham_ozet,
                              kalite="supheli" if g.urun_anahtari in supheli else "ok"))
    for g in sonuc.kalite.gecerli:                       # değişim sayaçları dinamik sıklığı besler
        k = kayitlar[g.urun_anahtari]
        if g.urun_anahtari in yazilan and onceki_fiyat[g.urun_anahtari] is not None and onceki_fiyat[g.urun_anahtari] != g.fiyat:
            k.son_degisim, k.degisim_sayisi_30g, k.ardisik_degismeyen = simdi, k.degisim_sayisi_30g + 1, 0
        elif g.urun_anahtari not in yazilan:
            k.ardisik_degismeyen += 1
    s.flush()
    return sonuc


def kalite_olcumu(s: Session, kaynak: str, simdi: dt.datetime | None = None) -> dict:
    """Kaynak bazında veri kalitesi: tamlık, tazelik, şüpheli oran, kredi kullanımı."""
    simdi = simdi or dt.datetime.now(dt.timezone.utc)
    n = s.scalar(select(func.count()).select_from(PazarApiGozlemi).where(PazarApiGozlemi.kaynak == kaynak)) or 0
    if n == 0:
        return {"kaynak": kaynak, "gozlem": 0, "yeterli": False, "mesaj": "Henüz gözlem yok; canlı veri toplanmadı."}

    def say(kosul):
        return s.scalar(select(func.count()).select_from(PazarApiGozlemi).where(PazarApiGozlemi.kaynak == kaynak, kosul)) or 0
    yedi = simdi - dt.timedelta(days=7)
    harcama = s.scalar(select(func.coalesce(func.sum(PazarApiKrediDefteri.kredi), 0)).where(
        PazarApiKrediDefteri.kaynak == kaynak, PazarApiKrediDefteri.zaman >= simdi.replace(day=1, hour=0, minute=0, second=0, microsecond=0)))
    hata = s.scalar(select(func.count()).select_from(PazarApiKrediDefteri).where(PazarApiKrediDefteri.kaynak == kaynak,
                                                                                  PazarApiKrediDefteri.durum == "hata"))
    return {"kaynak": kaynak, "yeterli": True, "gozlem": n,
            "tamlik_yuzde": {a: round(say(getattr(PazarApiGozlemi, a).isnot(None)) / n * 100, 1) for a in ("marka", "kategori", "puan", "stokta", "satici")},
            "taze_7g_yuzde": round(say(PazarApiGozlemi.zaman >= yedi) / n * 100, 1), "supheli_yuzde": round(say(PazarApiGozlemi.kalite == "supheli") / n * 100, 1),
            "bu_ay_kredi": int(harcama), "hatali_istek": int(hata),
            "ilk_gozlem": s.scalar(select(func.min(PazarApiGozlemi.zaman)).where(PazarApiGozlemi.kaynak == kaynak)).isoformat(),
            "son_gozlem": s.scalar(select(func.max(PazarApiGozlemi.zaman)).where(PazarApiGozlemi.kaynak == kaynak)).isoformat()}
