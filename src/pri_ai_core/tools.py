"""PRI AI Tools Engine.

A closed, allowlisted execution layer. The model may request only registered
tools; it cannot submit SQL, table names, Python, or arbitrary functions.
Every execution resolves a fresh authenticated principal before dispatch.

The registry exposes identity/scope metadata tools and permission-scoped,
read-only role-permission and daily-sales queries. No write operations or
arbitrary SQL are allowed.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from src.db_pagination import PaginationLimitExceeded, fetch_all_pages

from .capabilities import execute_capability
from src.pri_intelligence.sales_evidence import load_daily_sales_coverage_evidence

from .security import (
    AuthorizationError,
    get_current_principal,
    has_permission,
    require_permission,
    require_super_admin,
)


class ToolExecutionError(RuntimeError):
    """Raised when a requested PRI AI tool cannot be safely executed."""


MAX_ARGUMENT_KEYS = 8


def _validate_arguments(arguments: Any) -> dict:
    if arguments is None:
        return {}
    if not isinstance(arguments, dict):
        raise ToolExecutionError("Los argumentos de la herramienta no son válidos.")
    if len(arguments) > MAX_ARGUMENT_KEYS:
        raise ToolExecutionError("La herramienta recibió demasiados argumentos.")
    if any(not isinstance(key, str) for key in arguments):
        raise ToolExecutionError("Los nombres de argumentos deben ser texto.")
    return dict(arguments)


def _reject_unknown_arguments(arguments: dict, allowed: set[str]) -> None:
    unknown = set(arguments) - allowed
    if unknown:
        raise ToolExecutionError(
            "Argumentos no permitidos: " + ", ".join(sorted(unknown))
        )


def _parse_positive_id(value: Any, argument_name: str) -> int:
    """Accept a positive integer or digit-only string, never bool or float."""
    if isinstance(value, bool):
        raise ToolExecutionError(f"{argument_name} debe ser un ID positivo.")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str) and value.strip().isdigit():
        parsed = int(value.strip())
    else:
        raise ToolExecutionError(f"{argument_name} debe ser un ID positivo.")
    if parsed <= 0:
        raise ToolExecutionError(f"{argument_name} debe ser un ID positivo.")
    return parsed


def _list_organizations(principal: dict, arguments: dict) -> dict:
    _reject_unknown_arguments(arguments, set())
    organizations = [
        {
            "id": item["id"],
            "name": item.get("name") or f"Organización {item['id']}",
            "active": item.get("is_active") is True,
        }
        for item in principal.get("organizations", [])
        if isinstance(item, dict) and item.get("id") is not None
    ]
    return {"organizations": organizations, "count": len(organizations)}


def _list_branches(principal: dict, arguments: dict) -> dict:
    _reject_unknown_arguments(arguments, {"organization_id"})
    requested_org_id = arguments.get("organization_id")
    if requested_org_id is not None:
        requested_org_id = _parse_positive_id(
            requested_org_id, "organization_id"
        )

    visible_org_ids = {
        str(item.get("id"))
        for item in principal.get("organizations", [])
        if isinstance(item, dict) and item.get("id") is not None
    }
    if (
        requested_org_id is not None
        and str(requested_org_id) not in visible_org_ids
    ):
        raise AuthorizationError(
            "No tienes acceso a las sucursales de esa organización."
        )

    branches = []
    for item in principal.get("branches", []):
        if not isinstance(item, dict) or item.get("id") is None:
            continue
        if (
            requested_org_id is not None
            and str(item.get("organization_id")) != str(requested_org_id)
        ):
            continue
        branches.append({
            "id": item["id"],
            "name": item.get("name") or f"Sucursal {item['id']}",
            "organization_id": item.get("organization_id"),
            "active": item.get("is_active") is True,
        })
    return {"branches": branches, "count": len(branches)}


def _get_my_permissions(principal: dict, arguments: dict) -> dict:
    _reject_unknown_arguments(arguments, set())
    return {
        "platform_role": principal.get("platform_role"),
        "organization_roles": principal.get("organization_roles", []),
        "is_super_admin": principal.get("is_super_admin") is True,
        "by_organization": principal.get("permissions_by_organization", {}),
        "by_branch": principal.get("permissions_by_branch", {}),
    }


def _get_access_summary(principal: dict, arguments: dict) -> dict:
    _reject_unknown_arguments(arguments, set())
    organizations = [
        item for item in principal.get("organizations", [])
        if isinstance(item, dict)
    ]
    branches = [
        item for item in principal.get("branches", [])
        if isinstance(item, dict)
    ]
    return {
        "platform_role": principal.get("platform_role"),
        "role_label": principal.get("role_label"),
        "organization_roles": principal.get("organization_roles", []),
        "global_scope": principal.get("is_super_admin") is True,
        "organization_count": len(organizations),
        "active_organization_count": sum(
            item.get("is_active") is True for item in organizations
        ),
        "branch_count": len(branches),
        "active_branch_count": sum(
            item.get("is_active") is True for item in branches
        ),
    }


def _get_branch_permissions(principal: dict, arguments: dict) -> dict:
    _reject_unknown_arguments(arguments, {"branch_id"})
    if "branch_id" not in arguments:
        raise ToolExecutionError("Debes indicar branch_id.")

    branch_id = _parse_positive_id(arguments["branch_id"], "branch_id")
    branch = next(
        (
            item for item in principal.get("branches", [])
            if isinstance(item, dict)
            and str(item.get("id")) == str(branch_id)
        ),
        None,
    )
    if branch is None:
        raise AuthorizationError(
            "No tienes acceso a esa sucursal o no está disponible."
        )

    organization = next(
        (
            item for item in principal.get("organizations", [])
            if isinstance(item, dict)
            and str(item.get("id")) == str(branch.get("organization_id"))
        ),
        None,
    )
    permissions = principal.get("permissions_by_branch", {})
    return {
        "branch_id": branch_id,
        "branch_name": branch.get("name") or f"Sucursal {branch_id}",
        "organization_id": branch.get("organization_id"),
        "organization_name": (
            organization.get("name") if organization else None
        ),
        "permissions": permissions.get(str(branch_id), []),
    }


def _get_role_permissions(supabase, principal: dict, arguments: dict) -> dict:
    """Read a role's assigned permissions only inside the caller's visible orgs."""
    _reject_unknown_arguments(arguments, {"role_slug", "organization_id"})

    role_slug = arguments.get("role_slug")
    if not isinstance(role_slug, str):
        raise ToolExecutionError("Debes indicar role_slug.")
    role_slug = role_slug.strip().lower()
    allowed_role_slugs = {"owner", "manager", "analyst", "employee"}
    if role_slug not in allowed_role_slugs:
        raise ToolExecutionError(
            "role_slug debe ser owner, manager, analyst o employee."
        )

    visible_organizations = [
        item for item in principal.get("organizations", [])
        if isinstance(item, dict) and item.get("id") is not None
    ]
    visible_org_ids = {str(item["id"]) for item in visible_organizations}

    requested_org_id = arguments.get("organization_id")
    if requested_org_id is not None:
        requested_org_id = _parse_positive_id(
            requested_org_id, "organization_id"
        )
        if str(requested_org_id) not in visible_org_ids:
            raise AuthorizationError(
                "No tienes acceso a los roles de esa organización."
            )
        organization_ids = [requested_org_id]
    else:
        organization_ids = [item["id"] for item in visible_organizations]

    if not organization_ids:
        return {"role_slug": role_slug, "roles": [], "count": 0}

    try:
        roles = fetch_all_pages(
            supabase.table("roles")
            .select("id, organization_id, name, slug")
            .in_("organization_id", organization_ids)
            .eq("slug", role_slug)
            .order("id"),
            page_size=1000,
        )
        if not isinstance(roles, list):
            raise ToolExecutionError(
                "Supabase devolvió una lista de roles no válida."
            )

        # Defense in depth: never trust a row outside the principal's scope,
        # even if a future RLS policy is accidentally broadened.
        roles = [
            role for role in roles
            if isinstance(role, dict)
            and str(role.get("organization_id")) in visible_org_ids
            and role.get("id") is not None
        ]
        if not roles:
            return {"role_slug": role_slug, "roles": [], "count": 0}

        role_ids = [role["id"] for role in roles]
        assignments = fetch_all_pages(
            supabase.table("role_permissions")
            .select("role_id, permission_id")
            .in_("role_id", role_ids)
            .order("role_id")
            .order("permission_id"),
            page_size=1000,
        )
        if not isinstance(assignments, list):
            raise ToolExecutionError(
                "Supabase devolvió asignaciones de permisos no válidas."
            )

        permission_ids = sorted({
            row.get("permission_id")
            for row in assignments
            if isinstance(row, dict) and row.get("permission_id") is not None
        })
        permission_by_id = {}
        if permission_ids:
            permission_data = fetch_all_pages(
                supabase.table("permissions")
                .select("id, permission_key")
                .in_("id", permission_ids)
                .order("id"),
                page_size=1000,
            )
            if not isinstance(permission_data, list):
                raise ToolExecutionError(
                    "Supabase devolvió un catálogo de permisos no válido."
                )
            permission_by_id = {
                row.get("id"): row.get("permission_key")
                for row in permission_data
                if isinstance(row, dict) and row.get("permission_key")
            }
    except ToolExecutionError:
        raise
    except Exception as exc:
        raise ToolExecutionError(
            "No se pudieron consultar los permisos del rol en Supabase."
        ) from exc

    assignments_by_role = {}
    for assignment in assignments:
        if not isinstance(assignment, dict):
            continue
        permission_key = permission_by_id.get(assignment.get("permission_id"))
        if permission_key:
            assignments_by_role.setdefault(
                assignment.get("role_id"), set()
            ).add(permission_key)

    organization_by_id = {
        str(item["id"]): item for item in visible_organizations
    }
    results = []
    for role in roles:
        organization = organization_by_id.get(
            str(role.get("organization_id")), {}
        )
        permission_keys = sorted(
            assignments_by_role.get(role.get("id"), set())
        )
        results.append({
            "role_id": role.get("id"),
            "role_name": role.get("name"),
            "role_slug": role.get("slug"),
            "organization_id": role.get("organization_id"),
            "organization_name": organization.get("name"),
            "permissions": permission_keys,
            "permission_count": len(permission_keys),
        })

    return {
        "role_slug": role_slug,
        "roles": results,
        "count": len(results),
    }


def _parse_iso_date(value: Any, argument_name: str) -> date:
    if not isinstance(value, str):
        raise ToolExecutionError(f"{argument_name} debe tener formato YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ToolExecutionError(
            f"{argument_name} debe tener formato YYYY-MM-DD."
        ) from exc
    if parsed.isoformat() != value.strip():
        raise ToolExecutionError(f"{argument_name} debe tener formato YYYY-MM-DD.")
    return parsed


def _decimal_value(value: Any, field_name: str) -> Decimal:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ToolExecutionError(
            f"Los datos de {field_name} contienen un valor no válido."
        ) from exc
    if not number.is_finite():
        raise ToolExecutionError(
            f"Los datos de {field_name} contienen un valor no válido."
        )
    return number


def _get_sales_summary(supabase, principal: dict, arguments: dict) -> dict:
    _reject_unknown_arguments(
        arguments, {"branch_id", "start_date", "end_date"}
    )
    required = {"branch_id", "start_date", "end_date"}
    missing = required - set(arguments)
    if missing:
        raise ToolExecutionError(
            "Debes indicar branch_id, start_date y end_date."
        )

    branch_id = _parse_positive_id(arguments["branch_id"], "branch_id")
    start_date = _parse_iso_date(arguments["start_date"], "start_date")
    end_date = _parse_iso_date(arguments["end_date"], "end_date")

    if end_date < start_date:
        raise ToolExecutionError(
            "end_date no puede ser anterior a start_date."
        )
    if (end_date - start_date).days > 365:
        raise ToolExecutionError(
            "El período máximo permitido por consulta es de 366 días."
        )

    branch = next(
        (
            item for item in principal.get("branches", [])
            if isinstance(item, dict)
            and str(item.get("id")) == str(branch_id)
            and item.get("is_active") is True
        ),
        None,
    )
    if branch is None:
        raise AuthorizationError(
            "No tienes acceso a esa sucursal o no está disponible."
        )

    # The permission check is performed against the exact branch. Supabase
    # RLS independently applies sales.read to every returned daily_sales row.
    require_permission(principal, "sales.read", branch_id=branch_id)

    try:
        query = (
            supabase.table("daily_sales")
            .select("sale_date, quantity_sold, total_amount")
            .eq("supermarket_id", branch_id)
            .gte("sale_date", start_date.isoformat())
            .lte("sale_date", end_date.isoformat())
            .order("sale_date")
        )
        # PostgREST may cap each response page below the requested limit.
        # Fetch every page and fail closed beyond 5,000 rows so totals are
        # never presented as complete when the query was silently truncated.
        rows = fetch_all_pages(query, page_size=1000, max_rows=5000)
    except PaginationLimitExceeded as exc:
        raise ToolExecutionError(
            "El período supera el límite seguro de 5,000 registros. Reduce el rango de fechas."
        ) from exc
    except Exception as exc:
        raise ToolExecutionError(
            "No se pudo consultar el resumen de ventas. Verifica el acceso y vuelve a intentarlo."
        ) from exc

    total_units = Decimal("0")
    total_revenue = Decimal("0")
    daily_totals: dict[str, dict[str, Decimal | int]] = {}

    for row in rows:
        if not isinstance(row, dict) or not row.get("sale_date"):
            raise ToolExecutionError(
                "La consulta devolvió un registro de ventas incompleto."
            )
        day = str(row["sale_date"])
        quantity = _decimal_value(row.get("quantity_sold"), "quantity_sold")
        amount = _decimal_value(row.get("total_amount"), "total_amount")
        total_units += quantity
        total_revenue += amount

        bucket = daily_totals.setdefault(
            day,
            {
                "units": Decimal("0"),
                "revenue": Decimal("0"),
                "records": 0,
            },
        )
        bucket["units"] += quantity
        bucket["revenue"] += amount
        bucket["records"] += 1

    daily = [
        {
            "date": day,
            "units_sold": float(values["units"]),
            "sales_amount": float(values["revenue"]),
            "records": values["records"],
        }
        for day, values in sorted(daily_totals.items())
    ]

    return {
        "branch": {
            "id": branch_id,
            "name": branch.get("name") or f"Sucursal {branch_id}",
            "organization_id": branch.get("organization_id"),
        },
        "period": {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
        },
        "records_count": len(rows),
        "units_sold": float(total_units),
        "sales_amount": float(total_revenue),
        "daily_breakdown": daily,
        "currency": "USD",
        "source": "daily_sales",
        "read_only": True,
    }


def _get_product_sales_coverage(supabase, principal: dict, arguments: dict) -> dict:
    """Read one product's explicit sales/coverage evidence; never forecast."""
    allowed = {"branch_id", "product_id", "start_date", "end_date"}
    _reject_unknown_arguments(arguments, allowed)
    required = allowed
    missing = required - set(arguments)
    if missing:
        raise ToolExecutionError(
            "Debes indicar branch_id, product_id, start_date y end_date."
        )

    branch_id = _parse_positive_id(arguments["branch_id"], "branch_id")
    product_id = _parse_positive_id(arguments["product_id"], "product_id")
    start_date = _parse_iso_date(arguments["start_date"], "start_date")
    end_date = _parse_iso_date(arguments["end_date"], "end_date")
    if end_date < start_date:
        raise ToolExecutionError("end_date no puede ser anterior a start_date.")
    if (end_date - start_date).days > 365:
        raise ToolExecutionError("El período máximo permitido es de 366 días.")

    branch = next(
        (
            item for item in principal.get("branches", [])
            if isinstance(item, dict)
            and str(item.get("id")) == str(branch_id)
            and item.get("is_active") is True
        ),
        None,
    )
    if branch is None:
        raise AuthorizationError(
            "No tienes acceso a esa sucursal o no está disponible."
        )

    return load_daily_sales_coverage_evidence(
        supabase,
        principal,
        branch_id=branch_id,
        product_id=product_id,
        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),
    )



def _get_product_forecast_readiness(
    supabase, principal: dict, arguments: dict
) -> dict:
    """Assess forecast gates from approved evidence; never bypass a blocked gate."""
    allowed = {"branch_id", "product_id", "start_date", "end_date"}
    _reject_unknown_arguments(arguments, allowed)
    missing = allowed - set(arguments)
    if missing:
        raise ToolExecutionError(
            "Debes indicar branch_id, product_id, start_date y end_date."
        )

    branch_id = _parse_positive_id(arguments["branch_id"], "branch_id")
    product_id = _parse_positive_id(arguments["product_id"], "product_id")
    start_date = _parse_iso_date(arguments["start_date"], "start_date")
    end_date = _parse_iso_date(arguments["end_date"], "end_date")
    if end_date < start_date:
        raise ToolExecutionError("end_date no puede ser anterior a start_date.")
    if (end_date - start_date).days > 365:
        raise ToolExecutionError("El período máximo permitido es de 366 días.")

    branch = next(
        (
            item for item in principal.get("branches", [])
            if isinstance(item, dict)
            and str(item.get("id")) == str(branch_id)
            and item.get("is_active") is True
        ),
        None,
    )
    if branch is None:
        raise AuthorizationError(
            "No tienes acceso a esa sucursal o no está disponible."
        )

    require_permission(principal, "sales.read", branch_id=branch_id)
    require_permission(
        principal, "operational_evidence.read", branch_id=branch_id
    )

    from src.pri_intelligence.trusted_evidence import (
        load_approved_operational_evidence_contract,
    )
    from src.pri_intelligence.product_availability_evidence import (
        load_approved_product_availability_contract,
    )
    from src.pri_intelligence.sales_evidence import (
        load_daily_sales_coverage_evidence,
    )
    from src.pri_intelligence.availability_gated_coverage import (
        assess_approved_product_historical_coverage,
    )

    operational = load_approved_operational_evidence_contract(
        supabase, principal, branch_id=branch_id, product_id=product_id,
        start_date=start_date.isoformat(), end_date=end_date.isoformat(),
    )
    if operational.get("operational_evidence_ready") is not True:
        return {
            "status": "not_forecastable",
            "branch_id": branch_id,
            "product_id": product_id,
            "period": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
            },
            "forecast": None,
            "gates": {
                "approved_calendar_and_assortment": False,
                "approved_daily_availability": False,
                "complete_sales_coverage": False,
                "source_authenticity_verified": False,
                "model_evaluation_approved": False,
                "forecast_eligible": False,
            },
            "blockers": [
                operational.get("reason")
                or "Falta evidencia aprobada de calendario y surtido."
            ],
            "read_only": True,
        }

    calendar = operational.get("calendar")
    assortment = operational.get("assortment")
    if not isinstance(calendar, dict) or not isinstance(assortment, dict):
        raise ToolExecutionError(
            "La evidencia aprobada no contiene calendario y surtido válidos."
        )
    calendar_dates = calendar.get("operating_dates")
    daily_assortment = assortment.get("daily")
    if not isinstance(calendar_dates, list) or not isinstance(daily_assortment, list):
        raise ToolExecutionError(
            "La evidencia aprobada no contiene cobertura diaria válida."
        )
    assortment_dates = [
        item["date"] for item in daily_assortment
        if isinstance(item, dict) and item.get("status") == "assorted"
    ]

    availability = load_approved_product_availability_contract(
        supabase, principal, branch_id=branch_id, product_id=product_id,
        start_date=start_date.isoformat(), end_date=end_date.isoformat(),
        calendar_dates=calendar_dates, assortment_dates=assortment_dates,
    )
    sales = load_daily_sales_coverage_evidence(
        supabase, principal, branch_id=branch_id, product_id=product_id,
        start_date=start_date.isoformat(), end_date=end_date.isoformat(),
    )
    if sales.get("sales_evidence_loaded") is not True:
        return {
            "status": "not_forecastable",
            "branch_id": branch_id,
            "product_id": product_id,
            "period": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
            },
            "operational_evidence": operational.get("provenance"),
            "availability_evidence": {
                "status": availability.get("status"),
                "ready": availability.get("availability_evidence_ready") is True,
                "provenance": availability.get("provenance"),
            },
            "sales_evidence": sales,
            "forecast": None,
            "gates": {
                "approved_calendar_and_assortment": True,
                "approved_daily_availability": availability.get("availability_evidence_ready") is True,
                "complete_sales_coverage": False,
                "source_authenticity_verified": False,
                "model_evaluation_approved": False,
                "forecast_eligible": False,
            },
            "blockers": [
                sales.get("reason")
                or "No se pudo verificar la cobertura de ventas diaria."
            ],
            "read_only": True,
        }

    observations = sales.get("observations", [])
    rows = [
        {"sale_date": item["sale_date"], "units_sold": item["units_sold"]}
        for item in observations
        if isinstance(item, dict)
        and "sale_date" in item and "units_sold" in item
    ]
    assessment = assess_approved_product_historical_coverage(
        rows, organization_id=branch.get("organization_id"),
        branch_id=branch_id, product_id=product_id,
        calendar_dates=calendar_dates, assortment_dates=assortment_dates,
        availability_contract=availability, minimum_observations=42,
    )
    coverage = assessment.get("coverage")
    sales_coverage_complete = (
        isinstance(coverage, dict)
        and coverage.get("status") == "ready_for_baseline"
    )
    availability_ready = assessment.get("availability_evidence_ready") is True
    # Human review and SHA-256 do not authenticate the external POS/ERP.
    # The commercial model-approval gate is also separate and remains closed.
    gates = {
        "approved_calendar_and_assortment": True,
        "approved_daily_availability": availability_ready,
        "complete_sales_coverage": sales_coverage_complete,
        "source_authenticity_verified": False,
        "model_evaluation_approved": False,
        "forecast_eligible": False,
    }
    blockers = []
    if not availability_ready:
        blockers.append(
            "Falta evidencia aprobada que confirme disponibilidad diaria completa."
        )
    if not sales_coverage_complete:
        blockers.append(
            "La cobertura diaria de ventas es incompleta o no alcanza el mínimo de 42 observaciones."
        )
    blockers.extend([
        "La autenticidad del origen POS/ERP todavía no está verificada.",
        "El modelo todavía no cuenta con aprobación de evaluación para uso comercial.",
    ])
    return {
        "status": "forecast_readiness_assessed",
        "branch": {
            "id": branch_id, "name": branch.get("name"),
            "organization_id": branch.get("organization_id"),
        },
        "product_id": product_id,
        "period": {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
        },
        "operational_evidence": operational.get("provenance"),
        "availability_evidence": {
            "status": availability.get("status"),
            "ready": availability_ready,
            "provenance": availability.get("provenance"),
            "counts": (
                availability.get("classification", {}).get("counts")
                if isinstance(availability.get("classification"), dict)
                else None
            ),
        },
        "sales_coverage": {
            "status": coverage.get("status") if isinstance(coverage, dict) else assessment.get("status"),
            "counts": coverage.get("counts") if isinstance(coverage, dict) else None,
            "observations": len(rows),
            "source": "daily_sales",
        },
        "gates": gates,
        "blockers": blockers,
        "forecast": None,
        "read_only": True,
        "limitations": [
            "La consulta evalúa preparación; no genera ni guarda un pronóstico.",
            "No se mezclan daily_sales con sales/sale_items.",
            "Una fila ausente nunca se interpreta como cero ventas.",
            "La aprobación y el SHA-256 no autentican por sí solos el POS/ERP.",
        ],
    }



def _get_product_sales_anomalies(supabase, principal: dict, arguments: dict) -> dict:
    """Detect anomalies for one product using authenticated, branch-scoped daily_sales."""
    allowed = {"branch_id", "product_id", "start_date", "end_date"}
    _reject_unknown_arguments(arguments, allowed)
    if set(arguments) != allowed:
        raise ToolExecutionError(
            "Debes indicar branch_id, product_id, start_date y end_date."
        )

    branch_id = _parse_positive_id(arguments["branch_id"], "branch_id")
    product_id = _parse_positive_id(arguments["product_id"], "product_id")
    start_date = _parse_iso_date(arguments["start_date"], "start_date")
    end_date = _parse_iso_date(arguments["end_date"], "end_date")
    if end_date < start_date:
        raise ToolExecutionError("end_date no puede ser anterior a start_date.")
    if (end_date - start_date).days > 365:
        raise ToolExecutionError("El período máximo permitido es de 366 días.")

    branch = next(
        (
            item for item in principal.get("branches", [])
            if isinstance(item, dict)
            and str(item.get("id")) == str(branch_id)
            and item.get("is_active") is True
        ),
        None,
    )
    if branch is None:
        raise AuthorizationError(
            "No tienes acceso a esa sucursal o no está disponible."
        )
    require_permission(principal, "sales.read", branch_id=branch_id)

    max_rows = 5000
    page_size = 250
    try:
        base_query = (
            supabase.table("daily_sales")
            .select("supermarket_id, product_id, sale_date, quantity_sold")
            .eq("supermarket_id", branch_id)
            .eq("product_id", product_id)
        )
        period_rows = fetch_all_pages(
            base_query
            .gte("sale_date", start_date.isoformat())
            .lte("sale_date", end_date.isoformat())
            .order("sale_date"),
            page_size=1000,
            max_rows=max_rows,
        )

        history_query = (
            supabase.table("daily_sales")
            .select("supermarket_id, product_id, sale_date, quantity_sold")
            .eq("supermarket_id", branch_id)
            .eq("product_id", product_id)
            .lt("sale_date", start_date.isoformat())
            .order("sale_date", desc=True)
        )
        history_rows = []
        history_days = set()
        offset = 0
        while len(history_rows) < max_rows and len(history_days) < 15:
            requested = min(page_size, max_rows - len(history_rows))
            response = history_query.range(
                offset, offset + requested - 1
            ).execute()
            page = getattr(response, "data", None) or []
            if not isinstance(page, list) or len(page) > requested:
                raise ToolExecutionError(
                    "Supabase devolvió una página histórica no válida."
                )
            history_rows.extend(page)
            for row in page:
                if not isinstance(row, dict) or not row.get("sale_date"):
                    raise ToolExecutionError(
                        "La consulta devolvió un registro histórico incompleto."
                    )
                history_days.add(str(row["sale_date"]))
            offset += len(page)
            if len(page) < requested:
                break
        if len(history_rows) == max_rows and len(history_days) < 15:
            probe = history_query.range(offset, offset).execute()
            probe_rows = getattr(probe, "data", None) or []
            if probe_rows:
                raise PaginationLimitExceeded(
                    "No se pudo completar el historial de referencia dentro del límite seguro."
                )
    except PaginationLimitExceeded as exc:
        raise ToolExecutionError(
            "La consulta supera el límite seguro de 5,000 registros. Reduce el período."
        ) from exc
    except ToolExecutionError:
        raise
    except Exception as exc:
        raise ToolExecutionError(
            "No se pudo consultar la evidencia diaria del producto."
        ) from exc

    daily_units: dict[str, Decimal] = {}
    for row in [*history_rows, *period_rows]:
        if not isinstance(row, dict) or not row.get("sale_date"):
            raise ToolExecutionError(
                "La consulta devolvió un registro de ventas incompleto."
            )
        if (
            _parse_positive_id(row.get("supermarket_id"), "supermarket_id") != branch_id
            or _parse_positive_id(row.get("product_id"), "product_id") != product_id
        ):
            raise ToolExecutionError(
                "La consulta devolvió datos fuera del alcance solicitado."
            )
        day = _parse_iso_date(str(row["sale_date"]), "sale_date").isoformat()
        quantity = _decimal_value(row.get("quantity_sold"), "quantity_sold")
        if quantity < 0:
            raise ToolExecutionError("La consulta devolvió unidades negativas.")
        daily_units[day] = daily_units.get(day, Decimal("0")) + quantity

    from src.pri_intelligence.anomaly_detection import detect_sales_anomalies

    analysis = detect_sales_anomalies([
        {"date": day, "units_sold": float(daily_units[day])}
        for day in sorted(daily_units)
    ])
    analysis["anomalies"] = [
        item for item in analysis["anomalies"]
        if start_date.isoformat() <= item["date"] <= end_date.isoformat()
    ]
    return {
        "branch": {
            "id": branch_id,
            "name": branch.get("name") or f"Sucursal {branch_id}",
            "organization_id": branch.get("organization_id"),
        },
        "product_id": product_id,
        "period": {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
        },
        "source": "daily_sales",
        "source_records_count": len(period_rows),
        "observed_days_count": len({
            str(row["sale_date"]) for row in period_rows
        }),
        "baseline_observed_days_count": len({
            str(row["sale_date"]) for row in history_rows
        }),
        "read_only": True,
        "forecast_generated": False,
        **analysis,
    }



def _get_sales_anomalies(supabase, principal: dict, arguments: dict) -> dict:
    """Find unusual observed daily unit totals for one authorized branch."""
    from src.pri_intelligence.anomaly_detection import detect_sales_anomalies

    _reject_unknown_arguments(arguments, {"branch_id", "start_date", "end_date"})
    required = {"branch_id", "start_date", "end_date"}
    missing = required - set(arguments)
    if missing:
        raise ToolExecutionError("Debes indicar branch_id, start_date y end_date.")

    branch_id = _parse_positive_id(arguments["branch_id"], "branch_id")
    start_date = _parse_iso_date(arguments["start_date"], "start_date")
    end_date = _parse_iso_date(arguments["end_date"], "end_date")
    if end_date < start_date:
        raise ToolExecutionError("end_date no puede ser anterior a start_date.")
    if (end_date - start_date).days > 365:
        raise ToolExecutionError("El período máximo permitido es de 366 días.")

    branch = next(
        (
            item for item in principal.get("branches", [])
            if isinstance(item, dict)
            and str(item.get("id")) == str(branch_id)
            and item.get("is_active") is True
        ),
        None,
    )
    if branch is None:
        raise AuthorizationError("No tienes acceso a esa sucursal o no está disponible.")
    require_permission(principal, "sales.read", branch_id=branch_id)

    max_rows = 5000
    page_size = 250
    try:
        # Fetch the requested period independently so older history cannot
        # consume its safety budget or make a short-period query fail.
        period_query = (
            supabase.table("daily_sales")
            .select("sale_date, quantity_sold")
            .eq("supermarket_id", branch_id)
            .gte("sale_date", start_date.isoformat())
            .lte("sale_date", end_date.isoformat())
            .order("sale_date")
        )
        period_rows = fetch_all_pages(
            period_query, page_size=1000, max_rows=max_rows
        )

        # Walk backward through history in descending date order. We need the
        # last 14 complete observed dates, not 366 calendar days. Read through
        # the 15th distinct date as a boundary so a page cannot truncate the
        # oldest retained date. If the 5,000-row guard is reached before that
        # boundary is known, fail closed rather than aggregate partial dates.
        history_query = (
            supabase.table("daily_sales")
            .select("sale_date, quantity_sold")
            .eq("supermarket_id", branch_id)
            .lt("sale_date", start_date.isoformat())
            .order("sale_date", desc=True)
        )
        history_rows = []
        history_days = set()
        offset = 0
        while len(history_rows) < max_rows and len(history_days) < 15:
            requested = min(page_size, max_rows - len(history_rows))
            response = history_query.range(
                offset, offset + requested - 1
            ).execute()
            page = getattr(response, "data", None) or []
            if not isinstance(page, list) or len(page) > requested:
                raise ToolExecutionError(
                    "Supabase devolvió una página histórica no válida."
                )
            history_rows.extend(page)
            for row in page:
                if not isinstance(row, dict) or not row.get("sale_date"):
                    raise ToolExecutionError(
                        "La consulta devolvió un registro histórico incompleto."
                    )
                history_days.add(str(row["sale_date"]))
            offset += len(page)
            if len(page) < requested:
                break

        if len(history_rows) == max_rows and len(history_days) < 15:
            probe = history_query.range(offset, offset).execute()
            probe_rows = getattr(probe, "data", None) or []
            if not isinstance(probe_rows, list):
                raise ToolExecutionError(
                    "Supabase devolvió una comprobación histórica no válida."
                )
            if probe_rows:
                raise PaginationLimitExceeded(
                    "No se pudo completar el historial de referencia dentro del límite seguro."
                )
    except PaginationLimitExceeded as exc:
        raise ToolExecutionError(
            "La consulta supera el límite seguro de 5,000 registros. Reduce el período o revisa la densidad de datos."
        ) from exc
    except ToolExecutionError:
        raise
    except Exception as exc:
        raise ToolExecutionError(
            "No se pudo consultar la evidencia diaria de ventas."
        ) from exc

    daily_units: dict[str, Decimal] = {}
    for row in [*history_rows, *period_rows]:
        if not isinstance(row, dict) or not row.get("sale_date"):
            raise ToolExecutionError("La consulta devolvió un registro de ventas incompleto.")
        day = str(row["sale_date"])
        quantity = _decimal_value(row.get("quantity_sold"), "quantity_sold")
        if quantity < 0:
            raise ToolExecutionError("La consulta devolvió unidades negativas.")
        daily_units[day] = daily_units.get(day, Decimal("0")) + quantity

    in_period = {
        day: units for day, units in daily_units.items()
        if start_date.isoformat() <= day <= end_date.isoformat()
    }
    historical_days = sorted(
        day for day in daily_units if day < start_date.isoformat()
    )[-14:]
    analysis_days = set(historical_days) | set(in_period)
    result = detect_sales_anomalies([
        {"date": day, "units_sold": float(daily_units[day])}
        for day in sorted(analysis_days)
    ])
    result["anomalies"] = [
        item for item in result["anomalies"]
        if start_date.isoformat() <= item["date"] <= end_date.isoformat()
    ]
    return {
        "branch": {
            "id": branch_id,
            "name": branch.get("name") or f"Sucursal {branch_id}",
            "organization_id": branch.get("organization_id"),
        },
        "period": {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
        },
        "source": "daily_sales",
        "source_records_count": len(period_rows),
        "observed_days_count": len(in_period),
        "baseline_observed_days_count": len(historical_days),
        "read_only": True,
        **result,
    }


MAX_CONSOLIDATED_BRANCHES = 50


def _get_consolidated_sales_analysis(
    supabase, principal: dict, arguments: dict
) -> dict:
    """Aggregate authorized daily_sales summaries across visible active branches."""
    _reject_unknown_arguments(arguments, {"start_date", "end_date"})
    required = {"start_date", "end_date"}
    missing = required - set(arguments)
    if missing:
        raise ToolExecutionError("Debes indicar start_date y end_date.")

    start_date = _parse_iso_date(arguments["start_date"], "start_date")
    end_date = _parse_iso_date(arguments["end_date"], "end_date")
    if end_date < start_date:
        raise ToolExecutionError(
            "end_date no puede ser anterior a start_date."
        )
    if (end_date - start_date).days > 365:
        raise ToolExecutionError(
            "El período máximo permitido por consulta es de 366 días."
        )

    authorized_branches = [
        branch
        for branch in principal.get("branches", [])
        if (
            isinstance(branch, dict)
            and branch.get("id") is not None
            and branch.get("is_active") is True
            and has_permission(
                principal, "sales.read", branch_id=branch["id"]
            )
        )
    ]
    authorized_branches.sort(key=lambda item: str(item["id"]))

    if not authorized_branches:
        return {
            "status": "no_authorized_branches",
            "period": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
            },
            "source": "daily_sales",
            "branches_queried": 0,
            "branches_with_data": 0,
            "branches_without_records": [],
            "failed_branches": [],
            "omitted_branch_count": 0,
            "totals": None,
            "monthly_breakdown": [],
            "read_only": True,
        }

    selected_branches = authorized_branches[:MAX_CONSOLIDATED_BRANCHES]
    omitted_branch_count = max(
        0, len(authorized_branches) - len(selected_branches)
    )

    branch_results = []
    branches_without_records = []
    failed_branches = []
    total_units = Decimal("0")
    total_revenue = Decimal("0")
    total_records = 0
    monthly_totals: dict[str, dict[str, Decimal | int]] = {}

    for branch in selected_branches:
        branch_id = _parse_positive_id(branch["id"], "branch_id")
        branch_name = branch.get("name") or f"Sucursal {branch_id}"
        try:
            summary = _get_sales_summary(
                supabase,
                principal,
                {
                    "branch_id": branch_id,
                    "start_date": start_date.isoformat(),
                    "end_date": end_date.isoformat(),
                },
            )
        except (AuthorizationError, ToolExecutionError) as exc:
            failed_branches.append({
                "branch_id": branch_id,
                "branch_name": branch_name,
                "reason": str(exc),
            })
            continue
        except Exception:
            failed_branches.append({
                "branch_id": branch_id,
                "branch_name": branch_name,
                "reason": "No se pudo completar la consulta de esta sucursal.",
            })
            continue

        if summary["records_count"] == 0:
            branches_without_records.append({
                "branch_id": branch_id,
                "branch_name": branch_name,
                "status": "no_records_returned",
            })
            continue

        units = Decimal(str(summary["units_sold"]))
        revenue = Decimal(str(summary["sales_amount"]))
        records = int(summary["records_count"])
        total_units += units
        total_revenue += revenue
        total_records += records
        branch_results.append({
            "branch_id": branch_id,
            "branch_name": branch_name,
            "records_count": records,
            "units_sold": float(units),
            "sales_amount": float(revenue),
        })

        for day in summary["daily_breakdown"]:
            month = day["date"][:7]
            bucket = monthly_totals.setdefault(
                month,
                {
                    "units_sold": Decimal("0"),
                    "sales_amount": Decimal("0"),
                    "records_count": 0,
                },
            )
            bucket["units_sold"] += Decimal(str(day["units_sold"]))
            bucket["sales_amount"] += Decimal(str(day["sales_amount"]))
            bucket["records_count"] += int(day["records"])

    incomplete = bool(
        branches_without_records or failed_branches or omitted_branch_count
    )
    status = "partial" if incomplete else "complete"
    totals = (
        {
            "records_count": total_records,
            "units_sold": float(total_units),
            "sales_amount": float(total_revenue),
            "currency": "USD",
            "scope": "branches_with_observed_records_only",
        }
        if total_records
        else None
    )

    return {
        "status": status,
        "period": {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
        },
        "source": "daily_sales",
        "branches_available_with_sales_permission": len(authorized_branches),
        "branches_queried": len(selected_branches),
        "branches_with_data": len(branch_results),
        "branches": branch_results,
        "branches_without_records": branches_without_records,
        "failed_branches": failed_branches,
        "omitted_branch_count": omitted_branch_count,
        "totals": totals,
        "monthly_breakdown": [
            {
                "month": month,
                "units_sold": float(values["units_sold"]),
                "sales_amount": float(values["sales_amount"]),
                "records_count": values["records_count"],
            }
            for month, values in sorted(monthly_totals.items())
        ],
        "limitations": [
            "Solo incluye registros observados en daily_sales.",
            "Una sucursal sin registros no se interpreta como ventas iguales a cero.",
            "No incluye ventas POS, inventario ni historial de precios.",
        ],
        "read_only": True,
    }


# This registry is code-owned and immutable from model/user input. Add new
# operations only after defining exact arguments, permission guards and tests.


def _foodtrace_authorized_branch(principal: dict, branch_id: int) -> dict:
    branch = next(
        (
            item for item in principal.get("branches", [])
            if isinstance(item, dict)
            and str(item.get("id")) == str(branch_id)
            and item.get("is_active") is True
        ),
        None,
    )
    if branch is None:
        raise AuthorizationError("No tienes acceso a esa sucursal o no está disponible.")
    require_permission(principal, "inventory.read", branch_id=branch_id)
    if branch.get("organization_id") is None:
        raise AuthorizationError("La sucursal no tiene una organización válida.")
    return branch


def _get_foodtrace_lot_inventory(supabase, principal: dict, arguments: dict) -> dict:
    """Read lot balances from the immutable FoodTrace movement ledger."""
    _reject_unknown_arguments(arguments, {"branch_id"})
    if "branch_id" not in arguments:
        raise ToolExecutionError("Debes indicar branch_id.")
    branch_id = _parse_positive_id(arguments["branch_id"], "branch_id")
    branch = _foodtrace_authorized_branch(principal, branch_id)
    organization_id = int(branch["organization_id"])
    try:
        lots = fetch_all_pages(
            supabase.table("foodtrace_lots")
            .select("id,organization_id,branch_id,item_id,lot_code,supplier_id,supplier_lot_code,lot_origin,production_date,expiry_date,quality_status,created_at")
            .eq("organization_id", organization_id)
            .eq("branch_id", branch_id)
            .order("expiry_date")
            .order("id"),
            page_size=1000,
            max_rows=5000,
        )
        movements = fetch_all_pages(
            supabase.table("foodtrace_lot_movements")
            .select("lot_id,quantity_delta")
            .eq("organization_id", organization_id)
            .eq("branch_id", branch_id)
            .order("id"),
            page_size=1000,
            max_rows=10000,
        )
        items = fetch_all_pages(
            supabase.table("foodtrace_items")
            .select("id,item_code,name,base_unit")
            .eq("organization_id", organization_id)
            .order("id"),
            page_size=1000,
            max_rows=5000,
        )
        suppliers = fetch_all_pages(
            supabase.table("foodtrace_suppliers")
            .select("id,name")
            .eq("organization_id", organization_id)
            .order("id"),
            page_size=1000,
            max_rows=5000,
        )
    except Exception as exc:
        raise ToolExecutionError(
            "No se pudo consultar el inventario por lote de FoodTrace. Verifica que el módulo esté habilitado y sus tablas estén instaladas."
        ) from exc

    balance_by_lot: dict[int, Decimal] = {}
    for movement in movements:
        if not isinstance(movement, dict) or movement.get("lot_id") is None:
            raise ToolExecutionError("FoodTrace devolvió un movimiento de lote incompleto.")
        lot_id = int(movement["lot_id"])
        balance_by_lot[lot_id] = balance_by_lot.get(lot_id, Decimal("0")) + _decimal_value(
            movement.get("quantity_delta"), "movimientos de lote"
        )

    item_by_id = {int(row["id"]): row for row in items if isinstance(row, dict) and row.get("id") is not None}
    supplier_by_id = {int(row["id"]): row for row in suppliers if isinstance(row, dict) and row.get("id") is not None}
    result_rows = []
    for lot in lots:
        if not isinstance(lot, dict) or lot.get("id") is None:
            raise ToolExecutionError("FoodTrace devolvió un lote incompleto.")
        lot_id = int(lot["id"])
        item = item_by_id.get(int(lot["item_id"]), {})
        supplier = supplier_by_id.get(int(lot["supplier_id"]), {}) if lot.get("supplier_id") is not None else {}
        balance = balance_by_lot.get(lot_id, Decimal("0"))
        result_rows.append({
            "lot_id": lot_id,
            "lot_code": lot.get("lot_code"),
            "product": item.get("name"),
            "item_code": item.get("item_code"),
            "unit": item.get("base_unit"),
            "balance": str(balance),
            "production_date": lot.get("production_date"),
            "expiry_date": lot.get("expiry_date"),
            "quality_status": lot.get("quality_status"),
            "lot_origin": lot.get("lot_origin"),
            "supplier": supplier.get("name"),
            "supplier_lot_code": lot.get("supplier_lot_code"),
        })
    return {
        "organization_id": organization_id,
        "branch_id": branch_id,
        "branch_name": branch.get("name"),
        "lot_count": len(result_rows),
        "positive_balance_lots": sum(_decimal_value(row["balance"], "saldo") > 0 for row in result_rows),
        "lots": result_rows,
        "balance_source": "Suma de movimientos registrados en foodtrace_lot_movements; no se usa un saldo inventado ni un campo editable.",
    }


def _get_foodtrace_expiring_lots(supabase, principal: dict, arguments: dict) -> dict:
    """Read positive-balance lots expiring within a bounded future window."""
    _reject_unknown_arguments(arguments, {"branch_id", "days_ahead"})
    if "branch_id" not in arguments:
        raise ToolExecutionError("Debes indicar branch_id.")
    branch_id = _parse_positive_id(arguments["branch_id"], "branch_id")
    days_ahead = arguments.get("days_ahead", 30)
    if isinstance(days_ahead, bool) or not isinstance(days_ahead, int) or not 1 <= days_ahead <= 365:
        raise ToolExecutionError("days_ahead debe ser un entero entre 1 y 365.")
    inventory = _get_foodtrace_lot_inventory(
        supabase, principal, {"branch_id": branch_id}
    )
    today = date.today()
    cutoff = today + timedelta(days=days_ahead)
    expiring = []
    for lot in inventory["lots"]:
        expiry_text = lot.get("expiry_date")
        if not expiry_text or _decimal_value(lot["balance"], "saldo") <= 0:
            continue
        try:
            expiry = date.fromisoformat(str(expiry_text))
        except ValueError as exc:
            raise ToolExecutionError("FoodTrace contiene una fecha de vencimiento no válida.") from exc
        if today <= expiry <= cutoff:
            expiring.append({**lot, "days_until_expiry": (expiry - today).days})
    return {
        "organization_id": inventory["organization_id"],
        "branch_id": branch_id,
        "branch_name": inventory["branch_name"],
        "as_of_date": today.isoformat(),
        "days_ahead": days_ahead,
        "cutoff_date": cutoff.isoformat(),
        "count": len(expiring),
        "lots": sorted(expiring, key=lambda row: (row["expiry_date"], row["lot_code"] or "")),
    }

_TOOL_REGISTRY: dict[str, dict[str, Any]] = {
    "list_accessible_organizations": {
        "description": "Lista las organizaciones visibles para la sesión actual.",
        "parameters": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "handler": _list_organizations,
        "permission": None,
        "super_admin_only": False,
    },
    "list_accessible_branches": {
        "description": "Lista sucursales visibles; opcionalmente filtra por una organización visible.",
        "parameters": {
            "type": "object",
            "properties": {
                "organization_id": {
                    "type": "integer",
                    "description": "ID positivo de una organización visible para la sesión.",
                }
            },
            "additionalProperties": False,
        },
        "handler": _list_branches,
        "permission": None,
        "super_admin_only": False,
    },
    "get_my_permissions": {
        "description": "Devuelve los permisos verificados para las organizaciones y sucursales visibles de la sesión actual.",
        "parameters": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "handler": _get_my_permissions,
        "permission": None,
        "super_admin_only": False,
    },
    "get_access_summary": {
        "description": "Resume el rol y el alcance de organizaciones y sucursales de la sesión actual.",
        "parameters": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "handler": _get_access_summary,
        "permission": None,
        "super_admin_only": False,
    },
    "get_branch_permissions": {
        "description": "Consulta los permisos propios de una sucursal a la que la sesión actual tiene acceso.",
        "parameters": {
            "type": "object",
            "properties": {
                "branch_id": {
                    "type": "integer",
                    "description": "ID positivo de una sucursal visible para la sesión.",
                }
            },
            "required": ["branch_id"],
            "additionalProperties": False,
        },
        "handler": _get_branch_permissions,
        "permission": None,
        "super_admin_only": False,
    },
    "get_role_permissions": {
        "description": "Consulta los permisos asignados en Supabase a Owner, Manager, Analyst o Employee dentro de las organizaciones visibles para la sesión. Puede filtrar por organization_id.",
        "parameters": {
            "type": "object",
            "properties": {
                "role_slug": {
                    "type": "string",
                    "enum": ["owner", "manager", "analyst", "employee"],
                    "description": "Slug del rol que se desea consultar.",
                },
                "organization_id": {
                    "type": "integer",
                    "description": "ID opcional de una organización visible para limitar la consulta.",
                },
            },
            "required": ["role_slug"],
            "additionalProperties": False,
        },
        "handler": None,
        "permission": None,
        "super_admin_only": False,
        "role_permissions_read": True,
    },
    "assess_product_demand_forecast_readiness": {
        "description": (
            "Evalúa si existe evidencia aprobada y cobertura suficiente para un pronóstico experimental "
            "de un producto en una sucursal. Comprueba calendario, surtido, disponibilidad y ventas; "
            "no genera pronóstico mientras la autenticidad POS/ERP o la aprobación del modelo estén pendientes. "
            "Requiere sales.read y operational_evidence.read. Solo lectura."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "branch_id": {"type": "integer", "description": "Sucursal autorizada."},
                "product_id": {"type": "integer", "description": "Producto de esa sucursal."},
                "start_date": {"type": "string", "description": "Fecha inicial inclusiva YYYY-MM-DD."},
                "end_date": {"type": "string", "description": "Fecha final inclusiva YYYY-MM-DD."},
            },
            "required": ["branch_id", "product_id", "start_date", "end_date"],
            "additionalProperties": False,
        },
        "handler": None,
        "permission": None,
        "super_admin_only": False,
        "forecast_readiness_read": True,
    },
    "get_product_sales_coverage": {
        "description": (
            "Consulta observaciones diarias, cobertura, calendario y evidencia operativa "
            "de un producto en una sucursal autorizada. No genera pronósticos y no trata "
            "días ausentes como cero. Requiere sales.read."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "branch_id": {"type": "integer", "description": "Sucursal autorizada."},
                "product_id": {"type": "integer", "description": "Producto de esa sucursal."},
                "start_date": {"type": "string", "description": "Fecha inicial inclusiva YYYY-MM-DD."},
                "end_date": {"type": "string", "description": "Fecha final inclusiva YYYY-MM-DD."},
            },
            "required": ["branch_id", "product_id", "start_date", "end_date"],
            "additionalProperties": False,
        },
        "handler": None,
        "permission": None,
        "super_admin_only": False,
        "business_data_read": True,
        "product_sales_coverage_read": True,
    },
    "get_product_sales_anomalies": {
        "description": (
            "Detecta picos o caídas estadísticas de unidades vendidas para un producto "
            "en una sucursal autorizada, usando solo días observados previos. No rellena "
            "fechas ausentes, no atribuye causas y no genera pronósticos. Requiere sales.read."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "branch_id": {"type": "integer", "description": "Sucursal autorizada."},
                "product_id": {"type": "integer", "description": "Producto de esa sucursal."},
                "start_date": {"type": "string", "description": "Fecha inicial inclusiva YYYY-MM-DD."},
                "end_date": {"type": "string", "description": "Fecha final inclusiva YYYY-MM-DD."},
            },
            "required": ["branch_id", "product_id", "start_date", "end_date"],
            "additionalProperties": False,
        },
        "handler": None,
        "permission": None,
        "super_admin_only": False,
        "business_data_read": True,
    },
    "get_sales_anomalies": {
        "description": (
            "Detecta caídas o picos estadísticos en unidades vendidas por día para una sucursal "
            "autorizada, comparando solo días observados previos. No convierte fechas ausentes "
            "en cero ni atribuye causas. Requiere sales.read."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "branch_id": {"type": "integer", "description": "ID positivo de una sucursal autorizada."},
                "start_date": {"type": "string", "description": "Fecha inicial inclusiva YYYY-MM-DD."},
                "end_date": {"type": "string", "description": "Fecha final inclusiva YYYY-MM-DD."},
            },
            "required": ["branch_id", "start_date", "end_date"],
            "additionalProperties": False,
        },
        "handler": None,
        "permission": None,
        "super_admin_only": False,
        "business_data_read": True,
    },
    "get_consolidated_sales_analysis": {
        "description": "Consolida ventas diarias del período en todas las sucursales activas visibles para las que la sesión tiene sales.read. El backend determina las sucursales; no se aceptan IDs de sucursal del modelo. Solo lectura.",
        "parameters": {
            "type": "object",
            "properties": {
                "start_date": {
                    "type": "string",
                    "description": "Fecha inicial inclusiva en formato YYYY-MM-DD.",
                },
                "end_date": {
                    "type": "string",
                    "description": "Fecha final inclusiva en formato YYYY-MM-DD.",
                },
            },
            "required": ["start_date", "end_date"],
            "additionalProperties": False,
        },
        "handler": None,
        "permission": None,
        "super_admin_only": False,
        "business_data_read": True,
        "consolidated_sales_read": True,
    },
    "get_forecast_evaluation_artifacts": {
        "description": (
            "Consulta evaluaciones experimentales de pronósticos guardadas en una "
            "sucursal autorizada. Requiere intelligence.evaluations.read. Solo lectura; "
            "no autentica el origen POS/ERP ni certifica precisión comercial."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "branch_id": {
                    "type": "integer",
                    "description": "ID positivo de una sucursal autorizada.",
                },
                "product_id": {
                    "type": "integer",
                    "description": "ID opcional para filtrar un producto de esa sucursal.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Máximo de evaluaciones a devolver (1 a 50; predeterminado 10).",
                },
            },
            "required": ["branch_id"],
            "additionalProperties": False,
        },
        "handler": None,
        "permission": None,
        "super_admin_only": False,
        "evaluation_artifacts_read": True,
    },
    "get_foodtrace_lot_inventory": {
        "description": "Consulta inventario real por lote en una sucursal autorizada de FoodTrace. Devuelve producto, lote, saldo calculado desde movimientos, vencimiento, estado de calidad y proveedor. Requiere inventory.read. Solo lectura.",
        "parameters": {
            "type": "object",
            "properties": {
                "branch_id": {"type": "integer", "description": "ID de una sucursal visible y autorizada."}
            },
            "required": ["branch_id"],
            "additionalProperties": False,
        },
        "handler": None,
        "permission": None,
        "super_admin_only": False,
        "foodtrace_read": True,
    },
    "get_foodtrace_expiring_lots": {
        "description": "Consulta lotes FoodTrace con saldo positivo que vencen desde hoy hasta los próximos días indicados (predeterminado 30). Excluye lotes ya vencidos. Requiere inventory.read. Solo lectura.",
        "parameters": {
            "type": "object",
            "properties": {
                "branch_id": {"type": "integer", "description": "ID de una sucursal visible y autorizada."},
                "days_ahead": {"type": "integer", "description": "Ventana futura de 1 a 365 días; predeterminado 30."}
            },
            "required": ["branch_id"],
            "additionalProperties": False,
        },
        "handler": None,
        "permission": None,
        "super_admin_only": False,
        "foodtrace_read": True,
    },
    "get_sales_summary": {
        "description": "Consulta un resumen de ventas de una sucursal autorizada entre dos fechas. Solo lectura; requiere sales.read.",
        "parameters": {
            "type": "object",
            "properties": {
                "branch_id": {
                    "type": "integer",
                    "description": "ID positivo de una sucursal visible y autorizada.",
                },
                "start_date": {
                    "type": "string",
                    "description": "Fecha inicial inclusiva en formato YYYY-MM-DD.",
                },
                "end_date": {
                    "type": "string",
                    "description": "Fecha final inclusiva en formato YYYY-MM-DD.",
                },
            },
            "required": ["branch_id", "start_date", "end_date"],
            "additionalProperties": False,
        },
        "handler": None,
        "permission": None,
        "super_admin_only": False,
        "business_data_read": True,
    },
}


def get_tool_definitions(principal: dict) -> list[dict]:
    """Return model-compatible definitions filtered for the verified principal.

    This only publishes the allowlist. execute_tool independently resolves a
    fresh principal and re-checks authorization before every execution.
    """
    if not isinstance(principal, dict):
        raise AuthorizationError("Se requiere una identidad verificada.")
    definitions = []
    for name, spec in _TOOL_REGISTRY.items():
        if (
            spec.get("super_admin_only")
            and principal.get("is_super_admin") is not True
        ):
            continue
        if spec.get("business_data_read") and principal.get("is_super_admin") is not True:
            branch_permissions = principal.get("permissions_by_branch", {})
            if not any(
                "sales.read" in permissions
                for permissions in branch_permissions.values()
                if isinstance(permissions, (list, tuple, set))
            ):
                continue
        if spec.get("product_sales_coverage_read"):
            if principal.get("is_super_admin") is True:
                continue
            branch_permissions = principal.get("permissions_by_branch", {})
            if not any(
                "sales.read" in permissions
                for permissions in branch_permissions.values()
                if isinstance(permissions, (list, tuple, set))
            ):
                continue
        if spec.get("foodtrace_read"):
            if principal.get("is_super_admin") is not True:
                branch_permissions = principal.get("permissions_by_branch", {})
                if not any(
                    "inventory.read" in permissions
                    for permissions in branch_permissions.values()
                    if isinstance(permissions, (list, tuple, set))
                ):
                    continue
        if spec.get("forecast_readiness_read"):
            if principal.get("is_super_admin") is True:
                continue
            branch_permissions = principal.get("permissions_by_branch", {})
            if not any(
                "sales.read" in permissions
                and "operational_evidence.read" in permissions
                for permissions in branch_permissions.values()
                if isinstance(permissions, (list, tuple, set))
            ):
                continue
        if spec.get("evaluation_artifacts_read"):
            if principal.get("is_super_admin") is True:
                continue
            branch_permissions = principal.get("permissions_by_branch", {})
            if not any(
                "intelligence.evaluations.read" in permissions
                for permissions in branch_permissions.values()
                if isinstance(permissions, (list, tuple, set))
            ):
                continue
        permission = spec.get("permission")
        if permission:
            try:
                require_permission(
                    principal, permission["key"], **permission["scope"]
                )
            except AuthorizationError:
                continue
        definitions.append({
            "type": "function",
            "function": {
                "name": name,
                "description": spec["description"],
                "parameters": spec["parameters"],
            },
        })
    return definitions


def execute_tool(
    supabase,
    tool_name: str,
    arguments: dict | None = None,
) -> dict:
    """Execute one allowlisted tool after re-authenticating the current user.

    Never pass a principal, role, organization list, or permission map from the
    model. Never execute arbitrary SQL or dynamically resolve handler names.
    """
    if not isinstance(tool_name, str) or tool_name not in _TOOL_REGISTRY:
        raise ToolExecutionError("La herramienta solicitada no está disponible.")

    safe_arguments = _validate_arguments(arguments)
    spec = _TOOL_REGISTRY[tool_name]

    # Re-fetch identity, memberships, scopes and permissions at execution time.
    principal = get_current_principal(supabase)

    if spec.get("super_admin_only"):
        require_super_admin(principal)

    permission = spec.get("permission")
    if permission:
        require_permission(
            principal,
            permission["key"],
            **permission["scope"],
        )

    try:
        if tool_name == "assess_product_demand_forecast_readiness":
            result = _get_product_forecast_readiness(
                supabase, principal, safe_arguments
            )
        elif tool_name == "get_product_sales_coverage":
            result = _get_product_sales_coverage(
                supabase, principal, safe_arguments
            )
        elif tool_name == "get_sales_summary":
            result = _get_sales_summary(
                supabase, principal, safe_arguments
            )
        elif tool_name == "get_sales_anomalies":
            result = _get_sales_anomalies(
                supabase, principal, safe_arguments
            )
        elif tool_name == "get_product_sales_anomalies":
            result = _get_product_sales_anomalies(
                supabase, principal, safe_arguments
            )
        elif tool_name == "get_consolidated_sales_analysis":
            result = _get_consolidated_sales_analysis(
                supabase, principal, safe_arguments
            )
        elif tool_name == "get_role_permissions":
            result = _get_role_permissions(
                supabase, principal, safe_arguments
            )
        elif tool_name == "get_foodtrace_lot_inventory":
            result = _get_foodtrace_lot_inventory(
                supabase, principal, safe_arguments
            )
        elif tool_name == "get_foodtrace_expiring_lots":
            result = _get_foodtrace_expiring_lots(
                supabase, principal, safe_arguments
            )
        elif tool_name == "get_forecast_evaluation_artifacts":
            result = execute_capability(
                supabase,
                "read_forecast_evaluation_artifacts",
                safe_arguments,
            )
        else:
            result = spec["handler"](principal, safe_arguments)
    except (AuthorizationError, ToolExecutionError):
        raise
    except Exception as exc:
        raise ToolExecutionError(
            "La herramienta no pudo completar la operación."
        ) from exc

    return {
        "ok": True,
        "tool": tool_name,
        "result": result,
        "execution_scope": {
            "platform_role": principal.get("platform_role"),
            "organization_roles": principal.get("organization_roles", []),
        },
    }


def get_tools_engine_status() -> dict:
    """Describe actual capabilities without implying business-data access."""
    return {
        "available": True,
        "mode": "scope_metadata_and_read_only_business_data",
        "registered_tools": sorted(_TOOL_REGISTRY),
        "registered_tool_count": len(_TOOL_REGISTRY),
        "database_read_tools": 6,
        "database_write_tools": 0,
        "arbitrary_sql_enabled": False,
        "model_tool_calling_enabled": True,
    }
