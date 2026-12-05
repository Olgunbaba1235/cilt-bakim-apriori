"""İlk şema

Revision ID: 0001
Revises:
Create Date: 2026-12-05
"""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TZ = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ad", sa.String(200), nullable=False),
        sa.Column("plan_kodu", sa.String(32), nullable=False),
        sa.Column("abonelik_durumu", sa.String(16), nullable=False),
        sa.Column("abonelik_bitis", TZ, nullable=True),
        sa.Column("olusturma", TZ, nullable=False),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organizasyon_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("eposta", sa.String(254), nullable=False),
        sa.Column("sifre_ozeti", sa.String(255), nullable=False),
        sa.Column("ad_soyad", sa.String(200), nullable=True),
        sa.Column("rol", sa.String(16), nullable=False),
        sa.Column("aktif", sa.Boolean(), nullable=False),
        sa.Column("olusturma", TZ, nullable=False),
    )
    op.create_index("ix_users_eposta", "users", ["eposta"], unique=True)

    op.create_table(
        "scans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kaynak", sa.String(40), nullable=False),
        sa.Column("baslangic", TZ, nullable=False),
        sa.Column("bitis", TZ, nullable=True),
        sa.Column("durum", sa.String(16), nullable=False),
        sa.Column("robots_uyumlu", sa.Boolean(), nullable=False),
        sa.Column("planlanan_sayfa", sa.Integer(), nullable=False),
        sa.Column("basarili_sayfa", sa.Integer(), nullable=False),
        sa.Column("kapsama", sa.Float(), nullable=False),
        sa.Column("kayit_sayisi", sa.Integer(), nullable=False),
        sa.Column("tekil_urun", sa.Integer(), nullable=False),
        sa.Column("terfi", sa.Boolean(), nullable=False),
        sa.Column("terfi_gerekceleri", sa.JSON(), nullable=True),
        sa.Column("kalite", sa.JSON(), nullable=True),
        sa.Column("parametreler", sa.JSON(), nullable=True),
        sa.Column("ham_dosya", sa.String(500), nullable=True),
        sa.Column("ham_sha256", sa.String(64), nullable=True),
        sa.Column("notlar", sa.Text(), nullable=True),
    )
    op.create_index("ix_scans_kaynak", "scans", ["kaynak"])
    op.create_index("ix_scans_terfi", "scans", ["terfi"])
    op.create_table(
        "scan_errors",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tarama_id", sa.Integer(), sa.ForeignKey("scans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("zaman", TZ, nullable=False),
        sa.Column("url", sa.String(1000), nullable=True),
        sa.Column("asama", sa.String(32), nullable=False),
        sa.Column("tur", sa.String(64), nullable=False),
        sa.Column("mesaj", sa.Text(), nullable=True),
    )
    op.create_index("ix_scan_errors_tarama_id", "scan_errors", ["tarama_id"])

    op.create_table(
        "products",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column("grup_id", sa.BigInteger(), nullable=True),
        sa.Column("ad", sa.String(600), nullable=True),
        sa.Column("marka", sa.String(200), nullable=True),
        sa.Column("marka_id", sa.BigInteger(), nullable=True),
        sa.Column("yaprak_kategori_id", sa.Integer(), nullable=True),
        sa.Column("yaprak_kategori", sa.String(200), nullable=True),
        sa.Column("bolge", sa.String(40), nullable=True),
        sa.Column("url", sa.String(1000), nullable=True),
        sa.Column("birim_miktar", sa.Float(), nullable=True),
        sa.Column("birim", sa.String(4), nullable=True),
        sa.Column("paket_adedi", sa.Integer(), nullable=True),
        sa.Column("icerikler", sa.JSON(), nullable=True),
        sa.Column("ilk_tarama_id", sa.Integer(), sa.ForeignKey("scans.id"), nullable=True),
        sa.Column("son_tarama_id", sa.Integer(), sa.ForeignKey("scans.id"), nullable=True),
    )
    op.create_index("ix_products_marka", "products", ["marka"])
    op.create_index("ix_products_yaprak_kategori", "products", ["yaprak_kategori"])
    op.create_index("ix_products_bolge", "products", ["bolge"])
    op.create_table(
        "product_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tarama_id", sa.Integer(), sa.ForeignKey("scans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("urun_id", sa.BigInteger(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("nav_kategori_id", sa.Integer(), nullable=True),
        sa.Column("liste_sirasi", sa.Integer(), nullable=True),
        sa.Column("siralama", sa.String(64), nullable=True),
        sa.Column("fiyat", sa.Float(), nullable=True),
        sa.Column("liste_fiyati", sa.Float(), nullable=True),
        sa.Column("indirim_orani", sa.Float(), nullable=True),
        sa.Column("puan", sa.Float(), nullable=True),
        sa.Column("puan_sayisi", sa.Integer(), nullable=True),
        sa.Column("favori_sayisi", sa.BigInteger(), nullable=True),
        sa.Column("siparis_rozeti_min", sa.Integer(), nullable=True),
        sa.Column("siparis_rozeti_metin", sa.String(32), nullable=True),
        sa.Column("reklam", sa.Boolean(), nullable=False),
        sa.Column("kampanyalar", sa.JSON(), nullable=True),
        sa.Column("ozellikler", sa.JSON(), nullable=True),
        sa.Column("resmi_satici", sa.Boolean(), nullable=True),
        sa.Column("kargo_bedava", sa.Boolean(), nullable=True),
        sa.Column("satici_id", sa.BigInteger(), nullable=True),
        sa.Column("birim_fiyat_100", sa.Float(), nullable=True),
        sa.UniqueConstraint("tarama_id", "urun_id", name="uq_snapshot_scan_product"),
    )
    op.create_index("ix_product_snapshots_tarama_id", "product_snapshots", ["tarama_id"])
    op.create_index("ix_snapshot_product", "product_snapshots", ["urun_id"])

    op.create_table(
        "watchlist_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organizasyon_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tur", sa.String(16), nullable=False),
        sa.Column("referans", sa.String(300), nullable=False),
        sa.Column("etiket", sa.String(300), nullable=True),
        sa.Column("olusturma", TZ, nullable=False),
        sa.UniqueConstraint("organizasyon_id", "tur", "referans", name="uq_watch"),
    )
    op.create_index("ix_watchlist_items_organizasyon_id", "watchlist_items", ["organizasyon_id"])
    op.create_table(
        "price_alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organizasyon_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("urun_id", sa.BigInteger(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("kural", sa.String(16), nullable=False),
        sa.Column("esik", sa.Float(), nullable=False),
        sa.Column("aktif", sa.Boolean(), nullable=False),
        sa.Column("olusturma", TZ, nullable=False),
    )
    op.create_index("ix_price_alerts_organizasyon_id", "price_alerts", ["organizasyon_id"])
    op.create_table(
        "alert_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("alarm_id", sa.Integer(), sa.ForeignKey("price_alerts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tarama_id", sa.Integer(), sa.ForeignKey("scans.id"), nullable=False),
        sa.Column("onceki_fiyat", sa.Float(), nullable=True),
        sa.Column("yeni_fiyat", sa.Float(), nullable=True),
        sa.Column("zaman", TZ, nullable=False),
        sa.Column("okundu", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("alarm_id", "tarama_id", name="uq_alert_scan"),
    )
    op.create_index("ix_alert_events_alarm_id", "alert_events", ["alarm_id"])
    op.create_table(
        "seller_connections",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organizasyon_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("satici_id", sa.String(32), nullable=False),
        sa.Column("api_anahtari_sifreli", sa.Text(), nullable=False),
        sa.Column("api_sirri_sifreli", sa.Text(), nullable=False),
        sa.Column("son_senkron", TZ, nullable=True),
        sa.Column("olusturma", TZ, nullable=False),
    )
    op.create_table(
        "seller_order_lines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organizasyon_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tarama_id", sa.Integer(), sa.ForeignKey("scans.id"), nullable=True),
        sa.Column("siparis_no", sa.String(64), nullable=False),
        sa.Column("paket_id", sa.String(64), nullable=True),
        sa.Column("siparis_tarihi", TZ, nullable=True),
        sa.Column("durum", sa.String(32), nullable=True),
        sa.Column("urun_icerik_id", sa.BigInteger(), nullable=True),
        sa.Column("barkod", sa.String(64), nullable=True),
        sa.Column("urun_adi", sa.String(600), nullable=True),
        sa.Column("adet", sa.Integer(), nullable=True),
        sa.Column("birim_fiyat", sa.Float(), nullable=True),
        sa.Column("satir_tutari", sa.Float(), nullable=True),
        sa.UniqueConstraint("organizasyon_id", "paket_id", "barkod", name="uq_seller_line"),
    )
    op.create_index("ix_seller_order_lines_organizasyon_id", "seller_order_lines", ["organizasyon_id"])
    op.create_index("ix_seller_order_lines_siparis_no", "seller_order_lines", ["siparis_no"])
    op.create_table(
        "demo_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ad_soyad", sa.String(200), nullable=False),
        sa.Column("sirket", sa.String(200), nullable=True),
        sa.Column("eposta", sa.String(254), nullable=False),
        sa.Column("mesaj", sa.Text(), nullable=True),
        sa.Column("olusturma", TZ, nullable=False),
    )


def downgrade() -> None:
    for t in ["demo_requests", "seller_order_lines", "seller_connections", "alert_events", "price_alerts", "watchlist_items",
              "product_snapshots", "products", "scan_errors", "scans", "users", "organizations"]:
        op.drop_table(t)
