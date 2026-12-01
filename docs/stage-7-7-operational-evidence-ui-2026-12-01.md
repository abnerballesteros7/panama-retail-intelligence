# Stage 7.7 — Persistent operational evidence workflow

**Status:** implementation added; isolated CI validation required before merge.  
**Scope:** tenant-scoped calendar and assortment submission, immutable batches, review history, and permission-aware Streamlit UI.  
**Non-goal:** source authentication, forecast activation, original-file retention, or production deployment.

## User experience

The authenticated workspace exposes **Evidencia operativa** when the current principal has at least one branch-scoped evidence permission:

- Owner: read, submit, review.
- Manager: read and submit for assigned branches.
- Analyst: read only.
- Employee: no evidence access by default.

Owners and Managers can download CSV templates, select a coverage period, upload a calendar or assortment CSV, inspect normalized rows, and submit a valid batch for review. Calendar submissions require one explicit status per date. Assortment submissions require every SKU in the selected branch catalog to have complete, continuous, non-overlapping effective-dated intervals.

Users with read permission can inspect immutable batches, normalized assertions, source metadata, SHA-256 digest, status, and append-only review events. Authorized reviewers can approve, reject, or revoke with a mandatory reason. A submitter cannot review their own batch.

## Atomic submission and database boundary

The public submit_operational_evidence_batch RPC accepts normalized rows and creates the batch plus child assertions in one PostgreSQL transaction.

- The RPC is SECURITY INVOKER; it does not bypass RLS.
- Existing branch access and operational_evidence.submit permission are checked again in PostgreSQL.
- Calendar rows must cover every date in the declared period exactly once.
- Assortment rows must cover every product in the selected branch catalog continuously across the declared period.
- Composite foreign keys bind products to the selected branch.
- Any invalid child row rolls back the batch and its submission event; no incomplete pending batch remains.
- The database submission-contract version is assigned by the database function, not accepted from the browser.
- Review decisions are inserted as append-only events. Existing database triggers enforce actor identity, separation of duties, valid state transitions, and mandatory reasons.
- A correction may reference an approved batch in the same organization, branch, and evidence stream. The new version starts pending; the prior version becomes superseded and retains its approval and event history.

The Streamlit client uses the authenticated Supabase client only. It never uses service-role credentials.

## Data retention and trust

Original CSV bytes are not retained. PRI stores only normalized assertions, source category/reference, a sanitized filename for display, byte size, SHA-256 digest, validator version, submitter, timestamps, and review history.

A digest identifies exact bytes but does not authenticate the source. Structural validation does not establish source truth. A human review decision is recorded separately from forecast eligibility. Approved evidence is not automatically connected to PRI Intelligence in this change.

## Validation

The implementation adds:
- Python tests for role visibility, row mapping, source-row provenance, and self-review UI guards.
- PostgreSQL 17 + pgTAP tests for atomic success, rollback on incomplete calendar/assortment, branch and tenant authorization, product/branch integrity, role restrictions, and invoker security.
- CI loads the new migration after the persistence schema migration in an isolated database.

## Explicit non-goals

- No Supabase Principal access or live SQL execution.
- No production customer data or uploads.
- No original-file storage or public URLs.
- No automatic source authentication.
- No trusted evidence adapter or forecast activation.
- No changes to sales/POS import semantics.
- No deployment.
