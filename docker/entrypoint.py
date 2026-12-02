"""Prepare Streamlit secrets from explicitly injected container variables.

Cloud platforms should inject secrets at runtime. Credentials are never
baked into the Docker image or committed to the repository.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys


SECRETS_DIR = Path("/app/.streamlit")

SECRET_KEYS = (
    "SUPABASE_URL",
    "SUPABASE_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
    "APP_URL",
    "TURNSTILE_SITE_KEY",
    "GEMINI_API_KEY",
    "GEMINI_MODEL",
    "GEMINI_FALLBACK_MODEL",
    "PRI_AI_PROVIDER",
    "PRI_AI_DATA_PROCESSING_TIER",
)

REQUIRED_SECRET_KEYS = (
    "SUPABASE_URL",
    "SUPABASE_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
)


def write_streamlit_secrets() -> None:
    """Validate required settings and atomically create secrets.toml."""
    missing = [
        key
        for key in REQUIRED_SECRET_KEYS
        if not os.environ.get(key, "").strip()
    ]
    if missing:
        missing_list = ", ".join(missing)
        raise RuntimeError(
            "Faltan variables obligatorias de PRI: "
            f"{missing_list}. Configúralas en el entorno del contenedor."
        )

    SECRETS_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(SECRETS_DIR, 0o700)
    secrets_file = SECRETS_DIR / "secrets.toml"
    temporary_file = SECRETS_DIR / ".secrets.toml.tmp"

    lines: list[str] = []
    for key in SECRET_KEYS:
        value = os.environ.get(key)
        if value is not None and value != "":
            # JSON string escaping is compatible with TOML basic strings.
            lines.append(f"{key} = {json.dumps(value, ensure_ascii=False)}")

    try:
        temporary_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.chmod(temporary_file, 0o600)
        os.replace(temporary_file, secrets_file)
        os.chmod(secrets_file, 0o600)
    finally:
        if temporary_file.exists():
            temporary_file.unlink()


def main() -> None:
    write_streamlit_secrets()
    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        "dashboard.py",
        "--server.address=0.0.0.0",
        "--server.port=8501",
        "--server.headless=true",
        "--browser.gatherUsageStats=false",
    ]
    os.execvp(command[0], command)


if __name__ == "__main__":
    main()
