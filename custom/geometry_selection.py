"""Pure Stage 1 geometric selection over one fresh, fully measured Part domain.

A reader must verify ownership, face sense, full circles and physical identity.
It supplies one record per physical entity, grouping all zero-based face-local
paths for shared edges. Measurements are in part coordinates, in metres.
The result describes this snapshot only and never authorizes a subsequent write.
"""

import math
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)


def _array(value):
    return tuple(value) if isinstance(value, list) else value


Vector = Annotated[tuple[float, float, float], BeforeValidator(_array)]
Ends = Annotated[tuple[Vector, Vector], BeforeValidator(_array)]
Positive = Annotated[float, Field(gt=0)]
Index = Annotated[int, Field(ge=0)]
Path = Annotated[tuple[Index] | tuple[Index, Index], BeforeValidator(_array)]
Name = Annotated[str, Field(pattern=r"\S")]


def _unit(v):
    magnitude = math.hypot(*v)
    if not magnitude or not math.isfinite(magnitude):
        raise ValueError("Invalid direction")
    return tuple(x / magnitude for x in v)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Plane(StrictModel):
    kind: Literal["plane"]
    point: Vector
    normal: Vector


class Cylinder(StrictModel):
    kind: Literal["cylinder"]
    point: Vector
    axis: Vector
    radius: Positive


class Circle(StrictModel):
    kind: Literal["circle"]
    center: Vector
    axis: Vector
    radius: Positive


class Line(StrictModel):
    kind: Literal["line"]
    endpoints: Ends | None = None
    length: Positive | None = None

    @model_validator(mode="after")
    def check_line(self):
        if self.endpoints is None and self.length is None:
            raise ValueError("Specify line length or endpoints")
        if self.endpoints is not None:
            span = math.dist(*self.endpoints)
            if not math.isfinite(span) or not span:
                raise ValueError("Invalid line span")
        return self


Shape = Annotated[Plane | Cylinder | Circle | Line, Field(discriminator="kind")]


def _check_direction(shape):
    if isinstance(shape, Plane):
        _unit(shape.normal)
    elif isinstance(shape, Cylinder | Circle):
        _unit(shape.axis)


class Request(StrictModel):
    target_token: Name
    body_index: Annotated[int, Field(ge=0, le=0)]
    frame: Literal["part"]
    unit: Literal["mm", "m"]
    angle_unit: Literal["deg", "rad"]
    distance_tolerance: Positive
    angle_tolerance: Positive
    predicate: Shape


class MeasuredArc(StrictModel):
    """Internal evidence for a trimmed edge. Never a request predicate."""

    kind: Literal["arc"]
    center: Vector
    axis: Vector
    radius: Positive
    endpoints: Ends
    length: Positive

    @model_validator(mode="after")
    def check_arc(self):
        axis = _unit(self.axis)
        sweep = self.length / self.radius
        # Reject degenerate and nearly closed trims. These consistency checks
        # are independent of the caller's selection tolerances.
        if not 0 < sweep < math.tau or math.isclose(sweep, math.tau, rel_tol=1e-10):
            raise ValueError("Invalid trim length")
        for endpoint in self.endpoints:
            radial = tuple(a - b for a, b in zip(endpoint, self.center, strict=True))
            if not math.isclose(math.hypot(*radial), self.radius, rel_tol=1e-10):
                raise ValueError("Arc endpoint off radius")
            if not abs(math.sumprod(radial, axis)) <= self.radius * 1e-10:
                raise ValueError("Arc endpoint off plane")
        chord = math.dist(*self.endpoints)
        expected = self.radius * (2 * math.sin(sweep / 2))
        if not 0 < chord < math.inf or not math.isclose(chord, expected, rel_tol=1e-10):
            raise ValueError("Arc chord inconsistent with length")
        return self


class Entity(StrictModel):
    paths: list[Path] = Field(min_length=1)
    method: Name
    geometry: Annotated[Plane | Cylinder | Circle | Line | MeasuredArc, Field(discriminator="kind")]

    @model_validator(mode="after")
    def check_measurement(self):
        shape = self.geometry
        _check_direction(shape)
        if isinstance(shape, Line):
            if shape.endpoints is None or shape.length is None:
                raise ValueError("Incomplete measured line")
            # Internal consistency only. Never widen the matching tolerance.
            if not math.isclose(math.dist(*shape.endpoints), shape.length, rel_tol=1e-12):
                raise ValueError("Inconsistent line span and length")
        return self


class Snapshot(StrictModel):
    target_token: Name
    body_index: Index
    body_count: Index
    ordered_solid: bool
    frame: Literal["part"]
    domain: Literal["edge", "face"]
    expected_count: Index
    coverage: Literal["complete", "unsupported_readback", "native_failure"]
    entities: list[Entity]


def _metres(shape, scale):
    def point(v):
        return tuple(x * scale for x in v)

    if isinstance(shape, Plane):
        return Plane(kind="plane", point=point(shape.point), normal=shape.normal)
    if isinstance(shape, Cylinder):
        return Cylinder(
            kind="cylinder", point=point(shape.point), axis=shape.axis, radius=shape.radius * scale
        )
    if isinstance(shape, Circle):
        return Circle(
            kind="circle", center=point(shape.center), axis=shape.axis, radius=shape.radius * scale
        )
    return Line(
        kind="line",
        endpoints=tuple(map(point, shape.endpoints)) if shape.endpoints else None,
        length=shape.length * scale if shape.length is not None else None,
    )


def _criteria(raw):
    req = Request.model_validate(raw)
    scale = 0.001 if req.unit == "mm" else 1.0
    distance = req.distance_tolerance * scale
    angle = math.radians(req.angle_tolerance) if req.angle_unit == "deg" else req.angle_tolerance
    if not distance or not 0 < angle < math.pi / 2:
        raise ValueError("Invalid tolerance after conversion")
    shape = _metres(req.predicate, scale)
    _check_direction(shape)
    if (
        isinstance(shape, Line)
        and shape.endpoints
        and shape.length is not None
        and abs(math.dist(*shape.endpoints) - shape.length) > distance
    ):
        raise ValueError("Contradictory endpoint and length criteria")
    return req, shape, distance, angle


def _cross(a, b):
    x, y, z = a
    u, v, w = b
    return y * w - z * v, z * u - x * w, x * v - y * u


def _angle(a, b, oriented=False):
    a, b = _unit(a), _unit(b)
    dot = math.sumprod(a, b)
    return math.atan2(math.hypot(*_cross(a, b)), dot if oriented else abs(dot))


def _residuals(spec, actual):
    if isinstance(spec, Line):
        errors = {}
        if spec.length is not None:
            errors["length_m"] = abs(spec.length - actual.length)
        if spec.endpoints:
            a, b = spec.endpoints
            c, d = actual.endpoints
            errors["endpoints_m"] = min(
                max(math.dist(a, c), math.dist(b, d)), max(math.dist(a, d), math.dist(b, c))
            )
        return errors
    if isinstance(spec, Circle):
        return dict(
            center_m=math.dist(spec.center, actual.center),
            radius_m=abs(spec.radius - actual.radius),
            axis_rad=_angle(spec.axis, actual.axis),
        )
    delta = tuple(a - b for a, b in zip(spec.point, actual.point, strict=True))
    if isinstance(spec, Plane):
        return dict(
            offset_m=abs(math.sumprod(delta, _unit(actual.normal))),
            normal_rad=_angle(spec.normal, actual.normal, oriented=True),
        )
    # Distance from the requested station to the measured infinite axis.
    return dict(
        axis_offset_m=math.hypot(*_cross(delta, _unit(actual.axis))),
        radius_m=abs(spec.radius - actual.radius),
        axis_rad=_angle(spec.axis, actual.axis),
    )


def _scan(snapshot, spec, distance, angle):
    if len(snapshot.entities) != snapshot.expected_count:
        raise ValueError("Incomplete physical entity inventory")
    matches, seen = [], set()
    for item in snapshot.entities:
        actual = item.geometry
        face = isinstance(actual, Plane | Cylinder)
        if face != (snapshot.domain == "face"):
            raise ValueError("Wrong entity domain")
        for path in item.paths:
            if len(path) != (1 if face else 2) or path in seen:
                raise ValueError("Invalid or repeated topology path")
            seen.add(path)
        if actual.kind != spec.kind:
            continue
        errors = _residuals(spec, actual)
        if not all(map(math.isfinite, errors.values())):
            raise ValueError("Nonfinite residual")
        if all(v <= (angle if k.endswith("_rad") else distance) for k, v in errors.items()):
            matches.append(item.model_dump(mode="json") | {"residuals": errors})
    return matches


def resolve(request: dict, snapshot: dict) -> dict:
    """Resolve a typed predicate without COM, side effects, ranking or fallback."""
    try:
        req, spec, distance, angle = _criteria(request)
    except (ValueError, ArithmeticError):
        return dict(status="invalid_request", matches=[])
    try:
        data = Snapshot.model_validate(snapshot)
        domain = "face" if isinstance(spec, Plane | Cylinder) else "edge"
        if (
            data.target_token != req.target_token
            or data.body_index != req.body_index
            or data.body_count != 1
            or not data.ordered_solid
            or data.domain != domain
        ):
            return dict(status="stale_target", matches=[])
        if data.coverage != "complete":
            return dict(status=data.coverage, matches=[])
        matches = _scan(data, spec, distance, angle)
    except (ValueError, ArithmeticError):
        return dict(status="unsupported_readback", matches=[])
    status = "no_match" if not matches else "unique" if len(matches) == 1 else "ambiguous"
    return dict(
        status=status,
        matches=matches,
        coverage=data.coverage,
        physical_count=data.expected_count,
        unit="m",
        frame="part",
        distance_tolerance_m=distance,
        angle_tolerance_rad=angle,
    )
