"""One Ordered circular-cut arrangement, without native Pattern dispatch."""

from typing import Literal
from pydantic import StrictFloat, StrictInt
from arrangement_plan import Arrangement, compile_arrangement
from dimension_link import near, read_length, se_link_dimension
from multi_cutout import se_create_multi_profile_cutout, volume
from native_sketch import live_target
from parametric_sketch import plane_index
from solidedge_mcp.backends.errors import error_result
from solidedge_mcp.backends.constants import FeatureStatusConstants
from solidedge_mcp.backends.query._features import _status_code
from solidedge_mcp.managers import query_manager, sketch_manager


def check_length(variables, name, value, formula=""):
    current = read_length(variables, name)
    if not near(current["value_m"], value) or current["formula"].replace(
        " ", ""
    ) != formula.replace(" ", ""):
        raise RuntimeError(f"Value or formula mismatch for {name}")


def bind(token, plan, target, expr):
    value = plan["values_m"][target]
    if " * " not in expr or " / " not in expr:
        result = se_link_dimension(token, target, expr, value, "apply")
        if result.get("status") != "linked":
            raise RuntimeError(f"Could not link {target}: {result.get('error')}")
        return
    # Only the compiler generates these ratios. Both endpoints are new, and
    # the sole source must still be a constant owned by this arrangement.
    master, _, num, _, den = expr.split()
    length = plan["masters_m"][master]
    if not near(length * int(num) / int(den), value):
        raise ValueError("Invalid generated ratio")
    variables = live_target(token).Variables
    check_length(variables, target, value)
    check_length(variables, master, length)
    live_target(token)
    variables.Edit(target, expr)
    check_length(live_target(token).Variables, target, value, expr)


def se_create_cutout_arrangement(
    target_token: str,
    layout: Arrangement,
    prefix: str,
    diameter: StrictFloat,
    termination: Literal["finite", "through_all"],
    direction: Literal["Normal", "Reverse"],
    material_thickness: StrictFloat,
    depth: StrictFloat | None = None,
    plane: Literal["XY", "YZ", "XZ"] | StrictInt = "XY",
    action: Literal["preview", "create"] = "preview",
) -> dict:
    """Preview or create one Ordered cutout of 2–32 circles centred around the sketch origin. Use metres and a verified fully engaged entry plane. Circular starts at +X, counterclockwise in local degrees. Count and angle are fixed. Edit shared Diameter and Pitch, PitchX/Y or Radius by prefixed names. Finite requires depth. Creation can leave partial work on failure."""
    if action not in ("preview", "create"):
        raise ValueError("Invalid action")
    sections, plan = compile_arrangement(
        layout, prefix, diameter, termination, direction, material_thickness, depth
    )
    doc = live_target(target_token)
    if doc.Models.Count != 1 or sketch_manager.accumulated_profiles:
        raise ValueError("Require one model and an empty sketch queue")
    index = plane_index(doc, plane)
    if volume(doc.Models.Item(1)) * 1e9 <= plan["planned_removed_mm3"]:
        raise ValueError("Removal would consume the solid")
    existing = {
        v["name"].casefold() for v in query_manager.get_variables()["variables"]
    }
    if any(
        n.casefold() in existing
        or query_manager._find_variable(doc.Variables, n) is not None
        for n in plan["values_m"]
    ):
        raise ValueError("A requested variable already exists")
    if action == "preview":
        return dict(status="preview", plane_index=index, **plan)
    result = se_create_multi_profile_cutout(
        target_token,
        sections,
        termination,
        direction,
        material_thickness,
        depth,
        plan["depth_variable"],
        plane,
    )
    if result.get("status") != "verified":
        return result
    stage = "masters"
    try:
        for name, value in plan["masters_m"].items():
            variables = live_target(target_token).Variables
            if query_manager._find_variable(variables, name) is not None:
                raise RuntimeError(f"Unexpected variable {name}")
            variables.Add(name, f"{value * 1000:.12f}".rstrip("0").rstrip(".") + " mm")
            check_length(live_target(target_token).Variables, name, value)
        for name, formula in plan["links"].items():
            stage = f"link {name}"
            bind(target_token, plan, name, formula)
        stage = "regeneration"
        live_target(target_token).Recompute()
        doc = live_target(target_token)
        for name, value in plan["values_m"].items():
            check_length(doc.Variables, name, value, plan["links"].get(name, ""))
        model = doc.Models.Item(1)
        feature = model.ExtrudedCutouts.Item(result["cutout_index"])
        if (
            feature.Name != result["feature_name"]
            or _status_code(feature.Status) != FeatureStatusConstants.igFeatureOK
            or abs(volume(model) * 1e9 - result["volume_mm3"]) > 0.001
        ):
            raise RuntimeError("Cutout changed during linking")
        live_target(target_token)
        return result | plan
    except Exception as exc:
        return dict(
            error_result(exc),
            stage=stage,
            recovery_required=True,
            feature_name=result["feature_name"],
        )
