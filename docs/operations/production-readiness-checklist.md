# PRI — Production Readiness Checklist

Updated: 2026-12-15

## Release gates

### Database and migrations
- [x] Restore the exact 55 migration versions recorded in the production Supabase history under `supabase/migrations/`.
- [x] Remove duplicate historical migration filenames that could replay already-applied changes.
- [x] Add the Supabase CLI project configuration with PostgreSQL 17.
- [x] Keep ten new migrations pending after the latest production version; do not apply them automatically.
- [x] Validate four new migrations against the production schema inside a transaction: 47/47 pgTAP assertions passed; transaction rolled back.
- [x] Verify the test organization, pgTAP extension, proposed indexes, and catalog RPCs left no persistent objects.
- [ ] Run the complete Dockerized PostgreSQL 17 / pgTAP suite on a functioning GitHub Actions runner.
- [ ] Review the full migration diff and reconcile any source SQL that differs from the production migration ledger.
- [ ] Apply pending migrations to production/pilot only after explicit release approval, environment confirmation and a fresh backup.

### Application and deployment
- [x] Add a guarded manual Cloudflare production deployment workflow; it only runs from `main` and requires the exact confirmation value `DEPLOY`.
- [x] Require Cloudflare credentials and public Supabase / Turnstile client configuration in the deployment workflow.
- [ ] Obtain a successful TypeScript + Vite production build.
- [x] Replace the web Importaciones placeholder with a branch-scoped CSV catalog importer, preview, confirmation, duplicate protection, history and row-level error summary.
- [x] Add CSV flows for inventory snapshots, standalone price history, daily sales observations and grouped POS tickets, using the existing branch-scoped RPCs and import provenance ledger.
- [x] Capture immutable inventory baselines before snapshot imports; reject duplicate product snapshots and duplicate product/date daily-sales rows within one file.
- [x] Extend the catalog CSV contract with optional sale price and opening stock/minimum stock; the pending database RPC posts product, price history and inventory movement atomically.
- [x] Register the atomic unified catalog import migration and the POS sale/inventory posting RPC in the Supabase CLI migration directory; test 68 and test 62 are registered in Docker/GitHub Actions.
- [ ] Obtain authorized real exports from ICG FrontRetail 2022 / CSP Conectividad and validate all five CSV contracts against their actual headers, date formats, delimiters, currencies and branch identifiers.
- [ ] Apply only the migrations actually missing from each target environment after explicit release approval, environment confirmation and a fresh backup; do not replay equivalent schema already installed under a different version.
- [ ] Add and validate XLSX ingestion in the web app; PDF remains inspection-only and external connectors are preparation guides, not active integrations.
- [ ] Build and browser-test the new Importaciones flow with Owner, Manager, Analyst, Employee and Super Admin boundary cases.
- [ ] Complete and verify the remaining commercial modules (prices, analysis, reports) before replacing Streamlit.
- [ ] Configure the Cloudflare Worker custom domain after verifying domain ownership and DNS.
- [ ] Add production smoke tests for login, password recovery, role access, RLS, barcode lookup, inventory, sales and FoodTrace.
- [ ] Verify backup retention and perform a restore rehearsal with a separate recovery target.

### Security and operations
- [ ] Resolve the GitHub Actions runner issue; the latest job attempt failed before any step ran, so it provides no build or Docker test result.
- [ ] Apply and validate the pending canonical role backfill: the Lácteos Rafa pilot currently reports Owner 24, Manager 20, Analyst 9 and Employee 3 grants; after the backfill the target is Owner 25, Manager 18, Analyst 8 and Employee 3; Manager/Analyst currently include `intelligence.evaluations.write`, contrary to the intended 18/8 read/write boundary.
- [ ] Apply the pending legacy ticket RPC grant hardening: the Lácteos Rafa database currently grants `anon` EXECUTE on `public.pri_import_sale_with_items`; the RPC checks `auth.uid()` and branch permission, but anonymous EXECUTE is unnecessary and is being revoked. A rollback-only validation confirms the migration denies anonymous EXECUTE.
- [ ] Review the Supabase leaked-password protection warning and enable the control if available for the project.
- [ ] Re-run Supabase security and performance advisors after the pending migrations are applied.
- [ ] Configure alerting and operational ownership for failed imports, POS posting failures, inventory anomalies and authentication issues.

## Role and permission matrix

| Role | Scope | Expected access |
|---|---|---|
| Super Admin | Platform-wide administration | Organizations, platform users, module entitlements, global audit and configuration. Does not receive branch sales/inventory access implicitly. |
| Owner | Own organization | Full organization permissions, role management, user administration and all authorized branches. Last active Owner protection remains enforced. |
| Manager | Assigned branches | 18 operational permissions: product, sales, inventory, price, import and report operations, plus operational-evidence read/submit. No organization Owner or platform administration. |
| Analyst | Assigned branches | Eight read permissions: products, sales, inventory, prices, imports, reports, operational evidence and intelligence evaluations. No write access. |
| Employee | Assigned branches | Three basic read permissions: products, sales and inventory. No administrative or write grants. |

## Current verified state

- Supabase pilot `PRI-Don-Rafa` is ACTIVE_HEALTHY on PostgreSQL 17.12; it contains one organization (`Lácteos Rafa`), one branch, one profile and one active membership, with no products, sales or inventory rows.
- The pilot migration ledger currently ends at `20261212223411`; this includes the unified product catalog import RPC. Do not replay the equivalent `20261215040000` migration on Rafa without reconciliation. The role backfill, POS posting, inventory alerts and legacy ticket grant hardening migrations remain pending there. A transaction-only validation produced the intended role counts (Owner 25 / Manager 18 / Analyst 8 / Employee 3) and exercised the POS sale/stock/alert path; the transaction was rolled back.
- Production migration history remains unchanged at version `20261214081340`.
- The web Importaciones center now exposes five CSV flows (products, inventory, prices, daily sales and POS tickets) on the development branch. Rafa already has the catalog, inventory, price, daily-sales and ticket import RPCs; TypeScript/Vite build and browser tests have not yet run.
- The React POS calls `public.pri_post_sale_with_inventory`; its canonical Supabase CLI migration is staged as `20261215050000_pri_atomic_sale_inventory_posting.sql`, still pending and not applied to the pilot.
- `InventoryPage` also reads `public.inventory_alerts`; that table/trigger is absent in the Rafa pilot, so its canonical migration `20261215051000_pri_inventory_threshold_alerts.sql` is staged and pending.
- Legacy ticket RPC grant hardening is staged as `20261215060000_pri_harden_legacy_ticket_import_grants.sql`; pgTAP test 69 checks authenticated-only execution.
- No production migration or deployment was performed during this preparation.
- The 47/47 SQL validation was transactional against the production schema and fully rolled back.
- Static packaging check: 93 Docker copy sources exist; 49 database init scripts are ordered; 44 pgTAP files are copied and invoked by the workflow.
- GitHub Actions still needs a successful runner assignment before its complete build and isolated database suite can be considered passed.


### Usuarios y accesos — auditoría 2026-12-15
- [x] Revisar las acciones invocadas por `UserAccessCenter.tsx` y sus RPC: `pri_register_org_invited_user_atomic`, `pri_update_org_member_access_atomic`, `pri_set_org_member_active_atomic`, `pri_set_platform_admin_atomic` y `pri_set_profile_active_atomic`.
- [x] Corregir en la Edge Function la comprobación de permiso `users.manage` a `organization.manage`, que es la clave exigida por `private.assert_org_user_admin` y concedida al rol Owner en el piloto. Commit de desarrollo: `00ea35985954966f0ca6dcf77d138f4c62b5dd25`.
- [ ] Desplegar `manage-organization-users` en el proyecto Rafa: la consulta de Edge Functions devuelve una lista vacía; por tanto `supabase.functions.invoke("manage-organization-users")` no tiene destino desplegado.
- [ ] Aplicar, en orden y después de reconciliar el ledger, las migraciones de operaciones administrativas `20261213072637`, controles de plataforma `20261213072737`, guardas de transición `20261213072809`, endurecimiento de actor `20261213072834`, registro de invitaciones `20261213072924` y actualización atómica de rol/sucursales `20261214195700`. Ninguna aparece en el ledger actual del piloto (que termina en `20261212223411`).
- [x] Confirmar que existen pruebas SQL para actualización atómica de rol/sucursales (`tests/database/60_atomic_member_role_and_branch_access.sql`) y ciclo de invitación/suspensión/reactivación (`tests/database/64_invitation_membership_lifecycle.sql`); todavía no se ejecutaron contra una base aislada en esta auditoría.
- [ ] Añadir/ejecutar prueba de integración de la Edge Function con sesión real de Owner y Super Admin, más rechazos de Manager/Analyst/Employee, y verificar invitación por correo.
- **Seguridad:** no se desplegó la Edge Function ni se aplicó ninguna migración en Rafa durante esta auditoría. El código corregido está solo en la rama de desarrollo.
