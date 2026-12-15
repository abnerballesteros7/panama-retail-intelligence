# PRI Retail Core + Central Inventory Architecture

Status: architecture proposal, based on read-only production schema inspection on 2026-12-14.
Scope: additive migration plan only. This document does not authorize or perform production DDL, data backfills, or deployment.

## 1. Current production baseline (verified)

Relevant tables:
- `public."Supermarkets"`: branch record; `organization_id` references `organizations.id`.
- `public.products`: product rows are branch-scoped (`supermarket_id NOT NULL`); unique `(supermarket_id, sku)`; unique `(supermarket_id, id)`.
- `public.inventory`: branch/product balance, unique `(supermarket_id, product_id)`, nonnegative stock/minimum constraints.
- `public.inventory_movements`: movement ledger with `quantity_delta`, before/after balances, reason, actor, import provenance and idempotency key.
- `public.sales` and `public.sale_items`: branch-scoped sales and lines, composite foreign keys ensure sale/product branch consistency.
- `public.price_history` exists.
- `foodtrace_* ` tables and RPCs exist and must be reconciled with the shared product identity before any catalog migration.

Existing safeguards:
- Inventory movement BEFORE INSERT trigger applies movement to inventory.
- Movement constraints enforce before + delta = after, nonnegative balances, valid movement type and reason.
- Tenant validation and audit triggers exist on core records.
- RLS policies on products, inventory, movements, sales and sale_items enforce branch access and permissions.
- `pri_create_product_with_opening_stock` and import RPCs exist.

Confirmed gaps:
- Product identity is currently branch-bound; there is no verified organization-level canonical Retail Core product table in the inspected schema.
- No sale trigger was found to post inventory movements. Existing sales/sale_items triggers are audit and tenant validation.
- No POS registers, tills or shifts tables were found in the inspected table-name search.
- Product creation and sales import RPCs are branch-specific.
- Existing branch/product composite foreign keys are valuable integrity constraints and must not be casually removed.

## 2. Target domain model

Keep organization and branch boundaries explicit:

1. `retail_products` (organization master): canonical product identity, organization_id, canonical name, brand, category, unit, product classification, active state, timestamps.
2. `retail_product_identifiers`: organization-scoped SKU/barcode/GTIN identifiers with uniqueness rules and source/provenance. Do not assume SKU is globally unique across organizations.
3. `branch_product_settings`: branch assortment/activation, local SKU override only if required, reorder/minimum settings, branch-specific attributes.
4. `branch_product_prices` (or evolve `price_history`): selling price and cost history by branch, currency, effective period and source.
5. Keep `inventory` and `inventory_movements` branch-scoped. Their product FK should ultimately resolve through a branch-product association so stock can never leak across branches.
6. `sales`, `sale_items`, POS sessions and receipts remain branch-scoped and tenant-authorized.
7. FoodTrace lots, recipes, production inputs/outputs and finished goods reference the same canonical product identity plus branch scope. No parallel duplicate product master.

The canonical product belongs to one organization. A product may be offered at many branches, but stock, prices, assortment, lot balances and sales remain branch-specific.

## 3. Safe compatibility strategy

Do not replace `products` in one destructive migration. Use an expand/backfill/validate/cutover sequence:

### Phase A — schema expansion
- Add canonical organization catalog and identifier/branch-association tables.
- Add nullable canonical references to existing product rows (or a mapping table keyed by legacy product id).
- Add composite unique/FK constraints that include organization and branch scope.
- Keep all existing tables, IDs, RPC signatures and RLS policies operational.
- Add explicit RLS policies and permission checks for the new tables before exposing them.

### Phase B — deterministic backfill
- For every existing branch product, derive its organization from `Supermarkets.organization_id`.
- Group duplicates only when identity can be proven (e.g. trusted GTIN plus compatible unit/brand); never merge by fuzzy name alone.
- Preserve legacy product IDs and source provenance in a mapping table.
- Report collisions (same barcode assigned to incompatible products, SKU collisions, unit mismatch) for review; do not silently resolve.
- Validate every legacy product maps to exactly one canonical product in its organization and every branch association maps to a branch in that organization.

### Phase C — compatibility writes
- Update product create/import RPCs to create or resolve canonical identity and branch association in one transaction.
- Maintain legacy `products` rows during transition for existing clients and foreign keys.
- Make repeated imports idempotent using stable source keys and uniqueness constraints.
- Add read parity checks between legacy rows and canonical catalog before switching frontend reads.

### Phase D — controlled read cutover
- Switch catalog UI/API to organization catalog plus branch assortment.
- Inventory, sales, price and FoodTrace screens always require an explicit branch context for operational values.
- Keep legacy compatibility until all callers, imports, FoodTrace RPCs and reports have moved and tests prove parity.
- Remove legacy structures only in a separately reviewed future migration, never as part of the initial rollout.

## 4. Central inventory ledger contract

All stock changes must be posted through one trusted transaction/RPC path. A committed movement must:
- identify organization, branch, product, movement type, signed quantity, reason, actor, source and idempotency key;
- lock the branch/product balance row to prevent concurrent overselling;
- validate actor permission and branch membership inside the database;
- validate product belongs to the organization and is active/available at the branch;
- calculate before/after from the locked current balance;
- reject negative stock unless an explicit, separately authorized policy permits it;
- insert the immutable movement and update the materialized balance atomically;
- be safe to retry without duplicate posting;
- append audit/provenance metadata.

Do not allow clients to set `stock_before` or `stock_after` as trusted values. Derive them in the database. The current movement trigger already owns balance application; future POS work should call that central path rather than updating `inventory.stock_quantity` directly.

## 5. POS posting contract (future implementation)

A POS checkout must execute atomically:
1. Validate authenticated employee, organization, branch, register and open shift.
2. Validate each item, price, discount and quantity.
3. Claim an idempotency key scoped to organization/branch/source transaction.
4. Create sale header and immutable sale-line snapshots (description, SKU, unit price, tax/discount fields as supported).
5. Post one inventory exit movement per product (or a deterministic aggregated line) through the central inventory ledger.
6. Commit sale, lines, movements and audit record together; any failure rolls back all of them.
7. Return the existing receipt/result for a duplicate idempotency key, never a second sale.

Returns/cancellations must be explicit compensating transactions with references to original sale and movements. Do not delete posted sales or reverse history silently.

## 6. Role and permission boundaries

- Super Admin: platform administration only; no implicit commercial data access to an organization.
- Owner: manage catalog, branches, users and settings within own organization; approve sensitive adjustments/configuration.
- Manager: operational catalog, pricing, stock, POS and purchasing within assigned branches and granted permissions.
- Analyst: read-only catalog, inventory, sales and intelligence in authorized scope.
- Employee: POS checkout and explicitly assigned operational tasks; no catalog administration, stock adjustment, pricing override or financial reporting by default.

Enforce permissions in UI, RPC/API and RLS. A hidden button is not authorization. Branch scope must be checked server-side on every write.

## 7. Required tests before production rollout

Database/pgTAP:
- Cross-organization catalog isolation.
- Same canonical product at multiple branches with independent stock and prices.
- SKU/barcode uniqueness within the intended scope; collision handling.
- Branch/product FK rejection for a foreign branch.
- Concurrent stock exits cannot oversell.
- Duplicate idempotency key creates one movement/sale only.
- POS transaction rollback if any inventory line fails.
- Return/cancel posts exactly one compensating movement.
- Owner/Manager/Analyst/Employee permission matrix.
- RLS cannot read or write another organization's rows.
- FoodTrace receipt/production/dispatch uses the same canonical product and ledger.
- Legacy product IDs and existing imports continue to work through compatibility phase.

Integration/E2E:
- Create product once, enable it at two branches, receive stock separately, sell from one branch, verify only that branch balance changes.
- Scan barcode, add to cart, checkout, print/render receipt, retry checkout, verify no duplicate sale.
- Import product and inventory data, inspect row-level errors and rerun safely.
- FoodTrace production consumes inputs and creates output under the same product catalog.

## 8. Explicit non-goals for this phase

- No production DDL or data migration.
- No deletion/renaming of existing products, inventory, sales or FoodTrace data.
- No direct stock writes from frontend.
- No POS implementation in this architecture-only change.
- No assumptions that current empty tenant tables mean the schema can be replaced without compatibility concerns.

## 9. Next implementation slice

After architecture review, implement a separate additive migration on an isolated database branch:
1. Create organization catalog and branch association structures.
2. Add RLS, grants, constraints and tenant-safe RPCs.
3. Seed/backfill from legacy products with a collision report.
4. Add pgTAP tests and compatibility tests for existing RPCs.
5. Only then implement UI and POS integration.

Production remains unchanged until migration review, tests and explicit rollout approval.
