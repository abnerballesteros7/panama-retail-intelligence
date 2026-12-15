-- Add covering indexes for foreign keys reported by the production performance advisor.
-- These indexes are additive and do not change row data or authorization behavior.

CREATE INDEX IF NOT EXISTS idx_ftd_branch
  ON public.foodtrace_dispatches (branch_id);
CREATE INDEX IF NOT EXISTS idx_ftd_org_customer
  ON public.foodtrace_dispatches (organization_id, customer_id);
CREATE INDEX IF NOT EXISTS idx_ftd_org_lot
  ON public.foodtrace_dispatches (organization_id, lot_id);

CREATE INDEX IF NOT EXISTS idx_ftlm_branch
  ON public.foodtrace_lot_movements (branch_id);

CREATE INDEX IF NOT EXISTS idx_ftl_branch
  ON public.foodtrace_lots (branch_id);
CREATE INDEX IF NOT EXISTS idx_ftl_org_item
  ON public.foodtrace_lots (organization_id, item_id);
CREATE INDEX IF NOT EXISTS idx_ftl_org_supplier
  ON public.foodtrace_lots (organization_id, supplier_id);

CREATE INDEX IF NOT EXISTS idx_ftpi_org
  ON public.foodtrace_production_inputs (organization_id);
CREATE INDEX IF NOT EXISTS idx_ftpi_org_lot
  ON public.foodtrace_production_inputs (organization_id, lot_id);
CREATE INDEX IF NOT EXISTS idx_ftpi_org_order
  ON public.foodtrace_production_inputs (organization_id, production_order_id);

CREATE INDEX IF NOT EXISTS idx_ftpo_branch
  ON public.foodtrace_production_orders (branch_id);
CREATE INDEX IF NOT EXISTS idx_ftpo_org_output
  ON public.foodtrace_production_orders (organization_id, output_lot_id);
CREATE INDEX IF NOT EXISTS idx_ftpo_org_recipe
  ON public.foodtrace_production_orders (organization_id, recipe_id);

CREATE INDEX IF NOT EXISTS idx_ftqe_org
  ON public.foodtrace_quality_events (organization_id);
CREATE INDEX IF NOT EXISTS idx_ftqe_org_lot
  ON public.foodtrace_quality_events (organization_id, lot_id);

CREATE INDEX IF NOT EXISTS idx_ftrl_org_input
  ON public.foodtrace_recipe_lines (organization_id, input_item_id);

CREATE INDEX IF NOT EXISTS idx_ftr_org_output
  ON public.foodtrace_recipes (organization_id, output_item_id);

CREATE INDEX IF NOT EXISTS idx_ftsle_actor
  ON public.foodtrace_shelf_life_rule_events (actor_user_id);

CREATE INDEX IF NOT EXISTS idx_ftsl_approved
  ON public.foodtrace_shelf_life_rules (approved_by);

CREATE INDEX IF NOT EXISTS idx_ftso_branch
  ON public.foodtrace_storage_observations (branch_id);

CREATE INDEX IF NOT EXISTS idx_oma_actor
  ON public.organization_module_audit (actor_user_id);

CREATE INDEX IF NOT EXISTS idx_om_updated_by
  ON public.organization_modules (updated_by);

CREATE INDEX IF NOT EXISTS idx_org_deleted_by
  ON public.organizations (deleted_by);
