#!/usr/bin/env python3
"""Build a reproducible local Supabase migration workspace for a clean PRI install."""
from __future__ import annotations
import argparse, hashlib, json, re
from pathlib import Path

BASELINE_VERSION = "20261130071644"
PERMISSION_SEED_VERSION = "20261130071645"
AI_DEFAULT_SEED_VERSION = "20261211070000"
REQUIRED_MIGRATIONS = {"20261204224415", "20261207213300", "20261211050000", "20261211060000"}


def migration_version(path: Path) -> str:
    match = re.match(r"^(\d{14})_.+\.sql$", path.name)
    if not match:
        raise ValueError(f"Invalid migration filename: {path.name}")
    return match.group(1)


def validate_dollar_quotes(sql: str, source: str) -> None:
    if re.search(r"(?im)^\s*AS\s+\$(?:\s|$)", sql) or re.search(r"(?im)^\s*\$;\s*$", sql):
        raise ValueError(f"Malformed dollar-quote delimiter in {source}.")
    tags = re.findall(r"\$[A-Za-z_][A-Za-z0-9_]*\$|\$\$", sql)
    counts: dict[str, int] = {}
    for tag in tags:
        counts[tag] = counts.get(tag, 0) + 1
    unbalanced = [tag for tag, count in counts.items() if count % 2]
    if unbalanced:
        raise ValueError(f"Unbalanced dollar-quoted body in {source}: {', '.join(unbalanced)}")


def validate_baseline(sql: str) -> None:
    validate_dollar_quotes(sql, "base schema")
    if re.search(r"(?im)^\s*\\(?:restrict|unrestrict)\b", sql):
        raise ValueError("Baseline contains psql-only meta commands.")
    if re.search(r"(?im)^(?:COPY\b|INSERT\s+INTO\b)", sql):
        raise ValueError("Baseline must be schema-only; top-level data statements are forbidden.")
    if re.search(r"(?im)^\s*ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin\b", sql):
        raise ValueError("Do not alter Supabase-managed role defaults in the baseline.")
    if re.search(r"(?im)^ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON (?:SEQUENCES|FUNCTIONS|TABLES) TO (?:anon|authenticated);", sql):
        raise ValueError("Baseline must not grant broad default privileges to API roles.")
    if re.search(r"(?im)^GRANT ALL ON SEQUENCE .+ TO anon;", sql):
        raise ValueError("Baseline must not grant direct sequence privileges to anon.")
    if re.search(r"(?im)^GRANT .+ ON SEQUENCE .+ TO authenticated;", sql):
        raise ValueError("Baseline must not grant direct sequence privileges to authenticated.")
    if re.search(r"(?im)^GRANT ALL ON FUNCTION public\.(?:set_pri_ai_settings_updated_at|sync_organization_member_role)\(\) TO (?:anon|authenticated);", sql):
        raise ValueError("Trigger-only public functions must not be executable by API roles.")
    count = len(re.findall(r"(?im)^CREATE TABLE(?: IF NOT EXISTS)?\s+", sql))
    if count != 19:
        raise ValueError(f"Expected 19 base tables; found {count}.")
    if "CREATE SCHEMA IF NOT EXISTS private;" not in sql:
        raise ValueError("Missing safe private schema creation.")
    if "CREATE SCHEMA IF NOT EXISTS extensions;" not in sql:
        raise ValueError("Baseline must create the extensions schema.")
    if "CREATE SCHEMA IF NOT EXISTS vault;" not in sql:
        raise ValueError("Baseline must create the Vault schema.")
    if "CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA extensions;" not in sql:
        raise ValueError("Baseline must provision pgcrypto in the extensions schema.")
    if "CREATE EXTENSION IF NOT EXISTS supabase_vault WITH SCHEMA vault;" not in sql:
        raise ValueError("Baseline must provision Supabase Vault before HMAC migrations.")


def build_bundle(repo_root: Path, output_dir: Path) -> list[Path]:
    repo_root, output_dir = repo_root.resolve(), output_dir.resolve()
    bootstrap = repo_root / "bootstrap"
    source_dirs = [repo_root / "migrations", repo_root / "supabase" / "migrations"]
    base_path = bootstrap / "pri_base_schema.sql"
    permission_path = bootstrap / "pri_reference_catalog_seed.sql"
    ai_path = bootstrap / "pri_ai_default_seed.sql"
    for path in (base_path, permission_path, ai_path):
        if not path.is_file():
            raise FileNotFoundError(path)

    baseline = base_path.read_text(encoding="utf-8")
    validate_baseline(baseline)
    source = sorted(
        (
            p
            for source_dir in source_dirs
            if source_dir.is_dir()
            for p in source_dir.glob("*.sql")
            if migration_version(p) > BASELINE_VERSION
        ),
        key=migration_version,
    )
    source_versions = [migration_version(p) for p in source]
    versions = set(source_versions)
    if len(source_versions) != len(versions):
        raise ValueError("Duplicate migration versions across migration directories.")
    for migration in source:
        validate_dollar_quotes(migration.read_text(encoding="utf-8"), migration.name)
    missing = REQUIRED_MIGRATIONS - versions
    if missing:
        raise ValueError("Missing required migrations: " + ", ".join(sorted(missing)))
    latest_source_version = max(versions, default=BASELINE_VERSION)
    ai_seed_version = max(AI_DEFAULT_SEED_VERSION, f"{int(latest_source_version) + 1:014d}")
    ordered = [BASELINE_VERSION, PERMISSION_SEED_VERSION, *source_versions, ai_seed_version]
    if len(ordered) != len(set(ordered)):
        raise ValueError("Duplicate migration versions.")
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(f"Refusing to overwrite non-empty output: {output_dir}")

    target_dir = output_dir / "supabase" / "migrations"
    target_dir.mkdir(parents=True, exist_ok=True)
    planned = [
        (f"{BASELINE_VERSION}_pri_clean_base_schema.sql", baseline),
        (f"{PERMISSION_SEED_VERSION}_pri_reference_catalog_seed.sql",
         permission_path.read_text(encoding="utf-8")),
    ]
    planned.extend((p.name, p.read_text(encoding="utf-8")) for p in source)
    planned.append((f"{ai_seed_version}_pri_ai_default_seed.sql",
                    ai_path.read_text(encoding="utf-8")))

    config_path = output_dir / "supabase" / "config.toml"
    config_path.write_text(
        """# Isolated local-only Supabase workspace for PRI clean-install validation.
# This project_id is deliberately not linked to any hosted Supabase project.
project_id = "pri-clean-install-validation"

[db]
major_version = 17

[db.seed]
enabled = false
""",
        encoding="utf-8",
        newline="\n",
    )

    manifest_files, written = [], []
    for filename, content in planned:
        target = target_dir / filename
        target.write_text(content.rstrip() + "\n", encoding="utf-8", newline="\n")
        manifest_files.append({
            "file": filename, "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            "bytes": target.stat().st_size,
        })
        written.append(target)
    manifest = {
        "format": 1, "baseline_version": BASELINE_VERSION,
        "baseline_source": "tests/database/schema.sql (normalized schema-only snapshot)",
        "source_migrations_after_baseline": len(source),
        "source_migration_directories": [str(p.relative_to(repo_root)) for p in source_dirs if p.is_dir()],
        "ai_default_seed_version": ai_seed_version,
        "customer_data_included": False, "files": manifest_files,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (output_dir / "README.md").write_text(
        """Generated PRI clean-install workspace.

Local-only validation from repository root (database-only stack):
  supabase --workdir bootstrap/generated db start
  supabase --workdir bootstrap/generated db reset --local
  supabase --workdir bootstrap/generated migration list --local
  supabase --workdir bootstrap/generated db stop

Do not run supabase link, db reset --linked, or db push for this validation.
The builder does not connect to Supabase. The bundle contains no customer data.
The generated config uses a dedicated local project ID and PostgreSQL 17; it has
no remote reference or credentials. Only the local database container is needed.
Vault creates a fresh project-local HMAC key during migration; no secret is copied.

After reset, verify 25 permission keys, the Qwen singleton, RLS on all public
application tables, and zero organizations/profiles/branches/customer rows.
Don Sergio's hosted project remains untouched until local validation and a
separate go-live authorization.
""", encoding="utf-8")
    return written


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("bootstrap/generated"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = args.output if args.output.is_absolute() else root / args.output
    files = build_bundle(root, output)
    print(f"Generated {len(files)} migrations in {output}")
    print("No Supabase connection opened; no hosted database modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
