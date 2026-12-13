"""PostgreSQL permissions for the production API and scheduled worker."""
from sqlalchemy import text

from .session import motor
from ..config import ayarlar


# Only application-owned tables. Schema changes require an explicit access decision.
ACCESS = {
    "dermaai_api": {
        "SELECT": "alembic_version organizations users team_invites support_tickets weekly_report_settings weekly_reports auth_sessions auth_totp auth_recovery_codes security_events privacy_requests scans scan_errors products product_snapshots watchlist_items price_alerts alert_events seller_connections seller_order_lines seller_product_snapshots seller_costs demo_requests payment_requests llm_usage market_api_targets market_api_observations market_api_credit_ledger seller_ad_spend market_api_matches seller_actions seller_action_events market_products market_offers market_offer_prices market_source_state market_scrape_categories market_scrape_runs market_import_batches",
        "INSERT": "organizations users team_invites support_tickets weekly_report_settings auth_sessions auth_totp auth_recovery_codes security_events privacy_requests scans scan_errors products product_snapshots watchlist_items price_alerts alert_events seller_connections seller_order_lines seller_product_snapshots seller_costs demo_requests payment_requests llm_usage seller_ad_spend market_api_matches seller_actions seller_action_events",
        "UPDATE": "organizations users team_invites support_tickets weekly_report_settings auth_sessions auth_totp privacy_requests scans products price_alerts alert_events seller_connections seller_order_lines seller_costs payment_requests llm_usage seller_ad_spend market_api_matches seller_actions",
        "DELETE": "auth_recovery_codes watchlist_items seller_connections seller_costs seller_ad_spend market_api_matches",
    },
    "dermaai_worker": {
        "SELECT": "alembic_version organizations weekly_report_settings weekly_reports scans scan_errors products product_snapshots price_alerts alert_events seller_connections seller_order_lines seller_product_snapshots market_api_targets market_api_observations market_api_credit_ledger market_products market_offers market_offer_prices market_source_state market_scrape_categories market_scrape_runs market_import_batches",
        "INSERT": "weekly_reports scans scan_errors products product_snapshots alert_events seller_order_lines seller_product_snapshots market_api_targets market_api_observations market_api_credit_ledger market_products market_offers market_offer_prices market_source_state market_scrape_categories market_scrape_runs market_import_batches",
        "UPDATE": "scans products seller_order_lines market_api_targets market_api_credit_ledger market_products market_offers market_source_state market_scrape_categories",
    },
}


def check_role(conn, role):
    safe = conn.scalar(text("""
        SELECT rolcanlogin AND NOT (rolsuper OR rolbypassrls OR rolcreatedb OR rolcreaterole OR rolreplication)
          AND NOT has_database_privilege(oid,current_database(),'CREATE')
          AND NOT EXISTS (SELECT FROM pg_namespace n WHERE n.nspname !~ '^pg_(toast_)?temp_'
                           AND has_schema_privilege(r.oid,n.oid,'CREATE'))
          AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid)
          AND NOT EXISTS (SELECT FROM pg_class WHERE relnamespace='public'::regnamespace AND relowner=r.oid)
        FROM pg_roles r WHERE rolname=:role
    """), {"role": role})
    if not safe:
        raise RuntimeError(f"Kısıtlı PostgreSQL rolü gerekli: {role}")


def check_access(conn, role):
    check_role(conn, role)
    rows = conn.execute(text("""
        SELECT c.relname, privilege FROM pg_class c
        CROSS JOIN unnest(ARRAY['SELECT','INSERT','UPDATE','DELETE','REFERENCES','TRIGGER','TRUNCATE']) privilege
        WHERE c.relnamespace='public'::regnamespace AND c.relkind IN ('r','p','v','m','f')
          AND has_table_privilege(:role,c.oid,privilege)
    """), {"role": role})
    expected = {(table, priv) for priv, tables in ACCESS[role].items() for table in tables.split()}
    if set(rows) != expected:
        raise RuntimeError(f"PostgreSQL tablo izinleri tanımlı profille uyuşmuyor: {role}")
    columns = conn.execute(text("""
        SELECT c.relname, a.attname, acl.privilege_type, acl.is_grantable
        FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
        CROSS JOIN LATERAL aclexplode(a.attacl) acl
        WHERE c.relnamespace='public'::regnamespace AND NOT a.attisdropped
          AND acl.grantee IN (0,(SELECT oid FROM pg_roles WHERE rolname=:role))
    """), {"role": role})
    allowed = {("seller_connections", "son_senkron", "UPDATE", False)} if role == "dermaai_worker" else set()
    if set(columns) != allowed:
        raise RuntimeError(f"PostgreSQL sütun izinleri tanımlı profille uyuşmuyor: {role}")
    extra = conn.scalar(text("""
        SELECT EXISTS (
          SELECT FROM pg_class c CROSS JOIN LATERAL aclexplode(c.relacl) acl
          WHERE c.relnamespace='public'::regnamespace
          AND acl.grantee IN (0,(SELECT oid FROM pg_roles WHERE rolname=:role))
          AND (acl.is_grantable OR (c.relkind='S' AND (acl.privilege_type <> 'USAGE' OR NOT EXISTS (
              SELECT FROM pg_depend d JOIN pg_class t ON t.oid=d.refobjid
              WHERE d.classid='pg_class'::regclass AND d.refclassid='pg_class'::regclass
                AND d.objid=c.oid AND d.deptype IN ('a','i') AND t.relname=ANY(:insert_tables)
          ))))
        )
    """), {"role": role, "insert_tables": ACCESS[role]["INSERT"].split()})
    if extra:
        raise RuntimeError(f"PostgreSQL yetki devri veya sıra izni fazla: {role}")


def require_runtime(role):
    if ayarlar().ortam != "production":
        return
    engine = motor()
    if engine.dialect.name != "postgresql" or engine.url.username != role:
        raise RuntimeError(f"Üretim bağlantısında {role} rolü gerekli.")
    with engine.connect() as conn:
        if not conn.scalar(text("SELECT current_user=:role AND session_user=:role"), {"role": role}):
            raise RuntimeError("PostgreSQL oturum kimliği geçersiz.")
        check_access(conn, role)


def provision(conn):
    conn.exec_driver_sql("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    for role, profile in ACCESS.items():
        check_role(conn, role)
        conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {role}")
        for privilege, tables in profile.items():
            names = ", ".join("public." + table for table in tables.split())
            conn.exec_driver_sql(f"GRANT {privilege} ON {names} TO {role}")
        for table in profile["INSERT"].split():
            seq = conn.scalar(text("""
                SELECT pg_get_serial_sequence(:table,'id') WHERE EXISTS (
                    SELECT FROM pg_attribute WHERE attrelid=to_regclass(:table) AND attname='id'
                )
            """), {"table": "public." + table})
            if seq:
                conn.exec_driver_sql(f"GRANT USAGE ON SEQUENCE {seq} TO {role}")
        if role == "dermaai_worker":
            conn.exec_driver_sql("GRANT UPDATE (son_senkron) ON public.seller_connections TO dermaai_worker")
        check_access(conn, role)


if __name__ == "__main__":
    with motor().begin() as connection:
        provision(connection)
