\set ON_ERROR_STOP on
-- psql -v app_role=... -f scripts/security_app_grants.sql
-- Connect as migration owner. The deployment provisions a separate, unprivileged login first.
SELECT current_user <> :'app_role' AND EXISTS (
    SELECT 1 FROM pg_roles AS role WHERE rolname = :'app_role' AND rolcanlogin
      AND NOT (rolsuper OR rolbypassrls OR rolcreatedb OR rolcreaterole OR rolreplication)
      AND NOT EXISTS (SELECT 1 FROM pg_auth_members WHERE member = role.oid)
      AND NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = current_database() AND datdba = role.oid)
      AND NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'public' AND nspowner = role.oid)
      AND NOT EXISTS (
          SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
          WHERE n.nspname = 'public' AND c.relowner = role.oid
      )
) AS valid_role \gset
\if :valid_role
\else
  \echo Restricted application login required
  \quit 3
\endif
BEGIN;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO :"app_role";
GRANT SELECT ON alembic_version TO :"app_role";
GRANT SELECT, INSERT, UPDATE ON organizations, users, demo_requests, payment_requests TO :"app_role";
GRANT SELECT, INSERT, UPDATE, DELETE ON auth_sessions, auth_totp, auth_recovery_codes,
    scans, scan_errors, products, product_snapshots, watchlist_items, price_alerts, alert_events,
    seller_connections, seller_order_lines, seller_product_snapshots, privacy_requests, llm_usage TO :"app_role";
REVOKE ALL ON security_events FROM PUBLIC, :"app_role";
GRANT SELECT, INSERT ON security_events TO :"app_role";
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO :"app_role";
SELECT to_regclass('public.team_invites') IS NOT NULL AS has_invites \gset
\if :has_invites
  GRANT SELECT, INSERT, UPDATE ON team_invites TO :"app_role";
\endif
SELECT to_regclass('public.support_tickets') IS NOT NULL AS has_support \gset
\if :has_support
  GRANT SELECT, INSERT, UPDATE ON support_tickets TO :"app_role";
  GRANT USAGE ON SEQUENCE support_tickets_id_seq TO :"app_role";
\endif
SELECT to_regclass('public.seller_costs') IS NOT NULL AS has_costs \gset
\if :has_costs
  GRANT SELECT, INSERT, UPDATE, DELETE ON seller_costs TO :"app_role";
  GRANT USAGE ON SEQUENCE seller_costs_id_seq TO :"app_role";
\endif
SELECT to_regclass('public.seller_ad_spend') IS NOT NULL AS has_spend \gset
\if :has_spend
  GRANT SELECT, INSERT, UPDATE, DELETE ON seller_ad_spend, market_api_matches TO :"app_role";
  GRANT USAGE ON SEQUENCE seller_ad_spend_id_seq, market_api_matches_id_seq TO :"app_role";
\endif
SELECT to_regclass('public.seller_actions') IS NOT NULL AS has_actions \gset
\if :has_actions
  GRANT SELECT, INSERT ON seller_action_events TO :"app_role";
  GRANT SELECT, INSERT, UPDATE ON seller_actions TO :"app_role";
  GRANT USAGE ON SEQUENCE seller_actions_id_seq, seller_action_events_id_seq TO :"app_role";
\endif
SELECT to_regclass('public.weekly_reports') IS NOT NULL AS has_weekly_reports \gset
\if :has_weekly_reports
  GRANT SELECT, INSERT, UPDATE ON weekly_report_settings TO :"app_role";
  GRANT SELECT ON weekly_reports TO :"app_role";
\endif
COMMIT;
