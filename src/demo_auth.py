"""Tenant-specific credential gate for the public PRI Demo Center."""
from __future__ import annotations

import hmac
import re
import streamlit as st

DEMO_SESSION_KEY = "pri_demo_authenticated"
DEMO_TENANT_SESSION_KEY = "pri_demo_tenant_slug"
DEFAULT_DEMO_EMAIL = ""


def credentials_match(email: str, password: str, configured_email: str, configured_password: str) -> bool:
    if not configured_email or not configured_password:
        return False
    email_ok = hmac.compare_digest(email.strip().casefold().encode(), configured_email.strip().casefold().encode())
    password_ok = hmac.compare_digest(password.encode(), configured_password.encode())
    return email_ok and password_ok


def _configured_accounts() -> dict[str, dict[str, str]]:
    """Read per-prospect credentials from [PRI_DEMO_ACCOUNTS] Streamlit secrets."""
    try:
        raw = st.secrets.get("PRI_DEMO_ACCOUNTS", {})
        accounts = {}
        for email, item in dict(raw).items():
            if not isinstance(item, dict):
                continue
            password = str(item.get("password", ""))
            tenant_slug = str(item.get("tenant_slug", "")).strip()
            normalized_email = str(email).strip().casefold()
            if (normalized_email and password and
                    re.fullmatch(r"[a-z0-9][a-z0-9-]{1,62}[a-z0-9]", tenant_slug)):
                accounts[normalized_email] = {
                    "password": password,
                    "tenant_slug": tenant_slug,
                }
        return accounts
    except Exception:
        return {}


def show_demo_login() -> bool:
    if (st.session_state.get(DEMO_SESSION_KEY) is True and
            st.session_state.get(DEMO_TENANT_SESSION_KEY)):
        return True
    accounts = _configured_accounts()
    st.markdown(
        "<div style='max-width:560px;margin:8vh auto 1rem'>"
        "<div style='color:#45cdbb;font-weight:800;letter-spacing:.16em'>PANAMA RETAIL INTELLIGENCE</div>"
        "<h1>Acceso a PRI Demo Center</h1>"
        "<p>Ingresa con las credenciales asignadas a tu demostración.</p></div>",
        unsafe_allow_html=True,
    )
    if not accounts:
        st.error("Acceso no configurado. El administrador debe definir cuentas individuales en PRI_DEMO_ACCOUNTS.")
        return False
    with st.form("pri_demo_tenant_login", clear_on_submit=True):
        email = st.text_input("Correo de acceso")
        password = st.text_input("Clave de acceso", type="password")
        submitted = st.form_submit_button("Entrar a la demostración", use_container_width=True)
    if submitted:
        account = accounts.get(email.strip().casefold())
        if account and hmac.compare_digest(password.encode(), account["password"].encode()):
            st.session_state[DEMO_SESSION_KEY] = True
            st.session_state[DEMO_TENANT_SESSION_KEY] = account["tenant_slug"]
            st.rerun()
        else:
            st.error("Correo o clave incorrectos.")
    st.caption("Cada acceso queda vinculado a un entorno sintético independiente.")
    return False


def logout_demo() -> None:
    st.session_state.pop(DEMO_SESSION_KEY, None)
    st.session_state.pop(DEMO_TENANT_SESSION_KEY, None)
