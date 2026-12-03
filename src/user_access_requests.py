"""Owner-submitted access requests and Super Admin approval workflow.

Owners can request a non-privileged user for a branch in their own
organization. Only the Super Admin service-role workflow creates Auth users,
profiles, memberships, and branch access.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Callable

import streamlit as st

from src.db_pagination import fetch_all_pages
from src.pri_ai_core.security import has_permission


ALLOWED_REQUEST_ROLES = ("manager", "analyst", "employee")


def valid_email(value: str) -> bool:
    return bool(
        re.fullmatch(
            r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
            str(value or "").strip(),
        )
    )


def _active_owner_organizations(principal: dict[str, Any]) -> list[dict]:
    return [
        org for org in principal.get("organizations", [])
        if isinstance(org, dict)
        and org.get("is_active") is True
        and org.get("id") is not None
        and has_permission(
            principal, "organization.manage", organization_id=org["id"]
        )
    ]


def _active_organization_branches(
    principal: dict[str, Any], organization_id: int
) -> list[dict]:
    if not has_permission(
        principal, "branches.manage", organization_id=organization_id
    ):
        return []
    return [
        branch for branch in principal.get("branches", [])
        if isinstance(branch, dict)
        and branch.get("is_active") is True
        and branch.get("organization_id") == organization_id
        and branch.get("id") is not None
    ]


def render_owner_access_requests(supabase, principal: dict[str, Any]) -> None:
    """Allow an Owner to request a new account scoped to one own branch."""
    organizations = _active_owner_organizations(principal)
    if not organizations:
        st.info("No tienes permisos para solicitar personal para una organización.")
        return

    st.subheader("Solicitar acceso para un colaborador")
    st.caption(
        "Envía una solicitud al Super Admin. La cuenta y la invitación por correo "
        "se crearán únicamente después de su aprobación."
    )

    organization_labels = {
        f"{org.get('name') or 'Organización'} · #{org['id']}": org
        for org in organizations
    }
    organization_label = st.selectbox(
        "Organización",
        list(organization_labels),
        key="pri_access_request_org",
    )
    organization = organization_labels[organization_label]
    organization_id = int(organization["id"])
    branches = _active_organization_branches(principal, organization_id)
    if not branches:
        st.warning("Esta organización no tiene sucursales activas que puedas administrar.")
        return

    roles = (
        supabase.table("roles")
        .select("id,name,slug")
        .eq("organization_id", organization_id)
        .in_("slug", list(ALLOWED_REQUEST_ROLES))
        .order("id")
        .execute()
        .data or []
    )
    roles = [role for role in roles if role.get("slug") in ALLOWED_REQUEST_ROLES]
    if not roles:
        st.error("No hay roles operativos disponibles. Contacta al Super Admin.")
        return

    branch_labels = {
        f"{branch.get('name') or 'Sucursal'} · #{branch['id']}": int(branch["id"])
        for branch in branches
    }
    role_labels = {
        f"{role.get('name') or role['slug']}": role for role in roles
    }

    with st.form("pri_owner_access_request_form"):
        full_name = st.text_input("Nombre completo del colaborador", max_chars=120)
        email = st.text_input("Correo electrónico", max_chars=254)
        branch_label = st.selectbox("Sucursal donde trabajará", list(branch_labels))
        role_label = st.selectbox("Rol solicitado", list(role_labels))
        submitted = st.form_submit_button(
            "Enviar solicitud al Super Admin",
            use_container_width=True,
        )

    if submitted:
        clean_name = str(full_name or "").strip()
        clean_email = str(email or "").strip().lower()
        if len(clean_name) < 2:
            st.error("Escribe el nombre completo del colaborador.")
        elif not valid_email(clean_email):
            st.error("Escribe un correo electrónico válido.")
        else:
            selected_role = role_labels[role_label]
            try:
                response = (
                    supabase.table("user_access_requests")
                    .insert({
                        "organization_id": organization_id,
                        "branch_id": branch_labels[branch_label],
                        "full_name": clean_name,
                        "email": clean_email,
                        "requested_role_id": int(selected_role["id"]),
                    })
                    .execute()
                )
                if not response.data:
                    st.error("No se pudo confirmar el registro de la solicitud.")
                else:
                    st.success(
                        "Solicitud enviada. El Super Admin revisará los datos "
                        "antes de crear la cuenta y enviar la invitación."
                    )
                    st.rerun()
            except Exception:
                st.error(
                    "No se pudo enviar la solicitud. Puede existir otra solicitud "
                    "activa para ese correo dentro de la organización."
                )

    st.divider()
    st.subheader("Solicitudes de tu organización")
    try:
        requests = fetch_all_pages(
            supabase.table("user_access_requests")
            .select(
                "id,organization_id,branch_id,full_name,email,"
                "requested_role_id,status,review_note,created_at"
            )
            .eq("organization_id", organization_id)
            .order("created_at", desc=True),
            page_size=500,
        )
        role_by_id = {int(role["id"]): role for role in roles}
        branch_by_id = {int(branch["id"]): branch for branch in branches}
        if not requests:
            st.info("Todavía no has enviado solicitudes para esta organización.")
            return
        rows = []
        status_labels = {
            "pending": "Pendiente de revisión",
            "processing": "En proceso · requiere verificación si queda bloqueada",
            "approved": "Aprobada · invitación enviada",
            "rejected": "Rechazada",
        }
        for request in requests:
            role = role_by_id.get(int(request["requested_role_id"]), {})
            branch = branch_by_id.get(int(request["branch_id"]), {})
            rows.append({
                "Fecha": str(request.get("created_at") or "")[:16].replace("T", " "),
                "Colaborador": request.get("full_name") or "",
                "Correo": request.get("email") or "",
                "Sucursal": branch.get("name") or f"#{request['branch_id']}",
                "Rol": role.get("name") or "—",
                "Estado": status_labels.get(
                    request.get("status"), request.get("status", "—")
                ),
                "Nota del Super Admin": request.get("review_note") or "—",
            })
        st.dataframe(rows, use_container_width=True, hide_index=True)
    except Exception:
        st.error("No se pudo consultar el historial de solicitudes.")


def _auth_user_id(invitation: Any) -> str:
    user = getattr(invitation, "user", None)
    if user is None and isinstance(invitation, dict):
        user = invitation.get("user")
    if isinstance(user, dict):
        return str(user.get("id") or "")
    return str(getattr(user, "id", "") or "")




def _definitive_auth_rejection_status(error: Exception) -> int | None:
    """Return an HTTP 4xx status only when Auth explicitly rejected the request.

    Timeouts, connection failures, 408, 409, 425, and server errors remain
    ambiguous and must keep the access request locked for reconciliation.
    """
    candidates = [
        getattr(error, "status", None),
        getattr(error, "status_code", None),
        getattr(getattr(error, "response", None), "status_code", None),
    ]
    for candidate in candidates:
        try:
            status = int(candidate)
        except (TypeError, ValueError):
            continue
        if 400 <= status < 500 and status not in {408, 409, 425}:
            return status
    return None


def _definitive_auth_email_delivery_rejection(error: Exception) -> int | None:
    """Detect an explicit permanent SMTP rejection returned by Supabase Auth.

    Supabase may wrap a mail-provider rejection in HTTP 500. A permanent SMTP
    5xx response after the exact "could not send email" marker is not a
    transient network outcome: the invitation email was rejected by the
    provider, so it must not leave the request indefinitely in processing.
    """
    response = getattr(error, "response", None)
    candidates = [
        str(error),
        getattr(error, "message", None),
        getattr(error, "error", None),
        getattr(response, "text", None),
        getattr(error, "args", None),
    ]
    message = " ".join(str(value) for value in candidates if value is not None)
    match = re.search(
        r"could not send email.{0,240}?\\b(5\\d{2})\\b",
        message,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return int(match.group(1)) if match else None


def _rollback_invited_user(admin, user_id: str) -> list[str]:
    """Best-effort compensation; return every resource that could not be removed."""
    failures = []
    for table, column in (
        ("user_supermarket_access", "user_id"),
        ("organization_members", "user_id"),
        ("profiles", "id"),
    ):
        try:
            admin.table(table).delete().eq(column, user_id).execute()
        except Exception as error:
            failures.append(f"{table} ({type(error).__name__})")
    try:
        admin.auth.admin.delete_user(user_id)
    except Exception as error:
        failures.append(f"Supabase Auth ({type(error).__name__})")
    return failures


def _reviewer_id(supabase) -> str:
    response = supabase.auth.get_user()
    user = getattr(response, "user", None)
    user_id = str(getattr(user, "id", "") or "")
    if not user_id:
        raise RuntimeError("No se pudo verificar la sesión del Super Admin.")

    profile = (
        supabase.table("profiles")
        .select("role,is_active")
        .eq("id", user_id)
        .limit(1)
        .execute()
        .data or []
    )
    if (
        not profile
        or profile[0].get("role") != "super_admin"
        or profile[0].get("is_active") is not True
    ):
        raise PermissionError(
            "La aprobación de solicitudes está reservada al Super Admin activo."
        )
    return user_id


def _approve_request(
    admin,
    supabase,
    request: dict[str, Any],
    auth_users: list[Any],
    redirect_url: str,
) -> str:
    reviewer_id = _reviewer_id(supabase)
    if request.get("status") != "pending":
        raise ValueError("La solicitud ya no está pendiente y no puede aprobarse.")

    request_id = int(request["id"])
    organization_id = int(request["organization_id"])
    branch_id = int(request["branch_id"])
    role_id = int(request["requested_role_id"])
    email = str(request.get("email") or "").strip().lower()
    full_name = str(request.get("full_name") or "").strip()

    if any(
        str(
            (
                user.get("email", "") if isinstance(user, dict)
                else getattr(user, "email", "")
            ) or ""
        ).strip().casefold() == email.casefold()
        for user in auth_users
    ):
        raise ValueError(
            "Ya existe una cuenta de autenticación con ese correo. "
            "No se creó otra cuenta."
        )

    organization_rows = (
        admin.table("organizations")
        .select("id,is_active")
        .eq("id", organization_id)
        .limit(1)
        .execute()
        .data or []
    )
    branch_rows = (
        admin.table("Supermarkets")
        .select("id,organization_id,is_active")
        .eq("id", branch_id)
        .limit(1)
        .execute()
        .data or []
    )
    role_rows = (
        admin.table("roles")
        .select("id,organization_id,name,slug")
        .eq("id", role_id)
        .limit(1)
        .execute()
        .data or []
    )
    if not organization_rows or organization_rows[0].get("is_active") is not True:
        raise ValueError("La organización de la solicitud ya no está activa.")
    if (
        not branch_rows
        or branch_rows[0].get("is_active") is not True
        or int(branch_rows[0].get("organization_id") or 0) != organization_id
    ):
        raise ValueError("La sucursal ya no está activa en esa organización.")
    if (
        not role_rows
        or int(role_rows[0].get("organization_id") or 0) != organization_id
        or role_rows[0].get("slug") not in ALLOWED_REQUEST_ROLES
    ):
        raise ValueError("El rol solicitado no es válido para esta organización.")

    role = role_rows[0]
    claim = admin.rpc(
        "claim_user_access_request",
        {"p_request_id": request_id},
    ).execute()
    if getattr(claim, "data", None) is not True:
        raise ValueError(
            "La solicitud ya fue reclamada o procesada por otra sesión. "
            "No se enviará otra invitación."
        )

    new_user_id = ""
    invitation_attempted = False
    try:
        # From this point, a network error may have an ambiguous outcome:
        # the provider could have sent the email even if no response arrived.
        # Keep the request locked for manual reconciliation in that case.
        invitation_attempted = True
        invitation = admin.auth.admin.invite_user_by_email(
            email,
            options={
                "data": {"full_name": full_name},
                "redirect_to": redirect_url,
            },
        )
        new_user_id = _auth_user_id(invitation)
        if not new_user_id:
            raise RuntimeError("Supabase no devolvió el ID de la cuenta invitada.")

        admin.table("profiles").insert({
            "id": new_user_id,
            "full_name": full_name,
            "role": role["slug"],
            "is_active": True,
            "supermarket_id": branch_id,
        }).execute()

        admin.table("organization_members").insert({
            "organization_id": organization_id,
            "user_id": new_user_id,
            "role": role["slug"],
            "role_id": role_id,
            "is_active": True,
        }).execute()

        admin.table("user_supermarket_access").insert({
            "user_id": new_user_id,
            "supermarket_id": branch_id,
            "is_active": True,
        }).execute()

        updated = (
            admin.table("user_access_requests")
            .update({
                "status": "approved",
                "reviewed_by": reviewer_id,
                "reviewed_at": datetime.now(timezone.utc).isoformat(),
                "review_note": "Aprobada. Invitación enviada por correo.",
                "processed_auth_user_id": new_user_id,
            })
            .eq("id", request_id)
            .eq("status", "processing")
            .select("id")
            .execute()
            .data or []
        )
        if not updated:
            raise RuntimeError(
                "La solicitud dejó de estar pendiente; se revirtió la cuenta creada."
            )
        return new_user_id
    except Exception as error:
        if new_user_id:
            rollback_failures = _rollback_invited_user(admin, new_user_id)
            if rollback_failures:
                raise RuntimeError(
                    "La aprobación falló y la reversión quedó incompleta. "
                    "La solicitud permanece bloqueada en processing. "
                    "Requiere revisión manual de: "
                    + ", ".join(rollback_failures)
                    + ". No reenvíes la invitación hasta verificar la cuenta."
                ) from error
        definitive_status = (
            _definitive_auth_rejection_status(error)
            if invitation_attempted and not new_user_id
            else None
        )
        smtp_rejection_status = (
            _definitive_auth_email_delivery_rejection(error)
            if invitation_attempted and not new_user_id
            else None
        )
        if (
            not invitation_attempted
            or definitive_status is not None
            or smtp_rejection_status is not None
        ):
            try:
                if definitive_status is not None:
                    review_note = (
                        f"Supabase Auth rechazó la invitación (HTTP {definitive_status}). "
                        "No se creó una cuenta ni se confirmó el envío del correo."
                    )
                elif smtp_rejection_status is not None:
                    review_note = (
                        "El proveedor de correo rechazó la invitación "
                        f"(SMTP {smtp_rejection_status}). Corrige la configuración "
                        "del proveedor antes de volver a aprobarla."
                    )
                else:
                    review_note = None
                update = {"status": "pending"}
                if review_note is not None:
                    update["review_note"] = review_note
                admin.table("user_access_requests").update(
                    update
                ).eq("id", request_id).eq("status", "processing").execute()
            except Exception as release_error:
                raise RuntimeError(
                    "La aprobación falló y no se pudo liberar la reserva "
                    "de la solicitud. Requiere revisión manual."
                ) from release_error
            if definitive_status is not None:
                raise RuntimeError(
                    f"Supabase Auth rechazó la invitación (HTTP {definitive_status}). "
                    "No se creó una cuenta ni se confirmó el envío del correo. "
                    "La solicitud volvió a pendientes; corrige la causa antes "
                    "de volver a aprobarla."
                ) from error
            if smtp_rejection_status is not None:
                raise RuntimeError(
                    "El proveedor de correo rechazó la invitación "
                    f"(SMTP {smtp_rejection_status}). La solicitud volvió a "
                    "pendientes; corrige la configuración del correo antes "
                    "de volver a aprobarla."
                ) from error
        else:
            raise RuntimeError(
                "El resultado de la invitación es ambiguo: no se pudo confirmar "
                "si Supabase Auth creó la cuenta o envió el correo. La solicitud "
                "permanece en processing para evitar duplicados. Verifica Auth "
                "y los accesos antes de resolverla manualmente."
            ) from error
        raise


def _reject_request(admin, supabase, request_id: int, review_note: str = "") -> bool:
    """Reject one pending request after verifying the active Super Admin session."""
    reviewer_id = _reviewer_id(supabase)
    updated = (
        admin.table("user_access_requests")
        .update({
            "status": "rejected",
            "reviewed_by": reviewer_id,
            "reviewed_at": datetime.now(timezone.utc).isoformat(),
            "review_note": str(review_note or "").strip() or "Solicitud rechazada.",
        })
        .eq("id", int(request_id))
        .eq("status", "pending")
        .select("id")
        .execute()
        .data or []
    )
    return bool(updated)


def load_pending_access_requests(admin) -> list[dict[str, Any]]:
    """Load every pending/processing request for the Super Admin inbox."""
    return fetch_all_pages(
        admin.table("user_access_requests")
        .select(
            "id, status, email, organization_id, branch_id, "
            "requested_role_id, full_name, created_at"
        )
        .in_("status", ["pending", "processing"])
        .order("created_at")
        .order("id"),
        page_size=1000,
    )


def render_admin_access_requests(
    admin,
    supabase,
    auth_users: list[Any],
    redirect_url: str,
    show_error: Callable[[Exception, str], None],
) -> None:
    """Super Admin-only approval inbox. Uses the service-role client."""
    try:
        _reviewer_id(supabase)
    except Exception as error:
        show_error(error, "Acceso denegado al buzón de solicitudes")
        return

    st.subheader("Solicitudes de acceso de organizaciones")
    st.caption(
        "Revisa las solicitudes enviadas por Owners. Solo al aprobar se crea "
        "la cuenta de Auth, el perfil, la membresía y el acceso a la sucursal."
    )
    try:
        requests = load_pending_access_requests(admin)
    except Exception as error:
        show_error(error, "No se pudieron cargar las solicitudes de acceso")
        return

    if not requests:
        st.success("No hay solicitudes pendientes.")
        return

    for request in requests:
        request_id = int(request["id"])
        if request.get("status") == "processing":
            with st.container(border=True):
                st.warning(
                    f"Solicitud #{request_id} de {request.get('email') or 'correo desconocido'} "
                    "está en proceso y no admite otra aprobación."
                )
                st.caption(
                    "Verifica Supabase Auth, el perfil, la membresía y el acceso a la sucursal. "
                    "No reenvíes la invitación mientras no confirmes si el correo anterior salió "
                    "y si la cuenta ya existe."
                )
                st.markdown("**Recuperación segura de esta solicitud**")
                st.caption(
                    "Esta acción solo devuelve la solicitud a pendientes si Supabase "
                    "confirma que no existe una cuenta Auth con ese correo. No crea "
                    "usuarios ni envía invitaciones."
                )
                with st.form(f"pri_recover_access_request_form_{request_id}"):
                    recover = st.form_submit_button(
                        f"Recuperar solicitud #{request_id}",
                        type="primary",
                        use_container_width=True,
                    )
                if recover:
                    try:
                        recovered = admin.rpc(
                            "reopen_user_access_request_if_no_auth_user",
                            {"p_request_id": request_id},
                        ).execute()
                        if getattr(recovered, "data", None) is True:
                            st.success(
                                "Verificación completada: no existe una cuenta Auth. "
                                "La solicitud volvió a pendientes y puede revisarse otra vez."
                            )
                            st.rerun()
                        else:
                            st.warning(
                                "La solicitud sigue bloqueada: existe una cuenta Auth "
                                "o su estado cambió. No se modificó la solicitud."
                            )
                    except Exception as error:
                        show_error(
                            error,
                            f"No se pudo recuperar la solicitud #{request_id}",
                        )
            continue
        organization_id = int(request["organization_id"])
        branch_id = int(request["branch_id"])
        role_id = int(request["requested_role_id"])
        try:
            organization = (
                admin.table("organizations")
                .select("name")
                .eq("id", organization_id)
                .limit(1)
                .execute()
                .data or [{}]
            )[0]
            branch = (
                admin.table("Supermarkets")
                .select("name")
                .eq("id", branch_id)
                .limit(1)
                .execute()
                .data or [{}]
            )[0]
            role = (
                admin.table("roles")
                .select("name,slug")
                .eq("id", role_id)
                .limit(1)
                .execute()
                .data or [{}]
            )[0]
        except Exception as error:
            show_error(error, f"No se pudo cargar la solicitud #{request_id}")
            continue

        with st.container(border=True):
            st.markdown(
                f"**{request.get('full_name') or 'Sin nombre'}** · "
                f"{request.get('email') or 'Sin correo'}"
            )
            st.caption(
                f"Organización: {organization.get('name') or organization_id} · "
                f"Sucursal: {branch.get('name') or branch_id} · "
                f"Rol: {role.get('name') or role.get('slug') or role_id}"
            )
            st.caption(
                f"Solicitada: {str(request.get('created_at') or '')[:16].replace('T', ' ')}"
            )
            with st.form(f"pri_admin_review_request_{request_id}"):
                review_note = st.text_input(
                    "Nota de revisión (opcional)",
                    key=f"pri_admin_request_note_{request_id}",
                    max_chars=500,
                )
                approve_col, reject_col = st.columns(2)
                with approve_col:
                    approve = st.form_submit_button(
                        "Aprobar y enviar invitación",
                        use_container_width=True,
                    )
                with reject_col:
                    reject = st.form_submit_button(
                        "Rechazar solicitud",
                        use_container_width=True,
                    )

            if approve:
                try:
                    _approve_request(
                        admin,
                        supabase,
                        request,
                        auth_users,
                        redirect_url,
                    )
                    st.success(
                        f"Solicitud #{request_id} aprobada. "
                        "La invitación fue enviada y los accesos quedaron configurados."
                    )
                    st.rerun()
                except Exception as error:
                    show_error(
                        error,
                        f"No se pudo aprobar la solicitud #{request_id}. "
                        "Si ya se envió un correo, verifica primero el estado de la cuenta "
                        "en Auth antes de reenviar. Si la reversión quedó incompleta, "
                        "requiere revisión manual.",
                    )
            elif reject:
                try:
                    updated = _reject_request(
                        admin, supabase, request_id, review_note
                    )
                    if not updated:
                        st.warning("La solicitud ya fue procesada por otra sesión.")
                    else:
                        st.success(f"Solicitud #{request_id} rechazada.")
                        st.rerun()
                except Exception as error:
                    show_error(error, f"No se pudo rechazar la solicitud #{request_id}")
