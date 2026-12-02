"""Safety checks for permanent Super Admin account deletion."""

from __future__ import annotations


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

    owner_memberships = (
        admin.table("organization_members")
        .select("organization_id")
        .eq("user_id", user_id)
        .eq("role", "owner")
        .eq("is_active", True)
        .execute()
        .data
        or []
    )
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
