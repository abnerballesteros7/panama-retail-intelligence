"""Safety checks for permanent Super Admin account deletion."""

from __future__ import annotations

from src.db_pagination import fetch_all_pages


def _active_owner_memberships(admin, user_id: str) -> list[dict]:
    """Fetch every active Owner membership before applying last-owner guards."""
    return fetch_all_pages(
        admin.table("organization_members")
        .select("organization_id")
        .eq("user_id", user_id)
        .eq("role", "owner")
        .eq("is_active", True)
        .order("organization_id"),
        page_size=1000,
    )


def account_deletion_blockers(admin, user_id: str) -> list[str]:
    """Return business-data and ownership constraints that block hard deletion.

    Query failures are intentionally propagated so the caller fails closed.
    """
    blockers: list[str] = []

    imports = (
        admin.table("csv_imports")
        .select("id")
        .eq("uploaded_by", user_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if imports:
        blockers.append(
            "tiene importaciones asociadas; desactívala para conservar la trazabilidad"
        )

    movements = (
        admin.table("inventory_movements")
        .select("id")
        .eq("created_by", user_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if movements:
        blockers.append(
            "tiene movimientos de inventario asociados; desactívala para conservar el historial"
        )

    owner_memberships = _active_owner_memberships(admin, user_id)
    for membership in owner_memberships:
        organization_id = membership.get("organization_id")
        if organization_id is None:
            continue
        other_owners = (
            admin.table("organization_members")
            .select("user_id")
            .eq("organization_id", organization_id)
            .eq("role", "owner")
            .eq("is_active", True)
            .neq("user_id", user_id)
            .limit(1)
            .execute()
            .data
            or []
        )
        if not other_owners:
            blockers.append(
                f"es el último Owner activo de la organización {organization_id}; "
                "asigna otro Owner antes de eliminar la cuenta"
            )

    return blockers

def restore_user_edit_state(
    admin,
    user_id: str,
    membership: dict,
    profile: dict,
    branch_accesses: list[dict],
    inserted_branch_ids: list[int],
) -> list[str]:
    """Best-effort restoration after a partially failed Super Admin user edit.

    Existing branch-access rows are updated in place so their IDs and
    created_at values remain intact. Only rows inserted by the failed edit
    are deleted. Every restoration step is attempted even if another fails.
    """
    failures: list[str] = []

    operations = [
        (
            "membresía",
            lambda: admin.table("organization_members").update({
                "role_id": membership.get("role_id"),
                "role": membership.get("role"),
            }).eq("id", membership["id"]).execute(),
        ),
    ]

    for access in branch_accesses:
        branch_id = access.get("supermarket_id")
        if branch_id is None:
            continue
        operations.append((
            f"acceso a sucursal {branch_id}",
            lambda branch_id=branch_id, active=access.get("is_active"): (
                admin.table("user_supermarket_access").update({
                    "is_active": active,
                }).eq("user_id", user_id).eq(
                    "supermarket_id", branch_id
                ).execute()
            ),
        ))

    if inserted_branch_ids:
        operations.append((
            "accesos nuevos",
            lambda: admin.table("user_supermarket_access").delete().eq(
                "user_id", user_id
            ).in_("supermarket_id", inserted_branch_ids).execute(),
        ))

    operations.append((
        "perfil",
        lambda: admin.table("profiles").update({
            "full_name": profile.get("full_name"),
            "role": profile.get("role"),
            "supermarket_id": profile.get("supermarket_id"),
        }).eq("id", user_id).execute(),
    ))

    for label, operation in operations:
        try:
            operation()
        except Exception as error:
            failures.append(f"{label}: {error}")

    return failures

def active_owner_transition_blockers(
    admin,
    user_id: str,
    target_role: str | None,
    target_is_active: bool,
) -> list[str]:
    """Prevent role/deactivation changes that remove an organization's last Owner."""
    if target_role == "owner" and target_is_active:
        return []

    memberships = _active_owner_memberships(admin, user_id)
    blockers: list[str] = []
    for membership in memberships:
        organization_id = membership.get("organization_id")
        if organization_id is None:
            continue
        other_owners = (
            admin.table("organization_members")
            .select("user_id")
            .eq("organization_id", organization_id)
            .eq("role", "owner")
            .eq("is_active", True)
            .neq("user_id", user_id)
            .limit(1)
            .execute()
            .data
            or []
        )
        if not other_owners:
            blockers.append(
                f"es el último Owner activo de la organización {organization_id}; "
                "asigna otro Owner antes de cambiar su rol o desactivar la cuenta"
            )
    return blockers
