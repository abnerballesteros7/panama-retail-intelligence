# Stage 7.7 — Operational evidence review interface

**Status:** Streamlit interface implemented for in-memory validation and preview.  
**Scope:** branch operating calendar and branch/product assortment CSV uploads.  
**Non-goal:** persistence, source authentication, approval workflow, or forecast activation.

## User experience

The authenticated organization workspace exposes **Evidencia operativa** only when the current principal has the organization-scoped `branches.manage` permission. The page lists only active branches in organizations where that permission is verified. The selected branch comes from this server-resolved list; CSV contents cannot choose a branch or organization.

Owners can download calendar and assortment CSV templates, choose a date interval, upload a CSV, and see structural validation results and normalized rows. Calendar validation requires an explicit status for every date. Assortment validation uses the SKU catalog queried for the selected branch through the authenticated Supabase client and requires complete, continuous, non-overlapping effective-dated intervals.

## Security and trust boundary

- The UI uses the existing authenticated Supabase client and existing principal/security resolver; it does not use service-role credentials.
- Branch management is checked using the verified organization-scoped `branches.manage` permission.
- Product catalog lookup additionally requires `products.read` for the selected branch and remains subject to RLS.
- The uploaded file cannot supply tenant IDs or introduce SKU values.
- Files are processed in memory and are not persisted.
- A structurally valid file remains `unverified_pending_authorized_review`; no approval action or trusted state is created.
- The UI does not register forecast capabilities or alter existing sales/import workflows.

## Deliberately unchanged

No migrations, schema/RLS/grant/trigger changes, Supabase Principal access, production writes, or deployment. Durable evidence versioning, source verification, review audit trail, corrections, and forecast eligibility remain future work.
