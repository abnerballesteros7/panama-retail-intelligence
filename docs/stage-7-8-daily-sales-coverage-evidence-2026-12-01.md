# Stage 7.8 — Authenticated daily sales coverage evidence

**Status:** implementation added; full CI validation required before merge.  
**Scope:** read-only, branch/product-scoped loading of `daily_sales` under the authenticated Supabase client and existing RLS.  
**Non-goals:** POS reconciliation, stockout reconstruction, source completeness attestation, forecast execution, AI capability registration, migrations, or deployment.

## Source contract

The adapter reads only `daily_sales`, filtering by the exact authorized `supermarket_id`, `product_id`, and inclusive date range. It maps `quantity_sold` to explicit daily units and retains `total_amount` and `source` for diagnostics.

It does not read or combine `sales`/`sale_items`. Those tables represent POS tickets and may describe the same commercial facts as daily aggregates; combining them would risk double counting.

## Operational evidence dependency

Before querying sales, the adapter loads the approved immutable calendar and assortment contract through the Stage 7.7 trusted evidence adapter. It requires matching branch/product provenance and complete daily calendar/assortment assertions.

The adapter refuses to query sales if operational evidence is absent, pending, revoked, ambiguous, incomplete, or outside the requested scope.

## Coverage semantics

- An explicit `quantity_sold = 0` row is retained as an explicit zero observation.
- A missing row on an expected operating day when the product was assorted remains `missing_observation`.
- Days when the branch was closed are outside the operating calendar.
- Days when the product was not assorted do not count as demand observations.
- Duplicate dates, wrong branch/product IDs, invalid values, and rows outside the requested period fail closed.
- The requested period is capped at 366 inclusive calendar days.

## Forecast safety

The result is a coverage diagnostic only. `sales_evidence_loaded` means the scoped rows were read; `sales_evidence_ready` remains false because source completeness is not attested. Both the outer result and nested coverage contract keep `forecast_eligible=false`, even when all 42+ expected dates have explicit rows.

Two independent gates remain unresolved:
1. Historical stockout/availability evidence has not been validated. Current inventory is a snapshot and cannot prove past availability.
2. The existing `daily_sales` import path does not attest that an imported file represents a complete source period or all relevant products/dates. A structurally complete set of rows is not proof of source completeness.

No missing daily row is synthesized as zero. No forecast is run, no PRI AI capability is registered, and no production or Supabase Principal data is accessed.

## Tests

Offline tests cover exact branch/product filters, explicit zero versus missing dates, permission denial before querying, dependency on approved operational evidence, wrong-branch rows, period bounds, and the permanent forecast-disabled boundary even when 42 consecutive dates are structurally complete.
