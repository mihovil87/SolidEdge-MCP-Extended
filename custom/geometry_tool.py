"""Read-only measured geometry discovery for the Extended development server."""

from geometry_readback import read_active_selection
from geometry_selection import Request
from solidedge_mcp.tools._registry import register_tool


def se_find_geometry(request: Request) -> dict:
    """Find measured faces or edges in the identified single-body Ordered Part.

    Obtain target_token from se_identify_active_document. Use body_index 0, frame
    'part', unit 'mm' or 'm', angle_unit 'deg' or 'rad', and positive tolerances
    (angle below 90 degrees). Choose a plane by point and oriented face normal,
    a cylinder by axis point, direction and radius, a full circle by center, axis
    and radius, or a straight edge by unordered endpoints and/or length.
    Plane points locate the supporting plane. Axis direction is unsigned.

    Evidence uses metres, radians and zero-based [face] or [face, edge] paths.
    Only 'unique' denotes one verified match. Never choose between ambiguous
    results or treat incomplete readback as no_match. No UI selection is made.
    Paths expire with topology changes. Re-query before use. This result grants
    no permission to edit. Requires an already attached worker.
    """
    return read_active_selection(request.model_dump())


def register_geometry_selection(server):
    register_tool(server, se_find_geometry, read_only=True, idempotent=True, tags={"part"})
