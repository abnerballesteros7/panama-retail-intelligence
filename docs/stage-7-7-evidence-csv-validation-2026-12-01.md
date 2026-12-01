# Stage 7.7 — Operational evidence CSV contracts

**Status:** implemented as a pure-Python validation layer; pending CI and review.  
**Scope:** explicit branch operating calendar and branch/product assortment history.  
**Non-goal:** this change does not persist evidence, authenticate its source, approve it, or enable forecast execution.

## 1. Module

Implemented in `src/pri_intelligence/evidence_csv.py` and exported from `src/pri_intelligence/__init__.py`.

Public functions:

- `calendar_csv_template()`
- `assortment_csv_template()`
- `validate_calendar_evidence_csv(content, period_start, period_end)`
- `validate_assortment_evidence_csv(content, coverage_start, coverage_end, expected_skus)`

Both validators accept UTF-8 text or bytes (including a UTF-8 BOM), enforce a 5 MB file limit, and reject evidence periods longer than 100 years. They use Python's standard-library CSV parser and have no database, network, Streamlit, or LLM dependency.

## 2. Branch calendar CSV

Exact columns, in order:

```csv
business_date,day_status,source_reference
2026-01-01,expected_reporting_day,POS close 001
2026-01-02,confirmed_closed,closure record 002
2026-01-03,expected_reporting_day,POS close 003
```

Rules:

- One row is required for every date in the requested inclusive interval.
- Every date must be classified as `expected_reporting_day` or `confirmed_closed`.
- Duplicate dates, missing dates, dates outside the requested interval, empty fields, extra columns, invalid statuses, and malformed dates are rejected.
- Closed days are explicit; absence of a row is never interpreted as a closure or a zero-sales observation.

## 3. Branch/product assortment CSV

Exact columns, in order:

```csv
sku,status,effective_from,effective_to,source_reference
SKU-100,not_assorted,2026-01-01,2026-01-10,ERP export v4
SKU-100,assorted,2026-01-11,2026-03-31,ERP export v4
SKU-200,assorted,2026-01-01,2026-03-31,ERP export v4
```

Rules:

- The authorized SKU catalog is supplied separately by the caller; the uploaded file cannot introduce products or select its own branch.
- Each expected SKU must have a history covering the entire inclusive evidence interval.
- Every SKU interval must be contiguous and non-overlapping.
- Each interval must explicitly use `assorted` or `not_assorted`.
- Unknown SKUs, missing SKU histories, gaps, overlaps, out-of-range periods, invalid dates/statuses, and empty fields are rejected.
- `effective_to` is required; open-ended intervals must be expanded to the declared evidence coverage end before validation.

## 4. Trust boundary

A successful result means only **structurally validated**. Its trust field is always `unverified_pending_authorized_review`.

The module does not accept uploader-supplied completeness flags. It does not establish:

- who uploaded the file or whether they can manage the branch;
- whether the cited source is authentic or authoritative;
- whether the source truly covers the declared interval;
- whether a reviewer approved the exact content/version;
- whether a source conflicts with another source.

Those checks belong to the future authenticated import/review service. The returned normalized records must be bound to an authenticated branch, source identity, content hash/version, actor, and explicit review decision before they can become trusted operational evidence.

## 5. Deliberately unchanged

- Existing product, daily-sales, inventory, price, and POS CSV import paths are untouched.
- No Supabase Principal access, schema/migration/RLS/grant/trigger changes, production data, or database writes.
- No current `products.is_active`, first sale, weekdays, weekends, or public holidays are used to infer history.
- No forecast capability is registered and no production deployment is performed.

## 6. Tests

`tests/test_pri_intelligence_evidence_csv.py` covers complete and incomplete calendars, explicit closures, duplicate/out-of-range dates, invalid states, rejection of uploader completeness flags, complete SKU coverage, unknown/missing SKUs, gaps, overlaps, incomplete periods, and duplicate catalog SKU values.
