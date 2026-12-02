"""Tests for the container entrypoint's secret handling."""
from __future__ import annotations

import importlib.util
import stat
import tomllib
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENTRYPOINT_PATH = PROJECT_ROOT / "docker" / "entrypoint.py"

SPEC = importlib.util.spec_from_file_location(
    "pri_docker_entrypoint",
    ENTRYPOINT_PATH
)
assert SPEC is not None and SPEC.loader is not None
entrypoint = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(entrypoint)


def _clear_secret_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in entrypoint.SECRET_KEYS:
        monkeypatch.delenv(key, raising=False)


def _set_required_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", "test-anon-key")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")


def test_entrypoint_rejects_missing_required_secrets(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch
) -> None:
    _clear_secret_environment(monkeypatch)
    secrets_dir = tmp_path / ".streamlit"
    monkeypatch.setattr(entrypoint, "SECRETS_DIR", secrets_dir)

    with pytest.raises(RuntimeError) as error:
        entrypoint.write_streamlit_secrets()

    message = str(error.value)
    assert "SUPABASE_URL" in message
    assert "SUPABASE_KEY" in message
    assert "SUPABASE_SERVICE_ROLE_KEY" in message
    assert not (secrets_dir / "secrets.toml").exists()


def test_entrypoint_writes_only_allowlisted_secrets_atomically(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch
) -> None:
    _clear_secret_environment(monkeypatch)
    _set_required_secrets(monkeypatch)
    monkeypatch.setenv("PRI_AI_PROVIDER", "gemini")
    monkeypatch.setenv("PRI_AI_DATA_PROCESSING_TIER", "unverified")
    monkeypatch.setenv("GEMINI_API_KEY", 'test-key-with-"quotes"\\nand-newline')
    monkeypatch.setenv("UNRELATED_SECRET", "must-not-be-written")

    secrets_dir = tmp_path / ".streamlit"
    monkeypatch.setattr(entrypoint, "SECRETS_DIR", secrets_dir)

    entrypoint.write_streamlit_secrets()

    secrets_file = secrets_dir / "secrets.toml"
    parsed = tomllib.loads(secrets_file.read_text(encoding="utf-8"))

    assert parsed["SUPABASE_URL"] == "https://example.supabase.co"
    assert parsed["SUPABASE_KEY"] == "test-anon-key"
    assert parsed["SUPABASE_SERVICE_ROLE_KEY"] == "test-service-role-key"
    assert parsed["PRI_AI_PROVIDER"] == "gemini"
    assert parsed["PRI_AI_DATA_PROCESSING_TIER"] == "unverified"
    assert parsed["GEMINI_API_KEY"] == 'test-key-with-"quotes"\\nand-newline'
    assert "UNRELATED_SECRET" not in parsed
    assert not (secrets_dir / ".secrets.toml.tmp").exists()

    assert stat.S_IMODE(secrets_file.stat().st_mode) == 0o600
    assert stat.S_IMODE(secrets_dir.stat().st_mode) == 0o700


def test_optional_secrets_can_be_omitted(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch
) -> None:
    _clear_secret_environment(monkeypatch)
    _set_required_secrets(monkeypatch)
    secrets_dir = tmp_path / ".streamlit"
    monkeypatch.setattr(entrypoint, "SECRETS_DIR", secrets_dir)

    entrypoint.write_streamlit_secrets()

    parsed = tomllib.loads(
        (secrets_dir / "secrets.toml").read_text(encoding="utf-8")
    )
    assert set(parsed) == set(entrypoint.REQUIRED_SECRET_KEYS)
