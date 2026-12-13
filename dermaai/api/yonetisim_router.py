"""Kaynak kaydı, veri durumu ve açık veri (Open Beauty Facts) uçları. Salt okunur; satıcı hesabı gerekmez.
main.py'nin sonunda içe aktarılır (satis_router ile aynı desen)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from .. import governance
from ..acik_veri import obf
from ..governance.ozellikler import kapali_ozellikler
from ..services import analysis, plans
from .main import Kul, Mod, Oturum, js

router = APIRouter()
_ALAN_ADLARI = {"marka": "marka", "fiyat": "fiyat", "puan": "puan", "puan_sayisi": "değerlendirme sayısı", "yaprak_kategori": "kategori",
                "icerikler": "içerik bilgisi"}


@router.get("/kaynaklar", tags=["yonetisim"])
def kaynaklar(k: Kul):
    """Merkezi kaynak kaydı ve her kaynağın ŞU ANKİ kararı. İzin referansı ve anahtarlar gösterilmez."""
    durdurulan = governance.durdurulanlar()
    satirlar = []
    for r in governance.kayitlar():
        satirlar.append({**{a: r.get(a) for a in ("kod", "ad", "adres", "veri_sinifi", "durum", "lisans", "kosullar_url", "otomatik_erisim", "ticari_kullanim",
                                                  "saklama", "yeniden_dagitim", "istek_siniri", "son_inceleme", "dogrulama", "kanit")},
                         "durduruldu": durdurulan.get(r["kod"]),
                         "ticari_gosterim": governance.karar(r["kod"], "ticari_gosterim")[0],
                         "canli_toplama": "toplama" in r["izinli_amaclar"] and not governance.canli_eksikler(r["kod"]),
                         "izinli_alanlar": sorted(governance.izinli_alanlar(r["kod"]))})
    return js({"kaynaklar": satirlar, "kapali_ozellikler": kapali_ozellikler(),
               "not": "Bu kayıt hukuki görüş değildir. 'dogrulama' yalnız resmî metnin okunup okunamadığını gösterir; robots.txt izni ticari kullanım izni sayılmaz."})


@router.get("/veri-durumu", tags=["yonetisim"])
def veri_durumu(k: Kul, s: Oturum, mod: Mod = "gercek"):
    """Analiz ekranlarının üst bilgisi: kaynak, son güncelleme, kapsam ve eksikler."""
    b = analysis.kaynak_bilgisi(s, mod)
    durdurulan = [f"{governance.kayit(kod)['ad']}: {neden}" for kod, neden in governance.durdurulanlar().items() if governance.kayit(kod)]
    if b is None:
        return js({"mod": mod, "veri_var": False, "durdurulan": durdurulan})
    r = governance.kayit(b["kaynak"]) or {}
    try:
        df = analysis.veri(s, analysis.Filtre(), k.organizasyon_id, mod)       # kullanıcının planının gördüğü kapsam
    except plans.PlanLimitiAsildi as e:
        raise HTTPException(403, str(e)) from None
    eksik = []
    for kolon, ad in _ALAN_ADLARI.items():
        if kolon in df and len(df):
            dolu = df[kolon].map(bool).mean() if kolon == "icerikler" else df[kolon].notna().mean()
            if dolu < 0.995:
                eksik.append({"alan": ad, "doluluk_yuzde": round(float(dolu) * 100)})
    return js({"mod": mod, "veri_var": True, "kaynak": r.get("ad") or b["kaynak"], "lisans": r.get("lisans"), "kaynak_durumu": r.get("durum"),
               "son_guncelleme": b["tarih"], "urun": len(df), "eksik_alanlar": eksik, "durdurulan": durdurulan})


def _obf(cagri):
    try:
        return cagri()
    except governance.KaynakEngellendi as e:
        raise HTTPException(403, str(e)) from None


@router.get("/acik-veri/durum", tags=["acik-veri"])
def acik_veri_durum(k: Kul):
    return js(_obf(obf.durum))


@router.get("/acik-veri/ara", tags=["acik-veri"])
def acik_veri_ara(k: Kul, q: str = Query(min_length=2, max_length=80)):
    return js({"sonuclar": _obf(lambda: obf.ara(q)), **obf.atif_bilgisi()})


@router.get("/acik-veri/dagitim", tags=["acik-veri"])
def acik_veri_dagitim(k: Kul):
    """ODbL 4.6 sunumu: her plandaki kullanıcıya ücretsiz, makinece okunur kopya."""
    yol = _obf(obf.dagitim_dosyasi)
    if yol is None:
        raise HTTPException(404, "Açık veri kütüphanesi henüz yüklenmedi.")
    return FileResponse(yol, media_type="application/vnd.sqlite3", filename="open_beauty_facts_dermaai_odbl.sqlite3")


@router.get("/acik-veri/urun/{barkod}", tags=["acik-veri"])
def acik_veri_urun(barkod: str, k: Kul):
    u = _obf(lambda: obf.urun(barkod))
    if u is None:
        raise HTTPException(404, "Bu barkod açık veri kütüphanesinde yok.")
    return js({"urun": u, "benzerler": _obf(lambda: obf.benzer(barkod)), **obf.atif_bilgisi(),
               "not": "Benzerlik yalnız beyan edilen içerik listesine dayanır; etkinlik, güvenlik veya tıbbi uygunluk değerlendirmesi değildir."})
