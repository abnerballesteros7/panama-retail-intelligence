
import html
import re
import unicodedata
import streamlit as st

from src.supabase_client import get_supabase_client
from src.auth import validate_session
from src.db_pagination import fetch_all_pages


def _has_verified_super_admin_session(supabase) -> bool:
    """Require a live Supabase identity and an active Super Admin profile."""
    if not validate_session(supabase):
        return False
    profile = st.session_state.get("profile") or {}
    return (
        str(profile.get("role") or "").strip().lower() == "super_admin"
        and profile.get("is_active") is True
    )


def _require_super_admin_session(supabase=None):
    """Stop before rendering privileged UI or constructing a service-role client."""
    supabase = supabase or get_supabase_client()
    if not _has_verified_super_admin_session(supabase):
        st.error("Acceso denegado. Se requiere una sesión Super Admin activa y verificada.")
        st.stop()
    return supabase


# ==========================================================
# FUNCIONES AUXILIARES
# ==========================================================

def generar_slug(texto):
    texto = str(texto or "").strip().lower()
    texto = unicodedata.normalize("NFKD", texto)
    texto = texto.encode("ascii", "ignore").decode("ascii")
    texto = re.sub(r"[^a-z0-9]+", "-", texto)
    return texto.strip("-")


def correo_valido(correo):
    return bool(
        re.match(
            r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$",
            str(correo or "").strip()
        )
    )


def mostrar_error(error, contexto=""):
    st.error(f"{contexto}: {error}" if contexto else str(error))


def consultar_tabla(
    supabase,
    tabla,
    columnas="id, full_name, role, is_active, supermarket_id",
):
    """Read a bounded, deterministic table snapshot for platform metrics."""
    consulta = supabase.table(tabla).select(columnas).order("id")
    return fetch_all_pages(consulta, page_size=1000)


def obtener_organizaciones(supabase, solo_activas=False):
    consulta = (
        supabase.table("organizations")
        .select("*")
        .order("id")
    )

    if solo_activas:
        consulta = consulta.eq("is_active", True)

    return fetch_all_pages(consulta, page_size=1000)


def obtener_supermercados(supabase):
    consulta = (
        supabase.table("Supermarkets")
        .select("*")
        .order("id")
    )
    return fetch_all_pages(consulta, page_size=1000)


def obtener_membresias_usuario_admin(admin, user_id):
    """Load every organization membership before allowing account edits."""
    return fetch_all_pages(
        admin.table("organization_members")
        .select("id,organization_id,role,role_id,is_active")
        .eq("user_id", user_id)
        .order("id"),
        page_size=1000,
    )


def obtener_roles_organizacion_admin(admin, organization_id):
    """Load the full role catalogue for one organization."""
    return fetch_all_pages(
        admin.table("roles")
        .select("id,name,slug")
        .eq("organization_id", organization_id)
        .order("id"),
        page_size=1000,
    )


def obtener_sucursales_activas_admin(admin, organization_id):
    """Load every active branch of one organization."""
    return fetch_all_pages(
        admin.table("Supermarkets")
        .select("id,name")
        .eq("organization_id", organization_id)
        .eq("is_active", True)
        .order("id"),
        page_size=1000,
    )


def obtener_accesos_usuario_admin(admin, user_id):
    """Load every branch assignment for an account."""
    return fetch_all_pages(
        admin.table("user_supermarket_access")
        .select("supermarket_id,is_active")
        .eq("user_id", user_id)
        .order("supermarket_id"),
        page_size=1000,
    )


def verificar_dependencias(supabase, tabla, columna, valor):
    respuesta = (
        supabase.table(tabla)
        .select("id")
        .eq(columna, valor)
        .limit(1)
        .execute()
    )
    return bool(respuesta.data)


def slug_disponible(supabase, tabla, slug, excluir_id=None):
    consulta = (
        supabase.table(tabla)
        .select("id")
        .eq("slug", slug)
        .limit(1)
    )

    if excluir_id is not None:
        consulta = consulta.neq("id", excluir_id)

    return not bool(consulta.execute().data)


# Todas las relaciones que impiden eliminar físicamente una sucursal.
# Mantener esta lista alineada con las FK/columnas tenant de la base de datos.
DEPENDENCIAS_SUCURSAL = (
    ("profiles", "supermarket_id"),
    ("user_supermarket_access", "supermarket_id"),
    ("products", "supermarket_id"),
    ("sales", "supermarket_id"),
    ("sale_items", "supermarket_id"),
    ("daily_sales", "supermarket_id"),
    ("inventory", "supermarket_id"),
    ("csv_imports", "supermarket_id"),
    ("price_history", "supermarket_id"),
    ("audit_logs", "supermarket_id"),
)


# ==========================================================
# DISEÑO VISUAL PRI
# ==========================================================

def aplicar_diseno_pri():

    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Manrope:wght@400;500;600;700;800&display=swap');

    :root {
        --pri-bg: #080F1B;
        --pri-sidebar: #0A1422;
        --pri-surface: #101D2D;
        --pri-surface-2: #142438;
        --pri-border: #21364B;
        --pri-text: #EDF5FA;
        --pri-muted: #8CA2B7;
        --pri-teal: #35D0BC;
        --pri-blue: #4297D5;
    }

    html, body, [class*="css"], [data-testid="stAppViewContainer"] {
        font-family: 'Inter', sans-serif;
    }

    .stApp, [data-testid="stAppViewContainer"] {
        background:
            radial-gradient(ellipse at 78% 0%, rgba(31, 91, 116, .13), transparent 34%),
            var(--pri-bg);
        color: var(--pri-text);
    }

    [data-testid="stHeader"] {
        background: rgba(8, 15, 27, .82);
        border-bottom: 1px solid rgba(33, 54, 75, .55);
    }

    /* Ocultar solo los controles secundarios; no ocultar la zona
       donde Streamlit monta el control nativo de la barra lateral. */
    #MainMenu, footer {
        visibility: hidden;
    }

    [data-testid="stSidebarCollapsedControl"] {
        display: flex !important;
        visibility: visible !important;
        opacity: 1 !important;
        pointer-events: auto !important;
        z-index: 10050 !important;
    }

    [data-testid="stSidebarCollapsedControl"] button {
        display: flex !important;
        visibility: visible !important;
        opacity: 1 !important;
        pointer-events: auto !important;
        z-index: 10051 !important;
    }

    /* Expand the actual Streamlit content root, not only its wrapper.
       This keeps Super Admin aligned with the organization workspaces. */
    .main .block-container,
    [data-testid="stAppViewBlockContainer"],
    [data-testid="stMainBlockContainer"] {
        width: 100% !important;
        max-width: none !important;
        margin-left: 0 !important;
        margin-right: 0 !important;
        box-sizing: border-box !important;
    }
    .main .block-container {
        padding: .55rem clamp(1rem, 2vw, 1.65rem) 2rem !important;
    }

    /* SIDEBAR */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0A1422 0%, #0B1727 100%);
        border-right: 1px solid #1C3045;
        min-width: 255px;
        max-width: 255px;
    }
    [data-testid="stSidebarUserContent"] {
        padding-top: .55rem !important;
    }
    [data-testid="stSidebar"] > div:first-child {
        padding: .55rem 1rem 1.3rem 1rem !important;
    }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
        color: var(--pri-muted);
    }
    [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
        color: #607A91;
        font-size: 10px;
        font-weight: 800;
        letter-spacing: 1.6px;
        text-transform: uppercase;
    }
    .pri-sidebar-brand {
        display: flex; align-items: center; gap: 12px;
        padding: 8px 8px 18px 8px;
    }
    .pri-sidebar-logo {
        width: 43px; height: 43px; display: flex;
        align-items: center; justify-content: center;
        border-radius: 13px; color: #06201F;
        font-family: 'Manrope', sans-serif; font-size: 19px;
        font-weight: 900; letter-spacing: -1px;
        background: linear-gradient(145deg, #52E1CA, #239FAD);
        box-shadow: 0 5px 22px rgba(53, 208, 188, .18);
    }
    .pri-sidebar-name {
        color: #F2F7FB; font-family: 'Manrope', sans-serif;
        font-size: 20px; font-weight: 900; letter-spacing: 3px;
        line-height: 1.1;
    }
    .pri-sidebar-sub {
        color: #91A8BC; font-size: 10px; font-weight: 700;
        letter-spacing: .85px; line-height: 1.45; margin-top: 6px;
    }
    [data-testid="stSidebar"] button {
        min-height: 44px; border-radius: 10px;
        border: 1px solid transparent;
        background: transparent; color: #9FB2C4;
        font-size: 13px; font-weight: 600;
        text-align: left; padding: 7px 13px;
        transition: all .18s ease;
    }
    [data-testid="stSidebar"] button:hover {
        background: #14283B; color: #EAF8F6;
        border-color: #24495A; transform: translateX(2px);
    }
    [data-testid="stSidebar"] button[data-testid="stBaseButton-primary"] {
        background: linear-gradient(100deg, rgba(40, 132, 133, .24), rgba(24, 73, 94, .30)) !important;
        border: 1px solid rgba(53, 208, 188, .38) !important;
        color: #63E0CF !important;
        box-shadow: inset 3px 0 0 #35D0BC, 0 5px 18px rgba(0,0,0,.12);
    }
    [data-testid="stSidebar"] hr {
        border-color: #1D3044;
        margin: 1.1rem 0;
    }

    /* CABECERA */
    .pri-topbar {
        display: flex; align-items: center; justify-content: space-between;
        gap: 18px; padding: 13px 17px; margin-bottom: 26px;
        border: 1px solid rgba(39, 62, 83, .85);
        border-radius: 13px;
        background: linear-gradient(105deg, rgba(17, 32, 49, .96), rgba(13, 27, 43, .88));
        box-shadow: 0 9px 30px rgba(0,0,0,.12);
    }
    .pri-topbar-label {
        color: #91A9BD; font-size: 10px; font-weight: 750;
        letter-spacing: 1.35px; line-height: 1.5; text-transform: uppercase;
    }
    .pri-topbar-title {
        color: #EAF2F8; font-size: 14px; font-weight: 700; margin-top: 4px;
    }
    .pri-topbar-right { text-align: right; }
    .pri-topbar-role {
        color: #63E0CF; font-size: 10px; font-weight: 800;
        letter-spacing: 1.15px; line-height: 1.5;
    }
    .pri-topbar-user { color: #C0CFDB; font-size: 12px; line-height: 1.5; margin-top: 5px; }

    /* TITULOS Y SUPERFICIES */
    .pri-heading {
        color: #F0F5FA; font-family: 'Manrope', sans-serif;
        font-size: 29px; font-weight: 800; line-height: 1.25;
        margin-bottom: 5px; letter-spacing: -.6px;
    }
    .pri-description {
        color: #A9BBCB; font-size: 14px; line-height: 1.65;
        font-weight: 450; margin-top: 5px; margin-bottom: 19px;
        max-width: 920px;
    }
    .pri-home-subtitle {
        color: #A9BBCB !important; font-size: 14px !important;
        line-height: 1.7 !important; font-weight: 450 !important;
        max-width: 900px;
    }
    .pri-home-card-note {
        color: #9AAFC1; font-size: 12px; line-height: 1.5; margin-top: 7px;
    }
    .pri-home-card-label {
        color: #A9BDCE; font-size: 10px; font-weight: 800;
        letter-spacing: 1.05px; text-transform: uppercase;
    }
    .pri-home-section {
        color: #E3EDF5; font-size: 18px; font-weight: 800;
        line-height: 1.4; margin: 29px 0 14px;
    }
    .pri-home-kicker {
        color: #63E0CF; font-size: 11px; font-weight: 800;
        letter-spacing: 1.8px; line-height: 1.5; text-transform: uppercase;
    }
    h1, h2, h3 { color: #EAF1F7 !important; font-family: 'Manrope', sans-serif !important; }
    h2 { font-size: 21px !important; font-weight: 750 !important; }
    h3 { font-size: 17px !important; font-weight: 700 !important; }
    .pri-card, .pri-home-card {
        background: linear-gradient(145deg, #14263A, #101D2E);
        border: 1px solid #263D54; border-radius: 14px;
        padding: 19px 20px; min-height: 118px;
        box-shadow: 0 8px 24px rgba(0,0,0,.13);
        transition: border-color .2s ease, transform .2s ease;
    }
    .pri-card:hover, .pri-home-card:hover {
        border-color: #347F83; transform: translateY(-2px);
    }
    .pri-card-title, .pri-home-card-label {
        color: #8FA6BA; font-size: 10px; font-weight: 800;
        letter-spacing: 1.15px; text-transform: uppercase;
    }
    .pri-card-value, .pri-home-card-value {
        color: #F1F7FB; font-family: 'Manrope', sans-serif;
        font-size: 29px; font-weight: 800; margin-top: 9px;
    }
    .pri-home-card-note { color: #71899F; font-size: 11px; margin-top: 5px; }
    .pri-home-section {
        color: #DCE7F0; font-family: 'Manrope', sans-serif;
        font-size: 17px; font-weight: 800; margin: 27px 0 13px;
    }

    /* CONTROLES */
    .stButton button, .stFormSubmitButton button {
        min-height: 40px; border-radius: 9px;
        border: 1px solid #2B455D; background: #15283C;
        color: #E6F0F7; font-size: 12px; font-weight: 650;
        transition: all .18s ease;
    }
    .stButton button:hover, .stFormSubmitButton button:hover {
        background: #1B3B50; border-color: #35BBAE;
        color: #FFFFFF; box-shadow: 0 4px 16px rgba(53,208,188,.10);
    }
    [data-testid="stForm"] {
        background: #101E2F; border: 1px solid #263D54;
        border-radius: 14px; padding: 20px;
    }
    [data-testid="stTextInput"] input, [data-testid="stTextArea"] textarea,
    [data-testid="stNumberInput"] input {
        background: #0B1726 !important; color: #EAF2F8 !important;
        border: 1px solid #2A4158 !important; border-radius: 9px !important;
    }
    [data-testid="stSelectbox"] [data-baseweb="select"] > div {
        background: #0D1B2B; border-color: #2A4158; border-radius: 9px;
    }
    [data-testid="stDataFrame"] {
        border: 1px solid #263D54; border-radius: 12px; overflow: hidden;
    }
    [data-testid="stAlert"] { border-radius: 10px; }
    [data-testid="stMetric"] {
        background: #122338; border: 1px solid #263D54;
        border-radius: 12px; padding: 14px;
    }
    hr { border-color: #21364B; margin: 1.2rem 0; }
    [data-testid="stCaptionContainer"] {
        color: #9AAFC1 !important; font-size: 12px;
        line-height: 1.55;
    }
    [data-testid="stMarkdownContainer"] small,
    [data-testid="stMarkdownContainer"] .stCaption {
        color: #9AAFC1;
    }
    [data-testid="stWidgetLabel"] p {
        color: #C3D0DC; font-size: 13px; font-weight: 550;
    }

    /* SCROLLBAR */
    ::-webkit-scrollbar { width: 8px; height: 8px; }
    ::-webkit-scrollbar-track { background: #091321; }
    ::-webkit-scrollbar-thumb { background: #29435B; border-radius: 10px; }
    ::-webkit-scrollbar-thumb:hover { background: #35D0BC; }

    /* COMPONENTES DE GESTIÓN: ORGANIZACIONES, SUCURSALES Y USUARIOS */

    [data-testid="stExpander"] {
        background: linear-gradient(145deg, rgba(17, 32, 49, .92), rgba(13, 26, 42, .92));
        border: 1px solid #263D54;
        border-radius: 13px;
        overflow: hidden;
    }
    [data-testid="stExpander"] summary {
        color: #E7F0F7;
        font-size: 13px;
        font-weight: 700;
        padding: 4px 2px;
    }
    [data-testid="stExpander"] summary:hover {
        color: #63E0CF;
    }

    [data-testid="stTabs"] [role="tablist"] {
        gap: 7px;
        border-bottom: 1px solid #263D54;
    }
    [data-testid="stTabs"] button[role="tab"] {
        color: #9FB2C4;
        font-size: 12px;
        font-weight: 650;
        border-radius: 8px 8px 0 0;
        padding: 9px 14px;
    }
    [data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
        color: #63E0CF;
        background: rgba(53, 208, 188, .08);
        border-bottom: 2px solid #35D0BC;
    }
    [data-testid="stTabs"] button[role="tab"]:hover {
        color: #EAF8F6;
    }

    [data-testid="stTextInput"] input,
    [data-testid="stTextArea"] textarea,
    [data-testid="stNumberInput"] input {
        min-height: 42px;
        font-size: 13px;
    }
    [data-testid="stTextInput"] input::placeholder,
    [data-testid="stTextArea"] textarea::placeholder {
        color: #71899F;
    }
    [data-testid="stSelectbox"] label,
    [data-testid="stMultiSelect"] label,
    [data-testid="stTextInput"] label,
    [data-testid="stTextArea"] label,
    [data-testid="stNumberInput"] label {
        color: #C3D0DC;
        font-size: 12px;
        font-weight: 650;
    }
    [data-testid="stMultiSelect"] [data-baseweb="tag"] {
        background: #17404B;
        border: 1px solid #2B7777;
        color: #DDFBF6;
    }

    [data-testid="stDataFrame"] {
        background: #101D2D;
        border: 1px solid #263D54;
        border-radius: 12px;
        padding: 3px;
    }
    [data-testid="stDataFrame"] [data-testid="stTable"] {
        color: #DCE7F0;
    }

    [data-testid="stCheckbox"] label {
        color: #B8C8D6;
        font-size: 12px;
    }
    [data-testid="stAlert"] p {
        font-size: 13px;
        line-height: 1.6;
    }
    [data-testid="stForm"] [data-testid="stMarkdownContainer"] p {
        color: #A9BBCB;
        line-height: 1.6;
    }

    /* Navegación móvil propia de PRI: independiente del sidebar nativo. */
    .st-key-pri-mobile-navigation {
        display: none !important;
    }

    @media (max-width: 900px) {
        .st-key-pri-mobile-navigation {
            display: block !important;
            width: 100% !important;
            margin: 0 0 1.25rem 0 !important;
            padding: 0.85rem !important;
            background: linear-gradient(145deg, #101D2D, #142438) !important;
            border: 1px solid #29465C !important;
            border-radius: 14px !important;
        }

        .st-key-pri-mobile-navigation [data-testid="stButton"] button {
            min-height: 44px !important;
            width: 100% !important;
            border-radius: 10px !important;
            font-size: 13px !important;
            font-weight: 700 !important;
            white-space: normal !important;
        }

        .st-key-pri-mobile-navigation [data-testid="stCaptionContainer"] {
            color: #63DCCB !important;
            font-size: 10px !important;
            font-weight: 800 !important;
            letter-spacing: 1.5px !important;
        }
    }

    @media (max-width: 900px) {
        .main .block-container {
            max-width: 100%;
            padding: 1.2rem 1rem 2rem;
        }

        .pri-topbar {
            align-items: flex-start;
        }

        /*
         * En móvil, Streamlit debe controlar el estado abierto/cerrado
         * del sidebar. No conservar los 255px del diseño de escritorio
         * cuando el panel está contraído.
         */
        [data-testid="stSidebar"] {
            width: min(85vw, 320px) !important;
            min-width: min(85vw, 320px) !important;
            max-width: min(85vw, 320px) !important;
        }

        [data-testid="stSidebar"][aria-expanded="false"] {
            width: 0 !important;
            min-width: 0 !important;
            max-width: 0 !important;
            flex: 0 0 0 !important;
            margin-left: 0 !important;
            overflow: hidden !important;
        }

        /* Mantener el encabezado y el botón nativo accesibles
           aunque Streamlit o el navegador oculten la toolbar al perder foco. */
        [data-testid="stHeader"] {
            position: sticky !important;
            top: 0 !important;
            display: flex !important;
            visibility: visible !important;
            opacity: 1 !important;
            min-height: 3rem !important;
            z-index: 10040 !important;
            background: rgba(8, 15, 27, .96) !important;
        }

        [data-testid="stToolbar"] {
            display: flex !important;
            visibility: visible !important;
            opacity: 1 !important;
            pointer-events: auto !important;
        }

        [data-testid="stSidebarCollapsedControl"] {
            display: flex !important;
            visibility: visible !important;
            opacity: 1 !important;
            pointer-events: auto !important;
            position: fixed !important;
            top: max(0.35rem, env(safe-area-inset-top)) !important;
            left: 0.45rem !important;
            z-index: 10060 !important;
            background: #142438 !important;
            border: 1px solid #35D0BC !important;
            border-radius: 0.65rem !important;
            box-shadow: 0 3px 14px rgba(0, 0, 0, .35) !important;
        }

        [data-testid="stSidebarCollapsedControl"] button {
            display: flex !important;
            visibility: visible !important;
            opacity: 1 !important;
            pointer-events: auto !important;
            min-width: 2.75rem !important;
            min-height: 2.75rem !important;
            color: #EDF5FA !important;
        }
    }

    /* Ajuste definitivo de viewport móvil:
       PRI usa su navegación propia; el rail nativo de Streamlit no debe
       reservar ancho ni desplazar el contenido fuera de pantalla. */
    @media (max-width: 900px) {
        [data-testid="stSidebar"],
        [data-testid="stSidebarCollapsedControl"] {
            display: none !important;
            visibility: hidden !important;
            width: 0 !important;
            min-width: 0 !important;
            max-width: 0 !important;
            flex: 0 0 0 !important;
            pointer-events: none !important;
        }

        [data-testid="stAppViewContainer"],
        [data-testid="stAppViewContainer"] > .main,
        .main {
            width: 100% !important;
            min-width: 0 !important;
            max-width: 100% !important;
            margin-left: 0 !important;
            overflow-x: clip !important;
        }

        .main .block-container {
            box-sizing: border-box !important;
            width: 100% !important;
            min-width: 0 !important;
            max-width: 100% !important;
            margin-left: 0 !important;
            margin-right: 0 !important;
            padding-left: 0.75rem !important;
            padding-right: 0.75rem !important;
        }

        .st-key-pri-mobile-navigation {
            box-sizing: border-box !important;
            width: 100% !important;
            min-width: 0 !important;
            max-width: 100% !important;
        }

        .pri-topbar,
        .pri-card,
        .pri-home-card,
        [data-testid="stDataFrame"],
        [data-testid="stTable"],
        [data-testid="stTabs"] {
            max-width: 100% !important;
            min-width: 0 !important;
            box-sizing: border-box !important;
        }

        .pri-topbar {
            flex-wrap: wrap !important;
            gap: 10px !important;
            padding: 12px !important;
        }

        .pri-topbar-right {
            text-align: left !important;
        }

        .pri-heading {
            font-size: clamp(1.35rem, 6vw, 1.8rem) !important;
            overflow-wrap: anywhere !important;
        }

        [data-testid="stHorizontalBlock"] {
            flex-wrap: wrap !important;
            gap: 0.65rem !important;
        }

        [data-testid="stColumn"] {
            min-width: min(100%, 145px) !important;
        }
    }


    /* Cabecera móvil PRI: elimina el rail nativo y aprovecha el espacio superior. */
    @media (max-width: 900px) {
        [data-testid="stHeader"] {
            display: none !important;
            height: 0 !important;
            min-height: 0 !important;
        }

        [data-testid="stSidebar"],
        [data-testid="stSidebarCollapsedControl"] {
            display: none !important;
            visibility: hidden !important;
            width: 0 !important;
            min-width: 0 !important;
            max-width: 0 !important;
            flex: 0 0 0 !important;
            pointer-events: none !important;
        }

        .main .block-container {
            padding-top: 0.45rem !important;
            padding-bottom: 1.5rem !important;
        }

        .pri-topbar {
            margin-top: 0 !important;
            margin-bottom: 0.85rem !important;
            padding: 14px 15px !important;
            border-left: 3px solid #35D0BC !important;
        }

        .st-key-pri-mobile-navigation {
            margin-top: 0 !important;
        }
    }


    /* Corrección de espacio superior real en móviles.
       Streamlit puede aplicar padding al contenedor raíz, no solo a .block-container. */
    @media screen and (max-width: 900px) {
        [data-testid="stMain"],
        [data-testid="stMainBlockContainer"],
        [data-testid="stAppViewBlockContainer"],
        section.main,
        section.main > div,
        .main,
        .main > div,
        .main .block-container {
            padding-top: 0 !important;
            margin-top: 0 !important;
        }

        [data-testid="stMainBlockContainer"],
        [data-testid="stAppViewBlockContainer"],
        .main .block-container {
            padding-left: 0.75rem !important;
            padding-right: 0.75rem !important;
        }

        [data-testid="stVerticalBlock"] {
            gap: 0.65rem !important;
        }

        .pri-topbar {
            margin-top: 0 !important;
            margin-bottom: 0.75rem !important;
        }
    }

    </style>
    """, unsafe_allow_html=True)


# ==========================================================
# COMPONENTES VISUALES
# ==========================================================

def mostrar_encabezado(titulo, descripcion):

    st.markdown(
        f'<div class="pri-heading">{html.escape(str(titulo))}</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        f'<div class="pri-description">{html.escape(str(descripcion))}</div>',
        unsafe_allow_html=True
    )


def mostrar_tarjeta(titulo, valor):

    st.markdown(
        f"""
        <div class="pri-card">
            <div class="pri-card-title">{titulo}</div>
            <div class="pri-card-value">{html.escape(str(valor))}</div>
        </div>
        """,
        unsafe_allow_html=True
    )


# ==========================================================
# INICIO - PANEL SUPER ADMIN
# ==========================================================

def mostrar_inicio(supabase):

    # ------------------------------------------------------
    # CENTRO DE CONTROL GLOBAL PRI
    # ------------------------------------------------------

    st.markdown("""
    <style>
    .pri-home-kicker {
        color: #55C5B4; font-size: 11px; font-weight: 800;
        letter-spacing: 2px; text-transform: uppercase; margin-bottom: 8px;
    }
    .pri-home-title {
        color: #F0F5FA; font-size: 32px; font-weight: 800;
        letter-spacing: -1px; margin: 0;
    }
    .pri-home-subtitle {
        color: #91A5B9; font-size: 14px; margin-top: 7px;
        margin-bottom: 24px;
    }
    .pri-home-card {
        position: relative;
        background: linear-gradient(145deg, #172B40 0%, #112236 100%);
        border: 1px solid #29445B;
        border-top: 2px solid rgba(53, 208, 188, .8);
        border-radius: 12px;
        padding: 13px 16px 12px;
        min-height: 96px;
        box-shadow: 0 6px 18px rgba(0,0,0,.12);
        transition: transform .18s ease, border-color .18s ease, box-shadow .18s ease;
    }
    .pri-home-card:hover {
        transform: translateY(-2px);
        border-color: #3B7880;
        box-shadow: 0 9px 22px rgba(0,0,0,.18);
    }
    .pri-home-card-label {
        color: #9CB2C5; font-size: 9px; font-weight: 800;
        letter-spacing: .9px; line-height: 1.35; text-transform: uppercase;
    }
    .pri-home-card-value {
        color: #F2F7FC; font-family: 'Manrope', sans-serif;
        font-size: 26px; font-weight: 800;
        line-height: 1.1; margin-top: 7px;
        letter-spacing: -.5px;
    }
    .pri-home-card-note {
        color: #8198AC; font-size: 10px; line-height: 1.35; margin-top: 4px;
    }
    .pri-home-section {
        color: #DCE7F0; font-size: 17px; font-weight: 800;
        margin: 26px 0 12px 0;
    }
    .pri-home-banner {
        background: linear-gradient(110deg, #17394A, #17283B 70%, #192B42);
        border: 1px solid #367B80; border-radius: 15px;
        padding: 20px 22px; margin-top: 8px;
    }
    .pri-home-banner-title {
        color: #EAFBFA; font-size: 18px; font-weight: 800;
        margin-bottom: 6px;
    }
    .pri-home-banner-text {
        color: #A9C6CD; font-size: 13px; line-height: 1.7;
    }
    </style>
    """, unsafe_allow_html=True)

    encabezado, acciones = st.columns([5, 1])
    with encabezado:
        st.markdown('<div class="pri-home-kicker">PANAMA RETAIL INTELLIGENCE</div>', unsafe_allow_html=True)
        st.markdown('<div class="pri-home-title">Centro de Control</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="pri-home-subtitle">Supervisión global del ecosistema PRI. '
            'Aquí puedes conocer el crecimiento de organizaciones, sucursales y cuentas.</div>',
            unsafe_allow_html=True
        )
    with acciones:
        st.write("")
        st.write("")
        if st.button("↻ Actualizar", use_container_width=True, key="pri_home_refresh"):
            st.rerun()

    try:
        organizaciones = obtener_organizaciones(supabase)
        supermercados = obtener_supermercados(supabase)
        usuarios = consultar_tabla(supabase, "profiles")

        organizaciones_activas = sum(bool(x.get("is_active")) for x in organizaciones)
        sucursales_activas = sum(bool(x.get("is_active")) for x in supermercados)
        usuarios_activos = sum(bool(x.get("is_active")) for x in usuarios)

        # --------------------------------------------------
        # INDICADORES PRINCIPALES
        # --------------------------------------------------

        st.markdown('<div class="pri-home-section">PRI en cifras</div>', unsafe_allow_html=True)

        metricas = [
            ("Organizaciones", len(organizaciones), f"{organizaciones_activas} activas"),
            ("Sucursales", len(supermercados), f"{sucursales_activas} activas"),
            ("Cuentas de usuario", len(usuarios), "Cuentas registradas"),
            ("Usuarios activos", usuarios_activos, f"{len(usuarios) - usuarios_activos} inactivas")
        ]

        for fila in range(0, len(metricas), 4):
            columnas = st.columns(4)
            for columna, (etiqueta, valor, detalle) in zip(columnas, metricas[fila:fila + 4]):
                with columna:
                    st.markdown(f"""
                    <div class="pri-home-card">
                        <div class="pri-home-card-label">{html.escape(str(etiqueta))}</div>
                        <div class="pri-home-card-value">{valor:,}</div>
                        <div class="pri-home-card-note">{html.escape(str(detalle))}</div>
                    </div>
                    """, unsafe_allow_html=True)

        # --------------------------------------------------
        # ORGANIZACIONES Y SUCURSALES
        # --------------------------------------------------

        st.markdown('<div class="pri-home-section">Crecimiento de organizaciones</div>', unsafe_allow_html=True)

        sucursales_por_org = {}
        for sucursal in supermercados:
            org_id = sucursal.get("organization_id")
            if org_id is not None:
                sucursales_por_org[org_id] = sucursales_por_org.get(org_id, 0) + 1

        filas_org = []
        for org in organizaciones:
            org_id = org.get("id")
            filas_org.append({
                "Organización": org.get("name") or "Sin nombre",
                "Sucursales": sucursales_por_org.get(org_id, 0),
                "Plan": str(org.get("subscription_plan") or "free").upper(),
                "Estado": "Activa" if org.get("is_active") else "Inactiva"
            })

        if filas_org:
            st.dataframe(
                filas_org,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Organización": st.column_config.TextColumn("Organización"),
                    "Sucursales": st.column_config.NumberColumn("Sucursales", format="%d"),
                    "Plan": st.column_config.TextColumn("Plan"),
                    "Estado": st.column_config.TextColumn("Estado")
                }
            )
        else:
            st.info("Todavía no hay organizaciones registradas en PRI.")

        # --------------------------------------------------
        # DISTRIBUCIÓN DE USUARIOS
        # --------------------------------------------------

        st.markdown('<div class="pri-home-section">Cuentas por rol</div>', unsafe_allow_html=True)

        roles = {}
        for usuario in usuarios:
            rol = str(usuario.get("role") or "sin_rol").strip().lower()
            roles[rol] = roles.get(rol, 0) + 1

        if roles:
            columnas_roles = st.columns(min(len(roles), 4))
            for indice, (rol, cantidad) in enumerate(sorted(roles.items())):
                with columnas_roles[indice % len(columnas_roles)]:
                    st.markdown(f"""
                    <div class="pri-home-card">
                        <div class="pri-home-card-label">{html.escape(str(rol).replace('_', ' '))}</div>
                        <div class="pri-home-card-value">{cantidad:,}</div>
                        <div class="pri-home-card-note">Cuentas registradas</div>
                    </div>
                    """, unsafe_allow_html=True)
        else:
            st.info("No hay cuentas registradas para mostrar.")

        # --------------------------------------------------
        # ESTADO DEL ECOSISTEMA
        # --------------------------------------------------

        st.markdown('<div class="pri-home-section">Ecosistema PRI</div>', unsafe_allow_html=True)
        estado_a, estado_b, estado_c = st.columns(3)

        with estado_a:
            st.markdown("**Organizaciones**")
            st.progress(
                organizaciones_activas / len(organizaciones) if organizaciones else 0,
                text=f"{organizaciones_activas} de {len(organizaciones)} activas"
            )
        with estado_b:
            st.markdown("**Sucursales**")
            st.progress(
                sucursales_activas / len(supermercados) if supermercados else 0,
                text=f"{sucursales_activas} de {len(supermercados)} activas"
            )
        with estado_c:
            st.markdown("**Usuarios**")
            st.progress(
                usuarios_activos / len(usuarios) if usuarios else 0,
                text=f"{usuarios_activos} de {len(usuarios)} activos"
            )

        # --------------------------------------------------
        # SIGUIENTE ETAPA
        # --------------------------------------------------

        st.markdown("""
        <div class="pri-home-banner">
            <div class="pri-home-banner-title">✦ PRI AI · Inteligencia central</div>
            <div class="pri-home-banner-text">
                El asistente interno de PRI será desarrollado para apoyar al Super Admin
                con diagnósticos, supervisión técnica y automatizaciones controladas.
                Su integración vendrá después de consolidar el Centro de Control.
            </div>
        </div>
        """, unsafe_allow_html=True)

    except Exception as error:
        mostrar_error(error, "No se pudo cargar el resumen global de PRI")


def mostrar_organizaciones(supabase):

    mostrar_encabezado(
        "Gestión de organizaciones",
        "Administra las empresas registradas en PRI."
    )

    with st.expander("Registrar nueva organización", expanded=False):

        with st.form("form_crear_organizacion"):

            nombre = st.text_input("Nombre de la organización")
            correo = st.text_input("Correo de contacto (opcional)")
            st.caption("Puedes registrar la organización sin correo de contacto y añadirlo más adelante.")
            plan = st.selectbox(
                "Plan de suscripción",
                ["free", "basic", "pro", "enterprise"]
            )

            crear = st.form_submit_button(
                "Registrar organización",
                use_container_width=True
            )

            if crear:

                nombre = nombre.strip()
                correo = correo.strip().lower()
                slug = generar_slug(nombre)

                if not nombre:
                    st.error("El nombre es obligatorio.")

                elif correo and not correo_valido(correo):
                    st.error("Introduce un correo válido o deja el campo vacío.")

                elif not slug:
                    st.error("No se pudo generar el identificador.")

                else:
                    try:
                        if not slug_disponible(
                            supabase,
                            "organizations",
                            slug
                        ):
                            st.error(
                                "Ya existe una organización con ese nombre."
                            )
                        else:
                            supabase.table("organizations").insert({
                                "name": nombre,
                                "slug": slug,
                                "contact_email": correo or None,
                                "subscription_plan": plan,
                                "is_active": True
                            }).execute()

                            st.success(
                                "Organización registrada correctamente."
                            )
                            st.rerun()

                    except Exception as error:
                        mostrar_error(
                            error,
                            "No se pudo registrar la organización"
                        )

    st.divider()

    st.subheader("Organizaciones registradas")

    busqueda = st.text_input(
        "Buscar organización",
        key="buscar_organizacion",
        placeholder="Nombre, correo o slug..."
    )

    try:
        organizaciones = obtener_organizaciones(supabase)

        # Indicadores globales de organizaciones (independientes del filtro).
        total_organizaciones = len(organizaciones)
        organizaciones_activas = sum(
            1 for organizacion in organizaciones
            if organizacion.get("is_active")
        )
        organizaciones_inactivas = total_organizaciones - organizaciones_activas
        planes_enterprise = sum(
            1 for organizacion in organizaciones
            if str(organizacion.get("subscription_plan") or "").lower() == "enterprise"
        )

        st.markdown("#### Resumen de organizaciones")
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            mostrar_tarjeta("TOTAL", total_organizaciones)
        with k2:
            mostrar_tarjeta("ACTIVAS", organizaciones_activas)
        with k3:
            mostrar_tarjeta("INACTIVAS", organizaciones_inactivas)
        with k4:
            mostrar_tarjeta("PLAN ENTERPRISE", planes_enterprise)
        st.caption("Indicadores globales. La búsqueda solo filtra la tabla inferior.")

        if busqueda:
            termino = busqueda.lower()

            organizaciones = [
                o for o in organizaciones
                if termino in str(o.get("name", "")).lower()
                or termino in str(o.get("contact_email", "")).lower()
                or termino in str(o.get("slug", "")).lower()
            ]

        if not organizaciones:
            st.info("No se encontraron organizaciones.")

        else:
            datos = []

            for org in organizaciones:
                datos.append({
                    "ID": org.get("id"),
                    "Organización": org.get("name"),
                    "Correo": org.get("contact_email"),
                    "Slug": org.get("slug"),
                    "Plan": org.get("subscription_plan"),
                    "Estado": (
                        "Activa" if org.get("is_active")
                        else "Inactiva"
                    )
                })

            # La tabla nativa de Streamlit usa un canvas que puede quedar
            # en blanco en algunos navegadores/lectores. La tabla HTML mantiene
            # las cuatro columnas legibles y no depende del canvas.
            st.caption(f"Organizaciones encontradas: {len(datos)}")
            st.table(datos)

            opciones = {
                f'{o.get("name")} (ID: {o.get("id")})': o
                for o in organizaciones
            }

            seleccion = st.selectbox(
                "Seleccionar organización para administrar",
                list(opciones.keys()),
                key="organizacion_seleccionada"
            )

            org = opciones[seleccion]
            org_id = org["id"]

            st.divider()
            st.subheader("Administrar organización")

            tab_editar, tab_estado, tab_eliminar = st.tabs([
                "Editar",
                "Estado",
                "Eliminar"
            ])

            with tab_editar:

                with st.form("form_editar_organizacion"):

                    nuevo_nombre = st.text_input(
                        "Nombre",
                        value=org.get("name") or ""
                    )

                    nuevo_correo = st.text_input(
                        "Correo",
                        value=org.get("contact_email") or ""
                    )

                    planes = [
                        "free",
                        "basic",
                        "pro",
                        "enterprise"
                    ]

                    plan_actual = org.get("subscription_plan") or "free"

                    indice = (
                        planes.index(plan_actual)
                        if plan_actual in planes else 0
                    )

                    nuevo_plan = st.selectbox(
                        "Plan",
                        planes,
                        index=indice
                    )

                    guardar = st.form_submit_button(
                        "Guardar cambios",
                        use_container_width=True
                    )

                    if guardar:

                        nuevo_nombre = nuevo_nombre.strip()
                        nuevo_correo = nuevo_correo.strip().lower()
                        nuevo_slug = generar_slug(nuevo_nombre)

                        if not nuevo_nombre:
                            st.error("El nombre es obligatorio.")

                        elif not correo_valido(nuevo_correo):
                            st.error("El correo no es válido.")

                        else:
                            try:
                                if not slug_disponible(
                                    supabase,
                                    "organizations",
                                    nuevo_slug,
                                    excluir_id=org_id
                                ):
                                    st.error(
                                        "Ya existe otra organización "
                                        "con ese nombre."
                                    )
                                else:
                                    supabase.table(
                                        "organizations"
                                    ).update({
                                        "name": nuevo_nombre,
                                        "slug": nuevo_slug,
                                        "contact_email": nuevo_correo,
                                        "subscription_plan": nuevo_plan
                                    }).eq("id", org_id).execute()

                                    st.success(
                                        "Organización actualizada."
                                    )
                                    st.rerun()

                            except Exception as error:
                                mostrar_error(
                                    error,
                                    "No se pudo actualizar"
                                )

            with tab_estado:

                st.write(
                    "Estado actual:",
                    "Activa" if org.get("is_active") else "Inactiva"
                )

                if org.get("is_active"):

                    if st.button(
                        "Desactivar organización",
                        key=f"desactivar_org_{org_id}"
                    ):
                        try:
                            supabase.table(
                                "organizations"
                            ).update({
                                "is_active": False
                            }).eq("id", org_id).execute()

                            st.success("Organización desactivada.")
                            st.rerun()

                        except Exception as error:
                            mostrar_error(error)

                else:

                    if st.button(
                        "Activar organización",
                        key=f"activar_org_{org_id}"
                    ):
                        try:
                            supabase.table(
                                "organizations"
                            ).update({
                                "is_active": True
                            }).eq("id", org_id).execute()

                            st.success("Organización activada.")
                            st.rerun()

                        except Exception as error:
                            mostrar_error(error)

            with tab_eliminar:

                st.warning(
                    "Esta acción es permanente. Solo se permite eliminar "
                    "una organización sin sucursales ni miembros. Sus roles "
                    "predeterminados se eliminarán automáticamente."
                )

                confirmar = st.checkbox(
                    "Confirmo que deseo eliminar esta organización.",
                    key=f"confirmar_eliminar_org_{org_id}"
                )

                if st.button(
                    "Eliminar organización",
                    key=f"eliminar_org_{org_id}",
                    disabled=not confirmar
                ):

                    try:
                        tiene_sucursales = verificar_dependencias(
                            supabase,
                            "Supermarkets",
                            "organization_id",
                            org_id
                        )

                        tiene_miembros = verificar_dependencias(
                            supabase,
                            "organization_members",
                            "organization_id",
                            org_id
                        )

                        # Los roles predeterminados se crean automáticamente.
                        # La FK roles.organization_id y role_permissions.role_id
                        # los elimina en cascada cuando la organización está vacía.
                        if tiene_sucursales or tiene_miembros:
                            st.error(
                                "No se puede eliminar: la organización "
                                "todavía tiene sucursales o miembros asociados."
                            )
                        else:
                            supabase.table(
                                "organizations"
                            ).delete().eq("id", org_id).execute()

                            st.success("Organización eliminada.")
                            st.rerun()

                    except Exception as error:
                        mostrar_error(
                            error,
                            "No se pudo eliminar. Verifica las dependencias."
                        )

    except Exception as error:
        mostrar_error(error, "Error al cargar organizaciones")


# ==========================================================
# SUPERMERCADOS
# ==========================================================

def mostrar_supermercados(supabase):

    mostrar_encabezado(
        "Gestión de supermercados",
        "Administra las sucursales pertenecientes a cada organización."
    )

    try:
        organizaciones = obtener_organizaciones(
            supabase,
            solo_activas=True
        )

        if not organizaciones:
            st.warning(
                "Primero debes registrar una organización activa."
            )
            return

        organizaciones_dict = {
            f'{o["name"]} (ID: {o["id"]})': o
            for o in organizaciones
        }

        with st.expander("Registrar nueva sucursal", expanded=False):

            with st.form("form_crear_supermercado"):

                nombre = st.text_input("Nombre de la sucursal")
                correo = st.text_input("Correo de contacto")

                organizacion_nombre = st.selectbox(
                    "Organización",
                    list(organizaciones_dict.keys())
                )

                crear = st.form_submit_button(
                    "Registrar sucursal",
                    use_container_width=True
                )

                if crear:

                    nombre = nombre.strip()
                    correo = correo.strip().lower()

                    organizacion = organizaciones_dict[
                        organizacion_nombre
                    ]

                    org_slug = generar_slug(
                        organizacion.get("slug")
                        or organizacion.get("name")
                    )

                    sucursal_slug = generar_slug(nombre)

                    slug = f"{org_slug}-{sucursal_slug}"

                    if not nombre:
                        st.error("El nombre es obligatorio.")

                    elif not correo_valido(correo):
                        st.error("Introduce un correo válido.")

                    elif not sucursal_slug:
                        st.error("No se pudo generar el identificador.")

                    else:
                        try:
                            if not slug_disponible(
                                supabase,
                                "Supermarkets",
                                slug
                            ):
                                st.error(
                                    "Ya existe una sucursal con ese identificador."
                                )
                            else:
                                supabase.table(
                                    "Supermarkets"
                                ).insert({
                                    "name": nombre,
                                    "slug": slug,
                                    "contact_email": correo,
                                    "organization_id": organizacion["id"],
                                    "subscription_plan": (
                                        organizacion.get(
                                            "subscription_plan"
                                        ) or "free"
                                    ),
                                    "is_active": True
                                }).execute()

                                st.success("Sucursal registrada correctamente.")
                                st.rerun()

                        except Exception as error:
                            mostrar_error(
                                error,
                                "No se pudo registrar la sucursal"
                            )

        st.divider()
        st.subheader("Sucursales registradas")

        supermercados = obtener_supermercados(supabase)

        organizaciones_todas = obtener_organizaciones(supabase)

        nombres_org = {
            o["id"]: o.get("name", "Sin nombre")
            for o in organizaciones_todas
        }

        # Indicadores globales de sucursales (independientes del filtro).
        total_sucursales = len(supermercados)
        sucursales_activas = sum(
            1 for sucursal in supermercados
            if sucursal.get("is_active")
        )
        sucursales_inactivas = total_sucursales - sucursales_activas
        organizaciones_con_sucursales = len({
            sucursal.get("organization_id")
            for sucursal in supermercados
            if sucursal.get("organization_id") is not None
        })

        st.markdown("#### Resumen de sucursales")
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            mostrar_tarjeta("TOTAL", total_sucursales)
        with k2:
            mostrar_tarjeta("ACTIVAS", sucursales_activas)
        with k3:
            mostrar_tarjeta("INACTIVAS", sucursales_inactivas)
        with k4:
            mostrar_tarjeta("ORGANIZACIONES CON SUCURSALES", organizaciones_con_sucursales)
        st.caption("Indicadores globales. La búsqueda solo filtra la tabla inferior.")

        busqueda = st.text_input(
            "Buscar sucursal",
            key="buscar_supermercado",
            placeholder="Nombre, correo, slug u organización..."
        )

        if busqueda:
            termino = busqueda.lower()

            supermercados = [
                s for s in supermercados
                if termino in str(s.get("name", "")).lower()
                or termino in str(s.get("contact_email", "")).lower()
                or termino in str(s.get("slug", "")).lower()
                or termino in str(
                    nombres_org.get(s.get("organization_id"), "")
                ).lower()
            ]

        if not supermercados:
            st.info("No se encontraron sucursales.")

        else:

            datos = []

            for s in supermercados:
                datos.append({
                    "ID": s.get("id"),
                    "Sucursal": s.get("name"),
                    "Organización": nombres_org.get(
                        s.get("organization_id"),
                        "Sin organización"
                    ),
                    "Correo": s.get("contact_email"),
                    "Slug": s.get("slug"),
                    "Plan": s.get("subscription_plan"),
                    "Estado": (
                        "Activa" if s.get("is_active")
                        else "Inactiva"
                    )
                })

            st.dataframe(
                datos,
                use_container_width=True,
                hide_index=True
            )

            opciones = {
                f'{s.get("name")} (ID: {s.get("id")})': s
                for s in supermercados
            }

            seleccion = st.selectbox(
                "Seleccionar sucursal para administrar",
                list(opciones.keys()),
                key="supermercado_seleccionado"
            )

            sucursal = opciones[seleccion]
            sucursal_id = sucursal["id"]

            st.divider()
            st.subheader("Administrar sucursal")

            tab_editar, tab_estado, tab_eliminar = st.tabs([
                "Editar",
                "Estado",
                "Eliminar"
            ])

            with tab_editar:

                with st.form("form_editar_supermercado"):

                    nuevo_nombre = st.text_input(
                        "Nombre",
                        value=sucursal.get("name") or ""
                    )

                    nuevo_correo = st.text_input(
                        "Correo",
                        value=sucursal.get("contact_email") or ""
                    )

                    guardar = st.form_submit_button(
                        "Guardar cambios",
                        use_container_width=True
                    )

                    if guardar:

                        nuevo_nombre = nuevo_nombre.strip()
                        nuevo_correo = nuevo_correo.strip().lower()

                        nuevo_slug = generar_slug(nuevo_nombre)

                        org = next(
                            (
                                o for o in organizaciones_todas
                                if o["id"] == sucursal.get("organization_id")
                            ),
                            None
                        )

                        if org:
                            nuevo_slug = (
                                f'{generar_slug(org.get("slug") or org.get("name"))}'
                                f'-{nuevo_slug}'
                            )

                        if not nuevo_nombre:
                            st.error("El nombre es obligatorio.")

                        elif not correo_valido(nuevo_correo):
                            st.error("El correo no es válido.")

                        else:
                            try:
                                if not slug_disponible(
                                    supabase,
                                    "Supermarkets",
                                    nuevo_slug,
                                    excluir_id=sucursal_id
                                ):
                                    st.error(
                                        "Ya existe otra sucursal "
                                        "con ese identificador."
                                    )
                                else:
                                    supabase.table(
                                        "Supermarkets"
                                    ).update({
                                        "name": nuevo_nombre,
                                        "slug": nuevo_slug,
                                        "contact_email": nuevo_correo
                                    }).eq("id", sucursal_id).execute()

                                    st.success("Sucursal actualizada.")
                                    st.rerun()

                            except Exception as error:
                                mostrar_error(
                                    error,
                                    "No se pudo actualizar la sucursal"
                                )

            with tab_estado:

                st.write(
                    "Estado actual:",
                    "Activa" if sucursal.get("is_active") else "Inactiva"
                )

                if sucursal.get("is_active"):

                    if st.button(
                        "Desactivar sucursal",
                        key=f"desactivar_sucursal_{sucursal_id}"
                    ):
                        try:
                            supabase.table(
                                "Supermarkets"
                            ).update({
                                "is_active": False
                            }).eq("id", sucursal_id).execute()

                            st.success("Sucursal desactivada.")
                            st.rerun()

                        except Exception as error:
                            mostrar_error(error)

                else:

                    if st.button(
                        "Activar sucursal",
                        key=f"activar_sucursal_{sucursal_id}"
                    ):
                        try:
                            supabase.table(
                                "Supermarkets"
                            ).update({
                                "is_active": True
                            }).eq("id", sucursal_id).execute()

                            st.success("Sucursal activada.")
                            st.rerun()

                        except Exception as error:
                            mostrar_error(error)

            with tab_eliminar:

                st.warning(
                    "La eliminación física solo está permitida cuando la sucursal "
                    "no tiene usuarios, accesos, productos, ventas, partidas de venta "
                    "ni otros registros asociados."
                )

                confirmar = st.checkbox(
                    "Confirmo que deseo eliminar esta sucursal.",
                    key=f"confirmar_eliminar_sucursal_{sucursal_id}"
                )

                if st.button(
                    "Eliminar sucursal",
                    key=f"eliminar_sucursal_{sucursal_id}",
                    disabled=not confirmar
                ):

                    dependencias = DEPENDENCIAS_SUCURSAL

                    try:
                        tiene_datos = False

                        for tabla, columna in dependencias:

                            if verificar_dependencias(
                                supabase,
                                tabla,
                                columna,
                                sucursal_id
                            ):
                                tiene_datos = True
                                break

                        if tiene_datos:
                            st.error(
                                "No se puede eliminar: la sucursal "
                                "tiene registros asociados."
                            )

                        else:
                            supabase.table(
                                "Supermarkets"
                            ).delete().eq("id", sucursal_id).execute()

                            st.success("Sucursal eliminada correctamente.")
                            st.rerun()

                    except Exception as error:
                        mostrar_error(
                            error,
                            "No se pudo verificar o eliminar la sucursal. "
                            "No se realizó la eliminación."
                        )

    except Exception as error:
        mostrar_error(error, "Error al cargar supermercados")


# ==========================================================
# USUARIOS
# ==========================================================

def obtener_url_pri():
    """Return the production web app URL for Supabase Auth email redirects."""
    configured = str(st.secrets.get("APP_URL", "") or "").strip()
    if not configured or "streamlit.app" in configured.lower():
        configured = "https://pri-web-app.abnerballesteros7.workers.dev/"
    return configured.rstrip("/") + "/"


def _auth_user_field(user, field, default=None):
    """Read a Supabase Auth user field across SDK object and dict responses."""
    if isinstance(user, dict):
        return user.get(field, default)
    return getattr(user, field, default)


def _auth_user_from_response(response):
    """Unwrap get_user_by_id responses while accepting an already-unwrapped user."""
    user = _auth_user_field(response, "user")
    if user is not None:
        return user
    return response if _auth_user_field(response, "id") else None


def obtener_usuarios_auth(admin):
    """List Auth users across supported supabase-py response shapes."""
    usuarios = []
    pagina = 1
    while True:
        respuesta = admin.auth.admin.list_users(page=pagina, per_page=100)

        # supabase-py 2.34.x returns list[User]; wrappers are accepted for
        # compatibility with SDK versions and test doubles.
        if isinstance(respuesta, list):
            lote = respuesta
        elif isinstance(respuesta, dict):
            lote = respuesta.get("users")
            if lote is None:
                lote = respuesta.get("data")
        else:
            lote = getattr(respuesta, "users", None)
            if lote is None:
                lote = getattr(respuesta, "data", None)

        lote = lote or []
        usuarios.extend(lote)
        if len(lote) < 100:
            break
        pagina += 1
    return usuarios


def completar_usuarios_auth_por_perfil(admin, perfiles, usuarios):
    """Recover Auth users missing from list_users through exact ID lookups.

    This is a bounded fallback: only profile IDs absent from the paginated
    Auth listing are queried, and lookup failures never block the directory.
    """
    por_id = {
        str(_auth_user_field(user, "id", "")): user
        for user in usuarios
        if _auth_user_field(user, "id")
    }
    resultado = list(usuarios)

    for perfil in perfiles:
        uid = str(perfil.get("id") or "")
        if not uid or uid in por_id:
            continue
        try:
            respuesta = admin.auth.admin.get_user_by_id(uid)
            usuario = _auth_user_from_response(respuesta)
            auth_uid = str(_auth_user_field(usuario, "id", "")) if usuario else ""
            if auth_uid == uid:
                por_id[uid] = usuario
                resultado.append(usuario)
        except Exception:
            # Keep the directory usable if one Auth lookup fails.
            continue

    return resultado


def mostrar_usuarios(supabase):
    _require_super_admin_session(supabase)
    from src.supabase_client import get_supabase_admin_client

    mostrar_encabezado(
        "Gestión global de usuarios",
        "Invita, asigna permisos y administra las cuentas de acceso de PRI."
    )

    try:
        admin = get_supabase_admin_client()
        organizaciones = obtener_organizaciones(supabase, solo_activas=True)
        supermercados = obtener_supermercados(supabase)
        perfiles = consultar_tabla(supabase, "profiles")
        auth_users = completar_usuarios_auth_por_perfil(
            admin, perfiles, obtener_usuarios_auth(admin)
        )

        auth_por_id = {
            str(_auth_user_field(u, "id", "")): u
            for u in auth_users
            if _auth_user_field(u, "id")
        }

        perfiles_por_id = {str(p.get("id")): p for p in perfiles}
        for uid, auth_user in auth_por_id.items():
            if uid in perfiles_por_id:
                perfiles_por_id[uid]["email"] = _auth_user_field(auth_user, "email", "") or ""

        pendientes = sum(
            1 for u in auth_users
            if not _auth_user_field(u, "email_confirmed_at")
        )
        activos = sum(1 for p in perfiles if p.get("is_active"))
        inactivos = len(perfiles) - activos

        st.markdown("#### Resumen de cuentas")
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            mostrar_tarjeta("USUARIOS REGISTRADOS", len(perfiles))
        with k2:
            mostrar_tarjeta("CUENTAS ACTIVAS", activos)
        with k3:
            mostrar_tarjeta("CUENTAS INACTIVAS", inactivos)
        with k4:
            mostrar_tarjeta("INVITACIONES PENDIENTES", pendientes)

        st.caption(
            "Las invitaciones pendientes corresponden a cuentas de autenticación "
            "que todavía no han confirmado su correo."
        )
        st.divider()
        tab_invitar, tab_solicitudes, tab_cuentas = st.tabs([
            "＋ Invitar usuario",
            "Solicitudes de acceso",
            "Cuentas registradas"
        ])

        with tab_invitar:
            st.subheader("Invitar a una persona a PRI")
            st.caption(
                "El Super Admin crea la cuenta y asigna su organización, rol y "
                "sucursales. La persona recibirá un correo para aceptar la "
                "invitación y establecer su propia contraseña."
            )

            if not organizaciones:
                st.warning("Primero debes registrar y activar una organización.")
            else:
                org_opciones = {
                    f'{o.get("name")} (ID: {o.get("id")})': o
                    for o in organizaciones
                }

                # La organización queda fuera del formulario para que Streamlit
                # actualice inmediatamente los roles y sucursales al cambiarla.
                org_label = st.selectbox(
                    "Organización",
                    list(org_opciones.keys()),
                    key="pri_invite_organization"
                )
                organizacion = org_opciones[org_label]
                organizacion_id = organizacion["id"]

                # Al cambiar de organización, limpiar las selecciones anteriores.
                organizacion_anterior = st.session_state.get(
                    "pri_invite_last_organization_id"
                )
                if organizacion_anterior != organizacion_id:
                    if organizacion_anterior is not None:
                        st.session_state.pop(
                            f"pri_invite_branches_{organizacion_anterior}",
                            None
                        )
                        st.session_state.pop(
                            f"pri_invite_role_{organizacion_anterior}",
                            None
                        )
                    st.session_state["pri_invite_last_organization_id"] = organizacion_id

                roles_disponibles = obtener_roles_organizacion_admin(
                    supabase, organizacion_id
                )
                roles_validos = {
                    "owner": "Owner",
                    "manager": "Manager",
                    "analyst": "Analyst",
                    "employee": "Employee"
                }
                roles_disponibles = [
                    r for r in roles_disponibles
                    if r.get("slug") in roles_validos
                ]
                roles_por_nombre = {
                    roles_validos[r["slug"]]: r for r in roles_disponibles
                }

                sucursales_org = [
                    s for s in supermercados
                    if s.get("organization_id") == organizacion_id
                    and s.get("is_active")
                ]
                sucursales_por_nombre = {
                    f'{s.get("name")} (ID: {s.get("id")})': s
                    for s in sucursales_org
                }

                with st.form("pri_form_invitar_usuario"):
                    nombre = st.text_input(
                        "Nombre completo",
                        placeholder="Nombre y apellidos"
                    )
                    correo = st.text_input(
                        "Correo electrónico",
                        placeholder="usuario@empresa.com"
                    )
                    rol_nombre = st.selectbox(
                        "Rol dentro de la organización",
                        list(roles_por_nombre.keys()) or ["Sin roles disponibles"],
                        key=f"pri_invite_role_{organizacion_id}"
                    )
                    sucursales_seleccionadas = st.multiselect(
                        "Sucursales autorizadas",
                        list(sucursales_por_nombre.keys()),
                        help=(
                            "Puedes asignar varias sucursales. "
                            "Owner puede gestionar la organización completa."
                        ),
                        key=f"pri_invite_branches_{organizacion_id}"
                    )
                    enviar = st.form_submit_button(
                        "Enviar invitación por correo",
                        use_container_width=True
                    )

                if enviar:
                    nombre = nombre.strip()
                    correo = correo.strip().lower()
                    rol = roles_por_nombre.get(rol_nombre)
                    sucursales = [
                        sucursales_por_nombre[x]
                        for x in sucursales_seleccionadas
                    ]

                    if not nombre:
                        st.error("El nombre completo es obligatorio.")
                    elif not correo_valido(correo):
                        st.error("Introduce un correo electrónico válido.")
                    elif not rol:
                        st.error("La organización no tiene roles predeterminados. Revisa la configuración de roles.")
                    elif rol.get("slug") != "owner" and not sucursales:
                        st.error("Asigna al menos una sucursal a este usuario.")
                    else:
                        try:
                            from src.admin_user_invites import invite_organization_user

                            invite_organization_user(
                                admin=admin,
                                supabase=supabase,
                                organization_id=organizacion_id,
                                role_id=rol["id"],
                                branch_ids=[s["id"] for s in sucursales],
                                full_name=nombre,
                                email=correo,
                                redirect_url=obtener_url_pri(),
                                auth_users=auth_users,
                            )
                            st.success(
                                f"Invitación enviada a {correo}. "
                                "El usuario podrá establecer su contraseña desde el correo."
                            )
                            st.rerun()
                        except Exception as error:
                            mostrar_error(error, "No se pudo completar la invitación")

        with tab_solicitudes:
            from src.user_access_requests import render_admin_access_requests
            render_admin_access_requests(
                admin=admin,
                supabase=supabase,
                auth_users=auth_users,
                redirect_url=obtener_url_pri(),
                show_error=mostrar_error,
            )

        with tab_cuentas:
            st.subheader("Directorio global de cuentas")
            st.caption(
                "Consulta el acceso de cada usuario. Desde aquí puedes activar "
                "o desactivar cuentas; las cuentas Super Admin están protegidas."
            )
            busqueda = st.text_input(
                "Buscar usuario",
                key="buscar_usuario",
                placeholder="Nombre, correo o ID..."
            )

            filas = []
            for perfil in perfiles:
                uid = str(perfil.get("id"))
                auth_user = auth_por_id.get(uid)
                email = _auth_user_field(auth_user, "email", "") if auth_user else ""
                filas.append({
                    "ID": uid,
                    "Nombre": perfil.get("full_name") or "Sin nombre",
                    "Correo": email or "No disponible",
                    "Rol": perfil.get("role"),
                    "Sucursal principal": (
                        str(perfil.get("supermarket_id"))
                        if perfil.get("supermarket_id") is not None
                        else "—"
                    ),
                    "Estado": "Activo" if perfil.get("is_active") else "Inactivo",
                    "Correo confirmado": "Sí" if auth_user and _auth_user_field(auth_user, "email_confirmed_at") else "Pendiente"
                })

            if busqueda:
                termino = busqueda.lower()
                filas = [
                    f for f in filas
                    if termino in f["Nombre"].lower()
                    or termino in f["Correo"].lower()
                    or termino in f["ID"].lower()
                ]

            if filas:
                st.dataframe(filas, use_container_width=True, hide_index=True)
                opciones = {
                    f'{f["Nombre"]} · {f["Correo"]} · {f["ID"]}': f
                    for f in filas
                }
                seleccion = st.selectbox(
                    "Seleccionar cuenta",
                    list(opciones.keys()),
                    key="pri_usuario_admin_seleccion"
                )
                cuenta = opciones[seleccion]
                uid = cuenta["ID"]
                perfil = next((p for p in perfiles if str(p.get("id")) == uid), None)

                if perfil:
                    st.divider()
                    st.subheader("Administrar cuenta")
                    detalle_1, detalle_2 = st.columns(2)
                    with detalle_1:
                        st.markdown("**Nombre completo**")
                        st.write(perfil.get("full_name") or "Sin nombre")
                        st.markdown("**Correo electrónico**")
                        st.write(cuenta["Correo"])
                    with detalle_2:
                        st.markdown("**Rol de plataforma**")
                        st.write(perfil.get("role") or "Sin rol")
                        st.markdown("**Estado de la cuenta**")
                        st.write(
                            "Activa" if perfil.get("is_active") else "Inactiva"
                        )
                    st.caption(f"ID de usuario: {uid}")

                    if perfil.get("role") != "super_admin":
                        membresias_usuario = obtener_membresias_usuario_admin(
                            admin, uid
                        )

                        if len(membresias_usuario) == 1:
                            membresia_actual = membresias_usuario[0]
                            org_id_edicion = membresia_actual["organization_id"]
                            roles_edicion = obtener_roles_organizacion_admin(
                                admin, org_id_edicion
                            )
                            roles_edicion = [
                                r for r in roles_edicion
                                if r.get("slug") in (
                                    "owner", "manager", "analyst", "employee"
                                )
                            ]
                            rol_por_slug = {
                                r["slug"]: r for r in roles_edicion
                            }
                            sucursales_edicion = obtener_sucursales_activas_admin(
                                admin, org_id_edicion
                            )
                            sucursal_por_id = {
                                int(x["id"]): x for x in sucursales_edicion
                            }
                            accesos_actuales = obtener_accesos_usuario_admin(
                                admin, uid
                            )
                            sucursales_actuales = {
                                int(x["supermarket_id"])
                                for x in accesos_actuales
                                if x.get("is_active") is True
                                and x.get("supermarket_id") is not None
                                and int(x["supermarket_id"]) in sucursal_por_id
                            }
                            rol_actual = str(
                                membresia_actual.get("role") or perfil.get("role") or "employee"
                            ).lower()
                            rol_opciones = list(rol_por_slug.keys())
                            if rol_opciones:
                                rol_index = (
                                    rol_opciones.index(rol_actual)
                                    if rol_actual in rol_opciones else 0
                                )
                                sucursal_labels = {
                                    f'{x.get("name")} (ID: {x.get("id")})': int(x["id"])
                                    for x in sucursales_edicion
                                }
                                sucursales_default = [
                                    label for label, branch_id in sucursal_labels.items()
                                    if branch_id in sucursales_actuales
                                ]

                                with st.expander("Modificar datos, rol y sucursales"):
                                    with st.form(f"pri_editar_usuario_{uid}"):
                                        nombre_editado = st.text_input(
                                            "Nombre completo",
                                            value=perfil.get("full_name") or ""
                                        )
                                        rol_editado = st.selectbox(
                                            "Rol dentro de la organización",
                                            rol_opciones,
                                            index=rol_index,
                                            format_func=lambda slug: rol_por_slug[slug]["name"]
                                        )
                                        sucursales_editadas = st.multiselect(
                                            "Sucursales autorizadas",
                                            list(sucursal_labels.keys()),
                                            default=sucursales_default
                                        )
                                        guardar_edicion = st.form_submit_button(
                                            "Guardar cambios",
                                            use_container_width=True
                                        )

                                    if guardar_edicion:
                                        nuevo_nombre = nombre_editado.strip()
                                        nuevo_rol = rol_por_slug.get(rol_editado)
                                        nuevos_ids = [
                                            sucursal_labels[x]
                                            for x in sucursales_editadas
                                        ]
                                        ids_sucursales_org = list(sucursal_por_id.keys())

                                        from src.admin_user_management import (
                                            active_owner_transition_blockers,
                                        )

                                        if not nuevo_nombre:
                                            st.error("El nombre completo es obligatorio.")
                                        elif not nuevo_rol:
                                            st.error("El rol seleccionado no es válido.")
                                        elif rol_editado != "owner" and not nuevos_ids:
                                            st.error(
                                                "Manager, Analyst y Employee deben tener "
                                                "al menos una sucursal asignada."
                                            )
                                        elif active_owner_transition_blockers(
                                            admin,
                                            uid,
                                            target_role=rol_editado,
                                            target_is_active=bool(perfil.get("is_active")),
                                        ):
                                            st.error(
                                                "No se puede quitar el rol Owner: esta cuenta "
                                                "es el último Owner activo de la organización. "
                                                "Asigna primero otro Owner."
                                            )
                                        else:
                                            perfil_anterior = dict(perfil)
                                            membresia_anterior = dict(membresia_actual)
                                            accesos_anteriores = [
                                                dict(x) for x in accesos_actuales
                                                if int(x.get("supermarket_id") or 0)
                                                in ids_sucursales_org
                                            ]
                                            # Calcular los accesos nuevos antes de iniciar cambios.
                                            # Si una escritura falla desde la primera operación,
                                            # el bloque de recuperación ya conoce esta lista.
                                            accesos_por_sucursal = {
                                                int(x["supermarket_id"]): x
                                                for x in accesos_actuales
                                                if x.get("supermarket_id") is not None
                                            }
                                            sucursales_sin_registro = [
                                                branch_id for branch_id in nuevos_ids
                                                if branch_id not in accesos_por_sucursal
                                            ]

                                            try:
                                                admin.table("organization_members").update({
                                                    "role_id": nuevo_rol["id"],
                                                    "role": rol_editado
                                                }).eq("id", membresia_actual["id"]).execute()
                                                for branch_id in ids_sucursales_org:
                                                    acceso_existente = accesos_por_sucursal.get(branch_id)
                                                    if acceso_existente:
                                                        nuevo_estado = branch_id in nuevos_ids
                                                        if bool(acceso_existente.get("is_active")) != nuevo_estado:
                                                            admin.table("user_supermarket_access").update({
                                                                "is_active": nuevo_estado
                                                            }).eq("user_id", uid).eq(
                                                                "supermarket_id", branch_id
                                                            ).execute()

                                                if sucursales_sin_registro:
                                                    admin.table("user_supermarket_access").insert([
                                                        {
                                                            "user_id": uid,
                                                            "supermarket_id": branch_id,
                                                            "is_active": True
                                                        }
                                                        for branch_id in sucursales_sin_registro
                                                    ]).execute()

                                                admin.table("profiles").update({
                                                    "full_name": nuevo_nombre,
                                                    "role": rol_editado,
                                                    "supermarket_id": (
                                                        nuevos_ids[0] if nuevos_ids else None
                                                    )
                                                }).eq("id", uid).execute()

                                                st.success("Los datos y accesos del usuario fueron actualizados.")
                                                st.rerun()

                                            except Exception as error:
                                                from src.admin_user_management import restore_user_edit_state

                                                errores_reversion = restore_user_edit_state(
                                                    admin=admin,
                                                    user_id=uid,
                                                    membership=membresia_anterior,
                                                    profile=perfil_anterior,
                                                    branch_accesses=accesos_anteriores,
                                                    inserted_branch_ids=sucursales_sin_registro,
                                                )
                                                if errores_reversion:
                                                    mostrar_error(
                                                        error,
                                                        "La edición falló y la recuperación quedó incompleta. "
                                                        "Se requiere revisión manual."
                                                    )
                                                    st.error(
                                                        "No se pudieron restaurar todos los cambios: "
                                                        + "; ".join(errores_reversion)
                                                    )
                                                else:
                                                    mostrar_error(
                                                        error,
                                                        "La edición falló. El estado anterior fue restaurado."
                                                    )
                            else:
                                st.warning(
                                    "No hay roles organizacionales válidos para editar esta cuenta."
                                )
                        elif len(membresias_usuario) > 1:
                            st.info(
                                "Esta cuenta pertenece a varias organizaciones. "
                                "La edición multi-organización se habilitará cuando "
                                "el administrador pueda gestionar cada membresía por separado."
                            )

                    if perfil.get("role") == "super_admin":
                        st.info("La cuenta Super Admin está protegida desde este panel.")
                    else:
                        estado_actual = bool(perfil.get("is_active"))
                        if estado_actual:
                            if st.button("Desactivar cuenta", key=f"pri_desactivar_{uid}"):
                                try:
                                    from src.admin_user_management import (
                                        active_owner_transition_blockers,
                                    )

                                    blockers = active_owner_transition_blockers(
                                        admin,
                                        uid,
                                        target_role=str(perfil.get("role") or "").lower(),
                                        target_is_active=False,
                                    )
                                    if blockers:
                                        st.error(
                                            "No se puede desactivar esta cuenta: "
                                            + "; ".join(blockers)
                                            + "."
                                        )
                                    else:
                                        # El estado global del perfil bloquea el
                                        # acceso en auth.py y en las funciones RLS.
                                        # No modificar membresías ni sucursales: así
                                        # se conserva su estado previo para reactivar.
                                        admin.table("profiles").update(
                                            {"is_active": False}
                                        ).eq("id", uid).execute()
                                        st.success("Cuenta desactivada.")
                                        st.rerun()
                                except Exception as error:
                                    mostrar_error(error, "No se pudo desactivar la cuenta")
                        else:
                            if st.button("Reactivar cuenta", key=f"pri_activar_{uid}"):
                                try:
                                    # Reactivar solo el perfil. Se mantienen
                                    # los estados individuales de membresías y
                                    # sucursales tal como estaban antes.
                                    admin.table("profiles").update(
                                        {"is_active": True}
                                    ).eq("id", uid).execute()
                                    st.success("Cuenta reactivada.")
                                    st.rerun()
                                except Exception as error:
                                    mostrar_error(error, "No se pudo reactivar la cuenta")

                        with st.expander("Eliminar cuenta permanentemente"):
                            st.warning(
                                "La eliminación es irreversible. Si la cuenta "
                                "tiene importaciones registradas, primero debes "
                                "conservarla y desactivarla."
                            )
                            confirmar_eliminacion = st.checkbox(
                                "Confirmo que deseo eliminar esta cuenta y sus accesos.",
                                key=f"pri_confirmar_eliminar_{uid}"
                            )
                            if st.button(
                                "Eliminar cuenta",
                                key=f"pri_eliminar_{uid}",
                                disabled=not confirmar_eliminacion
                            ):
                                try:
                                    from src.admin_user_management import (
                                        account_deletion_blockers,
                                    )

                                    blockers = account_deletion_blockers(admin, uid)
                                    if blockers:
                                        st.error(
                                            "No se puede eliminar esta cuenta: "
                                            + "; ".join(blockers)
                                            + "."
                                        )
                                    else:
                                        admin.auth.admin.delete_user(uid)
                                        st.success(
                                            "La cuenta y sus accesos fueron eliminados. "
                                            "Los registros de auditoría conservan su historial."
                                        )
                                        st.rerun()
                                except Exception as error:
                                    mostrar_error(
                                        error,
                                        "No se pudo eliminar la cuenta. "
                                        "No se confirmó ningún cambio."
                                    )
            else:
                st.info("No se encontraron usuarios.")

    except Exception as error:
        mostrar_error(error, "No se pudo cargar la gestión global de usuarios")


# ==========================================================
# SUSCRIPCIONES
# ==========================================================

def mostrar_suscripciones(supabase):

    mostrar_encabezado(
        "Gestión de suscripciones",
        "Consulta los planes asignados a las organizaciones."
    )

    try:
        organizaciones = obtener_organizaciones(supabase)

        if not organizaciones:
            st.info("No hay organizaciones registradas.")
            return

        datos = []

        for org in organizaciones:
            datos.append({
                "Organización": org.get("name"),
                "Plan": org.get("subscription_plan"),
                "Estado": (
                    "Activa" if org.get("is_active")
                    else "Inactiva"
                ),
                "Correo": org.get("contact_email")
            })

        st.dataframe(
            datos,
            use_container_width=True,
            hide_index=True
        )

        st.caption(
            "La administración de pagos, facturación y renovación "
            "se implementará en una etapa posterior."
        )

    except Exception as error:
        mostrar_error(error, "No se pudieron cargar las suscripciones")


# ==========================================================
# CONFIGURACIÓN
# ==========================================================

def mostrar_configuracion():

    mostrar_encabezado(
        "Configuración",
        "Información general de la plataforma PRI."
    )

    st.subheader("Información de la plataforma")

    st.markdown("""
    **Nombre:** Panama Retail Intelligence

    **Tipo:** Plataforma SaaS de inteligencia retail.

    **Base de datos:** Supabase / PostgreSQL.

    **Aplicación:** Streamlit.

    **Arquitectura:** Multi-organización y multi-sucursal.

    **Seguridad:** Autenticación y políticas RLS.
    """)

    st.divider()

    st.subheader("Panel de Super Administrador")

    st.write(
        "Desde este panel puedes supervisar las organizaciones, "
        "sucursales y perfiles registrados en PRI."
    )


# ==========================================================
# FUNCIÓN PRINCIPAL
# ==========================================================

def mostrar_diagnostico_pri(supabase):
    """
    Centro de operaciones de PRI AI.
    Esta primera fase ofrece supervisión y diagnóstico de la plataforma.
    No simula respuestas de un modelo de IA ni ejecuta acciones automáticas.
    """

    st.markdown(
        '<div class="pri-home-kicker">PRI AI / OPERATIONS INTELLIGENCE</div>',
        unsafe_allow_html=True
    )
    st.markdown(
        '<div class="pri-home-title">Centro de Operaciones</div>',
        unsafe_allow_html=True
    )
    st.markdown(
        '<div class="pri-home-subtitle">Supervisión técnica y diagnóstico '
        'del ecosistema Panama Retail Intelligence.</div>',
        unsafe_allow_html=True
    )

    encabezado, accion = st.columns([5, 1])
    with encabezado:
        st.caption(
            "Espacio privado del Super Admin. Las herramientas de diagnóstico "
            "se irán habilitando por etapas y con controles de seguridad."
        )
    with accion:
        if st.button("↻ Actualizar", key="pri_ai_refresh", use_container_width=True):
            st.rerun()

    st.markdown('<div class="pri-home-section">Estado general de la plataforma</div>', unsafe_allow_html=True)

    errores = []
    try:
        organizaciones = obtener_organizaciones(supabase)
        supermercados = obtener_supermercados(supabase)
        usuarios = consultar_tabla(supabase, "profiles")
        conexion_ok = True
    except Exception as error:
        organizaciones = []
        supermercados = []
        usuarios = []
        conexion_ok = False
        errores.append(f"Conexión o lectura de datos principales: {error}")

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        mostrar_tarjeta("BASE DE DATOS", "En línea" if conexion_ok else "Revisar")
    with k2:
        mostrar_tarjeta("ORGANIZACIONES", len(organizaciones))
    with k3:
        mostrar_tarjeta("SUCURSALES", len(supermercados))
    with k4:
        mostrar_tarjeta("CUENTAS", len(usuarios))

    if conexion_ok:
        st.success("La conexión con Supabase y las lecturas principales respondieron correctamente.")
    else:
        st.error("No se pudo completar la lectura de los datos principales. Revisa la conexión y los permisos.")

    st.markdown('<div class="pri-home-section">Comprobaciones de servicios</div>', unsafe_allow_html=True)
    servicios = [
        {
            "Servicio": "Supabase / PostgreSQL",
            "Estado": "Operativo" if conexion_ok else "Error",
            "Detalle": "Lectura de organizaciones, sucursales y perfiles"
        },
        {
            "Servicio": "Autenticación",
            "Estado": "Configurada" if conexion_ok else "No verificada",
            "Detalle": "Las cuentas se administran desde el módulo Usuarios"
        },
        {
            "Servicio": "Aislamiento multiempresa",
            "Estado": "Pruebas iniciales aprobadas",
            "Detalle": "La validación integral continúa pendiente"
        },
        {
            "Servicio": "Motor de PRI AI",
            "Estado": "En desarrollo",
            "Detalle": "La integración de un modelo de IA todavía no está habilitada"
        }
    ]
    st.dataframe(servicios, use_container_width=True, hide_index=True)

    st.markdown('<div class="pri-home-section">Actividad reciente</div>', unsafe_allow_html=True)
    try:
        actividad = (
            supabase.table("audit_logs")
            .select("created_at,action,table_name,user_id")
            .order("created_at", desc=True)
            .limit(10)
            .execute()
            .data or []
        )
        if actividad:
            st.dataframe(
                [
                    {
                        "Fecha": fila.get("created_at") or "—",
                        "Acción": fila.get("action") or "—",
                        "Tabla": fila.get("table_name") or "—",
                        "Usuario": fila.get("user_id") or "—"
                    }
                    for fila in actividad
                ],
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info("Todavía no hay eventos de auditoría para mostrar.")
    except Exception as error:
        st.warning(
            "No fue posible consultar la actividad de auditoría. "
            "El resto del centro de operaciones sigue disponible."
        )
        errores.append(f"Lectura de audit_logs: {error}")

    st.markdown('<div class="pri-home-section">Próximas capacidades</div>', unsafe_allow_html=True)
    capacidades = [
        ("Diagnóstico inteligente", "Identificar errores de conexión, configuración y permisos."),
        ("Monitor de importaciones", "Supervisar cargas de productos, ventas, inventario y precios."),
        ("Alertas operativas", "Detectar eventos anormales y problemas que requieran atención."),
        ("Asistente administrativo", "Consultar el estado de PRI y proponer acciones bajo autorización."),
        ("Automatizaciones controladas", "Ejecutar tareas permitidas con confirmación y registro de auditoría.")
    ]
    for titulo, detalle in capacidades:
        with st.container(border=True):
            st.markdown(f"**{titulo}**")
            st.caption(detalle)

    if errores:
        with st.expander("Detalles técnicos de las comprobaciones"):
            for detalle in errores:
                st.code(detalle)



# ==========================================================
# MÓDULOS PRI — ENTITLEMENTS POR ORGANIZACIÓN
# ==========================================================

PRI_MODULE_CATALOG = {
    "retail_core": {
        "name": "PRI Retail",
        "description": "Ventas, inventario, productos, importaciones y operación comercial.",
    },
    "foodtrace": {
        "name": "PRI FoodTrace",
        "description": "Materias primas, producción, lotes, trazabilidad y despachos.",
    },
    "pri_intelligence": {
        "name": "PRI Intelligence",
        "description": "Asistente de inteligencia y análisis empresarial.",
    },
}


def mostrar_modulos_pri(supabase):
    """Super Admin-only module entitlements and auditable changes."""
    _require_super_admin_session(supabase)
    mostrar_encabezado(
        "Módulos y productos PRI",
        "Control central de las capacidades habilitadas para cada organización. "
        "Esta configuración no sustituye los permisos individuales de cada usuario."
    )

    try:
        organizaciones = obtener_organizaciones(supabase)
        if not organizaciones:
            st.info("Todavía no hay organizaciones registradas.")
            return

        org_by_label = {
            f"{org.get('name') or 'Organización'} · ID {org.get('id')}": org
            for org in organizaciones
        }
        try:
            entitlements = fetch_all_pages(
                supabase.table("organization_modules")
                .select("organization_id,module_key,is_enabled,updated_at,updated_by")
                .order("organization_id")
                .order("module_key"),
                page_size=1000,
            )
        except Exception as error:
            st.error(
                "No se pudo consultar el catálogo de módulos. "
                "Comprueba que la migración de entitlements esté instalada."
            )
            st.code(str(error))
            return

        state = {
            (int(row["organization_id"]), row["module_key"]): bool(row["is_enabled"])
            for row in entitlements
            if isinstance(row, dict)
            and row.get("organization_id") is not None
            and row.get("module_key") in PRI_MODULE_CATALOG
        }

        st.markdown("#### Estado de módulos por organización")
        overview = []
        for org in organizaciones:
            org_id = int(org["id"])
            overview.append({
                "Organización": org.get("name") or "—",
                "Estado": "Activa" if org.get("is_active") else "Inactiva",
                "PRI Retail": "Activo" if state.get((org_id, "retail_core"), False) else "Inactivo",
                "PRI FoodTrace": "Activo" if state.get((org_id, "foodtrace"), False) else "Inactivo",
                "PRI Intelligence": "Activo" if state.get((org_id, "pri_intelligence"), False) else "Inactivo",
            })
        st.dataframe(overview, use_container_width=True, hide_index=True)

        st.divider()
        st.markdown("#### Administrar una organización")
        selected_label = st.selectbox(
            "Organización",
            list(org_by_label),
            key="pri_module_org_selector",
        )
        selected_org = org_by_label[selected_label]
        org_id = int(selected_org["id"])

        if not selected_org.get("is_active"):
            st.warning(
                "Esta organización está inactiva. Puedes revisar su configuración, "
                "pero no se recomienda habilitar módulos hasta reactivarla."
            )

        st.caption(
            "Los cambios se guardan únicamente al pulsar «Guardar módulos». "
            "Cada modificación genera un evento de auditoría en la base de datos."
        )
        current_values = {
            key: state.get((org_id, key), False)
            for key in PRI_MODULE_CATALOG
        }
        with st.form(f"pri_modules_form_{org_id}"):
            new_values = {}
            for key, item in PRI_MODULE_CATALOG.items():
                st.markdown(f"**{item['name']}**")
                st.caption(item["description"])
                new_values[key] = st.checkbox(
                    f"Habilitar {item['name']}",
                    value=current_values[key],
                    key=f"pri_module_{org_id}_{key}",
                )
            submitted = st.form_submit_button(
                "Guardar módulos",
                type="primary",
                use_container_width=True,
            )

        if submitted:
            changed = [
                key for key in PRI_MODULE_CATALOG
                if new_values[key] != current_values[key]
            ]
            if not changed:
                st.info("No hay cambios pendientes.")
            else:
                try:
                    # Persist the complete set in one PostgREST request so a
                    # partial network failure cannot leave only some modules changed.
                    updates = [
                        {
                            "organization_id": org_id,
                            "module_key": key,
                            "is_enabled": new_values[key],
                        }
                        for key in changed
                    ]
                    supabase.table("organization_modules").upsert(
                        updates,
                        on_conflict="organization_id,module_key",
                    ).execute()
                    st.success(
                        f"Configuración actualizada para {selected_org.get('name')}. "
                        f"Módulos modificados: {len(changed)}."
                    )
                    st.rerun()
                except Exception as error:
                    st.error(
                        "No se pudieron guardar todos los cambios. "
                        "Revisa la conexión y las políticas RLS."
                    )
                    st.code(str(error))

        st.divider()
        st.markdown("#### Historial de cambios")
        try:
            audit_rows = fetch_all_pages(
                supabase.table("organization_module_audit")
                .select("organization_id,module_key,action,old_is_enabled,new_is_enabled,actor_user_id,created_at")
                .eq("organization_id", org_id)
                .order("created_at", desc=True),
                page_size=100,
            )
            if audit_rows:
                st.dataframe(
                    [
                        {
                            "Fecha": row.get("created_at") or "—",
                            "Módulo": PRI_MODULE_CATALOG.get(
                                row.get("module_key"), {}
                            ).get("name", row.get("module_key")),
                            "Acción": row.get("action") or "—",
                            "Antes": row.get("old_is_enabled"),
                            "Después": row.get("new_is_enabled"),
                            "Actor": row.get("actor_user_id") or "—",
                        }
                        for row in audit_rows
                    ],
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info("Esta organización todavía no tiene cambios de módulos registrados.")
        except Exception:
            st.warning(
                "El historial estará disponible después de instalar la migración "
                "que incorpora la auditoría de módulos."
            )

    except Exception as error:
        mostrar_error(error, "No se pudo cargar la administración de módulos")

def show_super_admin():

    supabase = _require_super_admin_session()
    aplicar_diseno_pri()

    profile = st.session_state.get("profile") or {}
    nombre_admin = html.escape(str(profile.get("full_name") or "Administrador PRI"))

    # ------------------------------------------------------
    # IDENTIDAD Y NAVEGACIÓN
    # ------------------------------------------------------

    st.sidebar.markdown("""
    <div class="pri-sidebar-brand">
        <div class="pri-sidebar-logo">PRI</div>
        <div>
            <div class="pri-sidebar-name">PRI</div>
            <div class="pri-sidebar-sub">PANAMA RETAIL INTELLIGENCE</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.sidebar.caption("WORKSPACE")
    st.sidebar.markdown("")

    paginas = [
        ("⌂", "Inicio"),
        ("▥", "Vista previa del Workspace"),
        ("✦", "PRI AI"),
        ("▦", "Organizaciones"),
        ("▤", "Supermercados"),
        ("♙", "Usuarios"),
        ("◇", "Suscripciones"),
        ("▣", "Módulos PRI"),
        ("⚙", "Configuración")
    ]

    if "pri_super_admin_page" not in st.session_state:
        st.session_state["pri_super_admin_page"] = "Inicio"

    for icono, pagina in paginas:
        es_activa = pagina == st.session_state["pri_super_admin_page"]
        if st.sidebar.button(
            f"{icono}    {pagina}",
            key=f"nav_super_admin_{pagina}",
            use_container_width=True,
            type="primary" if es_activa else "secondary"
        ):
            st.session_state["pri_super_admin_page"] = pagina
            st.rerun()

    st.sidebar.divider()
    st.sidebar.markdown(
        f"""
        <div style="padding: 8px 9px 5px 9px;">
            <div style="color:#607A91;font-size:9px;font-weight:800;letter-spacing:1.5px;">
                SESIÓN ACTIVA
            </div>
            <div style="color:#E5EEF5;font-size:12px;font-weight:700;margin-top:7px;">
                {nombre_admin}
            </div>
            <div style="color:#51D7C4;font-size:9px;font-weight:800;letter-spacing:1px;margin-top:4px;">
                SUPER ADMIN
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    # ------------------------------------------------------
    # BARRA SUPERIOR
    # ------------------------------------------------------

    st.markdown(
        f"""
        <div class="pri-topbar">
            <div>
                <div class="pri-topbar-label">PANAMA RETAIL INTELLIGENCE / CONTROL CENTER</div>
                <div class="pri-topbar-title">Administración global de la plataforma</div>
            </div>
            <div class="pri-topbar-right">
                <div class="pri-topbar-role">● ACCESO PRIVILEGIADO</div>
                <div class="pri-topbar-user">{html.escape(str(nombre_admin or ''))}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    # ------------------------------------------------------
    # NAVEGACIÓN MÓVIL PROPIA (NO DEPENDE DEL SIDEBAR STREAMLIT)
    # ------------------------------------------------------

    with st.container(key="pri-mobile-navigation"):
        st.caption("MENÚ PRI · CONTROL CENTER")
        mobile_columns = st.columns(2, gap="small")
        for index, (icono, pagina) in enumerate(paginas):
            with mobile_columns[index % 2]:
                if st.button(
                    f"{icono}  {pagina}",
                    key=f"mobile_nav_super_admin_{pagina}",
                    use_container_width=True,
                    type=(
                        "primary"
                        if pagina == st.session_state["pri_super_admin_page"]
                        else "secondary"
                    ),
                ):
                    st.session_state["pri_super_admin_page"] = pagina
                    st.rerun()

    pagina_actual = st.session_state["pri_super_admin_page"]

    # ------------------------------------------------------
    # CONTENIDO
    # ------------------------------------------------------

    if pagina_actual == "Inicio":
        mostrar_inicio(supabase)
    elif pagina_actual == "Vista previa del Workspace":
        from src.workspace_preview import show_workspace_preview
        show_workspace_preview()
    elif pagina_actual == "PRI AI":
        from src.pri_ai import mostrar_pri_ai
        mostrar_pri_ai(supabase)
    elif pagina_actual == "Organizaciones":
        mostrar_organizaciones(supabase)
    elif pagina_actual == "Supermercados":
        mostrar_supermercados(supabase)
    elif pagina_actual == "Usuarios":
        mostrar_usuarios(supabase)
    elif pagina_actual == "Suscripciones":
        mostrar_suscripciones(supabase)
    elif pagina_actual == "Módulos PRI":
        mostrar_modulos_pri(supabase)
    elif pagina_actual == "Configuración":
        mostrar_configuracion()
