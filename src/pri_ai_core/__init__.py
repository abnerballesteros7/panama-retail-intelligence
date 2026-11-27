"""PRI AI Core: security, context and orchestration foundations."""

from .context import build_pri_ai_context, get_context_summary
from .orchestrator import (
    OrchestrationError,
    orchestrate_turn,
    prepare_assistant_request,
)
from .security import (
    AuthorizationError,
    get_current_principal,
    has_permission,
    require_permission,
    require_super_admin,
)

__all__ = [
    "AuthorizationError",
    "OrchestrationError",
    "build_pri_ai_context",
    "get_context_summary",
    "get_current_principal",
    "has_permission",
    "orchestrate_turn",
    "prepare_assistant_request",
    "require_permission",
    "require_super_admin",
]
