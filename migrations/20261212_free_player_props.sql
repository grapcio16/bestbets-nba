-- Apply to the isolated Preview quota database with its migration credentials.
-- Give the Preview application role SELECT, INSERT and UPDATE on this table.
CREATE TABLE IF NOT EXISTS public.hoopzaro_free_props_quota (
    account_key text PRIMARY KEY CHECK (account_key ~ '^[0-9a-f]{64}$'),
    quota_day date NOT NULL
);
REVOKE ALL ON public.hoopzaro_free_props_quota FROM PUBLIC;
