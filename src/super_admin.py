
import streamlit as st

from src.supabase_client import get_supabase_client


def show_super_admin():

    supabase = get_supabase_client()

    # ==========================================
    # DISEÑO VISUAL PRI - TIPOGRAFÍA Y COLORES
    # ==========================================

    st.markdown("""
    <style>

    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    /* ======================================
       CONFIGURACIÓN GENERAL
    ====================================== */

    .stApp,
    .stApp * {
        font-family: 'Inter', sans-serif !important;
    }

    .stApp,
    [data-testid="stAppViewContainer"] {
        background-color: #101B2B;
        color: #F1F5F9;
    }

    [data-testid="stMainBlockContainer"] {
        padding-top: 3.5rem;
        padding-bottom: 3rem;
        max-width: 1500px;
    }

    /* ======================================
       SIDEBAR
    ====================================== */

    [data-testid="stSidebar"] {
        background-color: #0B1523;
        border-right: 1px solid #24364B;
    }

    [data-testid="stSidebar"] > div:first-child {
        background-color: #0B1523;
    }

    [data-testid="stSidebar"] p,
    [data-testid="stSidebar"] label {
        color: #D7E2EF !important;
        font-size: 15px !important;
    }

    [data-testid="stSidebar"] div.stButton > button {
        width: 100%;
        min-height: 46px;
        background-color: transparent;
        border: 1px solid #263A50;
        border-radius: 10px;
        color: #D7E2EF;
        font-size: 15px !important;
        font-weight: 600;
        text-align: left;
        transition: 0.2s ease;
    }

    [data-testid="stSidebar"] div.stButton > button:hover {
        background-color: #1C2E44;
        border-color: #55C5B4;
        color: #55C5B4;
    }

    /* ======================================
       MARCA PRI
    ====================================== */

    .pri-brand {
        color: #55C5B4;
        font-size: 34px;
        font-weight: 800;
        letter-spacing: -1px;
        margin-bottom: -8px;
    }

    .pri-subtitle {
        color: #94A8BD;
        font-size: 12px;
        font-weight: 600;
        letter-spacing: 2px;
        text-transform: uppercase;
    }

    /* ======================================
       TÍTULOS
    ====================================== */

    .pri-heading {
        color: #F1F5F9;
        font-size: 38px !important;
        font-weight: 800 !important;
        letter-spacing: -0.8px;
        margin-bottom: 5px;
    }

    .pri-description {
        color: #9FB0C3;
        font-size: 17px !important;
        line-height: 1.6;
        margin-bottom: 25px;
    }

    h1, h2, h3,
    [data-testid="stSubheader"] {
        color: #F1F5F9 !important;
        font-weight: 750 !important;
        letter-spacing: -0.4px;
    }

    h2, h3,
    [data-testid="stSubheader"] {
        font-size: 27px !important;
    }

    p, label,
    [data-testid="stMarkdownContainer"] p,
    [data-testid="stMarkdownContainer"] li {
        font-size: 17px;
    }

    /* ======================================
       TARJETAS KPI
    ====================================== */

    .pri-kpi {
        background: linear-gradient(145deg, #1C2E44, #162538);
        border: 1px solid #2B4058;
        border-radius: 15px;
        padding: 22px;
        min-height: 125px;
        margin-bottom: 10px;
    }

    .pri-card-title {
        color: #9FB0C3;
        font-size: 14px;
        font-weight: 600;
        margin-bottom: 12px;
    }

    .pri-card-value {
        color: #55C5B4;
        font-size: 32px;
        font-weight: 800;
        letter-spacing: -1px;
    }

    /* ======================================
       CONTENEDORES Y SEPARADORES
    ====================================== */

    .pri-section {
        background-color: #162538;
        border: 1px solid #293D53;
        border-radius: 14px;
        padding: 22px;
        margin-bottom: 18px;
    }

    .pri-divider {
        border: none;
        border-top: 1px solid #293D53;
        margin: 25px 0;
    }

    /* ======================================
       BOTONES PRINCIPALES
    ====================================== */

    div.stButton > button {
        min-height: 44px;
        border-radius: 9px;
        font-size: 16px !important;
        font-weight: 600 !important;
        transition: 0.2s ease;
    }

    div.stButton > button[kind="primary"] {
        background-color: #55C5B4;
        border: 1px solid #55C5B4;
        color: #101B2B;
    }

    div.stButton > button[kind="primary"]:hover {
        background-color: #70D8C8;
        border-color: #70D8C8;
        color: #101B2B;
    }

    /* ======================================
       TABLAS
    ====================================== */

    [data-testid="stDataFrame"] {
        border: 1px solid #293D53;
        border-radius: 10px;
        overflow: hidden;
    }

    /* ======================================
       CAMPOS
    ====================================== */

    input, textarea {
        font-size: 16px !important;
    }

    [data-baseweb="select"] {
        font-size: 16px !important;
    }

    /* ======================================
       MENSAJES
    ====================================== */

    [data-testid="stAlert"] {
        border-radius: 10px;
        font-size: 15px;
    }

    /* ======================================
       PIE DE PÁGINA
    ====================================== */

    .pri-footer {
        color: #71869D;
        font-size: 12px;
        text-align: center;
        padding-top: 25px;
        padding-bottom: 10px;
    }

    /* ======================================
       RESPONSIVE
    ====================================== */

    @media (max-width: 768px) {
        .pri-heading {
            font-size: 28px !important;
        }

        h2, h3 {
            font-size: 23px !important;
        }

        .pri-kpi {
            padding: 17px;
        }

        .pri-card-value {
            font-size: 27px;
        }
    }

    </style>
    """, unsafe_allow_html=True)

    # ==========================================
    # FUNCIONES AUXILIARES
    # ==========================================

    def get_count(table_name):
        try:
            response = (
                supabase
                .table(table_name)
                .select("id", count="exact")
                .execute()
            )
            return response.count or 0
        except Exception:
            return 0

    def show_kpi(title, value):
        st.markdown(f"""
        <div class="pri-kpi">
            <div class="pri-card-title">{title}</div>
            <div class="pri-card-value">{value}</div>
        </div>
        """, unsafe_allow_html=True)

    # ==========================================
    # DATOS GENERALES
    # ==========================================

    total_organizations = get_count("organizations")
    total_supermarkets = get_count("Supermarkets")
    total_users = get_count("profiles")

    # ==========================================
    # SIDEBAR - IDENTIDAD PRI
    # ==========================================

    with st.sidebar:

        st.markdown("""
        <div style="padding: 10px 0 25px 0;">
            <div class="pri-brand">PRI</div>
            <div class="pri-subtitle">Panama Retail Intelligence</div>
        </div>
        """, unsafe_allow_html=True)

        st.markdown("---")

        st.markdown("### Centro de control")

        page = st.radio(
            "Navegación",
            [
                "Inicio",
                "Supermercados",
                "Usuarios",
                "Suscripciones",
                "Configuración"
            ],
            label_visibility="collapsed"
        )

        st.markdown("---")

        st.markdown("""
        <div style="
            background-color:#162538;
            border:1px solid #293D53;
            border-radius:10px;
            padding:13px;
            margin-top:10px;
        ">
            <div style="color:#55C5B4;font-weight:700;font-size:13px;">
                SESIÓN ADMINISTRATIVA
            </div>
            <div style="color:#9FB0C3;font-size:12px;margin-top:5px;">
                Super Administrador PRI
            </div>
        </div>
        """, unsafe_allow_html=True)

    # ==========================================
    # ENCABEZADO PRINCIPAL
    # ==========================================

    st.markdown(
        '<div class="pri-heading">Centro de control</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="pri-description">'
        'Administración general de la plataforma Panama Retail Intelligence.'
        '</div>',
        unsafe_allow_html=True
    )

    # ==========================================
    # PÁGINA: INICIO
    # ==========================================

    if page == "Inicio":

        st.subheader("Resumen general")

        st.caption(
            "Indicadores generales de la plataforma PRI."
        )

        col1, col2, col3 = st.columns(3)

        with col1:
            show_kpi(
                "Organizaciones registradas",
                total_organizations
            )

        with col2:
            show_kpi(
                "Supermercados registrados",
                total_supermarkets
            )

        with col3:
            show_kpi(
                "Usuarios registrados",
                total_users
            )

        st.markdown('<hr class="pri-divider">', unsafe_allow_html=True)

        st.subheader("Administración de la plataforma")

        st.markdown(
            "Desde este panel puedes administrar los principales "
            "componentes de Panama Retail Intelligence."
        )

        col1, col2 = st.columns(2)

        with col1:
            st.markdown("""
            <div class="pri-section">
                <h3>🏢 Supermercados</h3>
                <p style="color:#9FB0C3;">
                    Consulta los supermercados registrados en PRI
                    y supervisa su estado.
                </p>
            </div>
            """, unsafe_allow_html=True)

            if st.button(
                "Administrar supermercados",
                key="go_supermarkets",
                use_container_width=True
            ):
                st.session_state["pri_admin_page"] = "Supermercados"
                st.rerun()

        with col2:
            st.markdown("""
            <div class="pri-section">
                <h3>👥 Usuarios</h3>
                <p style="color:#9FB0C3;">
                    Consulta los perfiles y el estado de los usuarios
                    registrados en la plataforma.
                </p>
            </div>
            """, unsafe_allow_html=True)

            if st.button(
                "Administrar usuarios",
                key="go_users",
                use_container_width=True
            ):
                st.session_state["pri_admin_page"] = "Usuarios"
                st.rerun()

        col3, col4 = st.columns(2)

        with col3:
            st.markdown("""
            <div class="pri-section">
                <h3>💳 Suscripciones</h3>
                <p style="color:#9FB0C3;">
                    Sección destinada a la administración de los
                    planes y suscripciones de las organizaciones.
                </p>
            </div>
            """, unsafe_allow_html=True)

            if st.button(
                "Ver suscripciones",
                key="go_subscriptions",
                use_container_width=True
            ):
                st.session_state["pri_admin_page"] = "Suscripciones"
                st.rerun()

        with col4:
            st.markdown("""
            <div class="pri-section">
                <h3>⚙️ Configuración</h3>
                <p style="color:#9FB0C3;">
                    Espacio para las configuraciones generales
                    y administrativas de PRI.
                </p>
            </div>
            """, unsafe_allow_html=True)

            if st.button(
                "Abrir configuración",
                key="go_settings",
                use_container_width=True
            ):
                st.session_state["pri_admin_page"] = "Configuración"
                st.rerun()

    # ==========================================
    # PÁGINA: SUPERMERCADOS
    # ==========================================

    elif page == "Supermercados":

        st.subheader("Gestión de supermercados")

        st.caption(
            "Consulta los supermercados registrados en la plataforma."
        )

        try:
            response = (
                supabase
                .table("Supermarkets")
                .select(
                    "id, name, slug, contact_email, "
                    "is_active, subscription_plan"
                )
                .order("id")
                .execute()
            )

            supermarkets = response.data or []

            if supermarkets:

                st.markdown(
                    f"**Total de registros:** {len(supermarkets)}"
                )

                st.dataframe(
                    supermarkets,
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "id": st.column_config.NumberColumn(
                            "ID"
                        ),
                        "name": st.column_config.TextColumn(
                            "Nombre"
                        ),
                        "slug": st.column_config.TextColumn(
                            "Identificador"
                        ),
                        "contact_email": st.column_config.TextColumn(
                            "Correo de contacto"
                        ),
                        "is_active": st.column_config.CheckboxColumn(
                            "Activo"
                        ),
                        "subscription_plan": st.column_config.TextColumn(
                            "Plan"
                        )
                    }
                )

            else:
                st.info(
                    "Todavía no hay supermercados registrados."
                )

        except Exception as e:
            st.error(
                f"No se pudieron cargar los supermercados: {e}"
            )

    # ==========================================
    # PÁGINA: USUARIOS
    # ==========================================

    elif page == "Usuarios":

        st.subheader("Gestión de usuarios")

        st.caption(
            "Consulta los perfiles y estados de los usuarios de PRI."
        )

        try:
            response = (
                supabase
                .table("profiles")
                .select(
                    "id, full_name, role, is_active, supermarket_id"
                )
                .execute()
            )

            users = response.data or []

            if users:

                st.markdown(
                    f"**Total de usuarios:** {len(users)}"
                )

                st.dataframe(
                    users,
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "id": st.column_config.TextColumn(
                            "ID de usuario"
                        ),
                        "full_name": st.column_config.TextColumn(
                            "Nombre completo"
                        ),
                        "role": st.column_config.TextColumn(
                            "Rol"
                        ),
                        "is_active": st.column_config.CheckboxColumn(
                            "Activo"
                        ),
                        "supermarket_id": st.column_config.NumberColumn(
                            "ID del supermercado"
                        )
                    }
                )

            else:
                st.info(
                    "Todavía no hay usuarios registrados."
                )

        except Exception as e:
            st.error(
                f"No se pudieron cargar los usuarios: {e}"
            )

    # ==========================================
    # PÁGINA: SUSCRIPCIONES
    # ==========================================

    elif page == "Suscripciones":

        st.subheader("Gestión de suscripciones")

        st.markdown("""
        <div class="pri-section">
            <h3>Administración de planes</h3>
            <p style="color:#9FB0C3;">
                En esta sección se implementará la gestión comercial
                de PRI: planes, límites, estados de suscripción,
                renovaciones y facturación.
            </p>
        </div>
        """, unsafe_allow_html=True)

        st.info(
            "Módulo pendiente de implementación. "
            "La estructura actual de organizaciones y supermercados "
            "se mantiene intacta."
        )

    # ==========================================
    # PÁGINA: CONFIGURACIÓN
    # ==========================================

    elif page == "Configuración":

        st.subheader("Configuración de PRI")

        st.markdown("""
        <div class="pri-section">
            <h3>Configuración general</h3>
            <p style="color:#9FB0C3;">
                Aquí se incorporarán las herramientas de configuración
                global de la plataforma, seguridad, parámetros generales
                y mantenimiento administrativo.
            </p>
        </div>
        """, unsafe_allow_html=True)

        st.info(
            "Módulo pendiente de implementación."
        )

    # ==========================================
    # PIE DE PÁGINA
    # ==========================================

    st.markdown('<hr class="pri-divider">', unsafe_allow_html=True)

    st.markdown("""
    <div class="pri-footer">
        PRI · Panama Retail Intelligence
        <br>
        Plataforma de inteligencia para el sector retail panameño
    </div>
    """, unsafe_allow_html=True)
