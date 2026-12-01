# Stage 7.7 — Durable operational evidence persistence and review design

**Status:** architecture proposal only; no schema migration or runtime implementation.
**Scope:** versioned branch operating calendar and branch/product assortment evidence.
**Safety boundary:** no Supabase Principal access, production data, SQL execution, migration, RLS change, or deployment.

## 1. Objective

Move from in-memory CSV preview to durable, auditable evidence without allowing an uploader, CSV field, LLM, or client-supplied identifier to grant trust or tenant access.

Keep three outcomes separate:
1. Structural validation: format, rows, dates, SKU membership, continuity, and contradictions.
2. Source/review validation: source identity and coverage are documented and an authorized reviewer accepts one immutable version.
3. Forecast eligibility: the approved version is complete for the requested branch/product/period and passes existing sales-coverage gates.

Never collapse these into a user-controlled complete/trusted boolean.

## 2. Proposed logical model (not executable SQL)

Exact table names, columns, key types, constraints, and storage choices require schema review against current migrations before implementation.

### A. operational_evidence_batches

One immutable submitted file/import attempt, bound server-side to one organization and branch.

Candidate attributes:
- primary key;
- organization_id and supermarket_id (branch);
- evidence kind: branch_calendar or product_assortment;
- source kind and human-readable source reference;
- source coverage start/end;
- original filename as display metadata only;
- SHA-256 content digest and byte size;
- private storage object key, if original file is retained;
- submitter user ID and server timestamp;
- structural validation status and validator version;
- review status: pending, approved, rejected, superseded, or revoked;
- reviewer, review timestamp, decision reason;
- optional supersedes_batch_id for a correction/version chain.

Resolve organization and branch from the verified principal and selected authorized branch on the server. Never accept them from CSV content or trust hidden form fields.

A batch is immutable after submission. A correction creates a new batch linked to the prior version; it does not overwrite prior files, normalized rows, decisions, or audit history.

### B. branch_operating_calendar_evidence

Normalized date-level assertions associated with a batch:
- organization and branch tenant keys;
- batch/version reference;
- business date;
- status: expected_reporting_day or confirmed_closed;
- source reference and row provenance.

Unknown calendar dates remain unknown. They are not silently converted to closures or zero sales.

### C. branch_product_assortment_evidence

Normalized effective-dated branch/product assertions associated with a batch:
- organization and branch tenant keys;
- batch/version reference;
- product ID resolved against the authorized branch catalog;
- status: assorted or not_assorted;
- effective start/end dates under one documented persisted interval convention;
- source reference and row provenance.

The server resolves every SKU to a product in the selected branch. Uploads cannot create products or attach products from another branch. Historical assortment is branch-specific and is not derived from current products.is_active.

### D. Review/audit history

Reuse the existing PRI audit architecture only if it can safely provide the required immutable events; otherwise design a dedicated append-only review-event entity.

Events include submission, validation pass/failure, approval/rejection, supersession/correction, revocation, actor, timestamp, tenant scope, reason, and exact batch/version reference.

The audit actor must come from the authenticated session, not the client.

## 3. State machine and allowed transitions

| Current state | Action | Next state | Guard |
|---|---|---|---|
| submitted | structural validation passes | pending review | server validates exact content digest |
| submitted | structural validation fails | rejected | retain validation result; never forecast-eligible |
| pending review | approve | approved | reviewer permission, source/coverage checks, exact version |
| pending review | reject | rejected | reviewer permission and reason |
| approved | correction submitted | superseded | new version linked; old approval retained historically |
| approved | invalidate/revoke | revoked | authorized action and mandatory reason |

A review decision applies only to the exact immutable batch digest and validator version reviewed. A changed file is a new submission and requires new review.

No state transition may be requested by changing CSV columns or directly setting status in the browser. Every transition is a server-side operation with authorization and audit.

## 4. Authorization and separation of duties

- Derive auth.uid(), organization membership, branch scope, and permissions server-side.
- Enforce tenant isolation with composite tenant keys and RLS; hiding Streamlit navigation is not authorization.
- Submission requires a branch-scoped operational-evidence permission.
- Approval/rejection requires a distinct review permission. Do not silently equate branches.manage with approval authority.
- Decide whether submitters may approve their own batches. Recommended default: prohibit self-approval for higher-trust evidence. If small customers need a single-person workflow, define a separately audited exception.
- Super Admin support access is separate from normal customer workflow and must be explicitly authorized and audited.
- Recheck authorization on every read, download, review, correction, and forecast use.
- No customer-facing operation uses service_role or an RLS bypass.

Permission keys and default Owner/Manager role grants are not finalized. Map them against existing permissions, role_permissions, has_permission, and branch authorization contracts before migration.

## 5. RLS, relational integrity, and constraints

Prove these invariants in isolated PostgreSQL 17 + pgTAP before SQL implementation:

1. Every batch organization and branch agree with the referenced branch's organization.
2. Every assortment product belongs to the same branch/tenant as its evidence row.
3. A batch cannot contain both calendar and assortment payloads.
4. Date rows are unique per batch/branch/date.
5. Assortment intervals for the same product/version do not overlap; continuity and full coverage are validated server-side.
6. Review actor, submitter, and tenant identifiers cannot be spoofed.
7. Only authorized tenant members can read or submit within their scope.
8. Only authorized reviewers can approve/reject.
9. Approved evidence cannot be edited in place.
10. Cross-tenant inserts, reads, updates, deletes, and foreign-key substitutions are rejected.
11. Corrections do not mutate previously approved versions.
12. RLS policies do not recurse through organization_members; authorization helpers are safe and tested.

Use composite foreign keys where needed to bind organization/branch and branch/product consistently with existing schema conventions. Define grants, RLS policies, indexes, retention, and rollback together.

## 6. File storage and privacy

If original CSV retention is required:
- use a private storage bucket, never a public URL;
- generate object keys server-side from opaque IDs;
- enforce tenant authorization on upload, read, and download;
- store content digest and byte size in the batch record;
- impose file-size, MIME/content parsing, and retention limits;
- minimize signed URL lifetime;
- define deletion and legal-retention behavior before launch.

If private Storage RLS cannot be proven, retain normalized evidence plus digest and source metadata for the first release, and document that the original file is not retrievable. Do not weaken bucket privacy to simplify the UI.

## 7. Trusted evidence adapter

A server-side adapter may construct the existing calendar/assortment contract only from approved, non-revoked immutable batches, verified branch/product scope, complete source coverage, and non-conflicting assertions.

It must emit provenance distinguishing database-approved evidence from caller-supplied unverified evidence. Do not silently change current pure-Python trust semantics.

Forecast execution must fail closed when approved evidence is absent, incomplete, conflicting, or sales coverage is missing/stockout-censored. No forecast capability is registered by this design.

## 8. Migration and delivery plan

1. Review current migrations and table conventions from GitHub; identify exact branch/product keys, RLS helpers, audit behavior, and grants.
2. Finalize permission keys and reviewer/self-approval policy.
3. Produce exact migration design, RLS policy matrix, grants, indexes, rollback, and storage policy.
4. Implement only after review; test on isolated PostgreSQL 17 + pgTAP first.
5. Add adversarial tenant-isolation, approval-state, immutable-version, and correction-chain tests.
6. Build authenticated submission/review UI and server-side operations.
7. Add trusted evidence adapter; keep forecast capability disabled until acceptance tests pass.

No migration may run against Supabase Principal. A separate isolated staging environment requires explicit approval before creation or use.

## 9. Explicit non-goals

- No production schema/data changes.
- No Supabase Principal access or credentials.
- No live customer uploads, storage objects, or writes.
- No automatic approval or inferred calendar/assortment.
- No forecast activation.
- No changes to sales/POS import semantics.
- No claim of commercial forecast accuracy.
- No deployment.
