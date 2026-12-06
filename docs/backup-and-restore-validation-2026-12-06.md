# PRI — Backup and Restore Validation

**Date:** 2026-12-06  
**Scope:** Backup integrity, local database restoration, and production-to-restore validation.

## 1. Executive summary

A database backup was created, encrypted, integrity-checked, and restored into a local Supabase environment.

The restored database was compared against the production database using read-only production queries. All 28 public application tables had matching row counts. Additional checks covered RLS configuration, policies, foreign keys, triggers, sequences, function execution privileges, and selected Supabase Auth and Storage tables.

**Result:** The backup passed archive integrity checks and the local database restoration completed successfully. The validation provides strong evidence that the captured database can be restored locally, but it is not a complete disaster-recovery certification.

## 2. Backup artifact and integrity

Backup locations used:

- Working directory: `Documents/PRI-Backups`
- Encrypted external copy: `E:\PRI-backup-2026-12-06.7z`
- Restore workspace: `Documents/PRI-Restore-Test`

Archive characteristics:

- Format: 7-Zip
- Encryption: AES-256
- Compression: LZMA2
- Archive test: passed (`Everything is Ok`)
- Archive contents: four files

Files included:

- `schema.sql`
- `data.sql`
- `roles.sql`
- `PRI-backup-manifest.csv`

SHA-256 of the encrypted archive:

`D9099ECD8FA00A828F52C29C51435A07245E8D2270075EB83E840608FD8D11EE`

Manifest hashes:

| File | SHA-256 |
|---|---|
| `roles.sql` | `25873CEC56A2CC6514E204F420231777F85C03DA818CAA7090CDCDFA89776ECD` |
| `schema.sql` | `7506E64215A1DD65EB18DC1DD6D23A6F2E15B46DCE10683103E94948D7C88F31` |
| `data.sql` | `D8B32987312B9D1193DF0AAF9D341D5D0C496457C37D5CE437B700B617642466` |

The `data.sql` file hash was also verified after copying it into the local database container.

## 3. Local restoration

The local Supabase CLI was upgraded to version 3.5.0. The local Auth stack was updated to a compatible version before retrying the data import.

Restoration steps completed:

1. Imported `schema.sql` into the local database.
2. Verified the Auth schema compatibility.
3. Imported `data.sql` using `psql` with `--single-transaction` and `ON_ERROR_STOP=1`.
4. Confirmed the import completed without errors.
5. Validated row counts, constraints, triggers, sequences, RLS, and privileges.

The failed initial data-import attempt occurred before the Auth compatibility update. It used a single transaction with `ON_ERROR_STOP=1`, so the failed transaction was rolled back. The subsequent import completed successfully.

## 4. Production-to-restore comparison

Production was accessed through the Supabase Session Pooler using a read-only transaction. No production data or configuration was modified during this audit.

### Public application tables

All 28 public tables had matching row counts between production and the local restored database.

| Table | Rows |
|---|---:|
| `Supermarkets` | 3 |
| `audit_logs` | 1554 |
| `branch_operating_calendar_evidence` | 0 |
| `branch_product_assortment_evidence` | 0 |
| `branch_product_availability_evidence` | 0 |
| `csv_import_recovery_attempts` | 0 |
| `csv_import_rows` | 0 |
| `csv_imports` | 2 |
| `daily_sales` | 0 |
| `daily_sales_import_observations` | 0 |
| `intelligence_evaluation_artifacts` | 0 |
| `inventory` | 2 |
| `inventory_movements` | 5 |
| `operational_evidence_batches` | 0 |
| `operational_evidence_review_events` | 0 |
| `organization_members` | 9 |
| `organizations` | 4 |
| `permissions` | 25 |
| `pri_ai_settings` | 1 |
| `price_history` | 3 |
| `products` | 1505 |
| `profiles` | 10 |
| `role_permissions` | 224 |
| `roles` | 16 |
| `sale_items` | 0 |
| `sales` | 0 |
| `user_access_requests` | 3 |
| `user_supermarket_access` | 7 |

### Selected Auth and Storage tables

The following counts also matched:

| Table | Rows |
|---|---:|
| `auth.users` | 12 |
| `auth.identities` | 12 |
| `auth.sessions` | 7 |
| `storage.buckets` | 0 |
| `storage.objects` | 0 |

The zero Storage counts indicate that no bucket or object records were present in the inspected production tables at the time of the audit.

## 5. Database integrity and security checks

The local restored database was checked for the following:

| Check | Result |
|---|---:|
| Public application tables | 28 |
| Public tables with RLS enabled | 28/28 |
| Public RLS policies | 76 |
| Foreign-key constraints inspected | 94 |
| Foreign keys with orphaned rows | 0 |
| Unvalidated foreign keys | 0 |
| User triggers inspected | 45 |
| Disabled user triggers | 0 |
| Sequences inspected | 27 |
| Sequences behind their table maximum IDs | 0 |

Sequence checks confirmed that sequence values were not behind the maximum existing IDs in their associated non-empty tables.

### Function execution privileges

The local public function permissions were initially broader than production because of differences in local default privileges.

The local environment was corrected only, not production. The resulting effective execution counts matched production:

| Role | Executable public functions |
|---|---:|
| `anon` | 0/27 |
| `authenticated` | 14/27 |
| `service_role` | 18/27 |

The individual public function permissions were also compared and matched production.

Private function execution counts matched production as well:

| Role | Executable private functions |
|---|---:|
| `anon` | 0/39 |
| `authenticated` | 20/39 |
| `service_role` | 6/39 |

Default privileges for objects created by `postgres` in the public schema were also corrected in the local environment to match production. These corrections were local-only.

### Role and schema differences

The inspected attributes for the six principal database roles matched production.

Schema privileges for `public`, `private`, `auth`, and `storage` also matched for the six inspected roles.

One local role-membership difference remained: the local environment contained an additional membership involving `supabase_functions_admin`. This was not changed because it appears to be an environment-specific local Supabase difference.

## 6. Important limitations

The validation does not establish all of the following:

- Byte-for-byte equality of the production database and the restored database.
- Complete parity of every internal Supabase Auth table or every platform-managed object.
- A successful restore on a separate external host or a clean independent infrastructure environment.
- Recovery of Edge Functions, application secrets, environment variables, deployment configuration, or external services from this database archive.
- A measured Recovery Time Objective (RTO) or Recovery Point Objective (RPO).
- A complete application-level end-to-end acceptance test after restoration.

The backup contains sensitive authentication records. The encrypted archive and extracted SQL files must remain protected. Do not publish them, commit them to Git, or share their contents.

The `roles.sql` file was inspected but was not applied to production.

## 7. Production safety

The production database was queried in read-only transactions for comparison.

No production migration, data modification, role modification, or configuration change was performed as part of this restoration validation.

## 8. Final assessment

**Validated:**

- Encrypted archive integrity.
- Backup file hashes.
- Local schema restoration.
- Local data restoration.
- Row-count parity across all 28 public application tables.
- Selected Auth and Storage row-count parity.
- RLS, policy, foreign-key, trigger, sequence, and function privilege checks.
- Local correction of default privilege differences to match production.

**Still pending:**

- Independent external-host restoration test.
- Broader Supabase platform-component recovery validation.
- Application-level end-to-end validation against the restored environment.
- Documented recovery procedure with measured recovery time.

**Conclusion:** The December 6, 2026 backup passed the archive integrity and local database restoration validation performed in this audit. It is a verified local recovery point, not yet a fully certified disaster-recovery solution.