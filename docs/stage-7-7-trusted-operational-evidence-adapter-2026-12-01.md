# Stage 7.7 — Approved operational evidence adapter

**Status:** implementation added; CI validation required before merge.  
**Scope:** authenticated, RLS-scoped loading of approved calendar and assortment batches into a normalized operational-evidence contract.  
**Non-goal:** sales coverage evaluation, forecast execution, AI capability registration, source authentication, or deployment.

## Trust boundary

The adapter reads only batches whose current database status is approved. It requires exactly one non-ambiguous approved calendar batch and one approved assortment batch that both cover the requested period.

For each batch it verifies:
- expected evidence kind and selected branch;
- approved state and passed database validation status;
- supported submission-contract version;
- valid SHA-256 format;
- submitter and reviewer identities are present and different;
- review timestamp and mandatory reason exist;
- an append-only approved event matches the batch digest and reviewer;
- the batch coverage contains the full requested period.

PostgREST queries use the authenticated Supabase client. Existing RLS policies enforce branch assignment and tenant isolation; the adapter never uses service-role credentials.

## Evidence normalization

- Calendar rows must contain exactly one explicit status per requested date. Only expected reporting days are emitted as operating dates; confirmed closures are retained separately.
- Assortment intervals are filtered to the requested product, clipped to the requested period, and checked for complete continuous coverage with no overlap or unknown days.
- A product ID from another branch yields no usable evidence under RLS and cannot produce a ready contract.
- Multiple overlapping approved batches are treated as ambiguous and fail closed.
- Superseded and revoked batches are not queried as approved evidence. A correction remains unavailable until its new version is approved.

The resulting contract is marked database_approved_immutable and includes batch IDs, source metadata, digests, submitter/reviewer provenance, and review reasons.

## Forecast safety

The adapter reports operational_evidence_ready=true only when both evidence streams pass validation. It deliberately returns forecast_eligible=false with sales_coverage_not_evaluated. Sales observations, inventory availability, historical coverage, and forecast backtesting remain separate gates.

This change does not call the forecast engine and does not register or activate a PRI AI capability. A database-approved source is not necessarily externally authenticated; a digest identifies asserted bytes but does not prove who created them.

## Tests

Python tests cover approved status, matching review events, self-approval rejection, branch and organization boundaries, supported contract version, missing/duplicate calendar dates, unknown calendar states, assortment gaps/overlaps, product scoping, and authenticated RLS query behavior.
