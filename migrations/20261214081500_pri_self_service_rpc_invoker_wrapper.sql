-- Keep the exposed RPC SECURITY INVOKER. The privileged implementation remains
-- in the non-exposed private schema and independently validates auth.uid().
GRANT USAGE ON SCHEMA private TO authenticated;
GRANT EXECUTE ON FUNCTION private.pri_create_first_organization(text,text,text,text) TO authenticated;

CREATE OR REPLACE FUNCTION public.pri_create_first_organization(
  p_name text,
  p_slug text,
  p_contact_email text,
  p_first_branch_name text
)
RETURNS TABLE (organization_id bigint, organization_name text, branch_id bigint, branch_name text)
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path TO ''
AS $function$
BEGIN
  IF (SELECT auth.uid()) IS NULL THEN
    RAISE EXCEPTION 'Inicia sesión para crear tu organización.' USING ERRCODE='42501';
  END IF;
  RETURN QUERY SELECT * FROM private.pri_create_first_organization($1,$2,$3,$4);
END;
$function$;

REVOKE ALL ON FUNCTION public.pri_create_first_organization(text,text,text,text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.pri_create_first_organization(text,text,text,text) TO authenticated;
