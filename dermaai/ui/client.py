"""Arayüzün tek veri erişim noktası.

* YerelIstemci: servis katmanını aynı süreçte çağırır (tek kutulu kurulum, Streamlit Cloud).
* HttpIstemci: DERMAAI_API_URL tanımlıysa FastAPI'ye HTTP ile bağlanır (Docker / ayrık kurulum).
Arayüz kodu veritabanını, ORM'i ya da analiz modüllerini doğrudan içe aktarmaz.
"""
from __future__ import annotations

from dataclasses import asdict

import pandas as pd
import requests

from ..config import ayarlar


class IstemciHatasi(Exception):
    pass


def _df(x):
    return pd.DataFrame(x) if isinstance(x, list) else x


def _dfler(d: dict) -> dict:
    return {k: (_df(v) if isinstance(v, list) and (not v or isinstance(v[0], dict)) else
                (_dfler(v) if isinstance(v, dict) else v)) for k, v in d.items()}


class YerelIstemci:
    def __init__(self):
        from ..db.session import oturum
        self._oturum = oturum
        self.kullanici_id: int | None = None

    # -- yardımcılar
    def _kul(self, s):
        from ..db.models import Kullanici
        k = s.get(Kullanici, self.kullanici_id) if self.kullanici_id else None
        if k is None or not k.aktif:
            raise IstemciHatasi("Oturum geçersiz. Lütfen yeniden giriş yapın.")
        return k

    def _cagir(self, fn):
        from ..services import accounts, collection, plans
        try:
            with self._oturum() as s:
                return fn(s)
        except (accounts.YetkiHatasi, plans.PlanLimitiAsildi, collection.ToplamaDevreDisi, ValueError, RuntimeError) as e:
            raise IstemciHatasi(str(e)) from e

    def _veri(self, s, f):
        from ..services import analysis
        k = self._kul(s)
        return analysis.veri(s, analysis.Filtre(**f) if f else None, k.organizasyon_id), k

    # -- kimlik
    def giris(self, eposta, sifre):
        from ..services import accounts
        k, _ = self._cagir(lambda s: accounts.giris(s, eposta, sifre))
        self.kullanici_id = k.id

    def kayit(self, organizasyon, eposta, sifre, ad_soyad=None):
        from ..services import accounts
        self._cagir(lambda s: accounts.kayit(s, organizasyon, eposta, sifre, ad_soyad))
        self.giris(eposta, sifre)

    def ben(self):
        from ..services import plans
        def f(s):
            k = self._kul(s)
            o = k.organizasyon
            p = plans.plan(o.plan_kodu)
            return {"id": k.id, "eposta": k.eposta, "ad_soyad": k.ad_soyad, "rol": k.rol,
                    "organizasyon": {"id": o.id, "ad": o.ad, "plan": p.kod, "plan_adi": p.ad,
                                     "abonelik_durumu": o.abonelik_durumu, "abonelik_bitis": o.abonelik_bitis}}
        return self._cagir(f)

    # -- veri & analiz
    def kaynak(self):
        from ..services import analysis
        return self._cagir(lambda s: (self._kul(s), analysis.kaynak_bilgisi(s))[1])

    def veri(self, f=None):
        return self._cagir(lambda s: self._veri(s, f)[0])

    def genel(self, f=None):
        from ..services import analysis
        return self._cagir(lambda s: analysis.genel_bakis(self._veri(s, f)[0]))

    def kategori(self, f=None, grup="yaprak_kategori"):
        from ..services import analysis
        return self._cagir(lambda s: analysis.kategori_analizi(self._veri(s, f)[0], grup))

    def urun(self, f=None):
        from ..services import analysis
        return self._cagir(lambda s: analysis.urun_analizi(self._veri(s, f)[0]))

    def marka(self, f=None, rakipler=None):
        from ..services import analysis
        return self._cagir(lambda s: analysis.marka_analizi(self._veri(s, f)[0], rakipler))

    def yz(self, f=None, favori_dahil=False, min_support=0.01, min_confidence=0.2, kume=None):
        from ..services import analysis
        def g(s):
            df, k = self._veri(s, f)
            return analysis.yz_analizi(s, df, k.organizasyon_id, favori_dahil, min_support, min_confidence, kume)
        return self._cagir(g)

    def danisman(self, f=None, bolge=None, llm=False, soru=None):
        from ..services import analysis, plans
        def g(s):
            df, k = self._veri(s, f)
            if llm and not plans.ozellik_var_mi(k.organizasyon.plan_kodu, "ai_danisman"):
                raise plans.PlanLimitiAsildi("AI danışman Profesyonel ve Kurumsal planlarda vardır.")
            r = analysis.danisman(s, df, bolge, llm, soru)
            r["icgoruler"] = [asdict(i) for i in r["icgoruler"]]
            return r
        return self._cagir(g)

    def fiyat(self, f=None):
        from ..services import analysis
        return self._cagir(lambda s: (self._kul(s), analysis.fiyat_takibi(s, analysis.Filtre(**f) if f else None))[1])

    def rapor(self, f, bicim, kapsam):
        from ..services import analysis
        def g(s):
            df, k = self._veri(s, f)
            return analysis.rapor(s, df, bicim, kapsam, k.organizasyon_id)
        return self._cagir(g)

    # -- ticari
    def takip_listesi(self):
        from ..services import commercial
        return self._cagir(lambda s: commercial.takip_listesi(s, self._kul(s).organizasyon_id))

    def takip_ekle(self, tur, referans, etiket=None):
        from ..services import commercial
        self._cagir(lambda s: commercial.takip_ekle(s, self._kul(s).organizasyon_id, tur, referans, etiket))

    def takip_sil(self, oid):
        from ..services import commercial
        self._cagir(lambda s: commercial.takip_sil(s, self._kul(s).organizasyon_id, oid))

    def alarmlar(self):
        from ..services import commercial
        return self._cagir(lambda s: commercial.alarmlar(s, self._kul(s).organizasyon_id))

    def alarm_ekle(self, urun_id, kural, esik):
        from ..services import commercial
        self._cagir(lambda s: commercial.alarm_ekle(s, self._kul(s).organizasyon_id, urun_id, kural, esik))

    def alarm_sil(self, aid):
        from ..services import commercial
        self._cagir(lambda s: commercial.alarm_sil(s, self._kul(s).organizasyon_id, aid))

    def alarm_olaylari(self):
        from ..services import commercial
        return self._cagir(lambda s: commercial.alarm_olaylari(s, self._kul(s).organizasyon_id))

    # -- veri toplama & kalite
    def taramalar(self):
        from ..services import dataset
        return self._cagir(lambda s: (self._kul(s), dataset.taramalar(s))[1])

    def tarama(self, tid):
        from ..services import dataset
        def g(s):
            self._kul(s)
            d = dataset.tarama_detay(s, tid)
            if d is None:
                return None
            t = d["tarama"]
            return {"id": t.id, "kaynak": t.kaynak, "durum": t.durum, "kapsama": t.kapsama, "terfi": t.terfi,
                    "terfi_gerekceleri": t.terfi_gerekceleri, "kalite": d["kalite"], "hatalar": d["hatalar"], "notlar": t.notlar}
        return self._cagir(g)

    def kamu_tarama(self, sayfa, gunluk=print):
        from ..services import accounts, collection
        def g(s):
            if self._kul(s).rol not in accounts.YONETIM_ROLLERI:
                raise accounts.YetkiHatasi("Tarama başlatmak için yönetici yetkisi gerekir.")
            t = collection.kamu_taramasi(s, sayfa=sayfa, gunluk=gunluk)
            return {"tarama_id": t.id, "durum": t.durum, "terfi": t.terfi, "gerekceler": t.terfi_gerekceleri}
        return self._cagir(g)

    def satici_baglanti(self, satici_id, anahtar, sir):
        from ..services import accounts, collection, plans
        def g(s):
            k = self._kul(s)
            if k.rol not in accounts.YONETIM_ROLLERI:
                raise accounts.YetkiHatasi("Yönetici yetkisi gerekir.")
            if not plans.ozellik_var_mi(k.organizasyon.plan_kodu, "satici_api"):
                raise plans.PlanLimitiAsildi("Satıcı API bağlantısı Profesyonel ve Kurumsal planlarda vardır.")
            collection.satici_baglantisi_kaydet(s, k.organizasyon_id, satici_id, anahtar, sir)
        self._cagir(g)

    def satici_senkron(self, gun=30):
        from ..services import collection
        def g(s):
            t = collection.satici_senkron(s, self._kul(s).organizasyon_id, gun)
            return {"tarama_id": t.id, "durum": t.durum, "satir": t.kayit_sayisi}
        return self._cagir(g)

    def satici_ozet(self):
        from ..services import analysis
        return self._cagir(lambda s: analysis.satici_ozeti(s, self._kul(s).organizasyon_id))

    # -- hesap & abonelik
    def planlar(self):
        from ..services import plans
        return [{**p.__dict__, "aylik_fiyat": p.aylik_fiyat} for p in plans.PLANLAR.values()]

    def plan_degistir(self, kod):
        from ..services import accounts
        self._cagir(lambda s: accounts.plan_degistir(s, self._kul(s), kod))

    def kullanicilar(self):
        from ..services import accounts
        return self._cagir(lambda s: pd.DataFrame([{"id": u.id, "eposta": u.eposta, "ad_soyad": u.ad_soyad, "rol": u.rol,
                                                    "aktif": u.aktif} for u in accounts.kullanicilar(s, self._kul(s).organizasyon_id)]))

    def kullanici_ekle(self, eposta, sifre, rol, ad_soyad=None):
        from ..services import accounts
        self._cagir(lambda s: accounts.kullanici_ekle(s, self._kul(s), eposta, sifre, rol, ad_soyad))

    def kullanici_durum(self, kid, aktif):
        from ..services import accounts
        self._cagir(lambda s: accounts.kullanici_durumu(s, self._kul(s), kid, aktif))


class HttpIstemci:
    """Aynı arayüz, FastAPI üzerinden."""

    def __init__(self, taban: str):
        self.taban = taban.rstrip("/")
        self.token: str | None = None
        self.http = requests.Session()

    def _istek(self, yontem, yol, params=None, json=None, ham=False):
        bas = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        r = self.http.request(yontem, f"{self.taban}{yol}", params=params, json=json, headers=bas, timeout=120)
        if r.status_code >= 400:
            try:
                mesaj = r.json().get("detail")
            except ValueError:
                mesaj = r.text[:200]
            raise IstemciHatasi(str(mesaj))
        return r.content if ham else r.json()

    @staticmethod
    def _p(f):
        if not f:
            return {}
        eslem = {"bolgeler": "bolge", "kategoriler": "kategori", "markalar": "marka"}
        return {eslem.get(k, k): v for k, v in f.items() if v not in (None, [], "")}

    def giris(self, eposta, sifre):
        self.token = self._istek("POST", "/auth/giris", json={"eposta": eposta, "sifre": sifre})["access_token"]

    def kayit(self, organizasyon, eposta, sifre, ad_soyad=None):
        self._istek("POST", "/auth/kayit", json={"organizasyon": organizasyon, "eposta": eposta, "sifre": sifre, "ad_soyad": ad_soyad})
        self.giris(eposta, sifre)

    def ben(self):
        return self._istek("GET", "/ben")

    def kaynak(self):
        return self._istek("GET", "/veri/kaynak")

    def veri(self, f=None):
        return _df(self._istek("GET", "/urunler", params={**self._p(f), "limit": 5000}))

    def genel(self, f=None):
        return _dfler(self._istek("GET", "/analiz/genel", params=self._p(f)))

    def kategori(self, f=None, grup="yaprak_kategori"):
        return _dfler(self._istek("GET", "/analiz/kategori", params={**self._p(f), "grup": grup}))

    def urun(self, f=None):
        return _dfler(self._istek("GET", "/analiz/urun", params=self._p(f)))

    def marka(self, f=None, rakipler=None):
        return _dfler(self._istek("GET", "/analiz/marka", params={**self._p(f), "rakip": rakipler or []}))

    def yz(self, f=None, favori_dahil=False, min_support=0.01, min_confidence=0.2, kume=None):
        p = {**self._p(f), "favori_dahil": favori_dahil, "min_support": min_support, "min_confidence": min_confidence}
        if kume:
            p["kume"] = kume
        return _dfler(self._istek("GET", "/analiz/yz", params=p))

    def danisman(self, f=None, bolge=None, llm=False, soru=None):
        return self._istek("GET", "/analiz/danisman", params={**self._p(f), "bolge_odak": bolge, "llm": llm, "soru": soru})

    def fiyat(self, f=None):
        return _dfler(self._istek("GET", "/fiyat/takip", params=self._p(f)))

    def rapor(self, f, bicim, kapsam):
        return self._istek("GET", "/rapor", params={**self._p(f), "bicim": bicim, "kapsam": kapsam}, ham=True)

    def takip_listesi(self):
        return _df(self._istek("GET", "/takip"))

    def takip_ekle(self, tur, referans, etiket=None):
        self._istek("POST", "/takip", json={"tur": tur, "referans": str(referans), "etiket": etiket})

    def takip_sil(self, oid):
        self._istek("DELETE", f"/takip/{oid}")

    def alarmlar(self):
        return _df(self._istek("GET", "/alarmlar"))

    def alarm_ekle(self, urun_id, kural, esik):
        self._istek("POST", "/alarmlar", json={"urun_id": int(urun_id), "kural": kural, "esik": float(esik)})

    def alarm_sil(self, aid):
        self._istek("DELETE", f"/alarmlar/{aid}")

    def alarm_olaylari(self):
        return _df(self._istek("GET", "/alarmlar/olaylar"))

    def taramalar(self):
        return _df(self._istek("GET", "/taramalar"))

    def tarama(self, tid):
        return _dfler(self._istek("GET", f"/taramalar/{tid}"))

    def kamu_tarama(self, sayfa, gunluk=print):
        return self._istek("POST", "/taramalar/kamu", params={"sayfa": sayfa})

    def satici_baglanti(self, satici_id, anahtar, sir):
        self._istek("POST", "/satici/baglanti", json={"satici_id": satici_id, "api_anahtari": anahtar, "api_sirri": sir})

    def satici_senkron(self, gun=30):
        return self._istek("POST", "/satici/senkron", params={"gun": gun})

    def satici_ozet(self):
        return _df(self._istek("GET", "/satici/ozet"))

    def planlar(self):
        return self._istek("GET", "/planlar")

    def plan_degistir(self, kod):
        self._istek("POST", f"/plan/{kod}")

    def kullanicilar(self):
        return _df(self._istek("GET", "/kullanicilar"))

    def kullanici_ekle(self, eposta, sifre, rol, ad_soyad=None):
        self._istek("POST", "/kullanicilar", json={"eposta": eposta, "sifre": sifre, "rol": rol, "ad_soyad": ad_soyad})

    def kullanici_durum(self, kid, aktif):
        self._istek("PATCH", f"/kullanicilar/{kid}", params={"aktif": aktif})


def istemci_olustur():
    url = ayarlar().api_url
    return HttpIstemci(url) if url else YerelIstemci()
