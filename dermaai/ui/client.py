"""Arayüzün tek veri erişim noktası.

* YerelIstemci: servis katmanını aynı süreçte çağırır (tek kutulu kurulum).
* HttpIstemci: DERMAAI_API_URL tanımlıysa FastAPI'ye HTTP ile bağlanır (Docker / ayrık kurulum).
Filtre sözlüğündeki "mod" anahtarı veri modunu seçer: "gercek" (varsayılan) ya da "demo".
"""
from __future__ import annotations

from dataclasses import asdict

import pandas as pd
import requests

from ..config import ayarlar


class IstemciHatasi(Exception):
    def __init__(self, mesaj: str, kod: int | None = None, istek_id: str | None = None):
        super().__init__(mesaj)
        self.kod, self.istek_id = kod, istek_id


class AbonelikHatasi(IstemciHatasi):
    pass


def _df(x):
    return pd.DataFrame(x) if isinstance(x, list) else x


def _dfler(d):
    if not isinstance(d, dict):
        return d
    return {k: (_df(v) if isinstance(v, list) and (not v or isinstance(v[0], dict)) else _dfler(v)) for k, v in d.items()}


def _ayir(f: dict | None) -> tuple[dict, str]:
    f = dict(f or {})
    mod = f.pop("mod", None) or "gercek"
    return f, mod


class YerelIstemci:
    def __init__(self):
        from ..db.session import oturum
        self._oturum = oturum
        self.kullanici_id: int | None = None
        self.oturum_id: str | None = None

    def _kul(self, s):
        from ..db.models import Kullanici
        from ..services import sessions
        k = s.get(Kullanici, self.kullanici_id) if self.kullanici_id else None
        if k is None or not k.aktif or not sessions.yetkili(s, k.id, getattr(self, "oturum_id", None)):
            raise IstemciHatasi("Oturum geçersiz. Lütfen yeniden giriş yapın.", 401)
        return k

    def _yazar(self, s):
        from ..services import accounts
        k = self._kul(s)
        accounts.yazma_yetkisi(k)
        return k

    def _cagir(self, fn):
        from ..services import accounts, billing, collection, plans
        try:
            with self._oturum() as s:
                return fn(s)
        except plans.AbonelikGerekli as e:
            raise AbonelikHatasi(str(e), 402) from e
        except plans.PlanLimitiAsildi as e:
            raise IstemciHatasi(str(e), 402) from e
        except accounts.YetkiHatasi as e:
            raise IstemciHatasi(str(e), 403) from e
        except (collection.ToplamaDevreDisi, billing.OdemeHatasi, ValueError) as e:
            raise IstemciHatasi(str(e), 400) from e
        except RuntimeError as e:
            raise IstemciHatasi("Sunucu yapılandırması eksik. Yöneticinize başvurun.", 500) from e

    def _veri(self, s, f):
        from ..services import analysis
        k = self._kul(s)
        kw, mod = _ayir(f)
        return analysis.veri(s, analysis.Filtre(**kw), k.organizasyon_id, mod), k, mod

    # -- kimlik
    def giris(self, eposta, sifre, kod=None):
        from ..services import accounts, sessions
        from ..services.security import token_coz
        def giris(s):
            k = accounts.kimlik_dogrula(s, eposta, sifre)
            sessions.mfa_dogrula(s, k, kod)
            return k.id, token_coz(sessions.baslat(s, k)["access_token"])["sid"]
        try:
            self.kullanici_id, self.oturum_id = self._cagir(giris)
        except sessions.MfaGerekli as e:
            raise IstemciHatasi("Doğrulama uygulamanızdaki kodu veya bir kurtarma kodunu girin.", 401) from e

    def cikis(self):
        from ..services import sessions
        if self.oturum_id:
            try:
                self._cagir(lambda s: sessions.iptal_et(s, self._kul(s), self.oturum_id))
            except IstemciHatasi as e:
                if e.kod != 401:
                    raise
        self.kullanici_id = self.oturum_id = None

    def kayit(self, organizasyon, eposta, sifre, ad_soyad=None):
        from ..services import accounts
        self._cagir(lambda s: accounts.kayit(s, organizasyon, eposta, sifre, ad_soyad))
        self.giris(eposta, sifre)

    def ben(self):
        from ..services import plans
        def f(s):
            k = self._kul(s)
            o = k.organizasyon
            kod = plans.etkin_plan_kodu(o)
            return {"id": k.id, "eposta": k.eposta, "ad_soyad": k.ad_soyad, "rol": k.rol,
                    "organizasyon": {"id": o.id, "ad": o.ad, "etkin_plan": kod, "etkin_plan_adi": plans.plan(kod).ad if kod else None,
                                     "abonelik_durumu": o.abonelik_durumu, "abonelik_bitis": o.abonelik_bitis}}
        return self._cagir(f)

    # -- veri & analiz
    def kaynak(self, mod="gercek"):
        from ..services import analysis
        return self._cagir(lambda s: (self._kul(s), analysis.kaynak_bilgisi(s, mod))[1])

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
            df, k, mod = self._veri(s, f)
            return analysis.yz_analizi(s, df, k.organizasyon_id, favori_dahil, min_support, min_confidence, kume, mod)
        return self._cagir(g)

    def danisman(self, f=None, bolge=None, llm=False, soru=None):
        from ..services import analysis
        def g(s):
            df, k, mod = self._veri(s, f)
            r = analysis.danisman(s, df, k.organizasyon_id, k.id, bolge, llm, soru, mod)
            r["icgoruler"] = [asdict(i) for i in r["icgoruler"]]
            return r
        return self._cagir(g)

    def fiyat(self, f=None):
        from ..services import analysis, plans
        def g(s):
            k = self._kul(s)
            kw, mod = _ayir(f)
            return analysis.fiyat_takibi(s, analysis.Filtre(**kw), mod, k.organizasyon_id)
        return self._cagir(g)

    def rapor(self, f, bicim, kapsam):
        from ..services import analysis
        def g(s):
            df, k, mod = self._veri(s, f)
            return analysis.rapor(s, df, bicim, kapsam, k.organizasyon_id, mod)
        return self._cagir(g)

    def satis(self):
        from ..services import analysis
        return self._cagir(lambda s: analysis.satis_raporu(s, self._kul(s).organizasyon_id))

    def fiyat_endeksi(self, f=None, grup="bolge"):
        from ..services import analysis
        def g(s):
            k = self._kul(s)
            kw, mod = _ayir(f)
            return analysis.fiyat_endeksi(s, analysis.Filtre(**kw), k.organizasyon_id, mod, grup)
        return self._cagir(g)

    def saglayicilar(self):
        from .. import providers
        return self._cagir(lambda s: [asdict(d) for d in providers.durumlar(s, self._kul(s).organizasyon_id)])

    def _satici_yonetici(self, s):
        from ..services import accounts
        k = self._kul(s)
        if k.rol not in accounts.YONETIM_ROLLERI:
            raise accounts.YetkiHatasi("Yönetici yetkisi gerekir.")
        return k

    def satici_test(self):
        from ..services import collection, plans
        def g(s):
            k = self._satici_yonetici(s)
            plans.ozellik_gerekli(k.organizasyon, "satici_api", "Satıcı API bağlantısı Professional ve Enterprise planlarda vardır.")
            return collection.satici_baglanti_testi(s, k.organizasyon_id)
        return self._cagir(g)

    def satici_sil(self):
        from ..services import collection
        return self._cagir(lambda s: collection.satici_baglantisi_sil(s, self._satici_yonetici(s).organizasyon_id))

    # -- ticari
    def takip_listesi(self):
        from ..services import commercial
        return self._cagir(lambda s: commercial.takip_listesi(s, self._kul(s).organizasyon_id))

    def takip_ekle(self, tur, referans, etiket=None):
        from ..services import commercial
        self._cagir(lambda s: commercial.takip_ekle(s, self._yazar(s).organizasyon_id, tur, referans, etiket))

    def takip_sil(self, oid):
        from ..services import commercial
        self._cagir(lambda s: commercial.takip_sil(s, self._yazar(s).organizasyon_id, oid))

    def alarmlar(self):
        from ..services import commercial
        return self._cagir(lambda s: commercial.alarmlar(s, self._kul(s).organizasyon_id))

    def alarm_ekle(self, urun_id, kural, esik):
        from ..services import commercial
        self._cagir(lambda s: commercial.alarm_ekle(s, self._yazar(s).organizasyon_id, int(urun_id), kural, float(esik)))

    def alarm_sil(self, aid):
        from ..services import commercial
        self._cagir(lambda s: commercial.alarm_sil(s, self._yazar(s).organizasyon_id, aid))

    def alarm_olaylari(self):
        from ..services import commercial
        return self._cagir(lambda s: commercial.alarm_olaylari(s, self._kul(s).organizasyon_id))

    # -- veri kaynakları
    def taramalar(self):
        from ..services import dataset
        return self._cagir(lambda s: dataset.taramalar(s, self._kul(s).organizasyon_id))

    def tarama(self, tid):
        from ..services import dataset
        def g(s):
            k = self._kul(s)
            d = dataset.tarama_detay(s, tid)
            if d is None:
                return None
            t = d["tarama"]
            if t.kaynak == "trendyol_seller_api" and (t.parametreler or {}).get("organizasyon_id") != k.organizasyon_id:
                return None
            return {"id": t.id, "kaynak": t.kaynak, "durum": t.durum, "kapsama": t.kapsama, "terfi": t.terfi,
                    "karantina": t.karantina, "terfi_gerekceleri": t.terfi_gerekceleri, "kalite": d["kalite"],
                    "hatalar": d["hatalar"], "notlar": t.notlar}
        return self._cagir(g)

    def satici_baglanti(self, satici_id, anahtar, sir):
        from ..services import accounts, collection, plans
        def g(s):
            k = self._kul(s)
            if k.rol not in accounts.YONETIM_ROLLERI:
                raise accounts.YetkiHatasi("Yönetici yetkisi gerekir.")
            plans.ozellik_gerekli(k.organizasyon, "satici_api", "Satıcı API bağlantısı Professional ve Enterprise planlarda vardır.")
            collection.satici_baglantisi_kaydet(s, k.organizasyon_id, satici_id, anahtar, sir)
        self._cagir(g)

    def satici_senkron(self, gun=30):
        from ..services import accounts, collection, plans
        def g(s):
            k = self._kul(s)
            if k.rol not in accounts.YONETIM_ROLLERI:
                raise accounts.YetkiHatasi("Yönetici yetkisi gerekir.")
            plans.ozellik_gerekli(k.organizasyon, "satici_api", "Satıcı API bağlantısı Professional ve Enterprise planlarda vardır.")
            t = collection.satici_senkron(s, k.organizasyon_id, gun)
            return {"tarama_id": t.id, "durum": t.durum, "satir": t.kayit_sayisi}
        return self._cagir(g)

    # -- hesap & abonelik
    def planlar(self):
        from ..services import plans
        return [{**p.__dict__, "aylik_fiyat": p.aylik_fiyat} for p in plans.PLANLAR.values()]

    def abonelik(self):
        from ..services import billing, plans
        def g(s):
            k = self._kul(s)
            o = k.organizasyon
            return {"etkin_plan": plans.etkin_plan_kodu(o), "abonelik_durumu": o.abonelik_durumu, "abonelik_bitis": o.abonelik_bitis,
                    "talepler": pd.DataFrame([{"id": t.id, "plan_kodu": t.plan_kodu, "durum": t.durum, "olusturma": t.olusturma}
                                              for t in billing.talepler(s, k.organizasyon_id)])}
        return self._cagir(g)

    def plan_talebi(self, kod):
        from ..services import billing
        return self._cagir(lambda s: billing.plan_talebi(s, self._kul(s), kod))

    def llm_kullanim(self):
        from ..services import accounts, llm_usage
        def g(s):
            k = self._kul(s)
            if k.rol not in accounts.YONETIM_ROLLERI:
                raise accounts.YetkiHatasi("Yönetici yetkisi gerekir.")
            return llm_usage.ozet(s, k.organizasyon_id)
        return self._cagir(g)

    def kullanicilar(self):
        from ..services import accounts
        def g(s):
            k = self._kul(s)
            if k.rol not in accounts.YONETIM_ROLLERI:
                raise accounts.YetkiHatasi("Yönetici yetkisi gerekir.")
            return pd.DataFrame([{"id": u.id, "eposta": u.eposta, "ad_soyad": u.ad_soyad, "rol": u.rol, "aktif": u.aktif}
                                 for u in accounts.kullanicilar(s, k.organizasyon_id)])
        return self._cagir(g)

    def kullanici_ekle(self, eposta, sifre, rol, ad_soyad=None):
        from ..services import accounts
        self._cagir(lambda s: accounts.kullanici_ekle(s, self._kul(s), eposta, sifre, rol, ad_soyad))

    def kullanici_durum(self, kid, aktif):
        from ..services import accounts
        self._cagir(lambda s: accounts.kullanici_durumu(s, self._kul(s), kid, aktif))


class HttpIstemci:
    """Aynı arayüz, FastAPI üzerinden."""

    def __init__(self, taban: str, istemci_ip=None):
        self.istemci_ip = istemci_ip  # tarayıcı IP'si: API hız sınırı tüm arayüz kullanıcılarını tek IP saymasın
        self.taban = taban.rstrip("/")
        self.token: str | None = None
        self.refresh_token: str | None = None
        self.http = requests.Session()

    def _istek(self, yontem, yol, params=None, json=None, ham=False, yeniden=True):
        bas = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        ip = self.istemci_ip() if self.istemci_ip else None
        if ip:
            bas["X-Forwarded-For"] = ip
        try:
            r = self.http.request(yontem, f"{self.taban}{yol}", params=params, json=json, headers=bas, timeout=120,
                                  allow_redirects=False)
        except requests.RequestException:
            raise IstemciHatasi("Sunucuya ulaşılamıyor. Biraz sonra tekrar deneyin.", 503)
        if r.status_code == 401 and yeniden and getattr(self, "refresh_token", None) and yol not in {"/auth/giris", "/auth/kayit"}:
            jetonlar = self._istek("POST", "/auth/yenile", json={"refresh_token": self.refresh_token}, yeniden=False)
            self.token, self.refresh_token = jetonlar["access_token"], jetonlar["refresh_token"]
            return self._istek(yontem, yol, params, json, ham, yeniden=False)
        if r.status_code >= 300:
            try:
                g = r.json()
                mesaj, rid = g.get("detail"), g.get("istek_id")
            except ValueError:
                mesaj, rid = "Beklenmeyen yanıt.", None
            hata = AbonelikHatasi if r.status_code == 402 and "Deneme" in str(mesaj) else IstemciHatasi
            raise hata(str(mesaj), r.status_code, rid or r.headers.get("X-Request-ID"))
        return r.content if ham else r.json()

    @staticmethod
    def _p(f):
        kw, mod = _ayir(f)
        eslem = {"bolgeler": "bolge", "kategoriler": "kategori", "markalar": "marka"}
        return {**{eslem.get(k, k): v for k, v in kw.items() if v not in (None, [], "")}, "mod": mod}

    def giris(self, eposta, sifre, kod=None):
        alanlar = {"eposta": eposta, "sifre": sifre, **({"kod": kod} if kod else {})}
        jetonlar = self._istek("POST", "/auth/giris", json=alanlar)
        self.token, self.refresh_token = jetonlar["access_token"], jetonlar.get("refresh_token")

    def cikis(self):
        if self.token:
            try:
                self._istek("POST", "/auth/cikis")
            except IstemciHatasi as e:
                if e.kod not in {401, 404}:
                    raise
        self.token = self.refresh_token = None

    def kayit(self, organizasyon, eposta, sifre, ad_soyad=None):
        self._istek("POST", "/auth/kayit", json={"organizasyon": organizasyon, "eposta": eposta, "sifre": sifre, "ad_soyad": ad_soyad})
        self.giris(eposta, sifre)

    def ben(self):
        return self._istek("GET", "/ben")

    def kaynak(self, mod="gercek"):
        return self._istek("GET", "/veri/kaynak", params={"mod": mod})

    def _bos_veya(self, yol, params):
        try:
            return self._istek("GET", yol, params=params)
        except IstemciHatasi as e:
            if e.kod == 404:
                return None
            raise

    def veri(self, f=None):
        r = self._bos_veya("/urunler", {**self._p(f), "limit": 5000})
        return pd.DataFrame() if r is None else _df(r)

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

    def satis(self):
        return _dfler(self._istek("GET", "/satis/ozet"))

    def fiyat_endeksi(self, f=None, grup="bolge"):
        return _dfler(self._istek("GET", "/fiyat/endeks", params={**self._p(f), "grup": grup}))

    def saglayicilar(self):
        return self._istek("GET", "/veri/saglayicilar")

    def satici_test(self):
        return self._istek("POST", "/satici/test")

    def satici_sil(self):
        return self._istek("DELETE", "/satici/baglanti")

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
        return _dfler(self._bos_veya(f"/taramalar/{tid}", None))

    def satici_baglanti(self, satici_id, anahtar, sir):
        self._istek("POST", "/satici/baglanti", json={"satici_id": satici_id, "api_anahtari": anahtar, "api_sirri": sir})

    def satici_senkron(self, gun=30):
        return self._istek("POST", "/satici/senkron", params={"gun": gun})

    def planlar(self):
        return self._istek("GET", "/planlar")

    def abonelik(self):
        return _dfler(self._istek("GET", "/abonelik"))

    def plan_talebi(self, kod):
        return self._istek("POST", "/abonelik/talep", json={"plan_kodu": kod})

    def llm_kullanim(self):
        return self._istek("GET", "/llm/kullanim")

    def kullanicilar(self):
        return _df(self._istek("GET", "/kullanicilar"))

    def kullanici_ekle(self, eposta, sifre, rol, ad_soyad=None):
        self._istek("POST", "/kullanicilar", json={"eposta": eposta, "sifre": sifre, "rol": rol, "ad_soyad": ad_soyad})

    def kullanici_durum(self, kid, aktif):
        self._istek("PATCH", f"/kullanicilar/{kid}", params={"aktif": aktif})


def istemci_olustur(istemci_ip=None):
    url = ayarlar().api_url
    return HttpIstemci(url, istemci_ip) if url else YerelIstemci()
