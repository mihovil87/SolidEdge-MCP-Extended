"""Hole creation tools."""

from typing import Any, Literal

from solidedge_mcp.backends.features import _native_hole
from solidedge_mcp.backends.validation import validate_numerics
from solidedge_mcp.managers import feature_manager


def create_hole(
    method: Literal[
        "finite",
        "through_all",
        "from_to",
        "through_next",
        "sync",
        "finite_ex",
        "from_to_ex",
        "through_next_ex",
        "through_all_ex",
        "sync_ex",
        "multi_body",
        "sync_multi_body",
    ] = "finite",
    x: float = 0.0,
    y: float = 0.0,
    diameter: float = 0.0,
    depth: float = 0.0,
    direction: Literal["Normal", "Reverse"] = "Normal",
    plane_index: int = 1,
    from_plane_index: int = 0,
    to_plane_index: int = 0,
    hole_type: Literal["regular", "counterbore", "countersink", "pointed", "tapered", "tapped"]
    | None = None,
    recess_diameter: float | None = None,
    counterbore_depth: float | None = None,
    countersink_angle: float | None = None,
    bottom_angle: float | None = None,
    depth_reference: Literal["shoulder", "tip"] | None = None,
    taper_angle: float | None = None,
    taper_ratio: float | None = None,
    taper_r: float | None = None,
    taper_l: float | None = None,
    taper_reference: Literal["top", "bottom"] | None = None,
    thread_description: str | None = None,
    thread_minor_diameter: float | None = None,
    thread_depth: float | None = None,
    drive_position: bool = False,
    thread_size: str | None = None,
    physical_thread: bool = False,
    thread_standard: Literal[
        "ISO Metric",
        "ANSI Metric",
        "DIN Metric",
        "GB Metric",
        "GOST Metric",
        "JIS Metric",
        "UNI Metric",
    ]
    | None = None,
    hole_size: str | None = None,
    hole_subtype: Literal[
        "clearance", "drill", "dowel", "socket", "hex", "cheese", "pan", "shoulder", "socket_flat"
    ]
    | None = None,
    hole_fit: Literal[
        "normal", "close", "loose", "exact", "nominal", "clearance", "press", "transitional"
    ]
    | None = None,
    start_chamfer: bool | None = None,
    neck_chamfer: bool | None = None,
    positions: list[list[float]] | None = None,
    edge_layout: list[float] | None = None,
) -> dict[str, Any]:
    """Create a hole at (x, y) or one native group at multiple positions.

    For a native hole_type, pass positions=[[x1,y1],[x2,y2],...] in metres
    instead of x/y. Use at least two distinct, non-overlapping centers on
    one plane. All share one Hole definition in one UserDefinedPattern tree
    entry. Every grouped position is dimensioned. Drivers follow input order.
    Alternatively use edge_layout=[left, bottom, pitch_x, pitch_y] in metres
    for a 2 by 2 group on one rectangular face aligned with the plane axes.
    This includes the left and bottom edges and drives four dimensions with
    row and column alignment. Do not mix with positions or nonzero x and y.

    Meters, angles in degrees. Omit hole_type for legacy methods. Set hole_type
    for native Ordered single-model holes. Use finite with positive depth, or
    through_all with depth omitted for regular, counterbore and countersink.
    ISO Metric catalog: set hole_size="M6" instead of diameter and recess inputs.
    Default hole_subtype is clearance for regular, socket (4762) for counterbore,
    socket_flat (10642) for countersink. Counterbores also accept hex, cheese,
    pan or shoulder. Default hole_fit is normal (H13), also close (H12) or loose
    (H14). For regular drill or dowel use a mm string like "6" and explicit
    hole_subtype. Drill fit is exact. Dowel requires nominal, clearance, press
    or transitional. Depth is independent. Native holes default to a start chamfer
    using the selected Solid Edge values or 0.4 mm at 45 degrees if unspecified.
    Counterbores also default to the catalog neck chamfer (fallback 0.4 mm
    at 60 degrees). Set neck_chamfer=false to leave the inner shoulder sharp.
    Set start_chamfer=false to disable. A matching countersink can absorb the cut.
    Auto skips when the known entry depth is too short. Check local stock and edge
    clearance separately. Legacy methods without hole_type keep their previous behavior.
    Manual recesses need recess_diameter plus counterbore_depth or countersink_angle.
    Pointed: bottom_angle and optional depth_reference (default shoulder).
    Tapered: taper_angle, taper_ratio or taper_r and taper_l, referenced at top by
    default. Tapped: diameter is nominal, provide thread_description,
    thread_minor_diameter and thread_depth for manual metadata. Alternatively
    give thread_size (ISO Metric M6 or M6x0.75) and thread_depth without manual
    fields or diameter. thread_standard defaults to ISO Metric. Only metric M threads
    support catalog selection and optional physical_thread geometry.
    drive_position fixes the origin and drives nonzero X/Y offset magnitudes.
    Plane indices are 1-based. Legacy from_to variants use from/to_plane_index.
    """
    options = dict(
        recess_diameter=recess_diameter,
        counterbore_depth=counterbore_depth,
        countersink_angle=countersink_angle,
        bottom_angle=bottom_angle,
        depth_reference=depth_reference,
        taper_angle=taper_angle,
        taper_ratio=taper_ratio,
        taper_r=taper_r,
        taper_l=taper_l,
        taper_reference=taper_reference,
        thread_description=thread_description,
        thread_minor_diameter=thread_minor_diameter,
        thread_depth=thread_depth,
    )
    err = validate_numerics(
        x=x,
        y=y,
        diameter=diameter,
        depth=depth,
        **{
            k: v
            for k, v in options.items()
            if k not in ("depth_reference", "taper_reference", "thread_description")
        },
    )
    if err:
        return err
    if hole_type is not None:
        if (
            method not in ("finite", "finite_ex", "through_all", "through_all_ex")
            or from_plane_index
            or to_plane_index
        ):
            return {
                "error": "Native hole_type requires finite or through_all without limiting planes."
            }
        return _native_hole.create(
            feature_manager,
            hole_type,
            x,
            y,
            diameter,
            depth,
            plane_index,
            direction,
            method in ("through_all", "through_all_ex"),
            options,
            drive_position,
            thread_size,
            physical_thread,
            thread_standard,
            hole_size,
            hole_subtype,
            hole_fit,
            start_chamfer,
            neck_chamfer,
            positions,
            edge_layout,
        )
    if (
        thread_size is not None
        or any(v is not None for v in (hole_size, hole_subtype, hole_fit))
        or thread_standard is not None
        or start_chamfer is not None
        or neck_chamfer is not None
        or positions is not None
        or edge_layout is not None
        or physical_thread
        or drive_position
        or any(v is not None for v in options.values())
    ):
        return {"error": "Specify hole_type for native hole settings."}
    match method:
        case "finite":
            return feature_manager.create_hole(
                x=x,
                y=y,
                diameter=diameter,
                depth=depth,
                plane_index=plane_index,
                direction=direction,
            )
        case "through_all":
            return feature_manager.create_hole_through_all(
                x=x, y=y, diameter=diameter, plane_index=plane_index, direction=direction
            )
        case "from_to":
            return feature_manager.create_hole_from_to(
                x=x,
                y=y,
                diameter=diameter,
                from_plane_index=from_plane_index,
                to_plane_index=to_plane_index,
            )
        case "through_next":
            return feature_manager.create_hole_through_next(
                x=x, y=y, diameter=diameter, direction=direction, plane_index=plane_index
            )
        case "sync":
            return feature_manager.create_hole_sync(
                x=x, y=y, diameter=diameter, depth=depth, plane_index=plane_index
            )
        case "finite_ex":
            return feature_manager.create_hole_finite_ex(
                x=x,
                y=y,
                diameter=diameter,
                depth=depth,
                direction=direction,
                plane_index=plane_index,
            )
        case "from_to_ex":
            return feature_manager.create_hole_from_to_ex(
                x=x,
                y=y,
                diameter=diameter,
                from_plane_index=from_plane_index,
                to_plane_index=to_plane_index,
            )
        case "through_next_ex":
            return feature_manager.create_hole_through_next_ex(
                x=x, y=y, diameter=diameter, direction=direction, plane_index=plane_index
            )
        case "through_all_ex":
            return feature_manager.create_hole_through_all_ex(
                x=x, y=y, diameter=diameter, plane_index=plane_index
            )
        case "sync_ex":
            return feature_manager.create_hole_sync_ex(
                x=x, y=y, diameter=diameter, depth=depth, plane_index=plane_index
            )
        case "multi_body":
            return feature_manager.create_hole_multi_body(
                x=x,
                y=y,
                diameter=diameter,
                depth=depth,
                plane_index=plane_index,
                direction=direction,
            )
        case "sync_multi_body":
            return feature_manager.create_hole_sync_multi_body(
                x=x, y=y, diameter=diameter, depth=depth, plane_index=plane_index
            )
        case _:
            return {"error": f"Unknown method: {method}"}
