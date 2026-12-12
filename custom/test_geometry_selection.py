"""Stage 1A synthetic measurements only. No CAD connection or server startup."""

import math

import pytest
from geometry_selection import resolve

X, Y, Z = [1, 0, 0], [0, 1, 0], [0, 0, 1]
ORIGIN = [0, 0, 0]
LINE = dict(kind="line", length=30)
ENDS = [[-0.015, 0.01, 0.005], [0.015, 0.01, 0.005]]
EDGE = dict(kind="line", length=0.03, endpoints=ENDS)


def query(predicate=LINE, **changes):
    args = dict(
        target_token="doc",
        body_index=0,
        frame="part",
        unit="mm",
        angle_unit="deg",
        distance_tolerance=0.001,
        angle_tolerance=0.01,
        predicate=predicate,
    )
    return args | changes


def entity(geometry=EDGE, paths=None):
    return dict(paths=paths or [[0, 0]], method="synthetic", geometry=geometry)


def scope(*entities, **changes):
    return (
        dict(
            target_token="doc",
            body_index=0,
            body_count=1,
            ordered_solid=True,
            frame="part",
            domain="edge",
            expected_count=len(entities),
            entities=list(entities),
            coverage="complete",
        )
        | changes
    )


@pytest.mark.parametrize(
    "change",
    [
        {"unit": "inch"},
        {"body_index": False},
        {"body_index": 1},
        {"frame": "assembly"},
        {"distance_tolerance": 0},
        {"distance_tolerance": math.nan},
        {"angle_tolerance": -1},
        {"angle_tolerance": math.inf},
        {"angle_tolerance": 90},
        {"target_token": ""},
        {"angle_unit": None},
        {"occurrence": 0},
        {"distance_tolerance": "1"},
    ],
)
def test_invalid_request(change):
    assert resolve(query(**change), scope())["status"] == "invalid_request"


@pytest.mark.parametrize(
    "predicate",
    [
        dict(kind="line"),
        dict(kind="line", length=-2),
        dict(kind="line", endpoints=[ORIGIN, ORIGIN]),
        dict(kind="line", endpoints=[ORIGIN, X], length=2),
        dict(kind="plane", point=ORIGIN, normal=ORIGIN),
        dict(kind="plane", point=ORIGIN, normal=X, radius=1),
        dict(kind="circle", center=ORIGIN, axis=Z, radius=0),
        dict(kind="cylinder", point=ORIGIN, axis=Z, radius=math.inf),
    ],
)
def test_invalid_predicates(predicate):
    assert resolve(query(predicate), scope())["status"] == "invalid_request"


def test_shared_edge_reversed_endpoints_and_evidence():
    spec = dict(kind="line", endpoints=[[15, 10, 5], [-15, 10, 5]])
    result = resolve(query(spec), scope(entity(paths=[[0, 1], [3, 0]])))
    assert result["status"] == "unique"
    (match,) = result["matches"]
    assert match["paths"] == [[0, 1], [3, 0]]
    assert match["geometry"]["length"] == 0.03
    assert match["method"] == "synthetic"
    assert match["residuals"]["endpoints_m"] == 0


def test_coincident_distinct_edges_never_collapsed_by_position():
    second = entity(paths=[[1, 0]])
    assert resolve(query(), scope(entity(), second))["status"] == "ambiguous"
    assert resolve(query(), scope(entity(), entity()))["status"] == "unsupported_readback"


def test_analytic_block_lengths():
    edges = []
    for axis, length in enumerate([0.03, 0.02, 0.01]):
        for a in [-1, 1]:
            for b in [-1, 1]:
                start = [-0.015, -0.01, -0.005]
                start[(axis + 1) % 3] *= a
                start[(axis + 2) % 3] *= b
                end = start.copy()
                end[axis] += length
                edges.append(
                    entity(
                        dict(kind="line", endpoints=[start, end], length=length),
                        [[len(edges) // 4, len(edges) % 4]],
                    )
                )
    data = scope(*edges)
    result = resolve(query(), data)
    assert result["status"] == "ambiguous" and len(result["matches"]) == 4
    assert resolve(query(LINE | {"length": 31}), data)["status"] == "no_match"
    spec = dict(kind="line", endpoints=ENDS)
    assert resolve(query(spec, unit="m"), data)["status"] == "unique"


def test_plane_orientation_and_in_plane_translation():
    spec = dict(kind="plane", point=[0, 0, 5], normal=Z)
    face = entity(dict(kind="plane", point=[1, 2, 0.005], normal=[0, 0, 2]), [[3]])
    data = scope(face, domain="face")
    assert resolve(query(spec), data)["status"] == "unique"
    assert resolve(query(spec | {"normal": [0, 0, -1]}), data)["status"] == "no_match"
    assert resolve(query(spec | {"point": ORIGIN}), data)["status"] == "no_match"


def test_cylinder_axis_is_a_line_and_circle_center_is_a_point():
    for kind, field, domain, paths in [
        ("cylinder", "point", "face", [[1]]),
        ("circle", "center", "edge", [[1, 2]]),
    ]:
        spec = {"kind": kind, field: ORIGIN, "axis": X, "radius": 4}
        actual = spec | {"axis": [-2, 0, 0], "radius": 0.004}

        def check(point, actual=actual, paths=paths, field=field, domain=domain, spec=spec):
            data = scope(entity(actual | {field: point}, paths), domain=domain)
            return resolve(query(spec), data)["status"]

        assert check(ORIGIN) == "unique"
        assert check(Y) == "no_match"
        assert check(X) == ("unique" if kind == "cylinder" else "no_match")


@pytest.mark.parametrize(
    ("changes", "status"),
    [
        ({"target_token": "other"}, "stale_target"),
        ({"ordered_solid": False}, "stale_target"),
        ({"body_count": 2}, "stale_target"),
        ({"body_index": 1}, "stale_target"),
        ({"domain": "face"}, "stale_target"),
        ({"coverage": "native_failure"}, "native_failure"),
        ({"expected_count": 2}, "unsupported_readback"),
        ({"coverage": "unsupported_readback"}, "unsupported_readback"),
    ],
)
def test_scope_and_partial_results(changes, status):
    for contents in [(), (entity(),)]:
        result = resolve(query(), scope(*contents, **changes))
        assert result["status"] == status
        assert not result["matches"]


@pytest.mark.parametrize(
    "geometry",
    [
        LINE,
        EDGE | {"length": 0.04},
        EDGE | {"endpoints": [X, [math.nan, 0, 0]]},
        dict(kind="spline"),
        dict(kind="plane", normal=X, point=ORIGIN),
    ],
)
def test_unqualified_evidence_fails_closed(geometry):
    data = scope(entity(), entity(geometry, [[2, 0]]))
    assert resolve(query(), data)["status"] == "unsupported_readback"


def test_boundary_does_not_expand_tolerance():
    request = query(
        dict(kind="circle", center=ORIGIN, axis=Z, radius=1), unit="m", distance_tolerance=0.125
    )
    for radius, expected in [(1.125, "unique"), (math.nextafter(1.125, 2), "no_match")]:
        actual = dict(kind="circle", center=ORIGIN, axis=Z, radius=radius)
        assert resolve(request, scope(entity(actual)))["status"] == expected


def test_rotated_cylinder_and_angle_units():
    actual = dict(kind="cylinder", point=[1, 2, 3], axis=[-1, -1, 0], radius=0.004)
    data = scope(entity(actual, [[1]]), domain="face")
    spec = dict(kind="cylinder", point=[2000, 3000, 3000], axis=[1, 1, 0], radius=4)
    assert resolve(query(spec), data)["status"] == "unique"
    spec["axis"] = [1, 1, 0.001]
    assert resolve(query(spec), data)["status"] == "no_match"
    req = query(spec, angle_unit="rad", angle_tolerance=0.001)
    assert resolve(req, data)["status"] == "unique"


def test_reordered_topology_never_reuses_previous_match():
    data = scope(entity())
    first = resolve(query(), data)
    assert first["matches"][0]["paths"] == [[0, 0]]
    circle = dict(kind="circle", center=ORIGIN, axis=Z, radius=0.004)
    data = scope(entity(circle), entity(paths=[[4, 1]]))
    second = resolve(query(), data)
    assert second["matches"][0]["paths"] == [[4, 1]]
    assert resolve(query(), scope(entity(circle)))["status"] == "no_match"


def test_nearer_match_does_not_break_tie():
    spec = dict(kind="circle", center=ORIGIN, axis=Z, radius=4)
    exact = spec | {"radius": 0.004}
    near = exact | {"radius": 0.0040005}
    data = scope(entity(exact), entity(near, [[0, 1]]))
    assert resolve(query(spec), data)["status"] == "ambiguous"


def test_extreme_coordinates_refuse_nonfinite_residual():
    spec = dict(kind="plane", point=[1e308, 0, 0], normal=X)
    actual = spec | {"point": [-1e308, 0, 0]}
    data = scope(entity(actual, [[1]]), domain="face")
    assert resolve(query(spec, unit="m"), data)["status"] == "unsupported_readback"
