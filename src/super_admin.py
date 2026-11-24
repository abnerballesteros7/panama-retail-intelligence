import streamlit as st

from src.supabase_client import get_supabase_client


def show_super_admin():

    supabase = get_supabase_client()

    st.markdown("""
        <style>
        .main-title {
            font-size: 32px;
            font-weight: 700;
            color: #55C5B4;
            margin-bottom: 0;
        }
        .subtitle {
            color: #9AABBC;
            font-size: 14px;
            margin-top: 4px;
        }
        </style>
    """, unsafe_allow_html=True)

    st.markdown(
        '<p class="main-title">PRI | Centro de control</p>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<p class="subtitle">Administración global de Panama Retail Intelligence</p>',
        unsafe_allow_html=True
    )

    st.divider()

    st.subheader("Resumen de la plataforma")

    try:
        supermarkets = (
            supabase.table("Supermarkets")
            .select("id", count="exact")
            .execute()
        )

        profiles = (
            supabase.table("profiles")
            .select("id", count="exact")
            .execute()
        )

        total_supermarkets = supermarkets.count or 0
        total_users = profiles.count or 0

    except Exception:
        total_supermarkets = 0
        total_users = 0
        st.warning("No se pudieron cargar algunas estadísticas.")

    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric("Supermercados registrados", total_supermarkets)

    with col2:
        st.metric("Usuarios registrados", total_users)

    with col3:
        st.metric("Tu nivel de acceso", "SUPER ADMIN")

    st.divider()

    st.subheader("Administración")

    col1, col2 = st.columns(2)

    with col1:
        with st.container(border=True):
            st.subheader("🏬 Supermercados")
            st.write("Registro y administración de empresas.")
            st.caption("Gestión de clientes de PRI")

    with col2:
        with st.container(border=True):
            st.subheader("👥 Usuarios y administradores")
            st.write("Control de cuentas, roles y permisos.")
            st.caption("Gestión de accesos")

    col3, col4 = st.columns(2)

    with col3:
        with st.container(border=True):
            st.subheader("💳 Planes y suscripciones")
            st.write("Administración de los planes comerciales.")
            st.caption("Gestión de suscripciones")

    with col4:
        with st.container(border=True):
            st.subheader("⚙️ Configuración")
            st.write("Configuración general de la plataforma.")
            st.caption("Control del sistema")

    st.divider()

    st.caption(
        "Panama Retail Intelligence · Centro de administración"
    )
