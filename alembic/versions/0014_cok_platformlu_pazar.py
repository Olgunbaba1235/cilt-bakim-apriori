"""Multi-platform market: canonical products, per-platform offers (separate), price history, source state (platform-level, no tenant data)."""
from alembic import op
import sqlalchemy as sa

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade():
    ts = lambda ad, **k: sa.Column(ad, sa.DateTime(timezone=True), **k)
    op.create_table("market_products", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("ad", sa.String(600), nullable=False),
                    sa.Column("marka", sa.String(200)), sa.Column("barkod", sa.String(14)), sa.Column("miktar_metni", sa.String(60)),
                    sa.Column("kategori_yolu", sa.JSON()), ts("olusturma", nullable=False))
    op.create_index("ix_market_products_barkod", "market_products", ["barkod"])
    op.create_table("market_offers", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("platform", sa.String(24), nullable=False),
                    sa.Column("platform_urun_id", sa.String(80), nullable=False), sa.Column("url", sa.String(600), nullable=False),
                    sa.Column("urun_id", sa.Integer(), sa.ForeignKey("market_products.id", ondelete="SET NULL")),
                    sa.Column("eslesme_guveni", sa.Float()), sa.Column("eslesme_yontemi", sa.String(12)),
                    sa.Column("eslesme_durumu", sa.String(14), nullable=False), sa.Column("eslesme_gerekce", sa.JSON()),
                    sa.Column("ad", sa.String(600)), sa.Column("marka", sa.String(200)), sa.Column("barkod", sa.String(14)),
                    sa.Column("miktar_metni", sa.String(60)), sa.Column("kategori_yolu", sa.JSON()), sa.Column("ozellikler", sa.JSON()),
                    sa.Column("inci", sa.Text()), sa.Column("satici_adi", sa.String(200)), sa.Column("satici_puani", sa.Float()),
                    sa.Column("kalite", sa.Float(), nullable=False), sa.Column("aktif", sa.Boolean(), nullable=False),
                    ts("ilk_gorulme", nullable=False), ts("son_gorulme", nullable=False), ts("son_basarili_guncelleme", nullable=False),
                    sa.UniqueConstraint("platform", "platform_urun_id", name="uq_market_offer"))
    op.create_index("ix_market_offers_platform", "market_offers", ["platform"])
    op.create_index("ix_market_offers_urun_id", "market_offers", ["urun_id"])
    op.create_table("market_offer_prices", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("teklif_id", sa.Integer(), sa.ForeignKey("market_offers.id", ondelete="CASCADE"), nullable=False),
                    ts("zaman", nullable=False), sa.Column("fiyat", sa.Float()), sa.Column("onceki_fiyat", sa.Float()),
                    sa.Column("indirim_orani", sa.Float()), sa.Column("stok_durumu", sa.String(10)), sa.Column("puan", sa.Float()),
                    sa.Column("degerlendirme_sayisi", sa.Integer()), sa.Column("kalite", sa.Float(), nullable=False),
                    sa.Column("kaynak_ozet", sa.String(64)))
    op.create_index("ix_market_offer_prices", "market_offer_prices", ["teklif_id", "zaman"])
    op.create_table("market_source_state", sa.Column("kaynak", sa.String(24), primary_key=True), sa.Column("durduruldu", sa.Boolean(), nullable=False),
                    sa.Column("neden", sa.String(300)), sa.Column("ardisik_hata", sa.Integer(), nullable=False), ts("son_basarili"),
                    ts("guncelleme", nullable=False))
    op.create_table("market_scrape_categories", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("platform", sa.String(24), nullable=False),
                    sa.Column("yol", sa.String(300), nullable=False), sa.Column("ad", sa.String(200), nullable=False), sa.Column("grup", sa.String(40)),
                    sa.Column("kaynak", sa.String(8), nullable=False), sa.Column("aktif", sa.Boolean(), nullable=False), ts("son_tarama"),
                    ts("olusturma", nullable=False), sa.UniqueConstraint("platform", "yol", name="uq_market_scrape_category"))


def downgrade():
    op.drop_table("market_scrape_categories")
    op.drop_table("market_source_state")
    op.drop_table("market_offer_prices")
    op.drop_table("market_offers")
    op.drop_table("market_products")
