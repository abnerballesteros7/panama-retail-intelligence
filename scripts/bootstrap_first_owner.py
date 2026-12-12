"""One-time, operator-run bootstrap for the first Owner of an isolated PRI tenant.

This is deliberately not exposed in Streamlit. Run it from a trusted terminal
with the tenant's Supabase service-role key and an explicit confirmation flag.
"""
from __future__ import annotations

import argparse
import os
import re
from typing import Any


def _value(obj: Any, key: str, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _auth_users(admin) -> list[Any]:
    users: list[Any] = []
    page = 1
    while True:
        response = admin.auth.admin.list_users(page=page, per_page=1000)
        batch = _value(response, "users", None)
        if batch is None:
            batch = _value(_value(response, "data", {}), "users", [])
        batch = list(batch or [])
        users.extend(batch)
        if len(batch) < 1000:
            return users
        page += 1


def bootstrap_first_owner(
    *, admin, organization_slug: str, full_name: str, email: str, redirect_url: str
) -> tuple[str, bool]:
    """Provision the first Owner; return (auth user id, invitation_sent)."""
    slug = str(organization_slug or "").strip().lower()
    name = str(full_name or "").strip()
    normalized_email = str(email or "").strip().lower()
    redirect = str(redirect_url or "").strip()
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError("El slug de la organización no es válido.")
    if len(name) < 2 or len(name) > 120:
        raise ValueError("El nombre debe tener entre 2 y 120 caracteres.")
    if not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", normalized_email):
        raise ValueError("El correo electrónico no es válido.")
    if not redirect.startswith("https://"):
        raise ValueError("APP_URL debe ser una URL HTTPS pública.")

    orgs = admin.table("organizations").select("id,is_active,name").eq("slug", slug).limit(1).execute().data or []
    if len(orgs) != 1 or orgs[0].get("is_active") is not True:
        raise ValueError("La organización no existe o está inactiva.")
    organization_id = int(orgs[0]["id"])

    roles = admin.table("roles").select("id,slug").eq("organization_id", organization_id).eq("slug", "owner").limit(2).execute().data or []
    if len(roles) != 1:
        raise ValueError("La organización debe tener exactamente un rol Owner.")
    owner_role_id = int(roles[0]["id"])

    existing_owners = admin.table("organization_members").select("user_id").eq("organization_id", organization_id).eq("role", "owner").eq("is_active", True).limit(1).execute().data or []
    if existing_owners:
        raise ValueError("Esta organización ya tiene un Owner activo; no se ejecutó ningún cambio.")

    matches = [
        user for user in _auth_users(admin)
        if str(_value(user, "email", "") or "").strip().casefold() == normalized_email
    ]
    if len(matches) > 1:
        raise RuntimeError("Hay identidades Auth duplicadas para ese correo; requiere revisión manual.")
    existing_user = matches[0] if matches else None
    if existing_user is not None:
        user_id = str(_value(existing_user, "id", "") or "")
        if not user_id:
            raise RuntimeError("Supabase Auth devolvió una identidad sin ID.")
        if _value(existing_user, "email_confirmed_at") is None:
            raise ValueError("Ya existe una cuenta Auth sin confirmar. No se reenviará otra invitación; primero hay que reconciliarla.")
        already_profiled = admin.table("profiles").select("id").eq("id", user_id).limit(1).execute().data or []
        already_member = admin.table("organization_members").select("user_id").eq("organization_id", organization_id).eq("user_id", user_id).limit(1).execute().data or []
        if already_profiled or already_member:
            raise ValueError("La cuenta ya tiene perfil o membresía. No se duplicará.")
        invited = False
    else:
        invitation = admin.auth.admin.invite_user_by_email(
            normalized_email,
            options={"data": {"full_name": name}, "redirect_to": redirect},
        )
        invited_user = _value(invitation, "user")
        user_id = str(_value(invited_user, "id", "") or "")
        if not user_id:
            raise RuntimeError("La invitación tuvo un resultado incierto: Auth no devolvió el ID. Verifica Auth antes de reintentar.")
        invited = True

    try:
        admin.table("profiles").insert({
            "id": user_id, "full_name": name, "role": "owner",
            "is_active": True, "supermarket_id": None,
        }).execute()
        admin.table("organization_members").insert({
            "organization_id": organization_id, "user_id": user_id,
            "role": "owner", "role_id": owner_role_id, "is_active": True,
        }).execute()
    except Exception as error:
        failures = []
        for table, column in (("organization_members", "user_id"), ("profiles", "id")):
            try:
                admin.table(table).delete().eq(column, user_id).execute()
            except Exception:
                failures.append(table)
        if invited:
            try:
                admin.auth.admin.delete_user(user_id)
            except Exception:
                failures.append("Supabase Auth")
        if failures:
            raise RuntimeError("La provisión falló y la reversión requiere revisión manual: " + ", ".join(failures)) from error
        raise RuntimeError("La provisión falló; las escrituras parciales fueron revertidas. Verifica el estado de Auth/correo antes de reintentar.") from error

    return user_id, invited


def main() -> int:
    parser = argparse.ArgumentParser(description="Provisión controlada del primer Owner de una organización PRI.")
    parser.add_argument("--organization-slug", required=True)
    parser.add_argument("--owner-name", required=True)
    parser.add_argument("--owner-email", required=True)
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    if not args.confirm or os.environ.get("PRI_BOOTSTRAP_CONFIRM") != "YES":
        parser.error("Para continuar, usa --confirm y establece PRI_BOOTSTRAP_CONFIRM=YES.")
    required = ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "APP_URL")
    missing = [key for key in required if not os.environ.get(key, "").strip()]
    if missing:
        parser.error("Faltan variables de entorno: " + ", ".join(missing))
    from supabase import create_client
    admin = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    user_id, invited = bootstrap_first_owner(
        admin=admin, organization_slug=args.organization_slug,
        full_name=args.owner_name, email=args.owner_email,
        redirect_url=os.environ["APP_URL"],
    )
    print("Owner inicial provisionado correctamente.")
    print("Se envió invitación de activación." if invited else "Se reutilizó la identidad Auth existente; no se envió otra invitación.")
    print("La cuenta quedó vinculada solo a la organización indicada.")
    print("ID interno:", user_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
