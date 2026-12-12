"""Shared-credential gate for the public PRI Demo Center.

Credentials are supplied only through Streamlit secrets. This module is
intentionally independent from Supabase and production user accounts.
"""
from __future__ import annotations

import hmac

import streamlit as st


DEMO_SESSION_KEY = "pri_demo_authenticated"
DEFAULT_DEMO_EMAIL = "demo@pri.local"


def credentials_match(
    email: str,
    password: str,
    configured_email: str,
    configured_password: str,
) -> bool:
    """Compare shared credentials without exposing secret values."""
    if not configured_email or not configured_password:
        return False
    email_ok = hmac.compare_digest(
        email.strip().casefold().encode("utf-8"),
        configured_email.strip().casefold().encode("utf-8"),
    )
    password_ok = hmac.compare_digest(
        password.encode("utf-8"),
        configured_password.encode("utf-8"),
    )
    return email_ok and password_ok


def _configured_credentials() -> tuple[str, str]:
    """Read credentials from Streamlit secrets; never use repository defaults."""
    try:
        configured_email = str(
            st.secrets.get("PRI_DEMO_EMAIL", DEFAULT_DEMO_EMAIL)
        ).strip()
        configured_password = str(st.secrets.get("PRI_DEMO_PASSWORD", ""))
    except Exception:
        return "", ""
    return configured_email, configured_password


def show_demo_login() -> bool:
    """Render the login gate and return whether this session is authenticated."""
    if st.session_state.get(DEMO_SESSION_KEY) is True:
        return True

    configured_email, configured_password = _configured_credentials()
    st.markdown(
        """
        <div style="max-width:560px;margin:8vh auto 1rem;">
          <div style="color:#45cdbb;font-size:.75rem;font-weight:800;
                      letter-spacing:.18em;">PANAMA RETAIL INTELLIGENCE</div>
          <h1 style="margin:.45rem 0;">Acceso a PRI Demo Center</h1>
          <p style="color:#9db0c2;">Ingresa con las credenciales compartidas
          de demostración que te proporcionó el equipo PRI.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not configured_password:
        st.error(
            "El acceso de demostración todavía no está configurado. "
            "El administrador debe definir PRI_DEMO_PASSWORD en los secretos "
            "de la aplicación Streamlit."
        )
        return False

    with st.form("pri_demo_shared_login", clear_on_submit=True):
        email = st.text_input("Correo de acceso", value=DEFAULT_DEMO_EMAIL)
        password = st.text_input("Clave de acceso", type="password")
        submitted = st.form_submit_button(
            "Entrar a la demostración", use_container_width=True
        )

    if submitted:
        if credentials_match(
            email, password, configured_email, configured_password
        ):
            st.session_state[DEMO_SESSION_KEY] = True
            st.rerun()
        else:
            st.error("Correo o clave incorrectos.")

    st.caption(
        "Acceso compartido de demostración. No es una cuenta de cliente "
        "ni concede acceso a información de producción."
    )
    return False


def logout_demo() -> None:
    """End the current browser session's demo access."""
    st.session_state.pop(DEMO_SESSION_KEY, None)
