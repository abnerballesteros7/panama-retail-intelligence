import re
import unicodedata
import streamlit as st

from src.supabase_client import get_supabase_client
    
    # ==========================================
    # USUARIOS
    # ==========================================

    elif current_page == "Usuarios":

        st.subheader("👥 Gestión global de usuarios")

        st.write(
            "Administra las cuentas y los perfiles "
            "de los usuarios registrados en PRI."
        )

        st.divider()

        # ======================================
        # CLIENTE ADMINISTRATIVO
        # ======================================

        try:

            admin_supabase = get_supabase_admin_client()

        except Exception:

            admin_supabase = None

            st.error(
                "No se pudo inicializar el cliente administrativo. "
                "Verifica la configuración de Streamlit Secrets."
            )

        # ======================================
        # REGISTRAR OWNER
        # ======================================

        st.markdown("### Registrar Owner de una organización")

        st.info(
            "El Super Admin registra el Owner inicial. "
            "Después, el Owner podrá administrar los empleados "
            "de su propia organización."
        )

        try:

            organizaciones_response = (
                supabase.table("organizations")
                .select("id, name, is_active")
                .eq("is_active", True)
                .order("name")
                .execute()
            )

            organizaciones = organizaciones_response.data or []

            if not organizaciones:

                st.warning(
                    "No existen organizaciones activas."
                )

            else:

                opciones_org = {
                    org["id"]: org["name"]
                    for org in organizaciones
                }

                with st.form("form_crear_owner"):

                    nombre_owner = st.text_input(
                        "Nombre completo",
                        placeholder="Ej. Juan Pérez"
                    )

                    correo_owner = st.text_input(
                        "Correo electrónico",
                        placeholder="juan@empresa.com"
                    )

                    organizacion_owner = st.selectbox(
                        "Organización",
                        options=list(opciones_org.keys()),
                        format_func=lambda x: opciones_org[x]
                    )

                    crear_owner = st.form_submit_button(
                        "Crear Owner",
                        use_container_width=True
                    )

                    if crear_owner:

                        nombre_owner = nombre_owner.strip()
                        correo_owner = correo_owner.strip().lower()

                        if not nombre_owner:

                            st.error(
                                "Debes ingresar el nombre completo."
                            )

                        elif not re.fullmatch(
                            r"[^@\s]+@[^@\s]+\.[^@\s]+",
                            correo_owner
                        ):

                            st.error(
                                "Debes ingresar un correo válido."
                            )

                        elif admin_supabase is None:

                            st.error(
                                "El cliente administrativo no está disponible."
                            )

                        else:

                            st.warning(
                                "La creación de cuentas está pendiente "
                                "de completar la validación de roles y "
                                "membresías. No se ha creado ningún usuario."
                            )

        except Exception as e:

            st.error(
                "No se pudieron cargar las organizaciones."
            )

            st.caption(str(e))

        st.divider()

        # ======================================
        # LISTADO GLOBAL DE USUARIOS
        # ======================================

        st.markdown("### Usuarios registrados")

        try:

            response = (
                supabase.table("profiles")
                .select(
                    "id, full_name, role, "
                    "is_active, supermarket_id, created_at"
                )
                .order("created_at", desc=True)
                .execute()
            )

            usuarios = response.data or []

            if usuarios:

                busqueda_usuario = st.text_input(
                    "🔎 Buscar usuario",
                    placeholder="Nombre, rol o UUID...",
                    key="buscar_usuario_global"
                ).strip().lower()

                usuarios_filtrados = [
                    usuario for usuario in usuarios
                    if busqueda_usuario in str(
                        usuario.get("full_name") or ""
                    ).lower()
                    or busqueda_usuario in str(
                        usuario.get("role") or ""
                    ).lower()
                    or busqueda_usuario in str(
                        usuario.get("id") or ""
                    ).lower()
                ]

                st.caption(
                    f"Mostrando {len(usuarios_filtrados)} "
                    f"de {len(usuarios)} usuarios."
                )

                tabla_usuarios = []

                for usuario in usuarios_filtrados:

                    tabla_usuarios.append({
                        "Nombre": usuario.get("full_name") or "—",
                        "Rol": usuario.get("role") or "—",
                        "Sucursal principal": (
                            usuario.get("supermarket_id") or "—"
                        ),
                        "Estado": (
                            "Activo"
                            if usuario.get("is_active")
                            else "Inactivo"
                        ),
                        "UUID": usuario.get("id")
                    })

                st.dataframe(
                    tabla_usuarios,
                    use_container_width=True,
                    hide_index=True
                )

                st.divider()

                # ==================================
                # DETALLE DE USUARIO
                # ==================================

                st.markdown("### Detalle de usuario")

                opciones_usuarios = {
                    usuario["id"]: (
                        f'{usuario.get("full_name") or "Sin nombre"} '
                        f'({usuario.get("role") or "Sin rol"})'
                    )
                    for usuario in usuarios
                }

                usuario_id = st.selectbox(
                    "Seleccionar usuario",
                    options=list(opciones_usuarios.keys()),
                    format_func=lambda x: opciones_usuarios[x],
                    key="admin_usuario_seleccionado"
                )

                usuario = next(
                    item for item in usuarios
                    if item["id"] == usuario_id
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
                        "Activo"
                        if usuario.get("is_active")
                        else "Inactivo"
                    )

                st.caption(
                    f"UUID: {usuario['id']}"
                )

            else:

                st.info(
                    "No hay usuarios registrados."
                )

        except Exception as e:

            st.error(
                "No se pudieron cargar los usuarios."
            )

            st.caption(str(e))

