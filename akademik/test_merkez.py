"""Gerçek izin yokken koruma testleri. Ürün, izin, HTML veya sonuç üretilmez."""
import os
import sqlite3
import sys
import unittest
from contextlib import closing
from unittest.mock import patch

from akademik import aktar, analiz, izin, katalog
from akademik.sorular import QUESTIONS
from dermaai import governance


class TrendyolBoundary(unittest.TestCase):
    def test_no_config(self):
        cfg, errors = izin.gates({})
        self.assertIsNone(cfg)
        self.assertTrue(any("yazılı izin" in e.lower() for e in errors))

    def test_no_live_without_permission(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(sys, "argv", ["aktar", "--tara"]), \
                patch.object(aktar, "integration") as integration, patch.object(aktar, "progress") as write:
            self.assertEqual(aktar.main(), 2)
            integration.assert_not_called()
            write.assert_not_called()

    def test_no_analysis_or_db_read(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(sqlite3, "connect") as db:
            with self.assertRaises(PermissionError):
                analiz.analyze()
            db.assert_not_called()

    def test_no_empty_publish(self):
        with self.assertRaises(ValueError):
            katalog.publish([], None, None)

    def test_separate_db(self):
        self.assertEqual(izin.DB.relative_to(izin.ROOT).as_posix(), "data/akademik_trendyol/trendyol.sqlite3")
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(katalog.SQL)
            fields = tuple(x[1] for x in db.execute("PRAGMA table_info(urun)"))
            self.assertEqual(fields, katalog.COLUMNS)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM urun").fetchone()[0], 0)

    def test_no_other_sources(self):
        for path in (izin.ROOT/"akademik").glob("*.py"):
            if path.name.startswith("test"):
                continue
            self.assertNotRegex(path.read_text("utf8").casefold(),
                                r"open beauty facts|open_beauty_facts|merkez\.db|ham\.db|[\\/]legacy|fixtures")
        self.assertFalse(governance.karar("legacy_browser_import", "aktarim", {})[0])
        self.assertEqual(len(QUESTIONS), 10)

    def test_registry(self):
        for k in ("trendyol_web", "maviapi"):
            source = governance.kayit(k)
            self.assertEqual(source["durum"], "kosullu")
            self.assertEqual(source["son_inceleme"], "2026-12-27")
            self.assertEqual(source["yeniden_dagitim"], "Hayır")

    @unittest.skipUnless(izin.ENGINE.is_dir(), "Bağımsız motor kurulu değil")
    def test_engine_modules(self):
        source, parser, _, _, _ = aktar.integration()
        self.assertEqual(source.ROBOTS, "https://www.trendyol.com/robots.txt")
        self.assertEqual(parser.ORIGIN, "https://www.trendyol.com")
        self.assertEqual(source.Live.source, "authorized_live")


if __name__ == "__main__":
    unittest.main()
