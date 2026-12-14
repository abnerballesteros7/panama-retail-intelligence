CREATE OR REPLACE FUNCTION private.pri_permanently_delete_organization(p_organization_id bigint)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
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

  SELECT * INTO v_org FROM public.organizations WHERE id=p_organization_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'La organización ya no existe.'; END IF;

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

  UPDATE public.audit_logs SET supermarket_id=NULL WHERE supermarket_id=ANY(v_branches);
  UPDATE public.profiles SET supermarket_id=NULL WHERE supermarket_id=ANY(v_branches);

  DELETE FROM public.user_access_requests WHERE organization_id=p_organization_id OR branch_id=ANY(v_branches);
  DELETE FROM public.user_supermarket_access WHERE supermarket_id=ANY(v_branches);

  DELETE FROM public.operational_evidence_review_events WHERE organization_id=p_organization_id;
  DELETE FROM public.branch_operating_calendar_evidence WHERE organization_id=p_organization_id;
  DELETE FROM public.branch_product_assortment_evidence WHERE organization_id=p_organization_id;
  DELETE FROM public.branch_product_availability_evidence WHERE organization_id=p_organization_id;
  UPDATE public.operational_evidence_batches SET supersedes_batch_id=NULL WHERE organization_id=p_organization_id;
  DELETE FROM public.operational_evidence_batches WHERE organization_id=p_organization_id;

  DELETE FROM public.csv_import_recovery_attempts WHERE supermarket_id=ANY(v_branches);
  DELETE FROM public.csv_import_rows WHERE supermarket_id=ANY(v_branches);
  DELETE FROM public.daily_sales WHERE supermarket_id=ANY(v_branches);
  DELETE FROM public.sale_items WHERE supermarket_id=ANY(v_branches);
  DELETE FROM public.sales WHERE supermarket_id=ANY(v_branches);
  DELETE FROM public.price_history WHERE supermarket_id=ANY(v_branches);
  DELETE FROM public.csv_imports WHERE supermarket_id=ANY(v_branches);

  -- Deleting inventory fires capture_inventory_stock_change(), which appends
  -- a closing movement. Remove the ledger only after that trigger has run.
  DELETE FROM public.inventory WHERE supermarket_id=ANY(v_branches);
  DELETE FROM public.inventory_movements WHERE supermarket_id=ANY(v_branches);

  DELETE FROM public.products WHERE supermarket_id=ANY(v_branches);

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

  DELETE FROM public.organization_members WHERE organization_id=p_organization_id;
  DELETE FROM public.organization_modules WHERE organization_id=p_organization_id;

  INSERT INTO public.audit_logs
    (supermarket_id,user_id,action,table_name,record_id,old_values,new_values,created_at)
  SELECT NULL,actor_user_id,'ORGANIZATION_MODULE_HISTORY', 'organization_modules',
         organization_id::text || ':' || module_key || ':' || id::text,
         jsonb_build_object('enabled',old_is_enabled),
         jsonb_build_object('enabled',new_is_enabled,'action',action,'organization_name',v_org.name),
         created_at
  FROM public.organization_module_audit WHERE organization_id=p_organization_id;
  DELETE FROM public.organization_module_audit WHERE organization_id=p_organization_id;

  DELETE FROM public.role_permissions rp
  USING public.roles r
  WHERE rp.role_id=r.id AND r.organization_id=p_organization_id;
  DELETE FROM public.roles WHERE organization_id=p_organization_id;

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
