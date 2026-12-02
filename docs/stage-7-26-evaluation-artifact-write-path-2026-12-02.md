# Stage 7.26 — Safe evaluation-artifact write path

**Status:** complete and hosted-verified on 2026-12-02. PR #104 merged (`d45909b434d959b1b68b128892bd224be4074e7d`); CI runs #536, #537 and #538 passed. Hosted migration recorded as `20261202035100_intelligence_evaluation_artifact_write_rpc`.

## Objective

Provide a narrow, authenticated write path for forecast evaluation artifacts in the existing tenant-scoped table. This milestone does not integrate the writer with the dashboard, PRI AI Core or the conversational interface.

## Authorization boundary

The public PostgREST function `public.persist_intelligence_evaluation_artifact` is `SECURITY INVOKER`. It delegates to `private.persist_intelligence_evaluation_artifact`, the only new privileged implementation.

The private function:

1. Requires a non-null `auth.uid()`.
2. Rejects Super Admin for customer analytical data, consistent with the existing artifact read policy.
3. Re-checks `private.can_access_supermarket` and `private.has_permission` for the requested branch.
4. Requires `intelligence.evaluations.write`.
5. Resolves `organization_id` from the active branch record.
6. Resolves `created_by` from `auth.uid()`.
7. Verifies that the product belongs to the same branch and stores an explicit nullable product foreign key for compatibility with legacy artifacts.
8. Validates the artifact envelope, provenance identifier formats, selected model, horizon and metric contract before inserting.

The database does not accept organization or actor identifiers from the caller. New writes store product_id with a composite foreign key to the same branch. Authenticated users retain no direct INSERT, UPDATE or DELETE grant on the artifact table. The existing append-only trigger remains active.

## Role assignment

The new `intelligence.evaluations.write` permission is assigned to system Owner, Manager and Analyst roles. Employee does not receive it. The existing role-creation trigger is extended so newly created system roles receive the same assignment; no additional trigger is introduced.

## Idempotency

A unique index on `(supermarket_id, artifact_fingerprint)` prevents duplicate artifacts for the same branch. Repeating an identical write returns the existing artifact ID. Reusing the same fingerprint with different payload, metrics, model or horizon is rejected.

## Python boundary

`src/pri_intelligence/persistence.py` accepts the already-authenticated Supabase client, branch/product identifiers and the deterministic forecast result. It:

- Requires the branch and product IDs to match the result.
- Persists only the current experimental baseline contract.
- Extracts the selected model's final-holdout metrics.
- Builds the existing provenance envelope.
- Calls the authenticated RPC.
- Does not create a service-role client or accept `organization_id` / `created_by` overrides.

## Tests prepared

- Python unit tests cover valid RPC arguments, explicit provenance, branch/product mismatch, unsupported status/model/horizon, malformed metrics, forged tenant/actor arguments, RPC errors and invalid responses.
- pgTAP covers permission assignment, public/private function ACLs, invoker/definer posture, Owner/Manager/Analyst writes, Employee denial, cross-tenant denial, Super Admin exclusion, product/branch consistency, derived tenant/actor values, malformed artifacts, idempotency, fingerprint conflicts, read isolation and append-only behavior.
- The PostgreSQL test image and GitHub Actions workflow include the new migration and pgTAP file. CI runs #536 and #537 passed.

## Explicit limitations

- The hosted migration is applied and verified.
- No production evaluation artifact has been written; the hosted table remains empty.
- The persistence adapter is not yet called by the forecast pipeline, dashboard or PRI AI Core.
- Caller-supplied execution identifiers are format-checked but not independently authenticated.
- The artifact fingerprint is an integrity identifier, not a digital signature or build attestation.
- Forecasts remain experimental and are not approved for commercial predictions.

## Acceptance gate

Acceptance completed: Python tests, PostgreSQL 17 image build and pgTAP suite passed in CI; PR #104 merged; hosted migration, RPC grants, RLS, product FK and append-only trigger verified; hosted transaction tests confirmed Owner/Manager/Analyst writes, Employee and Super Admin denial, cross-tenant denial, idempotency and rollback. The next milestone is pipeline/PRI AI Core integration, not further work on this write-path migration.
