"""Dedicated Streamlit entrypoint for the PRI-Lácteos-Rafa deployment.

This app shares PRI application code but must use Lácteos Rafa's isolated
Supabase project and its own public app URL, configured in Streamlit Secrets.
"""
from pathlib import Path
import runpy

import streamlit as st


EXPECTED_SUPABASE_URL = "https://flzjzdyvpqussxtzdhaa.supabase.co"
EXPECTED_APP_URL = "https://pri-lacteos-rafa.streamlit.app"


def _normalized_url(value: object) -> str:
    return str(value or "").strip().rstrip("/")


configured_supabase_url = _normalized_url(st.secrets.get("SUPABASE_URL"))
configured_app_url = _normalized_url(st.secrets.get("APP_URL"))

if configured_supabase_url != EXPECTED_SUPABASE_URL:
    st.set_page_config(
        page_title="PRI-Lácteos-Rafa | Configuración",
        page_icon="🥛",
        layout="wide",
    )
    st.error(
        "PRI-Lácteos-Rafa no se inició: configura SUPABASE_URL con el "
        "proyecto independiente autorizado para Lácteos Rafa."
    )
    st.stop()

if configured_app_url != EXPECTED_APP_URL:
    st.set_page_config(
        page_title="PRI-Lácteos-Rafa | Configuración",
        page_icon="🥛",
        layout="wide",
    )
    st.error(
        "PRI-Lácteos-Rafa no se inició: configura APP_URL como "
        "https://pri-lacteos-rafa.streamlit.app."
    )
    st.stop()

# Execute the shared PRI application only after both deployment boundaries
# have been checked. Credentials remain exclusively in Streamlit Secrets.
repository_root = Path(__file__).resolve().parents[2]
runpy.run_path(str(repository_root / "dashboard.py"), run_name="__main__")
