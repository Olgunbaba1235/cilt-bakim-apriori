"""Kaynak karar motoru. Kural: kayıtta olmayan kaynak, listelenmeyen amaç ve beyan edilmemiş alan ENGELLİDİR.

Ortam değişkenleri:
  DERMAAI_KAYNAK_DURDUR=kod,kod            kaynağı hemen durdurur (toplama, aktarım ve ticari gösterim)
  DERMAAI_KAYNAK_DURUM_DOSYASI=yol         `kaynak-durdur` komutunun yazdığı kalıcı durdurma listesi (süreçler arasında ortak)
  DERMAAI_KAYNAK_<KOD>_SURUM=<inceleme_surumu>   canlı toplama: operatörün GÜNCEL koşul incelemesini onayladığı; koşullar değişip sürüm artınca akış durur
  DERMAAI_KAYNAK_<KOD>_ALANLAR=ad,ad       canlı toplama: yazılı iznin kapsadığı alanlar
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

KAYIT_DOSYASI = Path(__file__).with_name("kaynaklar.json")
VARSAYILAN_DURUM_DOSYASI = Path("data") / "kaynak_durumu.json"
ACIK_DURUMLAR = ("onayli", "kosullu")
ALANLAR = ("urun_adi", "marka", "kategori", "barkod", "varyant", "baglanti", "fiyat", "puan", "degerlendirme_sayisi", "ozellikler", "icerik",
           "satici", "stok", "gorsel", "yorum_ozeti")
# Bir teklif kimliksiz saklanamaz.
ZORUNLU_ALANLAR = ("urun_adi", "baglanti")
# alan → (UrunGozlemi özellikleri, motor satırı anahtarları)
_ESLEME = {
    "urun_adi": (("ad",), ("ad",)), "marka": (("marka",), ("marka",)), "kategori": (("kategori_yolu",), ("kategori_yolu",)),
    "barkod": (("barkod",), ("barkod",)), "varyant": (("miktar_metni",), ("miktar_metni",)),
    "fiyat": (("fiyat", "onceki_fiyat", "indirim_orani"), ("fiyat", "onceki_fiyat")), "puan": (("puan",), ("puan",)),
    "degerlendirme_sayisi": (("degerlendirme_sayisi",), ("degerlendirme_sayisi", "yorum_sayisi")), "ozellikler": (("ozellikler",), ("ozellikler",)),
    "icerik": (("inci",), ("inci",)), "satici": (("satici_adi", "satici_puani", "satici_teklifleri"), ("satici_adi", "satici_teklifleri")),
    "stok": (("stok_durumu",), ("stok_durumu",)), "gorsel": ((), ("gorsel_url",)), "yorum_ozeti": (("yorum_ozeti",), ("yorum_ozeti",)),
}


class KaynakEngellendi(ValueError):
    pass


@lru_cache(maxsize=1)
def _yukle() -> dict:
    veri = json.loads(KAYIT_DOSYASI.read_text(encoding="utf-8"))
    return {k["kod"]: k for k in veri["kaynaklar"]}


def kayitlar() -> list[dict]:
    return [dict(k) for k in _yukle().values()]


def kayit(kod: str) -> dict | None:
    k = _yukle().get(kod) or next((k for k in _yukle().values() if kod in k.get("tarama_kodlari", ()) or k.get("platform") == kod), None)
    return dict(k) if k else None


def _durum_dosyasi(env) -> Path:
    return Path(env.get("DERMAAI_KAYNAK_DURUM_DOSYASI") or VARSAYILAN_DURUM_DOSYASI)


def durdurulanlar(env=None) -> dict[str, str]:
    """kod → neden. Durum dosyası bozuksa hangi kaynağın durdurulduğu bilinemez: hepsi durdurulmuş sayılır (fail-closed)."""
    env = os.environ if env is None else env
    sonuc = {k.strip(): "DERMAAI_KAYNAK_DURDUR" for k in str(env.get("DERMAAI_KAYNAK_DURDUR", "")).split(",") if k.strip()}
    yol = _durum_dosyasi(env)
    if yol.exists():
        try:
            sonuc.update({str(k): str(v) for k, v in json.loads(yol.read_text(encoding="utf-8")).items()})
        except (OSError, ValueError, AttributeError):
            sonuc.update({k: "durdurma dosyası okunamadı" for k in _yukle()})
    return sonuc


def _yaz(env, veri: dict) -> None:
    yol = _durum_dosyasi(env)
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_name(yol.name + ".tmp")
    gecici.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
    os.replace(gecici, yol)


def _dosyadakiler(env) -> dict:
    yol = _durum_dosyasi(env)
    return json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else {}


def durdur(kod: str, neden: str, env=None) -> None:
    env = os.environ if env is None else env
    if kayit(kod) is None:
        raise KaynakEngellendi(f"Bilinmeyen kaynak: {kod}")
    _yaz(env, {**_dosyadakiler(env), kayit(kod)["kod"]: neden or "elle durduruldu"})


def ac(kod: str, env=None) -> None:
    """Yalnız durum dosyasındaki durdurmayı kaldırır; kaydın durumunu (engelli/incelenmedi) değiştirmez."""
    env = os.environ if env is None else env
    veri = _dosyadakiler(env)
    veri.pop(kod, None)
    _yaz(env, veri)


def karar(kod: str, amac: str, env=None) -> tuple[bool, list[str]]:
    env = os.environ if env is None else env
    k = kayit(kod)
    if k is None:
        return False, [f"'{kod}' kaynak kaydında yok."]
    durdurma = durdurulanlar(env).get(k["kod"])
    if durdurma:
        return False, [f"{k['ad']} durduruldu: {durdurma}"]
    if amac not in k["izinli_amaclar"]:
        return False, [f"{k['ad']} için '{amac}' kullanımı izinli değil ({k['durum']}): {k['lisans']}"]
    if amac != "demo" and k["durum"] not in ACIK_DURUMLAR:
        return False, [f"{k['ad']} {k['durum']}: {k['lisans']}"]
    bayrak = k.get("hak_bayragi")
    if bayrak and amac == "ticari_gosterim" and str(env.get(bayrak, "")).strip().lower() not in ("1", "true", "evet"):
        return False, [f"{k['ad']}: ticari kullanım hakkı teyit edilmedi ({bayrak})."]
    return True, []


def sart_kos(kod: str, amac: str, env=None) -> None:
    izinli, nedenler = karar(kod, amac, env)
    if not izinli:
        raise KaynakEngellendi("; ".join(nedenler))


def izinli_alanlar(kod: str, env=None) -> frozenset[str]:
    """Canlı toplama kaynağında operatörün beyan ettiği alanlar; diğerlerinde kayıttaki liste. Bilinmeyen ad yok sayılır."""
    env = os.environ if env is None else env
    k = kayit(kod)
    if k is None:
        return frozenset()
    if "toplama" in k["izinli_amaclar"]:
        ham = str(env.get(f"DERMAAI_KAYNAK_{k['kod'].upper()}_ALANLAR", ""))
        return frozenset(a.strip() for a in ham.split(",")) & frozenset(ALANLAR)
    return frozenset(k["izinli_alanlar"]) & frozenset(ALANLAR)


def canli_eksikler(kod: str, env=None) -> list[str]:
    """Canlı otomatik toplama için yönetişim koşulları (izin referansı ve anahtarlar `scraping/izin.py` içindedir)."""
    env = os.environ if env is None else env
    izinli, nedenler = karar(kod, "toplama", env)
    if not izinli:
        return nedenler
    k = kayit(kod)
    onek = f"DERMAAI_KAYNAK_{k['kod'].upper()}"
    eksik = []
    if str(env.get(f"{onek}_SURUM", "")).strip() != k["inceleme_surumu"]:
        eksik.append(f"Güncel koşul incelemesi onaylanmadı ({onek}_SURUM={k['inceleme_surumu']}).")
    alanlar = izinli_alanlar(kod, env)
    if not set(ZORUNLU_ALANLAR) <= alanlar:
        eksik.append(f"İzin kapsamındaki alanlar beyan edilmedi ({onek}_ALANLAR; en az {', '.join(ZORUNLU_ALANLAR)}).")
    return eksik


def alan_suz_gozlem(g, alanlar: frozenset[str]):
    """İzin dışı alanları boşaltır (yerinde). Alan uydurulmaz, yalnız silinir."""
    for alan, (ozellikler, _) in _ESLEME.items():
        if alan not in alanlar:
            for ad in ozellikler:
                v = getattr(g, ad)
                setattr(g, ad, [] if isinstance(v, list) else {} if isinstance(v, dict) else None)
    return g


def alan_suz_satir(satir: dict, alanlar: frozenset[str]) -> dict:
    r = dict(satir)
    for alan, (_, anahtarlar) in _ESLEME.items():
        if alan not in alanlar:
            for ad in anahtarlar:
                if ad in r:
                    r[ad] = [] if isinstance(r[ad], list) else {} if isinstance(r[ad], dict) else None
    return r


def gosterilebilir_tarama_kodlari(env=None) -> list[str]:
    """Ticari (gerçek) analizlerde gösterilebilecek `Tarama.kaynak` değerleri. Kuruluşun özel satış verisi ortak kataloğa girmez."""
    return [kod for k in _yukle().values() if karar(k["kod"], "ticari_gosterim", env)[0] for kod in k["tarama_kodlari"]]
