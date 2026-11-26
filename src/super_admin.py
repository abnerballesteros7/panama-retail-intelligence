
import re
import unicodedata

import streamlit as st

from src.supabase_client import get_supabase_client


def generar_slug(nombre):

    texto = unicodedata.normalize("NFKD", nombre)
    texto = texto.encode("ascii", "ignore").decode("ascii")
    texto = texto.lower().strip()
    texto = re.sub(r"[^a-z0-9]+", "-", texto)
    texto = texto.strip("-")

    return texto


def show_super_admin():

    supabase = get_supabase_client()

    # ==========================================
    # DISEÑO VISUAL PRI
    # ==========================================

    st.markdown("""
        <style>

        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

        /* ======================================
           TIPOGRAFÍA PRI
        ====================================== */

        .stApp,
        .stApp * {
            font-family: 'Inter', sans-serif !important;
        }

        /* RESTAURAR FUENTE DE ICONOS STREAMLIT */

        .material-symbols-rounded,
        .material-symbols-outlined,
        [class*="material-symbols"],
        [data-testid="stIconMaterial"] {
            font-family: 'Material Symbols Rounded' !important;
            font-weight: normal !important;
            font-style: normal !important;
            font-size: 24px !important;
            line-height: 1 !important;
            letter-spacing: normal !important;
            text-transform: none !important;
            display: inline-block !important;
            white-space: nowrap !important;
            direction: ltr !important;
            font-feature-settings: 'liga' !important;
            -webkit-font-feature-settings: 'liga' !important;
            -webkit-font-smoothing: antialiased !important;
        }

        /* ======================================
           FONDO GENERAL
        ====================================== */

        .stApp,
        [data-testid="stAppViewContainer"] {
            background-color: #101B2B !important;
            color: #EAF1F8 !important;
        }

        /* BARRA SUPERIOR */

        header[data-testid="stHeader"] {
            background-color: #101B2B !important;
            border-bottom: 1px solid #1E3047;
        }

        [data-testid="stToolbar"] {
            background-color: transparent !important;
        }

        /* CONTENEDOR PRINCIPAL */

        [data-testid="stMainBlockContainer"] {
            max-width: 1500px;
            padding-top: 4.5rem !important;
            padding-bottom: 2rem !important;
            padding-left: 2.5rem !important;
            padding-right: 2.5rem !important;
        }

        /* ======================================
           SCROLLBAR
        ====================================== */

        ::-webkit-scrollbar {
            width: 8px;
            height: 8px;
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
            color: #6F869C !important;
            font-size: 11px !important;
            font-weight: 600;
            letter-spacing: 1.2px;
        }

        [data-testid="stSidebar"] .stButton {
            margin-bottom: -7px;
        }

        [data-testid="stSidebar"] div.stButton > button {
            min-height: 40px !important;
            padding: 5px 14px !important;
            font-size: 13px !important;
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
            font-size: 28px;
            font-weight: 800;
            letter-spacing: 3px;
            line-height: 1.2;
        }

        .pri-subtitle {
            color: #7F93A8 !important;
            font-size: 10px;
            letter-spacing: 1.6px;
            margin-top: 2px;
        }

        /* ======================================
           ENCABEZADOS
        ====================================== */

        .pri-heading {
            color: #EAF1F8 !important;
            font-size: 42px !important;
            font-weight: 800 !important;
            letter-spacing: -1px !important;
            line-height: 1.25 !important;
        }

        .pri-description {
            color: #9FB2C6 !important;
            font-size: 18px !important;
            font-weight: 400 !important;
        }

        .stApp h1 {
            font-size: 42px !important;
            font-weight: 800 !important;
        }

        .stApp h2 {
            font-size: 32px !important;
            font-weight: 750 !important;
        }

        .stApp h3 {
            font-size: 28px !important;
            font-weight: 700 !important;
        }

        /* ======================================
           TARJETAS KPI
        ====================================== */

        .pri-card {
            position: relative;
            overflow: hidden;
            background: linear-gradient(145deg, #1C2E44 0%, #162538 100%);
            border: 1px solid #2B4058;
            border-radius: 14px;
            padding: 18px 20px;
            min-height: 108px;
            box-shadow: 0 6px 18px rgba(0, 0, 0, 0.25);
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
            transform: translateY(-3px);
            border-color: #55C5B4;
        }

        .pri-card-title {
            color: #9FB2C6 !important;
            font-size: 14px !important;
            font-weight: 600;
            letter-spacing: 1px;
        }

        .pri-card-value {
            color: #55C5B4 !important;
            font-size: 36px !important;
            font-weight: 800;
            margin-top: 8px;
        }

        /* ======================================
           BOTONES
        ====================================== */

        div.stButton > button {
            background-color: #1A2A3D !important;
            color: #FFFFFF !important;
            border: 1px solid #30445B !important;
            border-radius: 8px !important;
            min-height: 40px !important;
            padding: 5px 12px !important;
            font-size: 13px !important;
            font-weight: 500 !important;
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
            background: linear-gradient(145deg, #1C2E44 0%, #162538 100%) !important;
            border: 1px solid #2B4058 !important;
            border-left: 4px solid #55C5B4 !important;
            border-radius: 12px !important;
            padding: 14px 18px !important;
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

        /* AVISO DE ROL EN BARRA LATERAL */

        [data-testid="stSidebar"] [data-testid="stAlertContainer"],
        [data-testid="stSidebar"] [data-testid="stAlert"] > div {
            background: rgba(85, 197, 180, 0.12) !important;
            border: 1px solid rgba(85, 197, 180, 0.45) !important;
            border-left: 4px solid #55C5B4 !important;
            padding: 10px 14px !important;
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
            box-shadow: 0 6px 18px rgba(0, 0, 0, 0.22);
        }

        /* ======================================
           SEPARADORES
        ====================================== */

        hr {
            border-color: #243850 !important;
            margin-top: 1rem !important;
            margin-bottom: 1rem !important;
        }

        /* ======================================
           PIE DE PÁGINA
        ====================================== */

        [data-testid="stCaptionContainer"] {
            color: #7F93A8 !important;
        }

        /* ======================================
           CONTROL DE BARRA LATERAL
        ====================================== */

        [data-testid="stSidebarCollapsedControl"] button,
        [data-testid="stSidebarCollapseButton"] button {
            color: #55C5B4 !important;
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
            ("Organizaciones", "🏢 Organizaciones"),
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
                "🏢 **Organizaciones**\n\n"
                "Registra y administra las empresas clientes de PRI."
            )

            if st.button(
                "Ver organizaciones",
                use_container_width=True
            ):
                st.session_state["admin_page"] = "Organizaciones"
                st.rerun()

        with col2:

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

        col3, col4 = st.columns(2, gap="medium")

        with col3:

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

        with col4:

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

        col5, col6 = st.columns(2, gap="medium")

        with col5:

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
    # PÁGINA ORGANIZACIONES
    # ==========================================

    elif current_page == "Organizaciones":

        st.subheader("🏢 Gestión de organizaciones")

        st.write(
            "Registra, consulta y administra las empresas "
            "que utilizarán Panama Retail Intelligence."
        )

        st.divider()

        # ======================================
        # REGISTRAR ORGANIZACIÓN
        # ======================================

        st.markdown("### Registrar nueva organización")

        with st.form("form_nueva_organizacion"):

            nombre = st.text_input(
                "Nombre de la organización",
                placeholder="Ej. Supermercados Panamá"
            )

            correo = st.text_input(
                "Correo electrónico de contacto",
                placeholder="contacto@empresa.com"
            )

            plan = st.selectbox(
                "Plan de suscripción",
                [
                    "free",
                    "basic",
                    "professional",
                    "enterprise"
                ],
                format_func=lambda x: {
                    "free": "Free",
                    "basic": "Basic",
                    "professional": "Professional",
                    "enterprise": "Enterprise"
                }[x]
            )

            registrar = st.form_submit_button(
                "Registrar organización",
                use_container_width=True
            )

            if registrar:

                nombre = nombre.strip()
                correo = correo.strip()

                if not nombre:

                    st.error(
                        "Debes ingresar el nombre de la organización."
                    )

                elif correo and not re.fullmatch(
                    r"[^@\s]+@[^@\s]+\.[^@\s]+",
                    correo
                ):

                    st.error(
                        "Ingresa un correo electrónico válido."
                    )

                else:

                    slug = generar_slug(nombre)

                    if not slug:

                        st.error(
                            "No se pudo generar un identificador válido."
                        )

                    else:

                        try:

                            existente = (
                                supabase.table("organizations")
                                .select("id")
                                .eq("slug", slug)
                                .execute()
                            )

                            if existente.data:

                                st.error(
                                    f"Ya existe una organización "
                                    f"con el identificador '{slug}'."
                                )

                            else:

                                datos = {
                                    "name": nombre,
                                    "slug": slug,
                                    "subscription_plan": plan,
                                    "is_active": True
                                }

                                if correo:
                                    datos["contact_email"] = correo

                                resultado = (
                                    supabase.table("organizations")
                                    .insert(datos)
                                    .execute()
                                )

                                if resultado.data:

                                    st.success(
                                        f"¡Organización '{nombre}' "
                                        "registrada correctamente!"
                                    )

                                    st.info(
                                        f"Identificador generado: {slug}"
                                    )

                                    st.rerun()

                                else:

                                    st.error(
                                        "No se recibió confirmación "
                                        "del registro."
                                    )

                        except Exception as e:

                            st.error(
                                "No se pudo registrar la organización."
                            )

                            st.caption(str(e))

        st.divider()

        # ======================================
        # CONSULTAR ORGANIZACIONES
        # ======================================

        st.markdown("### Organizaciones registradas")

        try:

            organizaciones_response = (
                supabase.table("organizations")
                .select(
                    "id, name, slug, contact_email, "
                    "is_active, subscription_plan, created_at"
                )
                .order("id")
                .execute()
            )

            organizaciones = organizaciones_response.data or []

            if organizaciones:

                # ==================================
                # BUSCADOR
                # ==================================

                busqueda = st.text_input(
                    "🔎 Buscar organización",
                    placeholder="Nombre, correo o identificador..."
                ).strip().lower()

                organizaciones_filtradas = [
                    org for org in organizaciones
                    if busqueda in str(org.get("name", "")).lower()
                    or busqueda in str(org.get("slug", "")).lower()
                    or busqueda in str(
                        org.get("contact_email") or ""
                    ).lower()
                ]

                st.caption(
                    f"Mostrando {len(organizaciones_filtradas)} "
                    f"de {len(organizaciones)} organizaciones."
                )

                if organizaciones_filtradas:

                    tabla = []

                    for org in organizaciones_filtradas:

                        tabla.append({
                            "ID": org["id"],
                            "Organización": org["name"],
                            "Identificador": org["slug"],
                            "Correo": org.get("contact_email") or "—",
                            "Plan": str(
                                org.get("subscription_plan", "")
                            ).upper(),
                            "Estado": (
                                "Activa"
                                if org.get("is_active")
                                else "Inactiva"
                            )
                        })

                    st.dataframe(
                        tabla,
                        use_container_width=True,
                        hide_index=True
                    )

                else:

                    st.info(
                        "No se encontraron organizaciones."
                    )

                st.divider()

                # ==================================
                # ADMINISTRAR ORGANIZACIÓN
                # ==================================

                st.markdown("### Administrar organización")

                opciones = {
                    org["id"]: (
                        f'{org["name"]} '
                        f'({"Activa" if org.get("is_active") else "Inactiva"})'
                    )
                    for org in organizaciones
                }

                org_id = st.selectbox(
                    "Seleccionar organización",
                    options=list(opciones.keys()),
                    format_func=lambda x: opciones[x],
                    key="admin_org_seleccionada"
                )

                organizacion = next(
                    org for org in organizaciones
                    if org["id"] == org_id
                )

                col1, col2, col3 = st.columns(3)

                with col1:
                    st.metric("ID", organizacion["id"])

                with col2:
                    st.metric(
                        "Estado",
                        "Activa"
                        if organizacion.get("is_active")
                        else "Inactiva"
                    )

                with col3:
                    st.metric(
                        "Plan",
                        str(
                            organizacion.get("subscription_plan", "")
                        ).upper()
                    )

                # ==================================
                # EDITAR ORGANIZACIÓN
                # ==================================

                st.markdown("#### ✏️ Editar información")

                with st.form(f"form_editar_org_{org_id}"):

                    nuevo_nombre = st.text_input(
                        "Nombre",
                        value=organizacion["name"]
                    )

                    nuevo_correo = st.text_input(
                        "Correo de contacto",
                        value=organizacion.get("contact_email") or ""
                    )

                    planes = [
                        "free",
                        "basic",
                        "professional",
                        "enterprise"
                    ]

                    plan_actual = organizacion.get(
                        "subscription_plan",
                        "free"
                    )

                    indice_plan = (
                        planes.index(plan_actual)
                        if plan_actual in planes
                        else 0
                    )

                    nuevo_plan = st.selectbox(
                        "Plan de suscripción",
                        planes,
                        index=indice_plan,
                        format_func=lambda x: {
                            "free": "Free",
                            "basic": "Basic",
                            "professional": "Professional",
                            "enterprise": "Enterprise"
                        }[x]
                    )

                    guardar = st.form_submit_button(
                        "Guardar cambios",
                        use_container_width=True
                    )

                    if guardar:

                        nuevo_nombre = nuevo_nombre.strip()
                        nuevo_correo = nuevo_correo.strip()

                        if not nuevo_nombre:

                            st.error("El nombre no puede estar vacío.")

                        elif nuevo_correo and not re.fullmatch(
                            r"[^@\s]+@[^@\s]+\.[^@\s]+",
                            nuevo_correo
                        ):

                            st.error("El correo electrónico no es válido.")

                        else:

                            nuevo_slug = generar_slug(nuevo_nombre)

                            if not nuevo_slug:

                                st.error(
                                    "No se pudo generar un identificador válido."
                                )

                            else:

                                try:

                                    duplicado = (
                                        supabase.table("organizations")
                                        .select("id")
                                        .eq("slug", nuevo_slug)
                                        .neq("id", org_id)
                                        .execute()
                                    )

                                    if duplicado.data:

                                        st.error(
                                            "Otra organización ya utiliza "
                                            "ese identificador."
                                        )

                                    else:

                                        datos_actualizados = {
                                            "name": nuevo_nombre,
                                            "slug": nuevo_slug,
                                            "contact_email": (
                                                nuevo_correo or None
                                            ),
                                            "subscription_plan": nuevo_plan
                                        }

                                        resultado = (
                                            supabase.table("organizations")
                                            .update(datos_actualizados)
                                            .eq("id", org_id)
                                            .select("id")
                                            .execute()
                                        )

                                        if resultado.data:

                                            st.success(
                                                "Organización actualizada "
                                                "correctamente."
                                            )

                                            st.rerun()

                                        else:

                                            st.error(
                                                "No se confirmó la actualización. "
                                                "Verifica los permisos RLS."
                                            )

                                except Exception as e:

                                    st.error(
                                        "No se pudo actualizar la organización."
                                    )

                                    st.caption(str(e))

                st.divider()

                # ==================================
                # ACTIVAR / DESACTIVAR
                # ==================================

                st.markdown("#### 🔄 Estado de la organización")

                estado_actual = organizacion.get("is_active", False)

                if estado_actual:

                    st.success("Esta organización está activa.")

                    if st.button(
                        "Desactivar organización",
                        key=f"desactivar_org_{org_id}",
                        use_container_width=True
                    ):

                        try:

                            resultado = (
                                supabase.table("organizations")
                                .update({"is_active": False})
                                .eq("id", org_id)
                                .select("id")
                                .execute()
                            )

                            if resultado.data:

                                st.success(
                                    "Organización desactivada correctamente."
                                )

                                st.rerun()

                            else:

                                st.error(
                                    "No se confirmó el cambio de estado."
                                )

                        except Exception as e:

                            st.error(
                                "No se pudo desactivar la organización."
                            )

                            st.caption(str(e))

                else:

                    st.warning("Esta organización está inactiva.")

                    if st.button(
                        "Activar organización",
                        key=f"activar_org_{org_id}",
                        use_container_width=True
                    ):

                        try:

                            resultado = (
                                supabase.table("organizations")
                                .update({"is_active": True})
                                .eq("id", org_id)
                                .select("id")
                                .execute()
                            )

                            if resultado.data:

                                st.success(
                                    "Organización activada correctamente."
                                )

                                st.rerun()

                            else:

                                st.error(
                                    "No se confirmó el cambio de estado."
                                )

                        except Exception as e:

                            st.error(
                                "No se pudo activar la organización."
                            )

                            st.caption(str(e))

                st.divider()

                # ==================================
                # ELIMINAR ORGANIZACIÓN
                # ==================================

                st.markdown("#### 🗑️ Eliminar organización")

                st.warning(
                    "La eliminación es permanente. "
                    "No se eliminarán automáticamente sucursales, "
                    "usuarios ni otros registros relacionados."
                )

                confirmar_eliminacion = st.checkbox(
                    f"Confirmo que deseo eliminar permanentemente "
                    f"'{organizacion['name']}'.",
                    key=f"confirmar_eliminar_org_{org_id}"
                )

                if st.button(
                    "Eliminar organización permanentemente",
                    key=f"eliminar_org_{org_id}",
                    disabled=not confirmar_eliminacion,
                    use_container_width=True
                ):

                    try:

                        # Verificar sucursales asociadas.

                        sucursales = (
                            supabase.table("Supermarkets")
                            .select("id")
                            .eq("organization_id", org_id)
                            .execute()
                        )

                        # Verificar miembros asociados.

                        miembros = (
                            supabase.table("organization_members")
                            .select("user_id")
                            .eq("organization_id", org_id)
                            .execute()
                        )

                        dependencias = []

                        if sucursales.data:
                            dependencias.append(
                                f"{len(sucursales.data)} sucursal(es)"
                            )

                        if miembros.data:
                            dependencias.append(
                                f"{len(miembros.data)} miembro(s)"
                            )

                        if dependencias:

                            st.error(
                                "No se puede eliminar esta organización. "
                                "Tiene registros asociados: "
                                + ", ".join(dependencias)
                                + ". Resuelve esas relaciones primero."
                            )

                        else:

                            resultado = (
                                supabase.table("organizations")
                                .delete()
                                .eq("id", org_id)
                                .select("id")
                                .execute()
                            )

                            if resultado.data:

                                st.success(
                                    "Organización eliminada correctamente."
                                )

                                st.rerun()

                            else:

                                st.error(
                                    "No se confirmó la eliminación. "
                                    "Puede existir otra dependencia o "
                                    "una restricción de seguridad."
                                )

                    except Exception as e:

                        st.error(
                            "No se pudo eliminar la organización. "
                            "Puede tener otras relaciones protegidas "
                            "por la base de datos o faltar permisos."
                        )

                        st.caption(str(e))

            else:

                st.info(
                    "Todavía no hay organizaciones registradas. "
                    "Puedes crear la primera desde el formulario."
                )

        except Exception as e:

            st.error(
                "No se pudieron cargar las organizaciones."
            )

            st.caption(str(e))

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
