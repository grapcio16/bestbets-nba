-- Provision hz_account_deletion_operator outside source control.
ALTER TABLE public.hz_account_deletion_requests
    ADD COLUMN IF NOT EXISTS mobile_disabled_at timestamptz;

REVOKE INSERT ON TABLE public.hz_account_deletion_requests FROM hz_account_deletion_api;
GRANT INSERT (request_id, account_id, idempotency_key)
    ON TABLE public.hz_account_deletion_requests TO hz_account_deletion_api;

CREATE OR REPLACE FUNCTION public.hz_disable_mobile_account_for_deletion(p_request_id uuid)
RETURNS timestamptz
LANGUAGE sql
SECURITY DEFINER
SET search_path = pg_catalog
AS $$
    UPDATE public.hz_account_deletion_requests
    SET mobile_disabled_at = COALESCE(mobile_disabled_at, statement_timestamp())
    WHERE request_id = p_request_id
    RETURNING mobile_disabled_at;
$$;

REVOKE ALL ON FUNCTION public.hz_disable_mobile_account_for_deletion(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.hz_disable_mobile_account_for_deletion(uuid)
    TO hz_account_deletion_operator;
