"""Open Beauty Facts (ODbL 1.0) içerik kütüphanesi.

Toplu dışa aktarım dosyasından (CSV, sekme ayraçlı, isteğe bağlı gzip) beslenir; API taraması yapılmaz. Veri AYRI bir SQLite dosyasında
durur (`DERMAAI_ACIK_VERI_DB`): ODbL'nin aynı lisansla paylaşım yükümlülüğü müşteri verisine ve kapalı veritabanına karışmaz.
Görseller alınmaz (ayrı lisans). İçerik listeleri kullanıcı katkısıdır: doğruluk garantisi, güvenlik değerlendirmesi ya da tıbbi iddia DEĞİLDİR.
"""
from __future__ import annotations

import csv
import datetime as dt
import gzip
import hashlib
import io
import os
import re
import sqlite3
from contextlib import closing
from functools import lru_cache
from pathlib import Path

from .. import governance
from ..analytics.formulation import benzerlik, normalize_inci
from ..scraping.model import gtin_gecerli

KAYNAK = "open_beauty_facts"
VARSAYILAN_DB = Path("data") / "acik_lisans" / "open_beauty_facts.sqlite3"
_SUTUNLAR = ("code", "product_name", "brands_en", "categories_en", "ingredients_text", "url", "last_modified_t")     # resmî CSV başlıkları
LISANS_URL = "https://opendatacommons.org/licenses/odbl/1-0/"
ICERIK_LISANS_URL = "https://opendatacommons.org/licenses/dbcl/1-0/"
URUN_SAYFASI = "https://world.openbeautyfacts.org/product/"
# ODbL 4.6(b): özgün dışa aktarımdan bu veritabanını üreten değişikliklerin tamamı. `ice_aktar` değişirse bu metin de güncellenir.
YONTEM = ("Kaynak: Open Beauty Facts resmî CSV dışa aktarımı (dosya_sha256 meta alanında). Alınan sütunlar: code, product_name, brands_en, "
          "categories_en, ingredients_text, url, last_modified_t. Alınmayanlar: diğer tüm sütunlar ve görseller. Atlanan satırlar: sütun sayısı "
          "başlıkla uyuşmayan, barkodu geçerli GTIN olmayan ya da adı boş olan. Metinler baş/son boşluktan arındırılır; ad 400, marka 200, "
          "kategori 500, içerik 8000 karakterde kesilir; url yalnız openbeautyfacts.org adresiyse tutulur; tarih ISO gününe çevrilir; "
          "aynı barkodda son satır geçerlidir.")
_AYRAC = re.compile(r"[,;•·](?![^()\[\]]*[)\]])|\s*\(and\)\s*", re.IGNORECASE)     # "(and)" hammadde karışımlarında ayraçtır


def db_yolu(env=None) -> Path:
    env = os.environ if env is None else env
    return Path(env.get("DERMAAI_ACIK_VERI_DB") or VARSAYILAN_DB)


def inci_ayir(metin: str | None) -> list[str]:
    """Parantez içindeki virgüller ayraç sayılmaz."""
    return normalize_inci([p.strip(" .*_\t\r\n") for p in _AYRAC.split(metin or "")])


def _tarih(metin: str) -> str | None:
    """Dışa aktarımda alan epoch saniyesi ya da ISO-8601 olabilir; ikisi de değilse bilinmiyor."""
    try:
        if metin.isdigit():
            return dt.datetime.fromtimestamp(int(metin), dt.timezone.utc).date().isoformat()
        return dt.date.fromisoformat(metin[:10]).isoformat()
    except (ValueError, OverflowError, OSError):
        return None


def ice_aktar(dosya: Path, env=None, indirme_tarihi: str | None = None) -> dict:
    """Dışa aktarım dosyasını yeni veritabanına yazar ve atomik olarak değiştirir. Geçersiz barkodlu ya da adsız satır alınmaz."""
    governance.sart_kos(KAYNAK, "aktarim", env)
    dosya, hedef = Path(dosya), db_yolu(env)
    ozet = hashlib.sha256(dosya.read_bytes()).hexdigest()
    hedef.parent.mkdir(parents=True, exist_ok=True)
    gecici = hedef.with_name(hedef.name + ".tmp")
    gecici.unlink(missing_ok=True)
    csv.field_size_limit(10_000_000)
    ac = gzip.open if dosya.suffix == ".gz" else open
    okunan = atlanan = 0
    with ac(dosya, "rb") as ham, closing(sqlite3.connect(gecici)) as c:
        c.execute("CREATE TABLE urun(barkod TEXT PRIMARY KEY, ad TEXT NOT NULL, marka TEXT, kategori TEXT, icerik TEXT, url TEXT, degisim TEXT)")
        c.execute("CREATE TABLE meta(anahtar TEXT PRIMARY KEY, deger TEXT)")
        okuyucu = csv.reader(io.TextIOWrapper(ham, encoding="utf-8", errors="replace", newline=""), delimiter="\t", quoting=csv.QUOTE_NONE)
        basliklar = next(okuyucu, [])
        eksik = [s for s in _SUTUNLAR if s not in basliklar]
        if eksik:
            raise ValueError(f"Beklenen sütunlar yok: {', '.join(eksik)}")
        sira = {s: basliklar.index(s) for s in _SUTUNLAR}
        for satir in okuyucu:
            okunan += 1
            if len(satir) != len(basliklar):        # kırık satır: sütunlar kayar, veri uydurulmuş olur
                atlanan += 1
                continue
            al = lambda s: satir[sira[s]].strip()
            barkod, ad = gtin_gecerli(al("code")), al("product_name")[:400]
            if not barkod or not ad:
                atlanan += 1
                continue
            url = al("url")
            c.execute("INSERT OR REPLACE INTO urun VALUES(?,?,?,?,?,?,?)",
                      (barkod, ad, al("brands_en")[:200] or None, al("categories_en")[:500] or None, al("ingredients_text")[:8000] or None,
                       url if url.startswith(("https://world.openbeautyfacts.org/", "http://world.openbeautyfacts.org/")) else None,
                       _tarih(al("last_modified_t"))))
        k = governance.kayit(KAYNAK)
        c.executemany("INSERT INTO meta VALUES(?,?)", [
            ("kaynak", k["ad"]), ("adres", k["adres"]), ("lisans", k["lisans"]), ("atif", k["atif"]), ("dosya_sha256", ozet),
            ("lisans_url", LISANS_URL), ("icerik_lisans_url", ICERIK_LISANS_URL), ("yontem", YONTEM),
            ("indirme_tarihi", indirme_tarihi or dt.datetime.now(dt.timezone.utc).date().isoformat()), ("okunan", str(okunan)), ("atlanan", str(atlanan))])
        c.commit()
        urun, icerikli = c.execute("SELECT count(*), count(icerik) FROM urun").fetchone()
    if not urun:
        gecici.unlink(missing_ok=True)
        raise ValueError("Dosyada kullanılabilir ürün yok; mevcut kütüphane değiştirilmedi.")
    os.replace(gecici, hedef)
    return {"okunan": okunan, "urun": urun, "icerikli": icerikli, "atlanan": atlanan, "sha256": ozet}


def _sorgu(sql: str, parametreler=(), env=None) -> list[dict]:
    governance.sart_kos(KAYNAK, "ticari_gosterim", env)          # durdurulan kaynak gösterilmez
    yol = db_yolu(env)
    if not yol.is_file():
        return []
    with closing(sqlite3.connect(f"{yol.resolve().as_uri()}?mode=ro", uri=True)) as c:
        c.row_factory = sqlite3.Row
        return [dict(r) for r in c.execute(sql, parametreler)]


def atif_bilgisi() -> dict:
    """Bu veriyi döndüren her yanıtta yer alır (ODbL 4.3)."""
    k = governance.kayit(KAYNAK)
    return {"atif": k["atif"], "lisans_url": LISANS_URL, "icerik_lisans_url": ICERIK_LISANS_URL}


def dagitim_dosyasi(env=None) -> Path | None:
    """ODbL 4.6: türetilmiş veritabanının tamamı alıcılara ücretsiz sunulur. Müşteri verisi bu dosyada hiç bulunmaz."""
    governance.sart_kos(KAYNAK, "yeniden_dagitim", env)
    yol = db_yolu(env)
    return yol if yol.is_file() else None


def durum(env=None) -> dict:
    meta = {r["anahtar"]: r["deger"] for r in _sorgu("SELECT anahtar, deger FROM meta", env=env)}
    if not meta:
        return {"yuklu": False, "urun": 0, "icerikli": 0}
    s = _sorgu("SELECT count(*) AS urun, count(icerik) AS icerikli, max(degisim) AS son FROM urun", env=env)[0]
    return {"yuklu": True, "lisans_url": LISANS_URL, "icerik_lisans_url": ICERIK_LISANS_URL, "yontem": YONTEM, **meta, "urun": s["urun"], "icerikli": s["icerikli"],
            "son_urun_degisimi": s["son"]}


def ara(metin: str, limit: int = 30, env=None) -> list[dict]:
    q = "%" + metin.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return _sorgu("SELECT barkod, ad, marka, icerik IS NOT NULL AS icerik_var FROM urun WHERE ad LIKE ? ESCAPE '\\' OR marka LIKE ? ESCAPE '\\' "
                  "OR barkod LIKE ? ESCAPE '\\' ORDER BY icerik IS NULL, ad LIMIT ?", (q, q, q, max(1, min(limit, 100))), env)


def urun(barkod: str, env=None) -> dict | None:
    r = _sorgu("SELECT * FROM urun WHERE barkod = ?", (barkod,), env)
    return {**r[0], "inci": inci_ayir(r[0]["icerik"]), "url": r[0]["url"] or URUN_SAYFASI + r[0]["barkod"]} if r else None


@lru_cache(maxsize=2)
def _icerik_dizini(yol: str, surum: int) -> tuple:
    """Ayrıştırılmış içerik listeleri; dosya değişince (`surum`) yeniden kurulur. Kaynak izni çağıran sorguda denetlenir."""
    with closing(sqlite3.connect(f"{Path(yol).resolve().as_uri()}?mode=ro", uri=True)) as c:
        satirlar = c.execute("SELECT barkod, ad, marka, icerik FROM urun WHERE icerik IS NOT NULL").fetchall()
    return tuple((k, a, m, liste, frozenset(liste)) for k, a, m, i in satirlar if len(liste := inci_ayir(i)) >= 3)


def benzer(barkod: str, limit: int = 8, min_skor: float = 0.3, env=None) -> list[dict]:
    hedef = urun(barkod, env)
    if not hedef or len(hedef["inci"]) < 3:
        return []
    a = set(hedef["inci"])
    sonuc = []
    yol = db_yolu(env)
    for kod, ad, marka, liste, kume in _icerik_dizini(str(yol), yol.stat().st_mtime_ns):
        ortak = len(a & kume)
        # Ön eleme: ortak içerik çok azsa sıra ağırlıklı skor hesaplanmaz.
        if kod == barkod or ortak < 2 or ortak < 0.15 * (len(a) + len(kume) - ortak):
            continue
        if (skor := benzerlik(hedef["inci"], liste)) >= min_skor:
            sonuc.append({"barkod": kod, "ad": ad, "marka": marka, "benzerlik": round(skor, 3), "ortak": ortak})
    return sorted(sonuc, key=lambda x: (-x["benzerlik"], x["barkod"]))[:limit]
