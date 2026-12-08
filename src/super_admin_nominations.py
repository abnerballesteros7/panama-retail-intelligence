"""Owner nominations for the global Super Admin role.

The Owner can nominate a person, but cannot grant global privileges. The
active Super Admin review flow is the only path that can approve a nomination.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import streamlit as st

from src.db_pagination import fetch_all_pages
from src.user_access_requests import _reviewer_id, _auth_user_id, valid_email


def render_owner_super_admin_nominations(supabase, principal: dict[str, Any]) -> None:
    """Let an Owner nominate a candidate from an organization they manage."""
    if str(principal.get("platform_role") or "").strip().lower() != "owner":
        return
    organizations = [
        org for org in principal.get("organizations", [])
        if isinstance(org, dict) and org.get("is_active") is True
        and org.get("id") is not None
    ]
    from src.pri_ai_core.security import has_permission
    organizations = [
        org for org in organizations
        if has_permission(principal, "organization.manage", organization_id=org["id"])
    ]
    if not organizations:
        return

    st.divider()
    st.subheader("Proponer un Super Admin de PRI")
    st.caption(
        "Puedes proponer a una persona para el equipo global de PRI. "
        "La propuesta no concede permisos: un Super Admin activo debe revisarla y aprobarla."
    )
    labels = {f"{o.get('name') or 'Organización'} · #{o['id']}": int(o["id"]) for o in organizations}
    with st.form("pri_owner_super_admin_nomination_form"):
        org_label = st.selectbox("Organización que presenta la propuesta", list(labels))
        full_name = st.text_input("Nombre completo del candidato", max_chars=120)
        email = st.text_input("Correo del candidato", max_chars=254)
        submitted = st.form_submit_button("Enviar propuesta al Super Admin", use_container_width=True)
    if submitted:
        name = str(full_name or "").strip()
        address = str(email or "").strip().lower()
        if len(name) < 2:
            st.error("Escribe el nombre completo del candidato.")
        elif not valid_email(address):
            st.error("Escribe un correo electrónico válido.")
        else:
            try:
                result = supabase.table("super_admin_nominations").insert({
                    "organization_id": labels[org_label],
                    "full_name": name,
                    "email": address,
                }).execute()
                if result.data:
                    st.success("Propuesta enviada. No se concedió ningún permiso.")
                    st.rerun()
                st.error("No se pudo confirmar el registro de la propuesta.")
            except Exception:
                st.error(
                    "No se pudo registrar la propuesta. Puede existir otra propuesta "
                    "activa para ese correo o faltar autorización de Owner."
                )

    st.subheader("Propuestas enviadas por tu cuenta")
    try:
        rows = fetch_all_pages(
            supabase.table("super_admin_nominations")
            .select("id,full_name,email,status,review_note,created_at")
            .order("created_at", desc=True),
            page_size=200,
        )
        if not rows:
            st.info("Todavía no has enviado propuestas.")
            return
        status_labels = {
            "pending": "Pendiente de revisión",
            "processing": "En revisión · requiere verificación",
            "approved": "Aprobada",
            "rejected": "Rechazada",
        }
        st.dataframe([{
            "Fecha": str(r.get("created_at") or "")[:16].replace("T", " "),
            "Candidato": r.get("full_name") or "",
            "Correo": r.get("email") or "",
            "Estado": status_labels.get(r.get("status"), r.get("status") or "—"),
            "Nota": r.get("review_note") or "—",
        } for r in rows], use_container_width=True, hide_index=True)
    except Exception:
        st.error("No se pudo consultar el historial de propuestas.")


def _find_auth_user(auth_users: list[Any], email: str):
    target = email.strip().casefold()
    for user in auth_users:
        value = user.get("email", "") if isinstance(user, dict) else getattr(user, "email", "")
        if str(value or "").strip().casefold() == target:
            return user
    return None


def load_pending_super_admin_nominations(admin) -> list[dict[str, Any]]:
    return fetch_all_pages(
        admin.table("super_admin_nominations")
        .select("id,organization_id,requested_by,full_name,email,status,created_at")
        .in_("status", ["pending", "processing"])
        .order("created_at"),
        page_size=500,
    )


def _approve_super_admin_nomination(admin, supabase, nomination: dict[str, Any],
                                    auth_users: list[Any], redirect_url: str) -> str:
    reviewer_id = _reviewer_id(supabase)
    if nomination.get("status") != "pending":
        raise ValueError("La propuesta ya no está pendiente.")
    nomination_id = int(nomination["id"])
    email = str(nomination.get("email") or "").strip().lower()
    full_name = str(nomination.get("full_name") or "").strip()
    if not valid_email(email) or len(full_name) < 2:
        raise ValueError("Los datos de la propuesta no son válidos.")

    auth_user = _find_auth_user(auth_users, email)
    existing_candidate_id = ""
    existing_profile_needs_creation = False
    if auth_user is not None:
        existing_candidate_id = str(
            auth_user.get("id") if isinstance(auth_user, dict)
            else getattr(auth_user, "id", "")
        )
        if not existing_candidate_id:
            raise ValueError("No se pudo identificar la cuenta Auth existente.")
        existing_profiles = admin.table("profiles").select(
            "id,role,is_active"
        ).eq("id", existing_candidate_id).limit(1).execute().data or []
        if not existing_profiles:
            # The Auth identity may be a previously invited candidate whose
            # profile was never created; approval can safely create it now.
            existing_profile_needs_creation = True
        elif existing_profiles[0].get("is_active") is not True:
            raise ValueError("La cuenta existente tiene un perfil inactivo en PRI.")
        elif existing_profiles[0].get("role") == "super_admin":
            raise ValueError("Esta persona ya tiene el rol Super Admin.")

    claim = admin.rpc(
        "claim_super_admin_nomination", {"p_nomination_id": nomination_id}
    ).execute()
    if getattr(claim, "data", None) is not True:
        raise ValueError("La propuesta ya fue reclamada o procesada por otra sesión.")

    created_auth_id = ""
    candidate_id = existing_candidate_id
    create_profile = auth_user is None or existing_profile_needs_creation
    if auth_user is None:
        try:
            invitation = admin.auth.admin.invite_user_by_email(
                email,
                options={"data": {"full_name": full_name}, "redirect_to": redirect_url},
            )
            created_auth_id = _auth_user_id(invitation)
            if not created_auth_id:
                raise RuntimeError("Supabase Auth no devolvió el ID de la cuenta invitada.")
            candidate_id = created_auth_id
        except Exception as error:
            # Auth may have created the account even when the network response
            # was lost. Keep the nomination locked for explicit reconciliation.
            raise RuntimeError(
                "No se pudo confirmar el resultado de la invitación. La propuesta "
                "permanece en proceso para evitar duplicados; verifica Supabase Auth "
                "antes de recuperarla."
            ) from error

    try:
        finalized = admin.rpc(
            "finalize_super_admin_nomination",
            {
                "p_nomination_id": nomination_id,
                "p_candidate_id": candidate_id,
                "p_reviewed_by": reviewer_id,
                "p_create_profile": create_profile,
                "p_full_name": full_name,
            },
        ).execute()
        if getattr(finalized, "data", None) is not True:
            raise RuntimeError("La base de datos no confirmó el nombramiento.")
        return candidate_id
    except Exception as error:
        # Resolve a lost response by reading the durable decision before any
        # compensation. The database RPC changes profile + nomination atomically.
        try:
            state = admin.table("super_admin_nominations").select(
                "status,processed_auth_user_id"
            ).eq("id", nomination_id).limit(1).execute().data or []
        except Exception as lookup_error:
            raise RuntimeError(
                "No se pudo confirmar el resultado final. No se eliminó la cuenta "
                "ni se reenvió la invitación; requiere reconciliación manual."
            ) from lookup_error

        if (
            state
            and state[0].get("status") == "approved"
            and str(state[0].get("processed_auth_user_id") or "") == candidate_id
        ):
            return candidate_id

        if created_auth_id:
            try:
                admin.auth.admin.delete_user(created_auth_id)
            except Exception as cleanup_error:
                raise RuntimeError(
                    "La aprobación no se confirmó y no se pudo limpiar la cuenta "
                    "Auth creada. La propuesta requiere reconciliación manual."
                ) from cleanup_error
        raise RuntimeError(
            "No se pudo finalizar el nombramiento. No se concedieron permisos "
            "en PRI y la propuesta requiere revisión."
        ) from error


def _reject_super_admin_nomination(admin, supabase, nomination_id: int, note: str = "") -> bool:
    reviewer_id = _reviewer_id(supabase)
    updated = admin.table("super_admin_nominations").update({
        "status": "rejected",
        "reviewed_by": reviewer_id,
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "review_note": str(note or "").strip() or "Propuesta rechazada por el Super Admin.",
    }).eq("id", int(nomination_id)).eq("status", "pending").select("id").execute().data or []
    return bool(updated)


def render_admin_super_admin_nominations(admin, supabase, auth_users: list[Any],
                                         redirect_url: str, show_error) -> None:
    try:
        _reviewer_id(supabase)
    except Exception as error:
        show_error(error, "Acceso denegado a nombramientos globales")
        return
    st.subheader("Nombramientos de Super Admin")
    st.caption(
        "Solo un Super Admin activo puede aprobar. La aprobación concede el rol global "
        "y queda registrada en el historial de auditoría."
    )
    try:
        nominations = load_pending_super_admin_nominations(admin)
    except Exception as error:
        show_error(error, "No se pudieron cargar las propuestas")
        return
    if not nominations:
        st.success("No hay propuestas pendientes.")
    for item in nominations:
        nomination_id = int(item["id"])
        with st.container(border=True):
            st.markdown(f"**{item.get('full_name') or 'Candidato'}** · {item.get('email') or ''}")
            st.caption(f"Propuesta #{nomination_id} · Organización #{item.get('organization_id')} · {item.get('created_at') or ''}")
            if item.get("status") == "processing":
                st.warning(
                    "Esta propuesta quedó en proceso. PRI puede comprobar si Supabase Auth "
                    "creó la cuenta; solo la devuelve a pendientes si confirma que no existe."
                )
                if st.button(
                    "Verificar y recuperar propuesta",
                    key=f"pri_sa_nom_recover_{nomination_id}",
                    use_container_width=True,
                ):
                    try:
                        recovered = admin.rpc(
                            "reopen_super_admin_nomination_if_no_auth_user",
                            {"p_nomination_id": nomination_id},
                        ).execute()
                        if getattr(recovered, "data", None) is True:
                            st.success("Verificación completada. La propuesta volvió a pendientes.")
                            st.rerun()
                        st.warning(
                            "Supabase Auth ya tiene una cuenta con ese correo, o la propuesta "
                            "cambió de estado. No se reenvió ninguna invitación."
                        )
                    except Exception as error:
                        show_error(error, "No se pudo verificar la recuperación")
                continue
            left, right = st.columns(2)
            with left:
                if st.button("Aprobar nombramiento", key=f"pri_sa_nom_approve_{nomination_id}", type="primary", use_container_width=True):
                    try:
                        user_id = _approve_super_admin_nomination(admin, supabase, item, auth_users, redirect_url)
                        st.success(f"Nombramiento aprobado. ID de cuenta: {user_id}")
                        st.rerun()
                    except Exception as error:
                        show_error(error, "No se pudo aprobar el nombramiento")
            with right:
                with st.form(f"pri_sa_nom_reject_form_{nomination_id}"):
                    note = st.text_input("Motivo (opcional)", key=f"pri_sa_nom_reject_note_{nomination_id}")
                    reject = st.form_submit_button("Rechazar propuesta", use_container_width=True)
                if reject:
                    try:
                        if _reject_super_admin_nomination(admin, supabase, nomination_id, note):
                            st.success("Propuesta rechazada.")
                            st.rerun()
                        st.warning("La propuesta ya no está pendiente.")
                    except Exception as error:
                        show_error(error, "No se pudo rechazar la propuesta")

    st.divider()
    st.subheader("Historial de auditoría")
    try:
        events = fetch_all_pages(
            admin.table("super_admin_nomination_events")
            .select("id,nomination_id,actor_id,event_type,old_status,new_status,details,created_at")
            .order("created_at", desc=True),
            page_size=200,
        )
        if events:
            event_labels = {
                "submitted": "Propuesta enviada",
                "approved": "Nombramiento aprobado",
                "rejected": "Propuesta rechazada",
            }
            st.dataframe([{
                "Fecha": str(event.get("created_at") or "")[:16].replace("T", " "),
                "Propuesta": event.get("nomination_id"),
                "Evento": event_labels.get(event.get("event_type"), event.get("event_type")),
                "Actor": event.get("actor_id") or "—",
                "Detalle": event.get("details") or "—",
            } for event in events], use_container_width=True, hide_index=True)
        else:
            st.info("Todavía no hay eventos de auditoría.")
    except Exception as error:
        show_error(error, "No se pudo cargar el historial de auditoría")
