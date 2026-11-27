
import re
import unicodedata
import streamlit as st

from src.supabase_client import get_supabase_client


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


def consultar_tabla(supabase, tabla, columnas="*"):
    respuesta = supabase.table(tabla).select(columnas).execute()
    return respuesta.data or []


def obtener_organizaciones(supabase, solo_activas=False):
    consulta = (
        supabase.table("organizations")
        .select("*")
        .order("id")
    )

    if solo_activas:
        consulta = consulta.eq("is_active", True)

    respuesta = consulta.execute()
    return respuesta.data or []


def obtener_supermercados(supabase):
    respuesta = (
        supabase.table("Supermarkets")
        .select("*")
        .order("id")
        .execute()
    )
    return respuesta.data or []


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


# ==========================================================
# DISEÑO VISUAL PRI
# ==========================================================

def aplicar_diseno_pri():

    st.markdown("""
    <style>

    /* FONDO GENERAL */

    .stApp,
    [data-testid="stAppViewContainer"] {
        background: #101B2B;
    }

    [data-testid="stHeader"] {
        background: #101B2B;
        border-bottom: 1px solid #1E3047;
    }

    [data-testid="stToolbar"] {
        background: transparent;
    }

    .main .block-container {
        max-width: 1500px;
        padding-top: 4.5rem;
        padding-bottom: 2rem;
        padding-left: 2.5rem;
        padding-right: 2.5rem;
    }

    /* SCROLLBAR */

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

    /* SIDEBAR */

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

    [data-testid="stSidebar"] button {
        margin-bottom: -7px;
        min-height: 40px;
        padding: 5px 14px;
        font-size: 13px;
        background: transparent;
        border: 1px solid #1E3047;
        border-radius: 8px;
        color: #D5E0EA;
        transition: all 0.2s ease;
    }

    [data-testid="stSidebar"] button:hover {
        background: #16293D;
        border-color: #55C5B4;
        transform: translateX(3px);
        color: #55C5B4;
    }

    /* BOTÓN ACTIVO */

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

    /* MARCA PRI */

    .pri-brand {
        color: #55C5B4;
        font-size: 28px;
        font-weight: 800;
        letter-spacing: 3px;
        line-height: 1.2;
    }

    .pri-subtitle {
        color: #7F93A8;
        font-size: 10px;
        letter-spacing: 1.6px;
        margin-top: 2px;
    }

    /* TÍTULOS */

    .pri-heading {
        color: #F0F5FA;
        font-size: 30px;
        font-weight: 750;
        line-height: 1.25;
        margin-bottom: 4px;
        letter-spacing: -0.3px;
    }

    .pri-description {
        color: #91A5B9;
        font-size: 13px;
        margin-bottom: 14px;
    }

    h2, h3 {
        color: #EAF1F7 !important;
        font-size: 21px !important;
        font-weight: 700 !important;
        letter-spacing: -0.2px;
    }

    /* TARJETAS KPI */

    .pri-card {
        background: linear-gradient(
            135deg,
            #1C2E44 0%,
            #162538 100%
        );
        border: 1px solid #2B4058;
        border-radius: 14px;
        padding: 18px 20px;
        min-height: 108px;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.12);
        transition: all 0.2s ease;
        position: relative;
        overflow: hidden;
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
        width: 100%;
        height: 3px;
        background: linear-gradient(
            90deg,
            #55C5B4,
            #3A8FB7
        );
    }

    .pri-card-title {
        color: #91A5B9;
        font-size: 11px;
        font-weight: 600;
        letter-spacing: 1px;
    }

    .pri-card-value {
        color: #F0F5FA;
        font-size: 30px;
        font-weight: 800;
        margin-top: 8px;
    }

    /* BOTONES GENERALES */

    .stButton button,
    .stFormSubmitButton button {
        background: #1A2A3D;
        color: #FFFFFF;
        border: 1px solid #30445B;
        border-radius: 8px;
        min-height: 40px;
        padding: 5px 12px;
        font-size: 13px;
        font-weight: 500;
    }

    .stButton button:hover,
    .stFormSubmitButton button:hover {
        background: #245064;
        border-color: #55C5B4;
        color: #FFFFFF;
        box-shadow: 0 2px 10px rgba(85, 197, 180, 0.10);
    }

    .stButton button:active {
        transform: scale(0.98);
    }

    /* FORMULARIOS */

    [data-testid="stForm"] {
        background: #142337;
        border: 1px solid #2B4058;
        border-radius: 12px;
        padding: 20px;
    }

    [data-testid="stTextInput"] label,
    [data-testid="stSelectbox"] label,
    [data-testid="stCheckbox"] label {
        color: #C5D2DF;
        font-size: 13px;
    }

    /* TABLAS */

    [data-testid="stDataFrame"] {
        border: 1px solid #2B4058;
        border-radius: 10px;
        overflow: hidden;
    }

    /* DIVISORES Y TEXTOS */

    hr {
        border-color: #263B52;
        margin-top: 1.2rem;
        margin-bottom: 1.2rem;
    }

    [data-testid="stCaptionContainer"] {
        color: #7F93A8;
    }

    </style>
    """, unsafe_allow_html=True)


# ==========================================================
# COMPONENTES VISUALES
# ==========================================================

def mostrar_encabezado(titulo, descripcion):

    st.markdown(
        f'<div class="pri-heading">{titulo}</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        f'<div class="pri-description">{descripcion}</div>',
        unsafe_allow_html=True
    )


def mostrar_tarjeta(titulo, valor):

    st.markdown(
        f"""
        <div class="pri-card">
            <div class="pri-card-title">{titulo}</div>
            <div class="pri-card-value">{valor}</div>
        </div>
        """,
        unsafe_allow_html=True
    )


# ==========================================================
# INICIO - PANEL SUPER ADMIN
# ==========================================================

def mostrar_inicio(supabase):

    mostrar_encabezado(
        "Panel de control",
        "Supervisión general de Panama Retail Intelligence."
    )

    try:
        organizaciones = obtener_organizaciones(supabase)
        supermercados = obtener_supermercados(supabase)
        usuarios = consultar_tabla(supabase, "profiles")

        organizaciones_activas = sum(
            1 for x in organizaciones if x.get("is_active")
        )

        supermercados_activos = sum(
            1 for x in supermercados if x.get("is_active")
        )

        usuarios_activos = sum(
            1 for x in usuarios if x.get("is_active")
        )

        c1, c2, c3, c4 = st.columns(4)

        with c1:
            mostrar_tarjeta(
                "ORGANIZACIONES",
                len(organizaciones)
            )

        with c2:
            mostrar_tarjeta(
                "SUPERMERCADOS",
                len(supermercados)
            )

        with c3:
            mostrar_tarjeta(
                "USUARIOS",
                len(usuarios)
            )

        with c4:
            mostrar_tarjeta(
                "USUARIOS ACTIVOS",
                usuarios_activos
            )

        st.divider()

        st.subheader("Estado de la plataforma")

        a, b, c = st.columns(3)

        with a:
            mostrar_tarjeta(
                "ORGANIZACIONES ACTIVAS",
                organizaciones_activas
            )

        with b:
            mostrar_tarjeta(
                "SUCURSALES ACTIVAS",
                supermercados_activos
            )

        with c:
            mostrar_tarjeta(
                "SUCURSALES INACTIVAS",
                len(supermercados) - supermercados_activos
            )

    except Exception as error:
        mostrar_error(error, "No se pudieron cargar las estadísticas")


# ==========================================================
# ORGANIZACIONES
# ==========================================================

def mostrar_organizaciones(supabase):

    mostrar_encabezado(
        "Gestión de organizaciones",
        "Administra las empresas registradas en PRI."
    )

    with st.expander("Registrar nueva organización", expanded=False):

        with st.form("form_crear_organizacion"):

            nombre = st.text_input("Nombre de la organización")
            correo = st.text_input("Correo de contacto")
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

                elif not correo_valido(correo):
                    st.error("Introduce un correo válido.")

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
                                "contact_email": correo,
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

            st.dataframe(
                datos,
                use_container_width=True,
                hide_index=True
            )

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
                    "Esta acción es permanente. No se puede eliminar "
                    "una organización que tenga sucursales o miembros."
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

                        tiene_roles = verificar_dependencias(
                            supabase,
                            "roles",
                            "organization_id",
                            org_id
                        )

                        if (
                            tiene_sucursales
                            or tiene_miembros
                            or tiene_roles
                        ):
                            st.error(
                                "No se puede eliminar: la organización "
                                "tiene sucursales, miembros o roles asociados."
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
                    "No se puede eliminar una sucursal que tenga "
                    "usuarios, ventas, productos o registros asociados."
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

                    dependencias = [
                        ("profiles", "supermarket_id"),
                        ("user_supermarket_access", "supermarket_id"),
                        ("products", "supermarket_id"),
                        ("sales", "supermarket_id"),
                        ("daily_sales", "supermarket_id"),
                        ("inventory", "supermarket_id"),
                        ("csv_imports", "supermarket_id"),
                        ("price_history", "supermarket_id"),
                        ("audit_logs", "supermarket_id")
                    ]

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

def mostrar_usuarios(supabase):

    mostrar_encabezado(
        "Gestión global de usuarios",
        "Consulta y supervisa las cuentas registradas en PRI."
    )

    try:
        usuarios = consultar_tabla(supabase, "profiles")

        busqueda = st.text_input(
            "Buscar usuario",
            key="buscar_usuario",
            placeholder="Nombre o ID de usuario..."
        )

        if busqueda:

            termino = busqueda.lower()

            usuarios = [
                u for u in usuarios
                if termino in str(u.get("full_name", "")).lower()
                or termino in str(u.get("id", "")).lower()
            ]

        if not usuarios:
            st.info("No se encontraron usuarios.")

        else:

            datos = []

            for usuario in usuarios:
                datos.append({
                    "ID": usuario.get("id"),
                    "Nombre": usuario.get("full_name"),
                    "Rol": usuario.get("role"),
                    "Supermercado ID": usuario.get("supermarket_id"),
                    "Estado": (
                        "Activo" if usuario.get("is_active")
                        else "Inactivo"
                    )
                })

            st.dataframe(
                datos,
                use_container_width=True,
                hide_index=True
            )

            opciones = {
                f'{u.get("full_name") or "Usuario"} - {u.get("id")}': u
                for u in usuarios
            }

            seleccion = st.selectbox(
                "Consultar perfil",
                list(opciones.keys()),
                key="usuario_seleccionado"
            )

            usuario = opciones[seleccion]

            st.divider()
            st.subheader("Información del usuario")

            c1, c2 = st.columns(2)

            with c1:
                st.write("**Nombre:**", usuario.get("full_name"))
                st.write("**ID:**", usuario.get("id"))
                st.write("**Rol:**", usuario.get("role"))

            with c2:
                st.write(
                    "**Supermercado ID:**",
                    usuario.get("supermarket_id")
                )

                st.write(
                    "**Estado:**",
                    "Activo" if usuario.get("is_active")
                    else "Inactivo"
                )

            st.info(
                "La creación y administración de cuentas de acceso "
                "se mantendrá separada de la edición de perfiles. "
                "No se modifican credenciales de autenticación desde "
                "esta sección."
            )

    except Exception as error:
        mostrar_error(error, "No se pudieron cargar los usuarios")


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

def show_super_admin():

    aplicar_diseno_pri()

    supabase = get_supabase_client()

    # ======================================
    # IDENTIDAD VISUAL
    # ======================================

    st.sidebar.markdown(
        """
        <div class="pri-brand">PRI</div>
        <div class="pri-subtitle">
            PANAMA RETAIL INTELLIGENCE
        </div>
        """,
        unsafe_allow_html=True
    )

    st.sidebar.divider()

    st.sidebar.caption("PANEL DE ADMINISTRACIÓN")

    # ======================================
    # NAVEGACIÓN SIN CIRCULITOS
    # ======================================

    paginas = [
        "Inicio",
        "Organizaciones",
        "Supermercados",
        "Usuarios",
        "Suscripciones",
        "Configuración"
    ]

    if "pri_super_admin_page" not in st.session_state:
        st.session_state["pri_super_admin_page"] = "Inicio"

    pagina_actual = st.session_state["pri_super_admin_page"]

    for pagina in paginas:

        es_activa = pagina == pagina_actual

        if st.sidebar.button(
            pagina,
            key=f"nav_super_admin_{pagina}",
            use_container_width=True,
            type="primary" if es_activa else "secondary"
        ):
            st.session_state["pri_super_admin_page"] = pagina
            st.rerun()

    pagina_actual = st.session_state["pri_super_admin_page"]

    st.sidebar.divider()

    st.sidebar.caption("PRI · SUPER ADMIN")

    # ======================================
    # CONTENIDO
    # ======================================

    if pagina_actual == "Inicio":

        mostrar_inicio(supabase)

    elif pagina_actual == "Organizaciones":

        mostrar_organizaciones(supabase)

    elif pagina_actual == "Supermercados":

        mostrar_supermercados(supabase)

    elif pagina_actual == "Usuarios":

        mostrar_usuarios(supabase)

    elif pagina_actual == "Suscripciones":

        mostrar_suscripciones(supabase)

    elif pagina_actual == "Configuración":

        mostrar_configuracion()
