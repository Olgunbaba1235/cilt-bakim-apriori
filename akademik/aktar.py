"""Yalnız Trendyol, yalnız izinli canlı erişim. python -B -m akademik.aktar"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
import unicodedata
from collections import deque
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from akademik.izin import ENGINE, LIVE, STATE, gates, now, require
from akademik.katalog import progress, publish


def integration():
    """Bağımsız motorun kurulu sürümünü aynı bilgisayarda salt okunur kullan."""
    if not (ENGINE / "source.py").is_file():
        raise RuntimeError("Bağımsız motor bulunamadı.")
    sys.dont_write_bytecode = True
    if str(ENGINE) not in sys.path:
        sys.path.insert(0, str(ENGINE))
    deps = str(ENGINE / ".venv" / "Lib" / "site-packages")
    if deps not in sys.path:
        sys.path.append(deps)
    import docker_guard
    import parse_catalog
    import scope
    import source
    import store
    for module in (source, parse_catalog, scope, store, docker_guard):
        if Path(module.__file__).resolve().parent != ENGINE:
            raise ImportError("Motor modülü beklenen klasörden yüklenmedi.")
    return source, parse_catalog, scope, store, docker_guard


def plain(value):
    if not isinstance(value, str):
        return None
    value = unicodedata.normalize("NFC", " ".join(value.split()))
    if not value or re.search(r"@|https?://|(?:\+?\d[ ().-]*){10,}", value, re.I):
        return None
    return value


def descriptions(html, url, parser):
    """Açıklamayı ürün ve SKU ile bağla. Eşleşmeyen varyanta açıklama taşıma."""
    from bs4 import BeautifulSoup

    data = {}
    for block in BeautifulSoup(html, "html.parser").select('script[type="application/ld+json"]'):
        for root in parser.objects(json.loads(block.get_text())):
            for node in [root, *parser.objects(root.get("@graph"))]:
                products = parser.objects(node.get("hasVariant")) if node.get("@type") == "ProductGroup" else [node]
                for item in products:
                    if item.get("@type") != "Product":
                        continue
                    if item.get("url") and parser.link(url, item["url"]) != url:
                        continue
                    desc = item.get("description")
                    if isinstance(desc, str):
                        sku = parser.text(str(item["sku"])) if item.get("sku") is not None else None
                        data[sku] = plain(BeautifulSoup(desc, "html.parser").get_text(" ", strip=True))
    return data


def clean(row, desc, cfg):
    if row["source"] != "authorized_live" or row["platform"] != "trendyol":
        raise PermissionError("Kaynak canlı Trendyol değil.")
    fields = cfg["fields"]
    sku = plain(row["varyant_id"])
    if row["varyant_id"] and (not sku or "varyant" not in fields):
        return None
    name = plain(row["ad"])
    if not name:
        return None
    current = old = discount = None
    if "fiyat" in fields and row["para_birimi"] == "TRY" and len(row["satici_teklifleri"]) <= 1:
        current, old = row["fiyat"], row["onceki_fiyat"]
        if current and old and old >= current:
            discount = float(round(100 * (1 - Decimal(str(current)) / Decimal(str(old))), 2))
    inci = row.get("inci") or row["ozellikler"].get("İçerik Listesi")
    return dict(
        urun_id=row["platform_urun_id"], varyant=sku or "", ad=name,
        marka=plain(row["marka"]) if "marka" in fields else None,
        kategori=plain(" > ".join(row["kategori_yolu"])) if "kategori" in fields else None,
        fiyat=current, onceki_fiyat=old, indirim_yuzde=discount,
        puan=row["puan"] if "puan" in fields else None,
        degerlendirme_sayisi=row["degerlendirme_sayisi"] if "degerlendirme_sayisi" in fields else None,
        aciklama=desc if "ozellikler" in fields and cfg.get("description_allowed") is True else None,
        icerik=plain(inci) if "icerik" in fields else None,
        url=row["url"], zaman=row["zaman"], kaynak_ozet=row["kaynak_ozet"],
        platform=row["platform"], kaynak=row["source"],
    )


def reserve(limit):
    """Robots ve yeniden denemeler de günlük istek sınırına dahil."""
    day = now()[:10]
    with closing(sqlite3.connect(STATE / "istek.db")) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS gun(tarih TEXT PRIMARY KEY, n INTEGER)")
        db.execute("INSERT OR IGNORE INTO gun VALUES(?,0)", (day,))
        used = db.execute("SELECT n FROM gun WHERE tarih=?", (day,)).fetchone()[0]
        # Aynı izinle çalışan bağımsız motorun mevcut canlı sayacını dikkate al.
        ledger = LIVE / "catalog.sqlite3"
        if ledger.exists():
            with closing(sqlite3.connect(ledger.as_uri() + "?mode=ro", uri=True)) as other:
                result = other.execute("SELECT value FROM meta WHERE key=?", ("requests:" + day,)).fetchone()
                used += int(result[0]) if result else 0
        if limit is not None and used >= limit:
            raise RuntimeError("Günlük sınır doldu.")
        db.execute("UPDATE gun SET n=n+1 WHERE tarih=?", (day,))


def collect(cfg, stats):
    source, parser, scope, store, docker = integration()
    import httpx

    if docker.container_engine_running():
        raise RuntimeError("Diğer Trendyol motoru etkin.")
    with store.collector_lock() as lease, httpx.Client(trust_env=False, timeout=10) as client:
        live = source.Live(cfg, client)
        approved = set(live.pages)
        if any(parser.CATEGORY.fullmatch(urlsplit(u).path) and not scope.category_in_scope(u)
               for u in approved):
            raise PermissionError("Kozmetik kapsamı dışındaki kategoriye erişilemez.")

        def guard():
            lease.check()
            require(cfg["fingerprint"])
            reserve(live.max_requests_per_day)
            stats["istek"] += 1
            progress(**stats)

        live.guard = guard
        queue = deque(dict.fromkeys(live.seeds))
        seen = set(queue)
        records = {}
        stats.update(durum="Taranıyor", hedef=len(queue))
        progress(**stats)
        while queue:
            url = queue.popleft()
            try:
                html = live.get(url)
                if re.search(r"captcha|access denied|erişim engellendi|robot doğrulama", html[:2000], re.I):
                    raise PermissionError("Erişim doğrulaması.")
                links, rows = parser.parse(html, url, now(), live.source)
            except PermissionError:
                (STATE / "ACCESS_STOP").touch()
                raise
            stats["sayfa"] += 1
            for link in links:
                if link in approved and link not in seen:
                    seen.add(link)
                    queue.append(link)
            stats["hedef"] = len(seen)
            desc = {}
            if rows and cfg.get("description_allowed") is True and "ozellikler" in cfg["fields"]:
                desc = descriptions(html, url, parser)
            for row in rows:
                stats["ham"] += 1
                if row["url"] != url or row["kaynak_ozet"] != hashlib.sha256(html.encode()).hexdigest():
                    raise ValueError("Kaynak uyuşmuyor.")
                if not scope.in_scope(" ".join(row["kategori_yolu"]) or row["ad"]):
                    stats["elenen"] += 1
                    continue
                item = clean(row, desc.get(row["varyant_id"]), cfg)
                if not item:
                    stats["elenen"] += 1
                    continue
                key = (item["urun_id"], item["varyant"])
                if key in records:
                    if any(records[key][k] != v for k, v in item.items()
                           if k not in {"url", "kaynak_ozet", "zaman"}):
                        raise ValueError("Çelişkili mükerrer gözlem.")
                    stats["tekrar"] += 1
                else:
                    records[key] = item
            stats["tekil"] = len(records)
            progress(**stats)
        stats["durum"] = "Doğrulanıyor"
        progress(**stats)
        lease.check()
        publish(list(records.values()), stats["tur"], cfg)
        stats.update(durum="Tamamlandı", urun=len({k[0] for k in records}))
        progress(**stats)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--tara", action="store_true", help="İzinli canlı turu başlat")
    args = cli.parse_args()
    cfg, errors = gates()
    if errors:
        print("DURDU • Canlı istek gönderilmedi.", *errors, sep="\n")
        return 2
    if not args.tara:
        print("Yerel izin kontrolleri geçti. Ağ isteği yapılmadı.")
        return 0
    stats = dict(tur=uuid4().hex, durum="Başlatılıyor", istek=0, hedef=0, sayfa=0, ham=0,
                 tekil=0, elenen=0, tekrar=0, urun=0)
    STATE.mkdir(parents=True, exist_ok=True)
    try:
        with closing(sqlite3.connect(STATE / "kilit.db", timeout=0)) as lock:
            lock.execute("BEGIN EXCLUSIVE")
            try:
                collect(cfg, stats)
            except (Exception, KeyboardInterrupt) as exc:
                stats.update(durum="Durduruldu", hata=type(exc).__name__)
                progress(**stats)
                print("Tur durduruldu. Önceki veri korundu.", type(exc).__name__)
                return 1
    except sqlite3.OperationalError:
        print("Tur kilidi alınamadı.")
        return 1
    print(json.dumps(stats, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
