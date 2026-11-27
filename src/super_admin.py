
import re
import unicodedata

import streamlit as st

from src.supabase_client import get_supabase_client


# ============================================================
# UTILIDADES
# ============================================================

def generar_slug(texto):
    texto = unicodedata.normalize("NFKD", str(texto))
    texto = texto.encode("ascii", "ignore").decode("ascii")
    texto = texto.lower().strip()
    texto = re.sub(r"[^a-z0-9]+", "-", texto)
    return texto.strip("-")


def correo_valido(correo):
    if not correo:
        return True

    patron = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
    return bool(re.match(patron, correo.strip()))


def mostrar_error(error, contexto=""):
    st.error(f"{contexto}: {error}" if contexto else str(error))


def obtener_datos(tabla, columnas="*", limite=1000):
    try:
        respuesta = (
            get_supabase_client()
            .table(tabla)
            .select(columnas)
            .limit(limite)
            .execute()
        )
        return respuesta.data or []
    except Exception as error:
        mostrar_error(error, f"No se pudo consultar {tabla}")
        return []


def registro_existe(tabla, columna, valor):
    respuesta = (
        get_supabase_client()
        .table(tabla)
        .select("*")
        .eq(columna, valor)
        .limit(1)
        .execute()
    )
    return bool(respuesta.data)


def verificar_dependencias(tabla, columna, valor):
    """
    Devuelve True si encuentra registros relacionados.
    Si la consulta falla, bloquea la eliminación por seguridad.
    """
    try:
        respuesta = (
            get_supabase_client()
            .table(tabla)
            .select("*")
            .eq(columna, valor)
            .limit(1)
            .execute()
        )
        return bool(respuesta.data), None
    except Exception as error:
        return True, str(error)


def puede_eliminar_sucursal(supermarket_id):
    tablas_relacionadas = [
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
    ]

    for tabla, columna in tablas_relacionadas:
        existe, error = verificar_dependencias(
            tabla, columna, supermarket_id
        )

        if error:
            return False, (
                f"No se pudo verificar la tabla {tabla}. "
                f"Por seguridad, no se permite eliminar la sucursal. "
                f"Detalle: {error}"
            )

        if existe:
            return False, (
                f"La sucursal tiene registros relacionados en "
                f"la tabla {tabla}. No se puede eliminar."
            )

    return True, None


def puede_eliminar_organizacion(organization_id):
    tablas_relacionadas = [
        ("Supermarkets", "organization_id"),
        ("organization_members", "organization_id"),
    ]

    for tabla, columna in tablas_relacionadas:
        existe, error = verificar_dependencias(
            tabla, columna, organization_id
        )

        if error:
            return False, (
                f"No se pudo verificar {tabla}. "
                f"Por seguridad, no se permite eliminar la organización. "
                f"Detalle: {error}"
            )

        if existe:
            return False, (
                f"La organización tiene registros relacionados en "
                f"{tabla}. No se puede eliminar."
            )

    return True, None


def titulo_seccion(titulo, descripcion):
    st.markdown(
        f"""
        <div class="pri-heading">{titulo}</div>
        <div class="pri-description">{descripcion}</div>
        """,
        unsafe_allow_html=True,
    )


def tarjeta_kpi(titulo, valor, detalle=""):
    detalle_html = (
        f'<div class="pri-card-detail">{detalle}</div>'
        if detalle else ""
    )

    st.markdown(
        f"""
        <div class="pri-card">
            <div class="pri-card-title">{titulo}</div>
            <div class="pri-card-value">{valor}</div>
            {detalle_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def guardar_cambio(mensaje):
    st.success(mensaje)
    st.rerun()


# ============================================================
# DISEÑO ORIGINAL PRI
# ============================================================

def aplicar_estilos():
    st.markdown(
        """
        <style>
        .stApp,
        [data-testid="stAppViewContainer"] {
            background: #101B2B;
            color: #FFFFFF;
        }

        [data-testid="stHeader"] {
            background: #101B2B;
            border-bottom: 1px solid #1E3047;
        }

        [data-testid="stToolbar"] {
            background: transparent;
        }

        [data-testid="stMainBlockContainer"] {
            max-width: 1500px;
            padding-top: 4.5rem;
            padding-bottom: 2rem;
            padding-left: 2.5rem;
            padding-right: 2.5rem;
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
            border-radius: 10px;
        }

        ::-webkit-scrollbar-thumb:hover {
            background: #55C5B4;
        }

        [data-testid="stSidebar"] {
            background: linear-gradient(
                180deg,
                #0B1523 0%,
                #0E1A2B 100%
            );
            border-right: 1px solid #1E3047;
        }

        [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
            color: #6F869C;
            font-size: 11px;
            font-weight: 600;
            letter-spacing: 1.2px;
        }

        [data-testid="stSidebar"] .stButton {
            margin-bottom: -7px;
        }

        [data-testid="stSidebar"] .stButton button {
            min-height: 40px;
            padding: 5px 14px;
            font-size: 13px;
            color: #DCE6F0;
            background: transparent;
            border: 1px solid #1E3047;
            border-radius: 8px;
            text-align: left;
            transition: all 0.2s ease;
        }

        [data-testid="stSidebar"] .stButton button:hover {
            background: #16293D;
            border-color: #55C5B4;
            transform: translateX(3px);
        }

        /* APARTADO ACTIVO DEL MENÚ */

        [data-testid="stSidebar"] button[data-testid="stBaseButton-primary"] {
            background: #17364A !important;
            border: 1px solid #55C5B4 !important;
            color: #55C5B4 !important;
            font-weight: 700 !important;
            box-shadow: 0 2px 10px rgba(85, 197, 180, 0.10);
        }

        [data-testid="stSidebar"] button[data-testid="stBaseButton-primary"]:hover {
            background: #1D4054 !important;
            border-color: #55C5B4 !important;
        }

        .pri-brand {
            color: #55C5B4;
            font-size: 28px;
            font-weight: 800;
            letter-spacing: 3px;
            line-height: 1.2;
        }

        .pri-subtitle {
            color: #8FA4B9;
            font-size: 10px;
            letter-spacing: 1.6px;
            margin-top: 2px;
        }

        .pri-heading {
            color: #FFFFFF;
            font-size: 30px;
            font-weight: 750;
            line-height: 1.25;
            margin-bottom: 4px;
            letter-spacing: -0.3px;
        }

        .pri-description {
            color: #91A4B8;
            font-size: 13px;
            margin-bottom: 14px;
        }

        h2, h3 {
            color: #FFFFFF !important;
            font-size: 21px !important;
            font-weight: 700 !important;
            margin-top: 0.5rem !important;
            margin-bottom: 0.8rem !important;
            letter-spacing: -0.2px;
        }

        .pri-card {
            position: relative;
            overflow: hidden;
            background: linear-gradient(
                135deg,
                #1C2E44 0%,
                #162538 100%
            );
            border: 1px solid #2B4058;
            border-radius: 14px;
            padding: 18px 20px;
            min-height: 108px;
            box-shadow: 0 5px 18px rgba(0, 0, 0, 0.15);
            transition: all 0.2s ease;
        }

        .pri-card:hover {
            transform: translateY(-3px);
            border-color: #55C5B4;
        }

        .pri-card::before {
            content: "";
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 3px;
            background: linear-gradient(
                90deg,
                #55C5B4,
                #3A8FB7
            );
        }

        .pri-card-title {
            color: #91A6BB;
            font-size: 11px;
            font-weight: 600;
            letter-spacing: 1px;
            text-transform: uppercase;
        }

        .pri-card-value {
            color: #FFFFFF;
            font-size: 30px;
            font-weight: 800;
            margin-top: 8px;
            line-height: 1.2;
        }

        .pri-card-detail {
            color: #8198AD;
            font-size: 11px;
            margin-top: 5px;
        }

        .stButton button,
        .stFormSubmitButton button {
            color: #FFFFFF;
            background: #1A2A3D;
            border: 1px solid #30445B;
            border-radius: 8px;
            min-height: 40px;
            padding: 5px 12px;
            font-size: 13px;
            font-weight: 500;
            transition: all 0.2s ease;
        }

        .stButton button:hover,
        .stFormSubmitButton button:hover {
            color: #FFFFFF;
            background: #245064;
            border-color: #55C5B4;
            box-shadow: 0 3px 12px rgba(85, 197, 180, 0.12);
        }

        .stButton button:active,
        .stFormSubmitButton button:active {
            transform: scale(0.98);
        }

        [data-testid="stAlert"] {
            border-radius: 9px;
            border: 1px solid #30445B;
        }

        [data-testid="stDataFrame"] {
            border: 1px solid #2B4058;
            border-radius: 10px;
            overflow: hidden;
        }

        hr {
            border-color: #263A50;
            margin-top: 1.2rem;
            margin-bottom: 1.2rem;
        }

        .stCaption {
            color: #7F93A8;
        }

        label, .stMarkdown p {
            color: #D5DFE9;
        }

        input, textarea {
            color: #FFFFFF !important;
        }

        [data-baseweb="select"] > div {
            background: #162538;
            border-color: #30445B;
        }

        [data-testid="stTextInput"] input,
        [data-testid="stTextArea"] textarea {
            background: #162538;
            border-color: #30445B;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# ============================================================
# INICIO
# ============================================================

def mostrar_inicio():
    titulo_seccion(
        "Panel de control",
        "Resumen general de Panama Retail Intelligence.",
    )

    organizaciones = obtener_datos("organizations")
    supermercados = obtener_datos("Supermarkets")
    usuarios = obtener_datos("profiles")

    org_activas = sum(
        1 for org in organizaciones if org.get("is_active")
    )
    sucursales_activas = sum(
        1 for suc in supermercados if suc.get("is_active")
    )
    usuarios_activos = sum(
        1 for usuario in usuarios if usuario.get("is_active")
    )

    columnas = st.columns(4)

    with columnas[0]:
        tarjeta_kpi("ORGANIZACIONES", len(organizaciones))

    with columnas[1]:
        tarjeta_kpi("ORGANIZACIONES ACTIVAS", org_activas)

    with columnas[2]:
        tarjeta_kpi("SUCURSALES", len(supermercados))

    with columnas[3]:
        tarjeta_kpi("USUARIOS ACTIVOS", usuarios_activos)

    st.divider()

    st.subheader("Actividad de la plataforma")

    columnas = st.columns(2)

    with columnas[0]:
        tarjeta_kpi(
            "SUCURSALES ACTIVAS",
            sucursales_activas,
            "Sucursales habilitadas en PRI",
        )

    with columnas[1]:
        tarjeta_kpi(
            "USUARIOS REGISTRADOS",
            len(usuarios),
            "Perfiles existentes en la plataforma",
        )


# ============================================================
# ORGANIZACIONES
# ============================================================

def mostrar_organizaciones():
    titulo_seccion(
        "Gestión de organizaciones",
        "Registra, consulta y administra las empresas clientes de PRI.",
    )

    supabase = get_supabase_client()

    with st.expander("＋ Registrar organización", expanded=False):
        with st.form("form_crear_organizacion"):
            nombre = st.text_input("Nombre de la organización")
            correo = st.text_input("Correo de contacto")
            plan = st.selectbox(
                "Plan de suscripción",
                ["free", "basic", "pro", "enterprise"],
            )
            activa = st.checkbox("Organización activa", value=True)

            enviar = st.form_submit_button(
                "Registrar organización",
                use_container_width=True,
            )

            if enviar:
                nombre = nombre.strip()
                correo = correo.strip().lower()

                if not nombre:
                    st.error("El nombre es obligatorio.")
                elif not correo_valido(correo):
                    st.error("El correo electrónico no es válido.")
                else:
                    slug = generar_slug(nombre)

                    try:
                        if registro_existe("organizations", "slug", slug):
                            st.error(
                                "Ya existe una organización con ese nombre "
                                "o identificador."
                            )
                        else:
                            supabase.table("organizations").insert({
                                "name": nombre,
                                "slug": slug,
                                "contact_email": correo or None,
                                "subscription_plan": plan,
                                "is_active": activa,
                            }).execute()

                            guardar_cambio(
                                "Organización registrada correctamente."
                            )

                    except Exception as error:
                        mostrar_error(error, "No se pudo crear la organización")

    st.divider()

    st.subheader("Organizaciones registradas")

    organizaciones = obtener_datos("organizations")

    busqueda = st.text_input(
        "Buscar organización",
        placeholder="Nombre, correo o slug...",
        key="buscar_organizacion",
    )

    filtradas = organizaciones

    if busqueda.strip():
        termino = busqueda.strip().lower()
        filtradas = [
            org for org in organizaciones
            if termino in str(org.get("name", "")).lower()
            or termino in str(org.get("contact_email", "")).lower()
            or termino in str(org.get("slug", "")).lower()
        ]

    if filtradas:
        tabla = [
            {
                "ID": org.get("id"),
                "Organización": org.get("name"),
                "Slug": org.get("slug"),
                "Correo": org.get("contact_email"),
                "Plan": org.get("subscription_plan"),
                "Estado": (
                    "Activa" if org.get("is_active") else "Inactiva"
                ),
            }
            for org in filtradas
        ]

        st.dataframe(
            tabla,
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No se encontraron organizaciones.")

    st.divider()
    st.subheader("Administrar organización")

    if not organizaciones:
        st.info("No hay organizaciones para administrar.")
        return

    opciones = {
        f"{org.get('name')} (ID: {org.get('id')})": org
        for org in organizaciones
    }

    seleccion = st.selectbox(
        "Selecciona una organización",
        list(opciones.keys()),
        key="organizacion_seleccionada",
    )

    org = opciones[seleccion]
    org_id = org.get("id")

    pestañas = st.tabs([
        "Editar",
        "Estado",
        "Eliminar",
    ])

    with pestañas[0]:
        with st.form("form_editar_organizacion"):
            nuevo_nombre = st.text_input(
                "Nombre",
                value=org.get("name") or "",
            )
            nuevo_correo = st.text_input(
                "Correo",
                value=org.get("contact_email") or "",
            )
            nuevo_slug = st.text_input(
                "Slug",
                value=org.get("slug") or "",
            )
            nuevo_plan = st.selectbox(
                "Plan",
                ["free", "basic", "pro", "enterprise"],
                index=(
                    ["free", "basic", "pro", "enterprise"].index(
                        org.get("subscription_plan")
                    )
                    if org.get("subscription_plan")
                    in ["free", "basic", "pro", "enterprise"]
                    else 0
                ),
            )

            guardar = st.form_submit_button(
                "Guardar cambios",
                use_container_width=True,
            )

            if guardar:
                nuevo_nombre = nuevo_nombre.strip()
                nuevo_correo = nuevo_correo.strip().lower()
                nuevo_slug = generar_slug(nuevo_slug)

                if not nuevo_nombre or not nuevo_slug:
                    st.error("El nombre y el slug son obligatorios.")
                elif not correo_valido(nuevo_correo):
                    st.error("El correo electrónico no es válido.")
                else:
                    try:
                        duplicado = (
                            supabase.table("organizations")
                            .select("*")
                            .eq("slug", nuevo_slug)
                            .neq("id", org_id)
                            .limit(1)
                            .execute()
                        )

                        if duplicado.data:
                            st.error("Ese slug ya está siendo utilizado.")
                        else:
                            supabase.table("organizations").update({
                                "name": nuevo_nombre,
                                "slug": nuevo_slug,
                                "contact_email": nuevo_correo or None,
                                "subscription_plan": nuevo_plan,
                            }).eq("id", org_id).execute()

                            guardar_cambio(
                                "Organización actualizada correctamente."
                            )

                    except Exception as error:
                        mostrar_error(error, "No se pudo actualizar")

    with pestañas[1]:
        estado_actual = bool(org.get("is_active"))

        st.write(
            f"Estado actual: **{'Activa' if estado_actual else 'Inactiva'}**"
        )

        if estado_actual:
            if st.button(
                "Desactivar organización",
                key="desactivar_organizacion",
            ):
                try:
                    supabase.table("organizations").update({
                        "is_active": False
                    }).eq("id", org_id).execute()

                    guardar_cambio("Organización desactivada.")
                except Exception as error:
                    mostrar_error(error)
        else:
            if st.button(
                "Activar organización",
                key="activar_organizacion",
            ):
                try:
                    supabase.table("organizations").update({
                        "is_active": True
                    }).eq("id", org_id).execute()

                    guardar_cambio("Organización activada.")
                except Exception as error:
                    mostrar_error(error)

    with pestañas[2]:
        st.warning(
            "La eliminación es permanente. No se puede eliminar una "
            "organización que tenga sucursales o miembros asociados."
        )

        confirmar = st.checkbox(
            "Confirmo que deseo eliminar esta organización.",
            key="confirmar_eliminar_organizacion",
        )

        if st.button(
            "Eliminar organización",
            disabled=not confirmar,
            key="eliminar_organizacion",
        ):
            permitido, motivo = puede_eliminar_organizacion(org_id)

            if not permitido:
                st.error(motivo)
            else:
                try:
                    supabase.table("organizations").delete().eq(
                        "id", org_id
                    ).execute()

                    guardar_cambio("Organización eliminada.")
                except Exception as error:
                    mostrar_error(
                        error,
                        "No se pudo eliminar la organización",
                    )


# ============================================================
# SUCURSALES / SUPERMERCADOS
# ============================================================

def mostrar_supermercados():
    titulo_seccion(
        "Gestión de sucursales",
        "Administra las sucursales vinculadas a cada organización.",
    )

    supabase = get_supabase_client()

    organizaciones = obtener_datos("organizations")
    supermercados = obtener_datos("Supermarkets")

    organizaciones_activas = [
        org for org in organizaciones if org.get("is_active")
    ]

    with st.expander("＋ Registrar sucursal", expanded=False):
        if not organizaciones_activas:
            st.warning(
                "Primero debes registrar y activar una organización."
            )
        else:
            opciones_org = {
                f"{org.get('name')} (ID: {org.get('id')})": org
                for org in organizaciones_activas
            }

            with st.form("form_crear_sucursal"):
                organizacion_label = st.selectbox(
                    "Organización",
                    list(opciones_org.keys()),
                )
                nombre = st.text_input("Nombre de la sucursal")
                correo = st.text_input("Correo de contacto")
                activa = st.checkbox("Sucursal activa", value=True)

                enviar = st.form_submit_button(
                    "Registrar sucursal",
                    use_container_width=True,
                )

                if enviar:
                    nombre = nombre.strip()
                    correo = correo.strip().lower()
                    org = opciones_org[organizacion_label]

                    if not nombre:
                        st.error("El nombre de la sucursal es obligatorio.")
                    elif not correo_valido(correo):
                        st.error("El correo electrónico no es válido.")
                    else:
                        org_slug = generar_slug(
                            org.get("slug") or org.get("name")
                        )
                        branch_slug = generar_slug(nombre)
                        slug = f"{org_slug}-{branch_slug}"

                        try:
                            if registro_existe("Supermarkets", "slug", slug):
                                st.error(
                                    "Ya existe una sucursal con ese slug."
                                )
                            else:
                                supabase.table("Supermarkets").insert({
                                    "name": nombre,
                                    "slug": slug,
                                    "contact_email": correo or None,
                                    "is_active": activa,
                                    "subscription_plan": (
                                        org.get("subscription_plan") or "free"
                                    ),
                                    "organization_id": org.get("id"),
                                }).execute()

                                guardar_cambio(
                                    "Sucursal registrada correctamente."
                                )

                        except Exception as error:
                            mostrar_error(error, "No se pudo crear la sucursal")

    st.divider()
    st.subheader("Sucursales registradas")

    busqueda = st.text_input(
        "Buscar sucursal",
        placeholder="Nombre, correo, slug u organización...",
        key="buscar_sucursal",
    )

    org_por_id = {
        org.get("id"): org.get("name")
        for org in organizaciones
    }

    filtradas = supermercados

    if busqueda.strip():
        termino = busqueda.strip().lower()

        filtradas = [
            suc for suc in supermercados
            if termino in str(suc.get("name", "")).lower()
            or termino in str(suc.get("contact_email", "")).lower()
            or termino in str(suc.get("slug", "")).lower()
            or termino in str(
                org_por_id.get(suc.get("organization_id"), "")
            ).lower()
        ]

    if filtradas:
        tabla = [
            {
                "ID": suc.get("id"),
                "Sucursal": suc.get("name"),
                "Organización": org_por_id.get(
                    suc.get("organization_id"), "Sin organización"
                ),
                "Slug": suc.get("slug"),
                "Correo": suc.get("contact_email"),
                "Plan": suc.get("subscription_plan"),
                "Estado": (
                    "Activa" if suc.get("is_active") else "Inactiva"
                ),
            }
            for suc in filtradas
        ]

        st.dataframe(
            tabla,
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No se encontraron sucursales.")

    st.divider()
    st.subheader("Administrar sucursal")

    if not supermercados:
        st.info("No hay sucursales registradas.")
        return

    opciones_suc = {
        f"{suc.get('name')} (ID: {suc.get('id')})": suc
        for suc in supermercados
    }

    seleccion = st.selectbox(
        "Selecciona una sucursal",
        list(opciones_suc.keys()),
        key="sucursal_seleccionada",
    )

    suc = opciones_suc[seleccion]
    suc_id = suc.get("id")

    pestañas = st.tabs([
        "Editar",
        "Estado",
        "Eliminar",
    ])

    with pestañas[0]:
        with st.form("form_editar_sucursal"):
            nuevo_nombre = st.text_input(
                "Nombre",
                value=suc.get("name") or "",
            )
            nuevo_correo = st.text_input(
                "Correo",
                value=suc.get("contact_email") or "",
            )

            org_actual = org_por_id.get(
                suc.get("organization_id"),
                "Organización no encontrada",
            )

            st.text_input(
                "Organización vinculada",
                value=org_actual,
                disabled=True,
            )

            guardar = st.form_submit_button(
                "Guardar cambios",
                use_container_width=True,
            )

            if guardar:
                nuevo_nombre = nuevo_nombre.strip()
                nuevo_correo = nuevo_correo.strip().lower()

                if not nuevo_nombre:
                    st.error("El nombre es obligatorio.")
                elif not correo_valido(nuevo_correo):
                    st.error("El correo electrónico no es válido.")
                else:
                    try:
                        org = next(
                            (
                                item for item in organizaciones
                                if item.get("id") == suc.get("organization_id")
                            ),
                            None,
                        )

                        if not org:
                            st.error(
                                "No se encontró la organización vinculada."
                            )
                        else:
                            org_slug = generar_slug(
                                org.get("slug") or org.get("name")
                            )
                            branch_slug = generar_slug(nuevo_nombre)
                            nuevo_slug = f"{org_slug}-{branch_slug}"

                            duplicado = (
                                supabase.table("Supermarkets")
                                .select("*")
                                .eq("slug", nuevo_slug)
                                .neq("id", suc_id)
                                .limit(1)
                                .execute()
                            )

                            if duplicado.data:
                                st.error(
                                    "Ya existe otra sucursal con ese slug."
                                )
                            else:
                                supabase.table("Supermarkets").update({
                                    "name": nuevo_nombre,
                                    "slug": nuevo_slug,
                                    "contact_email": nuevo_correo or None,
                                    "subscription_plan": (
                                        org.get("subscription_plan") or "free"
                                    ),
                                }).eq("id", suc_id).execute()

                                guardar_cambio(
                                    "Sucursal actualizada correctamente."
                                )

                    except Exception as error:
                        mostrar_error(error, "No se pudo actualizar la sucursal")

    with pestañas[1]:
        estado_actual = bool(suc.get("is_active"))

        st.write(
            f"Estado actual: **{'Activa' if estado_actual else 'Inactiva'}**"
        )

        if estado_actual:
            if st.button(
                "Desactivar sucursal",
                key="desactivar_sucursal",
            ):
                try:
                    supabase.table("Supermarkets").update({
                        "is_active": False
                    }).eq("id", suc_id).execute()

                    guardar_cambio("Sucursal desactivada.")
                except Exception as error:
                    mostrar_error(error)
        else:
            if st.button(
                "Activar sucursal",
                key="activar_sucursal",
            ):
                try:
                    supabase.table("Supermarkets").update({
                        "is_active": True
                    }).eq("id", suc_id).execute()

                    guardar_cambio("Sucursal activada.")
                except Exception as error:
                    mostrar_error(error)

    with pestañas[2]:
        st.warning(
            "La eliminación es permanente. Solo se permite si no existen "
            "usuarios, ventas, productos, inventario ni otros registros "
            "relacionados con esta sucursal."
        )

        confirmar = st.checkbox(
            "Confirmo que deseo eliminar esta sucursal.",
            key="confirmar_eliminar_sucursal",
        )

        if st.button(
            "Eliminar sucursal",
            disabled=not confirmar,
            key="eliminar_sucursal",
        ):
            permitido, motivo = puede_eliminar_sucursal(suc_id)

            if not permitido:
                st.error(motivo)
            else:
                try:
                    supabase.table("Supermarkets").delete().eq(
                        "id", suc_id
                    ).execute()

                    guardar_cambio("Sucursal eliminada correctamente.")
                except Exception as error:
                    mostrar_error(error, "No se pudo eliminar la sucursal")


# ============================================================
# USUARIOS
# ============================================================

def mostrar_usuarios():
    titulo_seccion(
        "Gestión global de usuarios",
        "Consulta los perfiles registrados en Panama Retail Intelligence.",
    )

    usuarios = obtener_datos("profiles")

    busqueda = st.text_input(
        "Buscar usuario",
        placeholder="Nombre, rol o identificador...",
        key="buscar_usuario",
    )

    filtrados = usuarios

    if busqueda.strip():
        termino = busqueda.strip().lower()

        filtrados = [
            usuario for usuario in usuarios
            if termino in str(usuario.get("full_name", "")).lower()
            or termino in str(usuario.get("role", "")).lower()
            or termino in str(usuario.get("id", "")).lower()
        ]

    if filtrados:
        tabla = [
            {
                "ID": usuario.get("id"),
                "Nombre": usuario.get("full_name"),
                "Rol": usuario.get("role"),
                "Sucursal principal": usuario.get("supermarket_id"),
                "Estado": (
                    "Activo" if usuario.get("is_active") else "Inactivo"
                ),
            }
            for usuario in filtrados
        ]

        st.dataframe(
            tabla,
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No se encontraron usuarios.")

    st.divider()
    st.subheader("Detalle de usuario")

    if usuarios:
        opciones = {
            f"{usuario.get('full_name') or 'Sin nombre'} "
            f"({str(usuario.get('id'))[:8]}...)": usuario
            for usuario in usuarios
        }

        seleccion = st.selectbox(
            "Selecciona un usuario",
            list(opciones.keys()),
            key="usuario_seleccionado",
        )

        usuario = opciones[seleccion]

        st.write("**Nombre:**", usuario.get("full_name") or "Sin nombre")
        st.write("**ID:**", usuario.get("id"))
        st.write("**Rol:**", usuario.get("role"))
        st.write(
            "**Sucursal principal:**",
            usuario.get("supermarket_id") or "Sin sucursal asignada",
        )
        st.write(
            "**Estado:**",
            "Activo" if usuario.get("is_active") else "Inactivo",
        )

    st.info(
        "La creación de Owners y la administración de credenciales se "
        "mantienen pendientes de validar mediante el flujo seguro de "
        "Supabase Auth y organization_members. Esta sección es de consulta "
        "global por ahora."
    )


# ============================================================
# SUSCRIPCIONES
# ============================================================

def mostrar_suscripciones():
    titulo_seccion(
        "Planes y suscripciones",
        "Vista general de los planes configurados en PRI.",
    )

    st.info(
        "La gestión comercial de suscripciones se habilitará en una "
        "siguiente etapa. Por ahora, el plan se configura desde la "
        "administración de cada organización."
    )

    organizaciones = obtener_datos("organizations")

    if organizaciones:
        tabla = [
            {
                "Organización": org.get("name"),
                "Plan": org.get("subscription_plan") or "free",
                "Estado": (
                    "Activa" if org.get("is_active") else "Inactiva"
                ),
            }
            for org in organizaciones
        ]

        st.dataframe(
            tabla,
            use_container_width=True,
            hide_index=True,
        )


# ============================================================
# CONFIGURACIÓN
# ============================================================

def mostrar_configuracion():
    titulo_seccion(
        "Configuración",
        "Información general y estado de la plataforma PRI.",
    )

    st.subheader("Información del sistema")

    st.write("**Producto:** Panama Retail Intelligence")
    st.write("**Arquitectura:** Streamlit + Supabase")
    st.write("**Modelo:** SaaS multi-organización")
    st.write("**Acceso:** Super Admin")

    st.divider()

    st.subheader("Seguridad")

    st.success("La administración utiliza el cliente configurado de Supabase.")
    st.info(
        "Las políticas RLS de Supabase deben permanecer habilitadas. "
        "No se deben desactivar para resolver errores de permisos."
    )

    st.divider()

    st.subheader("Operaciones")

    if st.button("Actualizar datos de la sesión"):
        st.rerun()


# ============================================================
# PANEL PRINCIPAL SUPER ADMIN
# ============================================================

def show_super_admin():
    aplicar_estilos()

    try:
        supabase = get_supabase_client()
    except Exception as error:
        st.error("No se pudo conectar con Supabase.")
        st.exception(error)
        return

    st.sidebar.markdown(
        """
        <div class="pri-brand">PRI</div>
        <div class="pri-subtitle">PANAMA RETAIL INTELLIGENCE</div>
        """,
        unsafe_allow_html=True,
    )

    st.sidebar.divider()
    st.sidebar.caption("PANEL DE ADMINISTRACIÓN")

    paginas = [
        "Inicio",
        "Organizaciones",
        "Supermercados",
        "Usuarios",
        "Suscripciones",
        "Configuración",
    ]

    if "pri_super_admin_page" not in st.session_state:
        st.session_state["pri_super_admin_page"] = "Inicio"

    pagina_actual = st.session_state["pri_super_admin_page"]

    for pagina in paginas:
        es_activa = pagina == pagina_actual

        if st.sidebar.button(
            f"{'●' if es_activa else '○'}  {pagina}",
            key=f"nav_super_admin_{pagina}",
            use_container_width=True,
            type="primary" if es_activa else "secondary",
        ):
            st.session_state["pri_super_admin_page"] = pagina
            st.rerun()

    st.sidebar.divider()
    st.sidebar.caption("SESIÓN ACTUAL")

    nombre_usuario = st.session_state.get(
        "full_name",
        st.session_state.get("user_name", "Super Admin"),
    )

    st.sidebar.write(f"**{nombre_usuario}**")
    st.sidebar.caption("Super Admin")

    pagina_actual = st.session_state["pri_super_admin_page"]

    if pagina_actual == "Inicio":
        mostrar_inicio()

    elif pagina_actual == "Organizaciones":
        mostrar_organizaciones()

    elif pagina_actual == "Supermercados":
        mostrar_supermercados()

    elif pagina_actual == "Usuarios":
        mostrar_usuarios()

    elif pagina_actual == "Suscripciones":
        mostrar_suscripciones()

    elif pagina_actual == "Configuración":
        mostrar_configuracion()
