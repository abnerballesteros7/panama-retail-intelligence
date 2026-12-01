# Stage 7.10 — Daily sales import provenance and completeness integration

**Status:** approved implementation design; no database or application behavior changes in this document.

## Context

Stage 7.8 reads authenticated `daily_sales` rows under RLS and distinguishes explicit zero-sales observations from absent rows. Stage 7.9 adds a pure fail-closed evaluator that compares product/day observations with an independently approved expected scope.

The current CSV importer creates a `csv_imports` audit row, then writes daily-sales rows directly to `daily_sales`. The destination table is keyed by branch/product/day and does not retain the originating import ID or the exact imported row snapshot. Therefore a later read of `daily_sales` cannot prove which import supplied a row. The existing file SHA-256 proves byte identity only; it does not prove that a POS/ERP export is authentic or complete.

## Decision

Do not add a mutable `import_id` column to `daily_sales` as the sole provenance mechanism. That table represents the current branch/product/day analytical fact, while import provenance must preserve the immutable history of each submitted file and its accepted rows.

Introduce a separate append-only `daily_sales_import_observations` evidence table. Each row records:

- `import_id` and `supermarket_id` (composite tenant-scoped foreign key to `csv_imports`)
- `product_id` (composite tenant-scoped foreign key to `products`)
- `sale_date`, `quantity_sold`, and `total_amount` as imported
- original CSV row number and server-generated creation timestamp
- a unique key on `(import_id, product_id, sale_date)`

The snapshot must be immutable to authenticated application roles. Corrections are new imports, not updates to old evidence rows. Existing `daily_sales` rows are not backfilled with guessed import provenance.

## Atomic persistence boundary

Add a narrowly scoped database RPC for one daily-sales observation. It must:

1. Require `auth.uid()`, branch access, and `sales.create` plus `imports.create`.
2. Lock and validate the referenced `csv_imports` row: same branch, `daily_sales` type, `processing` status, and uploader equal to the authenticated actor.
3. Validate the product belongs to the same branch and all values/row number are valid.
4. Insert the analytical `daily_sales` fact and immutable import-observation snapshot in the same PostgreSQL transaction.
5. Return a structured result; duplicate destination business keys must be reported as rejected, never silently treated as a successful observation.
6. Be executable only by `authenticated`; revoke `PUBLIC` and `anon`; use an empty `search_path` and schema-qualified references.

The Python importer should call this RPC for each daily-sales row and preserve row-level failure reporting. Other import types remain unchanged. This per-row atomic boundary is intentional: it avoids claiming an observation was attested when its analytical fact failed, or vice versa.

## Declared coverage period

A CSV's minimum and maximum observed dates cannot reveal missing leading or trailing days. Therefore daily-sales imports must collect an explicit inclusive coverage start/end from the authorized uploader and persist those declarations on the import record. Validate:

- both dates are present, ISO-formatted, and ordered;
- the period is bounded (maximum 366 days for this evidence contract);
- every accepted row falls within the declared period;
- the declared period is shown in the import history and evidence provenance.

The user declaration is metadata, not independent proof of source completeness.

## Completeness adapter

Add an authenticated, read-only adapter that:

1. Requires `imports.read`, `sales.read`, and `operational_evidence.read` for the exact branch.
2. Loads the specified `csv_imports` record and immutable observations through RLS.
3. Requires a completed import with zero rejected/failed rows and a declared period.
4. Loads exactly one approved branch-calendar batch and one approved product-assortment batch covering that period; verifies their review events and tenant/branch scope.
5. Builds the expected product/day set from operating dates crossed with the approved assorted-product intervals, bounded to the supported observation maximum.
6. Passes expected and received keys to `evaluate_daily_sales_import_completeness`.
7. Returns incomplete/unavailable on any ambiguity, missing batch, RLS denial, mismatch, malformed row, or pagination failure.

A missing expected observation remains missing. Explicit `quantity_sold = 0` remains an observed zero. Unexpected rows block verification. No inferred zero-filling is allowed.

## Forecast and source trust gates

Even a structurally complete import must continue to return `forecast_eligible = false`. The following remain independent gates:

- authenticity and completeness of the POS/ERP source export;
- historical inventory availability / stockout evidence;
- forecast evaluation and approval.

A user-reviewed manifest and a file digest do not cryptographically authenticate the external POS/ERP system. PRI must describe this result as reviewed structural completeness, not source-system attestation.

## Migration and test requirements

The implementation PR must include:

- a timestamped migration with tenant-scoped foreign keys, indexes, RLS, least-privilege grants, immutable-row protections, and the atomic RPC;
- Python integration and failure-path tests for import ID/branch/uploader/status mismatches, cross-tenant product IDs, duplicate destination keys, duplicate snapshot keys, explicit zero rows, row-number validation, declared period bounds, and RLS-denied reads;
- pgTAP tests proving unauthorized roles cannot insert/read another tenant's evidence, cannot mutate/delete snapshots, cannot invoke the RPC as `anon`, and cannot attach rows to a different or completed import;
- updates to the isolated PostgreSQL Docker test harness and schema fixtures;
- CI green before merge.

## Rollout constraints

This repository change must not be applied to Supabase Principal or deployed automatically. Migration execution requires a separately approved, isolated database/staging workflow and a reviewed backup/rollback plan. Existing imports remain historical records without inferred row-level provenance.
