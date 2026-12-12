"""Native, corner-anchored Ordered polygon profiles."""

import math
from typing import Literal

from pydantic import StrictInt
from guarded_profile import create_guarded_profile
from parametric_sketch import (
    END_FLAGS,
    read_profile_constraints,
    read_profile_geometry,
)
from polygon_plan import Driver, Vertices, compile_polygon


def draw_polygon(profile, variables, path, spans):
    add = profile.Lines2d.AddBy2Points
    lines = [add(*p.start, *p.end) for p in path]
    relations = profile.Relations2d
    relations.AddKeypointFix(lines[0], 0)
    for a, b in zip(lines, lines[1:] + lines[:1]):
        relations.AddKeypoint(a, 1, b, 0)
    targets = []
    for span in spans:
        line = lines[span.edge - 1]
        if span.construction:
            leg = add(*span.start, *span.end)
            profile.ToggleConstruction(leg)
            if span.axis == "x":
                relations.AddKeypoint(line, 0, leg, 0)
            else:
                relations.AddKeypoint(targets[-1], 1, leg, 0)
                relations.AddKeypoint(leg, 1, line, 1)
            line = leg
        if span.axis == "x":
            relations.AddHorizontal(line)
        else:
            relations.AddVertical(line)
        targets.append(line)
    for s, target in zip(spans, targets):
        if s.name:
            dim = profile.Dimensions.AddLength(target)
            if not dim.Constraint:
                dim.Constraint = True
            variables.PutName(dim, s.name)
            if not dim.Constraint or variables.GetDisplayName(dim) != s.name:
                raise RuntimeError(f"Driver {s.name} did not verify")


def build(profile, variables, path, spans):
    draw_polygon(profile, variables, path, spans)
    return profile.End(END_FLAGS)


def match_lines(lines, path, legs):
    """Return native indices in design order. Profile.End may reorder Lines2d."""
    if len(lines) != len(path) + len(legs):
        raise RuntimeError("Unexpected line count")
    indices = []
    for i, p in enumerate(path + legs):
        matches = [
            line["index"]
            for line in lines
            if line["construction"] == (i >= len(path))
            and all(
                math.dist(line[key], getattr(p, key)) <= 1e-9
                for key in ("start", "end")
            )
        ]
        if len(matches) != 1 or matches[0] in indices:
            raise RuntimeError(f"Planned line {i + 1} has no unique native match")
        indices.append(matches[0])
    return indices


def verify(doc, profile, path, spans):
    geometry = read_profile_geometry(profile)
    constraints = read_profile_constraints(doc, profile)
    legs = [s for s in spans if s.construction]
    indices = match_lines(geometry["lines"], path, legs)
    geometry["perimeter_indices"] = indices[: len(path)]
    geometry["construction_indices"] = indices[len(path) :]
    if len(constraints["relations"]) != 1 + len(path) + len(spans) + 3 * (
        len(legs) // 2
    ):
        raise RuntimeError("Unexpected native relation count")
    expected = {s.name: s.length for s in spans if s.name}
    for d in constraints["dimensions"]:
        if not d["driving"] or not math.isclose(
            expected.pop(d["name"]), d["value_m"], abs_tol=1e-9
        ):
            raise RuntimeError("Driving dimension changed")
    if expected:
        raise RuntimeError("Missing drivers")
    return geometry, constraints


def se_create_parametric_polygon(
    target_token: str,
    vertices: Vertices,
    drivers: list[Driver],
    plane: Literal["XY", "YZ", "XZ"] | StrictInt = "XY",
) -> dict:
    """Create and queue one Ordered polygon in local sketch metres. Supply distinct XY vertices in boundary order. The first is fixed. Edge i starts at vertex i (1-based), last returns to first. Name all nonzero x/y projections except one per axis. Inclined sides use construction legs. Inspect any partial write before further actions."""
    path, spans, area = compile_polygon(vertices, drivers)

    def details(doc, profile):
        geometry, constraints = verify(doc, profile, path, spans)
        return dict(
            signed_area_m2=area,
            winding="ccw" if area > 0 else "cw",
            spans=[
                dict(edge=s.edge, axis=s.axis, name=s.name, length_m=s.length)
                for s in spans
            ],
            geometry=geometry,
            constraints=constraints,
        )

    return create_guarded_profile(
        target_token,
        plane,
        [d.name for d in drivers],
        lambda profile, variables: build(profile, variables, path, spans),
        details,
    )
