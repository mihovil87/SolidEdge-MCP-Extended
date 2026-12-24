"""Native edge references and driving dimensions for a 2 by 2 hole group."""

from unittest.mock import MagicMock

import pytest

from solidedge_mcp.backends.features import _hole_layout as layout
from solidedge_mcp.tools.features import _holes as tools

SPEC = [0.025, 0.025, 0.02, 0.03]


@pytest.mark.parametrize(
    "bad",
    [
        [],
        [1, 2, 3],
        [1, 2, 3, 4, 5],
        [0, 2, 3, 4],
        [-1, 2, 3, 4],
        [True, 2, 3, 4],
        [1, 2, float("inf"), 4],
        [1, 2, 3, float("nan")],
    ],
)
def test_invalid_layout(bad):
    with pytest.raises(ValueError):
        layout.validate(bad, None, 0, 0)


@pytest.mark.parametrize("extra", [dict(x=0.01), dict(y=0.02), dict(positions=[[0, 0], [1, 1]])])
def test_conflict(extra):
    result = tools.create_hole(
        hole_type="regular", diameter=0.004, depth=0.01, edge_layout=SPEC, **extra
    )
    assert result["stage"] == "preflight" and not result["may_have_modified"]


def test_no_legacy_layout():
    assert "error" in tools.create_hole(edge_layout=SPEC)


@pytest.fixture
def front():
    model, plane, face, loop = (MagicMock() for _ in range(4))
    plane.GetRootPoint.return_value = (0, -0.05, 0)
    plane.GetNormal.return_value = (0, -1, 0)
    plane.GetReferenceDirection.return_value = (1, 0, 0)
    model.Body.Faces.return_value = [face]
    face.Geometry.GetPlaneData.return_value = ((0, -0.05, 0), (0, 1, 0))
    face.Loops = [MagicMock(IsOuterLoop=False), loop]
    loop.IsOuterLoop = True
    pts = [(-0.05, -0.05, 0), (0.05, -0.05, 0), (0.05, -0.05, 0.1), (-0.05, -0.05, 0.1)]
    edges = []
    for i, pt in enumerate(pts):
        e = MagicMock()
        e.Geometry.Type = layout._LINE
        e.StartVertex.GetPointData.return_value = pts[(i + 1) % 4]
        e.EndVertex.GetPointData.return_value = pt
        edges.append(e)
    loop.Edges.Count = 4
    loop.Edges.__iter__.return_value = edges[::-1]
    return model, plane, edges


def test_local_coordinates_and_edge_identity(front):
    m, p, e = front
    points, refs = layout.locate(m, p, SPEC, 0.0036)
    assert refs == (e[3], e[0])
    for pt, expected in zip(
        points, [(-0.025, 0.025), (-0.005, 0.025), (-0.005, 0.055), (-0.025, 0.055)], strict=True
    ):
        assert pt == pytest.approx(expected)


@pytest.mark.parametrize("case", ["offset", "ambiguous", "arc", "short", "outside", "touch"])
def test_unusable_face(front, case):
    m, p, e = front
    if case == "offset":
        p.GetRootPoint.return_value = (0, 0, 0)
    if case == "ambiguous":
        m.Body.Faces.return_value *= 2
    if case == "arc":
        e[3].Geometry.Type = 0
    if case == "short":
        e[1].StartVertex.GetPointData.return_value = (0.05, -0.05, 0.09)
    spec = [0.01, 0.02, 0.08, 0.03] if case == "touch" else SPEC
    with pytest.raises(ValueError):
        layout.locate(m, p, spec, 0.02 if case == "touch" else 0.06 if case == "outside" else 0.004)


@pytest.mark.parametrize("fail", [None, "relation", "dimension"])
def test_layout_drivers(fail):
    doc = MagicMock()
    ps = [MagicMock() for _ in range(4)]
    p = ps[0]
    p.Relations2d.Count = 5 if fail == "relation" else 6
    dims = [MagicMock(Value=v, Constraint=False) for v in SPEC]
    if fail == "dimension":
        dims[0].Value = 0.009
    p.Dimensions.AddDistanceBetweenObjects.side_effect = dims
    doc.Variables.GetDisplayName.side_effect = ["a", "b", "c", "d"]
    if fail:
        with pytest.raises(RuntimeError):
            layout.constrain(doc, ps, [(0.01, 0.02)], SPEC)
        return
    assert layout.constrain(doc, ps, [(0.01, 0.02)], SPEC) == dict(
        left="a", bottom="b", pitch_x="c", pitch_y="d"
    )
    assert all(t.Constraint for t in dims)
    assert all(t.MeasurementAxisDirection is True for t in dims[:2])
    assert p.Relations2d.AddHorizontalAlign.call_count == 2
    assert p.Relations2d.AddVerticalAlign.call_count == 2
