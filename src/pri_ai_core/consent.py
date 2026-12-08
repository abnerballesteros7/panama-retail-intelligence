"""Tenant-owned approval records for PRI AI external processing."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .security import AuthorizationError

CONSENT_NOTICE_VERSION = "cloudflare-workers-ai-2026-12-08-v1"
CONSENT_PROVIDER = "cloudflare_workers_ai"


class PriAIConsentError(RuntimeError):
    """Raised when tenant consent cannot be read or changed safely."""


def _owner_organization(principal: dict[str, Any], organization_id: int) -> dict:
    organization = next(
        (item for item in principal.get("organizations", [])
         if isinstance(item, dict) and str(item.get("id")) == str(organization_id)
         and item.get("is_active") is True),
        None,
    )
    role = next(
        (item for item in principal.get("organization_roles", [])
         if isinstance(item, dict)
         and str(item.get("organization_id")) == str(organization_id)
         and item.get("role_slug") == "owner"),
        None,
    )
    if organization is None or role is None:
        raise AuthorizationError(
            "Solo el Owner activo de la organización puede administrar este consentimiento."
        )
    return organization


def get_organization_processing_consents(
    supabase, principal: dict
) -> dict[int, dict]:
    """Read consent only for active organizations visible to the authenticated Owner."""
    organizations = [
        item for item in principal.get("organizations", [])
        if isinstance(item, dict) and item.get("is_active") is True
        and item.get("id") is not None
    ]
    organization_ids = [int(item["id"]) for item in organizations]
    if not organization_ids:
        return {}
    try:
        response = (
            supabase.table("pri_ai_org_processing_consents")
            .select("organization_id, provider, notice_version, approved_by, approved_at, revoked_at")
            .in_("organization_id", organization_ids)
            .execute()
        )
        rows = getattr(response, "data", None)
        if not isinstance(rows, list):
            raise ValueError("Invalid consent response")
    except Exception as exc:
        raise PriAIConsentError(
            "No se pudo verificar el consentimiento de procesamiento externo. "
            "PRI AI permanecerá pausado hasta instalar y verificar la política por organización."
        ) from exc
    return {
        int(row["organization_id"]): row
        for row in rows
        if isinstance(row, dict)
        and row.get("organization_id") is not None
        and row.get("provider") == CONSENT_PROVIDER
        and row.get("notice_version") == CONSENT_NOTICE_VERSION
        and row.get("revoked_at") is None
        and row.get("approved_at")
    }



def require_active_organization_consents(
    supabase, organization_ids: list[int]
) -> None:
    """Fail closed unless every requested tenant has a current, versioned opt-in."""
    if not isinstance(organization_ids, list) or not organization_ids:
        raise PriAIConsentError("No hay organizaciones autorizadas para procesamiento externo.")
    normalized = set()
    for value in organization_ids:
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise PriAIConsentError("El alcance de consentimiento no es válido.")
        normalized.add(value)
    try:
        response = (
            supabase.table("pri_ai_org_processing_consents")
            .select("organization_id, provider, notice_version, approved_at, revoked_at")
            .in_("organization_id", sorted(normalized))
            .execute()
        )
        rows = getattr(response, "data", None)
        if not isinstance(rows, list):
            raise ValueError("Invalid consent response")
    except Exception as exc:
        raise PriAIConsentError("No se pudo revalidar el consentimiento de la organización.") from exc
    active = {
        int(row["organization_id"])
        for row in rows
        if isinstance(row, dict)
        and row.get("organization_id") is not None
        and row.get("provider") == CONSENT_PROVIDER
        and row.get("notice_version") == CONSENT_NOTICE_VERSION
        and row.get("approved_at")
        and row.get("revoked_at") is None
    }
    if active != normalized:
        raise PriAIConsentError("El consentimiento de una organización fue revocado o no está vigente.")


def set_organization_processing_consent(
    supabase, principal: dict, organization_id: int, *, approved: bool
) -> None:
    """Owner-only opt-in/revocation. No global or cross-tenant settings are changed."""
    if isinstance(organization_id, bool) or not isinstance(organization_id, int) or organization_id <= 0:
        raise PriAIConsentError("organization_id debe ser un entero positivo.")
    if not isinstance(approved, bool):
        raise PriAIConsentError("approved debe ser booleano.")
    _owner_organization(principal, organization_id)
    user_id = principal.get("user_id")
    if not isinstance(user_id, str) or not user_id.strip():
        raise AuthorizationError("No se pudo verificar la identidad del Owner.")
    now = datetime.now(timezone.utc).isoformat()
    payload = {
        "organization_id": organization_id,
        "provider": CONSENT_PROVIDER,
        "notice_version": CONSENT_NOTICE_VERSION,
        "approved_by": user_id,
        "approved_at": now,
        "revoked_by": None if approved else user_id,
        "revoked_at": None if approved else now,
        "updated_at": now,
    }
    try:
        table = supabase.table("pri_ai_org_processing_consents")
        if approved:
            table.upsert(payload, on_conflict="organization_id").execute()
        else:
            response = (
                table.update({
                    "revoked_at": now,
                    "revoked_by": user_id,
                    "updated_at": now,
                })
                .eq("organization_id", organization_id)
                .select("organization_id")
                .execute()
            )
            if not getattr(response, "data", None):
                raise ValueError("No existing consent record to revoke")
    except Exception as exc:
        raise PriAIConsentError(
            "No se pudo guardar el consentimiento de esta organización."
        ) from exc
