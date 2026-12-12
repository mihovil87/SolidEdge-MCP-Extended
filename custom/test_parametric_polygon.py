from unittest.mock import Mock

import pytest
from pydantic import ValidationError, TypeAdapter

import guarded_profile as guard
import parametric_polygon as poly
from polygon_plan import Driver, Vertices, compile_polygon

BOX = [(0, 0), (4, 0), (4, 2), (0, 2)]
L = [(0, 0), (4, 0), (4, 3), (3, 3), (3, 1), (0, 1)]
U = [(0, 0), (4, 0), (4, 3), (3, 3), (3, 1), (1, 1), (1, 3), (0, 3)]
STEP = [(0, 0), (4, 0), (4, 1), (3, 1), (3, 2), (2, 2), (2, 3), (0, 3)]
TRAP = [(0, 0), (4, 0), (3, 2), (1, 2)]
OCT = [(1, 0), (3, 0), (4, 1), (4, 3), (3, 4), (1, 4), (0, 3), (0, 1)]
IRREG = [(0, 0), (4, 1), (3, 3), (2, 2), (-1, 3)]


def drivers(points):
    out = []
    for j, axis in enumerate("xy"):
        indices = [
            i + 1
            for i, a in enumerate(points)
            if a[j] != points[(i + 1) % len(points)][j]
        ]
        out.extend(
            Driver(edge=i, axis=axis, name=f"Side{i}{axis}") for i in indices[:-1]
        )
    return out


@pytest.mark.parametrize(
    "points,n", [(BOX, 2), (L, 4), (U, 6), (STEP, 6), (TRAP, 4), (OCT, 10), (IRREG, 8)]
)
@pytest.mark.parametrize("reverse", [False, True])
def test_native_plan(points, n, reverse):
    points = points[::-1] if reverse else points
    path, spans, area = compile_polygon(points, drivers(points))
    assert (area < 0) == reverse and path[-1].end == points[0]
    profile = Mock()
    variables = Mock()
    variables.GetDisplayName.side_effect = [s.name for s in spans if s.name]
    profile.End.return_value = 0
    assert poly.build(profile, variables, path, spans) == 0
    assert profile.Dimensions.AddLength.call_count == n
    assert profile.ToggleConstruction.call_count == 2 * (len(spans) - len(points))
    assert profile.Relations2d.AddKeypoint.call_count == len(points) + 3 * (
        len(spans) - len(points)
    )
    profile.Relations2d.AddKeypointFix.assert_called_once()
    profile.End.assert_called_once_with(13)


@pytest.mark.parametrize(
    "points",
    [
        BOX[:2],
        BOX + [BOX[0]],
        BOX + [(0, float("nan"))],
        BOX + [(float("inf"), 1)],
        [BOX[i] for i in (0, 2, 1, 3)],
        BOX + [(2, 0)],
        BOX + [(4, 0)],
        BOX + [(0, 1)],
        [(0, 0), (2, 0), (1, 0), (1, 1)],
        [(0, 0), (2, 1e-10), (1, 1)],
        BOX * 33,
    ],
)
def test_bad_path(points):
    with pytest.raises(ValueError):
        compile_polygon(points, drivers(points))


@pytest.mark.parametrize(
    "edge,axis,name",
    [(1, "x", "New"), (3, "x", "side2Y"), (2, "x", "New"), (5, "y", "New")],
)
def test_invalid_basis(edge, axis, name):
    with pytest.raises(ValueError):
        compile_polygon(BOX, drivers(BOX) + [Driver(edge=edge, axis=axis, name=name)])
    with pytest.raises(ValueError):
        compile_polygon(BOX, drivers(BOX)[:1])


def test_schema():
    with pytest.raises(ValidationError):
        TypeAdapter(Vertices).validate_python(BOX + [(True, 1)])
    with pytest.raises(ValidationError):
        Driver(edge=True, axis="x", name="A")
    with pytest.raises(ValidationError):
        Driver(edge=1, axis="x", name="A B")


@pytest.fixture
def setup(monkeypatch):
    doc = Mock()
    doc.ProfileSets.Count = 0
    manager = Mock(accumulated_profiles=[], active_profile=None)

    def create(index):
        doc.ProfileSets.Count = 1
        manager.active_profile = Mock()
        manager.active_sketch = doc.ProfileSets.Item(1)
        return {"sketch_id": "S"}

    manager.create_sketch_on_plane_index = create
    monkeypatch.setattr(guard, "sketch_manager", manager)
    monkeypatch.setattr(guard, "identity", id)
    monkeypatch.setattr(guard, "live_target", Mock(return_value=doc))
    monkeypatch.setattr(guard, "plane_index", lambda *_: 1)
    monkeypatch.setattr(guard.query_manager, "_find_variable", Mock(return_value=None))
    monkeypatch.setattr(guard.gencache, "EnsureDispatch", lambda x: x)
    monkeypatch.setattr(poly, "build", Mock(return_value=0))
    monkeypatch.setattr(
        poly,
        "read_profile_geometry",
        lambda _: dict(
            lines=[
                dict(index=BOX.index(a) + 1, start=a, end=b, construction=False)
                for a, b in zip(BOX, BOX[1:] + BOX[:1])
            ]
        ),
    )
    constraints = dict(
        relations=[{}] * 9,
        dimensions=[
            dict(name=d.name, driving=True, value_m=v)
            for d, v in zip(drivers(BOX), (4, 2))
        ],
    )
    monkeypatch.setattr(poly, "read_profile_constraints", lambda *_: constraints)
    return manager, constraints


@pytest.mark.parametrize(
    "mode", ["ok", "end", "dimension", "relation", "stale", "name", "queue", "switch"]
)
def test_guarded_creation(setup, mode):
    manager, constraints = setup
    if mode == "end":
        poly.build.return_value = -103
    if mode == "dimension":
        constraints["dimensions"][0]["driving"] = False
    if mode == "relation":
        constraints["relations"].pop()
    if mode == "stale":
        guard.live_target.side_effect = ValueError("stale")
    if mode == "switch":
        guard.live_target.side_effect = [guard.live_target.return_value] * 3 + [
            ValueError("switch")
        ]
    if mode == "name":
        guard.query_manager._find_variable.return_value = True
    if mode == "queue":
        manager.accumulated_profiles.append("old")
    if mode in ("name", "stale", "queue"):
        with pytest.raises(ValueError):
            poly.se_create_parametric_polygon("token", BOX, drivers(BOX))
        poly.build.assert_not_called()
        return
    result = poly.se_create_parametric_polygon("token", BOX, drivers(BOX))
    if mode == "ok":
        assert manager.accumulated_profiles == [manager.active_profile]
        assert result["signed_area_m2"] == 8
    else:
        assert result["recovery_required"] and "error" in result
        assert manager.active_profile is None and not manager.accumulated_profiles
        if mode == "end":
            assert result["validation_code"] == -103


@pytest.mark.parametrize(
    "fault", ["none", "shift", "flag", "reverse", "duplicate", "nan", "index"]
)
def test_construction_first(fault):
    path, spans, _ = compile_polygon(OCT, drivers(OCT))
    legs = [s for s in spans if s.construction]
    lines = [
        dict(index=i + 1, start=s.start, end=s.end, construction=i < len(legs))
        for i, s in enumerate(legs + path)
    ]
    if fault == "none":
        assert poly.match_lines(lines, path, legs) == list(range(9, 17)) + list(
            range(1, 9)
        )
        return
    if fault == "shift":
        lines[0]["end"] = (0, 0)
    if fault == "flag":
        lines[0]["construction"] = False
    if fault == "reverse":
        lines[0]["start"], lines[0]["end"] = lines[0]["end"], lines[0]["start"]
    if fault == "duplicate":
        lines[1] = lines[0].copy()
    if fault == "nan":
        lines[0]["start"] = (float("nan"), 0)
    if fault == "index":
        lines[0]["index"] = 2
    with pytest.raises(RuntimeError, match="unique native"):
        poly.match_lines(lines, path, legs)
