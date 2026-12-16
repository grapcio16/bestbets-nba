-- Disposable TEST DB only, after V1.1–V3. No legacy sandbox or production.
BEGIN;
DO $guard$
BEGIN
 IF current_database() <> 'hoopzaro_billing_v2_test' THEN
   RAISE EXCEPTION 'Wrong isolated test database';
 END IF;
END $guard$;
ALTER TABLE public.hz_billing_v2_test_attempt ADD COLUMN stripe_account_id text
 CHECK (stripe_account_id ~ '^acct_[A-Za-z0-9_]{1,200}$');
CREATE FUNCTION public.hz_billing_v2_test_account_immutable() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog AS $fn$
BEGIN
 IF (OLD.stripe_account_id IS NOT NULL AND NEW.stripe_account_id IS DISTINCT FROM OLD.stripe_account_id)
 OR (OLD.stripe_account_id IS NULL AND OLD.checkout_id IS NOT NULL AND NEW.stripe_account_id IS NOT NULL) THEN
   RAISE EXCEPTION 'Immutable Stripe account';
 END IF;
 RETURN NEW;
END $fn$;
CREATE TRIGGER hz_billing_v2_test_account_immutable BEFORE UPDATE ON public.hz_billing_v2_test_attempt
 FOR EACH ROW EXECUTE FUNCTION public.hz_billing_v2_test_account_immutable();
GRANT UPDATE(stripe_account_id) ON public.hz_billing_v2_test_attempt TO hz_billing_v2_test_app;
COMMIT;
