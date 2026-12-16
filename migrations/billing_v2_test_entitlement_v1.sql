-- Candidate only. Apply AFTER billing_v2_test_attempt_v1.sql, ONLY to disposable test DB.
BEGIN;
DO $guard$
BEGIN
 IF current_database() <> 'hoopzaro_billing_v2_test' THEN
   RAISE EXCEPTION 'Wrong isolated test database';
 END IF;
END $guard$;
-- Existing attempt ID is immutable. Pair constraint prevents cross-account joins.
ALTER TABLE public.hz_billing_v2_test_attempt ADD CONSTRAINT hz_v2_test_attempt_pair UNIQUE(account_id,attempt_id);
CREATE TABLE public.hz_billing_v2_test_entitlement (
 account_id text PRIMARY KEY,
 attempt_id uuid NOT NULL,
 generation bigint NOT NULL CHECK (generation > 0),
 started_epoch bigint NOT NULL CHECK (started_epoch > 0),
 state text NOT NULL CHECK (state IN ('pending','allowed','denied')),
 reason text NOT NULL CHECK (reason ~ '^[a-z_]{1,80}$'),
 finished_epoch bigint,
 invoice_id text CHECK (invoice_id ~ '^in_[A-Za-z0-9_]{1,200}$'),
 paid_through bigint,
 expires_at bigint,
 FOREIGN KEY(account_id,attempt_id) REFERENCES public.hz_billing_v2_test_attempt(account_id,attempt_id),
 CHECK ((state='pending' AND finished_epoch IS NULL) OR
        (state IN ('allowed','denied') AND finished_epoch IS NOT NULL AND finished_epoch>=started_epoch)),
 CHECK ((state='allowed' AND reason='verified_test_payment' AND invoice_id IS NOT NULL
         AND paid_through IS NOT NULL AND expires_at IS NOT NULL
         AND finished_epoch-started_epoch<=45 AND expires_at>finished_epoch
         AND expires_at<=paid_through AND expires_at<=started_epoch+300)
        OR (state IN ('pending','denied') AND invoice_id IS NULL AND paid_through IS NULL AND expires_at IS NULL))
);
REVOKE ALL ON public.hz_billing_v2_test_entitlement FROM PUBLIC,hz_billing_v2_test_app;
GRANT SELECT ON public.hz_billing_v2_test_entitlement TO hz_billing_v2_test_app;
GRANT INSERT(account_id,attempt_id,generation,started_epoch,state,reason) ON public.hz_billing_v2_test_entitlement TO hz_billing_v2_test_app;
GRANT UPDATE(generation,started_epoch,state,reason,finished_epoch,invoice_id,paid_through,expires_at) ON public.hz_billing_v2_test_entitlement TO hz_billing_v2_test_app;
COMMIT;
