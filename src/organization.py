"""Organization and branch settings for authorized PRI Owners.

Owners manage organization metadata and branches here. They invite Managers,
Analysts and Employees from the Personal section; platform privileges remain
reserved for the Super Admin.
All reads and writes use the authenticated Supabase client and database RLS.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

import streamlit as st

from src.pri_ai_core.security import has_permission


def make_slug(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", str(value or "").strip().lower())
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", ascii_value).strip("-")


def valid_optional_email(value: str) -> bool:
    value = str(value or "").strip()
    return not value or bool(
        re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", value)
    )


def _authorized_organizations(principal: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        item for item in principal.get("organizations", [])
        if isinstance(item, dict)
        and item.get("id") is not None
        and item.get("is_active") is True
        and has_permission(
            principal, "organization.manage", organization_id=item["id"]
        )
    ]


def _authorized_branches(
    principal: dict[str, Any], organization_id: int
) -> list[dict[str, Any]]:
    return [
        item for item in principal.get("branches", [])
        if isinstance(item, dict)
        and item.get("id") is not None
        and item.get("organization_id") == organization_id
        and item.get("is_active") is True
        and has_permission(
            principal, "branches.manage", organization_id=organization_id
        )
    ]


def render_organization_page(supabase, principal: dict[str, Any]) -> None:
    """Render organization creation, profile and branch management for Owners."""
    organizations = _authorized_organizations(principal)
    owner_memberships = [
        item for item in principal.get("organization_roles", [])
        if isinstance(item, dict) and item.get("role_slug") == "owner"
    ]
    can_create_organization = (
        principal.get("platform_role") == "owner" and bool(owner_memberships)
    )

    st.subheader("Mis organizaciones")
    st.caption(
        "Administra las organizaciones en las que tienes el rol Owner. "
        "Cada organización nueva queda vinculada a tu cuenta."
    )
    if can_create_organization:
        with st.expander("＋ Crear una organización", expanded=not organizations):
            with st.form("pri_owner_create_organization"):
                new_org_name = st.text_input(
                    "Nombre comercial", max_chars=120,
                    placeholder="Ej. Mi empresa",
                )
                new_org_email = st.text_input(
                    "Correo de contacto (opcional)", max_chars=254,
                )
                create_org = st.form_submit_button(
                    "Crear organización", use_container_width=True
                )
            if create_org:
                clean_name = new_org_name.strip()
                clean_email = new_org_email.strip().lower()
                slug = make_slug(clean_name)
                if len(clean_name) < 2:
                    st.error("El nombre debe tener al menos 2 caracteres.")
                elif len(clean_name) > 120 or not slug:
                    st.error("El nombre no permite generar un identificador válido.")
                elif not valid_optional_email(clean_email):
                    st.error("Escribe un correo de contacto válido.")
                else:
                    try:
                        response = supabase.rpc(
                            "create_owner_organization",
                            {
                                "p_name": clean_name,
                                "p_slug": slug,
                                "p_contact_email": clean_email or None,
                            },
                        ).execute()
                        created = response.data
                        if isinstance(created, list) and created:
                            created = created[0]
                        if not isinstance(created, dict) or not created.get("id"):
                            st.error(
                                "No se pudo confirmar la creación. "
                                "Actualiza la página antes de volver a intentarlo."
                            )
                        else:
                            st.success(
                                f"Organización «{created.get('name', clean_name)}» "
                                "creada. Tu cuenta quedó registrada como Owner."
                            )
                            st.rerun()
                    except Exception as error:
                        message = str(error).lower()
                        if "organizations_slug_key" in message or "duplicate key" in message:
                            st.error(
                                "Ya existe una organización con un identificador similar. "
                                "Prueba con un nombre comercial distinto."
                            )
                        else:
                            st.error(
                                "No se pudo crear la organización. "
                                "La base de datos rechazó la solicitud o la sesión expiró."
                            )

    if not organizations:
        st.info(
            "No hay organizaciones activas disponibles para administrar. "
            "Si eres Owner, puedes crear una desde el apartado anterior."
        )
        return

    st.subheader("Configuración de la organización")
    st.caption(
        "Administra los datos generales y, si tu operación lo requiere, las sucursales. "
        "Las invitaciones de Managers, Analysts y Employees se gestionan desde Personal."
    )

    if len(organizations) > 1:
        labels = {
            f"{item.get('name') or 'Organización'} · #{item['id']}": item
            for item in organizations
        }
        selected_label = st.selectbox(
            "Organización",
            list(labels),
            key="pri_owner_org_selection",
        )
        organization = labels[selected_label]
    else:
        organization = organizations[0]

    organization_id = int(organization["id"])
    branches = _authorized_branches(principal, organization_id)

    with st.container(border=True):
        st.markdown("**Datos de la organización**")
        with st.form(f"pri_owner_org_form_{organization_id}"):
            name = st.text_input(
                "Nombre comercial",
                value=str(organization.get("name") or ""),
                max_chars=120,
            )
            contact_email = st.text_input(
                "Correo de contacto",
                value=str(organization.get("contact_email") or ""),
                max_chars=254,
            )
            st.text_input(
                "Identificador",
                value=str(organization.get("slug") or ""),
                disabled=True,
                help="El identificador interno no se puede cambiar desde este panel.",
            )
            submitted = st.form_submit_button(
                "Guardar organización", use_container_width=True
            )
        if submitted:
            clean_name = name.strip()
            clean_email = contact_email.strip().lower()
            if not clean_name:
                st.error("El nombre de la organización es obligatorio.")
            elif not valid_optional_email(clean_email):
                st.error("Escribe un correo de contacto válido.")
            else:
                try:
                    response = (
                        supabase.table("organizations")
                        .update({
                            "name": clean_name,
                            "contact_email": clean_email or None,
                        })
                        .eq("id", organization_id)
                        .execute()
                    )
                    if not response.data:
                        st.error(
                            "No se pudo confirmar el cambio. "
                            "Verifica los permisos y vuelve a intentarlo."
                        )
                    else:
                        st.success("Datos de la organización actualizados.")
                        st.rerun()
                except Exception:
                    st.error(
                        "No se pudo actualizar la organización. "
                        "La base de datos rechazó la operación o la sesión expiró."
                    )

    st.divider()
    st.subheader("Sucursales")
    st.caption(
        "Puedes registrar sucursales y actualizar sus datos. "
        "Desactivar una sucursal conserva su historial y sus registros. "
        "Para reactivarla, solicita asistencia al Super Admin."
    )

    with st.expander("Registrar una sucursal", expanded=not branches):
        with st.form(f"pri_owner_branch_create_{organization_id}"):
            new_name = st.text_input("Nombre de la sucursal", max_chars=120)
            new_email = st.text_input(
                "Correo de contacto (opcional)", max_chars=254
            )
            create = st.form_submit_button(
                "Crear sucursal", use_container_width=True
            )
        if create:
            clean_name = new_name.strip()
            clean_email = new_email.strip().lower()
            if not clean_name:
                st.error("El nombre de la sucursal es obligatorio.")
            elif not valid_optional_email(clean_email):
                st.error("El correo de contacto no tiene un formato válido.")
            else:
                try:
                    response = (
                        supabase.table("Supermarkets")
                        .insert({
                            "name": clean_name,
                            "slug": make_slug(clean_name),
                            "contact_email": clean_email or None,
                            "organization_id": organization_id,
                            "is_active": True,
                        })
                        .execute()
                    )
                    if not response.data:
                        st.error(
                            "No se pudo confirmar la creación de la sucursal."
                        )
                    else:
                        st.success("Sucursal creada correctamente.")
                        st.rerun()
                except Exception:
                    st.error(
                        "No se pudo crear la sucursal. "
                        "Comprueba si ya existe un registro equivalente y tus permisos."
                    )

    if not branches:
        st.info("Todavía no hay sucursales activas disponibles para administrar.")
        return

    for branch in branches:
        branch_id = int(branch["id"])
        branch_name = str(branch.get("name") or f"Sucursal #{branch_id}")
        with st.expander(f"{branch_name} · #{branch_id}"):
            with st.form(f"pri_owner_branch_edit_{branch_id}"):
                edited_name = st.text_input(
                    "Nombre de la sucursal",
                    value=branch_name,
                    max_chars=120,
                )
                edited_email = st.text_input(
                    "Correo de contacto",
                    value=str(branch.get("contact_email") or ""),
                    max_chars=254,
                )
                save = st.form_submit_button(
                    "Guardar cambios", use_container_width=True
                )
            if save:
                clean_name = edited_name.strip()
                clean_email = edited_email.strip().lower()
                if not clean_name:
                    st.error("El nombre de la sucursal es obligatorio.")
                elif not valid_optional_email(clean_email):
                    st.error("El correo de contacto no tiene un formato válido.")
                else:
                    try:
                        response = (
                            supabase.table("Supermarkets")
                            .update({
                                "name": clean_name,
                                "contact_email": clean_email or None,
                            })
                            .eq("id", branch_id)
                            .eq("organization_id", organization_id)
                            .execute()
                        )
                        if not response.data:
                            st.error(
                                "No se pudo confirmar la actualización de la sucursal."
                            )
                        else:
                            st.success("Sucursal actualizada.")
                            st.rerun()
                    except Exception:
                        st.error(
                            "No se pudo actualizar la sucursal. "
                            "Verifica los permisos y vuelve a intentarlo."
                        )

            with st.form(f"pri_owner_branch_deactivate_{branch_id}"):
                st.warning(
                    "La desactivación impide el uso operativo de esta sucursal "
                    "sin eliminar sus ventas, inventario ni auditoría."
                )
                confirm = st.checkbox(
                    "Confirmo que deseo desactivar esta sucursal.",
                    key=f"pri_owner_branch_confirm_{branch_id}",
                )
                deactivate = st.form_submit_button(
                    "Desactivar sucursal",
                    disabled=not confirm,
                    use_container_width=True,
                )
            if deactivate:
                try:
                    response = (
                        supabase.table("Supermarkets")
                        .update({"is_active": False})
                        .eq("id", branch_id)
                        .eq("organization_id", organization_id)
                        .execute()
                    )
                    if not response.data:
                        st.error(
                            "No se pudo confirmar la desactivación de la sucursal."
                        )
                    else:
                        st.success("Sucursal desactivada. Su historial se conserva.")
                        st.rerun()
                except Exception:
                    st.error(
                        "No se pudo desactivar la sucursal. "
                        "Comprueba sus dependencias y permisos."
                    )

    st.divider()
    st.info(
        "Puedes invitar Managers, Analysts y Employees desde Personal sin aprobación "
        "del Super Admin. La creación de otros Owners y los roles de plataforma "
        "siguen reservados al Super Admin."
    )
