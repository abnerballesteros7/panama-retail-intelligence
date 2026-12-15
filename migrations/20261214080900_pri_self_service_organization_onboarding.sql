-- PRI self-service customer onboarding.
-- A newly registered, authenticated user may create exactly one initial tenant
-- when they have no active organization memberships. The global platform role
-- remains employee; Owner is assigned only inside the new organization.

CREATE OR REPLACE FUNCTION private.handle_pri_new_auth_user()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
BEGIN
  INSERT INTO public.profiles (id, full_name, role, is_active)
  VALUES (
    NEW.id,
    NULLIF(btrim(COALESCE(NEW.raw_user_meta_data ->> 'full_name', '')), ''),
    'employee',
    TRUE
  )
  ON CONFLICT (id) DO NOTHING;
  RETURN NEW;
END;
$function$;

REVOKE ALL ON FUNCTION private.handle_pri_new_auth_user() FROM PUBLIC, anon, authenticated;

DROP TRIGGER IF EXISTS on_pri_auth_user_created ON auth.users;
CREATE TRIGGER on_pri_auth_user_created
AFTER INSERT ON auth.users
FOR EACH ROW EXECUTE FUNCTION private.handle_pri_new_auth_user();

CREATE OR REPLACE FUNCTION private.pri_create_first_organization(
  p_name text,
  p_slug text,
  p_contact_email text,
  p_first_branch_name text
)
RETURNS TABLE (organization_id bigint, organization_name text, branch_id bigint, branch_name text)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
  v_user_id uuid := (SELECT auth.uid());
  v_profile_role text;
  v_org_id bigint;
  v_owner_role_id bigint;
  v_branch_id bigint;
  v_name text := btrim(COALESCE(p_name, ''));
  v_slug text := lower(btrim(COALESCE(p_slug, '')));
  v_email text := NULLIF(lower(btrim(COALESCE(p_contact_email, ''))), '');
  v_branch_name text := btrim(COALESCE(p_first_branch_name, ''));
BEGIN
  IF v_user_id IS NULL THEN
    RAISE EXCEPTION 'Inicia sesión para crear tu organización.' USING ERRCODE='42501';
  END IF;

  PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(v_user_id::text, 918273));
  SELECT p.role INTO v_profile_role
  FROM public.profiles p
  WHERE p.id=v_user_id AND p.is_active IS TRUE
  FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'No se encontró un perfil PRI activo.' USING ERRCODE='42501';
  END IF;
  IF v_profile_role='super_admin' THEN
    RAISE EXCEPTION 'Las cuentas Super Admin administran organizaciones desde el Centro de control.' USING ERRCODE='42501';
  END IF;
  IF v_profile_role IS DISTINCT FROM 'employee' THEN
    RAISE EXCEPTION 'Solo una cuenta nueva sin rol organizacional puede completar el alta inicial.' USING ERRCODE='42501';
  END IF;
  IF EXISTS (
    SELECT 1 FROM public.organization_members om
    JOIN public.organizations o ON o.id=om.organization_id
    WHERE om.user_id=v_user_id AND om.is_active IS TRUE
      AND o.is_active IS TRUE AND o.deleted_at IS NULL
  ) THEN
    RAISE EXCEPTION 'Tu cuenta ya pertenece a una organización activa.' USING ERRCODE='23505';
  END IF;
  IF length(v_name)<2 OR length(v_name)>120 THEN
    RAISE EXCEPTION 'El nombre de la empresa debe tener entre 2 y 120 caracteres.' USING ERRCODE='22023';
  END IF;
  IF v_slug !~ '^[a-z0-9]+(-[a-z0-9]+)*$' OR length(v_slug)>120 THEN
    RAISE EXCEPTION 'El identificador de la organización no es válido.' USING ERRCODE='22023';
  END IF;
  IF v_email IS NOT NULL AND v_email !~* '^[A-Z0-9._%+-]+@[A-Z0-9.-]+[.][A-Z]{2,}$' THEN
    RAISE EXCEPTION 'El correo de contacto no es válido.' USING ERRCODE='22023';
  END IF;
  IF length(v_branch_name)<2 OR length(v_branch_name)>120 THEN
    RAISE EXCEPTION 'El nombre de la primera sucursal debe tener entre 2 y 120 caracteres.' USING ERRCODE='22023';
  END IF;

  INSERT INTO public.organizations(name,slug,contact_email,subscription_plan,is_active)
  VALUES(v_name,v_slug,v_email,'free',TRUE)
  RETURNING id INTO v_org_id;

  SELECT r.id INTO v_owner_role_id
  FROM public.roles r
  WHERE r.organization_id=v_org_id AND r.slug='owner'
  LIMIT 1;
  IF v_owner_role_id IS NULL THEN
    RAISE EXCEPTION 'No se pudo inicializar el rol Owner de la organización.';
  END IF;

  INSERT INTO public.organization_members(organization_id,user_id,role,role_id,is_active)
  VALUES(v_org_id,v_user_id,'owner',v_owner_role_id,TRUE);

  INSERT INTO public."Supermarkets"(name,organization_id,contact_email,is_active)
  VALUES(v_branch_name,v_org_id,v_email,TRUE)
  RETURNING id INTO v_branch_id;

  INSERT INTO public.audit_logs(supermarket_id,user_id,action,table_name,record_id,old_values,new_values)
  VALUES(v_branch_id,v_user_id,'SELF_SERVICE_ORGANIZATION_CREATED','organizations',v_org_id::text,
    '{}'::jsonb,
    pg_catalog.jsonb_build_object('organization_name',v_name,'organization_id',v_org_id,
      'first_branch_name',v_branch_name,'branch_id',v_branch_id,'owner_user_id',v_user_id));

  RETURN QUERY SELECT v_org_id,v_name,v_branch_id,v_branch_name;
END;
$function$;

REVOKE ALL ON FUNCTION private.pri_create_first_organization(text,text,text,text) FROM PUBLIC, anon, authenticated;

CREATE OR REPLACE FUNCTION public.pri_create_first_organization(
  p_name text,
  p_slug text,
  p_contact_email text,
  p_first_branch_name text
)
RETURNS TABLE (organization_id bigint, organization_name text, branch_id bigint, branch_name text)
LANGUAGE plpgsql
SECURITY DEFINER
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

COMMENT ON FUNCTION public.pri_create_first_organization(text,text,text,text) IS
  'Creates the first tenant and branch for a signed-in user without an active membership, assigning Owner only within that tenant.';
