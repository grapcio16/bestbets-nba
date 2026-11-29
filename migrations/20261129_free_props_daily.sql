-- Apply to a staging database before enabling the daily quota.
-- Provision the dedicated hz_props_quota_app role outside source control.
CREATE TABLE IF NOT EXISTS public.hz_props_free_daily (
    account_id text PRIMARY KEY CHECK (account_id ~ '^[0-9a-f]{64}$'),
    quota_day date NOT NULL,
    token uuid NOT NULL,
    expires_at timestamptz NOT NULL,
    completed boolean NOT NULL DEFAULT false
);

REVOKE ALL ON TABLE public.hz_props_free_daily FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.hz_props_free_daily TO hz_props_quota_app;
