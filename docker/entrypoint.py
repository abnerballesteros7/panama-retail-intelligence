"""Prepare Streamlit secrets from container environment variables.

Cloud platforms should inject secrets at runtime. This file deliberately
keeps credentials out of the Docker image and Git repository.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys


SECRET_KEYS = (
    "SUPABASE_URL",
    "SUPABASE_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
    "APP_URL",
    "TURNSTILE_SITE_KEY",
    "GEMINI_API_KEY",
    "GEMINI_MODEL",
    "GEMINI_FALLBACK_MODEL",
)


def write_streamlit_secrets() -> None:
    """Create .streamlit/secrets.toml using only explicitly injected values."""
    secrets_dir = Path("/app/.streamlit")
    secrets_dir.mkdir(parents=True, exist_ok=True)
    secrets_file = secrets_dir / "secrets.toml"

    lines: list[str] = []
    for key in SECRET_KEYS:
        value = os.environ.get(key)
        if value is not None and value != "":
            # JSON string escaping is compatible with TOML basic strings.
            lines.append(f"{key} = {json.dumps(value, ensure_ascii=False)}")

    if not lines:
        raise RuntimeError(
            "No se encontraron secretos de PRI. Configura las variables "
            "de entorno del contenedor antes de iniciar la aplicación."
        )

    secrets_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(secrets_file, 0o600)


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
