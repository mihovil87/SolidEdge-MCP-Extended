"""Solid Edge MCP Server entry point."""

from __future__ import annotations

import os

from fastmcp import FastMCP, settings

from solidedge_mcp import __version__

from solidedge_mcp.backends.logging import configure_logging, get_logger
from solidedge_mcp.backends.preference_startup import (
    CHANNEL_ENV,
    UnavailablePreferenceProvider,
    provision_preferences,
)
from solidedge_mcp.backends.template_resolver import PreferenceProvider
from solidedge_mcp.prompts import SERVER_INSTRUCTIONS
from solidedge_mcp.tools import register_tools


class SolidEdgeServer(FastMCP):
    """Owns the provider used by its document tools and future preference endpoints."""

    preference_provider: PreferenceProvider | None


def create_server(*, preference_channel: str | None = None) -> SolidEdgeServer:
    """Build a fully registered server instance (used by main() and tests)."""
    configure_logging()
    provider = provision_preferences(preference_channel)
    if isinstance(provider, UnavailablePreferenceProvider):
        get_logger(__name__).warning(
            f"Template preferences unavailable ({provider.reason}): {provider.diagnostic}"
        )
    server = SolidEdgeServer(
        "Solid Edge MCP Server",
        instructions=SERVER_INSTRUCTIONS,
        version=__version__,
        # Preserve named definitions and discriminator mappings for CAD unions.
        dereference_schemas=False,
        website_url="https://github.com/tylerwagler/SolidEdge-MCP",
    )
    server.preference_provider = provider
    register_tools(server, preference_provider=provider)
    return server


mcp = create_server()


def startup_server(legacy_server: SolidEdgeServer | None = None) -> SolidEdgeServer:
    """Read trusted launcher configuration once for the executable entry point."""
    # Local CAD workers must not query PyPI when the startup banner is shown.
    settings.check_for_updates = 'off'
    channel = os.environ.get(CHANNEL_ENV)
    if channel is not None:
        return create_server(preference_channel=channel)
    return mcp if legacy_server is None else legacy_server


def main() -> None:
    """Entry point for the MCP server (stdio transport)."""
    startup_server().run()


if __name__ == "__main__":
    main()
