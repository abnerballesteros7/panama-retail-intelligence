# Stage 7.7 — Forecast pipeline integration

**Status:** implementation in review. This change remains pure Python and does not establish a production data source.

## What changed

The calendar and assortment evidence contract introduced in the first Stage 7.7 change is now accepted by the coverage-gated forecast pipeline through:

- `run_calendar_assortment_forecast(...)`

The integration:
1. Requires a contract marked `complete`, `forecast_eligible=true`, and `caller_supplied_not_verified`.
2. Validates that each explicit operating date has exactly one recognized assortment status.
3. Blocks incomplete evidence and unknown assortment history.
4. Passes only dates explicitly classified as `assorted` into the existing coverage classifier.
5. Keeps known `not_assorted` dates outside demand observations.
6. Retains the existing missing-observation, stockout, minimum-history, continuity, and experimental forecast gates.
7. Includes the supplied evidence contract in the result for traceability.

## Safety boundaries

- No tenant authorization is added here; the caller must authorize branch/product scope before supplying data.
- The contract is not independently verified. A source completeness assertion is not proof by itself.
- No Supabase calls, schema changes, migrations, RLS, service-role use, or writes.
- No integration with the PRI AI capability registry yet.
- Forecast output remains `experimental_forecast`; this does not demonstrate commercial accuracy.

## Tests added

- Complete contract with an explicit pre-assortment interval reaches the existing forecast gate.
- Unknown/incomplete assortment history blocks forecasting.
- Calendar/assortment date-set mismatches are rejected.

## Next gate

The next design task is defining trustworthy, tenant-scoped operational sources for branch calendars and product lifecycle history, including import correction and completeness semantics. Persistence and migration work must wait for those source and operational requirements plus isolated database validation.
