-- Irreversible, tenant-scoped organization purge. Never deletes auth.users.
-- Immutable append-only evidence is a hard blocker; it is never bypassed.

CREATE OR REPLACE FUNCTION private.pri_preview_organization_permanent_deletion(p_organization_id bigint)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $function$
DECLARE
  v_actor uuid := auth.uid();
  v_org public.organizations%ROWTYPE;
  v_branches bigint[];
  v_counts jsonb := '{}'::jsonb;
  v_table text;
  v_count bigint;
  v_tables text[] := ARRAY[
    'Supermarkets','organization_members','organization_modules','organization_module_audit','roles','role_permissions',
    'user_access_requests','user_supermarket_access','profiles','products','inventory','inventory_movements',
    'price_history','daily_sales','sales','sale_items','csv_imports','csv_import_rows','csv_import_recovery_attempts',
    'daily_sales_import_observations','foodtrace_customers','foodtrace_dispatches','foodtrace_items',
    'foodtrace_lot_movements','foodtrace_lots','foodtrace_production_inputs','foodtrace_production_orders',
    'foodtrace_quality_events','foodtrace_recipe_lines','foodtrace_recipes','foodtrace_shelf_life_rule_events',
    'foodtrace_shelf_life_rules','foodtrace_storage_observations','foodtrace_suppliers',
    'branch_operating_calendar_evidence','branch_product_assortment_evidence','branch_product_availability_evidence',
    'operational_evidence_batches','operational_evidence_review_events','intelligence_evaluation_artifacts'
  ];
BEGIN
  IF v_actor IS NULL OR NOT private.is_super_admin() THEN
    RAISE EXCEPTION 'Solo un Super Admin activo puede consultar el borrado permanente.' USING ERRCODE='42501';
  END IF;
  SELECT * INTO v_org FROM public.organizations WHERE id=p_organization_id;
  IF NOT FOUND THEN RAISE EXCEPTION 'La organización no existe.'; END IF;
  SELECT coalesce(array_agg(id), ARRAY[]::bigint[]) INTO v_branches
  FROM public."Supermarkets" WHERE organization_id=p_organization_id;
  FOREACH v_table IN ARRAY v_tables LOOP
    IF v_table='Supermarkets' THEN
      EXECUTE 'SELECT count(*) FROM public."Supermarkets" WHERE organization_id=$1' INTO v_count USING p_organization_id;
    ELSIF v_table IN ('organization_members','organization_modules','organization_module_audit','roles','user_access_requests','foodtrace_customers','foodtrace_dispatches','foodtrace_items','foodtrace_lot_movements','foodtrace_lots','foodtrace_production_inputs','foodtrace_production_orders','foodtrace_quality_events','foodtrace_recipe_lines','foodtrace_recipes','foodtrace_shelf_life_rule_events','foodtrace_shelf_life_rules','foodtrace_storage_observations','foodtrace_suppliers','intelligence_evaluation_artifacts','operational_evidence_batches','operational_evidence_review_events') THEN
      EXECUTE format('SELECT count(*) FROM public.%I WHERE organization_id=$1',v_table) INTO v_count USING p_organization_id;
    ELSIF v_table IN ('profiles') THEN
      EXECUTE 'SELECT count(*) FROM public.profiles WHERE supermarket_id=ANY($1)' INTO v_count USING v_branches;
    ELSIF v_table IN ('user_supermarket_access','products','inventory','inventory_movements','price_history','daily_sales','sales','sale_items','csv_imports','csv_import_rows','csv_import_recovery_attempts','daily_sales_import_observations','branch_operating_calendar_evidence','branch_product_assortment_evidence','branch_product_availability_evidence') THEN
      EXECUTE format('SELECT count(*) FROM public.%I WHERE supermarket_id=ANY($1)',v_table) INTO v_count USING v_branches;
    ELSIF v_table='role_permissions' THEN
      EXECUTE 'SELECT count(*) FROM public.role_permissions rp JOIN public.roles r ON r.id=rp.role_id WHERE r.organization_id=$1' INTO v_count USING p_organization_id;
    END IF;
    v_counts := v_counts || jsonb_build_object(CASE WHEN v_table='profiles' THEN 'profiles_to_detach_not_delete' ELSE v_table END,coalesce(v_count,0));
  END LOOP;
  v_counts := v_counts || jsonb_build_object(
    'organization_id',p_organization_id,'organization_name',v_org.name,'archived',v_org.deleted_at IS NOT NULL,
    'branch_count',cardinality(v_branches),
    'immutable_daily_sales_import_observations',(SELECT count(*) FROM public.daily_sales_import_observations WHERE supermarket_id=ANY(v_branches)),
    'immutable_intelligence_evaluation_artifacts',(SELECT count(*) FROM public.intelligence_evaluation_artifacts WHERE organization_id=p_organization_id)
  );
  RETURN v_counts;
END;
$function$;

REVOKE ALL ON FUNCTION private.pri_preview_organization_permanent_deletion(bigint) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION private.pri_preview_organization_permanent_deletion(bigint) TO authenticated;

CREATE OR REPLACE FUNCTION public.pri_preview_organization_permanent_deletion(p_organization_id bigint)
RETURNS jsonb LANGUAGE sql SECURITY INVOKER SET search_path=''
AS $function$ SELECT private.pri_preview_organization_permanent_deletion($1); $function$;
REVOKE ALL ON FUNCTION public.pri_preview_organization_permanent_deletion(bigint) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.pri_preview_organization_permanent_deletion(bigint) TO authenticated;

CREATE OR REPLACE FUNCTION private.pri_permanently_delete_organization(
  p_organization_id bigint,
  p_confirmation_name text,
  p_confirmation_phrase text
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $function$
DECLARE
  v_actor uuid := auth.uid();
  v_org public.organizations%ROWTYPE;
  v_branches bigint[];
  v_blockers jsonb;
BEGIN
  IF v_actor IS NULL OR NOT private.is_super_admin() THEN
    RAISE EXCEPTION 'Solo un Super Admin activo puede eliminar organizaciones.' USING ERRCODE='42501';
  END IF;
  IF p_confirmation_phrase IS DISTINCT FROM 'ELIMINAR PARA SIEMPRE' THEN
    RAISE EXCEPTION 'La segunda confirmación no coincide. No se realizó ningún cambio.' USING ERRCODE='22023';
  END IF;
  SELECT * INTO v_org FROM public.organizations WHERE id=p_organization_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'La organización ya no existe.'; END IF;
  IF v_org.deleted_at IS NULL THEN
    RAISE EXCEPTION 'Primero debes archivar la organización. No se permite borrar una organización activa.' USING ERRCODE='22023';
  END IF;
  IF p_confirmation_name IS DISTINCT FROM v_org.name THEN
    RAISE EXCEPTION 'El nombre de confirmación no coincide. No se realizó ningún cambio.' USING ERRCODE='22023';
  END IF;
  SELECT coalesce(array_agg(id), ARRAY[]::bigint[]) INTO v_branches
  FROM public."Supermarkets" WHERE organization_id=p_organization_id;

  SELECT jsonb_build_object(
    'daily_sales_import_observations',(SELECT count(*) FROM public.daily_sales_import_observations WHERE supermarket_id=ANY(v_branches)),
    'intelligence_evaluation_artifacts',(SELECT count(*) FROM public.intelligence_evaluation_artifacts WHERE organization_id=p_organization_id)
  ) INTO v_blockers;
  IF (v_blockers->>'daily_sales_import_observations')::bigint>0
     OR (v_blockers->>'intelligence_evaluation_artifacts')::bigint>0 THEN
    RAISE EXCEPTION 'Borrado detenido: existen evidencias append-only protegidas. Detalle: %',v_blockers
      USING ERRCODE='55000';
  END IF;

  -- Preserve existing security audit rows while removing their branch FK references.
  UPDATE public.audit_logs SET supermarket_id=NULL WHERE supermarket_id=ANY(v_branches);
  -- Preserve personal profiles and auth identities, but detach their old default branch.
  UPDATE public.profiles SET supermarket_id=NULL WHERE supermarket_id=ANY(v_branches);

  -- Tenant access requests and branch access.
  DELETE FROM public.user_access_requests WHERE organization_id=p_organization_id OR branch_id=ANY(v_branches);
  DELETE FROM public.user_supermarket_access WHERE supermarket_id=ANY(v_branches);

  -- Operational evidence: remove detail rows before their immutable batch identity.
  DELETE FROM public.operational_evidence_review_events WHERE organization_id=p_organization_id;
  DELETE FROM public.branch_operating_calendar_evidence WHERE organization_id=p_organization_id;
  DELETE FROM public.branch_product_assortment_evidence WHERE organization_id=p_organization_id;
  DELETE FROM public.branch_product_availability_evidence WHERE organization_id=p_organization_id;
  UPDATE public.operational_evidence_batches SET supersedes_batch_id=NULL WHERE organization_id=p_organization_id;
  DELETE FROM public.operational_evidence_batches WHERE organization_id=p_organization_id;

  -- Import lineage and inventory movements.
  DELETE FROM public.csv_import_recovery_attempts WHERE supermarket_id=ANY(v_branches);
  DELETE FROM public.csv_import_rows WHERE supermarket_id=ANY(v_branches);
  DELETE FROM public.inventory_movements WHERE supermarket_id=ANY(v_branches);
  DELETE FROM public.daily_sales WHERE supermarket_id=ANY(v_branches);

  -- POS and catalog.
  DELETE FROM public.sale_items WHERE supermarket_id=ANY(v_branches);
  DELETE FROM public.sales WHERE supermarket_id=ANY(v_branches);
  DELETE FROM public.inventory WHERE supermarket_id=ANY(v_branches);
  DELETE FROM public.price_history WHERE supermarket_id=ANY(v_branches);
  DELETE FROM public.products WHERE supermarket_id=ANY(v_branches);
  DELETE FROM public.csv_imports WHERE supermarket_id=ANY(v_branches);

  -- FoodTrace dependency order.
  DELETE FROM public.foodtrace_dispatches WHERE organization_id=p_organization_id;
  DELETE FROM public.foodtrace_lot_movements WHERE organization_id=p_organization_id;
  DELETE FROM public.foodtrace_production_inputs WHERE organization_id=p_organization_id;
  DELETE FROM public.foodtrace_quality_events WHERE organization_id=p_organization_id;
  DELETE FROM public.foodtrace_production_orders WHERE organization_id=p_organization_id;
  DELETE FROM public.foodtrace_lots WHERE organization_id=p_organization_id;
  DELETE FROM public.foodtrace_recipe_lines WHERE organization_id=p_organization_id;
  DELETE FROM public.foodtrace_recipes WHERE organization_id=p_organization_id;
  DELETE FROM public.foodtrace_shelf_life_rule_events WHERE organization_id=p_organization_id;
  DELETE FROM public.foodtrace_shelf_life_rules WHERE organization_id=p_organization_id;
  DELETE FROM public.foodtrace_storage_observations WHERE organization_id=p_organization_id;
  DELETE FROM public.foodtrace_customers WHERE organization_id=p_organization_id;
  DELETE FROM public.foodtrace_suppliers WHERE organization_id=p_organization_id;
  DELETE FROM public.foodtrace_items WHERE organization_id=p_organization_id;

  -- Remove memberships and module configuration first; module triggers may append audit rows.
  DELETE FROM public.organization_members WHERE organization_id=p_organization_id;
  DELETE FROM public.organization_modules WHERE organization_id=p_organization_id;

  -- Preserve module audit history (including deletion-trigger events) in durable security audit.
  INSERT INTO public.audit_logs
    (supermarket_id,user_id,action,table_name,record_id,old_values,new_values,created_at)
  SELECT NULL,actor_user_id,'ORGANIZATION_MODULE_HISTORY', 'organization_modules',
         organization_id::text || ':' || module_key || ':' || id::text,
         jsonb_build_object('enabled',old_is_enabled),
         jsonb_build_object('enabled',new_is_enabled,'action',action,'organization_name',v_org.name),
         created_at
  FROM public.organization_module_audit WHERE organization_id=p_organization_id;
  DELETE FROM public.organization_module_audit WHERE organization_id=p_organization_id;

  -- Role-permission links must be removed before organization-scoped roles.
  DELETE FROM public.role_permissions rp
  USING public.roles r
  WHERE rp.role_id=r.id AND r.organization_id=p_organization_id;
  DELETE FROM public.roles WHERE organization_id=p_organization_id;

  -- Delete triggers above may have appended new audit rows with branch references; detach them too.
  UPDATE public.audit_logs SET supermarket_id=NULL WHERE supermarket_id=ANY(v_branches);

  DELETE FROM public."Supermarkets" WHERE organization_id=p_organization_id;

  INSERT INTO public.audit_logs
    (supermarket_id,user_id,action,table_name,record_id,old_values,new_values)
  VALUES
    (NULL,v_actor,'ORGANIZATION_PERMANENTLY_DELETED','organizations',p_organization_id::text,
     jsonb_build_object('id',p_organization_id,'name',v_org.name,'slug',v_org.slug),
     jsonb_build_object('deleted',true,'deleted_by',v_actor,'deleted_at',now()));

  DELETE FROM public.organizations WHERE id=p_organization_id;
END;
$function$;

REVOKE ALL ON FUNCTION private.pri_permanently_delete_organization(bigint,text,text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION private.pri_permanently_delete_organization(bigint,text,text) TO authenticated;

CREATE OR REPLACE FUNCTION public.pri_permanently_delete_organization(
  p_organization_id bigint,
  p_confirmation_name text,
  p_confirmation_phrase text
)
RETURNS void LANGUAGE sql SECURITY INVOKER SET search_path=''
AS $function$ SELECT private.pri_permanently_delete_organization($1,$2,$3); $function$;
REVOKE ALL ON FUNCTION public.pri_permanently_delete_organization(bigint,text,text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.pri_permanently_delete_organization(bigint,text,text) TO authenticated;
