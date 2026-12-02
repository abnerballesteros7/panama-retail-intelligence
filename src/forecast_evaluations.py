"""Read-only dashboard for tenant-scoped experimental forecast evaluations."""
from __future__ import annotations

from math import isfinite
from typing import Any

import pandas as pd
import streamlit as st

from src.pri_ai_core.capabilities import execute_capability
from src.pri_ai_core.security import AuthorizationError, has_permission


PERMISSION = "intelligence.evaluations.read"
CAPABILITY = "read_forecast_evaluation_artifacts"


def authorized_evaluation_branches(
    principal: dict[str, Any],
    selected_branches: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return only active selected branches with the exact evaluation-read grant."""
    if not isinstance(principal, dict) or principal.get("is_super_admin") is True:
        return []
    allowed = []
    for branch in selected_branches:
        if not isinstance(branch, dict) or branch.get("is_active") is not True:
            continue
        branch_id = branch.get("id")
        if isinstance(branch_id, bool) or not isinstance(branch_id, int) or branch_id <= 0:
            continue
        if has_permission(principal, PERMISSION, branch_id=branch_id):
            allowed.append(branch)
    return allowed


def load_forecast_evaluations(
    supabase: Any,
    principal: dict[str, Any],
    *,
    branch_id: int,
    limit: int = 50,
) -> dict[str, Any]:
    """Read artifacts through the same re-authenticating capability used by PRI AI."""
    if isinstance(branch_id, bool) or not isinstance(branch_id, int) or branch_id <= 0:
        raise ValueError("branch_id debe ser un entero positivo.")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
        raise ValueError("limit debe estar entre 1 y 50.")
    if principal.get("is_super_admin") is True or not has_permission(
        principal, PERMISSION, branch_id=branch_id
    ):
        raise AuthorizationError(
            "No tienes permiso para consultar evaluaciones en esta sucursal."
        )
    result = execute_capability(
        supabase,
        CAPABILITY,
        {"branch_id": branch_id, "limit": limit},
    )
    if not isinstance(result, dict):
        raise RuntimeError("La capacidad devolvió una respuesta no válida.")
    return result


def _ratio_percent(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "—"
    if not isfinite(value):
        return "—"
    return f"{value * 100:.2f}%"


def evaluation_table_rows(
    evaluations: list[dict[str, Any]],
    *,
    branch_id: int,
) -> list[dict[str, Any]]:
    """Flatten a capability response and reject any row outside the requested branch."""
    if not isinstance(evaluations, list):
        return []
    result = []
    for item in evaluations:
        if not isinstance(item, dict) or item.get("supermarket_id") != branch_id:
            continue
        metrics = item.get("metrics")
        if not isinstance(metrics, dict):
            metrics = {}
        result.append({
            "ID": item.get("id"),
            "Producto ID": item.get("product_id"),
            "Modelo": item.get("selected_model") or "—",
            "Horizonte (días)": item.get("horizon_days"),
            "MAE": metrics.get("mae"),
            "WAPE": _ratio_percent(metrics.get("wape")),
            "Sesgo (unid./día)": metrics.get("bias_units_per_day"),
            "Sesgo (%)": _ratio_percent(metrics.get("bias_pct")),
            "Observaciones": metrics.get("observations"),
            "Procedencia": item.get("provenance_status") or "unknown",
            "Creado": item.get("created_at") or "—",
        })
    return result


def _render_artifact_details(artifact: dict[str, Any]) -> None:
    st.caption(
        "Las huellas identifican el contenido almacenado; no certifican "
        "que la fuente POS/ERP sea auténtica ni que el pronóstico sea preciso."
    )
    st.json({
        "artifact_schema": artifact.get("artifact_schema"),
        "dataset_fingerprint": artifact.get("dataset_fingerprint"),
        "evaluation_fingerprint": artifact.get("evaluation_fingerprint"),
        "result_fingerprint": artifact.get("result_fingerprint"),
        "artifact_fingerprint": artifact.get("artifact_fingerprint"),
        "provenance_status": artifact.get("provenance_status"),
        "identifier_trust": artifact.get("identifier_trust"),
        "source_revision": artifact.get("source_revision"),
        "dependency_lock_sha256": artifact.get("dependency_lock_sha256"),
        "runtime_python": artifact.get("runtime_python"),
        "container_image_digest": artifact.get("container_image_digest"),
    })


def render_forecast_evaluations_page(
    supabase: Any,
    principal: dict[str, Any],
    selected_branches: list[dict[str, Any]],
) -> None:
    """Render the authorized, immutable evaluation history without triggering writes."""
    st.subheader("Evaluaciones de pronósticos")
    st.caption(
        "Historial de evaluaciones experimentales guardadas por sucursal. "
        "Esta pantalla es de solo lectura y no ejecuta pronósticos."
    )
    st.warning(
        "Los resultados son experimentales. No deben usarse por sí solos "
        "para compras, reposición ni decisiones comerciales automáticas."
    )

    branches = authorized_evaluation_branches(principal, selected_branches)
    if not branches:
        st.info(
            "No tienes sucursales seleccionadas con el permiso "
            "intelligence.evaluations.read."
        )
        return

    branch_by_label = {
        f"{item.get('name') or 'Sucursal'} · #{item['id']}": item
        for item in branches
    }
    labels = list(branch_by_label)
    selected_label = (
        labels[0]
        if len(labels) == 1
        else st.selectbox(
            "Sucursal",
            labels,
            key="pri_forecast_evaluations_branch",
        )
    )
    selected_branch = branch_by_label[selected_label]
    branch_id = int(selected_branch["id"])

    try:
        result = load_forecast_evaluations(
            supabase,
            principal,
            branch_id=branch_id,
            limit=50,
        )
    except AuthorizationError as error:
        st.error(str(error))
        return
    except Exception:
        st.error(
            "No se pudieron consultar las evaluaciones. "
            "La pantalla no mostrará datos fuera de los permisos verificados."
        )
        return

    evaluations = result.get("evaluations", [])
    if not isinstance(evaluations, list):
        st.error("La respuesta de evaluaciones no tiene un formato válido.")
        return
    if result.get("status") != "found" or not evaluations:
        st.info(
            "Todavía no hay evaluaciones persistidas para esta sucursal. "
            "PRI no generará registros ficticios ni ejecutará un pronóstico "
            "sin que las evidencias requeridas estén completas."
        )
        return

    rows = evaluation_table_rows(evaluations, branch_id=branch_id)
    if not rows:
        st.info("No hay evaluaciones válidas para mostrar en esta sucursal.")
        return

    total = len(rows)
    latest = rows[0].get("Creado") or "—"
    first, second, third = st.columns(3)
    first.metric("Evaluaciones recientes", total)
    second.metric("Sucursal", selected_branch.get("name") or f"#{branch_id}")
    third.metric("Última evaluación", str(latest)[:10])

    st.dataframe(
        pd.DataFrame(rows),
        use_container_width=True,
        hide_index=True,
    )
    csv_data = pd.DataFrame(rows).to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        "Descargar historial visible (CSV)",
        data=csv_data,
        file_name=f"pri_evaluaciones_sucursal_{branch_id}.csv",
        mime="text/csv",
        use_container_width=True,
    )

    for artifact in evaluations:
        if not isinstance(artifact, dict) or artifact.get("supermarket_id") != branch_id:
            continue
        artifact_id = artifact.get("id")
        with st.expander(
            f"Detalle de evaluación #{artifact_id} · "
            f"Producto #{artifact.get('product_id')} · "
            f"{artifact.get('selected_model') or 'Modelo no identificado'}"
        ):
            metrics = artifact.get("metrics")
            if isinstance(metrics, dict):
                st.json(metrics)
            _render_artifact_details(artifact)

    st.caption(
        "Fuente: public.intelligence_evaluation_artifacts · "
        "consulta autenticada · RLS · permiso intelligence.evaluations.read · "
        "máximo 50 registros recientes."
    )
