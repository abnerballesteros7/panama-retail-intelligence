import streamlit as st

from src.login_view import show_login
from src.super_admin import show_super_admin
from src.pri_ai import mostrar_pri_ai
from src.auth import logout, validate_session

# ==========================================================
# CONFIGURACIÓN
# ==========================================================

st.set_page_config(
    page_title="PRI | Panama Retail Intelligence",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ==========================================================
# SESIÓN Y AUTENTICACIÓN
# ==========================================================

if "profile" not in st.session_state or "user" not in st.session_state:
    show_login()
    st.stop()

# La sesión de Streamlit es solo una caché. Supabase vuelve a verificar
# la identidad y el estado actual de la cuenta en cada ejecución protegida.
if not validate_session():
    st.warning(
        "Tu sesión expiró o tu cuenta ya no tiene autorización activa. "
        "Inicia sesión nuevamente."
    )
    show_login()
    st.stop()

profile = st.session_state["profile"]

# ==========================================================
# CONTROL DE ACCESO
# ==========================================================

if not profile.get("is_active"):
    logout()
    st.error("Tu cuenta está inactiva. Contacta al administrador.")
    st.stop()

role = str(profile.get("role") or "").strip().lower()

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

    # La vista previa comercial solo puede abrirla el Super Admin.
    # Utiliza datos sintéticos locales y no consulta tablas de clientes.
    if st.session_state.get("pri_commercial_demo_open") is True:
        from src.commercial_demo import show_commercial_demo
        show_commercial_demo()
    else:
        st.sidebar.divider()
        if st.sidebar.button(
            "▥  Vista previa comercial",
            key="pri_open_commercial_demo",
            use_container_width=True,
        ):
            st.session_state["pri_commercial_demo_open"] = True
            st.rerun()

        # Centro de control global
        show_super_admin()

elif role in ("owner", "manager", "analyst", "employee"):

    # Los usuarios de organizaciones no pueden abrir el entorno de
    # demostración ni acceder a datos sintéticos de otras cuentas.
    st.session_state.pop("pri_commercial_demo_open", None)

    st.sidebar.caption("WORKSPACE")
    pagina_workspace = st.sidebar.radio(
        "Navegación",
        ["Inicio", "PRI AI"],
        key=f"pri_workspace_navigation_{role}",
        label_visibility="collapsed"
    )

    if pagina_workspace == "PRI AI":
        mostrar_pri_ai()
    else:
        st.title("PRI Business Dashboard")

        titulos = {
            "owner": "Panel de propietario",
            "manager": "Panel de administración operativa",
            "analyst": "Panel de análisis empresarial",
            "employee": "Panel de operaciones"
        }
        st.subheader(titulos[role])
        st.info("Tu dashboard operativo está en desarrollo.")

else:

    logout()
    st.error(
        "Tu cuenta no tiene un rol válido. "
        "Contacta al administrador de PRI."
    )
    st.stop()

# ==========================================================
# CERRAR SESIÓN
# ==========================================================

if st.sidebar.button("Cerrar sesión", key="pri_logout"):
    logout()
    st.rerun()
