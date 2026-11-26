
import streamlit as st

from src.supabase_client import get_supabase_client


def show_super_admin():

    supabase = get_supabase_client()

    # ==========================================
    # DISEÑO VISUAL PRI
    # ==========================================

    st.markdown("""
        <style>

        /* ======================================
           FONDO GENERAL
        ====================================== */

        .stApp,
        [data-testid="stAppViewContainer"] {
            background-color: #101B2B !important;
            color: #EAF1F8 !important;
            font-size: 16px !important;
        }

        header[data-testid="stHeader"] {
            background-color: #101B2B !important;
            border-bottom: 1px solid #1E3047;
        }

        [data-testid="stToolbar"] {
            background-color: #101B2B !important;
        }

        [data-testid="stDecoration"] {
            background-color: #55C5B4 !important;
        }

        [data-testid="stMainBlockContainer"] {
            max-width: 1500px;
            padding-top: 3.5rem !important;
            padding-bottom: 1.5rem !important;
            padding-left: 2rem !important;
            padding-right: 2rem !important;
            box-sizing: border-box;
        }

        /* ======================================
           SCROLLBAR
        ====================================== */

        ::-webkit-scrollbar {
            width: 9px;
            height: 9px;
        }

        ::-webkit-scrollbar-track {
            background: #0B1523;
        }

        ::-webkit-scrollbar-thumb {
            background: #30445B;
            border-radius: 8px;
        }

        ::-webkit-scrollbar-thumb:hover {
            background: #55C5B4;
        }

        /* ======================================
           BARRA LATERAL
        ====================================== */

        [data-testid="stSidebar"] {
            background: linear-gradient(
                180deg, #0B1523 0%, #0E1A2B 100%
            ) !important;
            border-right: 1px solid #1E3047;
        }

        [data-testid="stSidebar"] * {
            color: #EAF1F8;
        }

        [data-testid="stSidebar"] [data-testid="stCaptionContainer"],
        [data-testid="stSidebar"] [data-testid="stCaptionContainer"] * {
            color: #91A6BA !important;
            font-size: 13px !important;
            font-weight: 600;
            letter-spacing: 1px;
        }

        [data-testid="stSidebar"] .stButton {
            margin-bottom: -5px;
        }

        [data-testid="stSidebar"] div.stButton > button {
            min-height: 44px !important;
            padding: 8px 14px !important;
            font-size: 15px !important;
            background-color: transparent !important;
            border: 1px solid #1E3047 !important;
        }

        [data-testid="stSidebar"] div.stButton > button:hover {
            background-color: #16293D !important;
            border-color: #55C5B4 !important;
            transform: translateX(3px);
        }

        /* ======================================
           MARCA PRI
        ====================================== */

        .pri-brand {
            color: #55C5B4 !important;
            font-size: 32px;
            font-weight: 800;
            letter-spacing: 3px;
            line-height: 1.2;
        }

        .pri-subtitle {
            color: #7F93A8 !important;
            font-size: 12px;
            letter-spacing: 1.6px;
            margin-top: 4px;
        }

        /* ======================================
           ENCABEZADOS
        ====================================== */

        .pri-heading {
            color: #FFFFFF !important;
            font-size: 34px;
            font-weight: 750;
            line-height: 1.3;
            margin-bottom: 6px;
            letter-spacing: -0.3px;
        }

        .pri-description {
            color: #A8B9CA !important;
            font-size: 16px;
            margin-bottom: 18px;
        }

        h1, h2, h3,
        [data-testid="stMarkdownContainer"] h1,
        [data-testid="stMarkdownContainer"] h2,
        [data-testid="stMarkdownContainer"] h3,
        [data-testid="stSubheader"] {
            color: #FFFFFF !important;
        }

        h1 {
            font-size: 34px !important;
        }

        h2, h3 {
            font-size: 24px !important;
            font-weight: 700 !important;
            margin-top: 0.7rem !important;
            margin-bottom: 1rem !important;
            letter-spacing: -0.2px;
        }

        p, label,
        [data-testid="stMarkdownContainer"] p,
        [data-testid="stMarkdownContainer"] li {
            color: #D5E0EB;
            font-size: 16px !important;
            line-height: 1.6 !important;
        }

        /* ======================================
           TARJETAS KPI
        ====================================== */

        .pri-card {
            position: relative;
            overflow: hidden;
            box-sizing: border-box;
            background: linear-gradient(
                145deg, #1C2E44 0%, #162538 100%
            );
            border: 1px solid #2B4058;
            border-radius: 12px;
            padding: 18px 20px;
            min-height: 112px;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.20);
            transition: transform 0.2s ease, border-color 0.2s ease;
        }

        .pri-card::before {
            content: "";
            position: absolute;
            top: 0;
            left: 0;
            width: 100%;
            height: 3px;
            background: linear-gradient(90deg, #55C5B4, #3A8FB7);
        }

        .pri-card:hover {
            transform: translateY(-2px);
            border-color: #55C5B4;
        }

        .pri-card-title {
            color: #9FB2C6 !important;
            font-size: 13px;
            font-weight: 600;
            letter-spacing: 0.8px;
        }

        .pri-card-value {
            color: #55C5B4 !important;
            font-size: 30px;
            font-weight: 800;
            margin-top: 7px;
        }

        /* ======================================
           BOTONES
        ====================================== */

        div.stButton > button {
            background-color: #1A2A3D !important;
            color: #FFFFFF !important;
            border: 1px solid #30445B !important;
            border-radius: 8px !important;
            min-height: 44px !important;
            padding: 8px 16px !important;
            font-size: 15px !important;
            font-weight: 600 !important;
            transition: all 0.2s ease;
        }

        div.stButton > button:hover {
            background-color: #245064 !important;
            color: #FFFFFF !important;
            border-color: #55C5B4 !important;
            box-shadow: 0 4px 14px rgba(85, 197, 180, 0.18);
        }

        div.stButton > button:active {
            transform: scale(0.98);
        }

        div.stButton > button p {
            color: #FFFFFF !important;
            font-size: 15px !important;
        }

        /* ======================================
           TARJETAS INFORMATIVAS
        ====================================== */

        [data-testid="stAlert"] {
            background-color: transparent !important;
            border: none !important;
            padding: 0 !important;
        }

        [data-testid="stAlertContainer"],
        [data-testid="stAlert"] > div {
            background: linear-gradient(
                145deg, #1C2E44 0%, #162538 100%
            ) !important;
            border: 1px solid #2B4058 !important;
            border-left: 4px solid #55C5B4 !important;
            border-radius: 12px !important;
            padding: 15px 18px !important;
            box-shadow: 0 4px 14px rgba(0, 0, 0, 0.2);
        }

        [data-testid="stAlertContainer"] *,
        [data-testid="stAlert"] p,
        [data-testid="stAlert"] [data-testid="stMarkdownContainer"] * {
            color: #DCE7F2 !important;
            font-size: 15px !important;
            background: transparent !important;
        }

        [data-testid="stAlertContainer"] strong {
            color: #FFFFFF !important;
            font-size: 16px !important;
        }

        [data-testid="stSidebar"] [data-testid="stAlertContainer"],
        [data-testid="stSidebar"] [data-testid="stAlert"] > div {
            background: rgba(85, 197, 180, 0.12) !important;
            border: 1px solid rgba(85, 197, 180, 0.45) !important;
            border-left: 4px solid #55C5B4 !important;
            padding: 12px 15px !important;
        }

        [data-testid="stSidebar"] [data-testid="stAlertContainer"] * {
            color: #7FE0D0 !important;
            font-weight: 600 !important;
        }

        /* ======================================
           TABLAS
        ====================================== */

        [data-testid="stDataFrame"] {
            border: 1px solid #30445B;
            border-radius: 12px;
            overflow: hidden;
            box-shadow: 0 4px 14px rgba(0, 0, 0, 0.2);
        }

        /* ======================================
           INPUTS Y SELECTORES
        ====================================== */

        [data-testid="stTextInput"] input,
        [data-testid="stNumberInput"] input,
        [data-testid="stSelectbox"] div,
        [data-testid="stTextArea"] textarea {
            font-size: 15px !important;
        }

        /* ======================================
           PIE DE PÁGINA Y CAPTIONS
        ====================================== */

        [data-testid="stCaptionContainer"] {
            color: #91A6BA !important;
            font-size: 13px !important;
        }

        /* ======================================
           SEPARADORES
        ====================================== */

        hr {
            border-color: #243850 !important;
            margin-top: 0.9rem !important;
            margin-bottom: 0.9rem !important;
        }

        /* ======================================
           RESPONSIVE
        ====================================== */

        @media (max-width: 768px) {

            [data-testid="stMainBlockContainer"] {
                padding: 2rem 1rem 1rem 1rem !important;
            }

            .pri-heading {
                font-size: 28px;
            }

            .pri-description {
                font-size: 15px;
            }

            .pri-card-value {
                font-size: 26px;
            }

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

        col1, col2, col3 = st.columns(3, gap="medium")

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

        st.divider()

        st.subheader("Administración de PRI")

        col1, col2 = st.columns(2, gap="medium")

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

        col3, col4 = st.columns(2, gap="medium")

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
