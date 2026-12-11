# Lácteos Don Sergio — FoodTrace pilot readiness

## Purpose

Prepare an independent FoodTrace operating environment for a dairy manufacturer and distributor. This document is an implementation and go-live contract, not a claim that the module is already operational.

The Don Sergio Supabase project is separate from the Grupo David project. No records, credentials, customer data, products, or inventory are copied between them.

## Tenant and role model

- Don Sergio receives its own Supabase project, authentication users, organization, branches, and operational records.
- The Don Sergio organization owner will be Sergio, assigned the `owner` organization role after his account is invited and verified.
- PRI Super Admin access is provisioned separately in this Supabase project. The existing Super Admin account in the David project does not automatically exist in Don Sergio's independent Auth database.
- The Super Admin manages module entitlements; the Owner manages the company's authorized day-to-day operation.
- FoodTrace entitlement and role permissions are separate controls. Enabling FoodTrace does not grant every user access to every action.
- No owner invitation, credentials, production deployment, migration application, or data import is performed until the customer authorizes go-live and the necessary contact details/configuration are confirmed.

## FoodTrace operating workflow

1. **Master data**
   - Register ingredients, raw materials, packaging, work-in-process and finished products.
   - Register suppliers and customer/delivery destinations.
   - Define units of measure and item codes.
2. **Quality and shelf life**
   - Configure shelf-life rules only from values approved by Don Sergio's quality lead.
   - Capture production date, expiry date, storage requirements and quality status per lot.
   - Do not infer shelf life or claim regulatory compliance.
3. **Receiving**
   - Record supplier, supplier lot, internal lot, received quantity, unit, dates, documents and receiving checks.
   - Reject or quarantine lots when the quality workflow requires it.
4. **Production**
   - Configure recipes/BOM with version history and effective dates.
   - Create production orders and record actual input lots and consumed quantities.
   - Record output lots, actual yield, waste, deviations and responsible operator.
5. **Inventory and FEFO**
   - Keep a lot-level movement ledger as the source of truth.
   - Derive available balances from posted movements; do not let a form overwrite balances.
   - Suggest FEFO by approved expiry date and block expired, quarantined or insufficient lots at dispatch.
   - Record controlled adjustments with reason and actor.
6. **Dispatch and distribution**
   - Record customer/destination, dispatch document, date, finished-product lot and quantity.
   - Prevent dispatch above the lot's available balance.
7. **Traceability and recall**
   - Forward trace: finished lot -> production order -> consumed input lots -> suppliers.
   - Backward trace: source/input lot -> every production order and finished lot that consumed it -> every destination that received it.
   - Produce a trace report with quantities and timestamps; reconcile consumed, produced, wasted and dispatched quantities.
8. **Storage monitoring**
   - Record temperature/condition observations, location, timestamp, unit, responsible person and any corrective action.
   - Do not claim automatic sensor readings unless a real integration exists.

## Required security boundaries

- Every FoodTrace record is scoped to one organization.
- RLS must enforce active membership, organization access, module entitlement and action permission.
- The authenticated Supabase client is used for normal operations; never expose service-role credentials to the browser or tenant users.
- Production, receiving, dispatch and adjustment records are append-only or revision-tracked where appropriate.
- A tenant must never query another tenant's records by changing an ID in the UI or API.
- The Super Admin's entitlement changes must be audited with actor, old/new state and timestamp.

## Go-live checklist

### Platform engineering
- [x] Create a schema-only baseline and reproducible clean-install builder; the baseline has 19 tables, the static seed has 20 permission keys, and the builder selects the 33 migrations after the baseline plus the final PRI AI seed.
- [x] Generate an isolated Supabase CLI config for PostgreSQL 17 with no hosted project reference; the builder refuses to overwrite a non-empty output directory.
- [ ] Execute the generated bundle against a fresh local PostgreSQL/Supabase database and verify the complete migration history and final schema.
- [ ] Apply the verified PRI foundation bootstrap, then the organization-module and FoodTrace migrations, only after separate explicit deployment approval.
- [x] Complete a source-level FoodTrace schema/RLS and RPC security review; database execution and tenant-isolation proof remain pending.
- [x] Add organization-scoped module navigation and direct route guards.
- [x] Add server-side validation and transactional posting functions for receiving, production, dispatch and quality changes.
- [ ] Execute unit, PostgreSQL/pgTAP, RLS isolation, FEFO, over-dispatch, expiry and recall-path tests; test definitions are included but not yet green.
- [ ] Verify backups and restore procedure for the Don Sergio project.
- [ ] Deploy an isolated Don Sergio app configuration connected only to the Don Sergio project.
- [ ] Verify that Grupo David cannot see Don Sergio's modules or data, and vice versa.

### Customer configuration
- [ ] Confirm legal organization name, operating locations and authorized Owner contact.
- [ ] Invite Sergio and verify the Owner role and organization scope.
- [ ] Invite/authorize PRI Super Admin access separately in the Don Sergio Auth project.
- [ ] Import only customer-approved supplier, customer, item and opening-lot data.
- [ ] Have Don Sergio's quality lead approve shelf-life rules, storage limits, units and hold/release workflow.
- [ ] Validate one real receiving -> production -> finished lot -> dispatch -> trace-back scenario with the customer's team.
- [ ] Obtain explicit operational go-live approval.

## Current status at document creation

- Don Sergio Supabase project exists and is independent.
- Its public schema is currently empty; no migration or customer data has been applied.
- The production app expects a substantial PRI base schema and functions. Applying only the FoodTrace migration would not make the app usable; a clean baseline bootstrap is a prerequisite.
- The earlier lot/expiry-only draft is superseded by the FoodTrace implementation now being developed in PR #263; that implementation is not yet validated or production-ready.
- Organization entitlements and FoodTrace remain in draft PR #263 and have not been merged or deployed.
- No customer Owner account has been invited or created.
- No operational data has been imported.

## FoodTrace implementation added to the development branch

The current PR branch now contains an initial operational implementation:

- Organization-scoped master data for items, suppliers and customer destinations.
- Lot-level receiving, quality status history and an append-only quantity movement ledger.
- Versioned recipe/BOM records and production orders with actual lot consumption, output quantity and waste.
- Approved shelf-life rule registry with effective dates, calculation basis, approval reference, actor stamping, immutable approved parameters, non-overlapping active periods and an append-only history of creation/validity changes. Expiry suggestions use only customer-approved rules; PRI supplies no shelf-life values.
- Transactional private-schema implementations for receipt, production, dispatch and quality status changes, exposed through authenticated SECURITY INVOKER RPC adapters.
- FEFO validation for production inputs and customer dispatches; dispatch rejects expired, unreleased, quarantined or insufficient lots.
- Forward and backward lot lineage through production inputs, output lots and customer dispatches.
- FoodTrace navigation is gated by the organization entitlement and existing workspace access; branch-scoped RLS is enforced through the existing PRI branch-access helper.
- Manual storage-condition observations with actor and timestamp; no simulated sensor readings or assumed quality limits.
- A clean-install builder assembles the 19-table schema-only baseline, 20 static permission seeds, 33 subsequent migrations and the final PRI AI default into an isolated Supabase CLI workspace. It generates its own local-only config (PostgreSQL 17, no hosted project reference), disables optional SQL seed loading, refuses to overwrite non-empty output and does not connect to Supabase or include customer data.
- Static source checks confirmed the 19-table baseline, absence of top-level customer-data loads and psql directives, removal of broad anon/authenticated default ACLs and direct sequence grants, provisioning of pgcrypto and Supabase Vault, all 33 post-baseline migrations, the required Qwen/module/FoodTrace migrations and balanced dollar-quote delimiters.
- Seven builder unit tests are defined for ordering, local config, overwrite protection, malformed SQL delimiters, required extensions and unsafe ACL rejection. A literal-newline bug in three negative-test cases was found and corrected; the current test file has not yet been executed after that correction. A PostgreSQL 17 pgTAP suite with 24 assertions now checks FoodTrace RLS, entitlement wiring, SECURITY INVOKER RPCs and direct-write restrictions; the database test image applies the Qwen, module and FoodTrace migrations before running it.

Validation boundary: these changes are code in an unmerged draft PR. The generated clean-install bundle has not yet been executed against a local Supabase/PostgreSQL stack, and the new pgTAP suite has not produced a passing run. GitHub Actions runs on the latest commits still fail in 1–2 seconds before exposing any job steps or downloadable logs; the cause is unknown and no green validation is claimed. A malformed double-backslash continuation in the final pgTAP shell commands was found and corrected in the workflow, but the subsequent run failed in the same pre-step manner, so that correction has not yet been exercised by CI. No migration has been applied to any hosted project. Do not use this branch to manage real inventory until the clean-install chain and pgTAP suite pass and the customer acceptance scenario is complete.

## Go-live decision

A verbal "go" from the customer authorizes the agreed pilot scope, but production deployment, schema migration, user invitations and data import must each be executed against the confirmed Don Sergio project and reviewed before enabling live operations. No real inventory should be managed in PRI until the end-to-end acceptance scenario passes.
