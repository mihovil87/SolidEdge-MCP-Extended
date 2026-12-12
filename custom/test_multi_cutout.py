import math
from unittest.mock import Mock
import pytest
import multi_cutout as tool
from cutout_plan import CircleCut, PolygonCut, plan_cut
from polygon_plan import Driver


def circle(x, n="A", d=0.004):
    return CircleCut(
        kind="circle",
        center=(x, 0),
        diameter=d,
        diameter_variable=n,
        x_variable=n + "X" if x else None,
    )


def box(x, n="B", r=0.005):
    return PolygonCut(
        kind="polygon",
        vertices=[(x - r, -r), (x + r, -r), (x + r, r), (x - r, r)],
        drivers=[
            Driver(edge=1, axis="x", name=n + "Width"),
            Driver(edge=2, axis="y", name=n + "Height"),
        ],
    )


PAIR = [circle(0), circle(0.02, "B")]


@pytest.mark.parametrize(
    "specs",
    [
        [circle(0), circle(0.004, "C")],
        [circle(0), circle(0.001, "C")],
        [circle(0), box(0)],
        [box(0), circle(0.007)],
        [box(0), box(0.01, "C")],
        [box(0), box(0, "C", 0.001)],
        [box(0), box(0.008, "C")],
        [circle(0, "A"), circle(0.02, "a")],
        [box(0), circle(0.02, "BWidth")],
        PAIR[:1],
        [],
        PAIR * 17,
    ],
)
def test_bad_loops(specs):
    with pytest.raises(ValueError):
        plan_cut(specs, "through_all", "Normal", 0.01, None, None)


@pytest.mark.parametrize(
    "specs",
    [[circle(0), box(0.02)], [box(0.02), circle(0)], [box(0.02), box(0, "C")], PAIR],
)
def test_volume(specs):
    loops, _, v = plan_cut(specs, "finite", "Reverse", 0.01, 0.003, "Depth")
    assert len(loops) == 2
    assert v == pytest.approx(
        0.003
        * sum(
            math.pi * 0.002**2 if isinstance(s, CircleCut) else 0.01**2 for s in specs
        )
    )


@pytest.mark.parametrize(
    "term,t,d,n",
    [
        ("finite", 0.01, None, None),
        ("finite", 0.01, 0.01, "Depth"),
        ("finite", 0.01, -0.001, "Depth"),
        ("finite", 0.01, 0.001, "A"),
        ("finite", 0.01, 0.001, None),
        ("finite", 0.01, 0.001, "a b"),
        ("through_all", 0.01, 0.002, None),
        ("through_all", 0.01, None, "Depth"),
        ("through_all", 0, None, None),
        ("through_all", math.inf, None, None),
        ("other", 0.01, None, None),
    ],
)
def test_bad_extent(term, t, d, n):
    with pytest.raises(ValueError):
        plan_cut(PAIR, term, "Normal", t, d, n)


@pytest.mark.parametrize("kind", ["finite", "through_all"])
@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "queue",
        "collision",
        "stale",
        "profile",
        "switch",
        "native",
        "extent",
        "status",
        "unknown_status",
        "warned",
        "no_removal",
        "partial",
        "badsolid",
        "extra",
    ],
)
def test_cutout(monkeypatch, kind, fault):
    doc, model, feature = Mock(), Mock(), Mock()
    doc.Models.Count = 1
    doc.Models.Item.return_value = model
    cuts = model.ExtrudedCutouts
    cuts.Count = 0
    cuts.Item.return_value = feature
    model.Body.Volume = 1e-4
    finite = kind == "finite"
    feature.Status = {
        "status": 0,
        "unknown_status": (None, "?"),
        "warned": (1216476312, "warning"),
    }.get(fault, (1216476310, None) if finite else 1216476310)
    feature.ExtentType = 0 if fault == "extent" else (13 if finite else 16)
    feature.Name = "Cut"

    def cut(*args):
        if fault == "native":
            raise RuntimeError("native")
        cuts.Count = 2 if fault == "extra" else 1
        model.Body.Volume -= (
            2
            * math.pi
            * 0.002**2
            * (0.004 if finite else 0.01)
            * {"partial": 0.5, "no_removal": 0}.get(fault, 1)
        )
        model.Body.Valid = fault != "badsolid"
        return feature

    cuts.AddFiniteMulti.side_effect = cuts.AddThroughAllMulti.side_effect = cut
    live = Mock(return_value=doc)
    if fault == "stale":
        live.side_effect = ValueError("stale")
    if fault == "switch":
        live.side_effect = [doc] * 2 + [ValueError("switch")]
    monkeypatch.setattr(tool, "live_target", live)
    monkeypatch.setattr(tool, "identity", id)
    monkeypatch.setattr(tool, "plane_index", lambda *_: 1)
    monkeypatch.setattr(tool.gencache, "EnsureDispatch", lambda x: x)
    monkeypatch.setattr(
        tool,
        "sketch_manager",
        Mock(accumulated_profiles=[1] if fault == "queue" else []),
    )
    monkeypatch.setattr(
        tool.query_manager,
        "_find_variable",
        Mock(return_value=1 if fault == "collision" else None),
    )
    monkeypatch.setattr(
        tool,
        "make_profiles",
        Mock(
            side_effect=RuntimeError("profile") if fault == "profile" else None,
            return_value=[1, 2],
        ),
    )
    monkeypatch.setattr(tool, "name_depth", Mock())

    def run():
        return tool.se_create_multi_profile_cutout(
            "T",
            PAIR,
            kind,
            "Reverse",
            0.01,
            0.004 if finite else None,
            "Depth" if finite else None,
        )

    if fault in ("stale", "collision", "queue"):
        with pytest.raises(ValueError):
            run()
        tool.make_profiles.assert_not_called()
        return
    import native_sketch

    monkeypatch.setattr(native_sketch, "identity", id)
    result = run()
    called = cuts.AddFiniteMulti if finite else cuts.AddThroughAllMulti
    assert called.call_count == int(fault not in ("profile", "switch"))
    assert (cuts.AddThroughAllMulti if finite else cuts.AddFiniteMulti).call_count == 0
    if fault == "none":
        assert result["status"] == "verified" and result["removed_mm3"] > 0
        assert called.call_args.args[:3] == (2, (1, 2), 1)
        assert tool.name_depth.call_count == int(finite)
    else:
        assert result["recovery_required"] and "error" in result


@pytest.mark.parametrize(
    "mode", ["ok", "end", "absent", "wrong", "duplicate", "construction", "one_parent"]
)
def test_split(monkeypatch, mode):
    doc = Mock()
    group = doc.ProfileSets.Add.return_value
    profile = group.Profiles.Add.return_value
    profile.End.return_value = -103 if mode == "end" else 0
    monkeypatch.setattr(tool, "live_target", Mock(return_value=doc))
    monkeypatch.setattr(tool.gencache, "EnsureDispatch", lambda x: x)
    monkeypatch.setattr(tool, "draw_circle", Mock())

    def collection(*objects):
        c = Mock(Count=len(objects))
        c.Item.side_effect = lambda i: objects[i - 1]
        return c

    def parent(*xs):
        obj = Mock()
        cs = []
        for x in xs:
            c = Mock(Radius=0.002)
            c.GetCenterPoint.return_value = (x, 0.0)
            cs.append(c)
        obj.Circles2d = collection(*cs)
        obj.Lines2d = collection()
        obj.IsConstructionElement.return_value = mode == "construction"
        return obj

    a, b = parent(0), parent(0.03 if mode == "wrong" else 0.02)
    groups = {"one_parent": [parent(0, 0.02)], "duplicate": [a, a], "absent": [a]}.get(
        mode, [b, a, parent()]
    )
    group.Profiles = collection(*groups)
    group.Profiles.Add.return_value = profile
    loops = plan_cut(PAIR, "through_all", "Normal", 0.01, None, None)[0]
    if mode in ("ok", "one_parent"):
        assert tool.make_profiles(doc, 1, loops, "T") == groups[:2]
    else:
        with pytest.raises(RuntimeError):
            tool.make_profiles(doc, 1, loops, "T")
    doc.ProfileSets.Add.assert_called_once()
    group.Profiles.Add.assert_called_once_with(1)
    profile.End.assert_called_once_with(9)
    assert tool.draw_circle.call_count == 2


@pytest.mark.parametrize("count", [0, 1, 2])
def test_depth_requires_one_match(monkeypatch, count):
    doc, feature = Mock(), Mock()
    dims = [Mock(Value=0.006) for _ in range(count)] + [Mock(Value=0.004)]
    feature.GetDimensions.return_value = (len(dims), dims)
    monkeypatch.setattr(tool.gencache, "EnsureDispatch", lambda x: x)
    monkeypatch.setattr(tool, "Dispatch", lambda x: x)
    doc.Variables.GetDisplayName.return_value = "PocketDepth"
    if count == 1:
        tool.name_depth(doc, feature, 0.006, "PocketDepth")
        doc.Variables.PutName.assert_called_once_with(dims[0], "PocketDepth")
    else:
        with pytest.raises(RuntimeError, match="one identifiable"):
            tool.name_depth(doc, feature, 0.006, "PocketDepth")
        doc.Variables.PutName.assert_not_called()
