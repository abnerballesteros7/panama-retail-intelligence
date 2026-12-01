# Stage 7.9 — Daily sales import completeness contract

## Purpose

Define a fail-closed, deterministic contract for comparing daily-sales import rows
against an independently approved expected product/day scope.

## Contract

- The expected scope is supplied by a trusted upstream source and contains only
  branch operating dates on which each product was assorted.
- An observation key is the pair `(product_id, sale_date)`.
- Both expected and imported keys must be unique and valid.
- A complete result requires exact set equality, a completed import, zero rejected
  rows, a non-empty expected scope, and an exact branch match.
- An explicit zero-sales row is an observation. A missing row remains missing.
- Unexpected product/day rows are not silently ignored.
- Invalid or ambiguous evidence fails closed.

## Security and trust boundaries

The evaluator is pure Python: it performs no database access, network calls, writes,
or privilege changes. The caller remains responsible for authenticating the
import record and independently obtaining the expected scope under the user's
authorized branch permissions.

This contract proves only structural coverage relative to the supplied expected
scope. It does not prove that the source POS/ERP exported all transactions, that
the source data is truthful, or that inventory was available. File hashes prove
byte identity, not source authenticity or completeness.

## Forecast gate

The evaluator always returns `forecast_eligible=false`. Historical stockout /
availability evidence and independent source-system completeness validation remain
separate mandatory gates. A complete import must never, by itself, activate
forecasting.

## Deferred integration

A subsequent integration change must associate persisted `daily_sales` rows with
their `csv_imports` record, load the import and observations under authenticated
RLS, and compare them with an approved calendar/assortment manifest. Until that
association and manifest exist, this module is a reusable contract only and must
not be represented as production import attestation.
