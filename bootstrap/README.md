# PRI clean-install bootstrap

## Purpose

Create a reproducible, customer-data-free Supabase migration workspace for a new
PRI tenant such as Lácteos Don Sergio. The existing root migrations directory
remains the historical source of incremental changes used by the current project.
This bootstrap builds a separate clean-install chain without rewriting that history.

## Baseline

The file pri_base_schema.sql is a schema-only snapshot aligned with the state
after migration version 20261130071644. It is normalized from
tests/database/schema.sql:

- PSQL-only restrict/unrestrict directives are removed.
- Supabase-managed supabase_admin default ACL statements are excluded.
- Broad default grants to anon/authenticated, direct anon/authenticated sequence
  grants and grants on trigger-only public functions are removed from the baseline,
  so API roles start
  from least privilege before later hardening migrations are applied.
- The private helper schema is created with IF NOT EXISTS.
- `pgcrypto` is enabled in `extensions` and `supabase_vault` in `vault` before
  the later HMAC fingerprint migration provisions its project-local secret.
- The session's empty search path is restored at the end.
- No top-level COPY/INSERT data loads or customer records are included. DML
  statements inside stored-function definitions remain because they are
  application logic, not seeded data.
- No users, organizations, branches, products, sales, inventory, suppliers,
  recipes, lots or other customer operational records are included.

The baseline contains 19 public application tables. Subsequent migrations add
the remaining operational-evidence, import-lineage and intelligence tables,
plus two private inventory-recovery tables.

## Static platform reference data

The permission catalogue seed contains only the 20 base permission keys used by
PRI's default organization roles. The remaining five permissions are added by
later operational-evidence and intelligence migrations. No role assignments
or organization records are seeded.

The FoodTrace migration includes a shelf-life rule registry with required approval
reference, effective dates, calculation basis and a non-overlap guard. It contains
no default shelf-life days or regulatory thresholds; Don Sergio's quality lead must
approve and enter those values.

The final AI seed inserts the current PRI Qwen model singleton after the Qwen-only
constraint migration. It does not enable AI data processing or connect an external
provider.

## Generate the clean-install workspace

From the repository root, run:

    python tools/build_pri_clean_install.py

The builder creates bootstrap/generated/supabase/config.toml,
bootstrap/generated/supabase/migrations, a SHA-256 manifest and a local validation
README. The generated config is isolated from hosted projects and pins PostgreSQL 17. It selects all root migrations newer than the
baseline, including organization entitlements and FoodTrace. It refuses to
overwrite a non-empty output directory.

## Validate locally

Use the database-only isolated workspace commands in bootstrap/generated/README.md.
They must target the local Supabase stack only; the generated config has no hosted
project reference and does not start the full Studio/API service stack. Never use db reset --linked or db push
during bootstrap validation.

The new Don Sergio Supabase project is not modified by this builder. Applying
the validated chain to that hosted project is a separate go-live operation.
