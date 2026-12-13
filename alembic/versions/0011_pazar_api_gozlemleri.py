"""Market API targets, observations and credit ledger (platform-level, no tenant data)."""
from alembic import op
import sqlalchemy as sa

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("market_api_targets", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("kaynak", sa.String(32), nullable=False), sa.Column("urun_anahtari", sa.String(80), nullable=False),
                    sa.Column("url", sa.String(600)), sa.Column("oncelik", sa.Float(), nullable=False),
                    sa.Column("aktif", sa.Boolean(), nullable=False), sa.Column("son_cekim", sa.DateTime(timezone=True)),
                    sa.Column("son_degisim", sa.DateTime(timezone=True)), sa.Column("degisim_sayisi_30g", sa.Integer(), nullable=False),
                    sa.Column("ardisik_degismeyen", sa.Integer(), nullable=False), sa.Column("hata_sayisi", sa.Integer(), nullable=False),
                    sa.Column("sonraki_deneme", sa.DateTime(timezone=True)), sa.Column("olusturma", sa.DateTime(timezone=True), nullable=False),
                    sa.UniqueConstraint("kaynak", "urun_anahtari", name="uq_market_target"))
    op.create_table("market_api_observations", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("kaynak", sa.String(32), nullable=False), sa.Column("urun_anahtari", sa.String(80), nullable=False),
                    sa.Column("zaman", sa.DateTime(timezone=True), nullable=False), sa.Column("fiyat", sa.Float(), nullable=False),
                    sa.Column("ad", sa.String(600)), sa.Column("marka", sa.String(200)), sa.Column("kategori", sa.String(300)),
                    sa.Column("satici", sa.String(200)), sa.Column("stokta", sa.Boolean()), sa.Column("puan", sa.Float()),
                    sa.Column("degerlendirme_sayisi", sa.Integer()), sa.Column("kampanyalar", sa.JSON()),
                    sa.Column("istek_kimligi", sa.String(80), nullable=False), sa.Column("ham_ozet", sa.String(64)),
                    sa.Column("kalite", sa.String(12), nullable=False))
    op.create_index("ix_market_obs_key_time", "market_api_observations", ["kaynak", "urun_anahtari", "zaman"])
    op.create_table("market_api_credit_ledger", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("kaynak", sa.String(32), nullable=False), sa.Column("zaman", sa.DateTime(timezone=True), nullable=False),
                    sa.Column("kredi", sa.Integer(), nullable=False), sa.Column("urun_anahtari", sa.String(80)),
                    sa.Column("durum", sa.String(12), nullable=False))
    op.create_index("ix_market_ledger_time", "market_api_credit_ledger", ["kaynak", "zaman"])


def downgrade():
    op.drop_table("market_api_credit_ledger")
    op.drop_table("market_api_observations")
    op.drop_table("market_api_targets")
