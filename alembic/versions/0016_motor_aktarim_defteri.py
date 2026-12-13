"""Import ledger for the independent Trendyol engine output (platform-level, no tenant data, no personal data)."""
from alembic import op
import sqlalchemy as sa

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("market_import_batches", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("platform", sa.String(24), nullable=False),
                    sa.Column("kaynak_etiketi", sa.String(24), nullable=False), sa.Column("tur_id", sa.String(64), nullable=False),
                    sa.Column("dosya_ozeti", sa.String(64), nullable=False), sa.Column("sema_surumu", sa.Integer(), nullable=False),
                    sa.Column("izin_referansi", sa.String(120)), sa.Column("zaman", sa.DateTime(timezone=True), nullable=False),
                    sa.Column("satir", sa.Integer(), nullable=False), sa.Column("yeni_teklif", sa.Integer(), nullable=False),
                    sa.Column("guncellenen", sa.Integer(), nullable=False), sa.Column("yeni_fiyat_satiri", sa.Integer(), nullable=False),
                    sa.Column("degismeyen", sa.Integer(), nullable=False), sa.Column("eski_atlanan", sa.Integer(), nullable=False),
                    sa.Column("kalite_ortalama", sa.Float()), sa.Column("inceleme", sa.JSON()),
                    sa.UniqueConstraint("platform", "kaynak_etiketi", "tur_id", "dosya_ozeti", name="uq_market_import_batch"))
    op.create_index("ix_market_import_batches_platform", "market_import_batches", ["platform"])
    op.create_index("ix_market_import_batches_zaman", "market_import_batches", ["zaman"])


def downgrade():
    op.drop_table("market_import_batches")
