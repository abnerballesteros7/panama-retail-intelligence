BEGIN;

-- FoodTrace was introduced after the original public-FK index audit.
-- Keep every FK supported by a valid, non-partial index with the FK columns
-- as its leading columns. These indexes do not change data or permissions.

CREATE INDEX IF NOT EXISTS foodtrace_shelf_life_rules_approved_by_fk_idx
    ON public.foodtrace_shelf_life_rules (approved_by);
CREATE INDEX IF NOT EXISTS foodtrace_shelf_life_rule_events_actor_fk_idx
    ON public.foodtrace_shelf_life_rule_events (actor_user_id);

CREATE INDEX IF NOT EXISTS foodtrace_lots_branch_fk_idx
    ON public.foodtrace_lots (branch_id);
CREATE INDEX IF NOT EXISTS foodtrace_lots_supplier_fk_idx
    ON public.foodtrace_lots (organization_id, supplier_id);

CREATE INDEX IF NOT EXISTS foodtrace_quality_events_lot_fk_idx
    ON public.foodtrace_quality_events (organization_id, lot_id);

CREATE INDEX IF NOT EXISTS foodtrace_storage_observations_branch_fk_idx
    ON public.foodtrace_storage_observations (branch_id);
CREATE INDEX IF NOT EXISTS foodtrace_storage_observations_recorded_by_fk_idx
    ON public.foodtrace_storage_observations (recorded_by);

CREATE INDEX IF NOT EXISTS foodtrace_lot_movements_branch_fk_idx
    ON public.foodtrace_lot_movements (branch_id);
CREATE INDEX IF NOT EXISTS foodtrace_lot_movements_created_by_fk_idx
    ON public.foodtrace_lot_movements (created_by);

CREATE INDEX IF NOT EXISTS foodtrace_recipes_output_item_fk_idx
    ON public.foodtrace_recipes (organization_id, output_item_id);

CREATE INDEX IF NOT EXISTS foodtrace_production_orders_branch_fk_idx
    ON public.foodtrace_production_orders (branch_id);
CREATE INDEX IF NOT EXISTS foodtrace_production_orders_recipe_fk_idx
    ON public.foodtrace_production_orders (organization_id, recipe_id);
CREATE INDEX IF NOT EXISTS foodtrace_production_orders_output_lot_fk_idx
    ON public.foodtrace_production_orders (organization_id, output_lot_id);
CREATE INDEX IF NOT EXISTS foodtrace_production_orders_created_by_fk_idx
    ON public.foodtrace_production_orders (created_by);

CREATE INDEX IF NOT EXISTS foodtrace_production_inputs_order_fk_idx
    ON public.foodtrace_production_inputs (organization_id, production_order_id);
CREATE INDEX IF NOT EXISTS foodtrace_production_inputs_lot_fk_idx
    ON public.foodtrace_production_inputs (organization_id, lot_id);

CREATE INDEX IF NOT EXISTS foodtrace_dispatches_branch_fk_idx
    ON public.foodtrace_dispatches (branch_id);
CREATE INDEX IF NOT EXISTS foodtrace_dispatches_customer_fk_idx
    ON public.foodtrace_dispatches (organization_id, customer_id);
CREATE INDEX IF NOT EXISTS foodtrace_dispatches_lot_fk_idx
    ON public.foodtrace_dispatches (organization_id, lot_id);
CREATE INDEX IF NOT EXISTS foodtrace_dispatches_created_by_fk_idx
    ON public.foodtrace_dispatches (created_by);

COMMIT;
