FROM postgres:17.12

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        postgresql-17-pgtap \
        postgresql-contrib-17 \
        libtap-parser-sourcehandler-pgtap-perl \
    && rm -rf /var/lib/apt/lists/*

COPY tests/database/00-test-roles.sql /docker-entrypoint-initdb.d/00-test-roles.sql
COPY tests/database/schema.sql /docker-entrypoint-initdb.d/10-schema.sql
COPY tests/database/20-permissions-seed.sql /docker-entrypoint-initdb.d/20-permissions-seed.sql
COPY tests/database/25_operational_evidence_backfill_fixture.sql /docker-entrypoint-initdb.d/25-operational-evidence-backfill-fixture.sql
COPY migrations/20261202001141_harden_public_function_default_privileges.sql /docker-entrypoint-initdb.d/30-function-default-privileges.sql
COPY migrations/20261202001146_atomic_access_request_claim.sql /docker-entrypoint-initdb.d/40-atomic-access-request-claim.sql
COPY migrations/20261202001150_safe_access_request_recovery.sql /docker-entrypoint-initdb.d/50-safe-access-request-recovery.sql
COPY migrations/20261202001153_revoke_anon_sequence_privileges.sql /docker-entrypoint-initdb.d/60-revoke-anon-sequence-privileges.sql
COPY migrations/20261202001156_harden_public_table_default_privileges.sql /docker-entrypoint-initdb.d/70-table-default-privileges.sql
COPY migrations/20261202001200_operational_evidence_persistence.sql /docker-entrypoint-initdb.d/80-operational-evidence-persistence.sql
COPY migrations/20261202001205_atomic_operational_evidence_submission.sql /docker-entrypoint-initdb.d/90-atomic-operational-evidence-submission.sql
COPY migrations/20261202001209_product_availability_evidence_persistence.sql /docker-entrypoint-initdb.d/95-product-availability-evidence-persistence.sql
COPY migrations/20261202001213_daily_sales_import_provenance.sql /docker-entrypoint-initdb.d/zz-daily-sales-import-provenance.sql
COPY migrations/20261202001231_intelligence_evaluation_artifact_persistence.sql /docker-entrypoint-initdb.d/zzz-intelligence-evaluation-artifact-persistence.sql
COPY migrations/20261202004606_revoke_authenticated_identity_sequence_privileges.sql /docker-entrypoint-initdb.d/zzzz-revoke-authenticated-identity-sequence-privileges.sql
COPY migrations/20261202014311_index_all_public_foreign_keys.sql /docker-entrypoint-initdb.d/zzzzz-index-all-public-foreign-keys.sql
COPY migrations/20261202015210_private_daily_sales_import_rpc.sql /docker-entrypoint-initdb.d/zzzzzz-private-daily-sales-import-rpc.sql
COPY migrations/20261202035100_intelligence_evaluation_artifact_write_rpc.sql /docker-entrypoint-initdb.d/zzzzzzz-intelligence-evaluation-artifact-write-rpc.sql
COPY migrations/20261202042954_csv_import_partial_status.sql /docker-entrypoint-initdb.d/zzzzzzzz-csv-import-partial-status.sql
COPY migrations/20261203004213_exclude_platform_user_management_from_owner_defaults.sql /docker-entrypoint-initdb.d/zzzzzzzzz-exclude-platform-user-management-from-owner-defaults.sql
COPY migrations/20261204204338_csv_import_row_ledger.sql /docker-entrypoint-initdb.d/zzzzzzzzzz-csv-import-row-ledger.sql
COPY migrations/20261204204349_atomic_daily_sales_row_ledger.sql /docker-entrypoint-initdb.d/zzzzzzzzzzz-atomic-daily-sales-row-ledger.sql
COPY migrations/20261204204400_atomic_product_import_row_ledger.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzz-atomic-product-import-row-ledger.sql

COPY tests/database/001_schema_smoke.sql /tests/001_schema_smoke.sql
COPY tests/database/002_multi_tenant_isolation.sql /tests/002_multi_tenant_isolation.sql
COPY tests/database/003_role_permissions.sql /tests/003_role_permissions.sql
COPY tests/database/004_table_level_security.sql /tests/004_table_level_security.sql
COPY tests/database/005_sales_import_integrity.sql /tests/005_sales_import_integrity.sql

COPY tests/database/006_owner_organization_boundaries.sql /tests/006_owner_organization_boundaries.sql
COPY tests/database/30_operational_evidence_persistence.sql /tests/30_operational_evidence_persistence.sql
COPY tests/database/31_operational_evidence_submission_rpc.sql /tests/31_operational_evidence_submission_rpc.sql
COPY tests/database/32_daily_sales_import_provenance.sql /tests/32_daily_sales_import_provenance.sql
COPY tests/database/33_product_availability_evidence_persistence.sql /tests/33_product_availability_evidence_persistence.sql
COPY tests/database/34_intelligence_evaluation_artifact_persistence.sql /tests/34_intelligence_evaluation_artifact_persistence.sql
COPY tests/database/35_authenticated_identity_sequence_privileges.sql /tests/35_authenticated_identity_sequence_privileges.sql
COPY tests/database/36_inventory_movement_ledger.sql /tests/36_inventory_movement_ledger.sql
COPY tests/database/36_public_foreign_key_indexes.sql /tests/37_public_foreign_key_indexes.sql
COPY tests/database/38_intelligence_evaluation_artifact_write_rpc.sql /tests/38_intelligence_evaluation_artifact_write_rpc.sql
COPY tests/database/39_csv_import_partial_status.sql /tests/39_csv_import_partial_status.sql
COPY tests/database/40_csv_import_row_ledger.sql /tests/40_csv_import_row_ledger.sql
COPY tests/database/41_product_import_row_provenance.sql /tests/41_product_import_row_provenance.sql
COPY migrations/20261204204414_atomic_inventory_import_row_ledger.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzz-atomic-inventory-import-row-ledger.sql
COPY tests/database/42_inventory_import_row_provenance.sql /tests/42_inventory_import_row_provenance.sql
COPY migrations/20261204204424_atomic_price_import_row_ledger.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzz-atomic-price-import-row-ledger.sql
COPY tests/database/43_price_import_row_provenance.sql /tests/43_price_import_row_provenance.sql
COPY migrations/20261204204450_atomic_individual_sales_import_row_ledger.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzz-atomic-individual-sales-import-row-ledger.sql
COPY tests/database/44_individual_sales_import_row_provenance.sql /tests/44_individual_sales_import_row_provenance.sql
COPY migrations/20261204204501_public_csv_import_rpc_wrappers.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzz-public-csv-import-rpc-wrappers.sql
COPY migrations/20261204213344_durable_csv_import_row_outcomes.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzz-durable-csv-import-row-outcomes.sql
COPY tests/database/45_public_csv_import_rpc_contract.sql /tests/45_public_csv_import_rpc_contract.sql
COPY tests/database/46_durable_csv_import_row_outcomes.sql /tests/46_durable_csv_import_row_outcomes.sql
COPY tests/database/47_vault_test_fixture.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzz-vault-test-fixture.sql
COPY migrations/20261204224415_import_row_hmac_fingerprints.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzz-import-row-hmac-fingerprints.sql
COPY migrations/20261205195608_csv_import_recovery_lineage.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzz-csv-import-recovery-lineage.sql
COPY migrations/20261205195616_csv_import_recovery_matching_and_finalization.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzz-csv-import-recovery-matching-finalization.sql
COPY tests/database/47_import_row_hmac_fingerprints.sql /tests/47_import_row_hmac_fingerprints.sql
COPY tests/database/48_csv_import_recovery_lineage.sql /tests/48_csv_import_recovery_lineage.sql
COPY tests/database/49_csv_import_recovery_matching_finalization.sql /tests/49_csv_import_recovery_matching_finalization.sql
COPY tests/database/50_csv_import_recovery_cross_tenant_guards.sql /tests/50_csv_import_recovery_cross_tenant_guards.sql
COPY tests/database/51_csv_import_recovery_unknown_finalization.sql /tests/51_csv_import_recovery_unknown_finalization.sql
COPY tests/database/52_inventory_state_version_ledger.sql /tests/52_inventory_state_version_ledger.sql
COPY migrations/20261205195620_safe_inventory_csv_recovery.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-safe-inventory-csv-recovery.sql
COPY tests/database/53_inventory_csv_recovery_baseline.sql /tests/53_inventory_csv_recovery_baseline.sql
COPY tests/database/54_inventory_recovery_concurrency.sql /tests/54_inventory_recovery_concurrency.sql
COPY migrations/20261205195624_csv_recovery_request_idempotency.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-csv-recovery-request-idempotency.sql
COPY migrations/20261206100000_enforce_branch_product_barcode_uniqueness.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-z-enforce-branch-product-barcode-uniqueness.sql
COPY tests/database/55_csv_recovery_request_idempotency.sql /tests/55_csv_recovery_request_idempotency.sql
COPY tests/database/56_branch_product_barcode_uniqueness.sql /tests/56_branch_product_barcode_uniqueness.sql
# Exercise the new clean-tenant modules against the PostgreSQL 17 fixture.
COPY migrations/20261207213300_pri_ai_qwen_only.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-10-pri-ai-qwen-only.sql
COPY migrations/20261211050000_organization_module_entitlements.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-20-organization-module-entitlements.sql
COPY migrations/20261211060000_foodtrace_core.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-30-foodtrace-core.sql
COPY tests/database/57_foodtrace_module_entitlements.sql /tests/57_foodtrace_module_entitlements.sql
COPY tests/database/58_invited_user_profile_bootstrap.sql /tests/58_invited_user_profile_bootstrap.sql


# Validate the canonical tenant role matrix and organization-scoped identity.
COPY supabase/migrations/20261214195500_pri_canonical_role_permission_matrix.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-40-pri-canonical-role-permissions.sql
COPY supabase/migrations/20261214195600_pri_organization_scoped_role_identity.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-50-pri-organization-scoped-role-identity.sql
COPY tests/database/59_organization_scoped_role_identity.sql /tests/59_organization_scoped_role_identity.sql
COPY supabase/migrations/20261214195700_pri_atomic_member_role_and_branch_access.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-60-pri-atomic-member-access.sql
COPY tests/database/60_atomic_member_role_and_branch_access.sql /tests/60_atomic_member_role_and_branch_access.sql

# Validate the additive Retail Core catalog schema and tenant-scoped policies.
COPY supabase/migrations/20261214202500_pri_retail_core_catalog_expand.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-70-pri-retail-core-catalog.sql
COPY tests/database/61_retail_core_catalog_security.sql /tests/61_retail_core_catalog_security.sql

# Atomic sale posting and branch inventory threshold alerts.
COPY migrations/20261214205000_pri_atomic_sale_inventory_posting.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-80-pri-atomic-sale-inventory-posting.sql
COPY migrations/20261214205100_pri_inventory_threshold_alerts.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-90-pri-inventory-threshold-alerts.sql
COPY tests/database/62_atomic_sale_inventory_posting.sql /tests/62_atomic_sale_inventory_posting.sql

# Backfill canonical role permissions for organizations that predate this release.
COPY tests/database/role_matrix_backfill_fixture.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-099-pri-role-matrix-fixture.sql
COPY supabase/migrations/20261215014000_pri_backfill_existing_organization_role_matrix.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-100-pri-existing-org-role-matrix.sql
COPY tests/database/63_existing_organization_role_matrix_backfill.sql /tests/63_existing_organization_role_matrix_backfill.sql
COPY tests/database/64_invitation_membership_lifecycle.sql /tests/64_invitation_membership_lifecycle.sql
COPY supabase/migrations/20261215020000_pri_split_org_module_admin_policies.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-110-pri-split-org-module-policies.sql
COPY tests/database/65_organization_module_policy_split.sql /tests/65_organization_module_policy_split.sql
COPY supabase/migrations/20261215030000_pri_foreign_key_performance_indexes.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-120-pri-foreign-key-performance-indexes.sql
COPY supabase/migrations/20261215040000_pri_atomic_unified_product_catalog_import.sql /docker-entrypoint-initdb.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-130-pri-unified-product-catalog-import.sql
COPY tests/database/67_atomic_unified_product_catalog_import.sql /tests/67_atomic_unified_product_catalog_import.sql
COPY tests/database/68_atomic_catalog_price_stock_import.sql /tests/68_atomic_catalog_price_stock_import.sql
COPY tests/database/69_legacy_ticket_import_rpc_grants.sql /tests/69_legacy_ticket_import_rpc_grants.sql
COPY tests/database/66_foreign_key_performance_indexes.sql /tests/66_foreign_key_performance_indexes.sql
