-- Apply after the account closure and push device migrations, in one transaction.
CREATE OR REPLACE FUNCTION public.hz_lock_mobile_push_account(p_account_id text)
RETURNS void
LANGUAGE sql
SET search_path = pg_catalog
AS $$
    SELECT pg_advisory_xact_lock(hashtextextended(p_account_id, 9061130));
$$;

REVOKE ALL ON FUNCTION public.hz_lock_mobile_push_account(text) FROM PUBLIC;

CREATE OR REPLACE FUNCTION public.hz_guard_mobile_push_registration()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog
AS $$
BEGIN
    PERFORM public.hz_lock_mobile_push_account(NEW.account_id);
    IF EXISTS (
        SELECT FROM public.hz_account_deletion_requests
        WHERE account_id = NEW.account_id AND mobile_disabled_at IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'Mobile access has been disabled' USING ERRCODE = 'HZ001';
    END IF;
    RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION public.hz_guard_mobile_push_registration() FROM PUBLIC;

CREATE OR REPLACE TRIGGER hz_guard_mobile_push_registration
    BEFORE INSERT ON public.hz_mobile_push_devices
    FOR EACH ROW EXECUTE FUNCTION public.hz_guard_mobile_push_registration();

CREATE OR REPLACE FUNCTION public.hz_disable_mobile_account_for_deletion(p_request_id uuid)
RETURNS timestamptz
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog
AS $$
DECLARE
    target_account text;
    disabled_at timestamptz;
BEGIN
    SELECT account_id INTO target_account
    FROM public.hz_account_deletion_requests
    WHERE request_id = p_request_id;
    IF NOT FOUND THEN
        RETURN NULL;
    END IF;

    PERFORM public.hz_lock_mobile_push_account(target_account);
    UPDATE public.hz_account_deletion_requests
    SET mobile_disabled_at = COALESCE(mobile_disabled_at, statement_timestamp())
    WHERE request_id = p_request_id
    RETURNING mobile_disabled_at INTO disabled_at;

    DELETE FROM public.hz_mobile_push_devices WHERE account_id = target_account;
    RETURN disabled_at;
END;
$$;

-- Allow staged upgrades where operator closure preceded push cleanup.
DELETE FROM public.hz_mobile_push_devices AS devices
USING public.hz_account_deletion_requests AS requests
WHERE devices.account_id = requests.account_id AND requests.mobile_disabled_at IS NOT NULL;
