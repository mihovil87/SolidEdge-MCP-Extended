"""Create a single native Ordered cut from independently constrained loops."""

import math
from typing import Literal
from pydantic import StrictFloat, StrictInt
from win32com.client import Dispatch, gencache

from cutout_plan import CircleCut, Sections, plan_cut
from extension import identity
from native_sketch import added_item, collection_snapshot, live_target
from parametric_circle import draw_circle
from parametric_polygon import draw_polygon
from parametric_sketch import plane_index, items
from solidedge_mcp.backends.constants import (
    DirectionConstants,
    ProfileValidationConstants as Validation,
    ExtentTypeConstants,
    FeatureStatusConstants,
)
from solidedge_mcp.backends.errors import error_result
from solidedge_mcp.backends.query._features import _status_code
from solidedge_mcp.managers import query_manager, sketch_manager


def volume(model):
    body = model.Body
    result = body.Volume
    if not body.Valid or not body.IsSolid or not math.isfinite(result) or result <= 0:
        raise ValueError("A valid positive-volume solid is required")
    return result


def closed_profiles(group, loops):
    """SE2021 splits disconnected regions on End. Pass the resulting parents together."""
    circles = []
    segments = []
    for loop in loops:
        if isinstance(loop.spec, CircleCut):
            circles.append((*loop.spec.center, loop.spec.diameter / 2))
        else:
            segments.extend((*edge.start, *edge.end) for edge in loop.data[0])

    def consume(expected, measured):
        matches = [item for item in expected if math.dist(item, measured) <= 1e-9]
        if len(matches) != 1:
            raise RuntimeError("Unexpected closed profile geometry")
        expected.remove(matches[0])

    parents = []
    for obj in items(group.Profiles):
        parent = gencache.EnsureDispatch(obj)
        count = len(circles) + len(segments)
        for obj in items(parent.Circles2d):
            circle = gencache.EnsureDispatch(obj)
            if not parent.IsConstructionElement(circle):
                consume(circles, (*circle.GetCenterPoint(), circle.Radius))
        for obj in items(parent.Lines2d):
            line = gencache.EnsureDispatch(obj)
            if not parent.IsConstructionElement(line):
                consume(segments, (*line.GetStartPoint(), *line.GetEndPoint()))
        if len(circles) + len(segments) < count:
            parents.append(parent)
    if circles or segments or not parents:
        raise RuntimeError("Incomplete closed profile set")
    return parents


def make_profiles(doc, plane, loops, token):
    group = doc.ProfileSets.Add()
    profile = gencache.EnsureDispatch(group.Profiles.Add(plane))
    for loop in loops:
        live_target(token)
        spec = loop.spec
        if isinstance(spec, CircleCut):
            draw_circle(
                profile,
                doc.Variables,
                *spec.center,
                spec.diameter,
                spec.diameter_variable,
                loop.data[0],
            )
        else:
            draw_polygon(profile, doc.Variables, *loop.data)
    live_target(token)
    code = profile.End(Validation.igProfileClosed | Validation.igProfileNoSelfIntersect)
    if code != 0:
        raise RuntimeError(f"Profile validation failed with code {code}")
    return closed_profiles(group, loops)


def name_depth(doc, feature, depth, name):
    _, dimensions = gencache.EnsureDispatch(feature).GetDimensions(0, ())
    candidates = [
        d
        for d in map(Dispatch, dimensions)
        if math.isclose(d.Value, depth, abs_tol=1e-9)
    ]
    if len(candidates) != 1:
        raise RuntimeError("Expected one identifiable finite depth dimension")
    dimension = candidates[0]
    doc.Variables.PutName(dimension, name)
    if doc.Variables.GetDisplayName(dimension) != name or not math.isclose(
        dimension.Value, depth, abs_tol=1e-9
    ):
        raise RuntimeError("Depth driver did not verify")


def se_create_multi_profile_cutout(
    target_token: str,
    sections: Sections,
    termination: Literal["finite", "through_all"],
    direction: Literal["Normal", "Reverse"],
    material_thickness: StrictFloat,
    depth: StrictFloat | None = None,
    depth_variable: str | None = None,
    plane: Literal["XY", "YZ", "XZ"] | StrictInt = "XY",
) -> dict:
    """Cut 2–32 disjoint circle or polygon profiles as one Ordered feature. Use local sketch metres on a verified entry plane. Supply solid thickness along the chosen direction, with full material under every loop. Finite requires depth and a depth name. Through-all omits both. Name every driver uniquely, then link with se_link_dimension. A failed native operation may leave partial geometry."""
    loops, names, expected = plan_cut(
        sections, termination, direction, material_thickness, depth, depth_variable
    )
    doc = live_target(target_token)
    if doc.Models.Count != 1 or sketch_manager.accumulated_profiles:
        raise ValueError("Require one model and an empty sketch queue")
    model = doc.Models.Item(1)
    before = volume(model)
    if expected >= before:
        raise ValueError("Removal would consume the solid")
    index = plane_index(doc, plane)
    ref = doc.RefPlanes.Item(index)
    variables = doc.Variables
    if any(query_manager._find_variable(variables, n) is not None for n in names):
        raise ValueError("A requested variable already exists")
    cuts = gencache.EnsureDispatch(model.ExtrudedCutouts)
    original = collection_snapshot(cuts)
    side = (
        DirectionConstants.igRight
        if direction == "Normal"
        else DirectionConstants.igLeft
    )
    profiles = []
    stage = "profiles"
    live_target(target_token)
    try:
        profiles = make_profiles(doc, ref, loops, target_token)
        if not math.isclose(volume(model), before, rel_tol=1e-10) or cuts.Count != len(
            original
        ):
            raise RuntimeError(
                "Solid or cutout collection changed during profile creation"
            )
        live_target(target_token)
        stage = "cut"
        args = (len(profiles), tuple(profiles), side)
        if termination == "finite":
            feature = cuts.AddFiniteMulti(*args, depth)
            extent = ExtentTypeConstants.igFinite
        else:
            feature = cuts.AddThroughAllMulti(*args)
            extent = ExtentTypeConstants.igThroughAll
        stage = "verification"
        live_target(target_token)
        doc.Recompute()
        cut_index, added = added_item(cuts, original, "ExtrudedCutouts")
        if identity(feature) != identity(added):
            raise RuntimeError("New cutout identity differs from the returned feature")
        status = _status_code(feature.Status)
        if status != FeatureStatusConstants.igFeatureOK:
            raise RuntimeError(f"Unexpected native cutout status {status!r}")
        actual_extent = feature.ExtentType
        if actual_extent != extent:
            raise RuntimeError(
                f"Expected cutout extent {extent}, got {actual_extent!r}"
            )
        after = volume(model)
        if after >= before or not math.isclose(
            before - after, expected, rel_tol=1e-6, abs_tol=min(expected * 1e-4, 1e-11)
        ):
            raise RuntimeError(
                f"Measured removal {(before - after) * 1e9} mm³ differs from expected {expected * 1e9} mm³"
            )
        if termination == "finite":
            stage = "depth"
            live_target(target_token)
            name_depth(doc, feature, depth, depth_variable)
        live_target(target_token)
        return dict(
            status="verified",
            cutout_index=cut_index,
            feature_name=feature.Name,
            status_code=status,
            extent_type=actual_extent,
            termination=termination,
            direction=direction,
            profile_count=len(loops),
            native_profile_count=len(profiles),
            plane_index=index,
            variables=names,
            expected_removed_mm3=expected * 1e9,
            removed_mm3=(before - after) * 1e9,
            volume_mm3=after * 1e9,
        )
    except Exception as exc:
        return dict(
            error_result(exc),
            stage=stage,
            verified_profiles=len(profiles),
            recovery_required=True,
        )
