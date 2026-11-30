-- Provision the dedicated hz_mobile_session_api role outside source control.
CREATE TABLE IF NOT EXISTS public.hz_mobile_session_revocations (
    token_id uuid PRIMARY KEY,
    expires_at timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS hz_mobile_session_revocations_expiry
    ON public.hz_mobile_session_revocations (expires_at);

REVOKE ALL ON TABLE public.hz_mobile_session_revocations FROM PUBLIC;
GRANT SELECT, INSERT ON TABLE public.hz_mobile_session_revocations TO hz_mobile_session_api;
