"""Yalnız doğrulanan canlı turu yayımla. Eski kesit hata halinde korunur."""
from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile

from akademik.izin import DB, STATE, now, require

PROGRESS = STATE / "durum.json"
COLUMNS = ("urun_id", "varyant", "ad", "marka", "kategori", "fiyat", "onceki_fiyat",
           "indirim_yuzde", "puan", "degerlendirme_sayisi", "aciklama", "icerik",
           "url", "zaman", "kaynak_ozet", "platform", "kaynak")
SQL = """
CREATE TABLE urun(
    urun_id TEXT NOT NULL, varyant TEXT NOT NULL, ad TEXT NOT NULL, marka TEXT,
    kategori TEXT, fiyat REAL CHECK(fiyat>0), onceki_fiyat REAL CHECK(onceki_fiyat>0),
    indirim_yuzde REAL CHECK(indirim_yuzde BETWEEN 0 AND 100),
    puan REAL CHECK(puan BETWEEN 0 AND 5),
    degerlendirme_sayisi INTEGER CHECK(degerlendirme_sayisi>=0),
    aciklama TEXT, icerik TEXT, url TEXT NOT NULL, zaman TEXT NOT NULL,
    kaynak_ozet TEXT NOT NULL, platform TEXT NOT NULL CHECK(platform='trendyol'),
    kaynak TEXT NOT NULL CHECK(kaynak='authorized_live'),
    PRIMARY KEY(urun_id,varyant)
);
CREATE TABLE tur (kimlik TEXT PRIMARY KEY, izin TEXT NOT NULL, bitis TEXT NOT NULL,
                  satir INTEGER NOT NULL CHECK(satir>0), durum TEXT CHECK(durum='tamamlandı'));
"""


def progress(**stats):
    STATE.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf8", dir=STATE, delete=False) as f:
        json.dump(dict(stats, zaman=now()), f, ensure_ascii=False)
    os.replace(f.name, PROGRESS)


def status():
    try:
        value = json.loads(PROGRESS.read_text("utf8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def verify(row, allowed):
    if row["platform"] != "trendyol" or row["kaynak"] != "authorized_live":
        raise ValueError("Akademik kaynak uyuşmuyor.")
    if row["url"] not in allowed or not re.fullmatch(
        r"https://www\.trendyol\.com/(?:[a-z0-9-]+/)*[a-z0-9-]+-p-[0-9]+", row["url"]
    ) or row["url"].rsplit("-p-", 1)[1] != row["urun_id"]:
        raise ValueError("Ürün kimliği veya URL kapsam dışı.")
    if not row["ad"] or not re.fullmatch("[0-9a-f]{64}", row["kaynak_ozet"]):
        raise ValueError("Eksik ürün adı veya sayfa özeti.")


def publish(rows, job, cfg):
    if not rows:
        raise ValueError("Turda kabul edilebilir ürün yok.")
    allowed = set(cfg["approved_urls"])
    with NamedTemporaryFile(dir=STATE, delete=False) as f:
        temp = Path(f.name)
    try:
        with closing(sqlite3.connect(temp)) as db:
            db.executescript(SQL)
            for row in rows:
                verify(row, allowed)
                db.execute("INSERT INTO urun VALUES (" + ",".join("?" for _ in COLUMNS) + ")",
                           tuple(row[k] for k in COLUMNS))
            db.execute("INSERT INTO tur VALUES (?,?,?,?,'tamamlandı')",
                       (job, cfg["fingerprint"], now(), len(rows)))
            db.commit()
            if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise ValueError("Veritabanı bütünlüğü sağlanamadı.")
        require(cfg["fingerprint"])
        os.replace(temp, DB)
    finally:
        temp.unlink(missing_ok=True)


def snapshot():
    """Yalnız bu projenin sabit canlı DB yolu. CSV/fixture/karantina girişi yok."""
    cfg = require()
    if not DB.is_file():
        raise FileNotFoundError("Tamamlanmış Trendyol turu yok.")
    with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        runs = db.execute("SELECT * FROM tur").fetchall()
        if len(runs) != 1 or runs[0]["durum"] != "tamamlandı" or runs[0]["izin"] != cfg["fingerprint"]:
            raise ValueError("Tur veya izin kapsamı doğrulanamadı.")
        rows = [dict(r) for r in db.execute("SELECT * FROM urun ORDER BY urun_id,varyant")]
        if not rows or len(rows) != runs[0]["satir"]:
            raise ValueError("Eksik tur.")
        allowed = set(cfg["approved_urls"])
        for row in rows:
            verify(row, allowed)
        return {**dict(runs[0]), 'alanlar': cfg['fields']}, rows
