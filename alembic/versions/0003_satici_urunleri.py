"""Satıcının kendi ürün kataloğu (senkron başına fiyat) ve sipariş satırında indirim kolonu

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-05
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TZ = sa.DateTime(timezone=True)


def upgrade() -> None:
    with op.batch_alter_table("seller_order_lines") as b:
        b.add_column(sa.Column("indirim", sa.Float(), nullable=True))
    op.create_table(
        "seller_product_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organizasyon_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tarama_id", sa.Integer(), sa.ForeignKey("scans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("zaman", TZ, nullable=False),
        sa.Column("barkod", sa.String(64), nullable=False),
        sa.Column("urun_icerik_id", sa.BigInteger(), nullable=True),
        sa.Column("stok_kodu", sa.String(100), nullable=True),
        sa.Column("urun_adi", sa.String(600), nullable=True),
        sa.Column("marka", sa.String(200), nullable=True),
        sa.Column("kategori", sa.String(200), nullable=True),
        sa.Column("satis_fiyati", sa.Float(), nullable=True),
        sa.Column("liste_fiyati", sa.Float(), nullable=True),
        sa.Column("satista", sa.Boolean(), nullable=True),
        sa.UniqueConstraint("tarama_id", "barkod", name="uq_seller_product_scan"),
    )
    op.create_index("ix_seller_product_snapshots_organizasyon_id", "seller_product_snapshots", ["organizasyon_id"])


def downgrade() -> None:
    op.drop_index("ix_seller_product_snapshots_organizasyon_id", table_name="seller_product_snapshots")
    op.drop_table("seller_product_snapshots")
    with op.batch_alter_table("seller_order_lines") as b:
        b.drop_column("indirim")
