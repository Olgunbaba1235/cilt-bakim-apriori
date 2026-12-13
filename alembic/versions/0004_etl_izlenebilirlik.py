"""Dosya aktarımlarının benzersiz anahtarı ve geçmiş ürün bilgisi."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("scans", sa.Column("aktarim_anahtari", sa.String(64), nullable=True))
    op.create_index("ix_scans_aktarim_anahtari", "scans", ["aktarim_anahtari"], unique=True)
    op.add_column("product_snapshots", sa.Column("urun_bilgisi", sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table("product_snapshots") as batch:
        batch.drop_column("urun_bilgisi")
    with op.batch_alter_table("scans") as batch:
        batch.drop_index("ix_scans_aktarim_anahtari")
        batch.drop_column("aktarim_anahtari")
