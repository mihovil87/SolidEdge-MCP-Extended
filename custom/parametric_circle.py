"""One Ordered circular profile with native diameter and centre drivers."""

import math
import re
from collections import Counter
from typing import Literal

from pydantic import StrictFloat, StrictInt
from guarded_profile import create_guarded_profile
from parametric_sketch import END_FLAGS, read_profile_constraints, read_profile_geometry
from solidedge_mcp.backends.profile_path import COINCIDENT_TOLERANCE


def plan_circle(x, y, diameter, diameter_variable, x_variable, y_variable):
    if (
        any(isinstance(v, bool) or not math.isfinite(v) for v in (x, y, diameter))
        or diameter / 2 <= COINCIDENT_TOLERANCE
    ):
        raise ValueError(
            "Supply finite coordinates and a positive radius above tolerance"
        )
    legs = []
    values = {diameter_variable: diameter}
    start = (0.0, 0.0)
    for axis, value, name, end in (
        ("x", x, x_variable, (x, 0.0)),
        ("y", y, y_variable, (x, y)),
    ):
        if value == 0:
            if name is not None:
                raise ValueError(f"Omit the {axis} variable at zero offset")
            continue
        if abs(value) <= COINCIDENT_TOLERANCE or name is None:
            raise ValueError(
                f"Nonzero {axis} offset requires a name and a length above tolerance"
            )
        legs.append((axis, name, start, end))
        values[name] = abs(value)
        start = end
    if any(
        not isinstance(n, str) or not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*", n)
        for n in values
    ) or len({n.casefold() for n in values}) != 1 + len(legs):
        raise ValueError("Supply distinct variable identifiers")
    return legs, values


def draw_circle(profile, variables, x, y, diameter, diameter_variable, legs):
    circle = profile.Circles2d.AddByCenterRadius(x, y, diameter / 2)
    r = profile.Relations2d
    lines = []
    for axis, name, start, end in legs:
        line = profile.Lines2d.AddBy2Points(*start, *end)
        profile.ToggleConstruction(line)
        if lines:
            r.AddKeypoint(lines[-1][1], 1, line, 0)
        else:
            r.AddKeypointFix(line, 0)
        if axis == "x":
            r.AddHorizontal(line)
        else:
            r.AddVertical(line)
        lines.append((name, line))
    if lines:
        r.AddKeypoint(circle, 0, lines[-1][1], 1)
    else:
        r.AddKeypointFix(circle, 0)

    def drive(name, dim):
        if not dim.Constraint:
            dim.Constraint = True
        variables.PutName(dim, name)
        if not dim.Constraint or variables.GetDisplayName(dim) != name:
            raise RuntimeError(f"Driver {name} did not verify")

    drive(diameter_variable, profile.Dimensions.AddRadialDiameter(circle))
    for name, line in lines:
        drive(name, profile.Dimensions.AddLength(line))


def build_circle(profile, variables, x, y, diameter, diameter_variable, legs):
    draw_circle(profile, variables, x, y, diameter, diameter_variable, legs)
    return profile.End(END_FLAGS)


def verify_circle(doc, profile, x, y, diameter, legs, values):
    geo = read_profile_geometry(profile, include_circles=True)
    con = read_profile_constraints(doc, profile, include_circles=True)
    if len(geo["circles"]) != 1 or len(geo["lines"]) != len(legs) or geo["points"]:
        raise RuntimeError("Unexpected circle profile elements")
    c = geo["circles"][0]
    if (
        c["construction"]
        or not math.dist(c["center"], (x, y)) <= 1e-9
        or not math.isclose(c["radius"], diameter / 2, abs_tol=1e-9)
    ):
        raise RuntimeError("Circle geometry changed")
    expected = []

    def relation(kind, *keys):
        expected.append((kind, tuple(sorted(keys))))

    last = None
    for axis, _, a, b in legs:
        matches = [
            line["index"]
            for line in geo["lines"]
            if line["construction"]
            and math.dist(line["start"], a) <= 1e-9
            and math.dist(line["end"], b) <= 1e-9
        ]
        if len(matches) != 1:
            raise RuntimeError("Centre construction line changed")
        i = matches[0]
        if last:
            relation("keypoint coincidence", last, ("line", i, 0))
        else:
            relation("fix", ("line", i, 0))
        relation("horizontal" if axis == "x" else "vertical", ("line", i, -1))
        last = ("line", i, 1)
    if last:
        relation("keypoint coincidence", last, ("circle", 1, 0))
    else:
        relation("fix", ("circle", 1, 0))
    got = Counter(
        (
            r["type"],
            tuple(
                sorted((d["element"], d["index"], d["keypoint"]) for d in r["related"])
            ),
        )
        for r in con["relations"]
    )
    if got != Counter(expected):
        raise RuntimeError("Unexpected circle constraint participants")
    remaining = values.copy()
    for d in con["dimensions"]:
        if not d["driving"] or not math.isclose(
            remaining.pop(d["name"]), d["value_m"], abs_tol=1e-9
        ):
            raise RuntimeError("Circle driver changed")
    if remaining:
        raise RuntimeError("Missing circle drivers")
    return dict(geometry=geo, constraints=con)


def se_create_parametric_circle(
    target_token: str,
    diameter: StrictFloat,
    diameter_variable: str,
    center_x: StrictFloat = 0.0,
    center_y: StrictFloat = 0.0,
    x_variable: str | None = None,
    y_variable: str | None = None,
    plane: Literal["XY", "YZ", "XZ"] | StrictInt = "XY",
) -> dict:
    """Create and queue one Ordered circle in local sketch metres. Supply a diameter name and one name per nonzero centre coordinate. Offset drivers are positive lengths, with direction set by the signed initial coordinates. Zero coordinates stay fixed. Inspect any partial write before further actions."""
    legs, values = plan_circle(
        center_x, center_y, diameter, diameter_variable, x_variable, y_variable
    )
    return create_guarded_profile(
        target_token,
        plane,
        values,
        lambda p, v: build_circle(
            p, v, center_x, center_y, diameter, diameter_variable, legs
        ),
        lambda doc, p: verify_circle(
            doc, p, center_x, center_y, diameter, legs, values
        ),
    )
