# Stage 7.7 — Calendar and historical assortment evidence contracts

**Status:** implementation in review; no production integration or database migration.

## Objective

Define explicit, provider-agnostic contracts for the two historical facts required before daily sales coverage can be interpreted safely:

1. Which dates a branch was expected to report sales (its operating calendar).
2. Which dates a product was actually part of that branch's assortment.

A missing daily-sales row is not automatically zero sales. Likewise, a date absent from an incomplete assortment history is not proof that the product was not assorted.

## Current schema findings

The repository's database snapshot currently provides:

- public."Supermarkets": current branch attributes and is_active, but no historical operating calendar.
- public.products: current is_active, created_at, and updated_at, but no effective-dated assortment lifecycle.
- public.daily_sales: date, quantity, amount, source, and branch/product keys; it does not explain why an expected daily row is absent.
- public.inventory: current snapshot; inventory_movements records changes only from the point at which ledger capture is active.

Consequently, created_at and the current is_active flag must not be treated as historical product launch/discontinuation dates. Current branch status must not be treated as proof of past opening days.

## Contract implemented

Module: src/pri_intelligence/calendar.py

Function: build_calendar_assortment_contract(...)

The contract accepts:

- Requested inclusive date range.
- Explicit operating_dates for the branch.
- Calendar source label and completeness assertion.
- Inclusive assortment-evidence coverage start/end.
- Effective-dated product assortment periods.
- Assortment source label and completeness assertion.

It returns:

- Explicit expected operating dates; no weekday, weekend, or holiday inference.
- Product status per operating date: assorted, not_assorted, or unknown_assortment.
- Counts, normalized periods, evidence status, and warnings.
- forecast_eligible=true only when both source completeness assertions are true and no operating date has unknown assortment status.

All ranges are inclusive. A null assortment-period end date means active through the end of the declared assortment-evidence coverage, not beyond it. Overlapping periods, duplicate dates, invalid ranges, dates outside the requested window, and periods outside declared evidence coverage are rejected.

## Evidence and trust boundary

The module is pure Python. It does not connect to Supabase, authenticate a principal, read or write records, or independently verify source data. Its output is explicitly marked caller_supplied_not_verified.

The caller remains responsible for:
- Authenticating the user and authorizing organization/branch scope.
- Supplying a trustworthy and complete operating calendar.
- Supplying a complete historical assortment interval or declaring it incomplete.
- Preserving provenance and source timestamps.
- Ensuring the calendar enumerates expected sales-reporting days, with known closures omitted.

A completeness boolean is an assertion from the caller/source, not a cryptographic or independent proof.

## Tests

Added tests/test_pri_intelligence_calendar.py for:
- Explicit operating days without inferred weekdays.
- Assorted versus not-assorted classification.
- Unknown assortment history blocking eligibility.
- Incomplete calendar or assortment evidence.
- Overlapping assortment periods.
- Duplicate/out-of-range dates.
- Strict daily date parsing and source labels.
- Open-ended active periods bounded by evidence coverage.

## Explicitly out of scope

- No database tables, migrations, indexes, RLS, triggers, or permissions changed.
- No use of Supabase Principal or production customer data.
- No automatic backfill from products.created_at or current is_active.
- No assumption that a missing daily_sales row is zero.
- No integration into the forecast pipeline or PRI AI capability registry yet.
- No claim of forecast accuracy or commercial readiness.

## Next integration gate

Before connecting this contract to the coverage-gated forecast pipeline, the repository must define how trusted calendar and assortment evidence will be supplied and how completeness is established. Historical data capture, correction/re-import behavior, and tenant-safe persistence require a separate design and isolated database validation. No migration should be introduced until those requirements are approved.
