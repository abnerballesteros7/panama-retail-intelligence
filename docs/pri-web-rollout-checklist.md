# PRI Web rollout checklist

Updated: 2026-12-15

This checklist tracks the React/Cloudflare rollout. A task is complete only after its code is merged, its database dependencies are applied in the intended environment, and the relevant build/integration tests pass. Draft PRs are not marked complete.

## Platform foundation

- [x] Retail Core and central inventory target architecture documented (PR #312).
- [x] Tenant role identity separated from platform Super Admin identity; onboarding and module entitlement guardrails merged (PR #319).
- [ ] Security-definer owner-organization RPC moved behind a SECURITY INVOKER adapter; pgTAP proof pending (PR #325).
- [ ] Super Admin UI no longer bypasses branch-scoped tenant permissions (PR #329).
- [ ] Review Supabase security advisories and enable leaked-password protection in Auth settings.
- [ ] Restore reliable CI runner allocation; all current Actions attempts end before runner assignment (runner_id=0, no steps).
- [ ] Run full TypeScript/Vite and PostgreSQL 17 + pgTAP suites after CI is available.

## Operational features

- [ ] POS transaction UI and branch-scoped permissions (PR #323).
- [ ] Atomic sale + inventory posting, idempotent tickets and inventory threshold alerts (PR #321).
- [ ] CSV product catalog import with SHA-256 file idempotency, durable row outcomes and reconciliation (PR #324).
- [ ] Complete inventory-only, price, daily-sales and individual-ticket import flows.
- [ ] Add XLSX parsing and mapping after the CSV contract is fully tested.
- [ ] Inventory screens: movement ledger, branch balances, thresholds, alert lifecycle and adjustments.
- [ ] Price history, barcode scan and product create/update flows.

## Data Center and integrations

- [ ] Unified Data Center tabs: Archivos, POS y ERP, Bases de datos, API y webhooks (PR #326).
- [ ] Branch-scoped connector request registry and role permissions (PR #326).
- [ ] Server-side credential vault and secret rotation; never collect or store secrets in the browser.
- [ ] Authenticated ingestion gateway, webhook HMAC verification, replay protection and rate limits.
- [ ] Versioned POS/ERP/database adapters, incremental cursors, retries and dead-letter handling.
- [ ] Reconciliation against source totals and stock balances before a connector can be marked active.

## Role and permission acceptance

| Role | Required acceptance |
|---|---|
| Super Admin | Global organizations, branches, entitlements, platform configuration and audit; no implicit tenant data access. |
| Owner | Full administration and operational permissions inside owned organization(s); manage users, roles, branches and integrations. |
| Manager | Branch-scoped operational writes, imports and integration requests; no global platform controls. |
| Analyst | Read-only catalog, inventory, prices, sales, reports, import history and integration registry; no operational writes. The separately scoped evaluation-artifact capability is append-only and does not grant commercial data edits. |
| Employee | Only assigned operational reads/actions; no role, user, integration or platform administration. |

- [ ] Execute pgTAP positive and negative cases for each role, organization and branch boundary.
- [ ] Confirm no tenant can read or mutate another tenant's rows.

### Super Admin
- [ ] Can create and suspend organizations and branches, manage platform entitlements, global configuration and audit.
- [ ] Cannot gain tenant sales/inventory access merely from the platform role.

### Owner
- [ ] Can bootstrap and administer the organization, branches, users, roles and modules.
- [ ] Can invite new accounts, attach existing accounts, edit access and remove only an organization membership without deleting the global Auth account (PR #330).
- [ ] Can create products, prices, inventory adjustments, imports, POS sales and integration requests within authorized branches.
- [ ] Can inspect audit and organization-level reporting.

### Manager
- [ ] Can manage assigned branches and operational users within delegated scope.
- [ ] Can create products, prices, inventory adjustments, imports, POS sales and integration requests only in assigned branches.
- [ ] Cannot access Super Admin controls or branches outside assignment.

### Analyst
- [ ] Can read catalog, inventory, prices, sales, reports, import history and integration registry in assigned scope.
- [ ] Cannot create products, change prices/stock, import files, post POS tickets or manage integrations.
- [ ] The separate evaluation-artifact capability is append-only and does not grant commercial data edits.

### Employee
- [ ] Can read assigned operational catalog, sales and inventory.
- [ ] Can post POS tickets through sales.create + inventory.sale_post; cannot perform manual inventory.update.
- [ ] Receives no user/role administration, imports, integration management or platform controls by default.

## FoodTrace and intelligence

- [ ] Integrate FoodTrace classifications with the shared Retail Core product catalog without duplicate product records (PR #328).
- [ ] Preserve lot movement ledger, expiry, quality status, production and dispatch traceability.
- [ ] Port the Streamlit FoodTrace workflows and test organization/branch isolation.
- [ ] Port PRI AI as read-only, Qwen-only and grounded exclusively in authorized live data.
- [ ] Port reports and dashboard KPIs.
- [ ] Public synthetic Demo Center isolated from Supabase Auth and tenant data (PR #327).

## Release and operations

- [ ] Browser QA across desktop/mobile and every role.
- [ ] Apply reviewed migrations to the intended Supabase environment only after isolated tests pass.
- [ ] Configure and verify production environment variables, Turnstile, domain and observability.
- [ ] Deploy Cloudflare Worker only after CI, DB migrations, smoke tests and rollback plan are ready.
- [ ] Post-deploy smoke test: login, recovery, branch scope, product, import, POS, FoodTrace, reports and PRI AI.

## Safety gates

- Production user/profile deletion, tenant data cleanup, destructive schema changes and bulk inventory corrections require a separately identified target and backup/recovery plan.
- A connector request is not a live connection. A connector is active only after server-side authentication, schema mapping, idempotent sync and reconciliation pass.
- Synthetic demo data must never be mixed with tenant or customer data.
