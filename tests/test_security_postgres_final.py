"""Run against a newly migrated, synthetic-only PostgreSQL database."""

import os
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from dermaai.db.models import DestekKaydi, EkipDaveti, GuvenlikOlayi, HaftalikRapor, Organizasyon, Tarama, VeriTalebi, simdi
from dermaai.db.session import motor_olustur
from dermaai.services import accounts, privacy

URL = os.getenv("DERMAAI_FINAL_PG", "")
pytestmark = [pytest.mark.postgres, pytest.mark.skipif(not URL, reason="isolated PostgreSQL database required")]


def test_rls_audit_ve_kalici_silme():
    from sqlalchemy.orm import Session

    assert URL.rsplit("/", 1)[1] == "dermaai_final_security_test"
    engine = motor_olustur(URL)
    try:
        with Session(engine) as s, s.begin():
            tag = uuid4().hex
            a = accounts.kayit(s, "Sentetik A", f"final-a-{tag}@example.invalid", "yalniz-test-parola-4")
            b = accounts.kayit(s, "Sentetik B", f"final-b-{tag}@example.invalid", "yalniz-test-parola-4")
            s.add(VeriTalebi(organizasyon_id=a.organizasyon_id, kullanici_id=a.id))
            s.add_all(Tarama(kaynak="trendyol_seller_api", baslangic=simdi(), durum="success", robots_uyumlu=True,
                             parametreler={"organizasyon_id": k.organizasyon_id}) for k in (a, b))
            for k in (a, b):
                s.add(DestekKaydi(organizasyon_id=k.organizasyon_id, konu="Sentetik", mesaj="Sentetik destek"))
                s.add(EkipDaveti(id=uuid4().hex, organizasyon_id=k.organizasyon_id, eposta=k.eposta, rol="analist", bitis=simdi()))
                s.add(HaftalikRapor(organizasyon_id=k.organizasyon_id, hafta=simdi().date(), govde=b"fixture"))
            s.flush()
            a_id, b_id = a.organizasyon_id, b.organizasyon_id
            t_id = s.scalar(select(VeriTalebi.id).where(VeriTalebi.organizasyon_id == a_id))
        with engine.begin() as c:
            c.execute(text("INSERT INTO watchlist_items (organizasyon_id,tur,referans,olusturma) "
                           "VALUES (:a,'marka','sentetik-a',now()), (:b,'marka','sentetik-b',now())"), {"a":a_id,"b":b_id})
            c.execute(text("SET LOCAL ROLE dermaai_final_test_app"))
            assert c.scalar(text("SELECT count(*) FROM watchlist_items")) == 0
            c.execute(text("SELECT set_config('dermaai.tenant', :a, true)"), {"a": str(a_id)})
            assert c.execute(text("SELECT referans FROM watchlist_items")).scalars().all() == ["sentetik-a"]
            assert c.execute(text("SELECT parametreler->>'organizasyon_id' FROM scans")).scalars().all() == [str(a_id)]
            for model in (DestekKaydi, EkipDaveti, HaftalikRapor):
                assert c.execute(select(model.organizasyon_id)).scalars().all() == [a_id]
            assert c.execute(text("DELETE FROM watchlist_items WHERE organizasyon_id = :b"), {"b":b_id}).rowcount == 0
            c.execute(text("INSERT INTO security_events (organizasyon_id,kullanici_id,zaman,olay) VALUES (:a,0,now(),'sentetik')"), {"a": a_id})
            for sql in ("UPDATE security_events SET olay='degisti'", "DELETE FROM security_events", "TRUNCATE security_events",
                        "INSERT INTO watchlist_items (organizasyon_id,tur,referans,olusturma) VALUES (:b,'marka','izinsiz',now())"):
                with pytest.raises(DBAPIError) as exc, c.begin_nested():
                    c.execute(text(sql), {"b": b_id})
                assert exc.value.orig.sqlstate == "42501"
        with engine.begin() as c:
            c.execute(text("SET LOCAL ROLE dermaai_final_test_app"))
            assert c.scalar(text("SELECT count(*) FROM watchlist_items")) == 0
        with Session(engine) as s, s.begin():
            with pytest.raises(ValueError):
                privacy.kurulus_sil(s, t_id, b_id)
            privacy.kurulus_sil(s, t_id, a_id)
        with Session(engine) as s:
            assert s.get(Organizasyon, a_id) is None
            assert s.get(Organizasyon, b_id) is not None
            assert s.scalar(text("SELECT count(*) FROM watchlist_items WHERE organizasyon_id=:id"), {"id": a_id}) == 0
            assert s.scalar(text("SELECT count(*) FROM security_events WHERE organizasyon_id=:id"), {"id": a_id}) == 2
            assert s.scalar(select(Tarama.id).where(Tarama.parametreler["organizasyon_id"].as_integer() == a_id)) is None
        with Session(engine) as s, s.begin():
            eski = GuvenlikOlayi(organizasyon_id=b_id, kullanici_id=0, olay="saklama_testi", zaman=simdi()-timedelta(days=90))
            s.add(eski)
            s.flush()
            eski_id = eski.id
            assert privacy.saklama_uygula(s, simdi()-timedelta(days=60))["olay"] >= 1
        with Session(engine) as s:
            assert s.get(GuvenlikOlayi, eski_id) is None
    finally:
        engine.dispose()
