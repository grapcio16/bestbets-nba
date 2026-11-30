-- Provision the dedicated hz_account_deletion_api role outside source control.
CREATE TABLE IF NOT EXISTS public.hz_account_deletion_requests (
    request_id uuid PRIMARY KEY,
    account_id text NOT NULL UNIQUE,
    idempotency_key uuid NOT NULL,
    requested_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

REVOKE ALL ON TABLE public.hz_account_deletion_requests FROM PUBLIC;
GRANT SELECT ON TABLE public.hz_account_deletion_requests TO hz_account_deletion_api;
GRANT INSERT (request_id, account_id, idempotency_key)
    ON TABLE public.hz_account_deletion_requests TO hz_account_deletion_api;
