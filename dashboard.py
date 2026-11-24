import streamlit as st
import pandas as pd

from src.supabase_client import get_supabase_client


# ==========================================================
# CONFIGURACIÓN
# ==========================================================

APP_NAME = "PRI"
APP_SUBTITLE = "Panama Retail Intelligence"

HIDE_COLS = {"id", "supermarket_id"}

TEAL = "#14B8A6"
INK = "#102A43"
MUTED = "#52677D"


# ==========================================================
# ESTILOS
# ==========================================================

CSS = """
<style>
.stApp {
    background: #F4F7FA;
    color: #102A43;
}

[data-testid="stSidebar"] {
    background: linear-gradient(
        180deg, #0B1F33 0%, #0A2D40 100%
    );
    border-right: 1px solid #12314A;
}

[data-testid="stSidebar"] * {
    color: #D5E3EE;
}

.pri-brand {
    color: #FFFFFF;
    font-size: 27px;
    font-weight: 800;
    letter-spacing: 2px;
}

.pri-subtitle {
    color: #8FA9C0;
    font-size: 11px;
    letter-spacing: 1px;
}

.pri-heading {
    color: #0F4C5C;
    font-size: 30px;
    font-weight: 700;
}

.pri-description {
    color: #52677D;
    font-size: 14px;
}

.pri-kpi {
    background: #FFFFFF;
    border: 1px solid #E3EAF1;
    border-radius: 14px;
    padding: 20px;
    min-height: 125px;
    box-shadow: 0 2px 5px rgba(16,42,67,.04);
}

.pri-kpi-label {
    color: #52677D;
    font-size: 13px;
}

.pri-kpi-value {
    color: #0F766E;
    font-size: 30px;
    font-weight: 700;
    margin-top: 10px;
}

[data-testid="stVerticalBlockBorderWrapper"] {
    background: #FFFFFF;
    border-radius: 14px;
    border-color: #E3EAF1;
}

[data-testid="stSidebar"] [role="radiogroup"] {
    gap: 5px;
}

[data-testid="stSidebar"] [role="radiogroup"] label {
    padding: 10px 12px;
    border-radius: 10px;
}

[data-testid="stSidebar"] [role="radiogroup"] label:hover {
    background: #12304A;
}

[data-testid="stSidebar"] .stButton button {
    background: transparent;
    border: 1px solid #1B3A57;
    color: #FFFFFF;
    border-radius: 10px;
}

[data-testid="stSidebar"] .stButton button:hover {
    border-color: #2DD4BF;
    color: #2DD4BF;
}

div.stButton > button {
    border-radius: 9px;
}

.block-container {
    padding-top: 2rem;
    padding-bottom: 3rem;
    max-width: 1450px;
}
</style>
"""


# ==========================================================
# CONEXIÓN Y DATOS
# ==========================================================

def load_supermarkets():

    supabase = get_supabase_client()

    response = (
        supabase.table("Supermarkets")
        .select(
            "id, name, slug, contact_email, "
            "is_active, subscription_plan, created_at"
        )
        .order("id")
        .execute()
    )

    columns = [
        "id", "name", "slug", "contact_email",
        "is_active", "subscription_plan", "created_at"
    ]

    return pd.DataFrame(
        response.data or [],
        columns=columns
    )


def load_profiles():

    supabase = get_supabase_client()

    response = (
        supabase.table("profiles")
        .select(
            "id, full_name, role, is_active, "
            "supermarket_id, created_at"
        )
        .order("created_at", desc=True)
        .execute()
    )

    columns = [
        "id", "full_name", "role",
        "is_active", "supermarket_id", "created_at"
    ]

    return pd.DataFrame(
        response.data or [],
        columns=columns
    )


# ==========================================================
# COMPONENTES
# ==========================================================

def page_header(title, subtitle):

    st.markdown(
        f"""
        <div class="pri-heading">{title}</div>
        <div class="pri-description">{subtitle}</div>
        """,
        unsafe_allow_html=True
    )


def kpi_card(label, value):

    st.markdown(
        f"""
        <div class="pri-kpi">
            <div class="pri-kpi-label">{label}</div>
            <div class="pri-kpi-value">{value}</div>
        </div>
        """,
        unsafe_allow_html=True
    )


def prepare_table(df):

    if df.empty:
        return df

    result = df.drop(
        columns=[
            c for c in df.columns
            if c.lower() in HIDE_COLS
        ],
        errors="ignore"
    )

    return result.rename(
        columns=lambda c: str(c).replace("_", " ").capitalize()
    )


def filter_table(df, key, active_filter=False):

    filtered = df.copy()

    col1, col2 = st.columns([2, 1])

    search = col1.text_input(
        "Buscar",
        placeholder="Buscar...",
        key=f"search_{key}"
    )

    if active_filter and "is_active" in filtered.columns:

        status = col2.selectbox(
            "Estado",
            ["Todos", "Activos", "Inactivos"],
            key=f"status_{key}"
        )

        if status == "Activos":
            filtered = filtered[
                filtered["is_active"] == True
            ]

        elif status == "Inactivos":
            filtered = filtered[
                filtered["is_active"] == False
            ]

    if search:

        mask = filtered.astype(str).apply(
            lambda column: column.str.contains(
                search,
                case=False,
                na=False
            )
        ).any(axis=1)

        filtered = filtered[mask]

    return filtered


# ==========================================================
# VISTA GENERAL
# ==========================================================

def view_overview(df_s, df_p):

    page_header(
        "Panel global",
        "Vista general de Panama Retail Intelligence"
    )

    total_supermarkets = len(df_s)
    total_users = len(df_p)

    active_supermarkets = (
        int(df_s["is_active"].sum())
        if "is_active" in df_s.columns else 0
    )

    active_users = (
        int(df_p["is_active"].sum())
        if "is_active" in df_p.columns else 0
    )

    st.write("")

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        kpi_card("Supermercados", total_supermarkets)

    with col2:
        kpi_card("Usuarios registrados", total_users)

    with col3:
        kpi_card("Supermercados activos", active_supermarkets)

    with col4:
        kpi_card("Usuarios activos", active_users)

    st.write("")
    st.divider()

    left, right = st.columns(2)

    with left:

        with st.container(border=True):

            st.subheader("Altas de supermercados")

            if (
                not df_s.empty
                and "created_at" in df_s.columns
            ):

                dates = pd.to_datetime(
                    df_s["created_at"],
                    errors="coerce",
                    utc=True
                ).dt.tz_localize(None)

                monthly = (
                    dates.dropna()
                    .dt.to_period("M")
                    .astype(str)
                    .value_counts()
                    .sort_index()
                )

                if not monthly.empty:
                    st.line_chart(
                        monthly,
                        use_container_width=True
                    )
                else:
                    st.info("Todavía no hay fechas disponibles.")

            else:
                st.info("No hay supermercados registrados.")

    with right:

        with st.container(border=True):

            st.subheader("Usuarios por rol")

            if (
                not df_p.empty
                and "role" in df_p.columns
            ):

                roles = df_p["role"].value_counts()

                st.bar_chart(
                    roles,
                    horizontal=True,
                    use_container_width=True
                )

            else:
                st.info("Todavía no hay usuarios registrados.")

    st.divider()

    st.subheader("Supermercados recientes")

    if not df_s.empty:

        recent = df_s.sort_values(
            "created_at",
            ascending=False
        ).head(5)

        st.dataframe(
            prepare_table(recent),
            use_container_width=True,
            hide_index=True
        )

    else:
        st.info("Todavía no hay supermercados registrados.")


# ==========================================================
# SUPERMERCADOS
# ==========================================================

def view_supermarkets(df_s):

    page_header(
        "Supermercados",
        "Listado de empresas registradas en PRI"
    )

    with st.container(border=True):

        st.subheader("Directorio de supermercados")

        filtered = filter_table(
            df_s,
            "supermarkets",
            active_filter=True
        )

        st.caption(f"{len(filtered)} resultado(s)")

        if not filtered.empty:

            st.dataframe(
                prepare_table(filtered),
                use_container_width=True,
                hide_index=True
            )

        else:
            st.info("No hay supermercados para mostrar.")


# ==========================================================
# USUARIOS
# ==========================================================

def view_profiles(df_p):

    page_header(
        "Usuarios y perfiles",
        "Administración de los perfiles de PRI"
    )

    with st.container(border=True):

        st.subheader("Directorio de usuarios")

        filtered = filter_table(
            df_p,
            "profiles",
            active_filter=True
        )

        st.caption(f"{len(filtered)} resultado(s)")

        if not filtered.empty:

            st.dataframe(
                prepare_table(filtered),
                use_container_width=True,
                hide_index=True
            )

        else:
            st.info("No hay perfiles para mostrar.")


# ==========================================================
# SUSCRIPCIONES
# ==========================================================

def view_subscriptions():

    page_header(
        "Suscripciones",
        "Planes comerciales de Panama Retail Intelligence"
    )

    st.info(
        "Este módulo todavía está en desarrollo. "
        "Más adelante permitirá administrar los planes "
        "y las suscripciones de cada supermercado."
    )


# ==========================================================
# CONFIGURACIÓN
# ==========================================================

def view_settings():

    page_header(
        "Configuración",
        "Configuración global de la plataforma"
    )

    st.info(
        "Este módulo se desarrollará posteriormente."
    )


# ==========================================================
# PANEL PRINCIPAL
# ==========================================================

def show_super_admin():

    st.markdown(CSS, unsafe_allow_html=True)

    profile = st.session_state.get("profile", {})

    with st.sidebar:

        st.markdown(
            f"""
            <div class="pri-brand">PRI</div>
            <div class="pri-subtitle">
                PANAMA RETAIL INTELLIGENCE
            </div>
            """,
            unsafe_allow_html=True
        )

        st.divider()

        st.caption("NAVEGACIÓN")

        page = st.radio(
            "Menú principal",
            [
                "Resumen global",
                "Supermercados",
                "Usuarios y perfiles",
                "Suscripciones",
                "Configuración"
            ],
            label_visibility="collapsed",
            key="pri_admin_navigation"
        )

        st.divider()

        st.caption("SESIÓN ACTUAL")

        st.markdown(
            f"**{profile.get('full_name') or 'Super Admin'}**"
        )

        st.caption("super_admin")

    st.markdown(
        f"""
        <div class="pri-heading">
            {page}
        </div>
        <div class="pri-description">
            {APP_SUBTITLE}
        </div>
        """,
        unsafe_allow_html=True
    )

    st.write("")

    try:

        df_s = load_supermarkets()
        df_p = load_profiles()

    except Exception:

        st.error(
            "No se pudieron consultar los datos de Supabase. "
            "Revisa la conexión y los permisos."
        )

        st.stop()

    if page == "Resumen global":

        view_overview(df_s, df_p)

    elif page == "Supermercados":

        view_supermarkets(df_s)

    elif page == "Usuarios y perfiles":

        view_profiles(df_p)

    elif page == "Suscripciones":

        view_subscriptions()

    elif page == "Configuración":

        view_settings()

    st.divider()

    st.caption(
        "PRI · Panama Retail Intelligence · "
        "Centro de administración global"
    )
