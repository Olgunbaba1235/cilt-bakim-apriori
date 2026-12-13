"""Opt-in weekly in-app reporting."""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("weekly_report_settings", "weekly_reports"):
        columns = [sa.Column("etkin", sa.Boolean(), nullable=False)] if table.endswith("settings") else [
            sa.Column("hafta", sa.Date(), primary_key=True), sa.Column("govde", sa.LargeBinary(), nullable=False)]
        op.create_table(table, sa.Column("organizasyon_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True), *columns)
        if op.get_context().dialect.name == "postgresql":
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"CREATE POLICY weekly_scope ON {table} USING "
                       "(organizasyon_id = nullif(current_setting('dermaai.tenant', true), '')::integer)")


def downgrade():
    op.drop_table("weekly_reports")
    op.drop_table("weekly_report_settings")
