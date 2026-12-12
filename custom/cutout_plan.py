"""Plan disjoint, fully engaged profiles before any native writes."""

import math
import re
from dataclasses import dataclass
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StrictFloat
from parametric_circle import plan_circle
from polygon_plan import Driver, EPS, Point, Vertices, compile_polygon, intersects


class CircleCut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["circle"]
    center: Point
    diameter: StrictFloat
    diameter_variable: str
    x_variable: str | None = None
    y_variable: str | None = None


class PolygonCut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["polygon"]
    vertices: Vertices
    drivers: list[Driver]


Section = Annotated[CircleCut | PolygonCut, Field(discriminator="kind")]
Sections = Annotated[list[Section], Field(min_length=2, max_length=32)]


@dataclass
class Loop:
    spec: CircleCut | PolygonCut
    data: tuple
    area: float
    names: list[str]


def compile_loop(spec):
    if isinstance(spec, CircleCut):
        data = plan_circle(
            *spec.center,
            spec.diameter,
            spec.diameter_variable,
            spec.x_variable,
            spec.y_variable,
        )
        return Loop(spec, data, math.pi * (spec.diameter / 2) ** 2, list(data[1]))
    path, spans, area = compile_polygon(spec.vertices, spec.drivers)
    return Loop(spec, (path, spans), abs(area), [d.name for d in spec.drivers])


def inside(point, path):
    x, y = point
    result = False
    for edge in path:
        a, b = edge.start, edge.end
        if (a[1] > y) != (b[1] > y) and x < a[0] + (b[0] - a[0]) * (y - a[1]) / (
            b[1] - a[1]
        ):
            result = not result
    return result


def distance(point, edge):
    a, b = edge.start, edge.end
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(
        0.0,
        min(
            1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / (dx * dx + dy * dy)
        ),
    )
    return math.dist(point, (a[0] + t * dx, a[1] + t * dy))


def conflict(first, second):
    a, b = first.spec, second.spec
    if isinstance(a, CircleCut):
        if isinstance(b, CircleCut):
            return math.dist(a.center, b.center) <= (a.diameter + b.diameter) / 2 + EPS
        path = second.data[0]
        return inside(a.center, path) or any(
            distance(a.center, e) <= a.diameter / 2 + EPS for e in path
        )
    if isinstance(b, CircleCut):
        return conflict(second, first)
    left, right = first.data[0], second.data[0]
    return (
        inside(left[0].start, right)
        or inside(right[0].start, left)
        or any(intersects(i.start, i.end, j.start, j.end) for i in left for j in right)
    )


def plan_cut(sections, termination, direction, thickness, depth, depth_variable):
    if not 2 <= len(sections) <= 32 or direction not in ("Normal", "Reverse"):
        raise ValueError("Supply 2 to 32 sections and an explicit cut direction")
    if not math.isfinite(thickness) or thickness <= EPS:
        raise ValueError("Supply a finite positive material thickness")
    names = []
    if termination == "finite":
        if (
            depth is None
            or not math.isfinite(depth)
            or not EPS < depth < thickness - EPS
        ):
            raise ValueError(
                "Finite depth must be positive and less than material thickness"
            )
        if not depth_variable or not re.fullmatch(
            r"[A-Za-z_][A-Za-z_0-9]*", depth_variable
        ):
            raise ValueError("Name the finite depth driver")
        names.append(depth_variable)
    elif (
        termination != "through_all" or depth is not None or depth_variable is not None
    ):
        raise ValueError("Through-all takes no depth or depth variable")
    loops = []
    for spec in sections:
        loop = compile_loop(spec)
        if any(conflict(loop, other) for other in loops):
            raise ValueError("Profiles must not intersect, touch or nest")
        loops.append(loop)
        names.extend(loop.names)
    if len(set(n.casefold() for n in names)) != len(names):
        raise ValueError("Give each dimension a distinct name before linking")
    removed = math.fsum(loop.area for loop in loops) * (
        depth if depth is not None else thickness
    )
    if not math.isfinite(removed) or removed <= 0:
        raise ValueError("Invalid removal volume")
    return loops, names, removed
