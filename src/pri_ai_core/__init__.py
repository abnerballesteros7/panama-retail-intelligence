"""PRI AI Core — the cognitive coordination layer of Panama Retail Intelligence."""

from .capabilities import (
    CAPABILITY_REGISTRY,
    CapabilityError,
    CapabilityRegistry,
    CapabilitySpec,
    execute_capability,
)
from .contracts import (
    AnalyticalModel,
    AnalyticalPeriod,
    AnalyticalResult,
    AnalyticalResultError,
    AnalyticalScope,
    DataProvenance,
)
from .context import build_pri_ai_context, get_context_summary
from .orchestrator import (
    OrchestrationError,
    orchestrate_turn,
    prepare_assistant_request,
    run_cognitive_turn,
)
from .security import (
    AuthorizationError,
    get_current_principal,
    has_permission,
    require_permission,
    require_super_admin,
)
from .tools import (
    ToolExecutionError,
    execute_tool,
    get_tool_definitions,
    get_tools_engine_status,
)

__all__ = [
    "AnalyticalModel",
    "AnalyticalPeriod",
    "AnalyticalResult",
    "AnalyticalResultError",
    "AnalyticalScope",
    "AuthorizationError",
    "CAPABILITY_REGISTRY",
    "CapabilityError",
    "CapabilityRegistry",
    "CapabilitySpec",
    "OrchestrationError",
    "ToolExecutionError",
    "DataProvenance",
    "build_pri_ai_context",
    "execute_capability",
    "execute_tool",
    "get_context_summary",
    "get_current_principal",
    "get_tool_definitions",
    "get_tools_engine_status",
    "has_permission",
    "orchestrate_turn",
    "prepare_assistant_request",
    "run_cognitive_turn",
    "require_permission",
    "require_super_admin",
]
