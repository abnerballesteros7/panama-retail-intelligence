# Stage 7.7 — Trusted operational evidence and source-of-truth design

**Status:** design proposal; no persistence or production integration.
**Scope:** branch operating calendars and branch/product assortment history required by forecast coverage.
**Decision:** preserve the existing pure-Python contracts; define the operational evidence boundary before designing database changes.

## 1. Why this design is required

The calendar/assortment contract and forecast integration now exist, but their caller-supplied evidence is explicitly marked `caller_supplied_not_verified`. A completeness flag is an assertion, not proof. Connecting arbitrary CSV values or current product flags directly to the forecast would turn unknown history into false certainty.

The design must distinguish four facts:

1. A branch was expected to report sales on a date.
2. A branch was closed or not expected to report.
3. A product was ranged by that branch on a date.
4. The sales observation for an expected, ranged product/date was received and reconciled.

These facts must remain independently traceable.

## 2. Source-of-truth hierarchy

Use the strongest available source for each fact, with explicit provenance. Do not silently blend conflicting sources.

### Branch operating calendar

Preferred evidence, in order:

1. Versioned operating schedule approved by an authorized organization/branch operator, with effective dates.
2. Operational/POS close or day-close records that explicitly identify business dates and reporting status.
3. Controlled CSV import reviewed and approved by an authorized operator, including source period and completeness attestation.
4. Manual exception for a closure or exceptional operating day, recorded as a separate correction with reason and actor.

A recurring weekday pattern may be stored as an explicitly approved schedule rule in a future design, but the system must expand it into explicit dates for the requested period and preserve the rule version. Never infer weekdays, weekends, public holidays, or opening hours from country defaults.

Calendar states should distinguish at minimum:
- `expected_reporting_day`
- `confirmed_closed`
- `unknown_calendar`

A confirmed closure is not a zero-sales day. An expected reporting day with no sales observation remains missing evidence.

### Branch/product assortment lifecycle

Preferred evidence, in order:

1. Effective-dated assortment/ranging events from an authoritative merchandising or ERP source.
2. Approved branch assortment changes recorded by an authorized operator.
3. Controlled CSV import reviewed and approved with source identity, effective date range, and completeness attestation.
4. Manual correction event with reason and actor.

Model assortment as branch-specific, not merely global product status. A product may be active in the global catalog but not ranged at a particular branch.

Minimum semantic states:
- `assorted`
- `not_assorted`
- `unknown_assortment`

Do not derive historical assortment from current `products.is_active`, `created_at`, current inventory, or first observed sale. A first sale proves presence no earlier than that observation; it does not prove the launch date.

## 3. Effective dates, corrections, and auditability

- Business dates use Panama local calendar semantics (`America/Panama`); daily sales dates remain dates, not timestamps.
- Effective intervals should have one documented convention. Recommended: inclusive `effective_from`, exclusive `effective_to` to avoid adjacent-period overlap ambiguity in persisted events. The current pure-Python contract uses inclusive ranges; an adapter must convert explicitly rather than silently changing its contract.
- Every source assertion should record source type/identifier, source period, imported/observed timestamp, actor or integration identity, branch scope, and evidence version/hash where applicable.
- Corrections should be append-only or versioned: retain the previous assertion, record the replacement, reason, actor, and correction timestamp. Do not erase the historical audit trail.
- Conflicting sources should produce a review-required state. Do not resolve conflict by choosing whichever source produces a forecast.
- A late-arriving sales file or correction must not silently rewrite the calendar or assortment evidence.

## 4. Completeness and trust validation

A source can be marked complete only when a documented validation process establishes all of the following:

1. The source explicitly covers the full requested interval.
2. The branch and product scope match the authenticated, authorized scope.
3. Every expected reporting date is classified; closures are explicit rather than omitted without explanation.
4. Assortment history covers the full relevant interval, including explicit not-assorted periods where known.
5. Duplicate, overlapping, contradictory, out-of-scope, and malformed intervals have been rejected or resolved.
6. The source identity and version are retained, and an authorized actor or trusted integration attests to the import.

A CSV uploader must not gain authority to set a trusted `complete=true` flag merely by including a column in the file. Completeness is computed by a server-side validation/review workflow and tied to the exact evidence version. The existing pure-Python builder remains a normalization/contract layer, not a trust authority.

## 5. Tenant authorization boundary

- Resolve organization, branch, and product access from the authenticated principal on the server.
- Never accept an LLM-provided branch or organization identifier as authorization.
- Verify that the product belongs to the authorized branch context before accepting assortment events.
- Use the authenticated Supabase client and RLS for ordinary customer operations; do not introduce service-role bypass for customer imports or forecasts.
- Super Admin support actions, if required later, must be explicit, audited, and separated from normal customer workflows.
- Revalidate authorization when reading evidence for a forecast, not only when the evidence was imported.

## 6. Relationship to existing PRI data paths

- `daily_sales` remains the candidate daily time-series source; its missing rows are not zero.
- POS `sales`/`sale_items` remain a separate source until reconciliation rules are designed and validated. Do not add them to `daily_sales` totals without deduplication and reconciliation.
- `inventory` is a current snapshot. `inventory_movements` only supports periods for which capture is known to have been active; neither establishes historical stock availability before then.
- `products.is_active` is current catalog state, not historical branch assortment.
- Existing daily-sales CSV behavior is insert-only and the UI says existing records are not overwritten. File-level import idempotency does not define row-level correction/re-import semantics. Do not change this behavior until correction policy, duplicate handling, atomicity, and audit requirements are specified.

## 7. Proposed future persistence concepts — not approved migrations

Potential logical records, subject to schema/RLS review:

- Branch calendar versions and explicit date classifications.
- Branch/product assortment events or effective-dated intervals.
- Evidence source/version metadata and completeness review.
- Supersession/correction links and immutable audit events.

Any implementation must define tenant keys, composite foreign keys, uniqueness, effective-date constraints, RLS policies, grants, indexes, retention, and migration rollback before SQL is written. A separate isolated PostgreSQL/Supabase environment is required for schema and policy validation.

## 8. Forecast eligibility rule

A forecast may proceed only when:
- The branch calendar is complete for the requested period.
- The branch/product assortment history is complete for the relevant period.
- Every expected operating date is classified as open/reporting or explicitly closed.
- Every open/reporting date has a known assortment state.
- Sales coverage distinguishes observed sales, confirmed zero, missing observation, and possible stockout.
- The usable series meets the existing minimum history and continuity gates.
- The evidence is authorized, versioned, and traceable.

Closed dates and not-assorted dates are excluded from demand observations; they are not imputed as zero. Missing observations and possible stockouts continue to block or censor the affected evidence according to the existing coverage contract.

## 9. Delivery sequence

1. Approve source semantics and correction policy.
2. Define CSV templates and validation/review UX without granting trust to uploader-supplied flags.
3. Design tenant-safe schema and RLS in an isolated database.
4. Implement append-only/versioned persistence and audit tests.
5. Build a trusted evidence adapter that emits the existing calendar/assortment contract.
6. Add authorized forecast capability integration only after source trust and tenant scope are proven.
7. Validate with synthetic fixtures first, then an explicitly approved isolated pilot dataset.

## 10. Explicit non-goals and safety

- No Supabase Principal access, production customer data, migrations, RLS/grant changes, or writes.
- No changes to daily-sales import behavior or POS reconciliation.
- No automatic inference from current product/branch flags, weekday patterns, holidays, or missing sales rows.
- No PRI AI capability registration in this change.
- No production deployment.
- Forecasting remains experimental; this design does not establish predictive accuracy or commercial readiness.
