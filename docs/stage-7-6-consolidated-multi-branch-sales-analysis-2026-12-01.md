# Stage 7.6 — Consolidated multi-branch sales analysis

Date: 2026-12-01  
Status: Merged into `main` on 2026-12-01 after successful full CI.

## Problem

The previous PRI AI flow exposed `get_sales_summary` as a branch-scoped tool. A request covering several branches required the model to discover branch IDs and issue one tool call per branch. The global five-call budget could be exhausted before all authorized branches had been queried.

## Implementation

Adds the code-owned read-only tool `get_consolidated_sales_analysis`.

- The model supplies only inclusive `start_date` and `end_date`.
- The backend re-authenticates through the existing tool execution lifecycle.
- Branches are derived from the freshly verified principal; the model cannot submit or widen a branch list.
- Only active branches visible to that principal and authorized for `sales.read` are queried.
- Every branch query continues through the existing `_get_sales_summary` path, which checks the exact branch permission and uses the authenticated Supabase client subject to RLS.
- The tool returns branch-level observed totals and a monthly aggregate in one model tool call.
- The date range remains capped at 366 inclusive calendar dates; each branch query retains the existing 5,000-row safety ceiling.
- At most 50 authorized branches are queried per invocation. Any remainder is reported as omitted, never silently represented as complete.
- The response identifies the source as `daily_sales` and explicitly excludes POS `sales/sale_items`, inventory and price history.

## Evidence semantics

- A branch with no returned rows is listed as `no_records_returned`; this is not interpreted as zero sales.
- Branch query failures are returned separately with a partial status.
- Totals include only branches with observed records and are labelled `branches_with_observed_records_only`.
- Overall status is `partial` when any queried branch has no records, a query fails, or the 50-branch ceiling omits branches.
- No totals are fabricated when no branch returns records.

## Security and operational scope

- Read-only; no migrations, schema changes, writes, RLS changes, service-role access or new permissions.
- No Supabase Principal access and no customer data were used for implementation or tests.
- The tool uses the authenticated Supabase client and revalidates branch permission through the existing Security Engine path.
- The tool is not an all-data supermarket analysis: only `daily_sales` is included. Other data domains require separate audited tools and evidence contracts.
- This implementation does not establish live-data availability or commercial forecast accuracy.

## Tests

Offline tests cover:
- Aggregation across multiple authorized branches in one model tool call.
- Exclusion of branches without `sales.read`.
- Explicit partial handling when a branch returns no records.
- 366-day period validation.
- Gemini orchestration receiving the consolidated tool result and completing without per-branch model calls.

## Validation and release

- Pull request #50 merged into `main` as commit `0711567a0d6d93db42416b3594e33adfb9fcaa92`.
- Full GitHub Actions validation passed: Python test suite, production container build, isolated PostgreSQL 17 initialization/schema diagnostics, and pgTAP database tests.
- No production deployment was performed. No live Supabase Principal data was accessed.
