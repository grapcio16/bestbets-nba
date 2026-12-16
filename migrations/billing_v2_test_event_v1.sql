-- Candidate only. Apply after V1/V2 migrations, only to disposable TEST DB.
BEGIN;
DO $guard$
BEGIN
 IF current_database() <> 'hoopzaro_billing_v2_test' THEN
   RAISE EXCEPTION 'Wrong isolated test database';
 END IF;
END $guard$;
CREATE TABLE public.hz_billing_v2_test_event (
 event_id text PRIMARY KEY CHECK (event_id ~ '^evt_[A-Za-z0-9_]{1,200}$'),
 event_type text NOT NULL CHECK (event_type IN (
 'checkout.session.completed','checkout.session.async_payment_succeeded','checkout.session.async_payment_failed','checkout.session.expired',
 'invoice.paid','invoice.payment_failed','invoice.marked_uncollectible','customer.subscription.created','customer.subscription.updated',
 'customer.subscription.deleted','customer.subscription.paused','customer.subscription.resumed','charge.refunded','charge.dispute.created','charge.dispute.closed')),
 object_id text NOT NULL CHECK (object_id ~ '^(cs_test_|in_|sub_|ch_|dp_)[A-Za-z0-9_]{1,200}$'),
 received_epoch bigint NOT NULL CHECK (received_epoch>0),
 next_epoch bigint NOT NULL CHECK (next_epoch>0),
 state text NOT NULL CHECK (state IN ('queued','leased','done','dead')),
 attempts integer NOT NULL CHECK (attempts BETWEEN 0 AND 8),
 lease_token uuid,
 lease_until bigint,
 last_error text CHECK (last_error IN ('verification_retry','attempt_limit')),
 CHECK ((state='leased' AND lease_token IS NOT NULL AND lease_until IS NOT NULL AND attempts>0)
     OR (state<>'leased' AND lease_token IS NULL AND lease_until IS NULL)),
 CHECK (state<>'dead' OR attempts=8)
);
CREATE INDEX hz_v2_test_event_ready ON public.hz_billing_v2_test_event(state,next_epoch,lease_until);
REVOKE ALL ON public.hz_billing_v2_test_event FROM PUBLIC,hz_billing_v2_test_app;
GRANT SELECT ON public.hz_billing_v2_test_event TO hz_billing_v2_test_app;
GRANT INSERT(event_id,event_type,object_id,received_epoch,next_epoch,state,attempts) ON public.hz_billing_v2_test_event TO hz_billing_v2_test_app;
GRANT UPDATE(state,attempts,next_epoch,lease_token,lease_until,last_error) ON public.hz_billing_v2_test_event TO hz_billing_v2_test_app;
COMMIT;
