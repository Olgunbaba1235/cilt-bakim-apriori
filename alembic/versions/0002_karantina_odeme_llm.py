"""Tarama karantinası, ödeme talepleri, LLM kullanım kaydı

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-05
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TZ = sa.DateTime(timezone=True)


def upgrade() -> None:
    with op.batch_alter_table("scans") as b:
        b.add_column(sa.Column("karantina", sa.Boolean(), nullable=False, server_default="0"))
        b.create_index("ix_scans_karantina", ["karantina"])
    # Robots uyumsuz eski aktarımlar karantinaya alınır (silinmez)
    op.execute("UPDATE scans SET karantina = TRUE WHERE kaynak = 'legacy_browser_import'"
               if op.get_bind().dialect.name == "postgresql" else
               "UPDATE scans SET karantina = 1 WHERE kaynak = 'legacy_browser_import'")

    op.create_table(
        "payment_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organizasyon_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_kodu", sa.String(32), nullable=False),
        sa.Column("saglayici", sa.String(32), nullable=False),
        sa.Column("durum", sa.String(16), nullable=False),
        sa.Column("dis_referans", sa.String(128), nullable=True, unique=True),
        sa.Column("tutar", sa.Float(), nullable=True),
        sa.Column("para_birimi", sa.String(3), nullable=False),
        sa.Column("donem_gun", sa.Integer(), nullable=False),
        sa.Column("olusturma", TZ, nullable=False),
        sa.Column("guncelleme", TZ, nullable=True),
        sa.Column("talep_eden_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_payment_requests_organizasyon_id", "payment_requests", ["organizasyon_id"])
    op.create_table(
        "llm_usage",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organizasyon_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kullanici_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("zaman", TZ, nullable=False),
        sa.Column("model", sa.String(64), nullable=False),
        sa.Column("giris_token", sa.Integer(), nullable=True),
        sa.Column("cikis_token", sa.Integer(), nullable=True),
        sa.Column("maliyet_usd", sa.Float(), nullable=True),
        sa.Column("sure_ms", sa.Integer(), nullable=True),
        sa.Column("durum", sa.String(16), nullable=False),
        sa.Column("hata", sa.String(300), nullable=True),
    )
    op.create_index("ix_llm_usage_organizasyon_id", "llm_usage", ["organizasyon_id"])
    op.create_index("ix_llm_usage_zaman", "llm_usage", ["zaman"])


def downgrade() -> None:
    op.drop_table("llm_usage")
    op.drop_table("payment_requests")
    with op.batch_alter_table("scans") as b:
        b.drop_index("ix_scans_karantina")
        b.drop_column("karantina")
