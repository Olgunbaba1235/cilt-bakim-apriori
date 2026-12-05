"""PostgreSQL üzerinde (CI'da `alembic upgrade head` + `import-legacy` sonrası) gerçek veriyle duman testi."""
from __future__ import annotations

import os

import pytest

pytestmark = [pytest.mark.postgres,
              pytest.mark.skipif(os.getenv("DERMAAI_TEST_PG") != "1", reason="Yalnız CI PostgreSQL adımında çalışır")]


def test_postgres_aktif_veri_ve_analiz():
    from dermaai.db.session import oturum
    from dermaai.services import analysis, dataset
    with oturum() as s:
        assert dataset.aktif_tarama(s) is None  # karantina gerçek modda görünmez
        t = dataset.aktif_tarama(s, "demo")
        assert t is not None and t.kaynak == "legacy_browser_import" and t.karantina
        df = dataset.aktif_veri(s, mod="demo")
        assert len(df) == 864 and df["siparis_rozeti_min"].isna().any()
        g = analysis.genel_bakis(analysis.veri(s, mod="demo"))
        assert g["urun"] == 864
        r = analysis.yz_analizi(s, df, mod="demo")
        assert r["regresyon"]["yeterli"]
