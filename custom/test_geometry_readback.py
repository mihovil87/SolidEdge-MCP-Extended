"""Synthetic SE2021 automation shapes. No live session or COM activation."""

import math
from types import SimpleNamespace as Obj
from unittest.mock import Mock

import pytest
from geometry_readback import read_selection

ORIGIN = (0.0, 0.0, 0.0)
X = (1.0, 0.0, 0.0)
Z = (0.0, 0.0, 1.0)
LINE = dict(kind="line", length=10)
CIRCLE = dict(kind="circle", center=ORIGIN, axis=Z, radius=5)
PLANE = dict(kind="plane", point=ORIGIN, normal=Z)
CYL = dict(kind="cylinder", point=ORIGIN, axis=Z, radius=5)


def request(predicate=LINE):
    return dict(
        target_token="active",
        body_index=0,
        frame="part",
        unit="mm",
        angle_unit="deg",
        angle_tolerance=0.1,
        distance_tolerance=0.001,
        predicate=predicate,
    )


def collection(items):
    def item(index):
        assert 1 <= index <= len(items)
        return items[index - 1]

    return Obj(Count=len(items), Item=item)


def line():
    return Obj(
        key=[],
        Geometry=Obj(Type=167551109),
        IsClosed=False,
        GetParamExtents=lambda: (2.0, 3.0),
        GetLengthAtParam=lambda a, b: 0.01 * (b - a),
        StartVertex=Obj(GetPointData=lambda buf: ORIGIN),
        EndVertex=Obj(GetPointData=lambda buf: (0.01, 0.0, 0.0)),
    )


def face(*edges):
    return Obj(
        key=[],
        Edges=collection(edges),
        IsParamReversed=False,
        Geometry=Obj(Type=-1909484335, GetPlaneData=lambda a, b: (ORIGIN, Z)),
        GetParamRange=lambda a, b: ((0.0, 0.0), (1.0, 1.0)),
        GetParamOnFace=lambda n, p, b: (p, [True] * n),
        GetNormal=lambda n, p, b: (p, Z),
    )


def fixture():
    edge = line()
    faces = [face(edge), face(edge)]
    edges = [edge]
    body = Obj(
        key=[],
        IsSolid=True,
        Valid=True,
        UpdatesCounter=4,
        Faces=lambda q: collection(faces),
        Edges=lambda q: collection(edges),
    )
    model = Obj(Body=body)
    doc = Obj(
        key=[], Dirty=False, ReadOnly=True, Type=1, ModelingMode=2, Models=collection([model])
    )

    def identity(item):
        # Unhashable COM identity surrogate with equality by underlying object.
        return [id(item.key)]

    context = Mock(return_value=("active", identity(doc), doc))

    def run(predicate=LINE):
        return read_selection(request(predicate), context, identity)

    return Obj(**locals())


def test_shared_edge_references_and_read_only_document():
    f = fixture()
    f.faces[1].Edges = collection([Obj(key=f.edge.key)])
    result = f.run()
    assert result["status"] == "unique"
    assert result["matches"][0]["paths"] == [[0, 0], [1, 0]]
    assert result["physical_count"] == 1
    assert f.context.call_count >= 2 and not f.doc.Dirty


def test_separate_coincident_edges():
    f = fixture()
    f.edges.append(line())
    f.faces[1].Edges = collection([f.edges[1]])
    assert f.run()["status"] == "ambiguous"


@pytest.mark.parametrize("error", ["missing", "foreign", "duplicate", "null", "zero"])
def test_inventory_must_be_complete(error):
    f = fixture()
    if error == "missing":
        f.edges.append(line())
    if error == "foreign":
        f.faces[1].Edges = collection([line()])
    if error == "duplicate":
        f.edges.append(f.edge)
    if error == "null":
        f.edges[0] = None
    if error == "zero":
        f.faces.clear()
    assert f.run()["status"] == "unsupported_readback"


def test_invalid_input_never_touches_session():
    callback = Mock()
    assert read_selection(request() | {"unit": "in"}, callback, id)["status"] == "invalid_request"
    callback.assert_not_called()


@pytest.mark.parametrize("which", ["token", "doc", "model", "type", "mode", "solid", "valid"])
def test_wrong_target_refuses_before_traversal(which):
    f = fixture()
    if which == "token":
        f.context.return_value = ("expired", f.identity(f.doc), f.doc)
    if which == "doc":
        f.doc.key = [1]
    if which == "model":
        f.doc.Models.Count = 2
    if which == "type":
        f.doc.Type = 2
    if which == "mode":
        f.doc.ModelingMode = 1
    if which == "solid":
        f.body.IsSolid = False
    if which == "valid":
        f.body.Valid = False
    f.body.Faces = Mock()
    assert f.run()["status"] == "stale_target"
    f.body.Faces.assert_not_called()


@pytest.mark.parametrize("change", ["document", "token", "body", "counter", "dirty"])
def test_changes_during_read_discard_results(change):
    f = fixture()

    def measure(a, b):
        if change == "document":
            f.doc.key = [1]
        if change == "token":
            f.context.return_value = ("other", f.identity(f.doc), f.doc)
        if change == "body":
            f.body.key = [1]
        if change == "counter":
            f.body.UpdatesCounter += 1
        if change == "dirty":
            f.doc.Dirty = True
        return 0.01

    f.edge.GetLengthAtParam = measure
    result = f.run()
    assert result["status"] == "stale_target" and not result["matches"]


def test_late_com_error_no_retry_or_partial_match():
    f = fixture()
    fail = Mock(side_effect=RuntimeError("test private trace"))
    f.faces[1].Edges.Item = fail
    result = f.run()
    assert result["status"] == "native_failure" and not result["matches"]
    assert "private" not in str(result)
    fail.assert_called_once()


@pytest.mark.parametrize("bad", [None, (), (1, 1), (0, math.nan), (0, 1, 2)])
def test_bad_parameter_extents_never_default(bad):
    f = fixture()
    f.edge.GetParamExtents = lambda: bad
    assert f.run()["status"] == "unsupported_readback"


def mixed(sweep=math.pi):
    f = fixture()
    arc = line()
    arc.Geometry = Obj(Type=167551105, GetCircleData=lambda a, b: (ORIGIN, Z, 0.005))
    arc.GetLengthAtParam = lambda a, b: (sweep * 0.005,)
    arc.StartVertex.GetPointData = lambda buf: (0.005, 0, 0)
    arc.EndVertex.GetPointData = lambda buf: (0.005 * math.cos(sweep), 0.005 * math.sin(sweep), 0)
    f.edges.append(arc)
    for side in f.faces:
        side.Edges = collection(f.edges)
    return f, arc


@pytest.mark.parametrize("sweep", [math.pi / 2, math.pi, 1.5 * math.pi])
def test_arc_counts_but_never_matches_line_or_full_circle(sweep):
    f, arc = mixed(sweep)
    result = f.run()
    assert result["status"] == "unique" and result["physical_count"] == 2
    assert result["matches"][0]["paths"] == [[0, 0], [1, 0]]
    assert f.run(CIRCLE)["status"] == "no_match"
    assert f.run(dict(kind="arc"))["status"] == "invalid_request"
    full = line()
    full.Geometry = arc.Geometry
    full.IsClosed = True
    full.GetLengthAtParam = lambda a, b: math.tau * 0.005
    f.edges.append(full)
    for side in f.faces:
        side.Edges = collection(f.edges)
    result = f.run(CIRCLE)
    assert result["status"] == "unique" and result["physical_count"] == 3
    assert result["matches"][0]["paths"] == [[0, 2], [1, 2]]


@pytest.mark.parametrize("end", [(0, 0, 0), (0, 0, 0.005), (0, 0.005, 0), (0.005, 0, 0)])
def test_contradictory_arc_discards_prior_line(end):
    f, arc = mixed()
    arc.EndVertex.GetPointData = lambda buf: end
    result = f.run()
    assert result["status"] == "unsupported_readback" and not result["matches"]


@pytest.mark.parametrize("sweep", [0, math.tau, math.tau - 1e-12, 3 * math.pi])
def test_unqualified_arc_sweep_is_not_excluded(sweep):
    f, _ = mixed(sweep)
    assert f.run()["status"] == "unsupported_readback"


def test_full_circle_and_arc_refusal():
    f = fixture()
    f.edge.Geometry = Obj(Type=167551105, GetCircleData=lambda a, b: (ORIGIN, Z, 0.005))
    f.edge.IsClosed = True
    f.edge.GetLengthAtParam = lambda a, b: (math.tau * 0.005,)
    assert f.run(CIRCLE)["status"] == "unique"
    f.edge.IsClosed = False
    assert f.run(CIRCLE)["status"] == "unsupported_readback"
    f.edge.IsClosed = True
    f.edge.GetLengthAtParam = lambda a, b: 0.01
    assert f.run(CIRCLE)["status"] == "unsupported_readback"


def test_bore_and_planar_face():
    f = fixture()
    f.faces[1].Geometry = Obj(Type=-114972029, GetCylinderData=lambda a, b: (ORIGIN, Z, 0.005))
    assert f.run(CYL)["matches"][0]["paths"] == [[1]]
    assert f.run(PLANE)["matches"][0]["paths"] == [[0]]
    f.faces[0].IsParamReversed = True
    assert f.run(PLANE)["status"] == "unsupported_readback"
    f.faces[0].GetNormal = lambda n, p, b: (p, (0.0, 0.0, -1.0))
    assert f.run(PLANE)["status"] == "no_match"


def test_trimmed_plane_sample_outside_center():
    f = fixture()
    f.faces[0].GetParamOnFace = lambda n, p, b: (p, [False] + [True] * (n - 1))

    def normal(n, p, b):
        assert list(p) != [0.5, 0.5]
        return p, Z

    f.faces[0].GetNormal = normal
    assert f.run(PLANE)["status"] == "ambiguous"
    f.faces[0].GetParamOnFace = lambda n, p, b: (p, [False] * n)
    assert f.run(PLANE)["status"] == "unsupported_readback"


@pytest.mark.parametrize("invalid", [None, (), (0.0, 0.0), (True, 0.0, 0.0), (0.0, math.nan, 0.0)])
def test_bad_vertex_readback(invalid):
    f = fixture()
    f.edge.StartVertex.GetPointData = lambda buf: invalid
    assert f.run()["status"] == "unsupported_readback"


def test_worker_uses_existing_identity_only(monkeypatch):
    import sys

    from geometry_readback import read_active_selection

    f = fixture()
    worker = Obj(
        _token="active",
        _target=f.identity(f.doc),
        live=Mock(return_value=f.doc),
        identity=f.identity,
    )
    monkeypatch.setitem(sys.modules, "extension", worker)
    assert read_active_selection(request())["status"] == "unique"
    assert worker.live.call_count == 2
    worker.live.reset_mock()
    worker._token = "different"
    assert read_active_selection(request())["status"] == "stale_target"
    worker.live.assert_not_called()


def test_malformed_cylinder_stops_before_next_face():
    f = fixture()
    f.faces[0].Geometry = Obj(Type=-114972029, GetCylinderData=lambda a, b: (ORIGIN, Z, -0.005))
    f.faces[1].Geometry.GetPlaneData = Mock(side_effect=RuntimeError())
    assert f.run(CYL)["status"] == "unsupported_readback"
    f.faces[1].Geometry.GetPlaneData.assert_not_called()


def test_unknown_geometry_is_not_silently_excluded():
    f = fixture()
    f.faces[1].Geometry.Type = 123
    assert f.run(PLANE)["status"] == "unsupported_readback"


def test_recheck_failure_is_not_a_match():
    f = fixture()
    f.context.side_effect = [f.context.return_value, RuntimeError("disconnected")]
    result = f.run()
    assert result["status"] == "native_failure" and result["stage"] == "recheck"
    assert not result["matches"]


def test_readback_uses_no_bounds_or_selection():
    f = fixture()
    f.body.GetRange = Mock(side_effect=RuntimeError())
    f.body.GetExactRange = Mock(side_effect=RuntimeError())
    f.doc.SelectSet = Mock()
    assert f.run()["status"] == "unique"
    assert not f.doc.SelectSet.mock_calls
    f.body.GetRange.assert_not_called()
    f.body.GetExactRange.assert_not_called()

@pytest.mark.parametrize("valid", [(0.25, 0.5), (0.75, 0.5), (0.5, 0.25), (0.5, 0.75)])
def test_plane_with_center_and_quadrant_bores(valid):
    f = fixture()
    face = f.faces[0]
    face.GetParamOnFace = lambda n, p, b: (p, [tuple(p[i:i+2]) == valid for i in range(0, 2*n, 2)])
    face.GetNormal = Mock(side_effect=lambda n, p, b: (p, Z))
    assert f.run(PLANE)["status"] == "ambiguous"
    assert tuple(face.GetNormal.call_args.args[1]) == valid


@pytest.mark.parametrize("fault", ["all_trimmed", "short_mask", "non_bool", "echo"])
def test_plane_extra_samples_still_require_validated_parameters(fault):
    f = fixture()
    face = f.faces[0]

    def response(n, p, b):
        mask = [False] * n
        if fault == "short_mask":
            mask.pop()
        if fault == "non_bool":
            mask[-1] = 1
        if fault == "echo":
            mask[-1] = True
            return list(reversed(p)), mask
        return p, mask

    face.GetParamOnFace = response
    face.GetNormal = Mock()
    assert f.run(PLANE)["status"] == "unsupported_readback"
    face.GetNormal.assert_not_called()
