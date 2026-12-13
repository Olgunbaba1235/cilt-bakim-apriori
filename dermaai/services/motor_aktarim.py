"""Bağımsız Trendyol katalog motorunun (ayrı süreç/klasör) çıktısını DermaAI pazar tablolarına güvenle aktarır.

Sınır: motor DermaAI veritabanına bağlanmaz; yalnız tur klasörüne `products.json|csv|parquet` ve kendi `catalog.sqlite3` kaydına yazar.
Bu modül o çıktıyı OKUR, doğrular ve `pazar_teklif.kaydet` yolundan yazar. Ağ isteği atmaz.

Kararlar
- Otomatik aktarım `manifest.json` ister (dosya özeti, boyut, kaynak, sayılar); elle aktarımda manifest varsa denetlenir.
- Aynı tur kimliği farklı içerikle ya da aynı içerik farklı tur kimliğiyle ikinci kez işlenmez.
- Motor klasörüne yazılan TEK dosya, commit edilmiş partinin `acks/<tur>.json` onayıdır (motorun arşivleme politikası bunu bekler).
- Teklif anahtarı: varyantlı satır için `"<ürün>:<varyant>"`, varyantsız için `"<ürün>"`. Aynı üründeki SKU'lar birbirini ezmez (şema değişmeden).
- Satıcı teklifleri teklif kaydının içinde ayrı liste olarak saklanır; çok teklifte ürün düzeyi fiyat SEÇİLMEZ (motor da seçmez).
- Fiyat geçmişi yalnız değer değişince eklenir; aynı parti ya da eski tarihli gözlem tekrar/geri yazım yapmaz.
- `synthetic` kaynak yalnız açık izinle (`sentetik_izinli=True`) alınır ve kayıtta etiketlenir; katalog köprüsü onları dışlar.
- `authorized_live` etiketi tek başına izin kanıtı değildir: DermaAI izin kapısı (`izin_durumu`) da açık olmalıdır.
- Yorum metni, yazar, ham HTML aktarılmaz. `yorum_sayisi` (reviewCount) `degerlendirme_sayisi`'na (ratingCount) HİÇBİR koşulda eşlenmez; motor sözleşmesi v1 ratingCount vermez; satırda isteğe bağlı `degerlendirme_sayisi` (negatif olmayan tamsayı) bulunursa YALNIZ o kullanılır, yoksa alan None kalır."""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import math
import re
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..db.models import PazarAktarimKaydi, PazarTeklifi
from .. import governance
from ..scraping.izin import izin_durumu
from ..scraping.model import UrunGozlemi, gtin_gecerli, indirim, kalite_skoru
from . import pazar_teklif as pt

PLATFORM = "trendyol"
SEMA_SURUMU = 1
KAYNAKLAR = ("synthetic", "authorized_live")
ZORUNLU = ("schema_version", "source", "platform", "platform_urun_id", "varyant_id", "url", "zaman", "ad", "kategori_yolu", "fiyat", "para_birimi",
           "satici_teklifleri", "kaynak_ozet", "uyarilar", "ozellikler")
_URUN_YOLU = re.compile(r"/.+-p-(\d+)")
_TUR_KIMLIGI = re.compile(r"[0-9a-f]{32}")
ANAHTAR_AYRAC = ":"
MANIFEST_SURUMU = 1
PAKET_DOSYALARI = ("products.json", "products.csv", "products.parquet")


class AktarimHatasi(ValueError):
    """Parti reddedildi; hiçbir şey yazılmadı."""


# ------------------------------------------------------------------ okuma ve doğrulama
def dosya_ozeti(yol: Path) -> str:
    return hashlib.sha256(Path(yol).read_bytes()).hexdigest()


def teklif_anahtari(urun_id: str, varyant_id: str | None) -> str:
    return f"{urun_id}{ANAHTAR_AYRAC}{varyant_id}" if varyant_id else str(urun_id)


def katalog_urun_id(urun_id: str, varyant_id: str | None) -> int:
    """Analiz kataloğundaki (`products.id`, BigInteger) kimlik. Varyantlı motor satırı için sabit, ürün kimliklerinden ayrı bir aralıkta
    (10^15 + 48 bit özet; JSON güvenli tamsayı sınırının altında) üretilir; aile `grup_id` = Trendyol ürün kimliğidir. Varyantsız: ürün kimliği."""
    if not varyant_id:
        return int(urun_id)
    h = hashlib.blake2b(f"{urun_id}{ANAHTAR_AYRAC}{varyant_id}".encode(), digest_size=6).digest()
    return 10**15 + int.from_bytes(h, "big")


def _utc_zaman(metin: str) -> dt.datetime:
    z = dt.datetime.fromisoformat(metin)
    if z.tzinfo is None or z.utcoffset() != dt.timedelta(0):
        raise AktarimHatasi("Gözlem zamanı UTC (saat dilimli) olmalı.")
    return z


def dogrula(satirlar, kaynak: str) -> list[dict]:
    """Motorun sözleşmesini DermaAI tarafında yeniden denetler (motor kodunu içe aktarmaz). Tek hatada tüm parti reddedilir."""
    if kaynak not in KAYNAKLAR:
        raise AktarimHatasi(f"Bilinmeyen kaynak etiketi: {kaynak}")
    if not isinstance(satirlar, list):
        raise AktarimHatasi("Çıktı bir JSON dizisi olmalı.")
    gorulen: set[tuple] = set()
    for i, r in enumerate(satirlar):
        if not isinstance(r, dict):
            raise AktarimHatasi(f"Satır {i}: nesne değil.")
        eksik = [k for k in ZORUNLU if k not in r]
        if eksik:
            raise AktarimHatasi(f"Satır {i}: eksik alan {eksik}")
        if r["schema_version"] != SEMA_SURUMU:
            raise AktarimHatasi(f"Satır {i}: desteklenmeyen şema sürümü {r['schema_version']!r}")
        if r["source"] != kaynak:
            raise AktarimHatasi(f"Satır {i}: kaynak etiketi uyuşmuyor ({r['source']!r} ≠ {kaynak!r})")
        if r["platform"] != PLATFORM:
            raise AktarimHatasi(f"Satır {i}: platform {r['platform']!r}; yalnız Trendyol kabul edilir.")
        pid = r["platform_urun_id"]
        if not isinstance(pid, str) or not re.fullmatch(r"[0-9]+", pid):
            raise AktarimHatasi(f"Satır {i}: ürün kimliği sayısal olmalı.")
        vid = r["varyant_id"]
        if vid is not None and (not isinstance(vid, str) or not vid.strip() or ANAHTAR_AYRAC in vid or len(vid) > 40):
            raise AktarimHatasi(f"Satır {i}: varyant kimliği geçersiz.")
        parcalar = urlsplit(str(r["url"]))
        m = _URUN_YOLU.fullmatch(parcalar.path)
        if (parcalar.scheme != "https" or parcalar.netloc != "www.trendyol.com" or parcalar.query or parcalar.fragment
                or not m or m[1] != pid):
            raise AktarimHatasi(f"Satır {i}: URL ürün kimliğiyle uyuşmuyor ya da Trendyol HTTPS adresi değil.")
        _utc_zaman(str(r["zaman"]))
        anahtar = (pid, vid)
        if anahtar in gorulen:
            raise AktarimHatasi(f"Satır {i}: yinelenen (ürün, varyant) anahtarı {anahtar}")
        gorulen.add(anahtar)
        for alan in ("fiyat", "onceki_fiyat"):
            v = r.get(alan)
            if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0):
                raise AktarimHatasi(f"Satır {i}: {alan} geçersiz.")
        if r.get("barkod") not in (None, "") and gtin_gecerli(r["barkod"]) != r["barkod"]:
            raise AktarimHatasi(f"Satır {i}: geçersiz GTIN.")
        rc = r.get("degerlendirme_sayisi")            # ratingCount (İSTEĞE BAĞLI alan; motor sözleşmesi v1'de yok). reviewCount = `yorum_sayisi`, ayrı alan.
        if rc is not None and (isinstance(rc, bool) or not isinstance(rc, int) or rc < 0):
            raise AktarimHatasi(f"Satır {i}: degerlendirme_sayisi (ratingCount) negatif olmayan tamsayı olmalı.")
        if not isinstance(r["satici_teklifleri"], list) or not isinstance(r["kategori_yolu"], list):
            raise AktarimHatasi(f"Satır {i}: liste alanı bozuk.")
        for alan in ("yorum_sayisi", "degerlendirme_sayisi"):
            deger = r.get(alan)
            if deger is not None and (type(deger) is not int or not 0 <= deger <= 2_147_483_647):
                raise AktarimHatasi(f"Satır {i}: {alan} geçersiz.")
        if not isinstance(r["ozellikler"], dict) or any(k.startswith("__") for k in r["ozellikler"]):
            raise AktarimHatasi(f"Satır {i}: özellik alanları geçersiz.")
        for teklif in r["satici_teklifleri"]:
            if not isinstance(teklif, dict) or "satici" not in teklif:
                raise AktarimHatasi(f"Satır {i}: satıcı teklifi geçersiz.")
            tutar = teklif.get("fiyat")
            if tutar is not None and (type(tutar) not in (int, float) or not math.isfinite(tutar) or tutar <= 0):
                raise AktarimHatasi(f"Satır {i}: satıcı fiyatı geçersiz.")
        if len(teklif_anahtari(pid, vid)) > 80:
            raise AktarimHatasi(f"Satır {i}: teklif anahtarı çok uzun.")
    return satirlar


def json_oku(yol: Path, kaynak: str) -> list[dict]:
    try:
        return dogrula(json.loads(Path(yol).read_text("utf-8")), kaynak)
    except json.JSONDecodeError as e:
        raise AktarimHatasi(f"JSON okunamadı: {e}") from e


def bicim_tutarliligi(klasor: Path) -> dict:
    """products.json ile products.csv (ve pyarrow varsa products.parquet) aynı (ürün, varyant) kümesini ve fiyatları taşımalı."""
    klasor = Path(klasor)
    js = json.loads((klasor / "products.json").read_text("utf-8"))
    ref = {(r["platform_urun_id"], r["varyant_id"] or ""): r["fiyat"] for r in js}
    sonuc = {"json": len(js), "csv": None, "parquet": None}
    csv_yol = klasor / "products.csv"
    if csv_yol.exists():
        with csv_yol.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        got = {(r["platform_urun_id"], r["varyant_id"]): (float(r["fiyat"]) if r["fiyat"] != "" else None) for r in rows}
        if got != ref or len(rows) != len(js):
            raise AktarimHatasi("CSV, JSON ile uyuşmuyor.")
        sonuc["csv"] = len(rows)
    pq_yol = klasor / "products.parquet"
    if pq_yol.exists():
        try:
            import pyarrow.parquet as pq
        except ImportError:
            sonuc["parquet"] = "pyarrow yok; atlandı"
        else:
            t = pq.read_table(pq_yol).to_pylist()
            got = {(r["platform_urun_id"], r["varyant_id"] or ""): r["fiyat"] for r in t}
            if got != ref or len(t) != len(js):
                raise AktarimHatasi("Parquet, JSON ile uyuşmuyor.")
            sonuc["parquet"] = len(t)
    return sonuc


def manifest_dogrula(klasor: Path, kaynak: str, satirlar: list[dict], *, zorunlu: bool, tur_id: str | None = None) -> dict | None:
    """Paketin yarım, değiştirilmiş ya da yanlış etiketli olmadığını denetler. `tur_id` verilirse manifest kimliği de eşleşmelidir."""
    klasor = Path(klasor)
    if klasor.name.endswith(".partial"):
        raise AktarimHatasi("Yarım yazılmış paket (.partial) okunmaz.")
    yol = klasor / "manifest.json"
    if not yol.is_file():
        if zorunlu:
            raise AktarimHatasi("manifest.json yok: paket tamamlanmamış ya da eski biçimde.")
        return None
    try:
        m = json.loads(yol.read_text("utf-8"))
        dosyalar = m["files"]
        if m["manifest_version"] != MANIFEST_SURUMU or m["schema_version"] != SEMA_SURUMU:
            raise AktarimHatasi("Desteklenmeyen manifest/şema sürümü.")
        if set(dosyalar) != set(PAKET_DOSYALARI):
            raise AktarimHatasi("Manifest dosya listesi beklenenden farklı.")
        for ad, beklenen in dosyalar.items():
            dosya = klasor / ad
            if not dosya.is_file() or dosya.stat().st_size != beklenen["bytes"] or dosya_ozeti(dosya) != beklenen["sha256"]:
                raise AktarimHatasi(f"Paket bütünlüğü bozuk: {ad}")
        if m["source"] != kaynak or m["data_mode"] != ("fixture" if kaynak == "synthetic" else "live"):
            raise AktarimHatasi("Manifest kaynak etiketi uyuşmuyor.")
        if m["variant_count"] != len(satirlar) or m["product_count"] != len({r["platform_urun_id"] for r in satirlar}):
            raise AktarimHatasi("Manifest ürün/varyant sayısı veriyle uyuşmuyor.")
        if tur_id is not None and m["batch_id"] != tur_id:
            raise AktarimHatasi("Manifest parti kimliği tur klasörüyle uyuşmuyor.")
    except (OSError, ValueError, KeyError, TypeError) as e:
        if isinstance(e, AktarimHatasi):
            raise
        raise AktarimHatasi(f"manifest.json okunamadı: {type(e).__name__}") from e
    return m


# ------------------------------------------------------------------ dönüştürme
def gozleme_donustur(r: dict, tur_id: str | None = None) -> UrunGozlemi:
    uyarilar = list(r.get("uyarilar") or [])
    try_mi = r["para_birimi"] == "TRY"
    fiyat = r["fiyat"] if try_mi else None
    onceki, oran = indirim(fiyat, r.get("onceki_fiyat") if try_mi else None)
    if not try_mi and r["para_birimi"] is not None:
        uyarilar.append(f"para birimi {r['para_birimi']}; fiyat aktarılmadı (yalnız TRY)")
    teklifler, yabanci = [], 0
    for o in r["satici_teklifleri"]:
        if o.get("para_birimi") != "TRY":
            yabanci += 1
            continue
        stok = {"stokta": True, "tukendi": False}.get(o.get("stok_durumu"))
        teklifler.append({"satici": o["satici"], "fiyat": o.get("fiyat"), "stokta": stok})
    if yabanci:
        uyarilar.append(f"{yabanci} teklif TRY dışı; aktarılmadı")
    stok = r.get("stok_durumu") if r.get("stok_durumu") in ("stokta", "tukendi") else None
    oz = {str(k): str(v) for k, v in (r.get("ozellikler") or {}).items()}
    oz["__motor"] = {"varyant_id": r["varyant_id"], "kaynak": r["source"], "tur_id": tur_id, "yorum_sayisi": r.get("yorum_sayisi"),
                     "gorsel_url": r.get("gorsel_url")}
    sayi = r.get("degerlendirme_sayisi")
    g = UrunGozlemi(platform=PLATFORM, platform_urun_id=teklif_anahtari(r["platform_urun_id"], r["varyant_id"]), url=r["url"], zaman=r["zaman"],
                    ad=r["ad"], marka=r.get("marka"), kategori_yolu=list(r["kategori_yolu"]), fiyat=fiyat, onceki_fiyat=onceki, indirim_orani=oran,
                    para_birimi=r["para_birimi"], stok_durumu=stok, barkod=r.get("barkod") or None, miktar_metni=r.get("miktar_metni"),
                    ozellikler=oz, inci=r.get("inci"), puan=r.get("puan"), degerlendirme_sayisi=r.get("degerlendirme_sayisi"), satici_adi=r.get("satici_adi"),
                    satici_teklifleri=teklifler, kaynak_ozet=r.get("kaynak_ozet"), uyarilar=uyarilar)
    g.kalite = kalite_skoru(g)
    return g


# ------------------------------------------------------------------ aktarım
def _inceleme(satirlar: list[dict]) -> list[dict]:
    """Eksik temsil edilen satırlar: veri gizlenmez/uydurulmaz, incelemeye ayrılır."""
    kuyruk, varyantlar = [], {}
    for r in satirlar:
        varyantlar.setdefault(r["platform_urun_id"], []).append(r["varyant_id"])
        anahtar = teklif_anahtari(r["platform_urun_id"], r["varyant_id"])
        if r["para_birimi"] not in (None, "TRY"):
            kuyruk.append({"anahtar": anahtar, "neden": f"para birimi {r['para_birimi']} (yalnız TRY aktarılır)"})
        elif r["fiyat"] is None:
            kuyruk.append({"anahtar": anahtar, "neden": "ürün düzeyi fiyat yok" + (" (çok satıcılı teklif)" if len(r["satici_teklifleri"]) > 1 else "")})
    for pid, v in varyantlar.items():
        if len(v) > 1:
            kuyruk.append({"anahtar": pid, "neden": f"{len(v)} varyant; katalog köprüsünde ürün düzeyi fiyat seçilmez"})
    return kuyruk[:50]


def _izin_kontrol(kaynak: str, env, sentetik_izinli: bool) -> None:
    if kaynak == "synthetic":
        import os
        if str((os.environ if env is None else env).get("DERMAAI_ENV", "")).strip().lower() == "production":
            raise AktarimHatasi("Sentetik veri üretim ortamına alınmaz.")
        if not sentetik_izinli:
            raise AktarimHatasi("Sentetik veri yalnız izole test ortamında ve açık izinle (sentetik_izinli) alınır.")
    elif not izin_durumu(PLATFORM, env).canli_izinli:
        raise AktarimHatasi("Canlı kaynak etiketi kabul edilmez: DermaAI izin kapısı kapalı (yazılı izin referansı ve anahtarlar gerekir).")


def aktar(s: Session, satirlar: list[dict], *, kaynak: str, tur_id: str, ozet: str, izin_referansi: str | None = None, env=None,
          sentetik_izinli: bool = False, simdi: dt.datetime | None = None) -> dict:
    """Doğrulanmış satırları yazar. Oturum/transaction sorumluluğu çağırandadır. Aynı tur ya da aynı içerik ikinci kez işlenmez."""
    _izin_kontrol(kaynak, env, sentetik_izinli)
    dogrula(satirlar, kaynak)
    if kaynak != "synthetic":                      # izin kapsamı dışındaki alanlar veritabanına hiç yazılmaz
        alanlar = governance.izinli_alanlar(PLATFORM, env)
        satirlar = [governance.alan_suz_satir(r, alanlar) for r in satirlar]
    if s.get_bind().dialect.name == "postgresql":            # eşzamanlı iki aktarıcı sıraya girer; defter denetimi yarışsız olur
        s.execute(text("SELECT pg_advisory_xact_lock(hashtext('dermaai.motor_aktarim'))"))
    ayni_tur = select(PazarAktarimKaydi).where(PazarAktarimKaydi.platform == PLATFORM, PazarAktarimKaydi.kaynak_etiketi == kaynak)
    var = s.scalar(ayni_tur.where(PazarAktarimKaydi.tur_id == tur_id).limit(1))
    if var is not None and var.dosya_ozeti != ozet:
        raise AktarimHatasi("Bu tur kimliği farklı içerikle zaten aktarılmış; paket sonradan değiştirilmiş olabilir.")
    var = var or s.scalar(ayni_tur.where(PazarAktarimKaydi.dosya_ozeti == ozet).limit(1))
    if var is not None:
        return {"durum": "atlandi_tekrar", "parti_id": var.id, "satir": len(satirlar)}
    gozlemler = [gozleme_donustur(r, tur_id) for r in satirlar]
    mevcut = {t.platform_urun_id: t for t in s.scalars(select(PazarTeklifi).where(
        PazarTeklifi.platform == PLATFORM, PazarTeklifi.platform_urun_id.in_([g.platform_urun_id for g in gozlemler])))}
    yazilacak, eski = [], 0
    for g in gozlemler:
        t = mevcut.get(g.platform_urun_id)
        if t is not None:
            onceki_kaynak = ((t.ozellikler or {}).get("__motor") or {}).get("kaynak")
            if (kaynak == "synthetic") != (onceki_kaynak == "synthetic"):
                raise AktarimHatasi("Aynı teklif için sentetik ve ticari geçmiş birleştirilemez.")
        if t is not None and t.son_gorulme is not None and pt._utc(t.son_gorulme) >= pt._zaman(g):
            eski += 1                                  # daha yeni ya da aynı gözlem var: geriye yazma/tekrar yok
        else:
            yazilacak.append(g)
    sonuc = pt.kaydet(s, yazilacak)
    kalite = (sum(g.kalite for g in gozlemler) / len(gozlemler)) if gozlemler else None
    kayit = PazarAktarimKaydi(platform=PLATFORM, kaynak_etiketi=kaynak, tur_id=tur_id, dosya_ozeti=ozet, sema_surumu=SEMA_SURUMU,
                              izin_referansi=izin_referansi, zaman=simdi or dt.datetime.now(dt.timezone.utc), satir=len(satirlar),
                              yeni_teklif=sonuc["yeni_teklif"], guncellenen=sonuc["guncellenen"], yeni_fiyat_satiri=sonuc["yeni_fiyat_satiri"],
                              degismeyen=sonuc["degismeyen"], eski_atlanan=eski, kalite_ortalama=kalite, inceleme=_inceleme(satirlar))
    s.add(kayit)
    s.flush()
    return {"durum": "aktarildi", "parti_id": kayit.id, "satir": len(satirlar), **sonuc, "eski_atlanan": eski, "inceleme": len(kayit.inceleme or []),
            "rating_count_satir": sum(1 for r in satirlar if r.get("degerlendirme_sayisi") is not None),
            "review_count_satir": sum(1 for r in satirlar if r.get("yorum_sayisi") is not None)}


def dosyadan_aktar(s: Session, products_json: Path, *, kaynak: str, tur_id: str, izin_referansi: str | None = None, env=None,
                   sentetik_izinli: bool = False, simdi: dt.datetime | None = None, manifest_zorunlu: bool = False) -> dict:
    yol = Path(products_json)
    _izin_kontrol(kaynak, env, sentetik_izinli)
    satirlar = json_oku(yol, kaynak)
    manifest = manifest_dogrula(yol.parent, kaynak, satirlar, zorunlu=manifest_zorunlu, tur_id=tur_id if manifest_zorunlu else None)
    bicim = bicim_tutarliligi(yol.parent)
    r = aktar(s, satirlar, kaynak=kaynak, tur_id=tur_id, ozet=dosya_ozeti(yol), izin_referansi=izin_referansi, env=env, sentetik_izinli=sentetik_izinli,
              simdi=simdi)
    r["bicimler"] = bicim
    r["manifest"] = "dogrulandi" if manifest else "yok"
    return r


# ------------------------------------------------------------------ otomatik aktarım (yapılandırılabilir, varsayılan KAPALI)
def ayarlar(env=None) -> dict:
    import os
    env = os.environ if env is None else env
    acik = str(env.get("DERMAAI_MOTOR_AUTOSYNC", "")).lower() in ("1", "true", "yes", "on", "evet")
    mod = str(env.get("DERMAAI_MOTOR_MOD", "fixture")).lower()
    return {"acik": acik, "klasor": (env.get("DERMAAI_MOTOR_KLASOR") or "").strip() or None, "mod": mod if mod in ("fixture", "live") else "fixture",
            "sentetik_izinli": str(env.get("DERMAAI_MOTOR_SENTETIK_IZIN", "")).lower() in ("1", "true", "yes", "on", "evet"),
            "limited_kabul": str(env.get("DERMAAI_MOTOR_LIMITED_KABUL", "")).lower() in ("1", "true", "yes", "on", "evet")}


def _tamamlanan_turlar(state: Path, limited_kabul: bool) -> list[dict]:
    db = state / "catalog.sqlite3"
    if not db.exists():
        return []
    durumlar = ("completed", "limited") if limited_kabul else ("completed",)
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        con.row_factory = sqlite3.Row
        q = ",".join("?" * len(durumlar))
        return [dict(r) for r in con.execute(f"SELECT id,started,finished,status,pages,records FROM jobs WHERE status IN ({q}) ORDER BY started", durumlar)]
    finally:
        con.close()


def _onay_yaz(state: Path, tur_idleri) -> None:
    """Defterde (commit edilmiş) görünen partiler için motorun arşivleyebileceğini bildiren onay. Yazılamazsa sonraki turda denenir."""
    import os
    for tid in tur_idleri:
        if not _TUR_KIMLIGI.fullmatch(str(tid)) or not (state / tid).is_dir():
            continue
        hedef = state / "acks" / f"{tid}.json"
        if hedef.exists():
            continue
        try:
            hedef.parent.mkdir(exist_ok=True)
            gecici = hedef.with_name(hedef.name + ".tmp")
            gecici.write_text(json.dumps({"batch_id": tid, "consumer": "dermaai"}), "utf-8")
            os.replace(gecici, hedef)
        except OSError:
            pass


def klasorden_aktar(s: Session, env=None, simdi: dt.datetime | None = None) -> dict:
    """Motor durum klasöründeki tamamlanmış ve henüz işlenmemiş turları sırayla aktarır. Kapalıysa hiçbir şey yapmaz.
    Başarısız tur sonrakini engellemez; hata sonuçta raporlanır ve tur işlenmemiş kalır."""
    a = ayarlar(env)
    if not a["acik"]:
        return {"durum": "kapali", "ayar": "DERMAAI_MOTOR_AUTOSYNC", "turlar": []}
    if not a["klasor"]:
        return {"durum": "yapilandirma_eksik", "eksik": "DERMAAI_MOTOR_KLASOR", "turlar": []}
    state = Path(a["klasor"]) / "state" / a["mod"]
    kaynak = "synthetic" if a["mod"] == "fixture" else "authorized_live"
    izin_ref = None
    if kaynak == "authorized_live":
        import os
        izin_ref = str((os.environ if env is None else env).get("DERMAAI_SCRAPE_TRENDYOL_IZIN_REFERANSI", "")).strip() or None
    islenen = {t for (t,) in s.execute(select(PazarAktarimKaydi.tur_id).where(PazarAktarimKaydi.platform == PLATFORM, PazarAktarimKaydi.kaynak_etiketi == kaynak))}
    _onay_yaz(state, islenen)
    sonuc = []
    for tur in _tamamlanan_turlar(state, a["limited_kabul"]):
        tid = tur["id"]
        if tid in islenen:
            continue
        if not _TUR_KIMLIGI.fullmatch(str(tid)):
            sonuc.append({"tur_id": str(tid)[:40], "durum": "reddedildi", "neden": "tur kimliği beklenen biçimde değil"})
            continue
        yol = state / tid / "products.json"
        if not yol.is_file() and (state / "archive" / f"{tid}.zip").is_file():
            continue                                                  # motor arşivlemiş: canlıda yalnız onaylı partiler arşivlenir
        if not yol.is_file():
            sonuc.append({"tur_id": tid, "durum": "reddedildi", "neden": "products.json yok (başarı kaydı olmayan/kesintili çıktı)"})
            continue
        try:
            with s.begin_nested():
                r = dosyadan_aktar(s, yol, kaynak=kaynak, tur_id=tid, izin_referansi=izin_ref, env=env, sentetik_izinli=a["sentetik_izinli"], simdi=simdi,
                                   manifest_zorunlu=True)
            sonuc.append({"tur_id": tid, "motor_durumu": tur["status"], **r})
        except (AktarimHatasi, OSError, ValueError) as e:
            sonuc.append({"tur_id": tid, "durum": "reddedildi", "neden": str(e)[:200]})
    return {"durum": "tamam", "kaynak": kaynak, "turlar": sonuc}


# ------------------------------------------------------------------ kontrol merkezi
def durum(s: Session, env=None) -> dict:
    """Kontrol merkezi için salt okunur özet. Kayıt yoksa 0/None (uydurma yok)."""
    a = ayarlar(env)
    kayitlar = list(s.scalars(select(PazarAktarimKaydi).where(PazarAktarimKaydi.platform == PLATFORM).order_by(PazarAktarimKaydi.id.desc()).limit(10)))
    toplam = s.scalar(select(func.count()).select_from(PazarAktarimKaydi).where(PazarAktarimKaydi.platform == PLATFORM)) or 0
    return {
        "ayar": {"otomatik_acik": a["acik"], "klasor_tanimli": bool(a["klasor"]), "mod": a["mod"], "sentetik_izinli": a["sentetik_izinli"]},
        "canli_izinli": izin_durumu(PLATFORM, env).canli_izinli,
        "toplam_parti": toplam,
        "partiler": [{"id": k.id, "kaynak": k.kaynak_etiketi, "tur_id": k.tur_id, "zaman": pt._utc(k.zaman).isoformat(), "satir": k.satir,
                      "yeni_teklif": k.yeni_teklif, "guncellenen": k.guncellenen, "yeni_fiyat_satiri": k.yeni_fiyat_satiri, "degismeyen": k.degismeyen,
                      "eski_atlanan": k.eski_atlanan, "kalite_ortalama": k.kalite_ortalama, "inceleme": k.inceleme or []} for k in kayitlar],
        "not": "Motor çıktısı pazar gözlemidir; satış, ciro ve satıcı sipariş verisi içermez. Sentetik partiler gerçek ticari katalog sayılmaz.",
    }
