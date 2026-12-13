"""Tenant-scoped seller ad/campaign spend and market product matches."""
from alembic import op
import sqlalchemy as sa

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def _rls(tablo, politika):
    if op.get_context().dialect.name == "postgresql":
        op.execute(f"ALTER TABLE {tablo} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tablo} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {politika} ON {tablo} USING "
                   "(organizasyon_id = nullif(current_setting('dermaai.tenant', true), '')::integer)")


def upgrade():
    op.create_table("seller_ad_spend", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("organizasyon_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
                    sa.Column("barkod", sa.String(64), nullable=False), sa.Column("tur", sa.String(12), nullable=False),
                    sa.Column("bas", sa.Date(), nullable=False), sa.Column("bit", sa.Date(), nullable=False),
                    sa.Column("harcama", sa.Float(), nullable=False), sa.Column("guncelleme", sa.DateTime(timezone=True), nullable=False),
                    sa.UniqueConstraint("organizasyon_id", "barkod", "tur", "bas", "bit", name="uq_seller_spend"))
    op.create_index("ix_seller_ad_spend_organizasyon_id", "seller_ad_spend", ["organizasyon_id"])
    _rls("seller_ad_spend", "seller_spend_scope")
    op.create_table("market_api_matches", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("organizasyon_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
                    sa.Column("barkod", sa.String(64), nullable=False), sa.Column("kaynak", sa.String(32), nullable=False),
                    sa.Column("urun_anahtari", sa.String(80), nullable=False), sa.Column("guven", sa.Float(), nullable=False),
                    sa.Column("tur", sa.String(8), nullable=False), sa.Column("onayli", sa.Boolean(), nullable=False),
                    sa.Column("olusturma", sa.DateTime(timezone=True), nullable=False),
                    sa.UniqueConstraint("organizasyon_id", "barkod", "kaynak", "urun_anahtari", name="uq_market_match"))
    op.create_index("ix_market_api_matches_organizasyon_id", "market_api_matches", ["organizasyon_id"])
    _rls("market_api_matches", "market_match_scope")


def downgrade():
    op.drop_table("market_api_matches")
    op.drop_table("seller_ad_spend")
