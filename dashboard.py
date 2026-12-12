import streamlit as st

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
# DEMOSTRACIÓN COMERCIAL PÚBLICA — DATOS SINTÉTICOS
# ==========================================================
# La ruta ?demo=1 solo renderiza datos locales de demostración.
# Se evalúa antes de cualquier validación de sesión y no crea un cliente
# Supabase ni consulta información de organizaciones.
if st.query_params.get("demo") == "1":
    from src.demo_auth import show_demo_login, logout_demo

    if not show_demo_login():
        st.stop()

    st.sidebar.caption("PRI · DEMO CENTER")
    if st.sidebar.button("Cerrar sesión de demostración", key="pri_demo_logout",
                         use_container_width=True):
        logout_demo()
        st.rerun()

    from src.commercial_demo import show_commercial_demo
    show_commercial_demo(public_mode=True)
    st.stop()

# Importar los módulos autenticados únicamente después de descartar la ruta
# pública de demostración.
from src.login_view import show_login
from src.super_admin import show_super_admin
from src.pri_ai import mostrar_pri_ai
from src.auth import logout, validate_session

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

    from src.workspace import show_workspace
    show_workspace(role)

else:

    logout()
    st.error(
        "Tu cuenta no tiene un rol válido. "
        "Contacta al administrador de PRI."
    )
    st.stop()

# ==========================================================
# ASISTENTE FLOTANTE PRI — solo en rutas autenticadas
# ==========================================================

from src.pri_ai_floating import mostrar_asistente_flotante
from src.supabase_client import get_supabase_client

try:
    _pri_current_module = str(
        st.session_state.get("active_page")
        or st.session_state.get("current_page")
        or ""
    ).strip()
    mostrar_asistente_flotante(
        get_supabase_client(),
        module_context=_pri_current_module or None,
    )
except Exception:
    # The floating UI must never break the authenticated workspace.
    pass

# ==========================================================
# CERRAR SESIÓN
# ==========================================================

if st.sidebar.button("Cerrar sesión", key="pri_logout"):
    logout()
    st.rerun()
