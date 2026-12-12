from unittest.mock import Mock
import pytest
import parametric_circle as circle
import guarded_profile as guard
import parametric_sketch as sketch


@pytest.mark.parametrize(
    "x,y", [(0, 0), (0.02, 0), (0, -0.01), (-0.02, 0.03), (0.02, -0.03), (-0.02, -0.03)]
)
def test_circle_build(x, y):
    legs, values = circle.plan_circle(
        x, y, 0.012, "Dia", "CX" if x else None, "CY" if y else None
    )
    p, v = Mock(), Mock()
    p.End.return_value = 0
    v.GetDisplayName.side_effect = list(values)
    assert circle.build_circle(p, v, x, y, 0.012, "Dia", legs) == 0
    c = p.Circles2d.AddByCenterRadius.return_value
    p.Circles2d.AddByCenterRadius.assert_called_once_with(x, y, 0.006)
    p.Dimensions.AddRadialDiameter.assert_called_once_with(c)
    assert (
        p.Dimensions.AddLength.call_count
        == len(legs)
        == p.ToggleConstruction.call_count
    )
    assert p.Relations2d.AddHorizontal.call_count == int(bool(x))
    assert p.Relations2d.AddVertical.call_count == int(bool(y))
    assert p.Relations2d.AddKeypoint.call_count == len(legs)
    if not legs:
        p.Relations2d.AddKeypointFix.assert_called_once_with(c, 0)
    else:
        assert legs[0][2] == (0, 0) and legs[-1][3] == (x, y)
        assert p.Relations2d.AddKeypoint.call_args.args[:2] == (c, 0)
    p.End.assert_called_once_with(13)


@pytest.mark.parametrize(
    "args",
    [
        (0, 0, 0.01, "dia", "x", None),
        (0, 0, 0.01, "dia", None, "y"),
        (0.1, 0, 0.01, "dia", None, None),
        (0, 0.1, 0.01, "dia", None, None),
        (0.1, 0.2, 0.01, "dia", "X", "x"),
        (0.1, 0, 0.01, "dia", "Dia", None),
        (0.1, 0, 0.01, "dia", "dia", None),
        (0, 0, 0, "d", None, None),
        (0, 0, -0.01, "d", None, None),
        (0, 0, 1e-8, "d", None, None),
        (0, 0, float("inf"), "d", None, None),
        (float("nan"), 0, 0.01, "d", "x", None),
        (0, 0, 0.01, "a b", None, None),
        (0, 1e-10, 0.01, "d", None, "y"),
        (True, 0, 0.01, "d", "x", None),
    ],
)
def test_reject_before_com(args, monkeypatch):
    live = Mock()
    monkeypatch.setattr(guard, "live_target", live)
    x, y, d, dn, xn, yn = args
    with pytest.raises(ValueError):
        circle.se_create_parametric_circle("token", d, dn, x, y, xn, yn)
    live.assert_not_called()


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "shift",
        "radius",
        "flag",
        "key",
        "dimension",
        "missing",
        "extra",
        "code",
        "identity",
        "queue",
        "name",
    ],
)
def test_circle_transaction(fault, monkeypatch):
    doc, p, c, r, d = [Mock() for _ in range(5)]

    def items(*objs):
        collection = Mock(Count=len(objs))
        collection.Item.side_effect = lambda i: objs[i - 1]
        return collection

    c.GetCenterPoint.return_value = (0.01 if fault == "shift" else 0.0, 0.0)
    c.Radius = 0.02 if fault == "radius" else 0.005
    r.Type = -902087584
    r.GetRelatedObjectCount.return_value = 1
    r.GetRelatedObject.return_value = (c, 1 if fault == "key" else 0)
    d.Constraint = True
    d.Value = 0.004 if fault == "dimension" else 0.01
    d.DimensionType = 4
    p.Circles2d = items(c, c) if fault == "extra" else items(c)
    p.Circles2d.AddByCenterRadius.return_value = c
    p.IsConstructionElement.return_value = fault == "flag"
    p.Lines2d = items()
    p.Points2d = items()
    p.Relations2d = items(r)
    p.Dimensions = items() if fault == "missing" else items(d)
    p.Dimensions.AddRadialDiameter.return_value = d
    p.End.return_value = -103 if fault == "code" else 0
    doc.Variables.GetDisplayName.return_value = "Dia"
    doc.ProfileSets.Count = 0
    m = Mock(
        active_profile=None, accumulated_profiles=["old"] if fault == "queue" else []
    )

    def create(index):
        doc.ProfileSets.Count = 1
        m.active_sketch = doc.ProfileSets.Item(1)
        m.active_profile = p
        return dict(sketch_id="new")

    m.create_sketch_on_plane_index = create
    monkeypatch.setattr(guard, "sketch_manager", m)
    monkeypatch.setattr(guard, "plane_index", lambda *_: 1)
    monkeypatch.setattr(
        guard,
        "live_target",
        Mock(side_effect=ValueError("identity"))
        if fault == "identity"
        else Mock(return_value=doc),
    )
    monkeypatch.setattr(
        guard.query_manager,
        "_find_variable",
        Mock(return_value=1 if fault == "name" else None),
    )
    monkeypatch.setattr(guard.gencache, "EnsureDispatch", lambda x: x)
    for module in (guard, sketch):
        monkeypatch.setattr(module, "identity", id)
    if fault in ("identity", "queue", "name"):
        with pytest.raises(ValueError):
            circle.se_create_parametric_circle("token", 0.01, "Dia")
        assert doc.ProfileSets.Count == 0
        return
    result = circle.se_create_parametric_circle("token", 0.01, "Dia")
    if fault == "none":
        assert m.accumulated_profiles == [p] and result["validation_code"] == 0
        assert result["geometry"]["circles"][0]["radius"] == 0.005
        assert (
            result["constraints"]["relations"][0]["related"][0]["element"] == "circle"
        )
    else:
        assert (
            "error" in result
            and result["recovery_required"]
            and m.active_profile is None
        )
        assert not m.accumulated_profiles
