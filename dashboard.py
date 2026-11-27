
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

role = profile.get("role")

# ==========================================================
# IDENTIDAD DEL USUARIO
# ==========================================================

if role != "super_admin":
    st.sidebar.write(
        f"Sesión: {profile.get('full_name') or 'Usuario'}"
    )

# ==========================================================
# ENRUTAMIENTO DE DASHBOARDS
# ==========================================================

if role == "super_admin":

    # Centro de control global
    show_super_admin()

elif role == "owner":

    st.title("PRI Business Dashboard")
    st.subheader("Panel de propietario")
    st.info(
        "Tu dashboard de organización está en desarrollo."
    )

elif role == "manager":

    st.title("PRI Business Dashboard")
    st.subheader("Panel de administración operativa")
    st.info(
        "Tu dashboard de Manager está en desarrollo."
    )

elif role == "analyst":

    st.title("PRI Business Dashboard")
    st.subheader("Panel de análisis empresarial")
    st.info(
        "Tu dashboard de Analyst está en desarrollo."
    )

elif role == "employee":

    st.title("PRI Business Dashboard")
    st.subheader("Panel de operaciones")
    st.info(
        "Tu dashboard de Employee está en desarrollo."
    )

else:

    st.error(
        "Tu cuenta no tiene un rol válido. "
        "Contacta al administrador de PRI."
    )

# ==========================================================
# CERRAR SESIÓN
# ==========================================================

if st.sidebar.button("Cerrar sesión", key="pri_logout"):
    logout()
    st.rerun()
