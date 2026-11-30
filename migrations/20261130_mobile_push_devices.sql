-- Provision the dedicated hz_mobile_devices_api role outside source control.
CREATE TABLE IF NOT EXISTS public.hz_mobile_push_devices (
    installation_id uuid PRIMARY KEY,
    account_id text NOT NULL,
    platform text NOT NULL CHECK (platform IN ('ios', 'android')),
    push_token text NOT NULL CHECK (length(push_token) BETWEEN 1 AND 4096),
    token_digest bytea NOT NULL CHECK (octet_length(token_digest) = 32),
    topics text[] NOT NULL CHECK (cardinality(topics) BETWEEN 1 AND 4),
    UNIQUE (platform, token_digest)
);

CREATE INDEX IF NOT EXISTS hz_mobile_push_devices_account
    ON public.hz_mobile_push_devices (account_id);

REVOKE ALL ON TABLE public.hz_mobile_push_devices FROM PUBLIC;
GRANT SELECT, INSERT, DELETE ON TABLE public.hz_mobile_push_devices TO hz_mobile_devices_api;
GRANT UPDATE (platform, push_token, token_digest, topics)
    ON TABLE public.hz_mobile_push_devices TO hz_mobile_devices_api;
