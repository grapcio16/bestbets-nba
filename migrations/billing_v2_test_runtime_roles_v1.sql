-- Candidate, disposable TEST DB ONLY. Owner manually pre-creates three distinct
-- LOGIN roles without memberships, ownership, or elevated attributes. No passwords here.
BEGIN;
DO $guard$
BEGIN
 IF current_database() <> 'hoopzaro_billing_v2_test' THEN
   RAISE EXCEPTION 'Wrong isolated test database';
 END IF;
END $guard$;
REVOKE ALL ON public.hz_billing_v2_test_attempt, public.hz_billing_v2_test_entitlement,
 public.hz_billing_v2_test_event, public.hz_billing_v2_test_refresh
 FROM hz_billing_v2_test_checkout,hz_billing_v2_test_worker,hz_billing_v2_test_intake;
GRANT SELECT ON public.hz_billing_v2_test_attempt TO hz_billing_v2_test_checkout,hz_billing_v2_test_worker;
GRANT INSERT(account_id,attempt_id,plan_code,price_id,product_id,created_epoch) ON public.hz_billing_v2_test_attempt TO hz_billing_v2_test_checkout;
GRANT UPDATE(checkout_id,stripe_account_id) ON public.hz_billing_v2_test_attempt TO hz_billing_v2_test_checkout;
GRANT UPDATE(customer_id,subscription_id) ON public.hz_billing_v2_test_attempt TO hz_billing_v2_test_worker;
GRANT SELECT ON public.hz_billing_v2_test_entitlement TO hz_billing_v2_test_worker;
GRANT INSERT(account_id,attempt_id,generation,started_epoch,state,reason) ON public.hz_billing_v2_test_entitlement TO hz_billing_v2_test_worker;
GRANT UPDATE(generation,started_epoch,state,reason,finished_epoch,invoice_id,paid_through,expires_at) ON public.hz_billing_v2_test_entitlement TO hz_billing_v2_test_worker;
GRANT SELECT ON public.hz_billing_v2_test_event TO hz_billing_v2_test_worker;
GRANT UPDATE(state,attempts,next_epoch,lease_token,lease_until,last_error) ON public.hz_billing_v2_test_event TO hz_billing_v2_test_worker;
GRANT SELECT(event_id,event_type,object_id),INSERT(event_id,event_type,object_id,received_epoch,next_epoch,state,attempts)
 ON public.hz_billing_v2_test_event TO hz_billing_v2_test_intake;
GRANT SELECT,INSERT(account_id,next_epoch,failures) ON public.hz_billing_v2_test_refresh TO hz_billing_v2_test_worker;
GRANT UPDATE(next_epoch,failures,lease_token,lease_until,last_epoch,last_outcome) ON public.hz_billing_v2_test_refresh TO hz_billing_v2_test_worker;
COMMIT;
