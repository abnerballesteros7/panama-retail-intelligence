import streamlit as st

from src.supabase_client import get_supabase_client


def show_super_admin():

    supabase = get_supabase_client()

    # ==========================================
    # DISEÑO VISUAL PRI
    # ==========================================

    st.markdown("""
        <style>
        .stApp {
            background-color: #101B2B;
        }

        [data-testid="stSidebar"] {
            background-color: #0B1523;
        }

        .pri-brand {
            color: #55C5B4;
            font-size: 27px;
            font-weight: 800;
            letter-spacing: 2px;
        }

        .pri-subtitle {
            color: #9AABBC;
            font-size: 12px;
            letter-spacing: 1px;
        }

        .pri-heading {
            color: #FFFFFF;
            font-size: 30px;
            font-weight: 700;
        }

        .pri-description {
            color: #A8B9CA;
            font-size: 14px;
        }

        .pri-card {
            background: #1A2A3D;
            border: 1px solid #30445B;
            border-radius: 14px;
            padding: 22px;
            min-height: 125px;
        }

        .pri-card-title {
            color: #9AABBC;
            font-size: 13px;
        }

        .pri-card-value {
            color: #55C5B4;
            font-size: 29px;
            font-weight: 700;
            margin-top: 10px;
        }

        div.stButton > button {
            background-color: #1A2A3D;
            color: white;
            border: 1px solid #30445B;
            border-radius: 9px;
            min-height: 43px;
        }

        div.stButton > button:hover {
            background-color: #245064;
            color: white;
            border-color: #55C5B4;
        }

        h1, h2, h3 {
            color: #FFFFFF;
        }

        </style>
    """, unsafe_allow_html=True)

    # ==========================================
    # NAVEGACIÓN
    # ==========================================

    if "admin_page" not in st.session_state:
        st.session_state["admin_page"] = "Inicio"

    with st.sidebar:

        st.markdown(
            '<div class="pri-brand">PRI</div>',
            unsafe_allow_html=True
        )

        st.markdown(
            '<div class="pri-subtitle">PANAMA RETAIL INTELLIGENCE</div>',
            unsafe_allow_html=True
        )

        st.divider()

        st.caption("MENÚ PRINCIPAL")

        pages = [
            ("Inicio", "🏠 Inicio"),
            ("Supermercados", "🏬 Supermercados"),
            ("Usuarios", "👥 Usuarios"),
            ("Suscripciones", "💳 Suscripciones"),
            ("Configuración", "⚙️ Configuración")
        ]

        for page, label in pages:

            if st.button(
                label,
                key=f"nav_{page}",
                use_container_width=True
            ):
                st.session_state["admin_page"] = page
                st.rerun()

        st.divider()

        st.caption("PANEL GLOBAL")
        st.success("Super Admin")

    current_page = st.session_state["admin_page"]

    # ==========================================
    # ENCABEZADO
    # ==========================================

    st.markdown(
        '<div class="pri-heading">Centro de control</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="pri-description">'
        'Administración global de Panama Retail Intelligence'
        '</div>',
        unsafe_allow_html=True
    )

    st.write("")

    # ==========================================
    # OBTENER ESTADÍSTICAS
    # ==========================================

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

        st.warning(
            "No se pudieron actualizar las estadísticas."
        )

    # ==========================================
    # PÁGINA INICIO
    # ==========================================

    if current_page == "Inicio":

        st.subheader("Resumen de la plataforma")

        col1, col2, col3 = st.columns(3)

        with col1:
            st.markdown(f"""
                <div class="pri-card">
                    <div class="pri-card-title">
                        SUPERMERCADOS
                    </div>
                    <div class="pri-card-value">
                        {total_supermarkets}
                    </div>
                </div>
            """, unsafe_allow_html=True)

        with col2:
            st.markdown(f"""
                <div class="pri-card">
                    <div class="pri-card-title">
                        USUARIOS REGISTRADOS
                    </div>
                    <div class="pri-card-value">
                        {total_users}
                    </div>
                </div>
            """, unsafe_allow_html=True)

        with col3:
            st.markdown("""
                <div class="pri-card">
                    <div class="pri-card-title">
                        NIVEL DE ACCESO
                    </div>
                    <div class="pri-card-value">
                        ADMIN
                    </div>
                </div>
            """, unsafe_allow_html=True)

        st.write("")
        st.divider()

        st.subheader("Administración de PRI")

        col1, col2 = st.columns(2)

        with col1:
            st.info(
                "🏬 **Supermercados**\n\n"
                "Consulta los supermercados registrados."
            )

            if st.button(
                "Ver supermercados",
                use_container_width=True
            ):
                st.session_state["admin_page"] = "Supermercados"
                st.rerun()

        with col2:
            st.info(
                "👥 **Usuarios**\n\n"
                "Consulta las cuentas y sus roles."
            )

            if st.button(
                "Ver usuarios",
                use_container_width=True
            ):
                st.session_state["admin_page"] = "Usuarios"
                st.rerun()

        col3, col4 = st.columns(2)

        with col3:
            st.info(
                "💳 **Suscripciones**\n\n"
                "Consulta los planes comerciales."
            )

            if st.button(
                "Ver suscripciones",
                use_container_width=True
            ):
                st.session_state["admin_page"] = "Suscripciones"
                st.rerun()

        with col4:
            st.info(
                "⚙️ **Configuración**\n\n"
                "Opciones generales de la plataforma."
            )

            if st.button(
                "Abrir configuración",
                use_container_width=True
            ):
                st.session_state["admin_page"] = "Configuración"
                st.rerun()

    # ==========================================
    # PÁGINA SUPERMERCADOS
    # ==========================================

    elif current_page == "Supermercados":

        st.subheader("🏬 Gestión de supermercados")

        try:

            response = (
                supabase.table("Supermarkets")
                .select(
                    "id, name, slug, contact_email, "
                    "is_active, subscription_plan"
                )
                .order("id")
                .execute()
            )

            if response.data:
                st.dataframe(
                    response.data,
                    use_container_width=True,
                    hide_index=True
                )
            else:
                st.info(
                    "Todavía no hay supermercados registrados."
                )

        except Exception:
            st.error(
                "No se pudieron cargar los supermercados."
            )

    # ==========================================
    # PÁGINA USUARIOS
    # ==========================================

    elif current_page == "Usuarios":

        st.subheader("👥 Gestión de usuarios")

        try:

            response = (
                supabase.table("profiles")
                .select(
                    "id, full_name, role, "
                    "is_active, supermarket_id"
                )
                .execute()
            )

            if response.data:
                st.dataframe(
                    response.data,
                    use_container_width=True,
                    hide_index=True
                )
            else:
                st.info("No hay usuarios registrados.")

        except Exception:
            st.error(
                "No se pudieron cargar los usuarios."
            )

    # ==========================================
    # PÁGINA SUSCRIPCIONES
    # ==========================================

    elif current_page == "Suscripciones":

        st.subheader("💳 Planes y suscripciones")

        st.info(
            "Aquí construiremos la administración "
            "de los planes comerciales de PRI."
        )

        st.write("Planes previstos:")

        st.markdown("""
        - **Free:** acceso inicial.
        - **Basic:** herramientas esenciales.
        - **Professional:** analítica avanzada.
        - **Enterprise:** solución empresarial.
        """)

        st.caption(
            "Estos planes son una propuesta inicial, "
            "todavía no están implementados."
        )

    # ==========================================
    # PÁGINA CONFIGURACIÓN
    # ==========================================

    elif current_page == "Configuración":

        st.subheader("⚙️ Configuración de PRI")

        st.info(
            "Aquí construiremos los ajustes globales "
            "y controles de la plataforma."
        )

    # ==========================================
    # PIE DE PÁGINA
    # ==========================================

    st.divider()

    st.caption(
        "PRI · Panama Retail Intelligence · Panel de administración"
    )
