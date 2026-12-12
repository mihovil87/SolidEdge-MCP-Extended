"""Compile origin-centred layouts into Stage 5 circles and shared length links."""

import math
import re
from fractions import Fraction
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt
from cutout_plan import CircleCut, plan_cut
from dimension_link import near

Count = Annotated[StrictInt, Field(ge=2, le=32)]
Length = Annotated[StrictFloat, Field(gt=0, allow_inf_nan=False)]


class Layout(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Linear(Layout):
    kind: Literal["linear"]
    axis: Literal["x", "y"]
    count: Count
    pitch: Length


class Rectangular(Layout):
    kind: Literal["rectangular"]
    columns: Count
    rows: Count
    pitch_x: Length
    pitch_y: Length


class Circular(Layout):
    kind: Literal["circular"]
    count: Annotated[StrictInt, Field(ge=3, le=32)]
    radius: Length
    start_angle_deg: Annotated[StrictFloat, Field(ge=0, lt=360)] = 0


Arrangement = Annotated[Linear | Rectangular | Circular, Field(discriminator="kind")]


def offsets(n):
    return [i - (n - 1) / 2 for i in range(n)]


def layout_data(layout, prefix):
    if isinstance(layout, Linear):
        return {prefix + "Pitch": layout.pitch}, [
            (i, 0) if layout.axis == "x" else (0, i) for i in offsets(layout.count)
        ]
    if isinstance(layout, Rectangular):
        if layout.rows * layout.columns > 32:
            raise ValueError("Maximum 32 circles")
        return {prefix + "PitchX": layout.pitch_x, prefix + "PitchY": layout.pitch_y}, [
            (x, y) for y in offsets(layout.rows) for x in offsets(layout.columns)
        ]
    angles = [
        math.radians(layout.start_angle_deg + 360 * i / layout.count)
        for i in range(layout.count)
    ]
    return {prefix + "Radius": layout.radius}, [
        (math.cos(a), math.sin(a)) for a in angles
    ]


def scaled(name, factor, length):
    # Integer operands avoid locale-sensitive decimal literals in native formulas.
    ratio = Fraction(abs(factor)).limit_denominator(999999)
    if (
        not ratio
        or not near(length * float(ratio), length * abs(factor))
        or not math.isclose(float(ratio), abs(factor), rel_tol=1e-8)
    ):
        raise ValueError("Cannot represent offset accurately")
    expr = name
    if ratio.numerator != 1:
        expr += f" * {ratio.numerator}"
    if ratio.denominator != 1:
        expr += f" / {ratio.denominator}"
    return expr


def compile_arrangement(
    layout, prefix, diameter, termination, direction, thickness, depth
):
    if not re.fullmatch("[a-zA-Z][a-zA-Z0-9_]{0,23}", prefix):
        raise ValueError("Use a short identifier beginning with a letter")
    masters, points = layout_data(layout, prefix)
    sources = list(masters)
    links = {}
    sections = []
    for i, point in enumerate(points, 1):
        center = []
        names = []
        for axis, factor, source in zip("XY", point, (sources[0], sources[-1])):
            if abs(factor) < 1e-14:
                center.append(0.0)
                names.append(None)
            else:
                name = f"{prefix}{axis}{i}"
                names.append(name)
                center.append(factor * masters[source])
                links[name] = scaled(source, factor, masters[source])
        dia = prefix + "Diameter"
        if i > 1:
            links[prefix + f"D{i}"] = dia
            dia = prefix + f"D{i}"
        sections.append(
            CircleCut(
                kind="circle",
                center=tuple(center),
                diameter=diameter,
                diameter_variable=dia,
                x_variable=names[0],
                y_variable=names[1],
            )
        )
    depth_name = prefix + "Depth" if termination == "finite" else None
    loops, _, removed = plan_cut(
        sections, termination, direction, thickness, depth, depth_name
    )
    values = dict(masters)
    for loop in loops:
        values.update(loop.data[1])
    if depth_name:
        values[depth_name] = depth
    return sections, dict(
        centers_m=[c.center for c in sections],
        masters_m=masters,
        values_m=values,
        links=links,
        depth_variable=depth_name,
        planned_removed_mm3=removed * 1e9,
    )
