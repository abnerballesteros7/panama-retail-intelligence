-- Atomically claim an Owner access request before sending an invitation.
-- A request can transition from pending to processing only once. If the
-- invitation call has an ambiguous outcome, leave it processing for manual
-- reconciliation rather than risking a duplicate invitation.

ALTER TABLE public.user_access_requests
    DROP CONSTRAINT IF EXISTS user_access_requests_status_check;

ALTER TABLE public.user_access_requests
    DROP CONSTRAINT IF EXISTS user_access_requests_review_state_check;

ALTER TABLE public.user_access_requests
    ADD CONSTRAINT user_access_requests_status_check
    CHECK (status = ANY (ARRAY[
        'pending'::text,
        'processing'::text,
        'approved'::text,
        'rejected'::text
    ]));

ALTER TABLE public.user_access_requests
    ADD CONSTRAINT user_access_requests_review_state_check
    CHECK (
        (
            status = ANY (ARRAY['pending'::text, 'processing'::text])
            AND reviewed_by IS NULL
            AND reviewed_at IS NULL
            AND processed_auth_user_id IS NULL
        )
        OR (
            status = 'approved'::text
            AND reviewed_by IS NOT NULL
            AND reviewed_at IS NOT NULL
            AND processed_auth_user_id IS NOT NULL
        )
        OR (
            status = 'rejected'::text
            AND reviewed_by IS NOT NULL
            AND reviewed_at IS NOT NULL
            AND processed_auth_user_id IS NULL
        )
    );

CREATE OR REPLACE FUNCTION public.claim_user_access_request(p_request_id bigint)
RETURNS boolean
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $function$
BEGIN
    IF COALESCE((SELECT auth.jwt() ->> 'role'), '') <> 'service_role' THEN
        RAISE EXCEPTION 'Only the privileged review workflow may claim access requests.'
            USING ERRCODE = '42501';
    END IF;

    UPDATE public.user_access_requests
       SET status = 'processing'
     WHERE id = p_request_id
       AND status = 'pending';

    RETURN FOUND;
END;
$function$;

REVOKE ALL ON FUNCTION public.claim_user_access_request(bigint)
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.claim_user_access_request(bigint)
    TO service_role;
