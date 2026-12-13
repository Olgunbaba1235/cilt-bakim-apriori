"""Tenant-scoped support tickets."""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("support_tickets", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("organizasyon_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
                    sa.Column("konu", sa.String(120), nullable=False), sa.Column("mesaj", sa.Text(), nullable=False),
                    sa.Column("durum", sa.String(20), nullable=False), sa.Column("olusturma", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_support_tickets_organizasyon_id", "support_tickets", ["organizasyon_id"])
    if op.get_context().dialect.name == "postgresql":
        op.execute("ALTER TABLE support_tickets ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE support_tickets FORCE ROW LEVEL SECURITY")
        op.execute("CREATE POLICY support_scope ON support_tickets USING "
                   "(organizasyon_id = nullif(current_setting('dermaai.tenant', true), '')::integer)")


def downgrade():
    op.drop_table("support_tickets")
