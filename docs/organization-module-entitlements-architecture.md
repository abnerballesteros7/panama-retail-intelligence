# PRI organization module entitlements

## Decision

PRI remains one product and one codebase. Each customer deployment connects to its own Supabase project/database. Within a database, modules are enabled per organization. The module entitlement is separate from role permissions: entitlements decide whether a product capability is part of the organization's workspace; role permissions decide which users may perform which actions inside that capability.

## Non-negotiable isolation

- Grupo David and Lácteos Don Sergio remain on separate Supabase projects, with separate Auth users, data, and credentials.
- A deployment must use only the Supabase project configured for that deployment.
- No cross-project database links, shared tenant data, or automatic data copying.
- Module configuration in one Supabase project cannot affect another project.
- No production migration, merge, deployment, credential rotation, or paid service is authorized by this design note.

## Module catalogue

Initial module keys:

| Key | Label | Default for new organizations | Notes |
|---|---|---:|---|
| retail_core | PRI Retail | enabled | Existing sales, inventory, products, imports, prices, reports |
| foodtrace | PRI FoodTrace | disabled | Raw materials, lots, production, FEFO dispatch, traceability and recall workflows |
| pri_intelligence | PRI Intelligence | disabled until separately authorized | AI access remains subject to existing security, consent, and provider-processing controls |

Module entitlement is not equivalent to a user permission. A user needs both an enabled organization module and the relevant branch/organization permission.

## Resolution and fail-closed behavior

- Resolve enabled modules from the authenticated Supabase session and selected organization scope; never trust Streamlit session state or client-supplied organization IDs as authorization.
- If entitlement data cannot be loaded, a module is not available.
- When a workspace spans multiple organizations, show a module only if it is enabled for every organization in the current scope, or require the user to select one organization before entering that module.
- Direct page dispatch must repeat the entitlement check; hiding a sidebar item is not an authorization boundary.
- Database tables/functions for each module must have RLS and server-side permission checks. Entitlements do not replace RLS.

## Administrative control

- Super Admin manages module entitlements. Customer Owner cannot self-enable paid or restricted modules.
- Changes are audited with actor, organization, module key, old/new state, and timestamp.
- New organizations receive only the baseline modules defined by the product policy; FoodTrace is explicitly enabled for the Don Sergio pilot after the organization is provisioned.
- Existing organizations retain current behavior during rollout. The migration must not silently remove current pages or permissions.

## FoodTrace scope

FoodTrace is a distinct workspace module, not a modification to the existing retail inventory page. Its operational model must cover supplier/raw-material lots, production orders and recipes, input-to-output lot genealogy, yield and waste, finished-product shelf life configured by the customer, FEFO allocation, dispatch/customer traceability, recall queries, and storage/temperature records where entered or integrated. No shelf-life, regulatory compliance, or sensor readings may be fabricated.

The existing draft PR #262 is not suitable to merge as-is: it adds a partial lot table/UI to retail inventory, has no production genealogy or dispatch decrement, and is untested. Keep it paused and rework FoodTrace as its own module.

## Delivery sequence

1. Add organization-scoped module entitlements and server-side guards while preserving existing retail behavior.
2. Add Super Admin entitlement management and audit coverage.
3. Build FoodTrace data model and workflows as a separate module.
4. Apply migrations only to the independent Don Sergio Supabase project after SQL review and explicit authorization.
5. Configure and deploy an independent Don Sergio app instance only after separate deployment approval.
6. Validate that David sees no FoodTrace navigation or direct access unless explicitly enabled, and that Don Sergio's project contains no David data.

## Required validation

- Existing workspace navigation tests remain green.
- Entitlement enabled/disabled/missing/error cases are tested.
- Mixed-organization selection cannot leak modules.
- Direct page access and module mutations fail closed when entitlement or permission is absent.
- RLS tests prove tenant isolation.
- FoodTrace tests cover lot balance integrity, FEFO, upstream/downstream genealogy, recall traceability, and concurrency/idempotency.
