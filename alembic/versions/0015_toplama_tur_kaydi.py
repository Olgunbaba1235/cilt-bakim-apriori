"""Scrape run log (platform-level, no tenant data): task history, request counts, error history for the data source control center."""
from alembic import op
import sqlalchemy as sa

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("market_scrape_runs", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("platform", sa.String(24), nullable=False),
                    sa.Column("baslangic", sa.DateTime(timezone=True), nullable=False), sa.Column("bitis", sa.DateTime(timezone=True), nullable=False),
                    sa.Column("durum", sa.String(12), nullable=False), sa.Column("yeni_urun", sa.Integer(), nullable=False),
                    sa.Column("guncellenen", sa.Integer(), nullable=False), sa.Column("hata_sayisi", sa.Integer(), nullable=False),
                    sa.Column("istek", sa.Integer(), nullable=False), sa.Column("onbellek_isabeti", sa.Integer(), nullable=False),
                    sa.Column("kalite_ortalama", sa.Float()), sa.Column("neden", sa.String(300)), sa.Column("hatalar", sa.JSON()))
    op.create_index("ix_market_scrape_runs_platform", "market_scrape_runs", ["platform"])
    op.create_index("ix_market_scrape_runs_baslangic", "market_scrape_runs", ["baslangic"])


def downgrade():
    op.drop_table("market_scrape_runs")
