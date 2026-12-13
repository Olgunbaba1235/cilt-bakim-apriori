"""Tenant RLS and recovery codes."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

DIRECT = ("watchlist_items", "price_alerts", "seller_connections", "seller_order_lines",
          "seller_product_snapshots", "privacy_requests", "llm_usage", "security_events")
TENANT = "nullif(current_setting('dermaai.tenant', true), '')::integer"
POLICIES = {table: f"organizasyon_id = {TENANT}" for table in DIRECT}
POLICIES["alert_events"] = f"EXISTS (SELECT 1 FROM price_alerts WHERE id = alarm_id AND organizasyon_id = {TENANT})"
POLICIES["scans"] = f"kaynak <> 'trendyol_seller_api' OR parametreler->>'organizasyon_id' = ({TENANT})::text"
POLICIES["scan_errors"] = "EXISTS (SELECT 1 FROM scans WHERE id = tarama_id)"


def upgrade():
    op.create_table("auth_recovery_codes",
                    sa.Column("kullanici_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
                    sa.Column("ozet", sa.String(64), primary_key=True))
    if op.get_context().dialect.name != "postgresql":
        return
    for table, filter_sql in POLICIES.items():
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        if table == "security_events":
            op.execute(f"CREATE POLICY tenant_audit_read ON {table} FOR SELECT USING ({filter_sql})")
            op.execute(f"CREATE POLICY tenant_audit_insert ON {table} FOR INSERT WITH CHECK ({filter_sql})")
        else:
            op.execute(f"CREATE POLICY tenant_scope ON {table} USING ({filter_sql}) WITH CHECK ({filter_sql})")


def downgrade():
    if op.get_context().dialect.name == "postgresql":
        for table in POLICIES:
            for policy in ("tenant_audit_read", "tenant_audit_insert") if table == "security_events" else ("tenant_scope",):
                op.execute(f"DROP POLICY {policy} ON {table}")
            op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.drop_table("auth_recovery_codes")
