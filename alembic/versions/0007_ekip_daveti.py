"""Tenant-scoped team invitations."""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("team_invites", sa.Column("id", sa.String(32), primary_key=True),
                    sa.Column("organizasyon_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
                    sa.Column("eposta", sa.String(254), nullable=False), sa.Column("rol", sa.String(16), nullable=False),
                    sa.Column("bitis", sa.DateTime(timezone=True), nullable=False),
                    sa.Column("kullanildi", sa.DateTime(timezone=True)))
    op.create_index("ix_team_invites_organizasyon_id", "team_invites", ["organizasyon_id"])
    if op.get_context().dialect.name == "postgresql":
        op.execute("ALTER TABLE team_invites ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE team_invites FORCE ROW LEVEL SECURITY")
        op.execute("CREATE POLICY team_scope ON team_invites USING "
                   "(organizasyon_id = nullif(current_setting('dermaai.tenant', true), '')::integer)")


def downgrade():
    op.drop_table("team_invites")
