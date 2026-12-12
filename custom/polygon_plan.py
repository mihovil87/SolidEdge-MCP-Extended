"""Compile a simple line loop into independent horizontal and vertical spans."""

import math
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt
from solidedge_mcp.backends.profile_path import (
    COINCIDENT_TOLERANCE,
    plan_profile,
    signed_area,
)

Point = tuple[StrictFloat, StrictFloat]
Vertices = Annotated[list[Point], Field(min_length=3, max_length=128)]
Axis = Literal["x", "y"]
EPS = max(1e-9, COINCIDENT_TOLERANCE)


class Driver(BaseModel):
    model_config = ConfigDict(extra="forbid")
    edge: Annotated[StrictInt, Field(ge=1)]
    axis: Axis
    name: Annotated[str, Field(pattern=r"^[A-Za-z_][A-Za-z_0-9]*$")]


@dataclass(frozen=True)
class Span:
    edge: int
    axis: Axis
    start: Point
    end: Point
    construction: bool
    name: str | None

    @property
    def length(self):
        return math.dist(self.start, self.end)


def side(a, b, p):
    dx, dy = b[0] - a[0], b[1] - a[1]
    return (dx * (p[1] - a[1]) - dy * (p[0] - a[0])) / math.hypot(dx, dy)


def intersects(a, b, c, d):
    for i in (0, 1):
        if (
            max(min(a[i], b[i]), min(c[i], d[i]))
            > min(max(a[i], b[i]), max(c[i], d[i])) + EPS
        ):
            return False
    for p, q, r, s in ((a, b, c, d), (c, d, a, b)):
        u, v = side(p, q, r), side(p, q, s)
        if min(u, v) > EPS or max(u, v) < -EPS:
            return False
    return True


def compile_polygon(vertices: Vertices, drivers: list[Driver]):
    if not 3 <= len(vertices) <= 128 or any(
        len(p) != 2 or any(isinstance(v, bool) or not math.isfinite(v) for v in p)
        for p in vertices
    ):
        raise ValueError("Supply 3 to 128 finite XY vertices")
    if math.dist(vertices[0], vertices[-1]) <= EPS:
        raise ValueError("Do not repeat the first vertex")
    path = plan_profile(vertices[0], [{"to": p} for p in vertices[1:]], closed=True)
    names = {(d.edge, d.axis): d.name for d in drivers}
    if len(names) != len(drivers) or len({d.name.casefold() for d in drivers}) != len(
        drivers
    ):
        raise ValueError("Duplicate span or variable")
    spans = []
    for i, line in enumerate(path):
        a, b = line.start, line.end
        if math.dist(a, b) <= EPS or abs(side(a, b, path[i - 1].start)) <= EPS:
            raise ValueError("Short, collinear or overlapping adjacent edges")
        for j in range(i - 1):
            if j == 0 and i == len(path) - 1:
                continue
            if intersects(a, b, path[j].start, path[j].end):
                raise ValueError(f"Edges {j + 1} and {i + 1} intersect or touch")
        corner = (b[0], a[1])
        for axis, p, q in (("x", a, corner), ("y", corner, b)):
            if p == q:
                continue
            if math.dist(p, q) <= EPS:
                raise ValueError("Ambiguous near-axis edge")
            spans.append(
                Span(
                    i + 1,
                    axis,
                    p,
                    q,
                    corner not in (a, b),
                    names.pop((i + 1, axis), None),
                )
            )
    area = signed_area(path)
    if not math.isfinite(area) or abs(area) <= EPS**2:
        raise ValueError("Degenerate area")
    if names or any(
        sum(s.name is None and s.axis == axis for s in spans) != 1
        for axis in ("x", "y")
    ):
        raise ValueError("Name every nonzero span except one per axis for closure")
    return path, spans, area
