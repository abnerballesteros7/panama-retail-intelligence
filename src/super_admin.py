
import re
import unicodedata
import streamlit as st

from src.supabase_client import get_supabase_client


# ============================================================
# FUNCIONES AUXILIARES
# ============================================================

def generar_slug(texto):
    texto = unicodedata.normalize("NFKD", str(texto))
    texto = texto.encode("ascii", "ignore").decode("ascii")
    texto = texto.lower().strip()
    texto = re.sub(r"[^a-z0-9]+", "-", texto)
    return texto.strip("-")


def correo_valido(correo):
    return bool(
        re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            correo.strip()
        )
    )


def obtener_datos(tabla, columnas="*"):
    response = (
        get_supabase_client()
        .table(tabla)
        .select(columnas)
        .execute()
    )
    return response.data or []


def existe_registro(tabla, columna, valor):
    response = (
        get_supabase_client()
        .table(tabla)
        .select("id")
        .eq(columna, valor)
        .limit(1)
        .execute()
    )
    return bool(response.data)


def mostrar_error(mensaje, error):
    st.error(mensaje)
    st.caption(str(error))


def verificar_dependencias(tabla, columna, valor):
    """
    Devuelve True si encuentra dependencias.
    Si la consulta falla, lanza la excepción para impedir
    eliminaciones inseguras.
    """
    response = (
        get_supabase_client()
        .table(tabla)
        .select("id")
        .eq(columna, valor)
        .limit(1)
        .execute()
    )
    return bool(response.data)


# ============================================================
# PANEL PRINCIPAL
# ============================================================

def show_super_admin():

    supabase = get_supabase_client()

    # ========================================================
    # DISEÑO VISUAL PRI
    # ========================================================

    st.markdown("""
        <style>
        .stApp,
        [data-testid="stAppViewContainer"] {
            background-color: #101B2B !important;
            color: #EAF1F8 !important;
        }

        header[data-testid="stHeader"] {
            background-color: #101B2B !important;
            border-bottom: 1px solid #1E3047;
        }

        [data-testid="stMainBlockContainer"] {
            max-width: 1500px;
            padding: 2rem !important;
            box-sizing: border-box;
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

        [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
            color: #91A6BA !important;
            font-size: 11px !important;
            font-weight: 600;
            letter-spacing: 1px;
        }

        [data-testid="stSidebar"] div.stButton > button {
            min-height: 39px !important;
            background: transparent !important;
            border: 1px solid #1E3047 !important;
            text-align: left;
        }

        [data-testid="stSidebar"] div.stButton > button:hover {
            background: #16293D !important;
            border-color: #55C5B4 !important;
        }

        .pri-brand {
            color: #55C5B4 !important;
            font-size: 28px;
            font-weight: 800;
            letter-spacing: 3px;
        }

        .pri-subtitle {
            color: #7F93A8 !important;
            font-size: 10px;
            letter-spacing: 1.6px;
        }

        .pri-heading {
            color: #FFFFFF !important;
            font-size: 30px;
            font-weight: 750;
            margin-bottom: 4px;
        }

        .pri-description {
            color: #A8B9CA !important;
            font-size: 13px;
            margin-bottom: 14px;
        }

        .pri-card {
            background: linear-gradient(
                145deg, #1C2E44 0%, #162538 100%
            );
            border: 1px solid #2B4058;
            border-radius: 12px;
            padding: 16px;
            min-height: 100px;
            box-shadow: 0 4px 12px rgba(0,0,0,.2);
            transition: .2s ease;
        }

        .pri-card:hover {
            transform: translateY(-2px);
            border-color: #55C5B4;
        }

        .pri-card-title {
            color: #9FB2C6 !important;
            font-size: 10px;
            font-weight: 600;
            letter-spacing: .8px;
        }

        .pri-card-value {
            color: #55C5B4 !important;
            font-size: 26px;
            font-weight: 800;
            margin-top: 5px;
        }

        div.stButton > button,
        div.stFormSubmitButton > button {
            background: #1A2A3D !important;
            color: #FFFFFF !important;
            border: 1px solid #30445B !important;
            border-radius: 8px !important;
            min-height: 38px !important;
            transition: .2s ease;
        }

        div.stButton > button:hover,
        div.stFormSubmitButton > button:hover {
            background: #245064 !important;
            border-color: #55C5B4 !important;
        }

        [data-testid="stDataFrame"] {
            border: 1px solid #30445B;
            border-radius: 12px;
            overflow: hidden;
        }

        [data-testid="stAlertContainer"] {
            background: #1A2A3D !important;
            border: 1px solid #30445B !important;
            border-radius: 10px !important;
        }

        h1, h2, h3, p, label {
            color: #EAF1F8;
        }

        hr {
            border-color: #243850 !important;
        }

        [data-testid="stCaptionContainer"] {
            color: #7F93A8 !important;
        }
        </style>
    """, unsafe_allow_html=True)

    # ========================================================
    # NAVEGACIÓN
    # ========================================================

    paginas = [
        ("Inicio", "🏠 Inicio"),
        ("Organizaciones", "🏢 Organizaciones"),
        ("Supermercados", "🏬 Supermercados"),
        ("Usuarios", "👥 Usuarios"),
        ("Suscripciones", "💳 Suscripciones"),
        ("Configuración", "⚙️ Configuración")
    ]

    if "admin_page" not in st.session_state:
        st.session_state["admin_page"] = "Inicio"

    with st.sidebar:

        st.markdown(
            '<div class="pri-brand">PRI</div>',
            unsafe_allow_html=True
        )

        st.markdown(
            '<div class="pri-subtitle">'
            'PANAMA RETAIL INTELLIGENCE'
            '</div>',
            unsafe_allow_html=True
        )

        st.divider()
        st.caption("MENÚ PRINCIPAL")

        for page, label in paginas:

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

    # ========================================================
    # ENCABEZADO Y ESTADÍSTICAS
    # ========================================================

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

    total_organizaciones = 0
    total_supermercados = 0
    total_usuarios = 0

    try:
        total_organizaciones = len(
            obtener_datos("organizations", "id")
        )
        total_supermercados = len(
            obtener_datos("Supermarkets", "id")
        )
        total_usuarios = len(
            obtener_datos("profiles", "id")
        )
    except Exception as e:
        st.warning(
            "No se pudieron actualizar todas las estadísticas."
        )
        st.caption(str(e))

    # ========================================================
    # INICIO
    # ========================================================

    if current_page == "Inicio":

        st.subheader("Resumen de la plataforma")

        col1, col2, col3 = st.columns(3, gap="medium")

        indicadores = [
            (col1, "ORGANIZACIONES", total_organizaciones),
            (col2, "SUCURSALES", total_supermercados),
            (col3, "USUARIOS REGISTRADOS", total_usuarios)
        ]

        for columna, titulo, valor in indicadores:
            with columna:
                st.markdown(f"""
                    <div class="pri-card">
                        <div class="pri-card-title">
                            {titulo}
                        </div>
                        <div class="pri-card-value">
                            {valor}
                        </div>
                    </div>
                """, unsafe_allow_html=True)

        st.divider()
        st.subheader("Administración de PRI")

        accesos = st.columns(2)

        accesos_data = [
            ("Organizaciones", "🏢 Organizaciones"),
            ("Supermercados", "🏬 Supermercados"),
            ("Usuarios", "👥 Usuarios"),
            ("Suscripciones", "💳 Suscripciones")
        ]

        for i, (pagina, titulo) in enumerate(accesos_data):

            with accesos[i % 2]:
                st.info(titulo)

                if st.button(
                    f"Abrir {pagina.lower()}",
                    key=f"acceso_{pagina}",
                    use_container_width=True
                ):
                    st.session_state["admin_page"] = pagina
                    st.rerun()

    # ========================================================
    # ORGANIZACIONES
    # ========================================================

    elif current_page == "Organizaciones":

        st.subheader("🏢 Gestión de organizaciones")

        st.write(
            "Administra las empresas clientes registradas en PRI."
        )

        st.divider()

        # CREAR ORGANIZACIÓN

        st.markdown("### Registrar organización")

        with st.form("form_crear_organizacion"):

            nombre = st.text_input(
                "Nombre de la organización",
                placeholder="Ej. Supermercados de Panamá"
            )

            correo = st.text_input(
                "Correo de contacto",
                placeholder="contacto@empresa.com"
            )

            plan = st.selectbox(
                "Plan",
                ["free", "basic", "professional", "enterprise"]
            )

            crear = st.form_submit_button(
                "Registrar organización",
                use_container_width=True
            )

            if crear:

                nombre = nombre.strip()
                correo = correo.strip().lower()
                slug = generar_slug(nombre)

                if not nombre or not slug:
                    st.error("Ingresa un nombre válido.")

                elif correo and not correo_valido(correo):
                    st.error("El correo electrónico no es válido.")

                else:
                    try:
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

                    except Exception as e:
                        mostrar_error(
                            "No se pudo registrar la organización. "
                            "Verifica que el slug no esté duplicado.",
                            e
                        )

        st.divider()

        # LISTADO

        st.markdown("### Organizaciones registradas")

        try:
            organizaciones = obtener_datos(
                "organizations",
                "id, name, slug, contact_email, "
                "subscription_plan, is_active, created_at"
            )

            busqueda = st.text_input(
                "🔎 Buscar organización",
                key="buscar_organizacion",
                placeholder="Nombre, slug o correo..."
            ).strip().lower()

            filtradas = [
                org for org in organizaciones
                if busqueda in str(org.get("name") or "").lower()
                or busqueda in str(org.get("slug") or "").lower()
                or busqueda in str(
                    org.get("contact_email") or ""
                ).lower()
            ]

            st.caption(
                f"Mostrando {len(filtradas)} "
                f"de {len(organizaciones)} organizaciones."
            )

            st.dataframe(
                [
                    {
                        "ID": o["id"],
                        "Organización": o.get("name"),
                        "Slug": o.get("slug"),
                        "Correo": o.get("contact_email") or "—",
                        "Plan": o.get("subscription_plan"),
                        "Estado": (
                            "Activa" if o.get("is_active")
                            else "Inactiva"
                        )
                    }
                    for o in filtradas
                ],
                use_container_width=True,
                hide_index=True
            )

            if organizaciones:

                st.divider()
                st.markdown("### Editar organización")

                opciones = {
                    o["id"]: (
                        f'{o["name"]} (ID: {o["id"]})'
                    )
                    for o in organizaciones
                }

                org_id = st.selectbox(
                    "Seleccionar organización",
                    list(opciones.keys()),
                    format_func=lambda x: opciones[x],
                    key="organizacion_editar"
                )

                org = next(
                    o for o in organizaciones
                    if o["id"] == org_id
                )

                with st.form("form_editar_organizacion"):

                    nuevo_nombre = st.text_input(
                        "Nombre",
                        value=org.get("name") or ""
                    )

                    nuevo_slug = st.text_input(
                        "Slug",
                        value=org.get("slug") or ""
                    )

                    nuevo_correo = st.text_input(
                        "Correo",
                        value=org.get("contact_email") or ""
                    )

                    planes = [
                        "free",
                        "basic",
                        "professional",
                        "enterprise"
                    ]

                    plan_actual = org.get(
                        "subscription_plan"
                    ) or "free"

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
                        nuevo_slug = generar_slug(nuevo_slug)
                        nuevo_correo = nuevo_correo.strip().lower()

                        if not nuevo_nombre or not nuevo_slug:
                            st.error(
                                "El nombre y el slug son obligatorios."
                            )

                        elif (
                            nuevo_correo
                            and not correo_valido(nuevo_correo)
                        ):
                            st.error("El correo no es válido.")

                        else:
                            try:
                                supabase.table(
                                    "organizations"
                                ).update({
                                    "name": nuevo_nombre,
                                    "slug": nuevo_slug,
                                    "contact_email": (
                                        nuevo_correo or None
                                    ),
                                    "subscription_plan": nuevo_plan
                                }).eq("id", org_id).execute()

                                st.success(
                                    "Organización actualizada."
                                )
                                st.rerun()

                            except Exception as e:
                                mostrar_error(
                                    "No se pudo actualizar la organización.",
                                    e
                                )

                # ACTIVAR / DESACTIVAR

                st.markdown("### Estado de organización")

                estado_actual = bool(org.get("is_active"))

                if st.button(
                    (
                        "Desactivar organización"
                        if estado_actual
                        else "Activar organización"
                    ),
                    key=f"estado_org_{org_id}"
                ):

                    try:
                        supabase.table(
                            "organizations"
                        ).update({
                            "is_active": not estado_actual
                        }).eq("id", org_id).execute()

                        st.success("Estado actualizado.")
                        st.rerun()

                    except Exception as e:
                        mostrar_error(
                            "No se pudo cambiar el estado.",
                            e
                        )

                # ELIMINACIÓN SEGURA

                st.markdown("### Eliminar organización")

                confirmar_org = st.checkbox(
                    "Confirmo que deseo eliminar esta organización.",
                    key=f"confirmar_org_{org_id}"
                )

                if st.button(
                    "Eliminar organización",
                    key=f"eliminar_org_{org_id}",
                    disabled=not confirmar_org
                ):

                    try:
                        dependencias = [
                            ("Supermarkets", "organization_id"),
                            ("organization_members", "organization_id")
                        ]

                        encontrada = False

                        for tabla, columna in dependencias:
                            if verificar_dependencias(
                                tabla, columna, org_id
                            ):
                                encontrada = True
                                break

                        if encontrada:
                            st.error(
                                "No se puede eliminar: la organización "
                                "tiene sucursales o miembros asociados."
                            )

                        else:
                            supabase.table(
                                "organizations"
                            ).delete().eq("id", org_id).execute()

                            st.success(
                                "Organización eliminada."
                            )
                            st.rerun()

                    except Exception as e:
                        mostrar_error(
                            "No se pudo verificar o eliminar la "
                            "organización. No se realizó una eliminación "
                            "insegura.",
                            e
                        )

        except Exception as e:
            mostrar_error(
                "No se pudieron cargar las organizaciones.",
                e
            )

    # ========================================================
    # SUPERMERCADOS
    # ========================================================

    elif current_page == "Supermercados":

        st.subheader("🏬 Gestión de supermercados")

        st.write(
            "Administra las sucursales asociadas a las organizaciones."
        )

        st.divider()

        try:

            organizaciones = obtener_datos(
                "organizations",
                "id, name, slug, subscription_plan, is_active"
            )

            organizaciones_activas = [
                o for o in organizaciones
                if o.get("is_active")
            ]

            if not organizaciones_activas:
                st.warning(
                    "No existen organizaciones activas. "
                    "Registra o activa una organización primero."
                )

            else:

                opciones_org = {
                    o["id"]: o["name"]
                    for o in organizaciones_activas
                }

                st.markdown("### Registrar nueva sucursal")

                with st.form("form_crear_sucursal"):

                    nombre = st.text_input(
                        "Nombre de la sucursal",
                        placeholder="Ej. Sucursal Santiago"
                    )

                    correo = st.text_input(
                        "Correo de contacto",
                        placeholder="sucursal@empresa.com"
                    )

                    org_id = st.selectbox(
                        "Organización",
                        list(opciones_org.keys()),
                        format_func=lambda x: opciones_org[x]
                    )

                    crear = st.form_submit_button(
                        "Registrar sucursal",
                        use_container_width=True
                    )

                    if crear:

                        nombre = nombre.strip()
                        correo = correo.strip().lower()

                        if not nombre:
                            st.error(
                                "Ingresa el nombre de la sucursal."
                            )

                        elif correo and not correo_valido(correo):
                            st.error("El correo no es válido.")

                        else:

                            try:
                                org = next(
                                    o for o in organizaciones_activas
                                    if o["id"] == org_id
                                )

                                slug_sucursal = generar_slug(nombre)

                                slug = (
                                    f'{org["slug"]}-{slug_sucursal}'
                                )

                                supabase.table(
                                    "Supermarkets"
                                ).insert({
                                    "name": nombre,
                                    "slug": slug,
                                    "contact_email": correo or None,
                                    "organization_id": org_id,
                                    "subscription_plan": (
                                        org.get("subscription_plan")
                                        or "free"
                                    ),
                                    "is_active": True
                                }).execute()

                                st.success(
                                    "Sucursal registrada correctamente."
                                )
                                st.rerun()

                            except Exception as e:
                                mostrar_error(
                                    "No se pudo registrar la sucursal. "
                                    "Comprueba los datos y el slug.",
                                    e
                                )

            st.divider()
            st.markdown("### Sucursales registradas")

            supermercados = obtener_datos(
                "Supermarkets",
                "id, name, slug, contact_email, "
                "is_active, subscription_plan, organization_id"
            )

            mapa_org = {
                o["id"]: o["name"]
                for o in organizaciones
            }

            busqueda = st.text_input(
                "🔎 Buscar sucursal",
                key="buscar_sucursal",
                placeholder="Nombre, correo o slug..."
            ).strip().lower()

            filtrados = [
                s for s in supermercados
                if busqueda in str(s.get("name") or "").lower()
                or busqueda in str(s.get("slug") or "").lower()
                or busqueda in str(
                    s.get("contact_email") or ""
                ).lower()
                or busqueda in str(
                    mapa_org.get(s.get("organization_id"), "")
                ).lower()
            ]

            st.caption(
                f"Mostrando {len(filtrados)} "
                f"de {len(supermercados)} sucursales."
            )

            st.dataframe(
                [
                    {
                        "ID": s["id"],
                        "Sucursal": s.get("name"),
                        "Organización": mapa_org.get(
                            s.get("organization_id"), "—"
                        ),
                        "Slug": s.get("slug"),
                        "Correo": s.get("contact_email") or "—",
                        "Plan": s.get("subscription_plan"),
                        "Estado": (
                            "Activa" if s.get("is_active")
                            else "Inactiva"
                        )
                    }
                    for s in filtrados
                ],
                use_container_width=True,
                hide_index=True
            )

            if supermercados:

                st.divider()
                st.markdown("### Editar sucursal")

                opciones_sucursales = {
                    s["id"]: (
                        f'{s.get("name")} (ID: {s["id"]})'
                    )
                    for s in supermercados
                }

                sucursal_id = st.selectbox(
                    "Seleccionar sucursal",
                    list(opciones_sucursales.keys()),
                    format_func=lambda x: opciones_sucursales[x],
                    key="sucursal_editar"
                )

                sucursal = next(
                    s for s in supermercados
                    if s["id"] == sucursal_id
                )

                st.info(
                    "La organización de una sucursal no se puede cambiar "
                    "desde este formulario. Esto protege la integridad "
                    "de los datos históricos y la separación entre clientes."
                )

                with st.form("form_editar_sucursal"):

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

                        if not nuevo_nombre:
                            st.error("El nombre es obligatorio.")

                        elif (
                            nuevo_correo
                            and not correo_valido(nuevo_correo)
                        ):
                            st.error("El correo no es válido.")

                        else:
                            try:
                                org = next(
                                    (
                                        o for o in organizaciones
                                        if o["id"] == sucursal.get(
                                            "organization_id"
                                        )
                                    ),
                                    None
                                )

                                if not org:
                                    st.error(
                                        "No se encontró la organización "
                                        "de esta sucursal."
                                    )

                                else:
                                    nuevo_slug = (
                                        f'{org["slug"]}-'
                                        f'{generar_slug(nuevo_nombre)}'
                                    )

                                    supabase.table(
                                        "Supermarkets"
                                    ).update({
                                        "name": nuevo_nombre,
                                        "slug": nuevo_slug,
                                        "contact_email": (
                                            nuevo_correo or None
                                        )
                                    }).eq(
                                        "id", sucursal_id
                                    ).execute()

                                    st.success("Sucursal actualizada.")
                                    st.rerun()

                            except Exception as e:
                                mostrar_error(
                                    "No se pudo actualizar la sucursal.",
                                    e
                                )

                # ACTIVAR / DESACTIVAR

                st.markdown("### Estado de sucursal")

                estado = bool(sucursal.get("is_active"))

                if st.button(
                    (
                        "Desactivar sucursal"
                        if estado else "Activar sucursal"
                    ),
                    key=f"estado_sucursal_{sucursal_id}"
                ):

                    try:
                        supabase.table(
                            "Supermarkets"
                        ).update({
                            "is_active": not estado
                        }).eq("id", sucursal_id).execute()

                        st.success("Estado actualizado.")
                        st.rerun()

                    except Exception as e:
                        mostrar_error(
                            "No se pudo cambiar el estado.",
                            e
                        )

                # ELIMINAR SUCURSAL

                st.markdown("### Eliminar sucursal")

                st.warning(
                    "Solo se podrán eliminar sucursales sin usuarios, "
                    "ventas, inventario, productos ni registros asociados."
                )

                confirmar = st.checkbox(
                    "Confirmo que deseo eliminar esta sucursal.",
                    key=f"confirmar_sucursal_{sucursal_id}"
                )

                if st.button(
                    "Eliminar sucursal",
                    key=f"eliminar_sucursal_{sucursal_id}",
                    disabled=not confirmar
                ):

                    dependencias = [
                        ("profiles", "supermarket_id"),
                        ("user_supermarket_access", "supermarket_id"),
                        ("products", "supermarket_id"),
                        ("sales", "supermarket_id"),
                        ("sale_items", "supermarket_id"),
                        ("daily_sales", "supermarket_id"),
                        ("inventory", "supermarket_id"),
                        ("csv_imports", "supermarket_id"),
                        ("price_history", "supermarket_id"),
                        ("audit_logs", "supermarket_id")
                    ]

                    try:
                        encontrada = None

                        for tabla, columna in dependencias:
                            if verificar_dependencias(
                                tabla, columna, sucursal_id
                            ):
                                encontrada = tabla
                                break

                        if encontrada:
                            st.error(
                                "No se puede eliminar. Hay registros "
                                f"asociados en la tabla {encontrada}."
                            )

                        else:
                            supabase.table(
                                "Supermarkets"
                            ).delete().eq(
                                "id", sucursal_id
                            ).execute()

                            st.success("Sucursal eliminada.")
                            st.rerun()

                    except Exception as e:
                        mostrar_error(
                            "No se pudo comprobar que la sucursal "
                            "esté libre de dependencias. No se eliminó.",
                            e
                        )

        except Exception as e:
            mostrar_error(
                "No se pudieron cargar los supermercados.",
                e
            )

    # ========================================================
    # USUARIOS
    # ========================================================

    elif current_page == "Usuarios":

        st.subheader("👥 Gestión global de usuarios")

        st.write(
            "Administra las cuentas y los perfiles "
            "de los usuarios registrados en PRI."
        )

        st.divider()

        st.markdown("### Registrar Owner de una organización")

        st.info(
            "El Super Admin registra el Owner inicial. "
            "Después, el Owner podrá administrar los empleados "
            "de su propia organización."
        )

        st.warning(
            "La creación de Owners está protegida temporalmente. "
            "Antes de habilitarla debemos validar el flujo de Auth, "
            "organization_members, role_id y user_supermarket_access. "
            "No se crearán cuentas incompletas."
        )

        st.divider()
        st.markdown("### Usuarios registrados")

        try:

            usuarios = obtener_datos(
                "profiles",
                "id, full_name, role, is_active, "
                "supermarket_id, created_at"
            )

            usuarios.sort(
                key=lambda x: x.get("created_at") or "",
                reverse=True
            )

            if usuarios:

                busqueda = st.text_input(
                    "🔎 Buscar usuario",
                    placeholder="Nombre, rol o UUID...",
                    key="buscar_usuario_global"
                ).strip().lower()

                filtrados = [
                    u for u in usuarios
                    if busqueda in str(
                        u.get("full_name") or ""
                    ).lower()
                    or busqueda in str(
                        u.get("role") or ""
                    ).lower()
                    or busqueda in str(
                        u.get("id") or ""
                    ).lower()
                ]

                st.caption(
                    f"Mostrando {len(filtrados)} "
                    f"de {len(usuarios)} usuarios."
                )

                st.dataframe(
                    [
                        {
                            "Nombre": u.get("full_name") or "—",
                            "Rol": u.get("role") or "—",
                            "Sucursal principal": (
                                u.get("supermarket_id") or "—"
                            ),
                            "Estado": (
                                "Activo" if u.get("is_active")
                                else "Inactivo"
                            ),
                            "UUID": u.get("id")
                        }
                        for u in filtrados
                    ],
                    use_container_width=True,
                    hide_index=True
                )

                st.divider()
                st.markdown("### Detalle de usuario")

                opciones = {
                    u["id"]: (
                        f'{u.get("full_name") or "Sin nombre"} '
                        f'({u.get("role") or "Sin rol"})'
                    )
                    for u in usuarios
                }

                usuario_id = st.selectbox(
                    "Seleccionar usuario",
                    list(opciones.keys()),
                    format_func=lambda x: opciones[x],
                    key="admin_usuario_seleccionado"
                )

                usuario = next(
                    u for u in usuarios
                    if u["id"] == usuario_id
                )

                col1, col2, col3 = st.columns(3)

                with col1:
                    st.metric(
                        "Nombre",
                        usuario.get("full_name") or "—"
                    )

                with col2:
                    st.metric(
                        "Rol",
                        usuario.get("role") or "—"
                    )

                with col3:
                    st.metric(
                        "Estado",
                        (
                            "Activo" if usuario.get("is_active")
                            else "Inactivo"
                        )
                    )

                st.caption(f'UUID: {usuario["id"]}')

            else:
                st.info("No hay usuarios registrados.")

        except Exception as e:
            mostrar_error(
                "No se pudieron cargar los usuarios.",
                e
            )

    # ========================================================
    # SUSCRIPCIONES
    # ========================================================

    elif current_page == "Suscripciones":

        st.subheader("💳 Planes y suscripciones")

        st.info(
            "Aquí construiremos la administración comercial "
            "de los planes de PRI."
        )

        st.write("Planes previstos:")

        st.markdown("""
        - **Free:** acceso inicial.
        - **Basic:** herramientas esenciales.
        - **Professional:** analítica avanzada.
        - **Enterprise:** solución empresarial.
        """)

        st.caption(
            "Los planes son una propuesta de estructura comercial. "
            "No se han implementado cobros ni renovaciones automáticas."
        )

    # ========================================================
    # CONFIGURACIÓN
    # ========================================================

    elif current_page == "Configuración":

        st.subheader("⚙️ Configuración de PRI")

        st.info(
            "Aquí construiremos los ajustes globales "
            "y controles de la plataforma."
        )

    # ========================================================
    # PIE DE PÁGINA
    # ========================================================

    st.divider()

    st.caption(
        "PRI · Panama Retail Intelligence · Panel de administración"
    )
