"""Tenant-scoped seller SKU costs and stock."""
from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("seller_costs", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("organizasyon_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
                    sa.Column("barkod", sa.String(64), nullable=False), sa.Column("maliyet", sa.Float(), nullable=False),
                    sa.Column("komisyon", sa.Float()), sa.Column("kargo", sa.Float()), sa.Column("kdv", sa.Float()),
                    sa.Column("stok", sa.Integer()), sa.Column("guncelleme", sa.DateTime(timezone=True), nullable=False),
                    sa.UniqueConstraint("organizasyon_id", "barkod", name="uq_seller_cost"))
    op.create_index("ix_seller_costs_organizasyon_id", "seller_costs", ["organizasyon_id"])
    if op.get_context().dialect.name == "postgresql":
        op.execute("ALTER TABLE seller_costs ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE seller_costs FORCE ROW LEVEL SECURITY")
        op.execute("CREATE POLICY seller_costs_scope ON seller_costs USING "
                   "(organizasyon_id = nullif(current_setting('dermaai.tenant', true), '')::integer)")


def downgrade():
    op.drop_table("seller_costs")
