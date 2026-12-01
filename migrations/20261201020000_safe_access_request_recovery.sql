-- Safe recovery for an interrupted invitation workflow.
-- A processing request may return to pending only when no Auth user exists
-- for its email. If Auth already contains the account, keep it locked for
-- manual reconciliation; never resend blindly.

CREATE OR REPLACE FUNCTION public.reopen_user_access_request_if_no_auth_user(
    p_request_id bigint
)
RETURNS boolean
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $function$
DECLARE
    v_email text;
BEGIN
    IF COALESCE((SELECT auth.jwt() ->> 'role'), '') <> 'service_role' THEN
        RAISE EXCEPTION 'Only the privileged review workflow may recover access requests.'
            USING ERRCODE = '42501';
    END IF;

    SELECT email
      INTO v_email
      FROM public.user_access_requests
     WHERE id = p_request_id
       AND status = 'processing'
     FOR UPDATE;

    IF NOT FOUND THEN
        RETURN false;
    END IF;

    IF EXISTS (
        SELECT 1
          FROM auth.users
         WHERE lower(email) = lower(v_email)
    ) THEN
        RETURN false;
    END IF;

    UPDATE public.user_access_requests
       SET status = 'pending'
     WHERE id = p_request_id
       AND status = 'processing';

    RETURN FOUND;
END;
$function$;

REVOKE ALL ON FUNCTION public.reopen_user_access_request_if_no_auth_user(bigint)
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.reopen_user_access_request_if_no_auth_user(bigint)
    TO service_role;
