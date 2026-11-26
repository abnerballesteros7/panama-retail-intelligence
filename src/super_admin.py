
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

        .stApp,
        .stApp * {
            font-family: 'Inter', sans-serif !important;
        }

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

        .stApp,
        [data-testid="stAppViewContainer"] {
            background-color: #101B2B !important;
            color: #EAF1F8 !important;
        }

        header[data-testid="stHeader"] {
            background-color: #101B2B !important;
            border-bottom: 1px solid #1E3047;
        }

        [data-testid="stToolbar"] {
            background-color: transparent !important;
        }

        [data-testid="stMainBlockContainer"] {
            max-width: 1500px;
            padding-top: 4.5rem !important;
            padding-bottom: 2rem !important;
            padding-left: 2.5rem !important;
            padding-right: 2.5rem !important;
        }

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

        [data-testid="stDataFrame"] {
            border: 1px solid #30445B;
            border-radius: 12px;
            overflow: hidden;
            box-shadow: 0 6px 18px rgba(0, 0, 0, 0.22);
        }

        hr {
            border-color: #243850 !important;
            margin-top: 1rem !important;
            margin-bottom: 1rem !important;
        }

        [data-testid="stCaptionContainer"] {
            color: #7F93A8 !important;
        }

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
    # ESTADÍSTICAS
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
    # INICIO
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
                "Administra las sucursales de las organizaciones."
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
    # ORGANIZACIONES
    # ==========================================

    elif current_page == "Organizaciones":

        st.subheader("🏢 Gestión de organizaciones")

        st.write(
            "Registra, consulta y administra las empresas "
            "que utilizarán Panama Retail Intelligence."
        )

        st.divider()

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

                        sucursales = (
                            supabase.table("Supermarkets")
                            .select("id")
                            .eq("organization_id", org_id)
                            .execute()
                        )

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
    # SUPERMERCADOS
    # ==========================================

    elif current_page == "Supermercados":

        st.subheader("🏬 Gestión de supermercados")

        st.write(
            "Registra, consulta y administra las sucursales "
            "pertenecientes a las organizaciones de PRI."
        )

        st.divider()

        try:

            # ======================================
            # CARGAR ORGANIZACIONES
            # ======================================

            organizaciones_response = (
                supabase.table("organizations")
                .select(
                    "id, name, slug, is_active, subscription_plan"
                )
                .order("name")
                .execute()
            )

            organizaciones = organizaciones_response.data or []

            organizaciones_activas = [
                org for org in organizaciones
                if org.get("is_active")
            ]

            mapa_organizaciones = {
                org["id"]: org["name"]
                for org in organizaciones
            }

            # ======================================
            # REGISTRAR SUPERMERCADO
            # ======================================

            st.markdown("### Registrar nuevo supermercado")

            if not organizaciones_activas:

                st.warning(
                    "No existen organizaciones activas. "
                    "Primero debes registrar o activar una organización."
                )

            else:

                with st.form("form_nuevo_supermercado"):

                    nombre = st.text_input(
                        "Nombre del supermercado",
                        placeholder="Ej. Supermercado Santiago"
                    )

                    correo = st.text_input(
                        "Correo electrónico de contacto",
                        placeholder="contacto@empresa.com"
                    )

                    org_nueva_id = st.selectbox(
                        "Organización propietaria",
                        options=[
                            org["id"]
                            for org in organizaciones_activas
                        ],
                        format_func=lambda x: mapa_organizaciones[x]
                    )

                    registrar = st.form_submit_button(
                        "Registrar supermercado",
                        use_container_width=True
                    )

                    if registrar:

                        nombre = nombre.strip()
                        correo = correo.strip()

                        if not nombre:

                            st.error(
                                "Debes ingresar el nombre del supermercado."
                            )

                        elif correo and not re.fullmatch(
                            r"[^@\s]+@[^@\s]+\.[^@\s]+",
                            correo
                        ):

                            st.error(
                                "Ingresa un correo electrónico válido."
                            )

                        else:

                            try:

                                org_seleccionada = next(
                                    org for org in organizaciones
                                    if org["id"] == org_nueva_id
                                )

                                slug_base = generar_slug(nombre)

                                slug = (
                                    f"{org_seleccionada['slug']}-"
                                    f"{slug_base}"
                                )

                                if not slug_base:

                                    st.error(
                                        "No se pudo generar "
                                        "un identificador válido."
                                    )

                                else:

                                    existente = (
                                        supabase.table("Supermarkets")
                                        .select("id")
                                        .eq("slug", slug)
                                        .execute()
                                    )

                                    if existente.data:

                                        st.error(
                                            "Ya existe un supermercado "
                                            "con ese identificador."
                                        )

                                    else:

                                        datos = {
                                            "name": nombre,
                                            "slug": slug,
                                            "organization_id": org_nueva_id,
                                            "subscription_plan": (
                                                org_seleccionada.get(
                                                    "subscription_plan",
                                                    "free"
                                                )
                                            ),
                                            "is_active": True
                                        }

                                        if correo:
                                            datos["contact_email"] = correo

                                        resultado = (
                                            supabase.table("Supermarkets")
                                            .insert(datos)
                                            .execute()
                                        )

                                        if resultado.data:

                                            st.success(
                                                "Supermercado registrado "
                                                "correctamente."
                                            )

                                            st.info(
                                                f"Identificador: {slug}"
                                            )

                                            st.rerun()

                                        else:

                                            st.error(
                                                "No se confirmó el registro."
                                            )

                            except Exception as e:

                                st.error(
                                    "No se pudo registrar el supermercado."
                                )

                                st.caption(str(e))

        except Exception as e:

            st.error(
                "No se pudieron cargar las organizaciones."
            )

            st.caption(str(e))

        st.divider()

        # ======================================
        # CONSULTAR SUPERMERCADOS
        # ======================================

        st.markdown("### Supermercados registrados")

        try:

            response = (
                supabase.table("Supermarkets")
                .select(
                    "id, name, slug, contact_email, "
                    "is_active, subscription_plan, "
                    "organization_id, created_at"
                )
                .order("id")
                .execute()
            )

            supermercados = response.data or []

            if supermercados:

                # ==================================
                # BUSCADOR
                # ==================================

                busqueda = st.text_input(
                    "🔎 Buscar supermercado",
                    placeholder=(
                        "Nombre, correo, identificador u organización..."
                    ),
                    key="buscar_supermercado"
                ).strip().lower()

                supermercados_filtrados = []

                for supermercado in supermercados:

                    org_nombre = mapa_organizaciones.get(
                        supermercado.get("organization_id"),
                        "Sin organización"
                    )

                    contenido = " ".join([
                        str(supermercado.get("name") or ""),
                        str(supermercado.get("slug") or ""),
                        str(supermercado.get("contact_email") or ""),
                        str(org_nombre)
                    ]).lower()

                    if busqueda in contenido:
                        supermercados_filtrados.append(supermercado)

                st.caption(
                    f"Mostrando {len(supermercados_filtrados)} "
                    f"de {len(supermercados)} supermercados."
                )

                tabla = []

                for supermercado in supermercados_filtrados:

                    tabla.append({
                        "ID": supermercado["id"],
                        "Supermercado": supermercado.get("name") or "—",
                        "Organización": mapa_organizaciones.get(
                            supermercado.get("organization_id"),
                            "Sin organización"
                        ),
                        "Identificador": supermercado.get("slug") or "—",
                        "Correo": supermercado.get(
                            "contact_email"
                        ) or "—",
                        "Plan": str(
                            supermercado.get(
                                "subscription_plan",
                                "free"
                            )
                        ).upper(),
                        "Estado": (
                            "Activa"
                            if supermercado.get("is_active")
                            else "Inactiva"
                        )
                    })

                if tabla:

                    st.dataframe(
                        tabla,
                        use_container_width=True,
                        hide_index=True
                    )

                else:

                    st.info(
                        "No se encontraron supermercados."
                    )

                st.divider()

                # ==================================
                # ADMINISTRAR SUPERMERCADO
                # ==================================

                st.markdown("### Administrar supermercado")

                opciones_supermercados = {
                    supermercado["id"]: (
                        f'{supermercado.get("name") or "Sin nombre"} '
                        f'(ID: {supermercado["id"]})'
                    )
                    for supermercado in supermercados
                }

                supermercado_id = st.selectbox(
                    "Seleccionar supermercado",
                    options=list(opciones_supermercados.keys()),
                    format_func=lambda x: opciones_supermercados[x],
                    key="admin_supermercado_seleccionado"
                )

                supermercado = next(
                    item for item in supermercados
                    if item["id"] == supermercado_id
                )

                org_actual_id = supermercado.get("organization_id")

                org_actual_nombre = mapa_organizaciones.get(
                    org_actual_id,
                    "Sin organización"
                )

                col1, col2, col3 = st.columns(3)

                with col1:
                    st.metric("ID", supermercado["id"])

                with col2:
                    st.metric(
                        "Estado",
                        "Activa"
                        if supermercado.get("is_active")
                        else "Inactiva"
                    )

                with col3:
                    st.metric(
                        "Organización",
                        org_actual_nombre
                    )

                st.caption(
                    f"Identificador: {supermercado.get('slug') or '—'}"
                )

                # ==================================
                # EDITAR SUPERMERCADO
                # ==================================

                st.markdown("#### ✏️ Editar información")

                organizaciones_disponibles = {
                    org["id"]: org["name"]
                    for org in organizaciones
                }

                if org_actual_id not in organizaciones_disponibles:

                    st.warning(
                        "La organización asociada no está disponible. "
                        "No se puede editar esta sucursal hasta resolverlo."
                    )

                else:

                    with st.form(
                        f"form_editar_supermercado_{supermercado_id}"
                    ):

                        nuevo_nombre = st.text_input(
                            "Nombre del supermercado",
                            value=supermercado.get("name") or ""
                        )

                        nuevo_correo = st.text_input(
                            "Correo de contacto",
                            value=supermercado.get("contact_email") or ""
                        )

                        ids_organizaciones = list(
                            organizaciones_disponibles.keys()
                        )

                        nueva_org_id = st.selectbox(
                            "Organización propietaria",
                            options=ids_organizaciones,
                            index=ids_organizaciones.index(org_actual_id),
                            format_func=lambda x: (
                                organizaciones_disponibles[x]
                            )
                        )

                        guardar_supermercado = st.form_submit_button(
                            "Guardar cambios",
                            use_container_width=True
                        )

                        if guardar_supermercado:

                            nuevo_nombre = nuevo_nombre.strip()
                            nuevo_correo = nuevo_correo.strip()

                            if not nuevo_nombre:

                                st.error(
                                    "El nombre no puede estar vacío."
                                )

                            elif nuevo_correo and not re.fullmatch(
                                r"[^@\s]+@[^@\s]+\.[^@\s]+",
                                nuevo_correo
                            ):

                                st.error(
                                    "El correo electrónico no es válido."
                                )

                            else:

                                try:

                                    org_destino = next(
                                        org for org in organizaciones
                                        if org["id"] == nueva_org_id
                                    )

                                    slug_base = generar_slug(nuevo_nombre)

                                    nuevo_slug = (
                                        f"{org_destino['slug']}-"
                                        f"{slug_base}"
                                    )

                                    if not slug_base:

                                        st.error(
                                            "No se pudo generar "
                                            "un identificador válido."
                                        )

                                    else:

                                        duplicado = (
                                            supabase.table("Supermarkets")
                                            .select("id")
                                            .eq("slug", nuevo_slug)
                                            .neq("id", supermercado_id)
                                            .execute()
                                        )

                                        if duplicado.data:

                                            st.error(
                                                "Ya existe otro supermercado "
                                                "con ese identificador."
                                            )

                                        else:

                                            datos_actualizados = {
                                                "name": nuevo_nombre,
                                                "slug": nuevo_slug,
                                                "contact_email": (
                                                    nuevo_correo or None
                                                ),
                                                "organization_id": nueva_org_id,
                                                "subscription_plan": (
                                                    org_destino.get(
                                                        "subscription_plan",
                                                        "free"
                                                    )
                                                )
                                            }

                                            resultado = (
                                                supabase.table("Supermarkets")
                                                .update(datos_actualizados)
                                                .eq("id", supermercado_id)
                                                .select("id")
                                                .execute()
                                            )

                                            if resultado.data:

                                                st.success(
                                                    "Supermercado actualizado "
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
                                        "No se pudo actualizar el supermercado."
                                    )

                                    st.caption(str(e))

                st.divider()

                # ==================================
                # ACTIVAR / DESACTIVAR
                # ==================================

                st.markdown("#### 🔄 Estado del supermercado")

                if supermercado.get("is_active"):

                    st.success(
                        "Este supermercado está activo."
                    )

                    if st.button(
                        "Desactivar supermercado",
                        key=f"desactivar_supermercado_{supermercado_id}",
                        use_container_width=True
                    ):

                        try:

                            resultado = (
                                supabase.table("Supermarkets")
                                .update({"is_active": False})
                                .eq("id", supermercado_id)
                                .select("id")
                                .execute()
                            )

                            if resultado.data:

                                st.success(
                                    "Supermercado desactivado correctamente."
                                )

                                st.rerun()

                            else:

                                st.error(
                                    "No se confirmó el cambio de estado."
                                )

                        except Exception as e:

                            st.error(
                                "No se pudo desactivar el supermercado."
                            )

                            st.caption(str(e))

                else:

                    st.warning(
                        "Este supermercado está inactivo."
                    )

                    if st.button(
                        "Activar supermercado",
                        key=f"activar_supermercado_{supermercado_id}",
                        use_container_width=True
                    ):

                        try:

                            resultado = (
                                supabase.table("Supermarkets")
                                .update({"is_active": True})
                                .eq("id", supermercado_id)
                                .select("id")
                                .execute()
                            )

                            if resultado.data:

                                st.success(
                                    "Supermercado activado correctamente."
                                )

                                st.rerun()

                            else:

                                st.error(
                                    "No se confirmó el cambio de estado."
                                )

                        except Exception as e:

                            st.error(
                                "No se pudo activar el supermercado."
                            )

                            st.caption(str(e))

                st.divider()

                # ==================================
                # ELIMINAR SUPERMERCADO
                # ==================================

                st.markdown("#### 🗑️ Eliminar supermercado")

                st.warning(
                    "La eliminación es permanente. "
                    "No se eliminarán automáticamente ventas, "
                    "inventarios, productos ni usuarios."
                )

                confirmar = st.checkbox(
                    "Confirmo que deseo eliminar permanentemente "
                    f"'{supermercado.get('name')}'.",
                    key=f"confirmar_eliminar_supermercado_{supermercado_id}"
                )

                if st.button(
                    "Eliminar supermercado permanentemente",
                    key=f"eliminar_supermercado_{supermercado_id}",
                    disabled=not confirmar,
                    use_container_width=True
                ):

                    try:

                        dependencias = []

                        verificaciones = [
                            ("profiles", "supermarket_id", "usuarios"),
                            ("products", "supermarket_id", "productos"),
                            ("sales", "supermarket_id", "ventas"),
                            ("daily_sales", "supermarket_id", "ventas diarias"),
                            ("inventory", "supermarket_id", "inventarios"),
                            ("csv_imports", "supermarket_id", "importaciones"),
                            ("price_history", "supermarket_id", "historial de precios")
                        ]

                        # Cada consulta debe completarse.
                        # Si alguna falla, la eliminación se cancela.

                        for tabla, columna, etiqueta in verificaciones:

                            registros = (
                                supabase.table(tabla)
                                .select("id", count="exact")
                                .eq(columna, supermercado_id)
                                .limit(1)
                                .execute()
                            )

                            cantidad = registros.count or 0

                            if cantidad > 0:

                                dependencias.append(
                                    f"{cantidad} registro(s) de {etiqueta}"
                                )

                        if dependencias:

                            st.error(
                                "No se puede eliminar este supermercado. "
                                "Tiene registros relacionados: "
                                + ", ".join(dependencias)
                            )

                        else:

                            resultado = (
                                supabase.table("Supermarkets")
                                .delete()
                                .eq("id", supermercado_id)
                                .select("id")
                                .execute()
                            )

                            if resultado.data:

                                st.success(
                                    "Supermercado eliminado correctamente."
                                )

                                st.rerun()

                            else:

                                st.error(
                                    "No se confirmó la eliminación. "
                                    "Puede existir otra dependencia "
                                    "o una restricción de seguridad."
                                )

                    except Exception as e:

                        st.error(
                            "No se pudo verificar o eliminar el supermercado. "
                            "Por seguridad, no se realizó la eliminación "
                            "si alguna comprobación falló."
                        )

                        st.caption(str(e))

            else:

                st.info(
                    "Todavía no hay supermercados registrados."
                )

        except Exception as e:

            st.error(
                "No se pudieron cargar los supermercados."
            )

            st.caption(str(e))

    # ==========================================
    # USUARIOS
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
    # SUSCRIPCIONES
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
    # CONFIGURACIÓN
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
    

