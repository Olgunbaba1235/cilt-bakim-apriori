"""Tenant-scoped seller action lifecycle (decision state + append-only event log)."""
from alembic import op
import sqlalchemy as sa

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def _rls(tablo, politika):
    if op.get_context().dialect.name == "postgresql":
        op.execute(f"ALTER TABLE {tablo} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tablo} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {politika} ON {tablo} USING "
                   "(organizasyon_id = nullif(current_setting('dermaai.tenant', true), '')::integer)")


def upgrade():
    org = lambda: sa.Column("organizasyon_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    op.create_table("seller_actions", sa.Column("id", sa.Integer(), primary_key=True), org(),
                    sa.Column("anahtar", sa.String(120), nullable=False), sa.Column("tur", sa.String(24), nullable=False),
                    sa.Column("barkod", sa.String(64), nullable=False), sa.Column("baslik", sa.String(200), nullable=False),
                    sa.Column("durum", sa.String(14), nullable=False), sa.Column("oncelik", sa.String(8)),
                    sa.Column("not_metni", sa.Text()), sa.Column("ertele_bitis", sa.Date()), sa.Column("uygulama_tarihi", sa.Date()),
                    sa.Column("tahmini_etki_tl", sa.Float()), sa.Column("etki_turu", sa.String(16)), sa.Column("sonuc", sa.JSON()),
                    sa.Column("versiyon", sa.Integer(), nullable=False), sa.Column("olusturma", sa.DateTime(timezone=True), nullable=False),
                    sa.Column("guncelleme", sa.DateTime(timezone=True), nullable=False),
                    sa.UniqueConstraint("organizasyon_id", "anahtar", name="uq_seller_action"))
    op.create_index("ix_seller_actions_organizasyon_id", "seller_actions", ["organizasyon_id"])
    _rls("seller_actions", "seller_actions_scope")
    op.create_table("seller_action_events", sa.Column("id", sa.Integer(), primary_key=True), org(),
                    sa.Column("kayit_id", sa.Integer(), sa.ForeignKey("seller_actions.id", ondelete="CASCADE"), nullable=False),
                    sa.Column("kullanici_id", sa.Integer()), sa.Column("olay", sa.String(16), nullable=False),
                    sa.Column("ayrinti", sa.JSON()), sa.Column("zaman", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_seller_action_events_organizasyon_id", "seller_action_events", ["organizasyon_id"])
    op.create_index("ix_seller_action_events_kayit_id", "seller_action_events", ["kayit_id"])
    _rls("seller_action_events", "seller_action_events_scope")


def downgrade():
    op.drop_table("seller_action_events")
    op.drop_table("seller_actions")
