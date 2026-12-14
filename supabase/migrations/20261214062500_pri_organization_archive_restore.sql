ALTER TABLE public.organizations
  ADD COLUMN IF NOT EXISTS deleted_at timestamptz,
  ADD COLUMN IF NOT EXISTS deleted_by uuid REFERENCES auth.users(id) ON DELETE SET NULL;

ALTER TABLE public.organizations
  DROP CONSTRAINT IF EXISTS organizations_deleted_must_be_inactive;

ALTER TABLE public.organizations
  ADD CONSTRAINT organizations_deleted_must_be_inactive
  CHECK (deleted_at IS NULL OR is_active IS FALSE);

CREATE OR REPLACE FUNCTION public.pri_set_organization_archived(
  p_organization_id bigint,
  p_archived boolean,
  p_confirmation_name text
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $function$
DECLARE
  v_actor uuid := auth.uid();
  v_name text;
  v_deleted_at timestamptz;
  v_is_active boolean;
BEGIN
  IF v_actor IS NULL OR NOT private.is_super_admin() THEN
    RAISE EXCEPTION 'Solo un Super Admin activo puede archivar o restaurar organizaciones.'
      USING ERRCODE = '42501';
  END IF;

  IF p_organization_id IS NULL OR p_archived IS NULL THEN
    RAISE EXCEPTION 'La organización y la acción son obligatorias.'
      USING ERRCODE = '22023';
  END IF;

  SELECT o.name, o.deleted_at, o.is_active
    INTO v_name, v_deleted_at, v_is_active
  FROM public.organizations o
  WHERE o.id = p_organization_id
  FOR UPDATE;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'La organización ya no existe.';
  END IF;

  IF p_confirmation_name IS DISTINCT FROM v_name THEN
    RAISE EXCEPTION 'El nombre de confirmación no coincide. No se realizó ningún cambio.'
      USING ERRCODE = '22023';
  END IF;

  IF p_archived THEN
    IF v_deleted_at IS NOT NULL THEN
      RAISE EXCEPTION 'La organización ya está archivada.';
    END IF;

    UPDATE public.organizations
       SET is_active = FALSE,
           deleted_at = now(),
           deleted_by = v_actor,
           updated_at = now()
     WHERE id = p_organization_id;

    INSERT INTO public.audit_logs
      (supermarket_id, user_id, action, table_name, record_id, old_values, new_values)
    VALUES
      (NULL, v_actor, 'ARCHIVE_ORGANIZATION', 'organizations',
       p_organization_id::text,
       jsonb_build_object('name', v_name, 'is_active', v_is_active, 'deleted_at', NULL),
       jsonb_build_object('name', v_name, 'is_active', FALSE, 'deleted_at', now()));
  ELSE
    IF v_deleted_at IS NULL THEN
      RAISE EXCEPTION 'La organización no está archivada.';
    END IF;

    UPDATE public.organizations
       SET is_active = FALSE,
           deleted_at = NULL,
           deleted_by = NULL,
           updated_at = now()
     WHERE id = p_organization_id;

    INSERT INTO public.audit_logs
      (supermarket_id, user_id, action, table_name, record_id, old_values, new_values)
    VALUES
      (NULL, v_actor, 'RESTORE_ORGANIZATION', 'organizations',
       p_organization_id::text,
       jsonb_build_object('name', v_name, 'is_active', v_is_active, 'deleted_at', v_deleted_at),
       jsonb_build_object('name', v_name, 'is_active', FALSE, 'deleted_at', NULL));
  END IF;
END;
$function$;

REVOKE ALL ON FUNCTION public.pri_set_organization_archived(bigint, boolean, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.pri_set_organization_archived(bigint, boolean, text) TO authenticated;