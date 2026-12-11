"""Secure Super Admin workflow for inviting organization users.

All organization, role, and branch assignments are revalidated against the
privileged database client immediately before the Auth invitation is sent.
"""
from __future__ import annotations

import re
from typing import Any

from src.user_access_requests import _auth_user_id, _rollback_invited_user


ALLOWED_ORGANIZATION_ROLES = ("owner", "manager", "analyst", "employee")


def _valid_email(value: str) -> bool:
    return bool(
        re.fullmatch(
            r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
            str(value or "").strip(),
        )
    )


def _positive_id(value: Any, label: str) -> int:
    """Accept only positive integer identifiers; bools and lossy casts are invalid."""
    if isinstance(value, bool):
        raise ValueError(f"{label} debe ser un identificador entero positivo.")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str) and re.fullmatch(r"[0-9]+", value.strip()):
        parsed = int(value.strip())
    else:
        raise ValueError(f"{label} debe ser un identificador entero positivo.")
    if parsed <= 0:
        raise ValueError(f"{label} debe ser un identificador entero positivo.")
    return parsed


def _row_by_id(admin, table: str, columns: str, row_id: int) -> dict | None:
    rows = (
        admin.table(table)
        .select(columns)
        .eq("id", row_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    return rows[0] if rows else None


def _require_active_super_admin(supabase) -> str:
    """Reauthenticate the caller and require an active Super Admin profile."""
    response = supabase.auth.get_user()
    user = getattr(response, "user", None)
    if user is None and isinstance(response, dict):
        user = response.get("user")
    user_id = str(
        (user.get("id") if isinstance(user, dict) else getattr(user, "id", ""))
        or ""
    )
    if not user_id:
        raise PermissionError("No se pudo verificar la sesión del Super Admin.")

    profiles = (
        supabase.table("profiles")
        .select("role,is_active")
        .eq("id", user_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if (
        not profiles
        or profiles[0].get("role") != "super_admin"
        or profiles[0].get("is_active") is not True
    ):
        raise PermissionError(
            "La creación directa de cuentas está reservada al Super Admin activo."
        )
    return user_id


def _email_exists(auth_users: list[Any], email: str) -> bool:
    normalized = email.strip().casefold()
    for user in auth_users:
        candidate = (
            user.get("email", "") if isinstance(user, dict)
            else getattr(user, "email", "")
        )
        if str(candidate or "").strip().casefold() == normalized:
            return True
    return False


def invite_organization_user(
    *,
    admin,
    supabase,
    organization_id: int,
    role_id: int,
    branch_ids: list[int],
    full_name: str,
    email: str,
    redirect_url: str,
    auth_users: list[Any],
    owner_organization_id: int | None = None,
) -> str:
    """Invite and provision one organization user, compensating partial writes.

    The caller is expected to supply the current Auth user listing from the
    Super Admin screen. Supabase Auth still enforces email uniqueness if a
    concurrent invitation races this preflight check.
    """
    if owner_organization_id is None:
        _require_active_super_admin(supabase)
    else:
        from src.pri_ai_core.security import get_current_principal, has_permission
        principal = get_current_principal(supabase)
        requested_org = _positive_id(owner_organization_id, "La organización autorizada")
        owner_membership = any(
            item.get("organization_id") == requested_org and item.get("role_slug") == "owner"
            for item in principal.get("organization_roles", [])
            if isinstance(item, dict)
        )
        if not owner_membership or not has_permission(principal, "organization.manage", organization_id=requested_org):
            raise PermissionError("Solo el Owner activo de esta organización puede crear usuarios.")
        if requested_org != _positive_id(organization_id, "La organización"):
            raise PermissionError("No puedes crear usuarios fuera de tu propia organización.")

    name = str(full_name or "").strip()
    normalized_email = str(email or "").strip().lower()
    if len(name) < 2 or len(name) > 120:
        raise ValueError("El nombre completo debe tener entre 2 y 120 caracteres.")
    if not _valid_email(normalized_email):
        raise ValueError("Introduce un correo electrónico válido.")
    if not str(redirect_url or "").strip():
        raise ValueError("La URL de retorno de la invitación no está configurada.")

    organization_id = _positive_id(organization_id, "La organización")
    role_id = _positive_id(role_id, "El rol")
    if branch_ids is None:
        branch_values = []
    elif isinstance(branch_ids, (list, tuple)):
        branch_values = branch_ids
    else:
        raise ValueError("Las sucursales deben enviarse como una lista de identificadores.")
    requested_branch_ids = [
        _positive_id(value, "Cada sucursal") for value in branch_values
    ]

    if len(set(requested_branch_ids)) != len(requested_branch_ids):
        raise ValueError("La selección contiene sucursales duplicadas.")

    if _email_exists(auth_users, normalized_email):
        raise ValueError("Ya existe una cuenta de autenticación con ese correo.")

    organization = _row_by_id(
        admin, "organizations", "id,is_active", organization_id
    )
    if not organization or organization.get("is_active") is not True:
        raise ValueError("La organización seleccionada no existe o está inactiva.")

    role = _row_by_id(
        admin, "roles", "id,organization_id,name,slug", role_id
    )
    if (
        not role
        or int(role.get("organization_id") or 0) != organization_id
        or role.get("slug") not in ALLOWED_ORGANIZATION_ROLES
    ):
        raise ValueError("El rol seleccionado no pertenece a esta organización o no está permitido.")

    if owner_organization_id is not None and role["slug"] == "owner":
        raise PermissionError("El Owner no puede crear otras cuentas Owner.")
    if owner_organization_id is None and role["slug"] != "owner" and not requested_branch_ids:
        raise ValueError("Asigna al menos una sucursal a este usuario.")

    branches = []
    for branch_id in requested_branch_ids:
        branch = _row_by_id(
            admin,
            "Supermarkets",
            "id,organization_id,is_active",
            branch_id,
        )
        if (
            not branch
            or branch.get("is_active") is not True
            or int(branch.get("organization_id") or 0) != organization_id
        ):
            raise ValueError(
                "Una de las sucursales seleccionadas no está activa o no pertenece a la organización."
            )
        branches.append(branch)

    new_user_id = ""
    try:
        invitation = admin.auth.admin.invite_user_by_email(
            normalized_email,
            options={
                "data": {"full_name": name},
                "redirect_to": str(redirect_url).strip(),
            },
        )
        new_user_id = _auth_user_id(invitation)
        if not new_user_id:
            raise RuntimeError(
                "Supabase no devolvió el ID de Auth. El resultado de la invitación es incierto."
            )

        admin.table("profiles").insert({
            "id": new_user_id,
            "full_name": name,
            "role": role["slug"],
            "is_active": True,
            "supermarket_id": branches[0]["id"] if branches else None,
        }).execute()

        admin.table("organization_members").insert({
            "organization_id": organization_id,
            "user_id": new_user_id,
            "role": role["slug"],
            "role_id": role_id,
            "is_active": True,
        }).execute()

        if branches:
            admin.table("user_supermarket_access").insert([
                {
                    "user_id": new_user_id,
                    "supermarket_id": branch["id"],
                    "is_active": True,
                }
                for branch in branches
            ]).execute()

        return new_user_id
    except Exception as error:
        if not new_user_id:
            raise RuntimeError(
                "No se pudo confirmar el resultado de la invitación. "
                "El proveedor pudo haber enviado el correo. Verifica primero "
                "Supabase Auth y no reenvíes hasta confirmar que no existe "
                "una cuenta para ese correo."
            ) from error

        rollback_failures = _rollback_invited_user(admin, new_user_id)
        if rollback_failures:
            raise RuntimeError(
                "La invitación falló y la reversión quedó incompleta. "
                "Requiere revisión manual de: "
                + ", ".join(rollback_failures)
                + ". No reenvíes hasta verificar Auth, perfil y accesos."
            ) from error

        raise RuntimeError(
            "La invitación pudo haberse enviado, pero la provisión falló. "
            "La cuenta y sus relaciones fueron revertidas; verifica el estado "
            "del correo antes de volver a intentarlo."
        ) from error
