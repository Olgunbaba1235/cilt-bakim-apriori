"""Sunucu oturumları, TOTP ve güvenlik kayıtları."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

TZ = sa.DateTime(timezone=True)


def upgrade():
    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("kullanici_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("olusturma", TZ, nullable=False),
        sa.Column("bitis", TZ, nullable=False),
        sa.Column("iptal", TZ),
        sa.Column("nesil", sa.Integer(), nullable=False),
    )
    op.create_index("ix_auth_sessions_kullanici_id", "auth_sessions", ["kullanici_id"])
    op.create_table(
        "auth_totp",
        sa.Column("kullanici_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("sifreli_anahtar", sa.Text(), nullable=False),
        sa.Column("bekleme_bitis", TZ, nullable=False),
        sa.Column("etkin", sa.Boolean(), nullable=False),
        sa.Column("son_adim", sa.BigInteger()),
    )
    op.create_table(
        "security_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organizasyon_id", sa.Integer(), nullable=False),
        sa.Column("kullanici_id", sa.Integer(), nullable=False),
        sa.Column("zaman", TZ, nullable=False),
        sa.Column("olay", sa.String(45), nullable=False),
        sa.Column("istek", sa.String(64)),
    )
    op.create_index("ix_security_events_organizasyon_id", "security_events", ["organizasyon_id"])
    op.create_table(
        "privacy_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organizasyon_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kullanici_id", sa.Integer(), nullable=False),
        sa.Column("zaman", TZ, nullable=False),
        sa.Column("durum", sa.String(20), nullable=False),
    )
    op.create_index("ix_privacy_requests_organizasyon_id", "privacy_requests", ["organizasyon_id"])


def downgrade():
    for table in ("privacy_requests", "security_events", "auth_totp", "auth_sessions"):
        op.drop_table(table)
