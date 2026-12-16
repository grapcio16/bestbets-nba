-- Disposable TEST database only, after V4. No automatic application.
BEGIN;
DO $guard$
BEGIN
 IF current_database() <> 'hoopzaro_billing_v2_test' THEN
   RAISE EXCEPTION 'Wrong isolated test database';
 END IF;
END $guard$;
CREATE TABLE public.hz_billing_v2_test_refresh (
 account_id text PRIMARY KEY REFERENCES public.hz_billing_v2_test_attempt(account_id),
 next_epoch bigint NOT NULL CHECK (next_epoch>0),
 failures integer NOT NULL CHECK (failures BETWEEN 0 AND 8),
 lease_token uuid,
 lease_until bigint,
 last_epoch bigint,
 last_outcome text CHECK (last_outcome IN ('checked','waiting','error')),
 CHECK ((lease_token IS NULL)=(lease_until IS NULL)),
 CHECK ((last_epoch IS NULL)=(last_outcome IS NULL))
);
CREATE INDEX hz_v2_test_refresh_due ON public.hz_billing_v2_test_refresh(next_epoch,lease_until);
REVOKE ALL ON public.hz_billing_v2_test_refresh FROM PUBLIC,hz_billing_v2_test_app;
GRANT SELECT,INSERT(account_id,next_epoch,failures) ON public.hz_billing_v2_test_refresh TO hz_billing_v2_test_app;
GRANT UPDATE(next_epoch,failures,lease_token,lease_until,last_epoch,last_outcome) ON public.hz_billing_v2_test_refresh TO hz_billing_v2_test_app;
COMMIT;
