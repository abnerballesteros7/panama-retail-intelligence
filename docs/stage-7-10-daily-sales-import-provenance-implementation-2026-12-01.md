# Stage 7.10 — Daily-sales import provenance implementation

**Implementation status:** repository implementation submitted in PR #68; requires green CI and merge before it is part of `main`.

## What changes

New daily-sales CSV imports ask the authorized uploader for the inclusive coverage start and end. The period is limited to 366 days, must be ordered, and every accepted row must fall inside it. The period is stored on `csv_imports` and displayed in import history.

The migration creates `daily_sales_import_observations`, an append-only snapshot keyed to the import, branch, product and date. It retains imported quantity and amount, original CSV row number, actor and timestamp. Tenant-scoped foreign keys prevent attaching a product or import from another branch. Authenticated clients have SELECT only; row writes are made through a guarded RPC.

The `pri_import_daily_sales_observation` RPC verifies the authenticated actor, branch access, `imports.create`, `sales.create`, exact import/branch/uploader/type/status match, declared period and product ownership. It writes the current `daily_sales` fact and immutable snapshot in the same transaction. A duplicate branch/product/day fact is rejected rather than silently counted as a successful import.

## Important semantics

- A source row with quantity zero is preserved as an observed zero.
- An absent row remains absent; PRI never synthesizes zero-sales rows.
- Existing imports retain NULL coverage dates and are not backfilled with invented provenance.
- The coverage range is declared by the uploader. It is not proof that the POS/ERP export is authentic or complete.
- The file digest proves byte identity only.
- The import observation table proves which rows PRI accepted from a specific uploaded file, not that the source system supplied every expected row.
- Forecast eligibility remains false pending independent source completeness and historical stockout evidence.

## Validation and rollout

PR #68 adds Python coverage tests and a PostgreSQL 17 / pgTAP suite to the isolated CI image. The migration is included in that test image only. It is not applied to Supabase Principal, staging, or production by this PR, and no deployment is performed automatically.

Before rollout, the migration must be reviewed against the actual target schema, executed only in an approved isolated environment, and followed by authenticated end-to-end tests. Historical imports without provenance remain explicitly unverified.
