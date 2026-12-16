-- Disposable TEST DB ONLY; manually pre-create a restricted LOGIN reader.
BEGIN;
DO $guard$
BEGIN
 IF current_database() <> 'hoopzaro_billing_v2_test' THEN
   RAISE EXCEPTION 'Wrong isolated test database';
 END IF;
END $guard$;
REVOKE ALL ON public.hz_billing_v2_test_attempt, public.hz_billing_v2_test_entitlement,
 public.hz_billing_v2_test_event, public.hz_billing_v2_test_refresh FROM hz_billing_v2_test_reader;
GRANT SELECT(account_id,attempt_id,subscription_id,stripe_account_id)
 ON public.hz_billing_v2_test_attempt TO hz_billing_v2_test_reader;
GRANT SELECT(account_id,attempt_id,state,reason,started_epoch,finished_epoch,paid_through,expires_at)
 ON public.hz_billing_v2_test_entitlement TO hz_billing_v2_test_reader;
COMMIT;
