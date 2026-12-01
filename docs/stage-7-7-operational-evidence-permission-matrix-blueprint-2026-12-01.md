# Stage 7.7 — Operational evidence permission matrix and persistence implementation blueprint

**Status:** approved planning baseline for implementation design; documentation only.
**Reviewed main commit:** f10950fd78941a4ab4f57b52a191418e135241aa.
**Scope:** branch operating-calendar and product-assortment evidence.
**Safety boundary:** no migration, SQL execution, Supabase Principal access, production data, staging, storage object, or deployment.

## 1. Decisions adopted for the first implementation

This document turns the proposed permission model into a concrete baseline. It is deliberately conservative: evidence may influence forecast eligibility, so upload permission must not imply approval authority.

1. Evidence is scoped to exactly one organization and one branch.
2. The default role grants are defined below. Custom roles may receive these permissions only through the existing role-management workflow.
3. A submitter may never approve or reject their own batch.
4. Original CSV files are **not retained in the first persistence release**. Persist normalized assertions, source metadata, byte size, SHA-256 digest, and validator version. The digest detects later content mismatch; it does not authenticate the source.
5. A correction creates a new immutable batch/version. Approved history is never overwritten.
6. One authorized reviewer is sufficient, provided the reviewer is not the submitter. No two-person approval quorum is required in this first release.
7. Revoke is a reason-required, audited state transition; it does not delete the batch or its history.
8. No retention duration is invented here. A documented tenant offboarding/retention schedule must be decided before production launch.
9. Super Admin support access is exceptional and separately audited; it is not a shortcut around normal tenant review or self-approval.

## 2. Permission catalogue

Add these exact keys to `public.permissions`:

| Permission key | Meaning |
|---|---|
| `operational_evidence.read` | Read evidence batches, normalized assertions, and review outcomes within authorized branch scope |
| `operational_evidence.submit` | Submit a new immutable evidence batch for an authorized branch |
| `operational_evidence.review` | Approve or reject another user's pending batch; revoke an approved batch with a mandatory reason |

Do not reuse `branches.manage`, `imports.create`, or `reports.read` as evidence approval authority. Existing permissions keep their current meaning.

## 3. Default role matrix

| Role | Read | Submit | Review | Notes |
|---|---:|---:|---:|---|
| Owner | Yes | Yes | Yes, except own batches | Organization-wide branch scope follows existing Owner authorization semantics |
| Manager | Yes | Yes | No | Assigned branches only |
| Analyst | Yes | No | No | Assigned branches only; read-only evidence |
| Employee | No | No | No | No evidence access by default |
| Super Admin | Exceptional support path | No routine tenant submission | Exceptional, audited intervention only | Must record actor, target tenant/branch, reason, and action |

Important constraints:

- Owner review permission is useful only for batches submitted by a different user. If the only Owner submits a batch, it remains pending until another authorized Owner reviews it or an explicitly audited Super Admin support intervention is used. There is no silent self-approval exception.
- A Manager cannot approve evidence in the default matrix, even if they submitted it.
- The submitter identity is always derived from `auth.uid()`; it is never accepted from CSV fields, form state, or a client-supplied argument.
- The reviewer identity is also derived from `auth.uid()`.
- Inactive profiles, memberships, organizations, branches, or branch assignments lose access immediately through the existing authorization helpers.
- Custom roles may be granted one or more of the three permissions. RLS and state-transition guards still enforce self-approval prohibition and tenant scope.

## 4. Permission seeding and backfill

The current default-role trigger grants Owner all permissions present when an organization is created, while Manager, Analyst, and Employee use explicit permission lists. Adding keys alone is therefore insufficient.

The future migration must:

1. Insert the three permission catalogue rows idempotently.
2. Backfill Owner with read, submit, and review for every existing organization.
3. Backfill Manager with read and submit for every existing organization.
4. Backfill Analyst with read for every existing organization.
5. Leave Employee without these permissions.
6. Update the default-role creation function/trigger so newly created organizations receive the same matrix.
7. Avoid granting the new permissions to unrelated custom roles.
8. Test both existing organizations and organizations created after the migration.
9. Preserve role IDs and existing role assignments; do not recreate roles or change membership ownership.

Because system roles are not editable through the Owner role UI, these default grants must be migration-managed. Use idempotent inserts/upserts against the actual unique constraints confirmed in the migration chain.

## 5. Proposed relational model

Exact column types and constraint names must be reconciled against the current schema snapshot and migrations before writing executable SQL.

### A. `operational_evidence_batches`

One submitted version/attempt, one evidence kind, one organization, and one branch.

Required data:

- primary key;
- `organization_id`, `supermarket_id`;
- `evidence_kind`: `branch_calendar` or `product_assortment`;
- source category/reference and declared coverage start/end;
- display-only original filename (never a storage path);
- SHA-256 digest and byte size;
- submitter user ID and server timestamp;
- structural validation status and validator version;
- review state: `pending`, `approved`, `rejected`, `superseded`, or `revoked`;
- reviewer user ID, review timestamp, and mandatory decision reason where applicable;
- optional self-reference to the prior batch/version;
- created timestamp.

The server resolves the organization and branch from the authenticated principal and an authorized branch selection. CSV content never chooses a tenant, branch, or product ID.

### B. `branch_operating_calendar_evidence`

Normalized calendar assertions linked to one calendar batch:

- tenant keys and batch reference;
- business date;
- status `expected_reporting_day` or `confirmed_closed`;
- source reference and row provenance.

Unknown dates remain unknown; they are not converted to closures or zero sales.

### C. `branch_product_assortment_evidence`

Normalized assortment assertions linked to one assortment batch:

- tenant keys and batch reference;
- product ID resolved server-side from the selected branch catalog;
- status `assorted` or `not_assorted`;
- effective start/end dates using one documented inclusive interval convention;
- source reference and row provenance.

An uploaded SKU cannot create a product or reference a product from another branch.

### D. `operational_evidence_review_events`

Append-only, tenant-scoped event history:

- tenant keys, batch reference, event type;
- actor user ID derived server-side;
- server timestamp;
- reason and structured metadata;
- exact batch digest/version reviewed.

Events cover submission, validation pass/failure, approval, rejection, supersession, and revocation. Normal tenant users must not update or delete events. This is separate from global `audit_logs`, which remains Super Admin-only in the reviewed schema snapshot.

## 6. Relational integrity requirements

Before migration, verify exact unique keys and data types, then implement constraints equivalent to:

1. A composite branch key proves `(supermarket_id, organization_id)` belongs to one row in `public."Supermarkets"`.
2. Every batch references that composite branch/organization key.
3. A composite product key proves each assortment product belongs to the same `supermarket_id`.
4. Each child assertion references a batch with the same branch and organization.
5. A batch's evidence kind matches its child table; a calendar batch cannot receive assortment rows and vice versa.
6. Calendar dates are unique within a batch.
7. Assortment intervals for a product/version cannot overlap; full coverage and continuity remain validated by trusted server-side validation.
8. Corrections reference a prior batch from the same tenant, branch, and evidence kind.
9. A batch cannot supersede itself or create a cycle in the version chain.
10. Digest format, byte size, date range, state values, and required reasons have database checks where practical.

Do not assume a simple foreign key on `product_id` is sufficient for tenant integrity.

## 7. RLS, grants, and write path

- Enable RLS on all four new tables.
- Use existing `private.has_permission(supermarket_id, permission_key)`, `private.has_org_permission`, and `private.is_super_admin()` only where their current semantics match the operation.
- Do not write policies that query `organization_members` recursively. Avoid the previously observed policy-recursion failure.
- Tenant SELECT is allowed only with `operational_evidence.read` and valid branch scope.
- Submission is allowed only with `operational_evidence.submit`, active branch scope, and server-derived actor/tenant values.
- Review is allowed only with `operational_evidence.review`, pending state, same tenant/branch, and `reviewer_id <> submitter_id`.
- Revoke requires review permission and a nonblank reason.
- Do not grant authenticated users direct UPDATE or DELETE on immutable batch payloads or review events.
- Prefer narrowly scoped server-side database functions for submit/review/revoke transitions. Functions must derive `auth.uid()`, use an empty `search_path`, schema-qualify objects, validate all state transitions, and have explicit EXECUTE grants.
- Authenticated clients must not use `service_role` or an RLS bypass.
- New tables need explicit grants because the repository hardens default table privileges.
- Storage is out of scope for this first release; no public bucket or retained original CSV.

## 8. State machine

| Current state | Operation | Next state | Required guard |
|---|---|---|---|
| New submission | Validation succeeds | pending | Authenticated submitter; authorized branch; digest computed server-side |
| New submission | Validation fails | rejected | Persist failure metadata only if safe; never forecast-eligible |
| pending | Approve | approved | Reviewer permission; reviewer differs from submitter; exact immutable version; reason/decision recorded |
| pending | Reject | rejected | Reviewer permission; reviewer differs from submitter; nonblank reason |
| approved | Corrected version submitted | superseded | New version linked; prior approval retained in history |
| approved | Revoke | revoked | Reviewer permission or audited Super Admin intervention; mandatory reason |

Only approved, non-revoked evidence may be consumed by the trusted evidence adapter. Superseded, rejected, pending, or revoked evidence must fail closed.

## 9. PostgreSQL 17 + pgTAP acceptance matrix

The database test suite must cover at least:

**Permissions**
- Exact permission catalogue rows exist.
- Existing Owner/Manager/Analyst/Employee roles receive the stated grants.
- Newly created organizations receive the same grants.
- Custom roles receive no implicit grants.
- Inactive users/memberships/organizations/branches lose access.

**Tenant isolation**
- Authorized branch reads succeed.
- Unassigned branch reads fail.
- Cross-organization and cross-branch batch inserts fail.
- Assortment product from another branch fails even when its SKU is known.
- Child rows cannot be attached to a batch in another tenant.
- Forged organization, branch, submitter, or reviewer values fail.

**Workflow and immutability**
- Manager and Analyst cannot review.
- Owner can review another user's pending batch.
- Submitter cannot approve or reject their own batch.
- Single-Owner self-submission remains pending.
- Approval/rejection/revocation require valid state and reason as applicable.
- Direct batch payload UPDATE/DELETE is denied.
- Review-event UPDATE/DELETE is denied.
- Correction creates a new version and does not alter the old approved digest or events.
- Revoked/superseded/rejected/pending evidence is never forecast-eligible.

**RLS and grants**
- RLS enabled on every table.
- No anon access.
- Explicit authenticated grants only.
- No service-role use in customer paths.
- Policies do not recurse through `organization_members`.
- Functions have safe search paths, schema-qualified references, and explicit EXECUTE grants.
- Indexes support tenant/branch, batch, status, date, and product lookup patterns.

The suite must include adversarial tests under `authenticated` role with distinct users and at least two organizations, not only owner-context happy paths.

## 10. Rollout sequence and non-goals

1. Review this blueprint against the current exact schema and resolve any key/type mismatch.
2. Implement permission catalogue, backfill, and default-role trigger updates.
3. Implement tables, constraints, indexes, grants, RLS, and transition functions.
4. Add pgTAP coverage and run the complete PostgreSQL 17 suite in CI.
5. Build persistent submission/review UI using authenticated server-side operations.
6. Build the trusted evidence adapter for approved, non-revoked batches.
7. Keep forecast capability disabled until all acceptance checks pass.

This PR is documentation only. It does not create migrations or modify runtime behavior. No Supabase Principal access, SQL execution, production writes, staging creation, file storage, or deployment is authorized by this blueprint.
