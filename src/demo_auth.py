"""Shared-credential gate for the public PRI Demo Center."""
from __future__ import annotations

import hmac
import streamlit as st

DEMO_SESSION_KEY = "pri_demo_authenticated"
DEFAULT_DEMO_EMAIL = "demo@pri.local"


def credentials_match(email: str, password: str, configured_email: str, configured_password: str) -> bool:
    if not configured_email or not configured_password:
        return False
    email_ok = hmac.compare_digest(email.strip().casefold().encode(), configured_email.strip().casefold().encode())
    password_ok = hmac.compare_digest(password.encode(), configured_password.encode())
    return email_ok and password_ok


def _configured_credentials() -> tuple[str, str]:
    try:
        return (
            str(st.secrets.get("PRI_DEMO_EMAIL", DEFAULT_DEMO_EMAIL)).strip(),
            str(st.secrets.get("PRI_DEMO_PASSWORD", "")),
        )
    except Exception:
        return "", ""


def show_demo_login() -> bool:
    if st.session_state.get(DEMO_SESSION_KEY) is True:
        return True
    configured_email, configured_password = _configured_credentials()
    st.markdown(
        "<div style='max-width:560px;margin:8vh auto 1rem'>"
        "<div style='color:#45cdbb;font-weight:800;letter-spacing:.16em'>PANAMA RETAIL INTELLIGENCE</div>"
        "<h1>Acceso a PRI Demo Center</h1>"
        "<p>Ingresa con las credenciales compartidas de demostración.</p></div>",
        unsafe_allow_html=True,
    )
    if not configured_password:
        st.error("Acceso no configurado. El administrador debe definir PRI_DEMO_PASSWORD en los secretos de Streamlit.")
        return False
    with st.form("pri_demo_shared_login", clear_on_submit=True):
        email = st.text_input("Correo de acceso", value=DEFAULT_DEMO_EMAIL)
        password = st.text_input("Clave de acceso", type="password")
        submitted = st.form_submit_button("Entrar a la demostración", use_container_width=True)
    if submitted:
        if credentials_match(email, password, configured_email, configured_password):
            st.session_state[DEMO_SESSION_KEY] = True
            st.rerun()
        else:
            st.error("Correo o clave incorrectos.")
    st.caption("Acceso compartido; no es una cuenta de cliente ni concede acceso a producción.")
    return False


def logout_demo() -> None:
    st.session_state.pop(DEMO_SESSION_KEY, None)
