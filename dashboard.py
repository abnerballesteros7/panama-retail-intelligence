
import streamlit as st

from src.login_view import show_login
from src.super_admin import show_super_admin
from src.auth import logout

# ==========================================================
# CONFIGURACIÓN
# ==========================================================

st.set_page_config(
    page_title="PRI | Panama Retail Intelligence",
    page_icon="📊",
    layout="wide"
)

# ==========================================================
# SESIÓN Y AUTENTICACIÓN
# ==========================================================

if "profile" not in st.session_state:
    show_login()
    st.stop()

profile = st.session_state["profile"]

# ==========================================================
# CONTROL DE ACCESO
# ==========================================================

if not profile.get("is_active"):
    st.error("Tu cuenta está inactiva. Contacta al administrador.")
    st.stop()

# ==========================================================
# PANEL SUPER ADMIN
# ==========================================================

if profile.get("role") == "super_admin":
    show_super_admin()

    if st.sidebar.button("Cerrar sesión"):
        logout()
        st.rerun()

    st.stop()

# ==========================================================
# OTROS ROLES
# ==========================================================

st.title("Panama Retail Intelligence")
st.info(
    "Tu cuenta está autenticada, pero el panel correspondiente "
    "a tu rol todavía está en desarrollo."
)

st.sidebar.write(
    f"Sesión: {profile.get('full_name') or 'Usuario'}"
)

if st.sidebar.button("Cerrar sesión"):
    logout()
    st.rerun()
