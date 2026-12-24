"""Four-hole layouts driven by two included edges and two center distances."""

import math

from ..constants import FaceQueryConstants

_TOL = 1e-8
_LINE = 167551109  # Solid Edge Geometry GNTTypePropertyConstants.igLine
_NAMES = ("left", "bottom", "pitch_x", "pitch_y")


def validate(layout, positions, x, y):
    if positions is not None or x or y:
        raise ValueError("Use edge_layout instead of positions or x and y.")
    if len(layout) != 4 or not all(
        type(v) in (float, int) and math.isfinite(v) and v > 0 for v in layout
    ):
        raise ValueError("Use four positive finite distances [left, bottom, pitch_x, pitch_y].")


def _rectangle(lines):
    if len(lines) != 4:
        return None
    xs, ys = zip(*(pt for a, b, _ in lines for pt in (a, b)), strict=True)
    lo, hi = min(xs), max(xs)
    base, top = min(ys), max(ys)
    corners = ((lo, base), (hi, base), (hi, top), (lo, top))
    sides = []
    for i, c in enumerate(corners):
        end = corners[(i + 1) % 4]
        matches = [
            e
            for a, b, e in lines
            if any(math.dist(c, u) < _TOL and math.dist(end, v) < _TOL for u, v in ((a, b), (b, a)))
        ]
        if len(matches) != 1:
            return None
        sides.append(matches[0])
    return lo, base, hi, top, sides[3], sides[0]


def locate(model, plane, layout, diameter):
    origin = plane.GetRootPoint(())
    normal = plane.GetNormal(())
    axis = plane.GetReferenceDirection(())
    nx, ny, nz = normal
    ax, ay, az = axis
    vertical = (ny * az - nz * ay, nz * ax - nx * az, nx * ay - ny * ax)

    def project(xyz, direction):
        return sum((q - o) * v for q, o, v in zip(xyz, origin, direction, strict=True))

    def local(vertex):
        xyz = vertex.GetPointData(())
        return project(xyz, axis), project(xyz, vertical)

    matches = []
    for face in model.Body.Faces(FaceQueryConstants.igQueryPlane):
        point, n = face.Geometry.GetPlaneData((), ())
        if (
            abs(project(point, normal)) > _TOL
            or min(math.dist(n, normal), math.dist(n, tuple(-v for v in normal))) > _TOL
        ):
            continue
        outer = [loop for loop in face.Loops if loop.IsOuterLoop]
        if len(outer) != 1 or outer[0].Edges.Count != 4:
            continue
        rect = _rectangle(
            [
                (local(e.StartVertex), local(e.EndVertex), e)
                for e in outer[0].Edges
                if e.Geometry.Type == _LINE
            ]
        )
        if rect:
            matches.append(rect)
    if len(matches) != 1:
        raise ValueError("Select a plane on one rectangular face aligned with its local axes.")
    lo, base, hi, top, left, bottom = matches[0]
    dx, dy, sx, sy = layout
    x, y = lo + dx, base + dy
    if min(dx, dy, hi - x - sx, top - y - sy) <= diameter / 2 + _TOL:
        raise ValueError("Keep the full bore or recess inside the rectangular face.")
    return [(x, y), (x + sx, y), (x + sx, y + sy), (x, y + sy)], (left, bottom)


def include(profile, edges):
    for edge in edges:
        profile.IncludeEdge(edge)
    if profile.Lines2d.Count != 2 or profile.Relations2d.Count != 2:
        raise RuntimeError("Cannot include both associative reference edges.")
    for line in profile.Lines2d:
        if not profile.IsConstructionElement(line):
            profile.ToggleConstruction(line)


def constrain(doc, profiles, points, layout):
    p = profiles[0]
    holes = [pr.Holes2d.Item(1) for pr in profiles]
    for i, j in ((0, 1), (3, 2)):
        p.Relations2d.AddHorizontalAlign(holes[i], 0, holes[j], 0)
    for i, j in ((0, 3), (1, 2)):
        p.Relations2d.AddVerticalAlign(holes[i], 0, holes[j], 0)
    x, y = points[0]
    dx, dy, sx, sy = layout
    targets = (
        (p.Lines2d.Item(1), x - dx, y, False, -0.55 * sy),
        (p.Lines2d.Item(2), x, y - dy, False, 0.55 * sx),
        (holes[1], x + sx, y, True, -0.4 * sy),
        (holes[3], x, y + sy, True, 0.4 * sx),
    )
    dims = []
    for obj, u, v, center, track in targets:
        dim = p.Dimensions.AddDistanceBetweenObjects(holes[0], x, y, 0, True, obj, u, v, 0, center)
        if not center:
            # Measure perpendicular to the included edge, not along its length.
            dim.MeasurementAxisDirection = True
        if not dim.Constraint:
            dim.Constraint = True
        dim.TrackDistance = track
        dims.append(dim)
    doc.Recompute()
    if p.Relations2d.Count != 6 or any(
        not d.Constraint or abs(d.Value - v) > _TOL for d, v in zip(dims, layout, strict=True)
    ):
        raise RuntimeError(
            "Edge layout dimensions or alignment relations did not survive regeneration."
        )
    return {name: doc.Variables.GetDisplayName(dim) for name, dim in zip(_NAMES, dims, strict=True)}
