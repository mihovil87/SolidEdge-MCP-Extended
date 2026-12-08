"""Tool, resource, and prompt registration.

Each module exposes a register function. Native operations use the existing
COM worker. Template management dispatches only an eligible native lookup there.
"""

from typing import Any

from solidedge_mcp.backends.template_resolver import PreferenceProvider
from solidedge_mcp.prompts import register_prompts

from . import (
    assembly,
    connection,
    diagnostics,
    documents,
    export,
    features,
    guide,
    query,
    resources,
    sketching,
    template_management,
)


def register_tools(mcp: Any, preference_provider: PreferenceProvider | None = None) -> None:
    """Register all tools, resources, and prompts with the MCP server instance."""
    # Guidance (static text)
    guide.register(mcp)
    register_prompts(mcp)
    # Resources (read-only data endpoints)
    resources.register(mcp)
    # Tools (actions that modify state)
    connection.register(mcp)
    documents.register(mcp, preference_provider)
    sketching.register(mcp)
    features.register(mcp)
    assembly.register(mcp)
    query.register(mcp)
    export.register(mcp)
    diagnostics.register(mcp)
    template_management.register(mcp, preference_provider)
