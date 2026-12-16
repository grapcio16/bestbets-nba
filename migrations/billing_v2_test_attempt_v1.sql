-- Candidate only. Run as owner ONLY in a new disposable PostgreSQL test DB.
-- Pre-create hz_billing_v2_test_app as restricted LOGIN, no inherited grants.
BEGIN;
DO $guard$
BEGIN
 IF current_database() <> 'hoopzaro_billing_v2_test' THEN
   RAISE EXCEPTION 'Wrong isolated test database';
 END IF;
END $guard$;
CREATE TABLE public.hz_billing_v2_test_attempt (
 account_id text PRIMARY KEY CHECK (account_id ~ '^[0-9a-f]{64}$'),
 attempt_id uuid UNIQUE NOT NULL,
 plan_code text NOT NULL CHECK (plan_code IN ('weekly','monthly')),
 price_id text NOT NULL CHECK (price_id ~ '^price_[A-Za-z0-9_]{1,200}$'),
 product_id text NOT NULL CHECK (product_id ~ '^prod_[A-Za-z0-9_]{1,200}$'),
 created_epoch bigint NOT NULL CHECK (created_epoch > 0),
 checkout_id text UNIQUE CHECK (checkout_id ~ '^cs_test_[A-Za-z0-9_]{1,200}$'),
 customer_id text UNIQUE CHECK (customer_id ~ '^cus_[A-Za-z0-9_]{1,200}$'),
 subscription_id text UNIQUE CHECK (subscription_id ~ '^sub_[A-Za-z0-9_]{1,200}$'),
 CHECK ((customer_id IS NULL) = (subscription_id IS NULL)),
 CHECK (customer_id IS NULL OR checkout_id IS NOT NULL)
);
-- Prevent changing reservation identity/plan or replacing an established binding.
CREATE FUNCTION public.hz_billing_v2_test_attempt_immutable() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog AS $fn$
BEGIN
 IF (NEW.account_id,NEW.attempt_id,NEW.plan_code,NEW.price_id,NEW.product_id,NEW.created_epoch)
    IS DISTINCT FROM (OLD.account_id,OLD.attempt_id,OLD.plan_code,OLD.price_id,OLD.product_id,OLD.created_epoch)
 OR (OLD.checkout_id IS NOT NULL AND NEW.checkout_id IS DISTINCT FROM OLD.checkout_id)
 OR (OLD.customer_id IS NOT NULL AND NEW.customer_id IS DISTINCT FROM OLD.customer_id)
 OR (OLD.subscription_id IS NOT NULL AND NEW.subscription_id IS DISTINCT FROM OLD.subscription_id) THEN
   RAISE EXCEPTION 'Immutable test reservation';
 END IF;
 RETURN NEW;
END $fn$;
CREATE TRIGGER hz_billing_v2_test_attempt_immutable BEFORE UPDATE ON public.hz_billing_v2_test_attempt
 FOR EACH ROW EXECUTE FUNCTION public.hz_billing_v2_test_attempt_immutable();
REVOKE ALL ON public.hz_billing_v2_test_attempt FROM PUBLIC,hz_billing_v2_test_app;
GRANT SELECT ON public.hz_billing_v2_test_attempt TO hz_billing_v2_test_app;
GRANT INSERT(account_id,attempt_id,plan_code,price_id,product_id,created_epoch) ON public.hz_billing_v2_test_attempt TO hz_billing_v2_test_app;
GRANT UPDATE(checkout_id,customer_id,subscription_id) ON public.hz_billing_v2_test_attempt TO hz_billing_v2_test_app;
COMMIT;
