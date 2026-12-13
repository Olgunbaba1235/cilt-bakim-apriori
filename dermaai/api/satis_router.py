"""Satış/kârlılık, rakip radarı ve kozmetik istihbaratı uçları (main.py'den ayrılmıştır).

Bağımlılıklar (oturum, yetki, JSON dönüşümü) main.py'de tanımlıdır; bu modül main.py'nin SONUNDA içe aktarılır."""
from __future__ import annotations

import datetime as _dt
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..analytics import advisor, formulation, launch, market, profit, reviews, sku_actions
from ..db.models import TakipOgesi
from ..services import aksiyon_yonetimi, analysis, market_context, plans, sales_actions, sessions
from .main import Flt, Kul, Mod, Oturum, Yazar, _agir_istek, _hata, js

router = APIRouter()


class KarlilikIstegi(BaseModel):
    maliyet: float = Field(gt=0, le=1_000_000, description="Birim ürün maliyeti, KDV hariç")
    fiyat: float | None = Field(None, gt=0, le=1_000_000, description="Mevcut/planlanan KDV dahil satış fiyatı")
    komisyon: float = Field(0.15, ge=0, le=0.6)
    kargo: float = Field(0, ge=0, le=100_000)
    kdv: float = Field(0.20, ge=0, le=0.5)
    reklam: float = Field(0, ge=0, le=0.8)
    iade: float = Field(0, ge=0, le=0.9)
    diger: float = Field(0, ge=0, le=100_000)
    min_marj: float = Field(0.10, ge=0, lt=0.9)
    hedef_marj: float = Field(0.25, gt=0, lt=0.9)
    rakip_fiyatlari: list[float] = Field(default_factory=list, max_length=500)
    kategori: str | None = Field(None, max_length=200, description="Verilirse rakip fiyatları aktif katalogdan alınır")
    esneklik: float | None = Field(None, ge=-10, le=0, description="İsteğe bağlı fiyat esnekliği varsayımı (ör. -2); verilmezse yalnız başabaş artış hesaplanır")


@router.post("/analiz/karlilik", tags=["analiz"])
def karlilik(g: KarlilikIstegi, k: Kul, s: Oturum, mod: Mod = "gercek"):
    """Birim ekonomisi, başabaş/hedef fiyat ve rakip konumuna göre fiyat önerisi. Girdi dışında veri toplamaz."""
    try:
        v = profit.Varsayim(g.maliyet, g.komisyon, g.kargo, g.kdv, g.reklam, g.iade, g.diger)
        rakipler, kaynak = list(g.rakip_fiyatlari), "girdi"
        if g.kategori:
            df = analysis.veri(s, analysis.Filtre(kategoriler=[g.kategori]), k.organizasyon_id, mod)
            rakipler = [float(x) for x in df["fiyat"].dropna()] if not df.empty else []
            kaynak = "katalog"
        oneri = profit.fiyat_onerisi(v, rakipler, g.min_marj, g.hedef_marj)
        sonuc = {"oneri": oneri, "rakip_kaynagi": kaynak if rakipler else None}
        if g.fiyat:
            sonuc["mevcut"] = profit.birim_ekonomi(g.fiyat, v)
            sonuc["duyarlilik"] = profit.duyarlilik(v, g.fiyat)
            sonuc["indirim"] = profit.indirim_senaryolari(v, g.fiyat, esneklik=g.esneklik)
        return js(sonuc)
    except Exception as e:
        _hata(e)


class YorumGirdisi(BaseModel):
    metin: str = Field(max_length=reviews.MAKS_UZUNLUK)
    puan: float | None = Field(None, ge=1, le=5)


class YorumAnaliziIstegi(BaseModel):
    yorumlar: list[YorumGirdisi] = Field(max_length=reviews.MAKS_YORUM)


@router.post("/analiz/yorum-sikayet", tags=["analiz"])
def yorum_sikayet(g: YorumAnaliziIstegi, k: Kul):
    """Yetkili olduğunuz yorumlardan duygu dağılımı, şikâyet temaları ve ürün geliştirme fırsatları. Yorumlar saklanmaz, dış servise gönderilmez."""
    try:
        sonuc = reviews.sikayet_analizi([y.model_dump() for y in g.yorumlar])
        sonuc["ihtiyac_firsatlari"] = reviews.ihtiyac_firsatlari(sonuc)
        return js(sonuc)
    except Exception as e:
        _hata(e)


@router.get("/analiz/radar", tags=["analiz"])
def rakip_radari(k: Kul, s: Oturum, f: Flt, mod: Mod = "gercek", limit: int = Query(50, ge=1, le=200)):
    """Son iki gözlem arasındaki değişimler. Katalog taraması ve (izinli) üçüncü taraf pazar gözlemleri ayrı kaynak etiketiyle gelir."""
    try:
        gecmis = analysis.filtreli_gecmis(s, f, k.organizasyon_id, mod)
        izlenen = list(s.scalars(select(TakipOgesi.referans).where(TakipOgesi.organizasyon_id == k.organizasyon_id, TakipOgesi.tur == "marka")))
        sonuc = market_context.radar_birlesik(s, gecmis, izlenen, limit)
        sonuc["izlenen_markalar"] = izlenen
        if not gecmis.empty:
            sonuc.update(analysis.analiz_izi(s, gecmis[gecmis["zaman"] == gecmis["zaman"].max()], mod))
        return js(sonuc)
    except Exception as e:
        _hata(e)


def _son_gozlem(s, f, k, mod):
    g = analysis.filtreli_gecmis(s, f, k.organizasyon_id, mod)
    return g if g.empty else g.sort_values(["zaman", "tarama_id"]).drop_duplicates("urun_id", keep="last")


@router.get("/analiz/formul-benzer", tags=["analiz"])
def formul_benzer(k: Kul, s: Oturum, f: Flt, urun_id: int, mod: Mod = "gercek", n: int = Query(5, ge=1, le=20)):
    """Lisanslı beyanlı INCI listesi olan ürünlerde en benzer formülasyonlar."""
    try:
        return js(formulation.benzer_formuller(_son_gozlem(s, f, k, mod), urun_id, n))
    except Exception as e:
        _hata(e)


@router.get("/analiz/formul-profil", tags=["analiz"])
def formul_profil(k: Kul, s: Oturum, kategori_secimi: str = Query(max_length=200), mod: Mod = "gercek"):
    """Kategorinin standart ve farklılaştırıcı içerikleri (yalnız yeterli lisanslı beyan varsa)."""
    try:
        return js(formulation.kategori_profili(_son_gozlem(s, analysis.Filtre(), k, mod), kategori_secimi))
    except Exception as e:
        _hata(e)


class LansmanIstegi(KarlilikIstegi):
    fiyat: float = Field(gt=0, le=1_000_000)
    yorumlar: list[YorumGirdisi] = Field(default_factory=list, max_length=reviews.MAKS_YORUM,
                                         description="Benzer ürünlerle ilgili, kullanım hakkınız olan yorumlar")
    planlanan_inci: list[str] = Field(default_factory=list, max_length=150)


@router.post("/analiz/lansman", tags=["analiz"])
def lansman(g: LansmanIstegi, k: Kul, s: Oturum, mod: Mod = "gercek"):
    """Ürün lansman asistanı: marj, rekabet, fiyat konumu ve farklılaşma kanıtı; eksik kanıt skora katılmaz."""
    try:
        v = profit.Varsayim(g.maliyet, g.komisyon, g.kargo, g.kdv, g.reklam, g.iade, g.diger)
        rakipler, kat, formul = list(g.rakip_fiyatlari), None, None
        if g.kategori:
            df = analysis.veri(s, analysis.Filtre(kategoriler=[g.kategori]), k.organizasyon_id, mod)
            if not df.empty:
                rakipler = [float(x) for x in df["fiyat"].dropna()]
                o = market.kategori_ozeti(df).iloc[0]
                kat = {"urun": int(o["urun"]), "marka": int(o["marka"]), "hhi": js(o["degerlendirme_yogunlasmasi_hhi"])}
            if g.planlanan_inci:
                formul = formulation.formul_farki(g.planlanan_inci, formulation.kategori_profili(_son_gozlem(s, analysis.Filtre(), k, mod), g.kategori))
        ihtiyac = reviews.ihtiyac_firsatlari(reviews.sikayet_analizi([y.model_dump() for y in g.yorumlar])) if g.yorumlar else None
        return js(launch.degerlendir(v, g.fiyat, rakipler, kat, ihtiyac, formul, g.hedef_marj, g.min_marj))
    except Exception as e:
        _hata(e)


class MaliyetSatiri(BaseModel):
    barkod: str = Field(min_length=1, max_length=64)
    maliyet: float = Field(gt=0, le=1_000_000, description="Birim maliyet, KDV hariç")
    komisyon: float | None = Field(None, ge=0, le=0.6)
    kargo: float | None = Field(None, ge=0, le=100_000)
    kdv: float | None = Field(None, ge=0, le=0.5)
    stok: int | None = Field(None, ge=0, le=10_000_000)


class MaliyetIstegi(BaseModel):
    satirlar: list[MaliyetSatiri] = Field(min_length=1, max_length=sales_actions.MAKS_SATIR)


@router.get("/satis/maliyet", tags=["satıcı"])
def satis_maliyet(k: Kul, s: Oturum):
    try:
        sales_actions._yetki(s, k.organizasyon_id)
        return js({"satirlar": sales_actions.maliyetleri_getir(s, k.organizasyon_id)})
    except Exception as e:
        _hata(e)


@router.post("/satis/maliyet", tags=["satıcı"])
def satis_maliyet_kaydet(g: MaliyetIstegi, k: Yazar, s: Oturum):
    """SKU maliyet ve stok tablosunu ekler/günceller (kendi girdiğiniz değerler; tahmin saklanmaz)."""
    try:
        return js(sales_actions.maliyetleri_kaydet(s, k.organizasyon_id, [x.model_dump() for x in g.satirlar]))
    except Exception as e:
        _hata(e)


@router.get("/satis/aksiyon", tags=["satıcı"])
def satis_aksiyon(k: Kul, s: Oturum, pencere: int = Query(28, ge=7, le=90), butce: float | None = Query(None, gt=0, le=100_000_000, description="Reklam bütçesi senaryosu (TL); verilmezse mevcut toplam harcama")):
    """Haftalık önceliklendirilmiş SKU aksiyonları. Gerçek sipariş ve girilmiş maliyet yoksa uydurma sonuç dönmez."""
    try:
        rapor = sales_actions.haftalik_aksiyon(s, k.organizasyon_id, pencere, butce=butce)
        return js(aksiyon_yonetimi.filtrele(rapor, aksiyon_yonetimi.kayitlar(s, k.organizasyon_id)))
    except Exception as e:
        _hata(e)


@router.get("/satis/kar-dokumu", tags=["satıcı"])
def satis_kar_dokumu(k: Kul, s: Oturum, pencere: int = Query(28, ge=7, le=90),
                     genel_gider: float | None = Query(None, ge=0, le=1_000_000_000, description="Dönem için dolaylı işletme gideri (TL, KDV hariç)"),
                     dagitim: str = Query("ciro", pattern="^(ciro|adet|esit)$")):
    """Gerçek siparişlerden gelir-gider dökümü, önceki dönemle kâr köprüsü ve (verilirse) genel gider dağıtımı. Veri yoksa uydurma sonuç dönmez."""
    try:
        rapor = sales_actions.haftalik_aksiyon(s, k.organizasyon_id, pencere)
        if not rapor.get("yeterli"):
            return js({"yeterli": False, "mesaj": rapor.get("mesaj")})
        d = rapor["kar_dokumu"]
        if genel_gider is not None:
            d = sku_actions.genel_gider_dagit(d, genel_gider, dagitim)
        return js({**d, "donem_tarihleri": rapor["donem"]})
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    except Exception as e:
        _hata(e)


@router.get("/satis/karar-sorulari", tags=["satıcı"])
def satis_karar_sorulari(k: Kul, s: Oturum):
    """Sabit iş sorularına yapılandırılmış yanıt (sonuç, gerekçe, kaynak, aksiyon, belirsizlik, finansal etki). LLM kullanılmaz, veri dışarı gitmez."""
    try:
        rapor = sales_actions.haftalik_aksiyon_onbellekli(s, k.organizasyon_id)       # ham rapor: karar verilen bulgu "yok" sayılmaz
        kay = aksiyon_yonetimi.kayitlar(s, k.organizasyon_id)
        sorular = advisor.karar_sorulari(rapor, rapor.get("kar_dokumu"))
        for q in sorular:
            for u in q.get("urunler") or []:
                r = kay.get(u.get("anahtar"))
                u["karar"] = r.durum if r else "acik"
        return js({"sorular": sorular})
    except Exception as e:
        _hata(e)


class AksiyonKarari(BaseModel):
    anahtar: str = Field(min_length=3, max_length=120)
    durum: str | None = Field(None, pattern="^(acik|inceleniyor|tamamlandi|ertelendi|reddedildi)$")
    not_metni: str | None = Field(None, max_length=500, alias="not")
    ertele_gun: int | None = Field(None, ge=1, le=90)
    uygulama_tarihi: _dt.date | None = None
    oncelik: str | None = Field(None, pattern="^(kritik|yuksek|orta|dusuk|)$")
    versiyon: int | None = Field(None, ge=1)
    model_config = {"populate_by_name": True}


def _aksiyon_hata(e: Exception):
    if isinstance(e, aksiyon_yonetimi.Cakisma):
        raise HTTPException(409, str(e)) from None
    if isinstance(e, aksiyon_yonetimi.Bulunamadi):
        raise HTTPException(404, str(e)) from None
    if isinstance(e, ValueError):
        raise HTTPException(422, str(e)) from None
    _hata(e)


@router.post("/satis/aksiyon-karar", tags=["satıcı"])
def satis_aksiyon_karar(g: AksiyonKarari, k: Yazar, s: Oturum):
    """Önerinin durumunu (inceleniyor/tamamlandı/ertelendi/reddedildi), notunu, önceliğini veya uygulama tarihini kaydeder. Tekrarı zararsızdır."""
    try:
        sonuc = aksiyon_yonetimi.guncelle(s, k, g.anahtar, durum=g.durum, not_metni=g.not_metni, ertele_gun=g.ertele_gun,
                                          uygulama_tarihi=g.uygulama_tarihi, oncelik=g.oncelik, versiyon=g.versiyon)
        if sonuc["degisti"]:
            sessions.olay(s, k, "aksiyon_karari")
        return js(sonuc)
    except HTTPException:
        raise
    except Exception as e:
        _aksiyon_hata(e)


@router.get("/satis/aksiyon-gecmis", tags=["satıcı"])
def satis_aksiyon_gecmis(k: Kul, s: Oturum, anahtar: str = Query(..., min_length=3, max_length=120)):
    try:
        return js(aksiyon_yonetimi.gecmis(s, k.organizasyon_id, anahtar))
    except Exception as e:
        _aksiyon_hata(e)


class AksiyonSonucu(BaseModel):
    anahtar: str = Field(min_length=3, max_length=120)
    gun: int = Field(14, ge=7, le=56)


@router.post("/satis/aksiyon-sonuc", tags=["satıcı"])
def satis_aksiyon_sonuc(g: AksiyonSonucu, k: Yazar, s: Oturum):
    """Uygulama öncesi/sonrası eşit dönemleri karşılaştırır. NEDENSEL kanıt değildir; uyarı yanıtla birlikte döner."""
    if not _agir_istek.acquire(blocking=False):
        raise HTTPException(429, "Analiz kapasitesi dolu. Tekrar deneyin.", headers={"Retry-After": "5"})
    try:
        return js(aksiyon_yonetimi.sonuc_degerlendir(s, k, g.anahtar, g.gun))
    except HTTPException:
        raise
    except Exception as e:
        _aksiyon_hata(e)
    finally:
        _agir_istek.release()


# --------------------------------------------------------------- reklam/kampanya harcaması ve pazar eşleşmeleri
import datetime as _dt  # noqa: E402


class HarcamaSatiri(BaseModel):
    barkod: str = Field(min_length=1, max_length=64)
    tur: str = Field(pattern="^(reklam|kampanya)$")
    bas: _dt.date
    bit: _dt.date
    harcama: float = Field(ge=0, le=100_000_000, description="TL, KDV hariç")


class HarcamaIstegi(BaseModel):
    satirlar: list[HarcamaSatiri] = Field(min_length=1, max_length=sales_actions.MAKS_SATIR)


@router.get("/satis/harcama", tags=["satıcı"])
def satis_harcama(k: Kul, s: Oturum):
    try:
        sales_actions._yetki(s, k.organizasyon_id)
        return js({"satirlar": sales_actions.harcamalari_getir(s, k.organizasyon_id)})
    except Exception as e:
        _hata(e)


@router.post("/satis/harcama", tags=["satıcı"])
def satis_harcama_kaydet(g: HarcamaIstegi, k: Yazar, s: Oturum):
    """SKU reklam/kampanya harcaması (kendi girdiğiniz, KDV hariç TL). Aynı barkod/tür/tarih aralığı güncellenir."""
    try:
        return js(sales_actions.harcamalari_kaydet(s, k.organizasyon_id, [x.model_dump() for x in g.satirlar]))
    except Exception as e:
        _hata(e)


@router.get("/satis/eslesme", tags=["satıcı"])
def satis_eslesme(k: Kul, s: Oturum):
    """Pazar gözlemi ile SKU eşleşmeleri; onay bekleyenler fiyat önerisinde kullanılmaz. Kaynak yoksa boş liste."""
    try:
        sales_actions._yetki(s, k.organizasyon_id)
        return js({"etkin_kaynaklar": market_context.musteriye_sunulabilir(), "eslesmeler": market_context.eslesmeler(s, k.organizasyon_id)})
    except Exception as e:
        _hata(e)


@router.post("/satis/eslesme/{eslesme_id}", tags=["satıcı"])
def satis_eslesme_onay(eslesme_id: int, k: Yazar, s: Oturum, onay: bool = True):
    try:
        sales_actions._yetki(s, k.organizasyon_id)
        if not market_context.eslesme_onayla(s, k.organizasyon_id, eslesme_id, onay):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Eşleşme bulunamadı.")
        return {"onayli": onay}
    except HTTPException:
        raise
    except Exception as e:
        _hata(e)


@router.post("/satis/eslesme-guncelle", tags=["satıcı"])
def satis_eslesme_guncelle(k: Yazar, s: Oturum):
    """SKU'ları izinli pazar kaynaklarıyla yeniden eşleştirir. Yalnız barkod eşitliği otomatik onaylanır."""
    try:
        sales_actions._yetki(s, k.organizasyon_id)
        return js({kaynak: market_context.eslesmeleri_guncelle(s, k.organizasyon_id, kaynak) for kaynak in market_context.musteriye_sunulabilir()})
    except Exception as e:
        _hata(e)


# --------------------------------------------------------------- CSV/Excel ile veri aktarımı ve hakediş mutabakatı
import asyncio  # noqa: E402
import json as _json  # noqa: E402

from fastapi import Request  # noqa: E402
from fastapi.responses import PlainTextResponse  # noqa: E402

from ..services import seller_import  # noqa: E402

AKTARIM_LIMITI = 5 * 1024 * 1024
KABUL_SURESI_SN = 60


@router.get("/satis/sablon/{tur}", tags=["satıcı"])
def satis_sablon(tur: str, k: Kul):
    try:
        return PlainTextResponse(seller_import.sablon(tur), media_type="text/csv; charset=utf-8",
                                 headers={"Content-Disposition": f'attachment; filename="dermaai-{tur}-sablon.csv"'})
    except ValueError:
        raise HTTPException(404, "Bilinmeyen şablon.") from None


@router.post("/satis/aktar", tags=["satıcı"])
async def satis_aktar(istek: Request, k: Yazar, s: Oturum, tur: str = Query(..., max_length=16), dosya: str = Query(..., min_length=1, max_length=200),
                      islem: str = Query("onizle", pattern="^(onizle|uygula)$"), eslesme: str = Query("", max_length=2000),
                      komisyon_tabani: str = Query("kdv_haric", pattern="^(kdv_haric|kdv_dahil)$"), komisyona_kdv_ekle: bool = False):
    """Ham dosya gövdesi (CSV/XLSX, ≤5 MiB). `onizle` hiçbir şey yazmaz; `uygula` geçerli satırları yazar. tur=hakedis yazmaz, mutabakat hesaplar."""
    try:
        secim = _json.loads(eslesme) if eslesme else {}
        if not isinstance(secim, dict) or any(not isinstance(a, str) or not isinstance(b, str) for a, b in secim.items()):
            raise ValueError("Sütun eşleştirmesi geçersiz.")
    except ValueError:
        raise HTTPException(422, "Sütun eşleştirmesi geçersiz.") from None
    govde = bytearray()
    try:
        # Gövde YAVAŞ istemciden okunurken ağır-istek yuvası TUTULMAZ (slowloris): önce zaman sınırıyla oku, yuvayı yalnız işleme için al
        async with asyncio.timeout(KABUL_SURESI_SN):
            async for parca in istek.stream():
                if len(govde) + len(parca) > AKTARIM_LIMITI:
                    raise HTTPException(413, "Dosya 5 MiB sınırını aşıyor.")
                govde.extend(parca)
    except TimeoutError:
        raise HTTPException(408, "Dosya zamanında alınamadı.") from None
    try:
        plans.ozellik_gerekli(k.organizasyon, "satici_api", "Veri aktarımı Professional ve Enterprise planlarda vardır.")
    except Exception as e:
        _hata(e)
    if not _agir_istek.acquire(blocking=False):
        raise HTTPException(429, "Analiz kapasitesi dolu. Tekrar deneyin.", headers={"Retry-After": "5"})
    try:
        sonuc = await run_in_threadpool(seller_import.isle, s, k.organizasyon_id, tur, bytes(govde), dosya, islem, secim,
                                       komisyon_tabani=komisyon_tabani, komisyona_kdv_ekle=komisyona_kdv_ekle)
        if sonuc.get("yazildi"):
            sessions.olay(s, k, "satici_dosya_aktarildi")
        return js(sonuc)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    except HTTPException:
        raise
    except Exception as e:
        _hata(e)
    finally:
        _agir_istek.release()
