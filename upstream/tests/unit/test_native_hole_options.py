"""Regression tests for the optional native Ordered hole route."""

from unittest.mock import MagicMock

import pytest

from solidedge_mcp.backends.features import _native_hole as native
from solidedge_mcp.backends.features._native_hole import plan
from solidedge_mcp.tools.features import _holes as tools


@pytest.mark.parametrize(
    "kind,opts,field,expected",
    [
        (
            "counterbore",
            dict(recess_diameter=0.010, counterbore_depth=0.003),
            "CounterboreDepth",
            0.003,
        ),
        ("countersink", dict(recess_diameter=0.010, countersink_angle=90), "CountersinkAngle", 90),
        ("pointed", dict(bottom_angle=118, depth_reference="tip"), "VBottomDimType", 146),
        ("tapered", dict(taper_ratio=0.05), "TaperMethod", 46),
        ("tapered", dict(taper_angle=3.0), "TaperMethod", 45),
        ("tapered", dict(taper_r=1.0, taper_l=20.0), "TaperMethod", 151),
        (
            "tapped",
            dict(
                thread_description="M6 x 0.75", thread_depth=0.005, thread_minor_diameter=0.005188
            ),
            "ThreadExternalDiameter",
            0.006,
        ),
    ],
)
def test_native_plan(kind, opts, field, expected):
    native, values = plan(kind, 0.006, 0.008, False, opts)
    assert native == {"counterbore": 34, "countersink": 35}.get(kind, 33)
    assert values[field] == expected


@pytest.mark.parametrize(
    "opts",
    [
        dict(hole_type="counterbore", recess_diameter=0.006, counterbore_depth=0.003),
        dict(hole_type="counterbore", recess_diameter=0.010, counterbore_depth=0.008),
        dict(hole_type="countersink", recess_diameter=0.010, countersink_angle=180),
        dict(hole_type="countersink", recess_diameter=0.010, countersink_angle=10),
        dict(hole_type="pointed", bottom_angle=10, depth_reference="tip"),
        dict(hole_type="tapered", taper_ratio=0.5),
        dict(hole_type="tapered", taper_ratio=0.05, taper_angle=3.0),
        dict(
            hole_type="tapped",
            thread_description="M6",
            thread_depth=0.009,
            thread_minor_diameter=0.005,
        ),
        dict(hole_type="regular", method="from_to"),
        dict(hole_type="regular", method="through_all"),
        dict(hole_type="regular", taper_angle=float("nan")),
        dict(hole_type="counterbore"),
        dict(drive_position=True),
        dict(recess_diameter=0.01),
    ],
)
def test_invalid_before_com(monkeypatch, opts):
    manager = MagicMock()
    monkeypatch.setattr(tools, "feature_manager", manager)
    result = tools.create_hole(diameter=0.006, depth=0.008, **opts)
    assert "error" in result
    assert not manager.mock_calls


def test_default_preserved(monkeypatch):
    manager = MagicMock()
    monkeypatch.setattr(tools, "feature_manager", manager)
    tools.create_hole(diameter=0.006, depth=0.008)
    manager.create_hole.assert_called_once_with(
        x=0.0, y=0.0, diameter=0.006, depth=0.008, plane_index=1, direction="Normal"
    )


@pytest.fixture
def ordered(monkeypatch):
    manager = MagicMock()
    monkeypatch.setattr(tools, "feature_manager", manager)
    doc = manager.doc_manager.get_active_document.return_value
    doc.ReadOnly = False
    doc.ModelingMode = 2
    doc.RefPlanes.Count = 3
    doc.Models.Count = 1
    model = doc.Models.Item.return_value
    model.Body.Volume = 0.001
    model.Holes.Count = 0
    data = doc.HoleDataCollection.Add.return_value
    data.GetStartChamfer.return_value = (0, 0.0, 0.0)

    def set_chamfer(*args):
        data.GetStartChamfer.return_value = args

    data.SetStartChamfer.side_effect = set_chamfer
    data.HoleType = 33
    data.HoleDiameter = 0.006
    data.BottomAngle = 0.0
    data.TreatmentType = 44
    profile = doc.ProfileSets.Add.return_value.Profiles.Add.return_value
    profile.End.return_value = 0
    profile.Dimensions.Count = 0
    profile.Holes2d.Item.return_value.GetCenterPoint.return_value = (0.0, 0.0)
    feature = MagicMock()
    feature.Name = "Hole_1"
    feature.HoleData = data
    feature.Status = (1216476310, None)
    feature.CreatePhysicalThread = False
    feature.Depth = 0.008
    feature.Profile = profile

    def add(*args):
        model.Body.Volume = 0.000999
        model.Holes.Count = 1
        return feature

    model.Holes.AddFiniteEx.side_effect = add
    model.Holes.AddThroughAllEx.side_effect = add
    return doc, model, feature


@pytest.mark.parametrize("method,depth", [("finite", 0.008), ("through_all", 0.0)])
def test_reverse_fixed_origin(ordered, method, depth):
    doc, model, hole = ordered
    res = tools.create_hole(
        method=method,
        hole_type="regular",
        diameter=0.006,
        depth=depth,
        direction="Reverse",
        drive_position=True,
    )
    assert res["position_variables"] == {}
    profile = hole.Profile
    profile.Relations2d.AddKeypointFix.assert_called_once_with(profile.Holes2d.Item(1), 0)
    profile.Lines2d.AddBy2Points.assert_not_called()
    add = model.Holes.AddFiniteEx if depth else model.Holes.AddThroughAllEx
    assert add.call_args.args[1] == 1


@pytest.mark.parametrize("axis,x,y", [("x", 0.012, 0.0), ("y", 0.0, -0.012)])
def test_single_axis_driver(ordered, axis, x, y):
    doc, _, hole = ordered
    p = hole.Profile
    p.Holes2d.Item.return_value.GetCenterPoint.return_value = (x, y)
    doc.Variables.GetDisplayName.return_value = "Offset"
    result = tools.create_hole(
        hole_type="regular", diameter=0.006, depth=0.008, x=x, y=y, drive_position=True
    )
    assert result["position_variables"] == {axis: "Offset"}
    p.Lines2d.AddBy2Points.assert_called_once_with(0.0, 0.0, x, y)
    assert p.Relations2d.AddHorizontal.call_count == int(axis == "x")
    assert p.Relations2d.AddVertical.call_count == int(axis == "y")


@pytest.mark.parametrize("failure", ["exception", "null", "unhealthy", "no_cut"])
def test_failed_feature_stops_before_constraints(ordered, failure):
    doc, model, hole = ordered
    add = model.Holes.AddFiniteEx
    if failure == "exception":
        add.side_effect = RuntimeError("native failure")
    elif failure == "null":
        add.side_effect = lambda *args: None
    elif failure == "unhealthy":
        hole.Status = (1216476311, "failed")
    else:
        add.side_effect = lambda *args: hole
    result = tools.create_hole(
        hole_type="regular", diameter=0.006, depth=0.008, drive_position=True
    )
    assert result["stage"] == "feature"
    assert result["may_have_modified"] and result["recovery_required"]
    assert "before retrying" in result["error"]
    add.assert_called_once()
    hole.Profile.Relations2d.AddKeypointFix.assert_not_called()
    doc.Recompute.assert_not_called()


def test_dimension_failure_identifies_partial_hole(ordered):
    _, model, hole = ordered
    hole.Profile.Relations2d.AddKeypointFix.side_effect = RuntimeError("constraint failure")
    result = tools.create_hole(
        hole_type="regular", diameter=0.006, depth=0.008, drive_position=True
    )
    assert result["stage"] == "dimensions" and result["feature"] == "Hole_1"
    assert result["recovery_required"]
    model.Holes.AddFiniteEx.assert_called_once()


def test_thread_failure_preserves_bore_and_native_code(ordered, monkeypatch):
    doc, model, hole = ordered
    monkeypatch.setattr(native.catalog, "installed_book", lambda *a: None)
    monkeypatch.setattr(native.catalog, "rows", lambda *a: [])
    entry = dict(
        Size="M6",
        ThreadNominalDiameter=0.006,
        ThreadMinorDiameter=0.004917,
        ThreadExternalDiameter=0.004773,
        Standard="ISO Metric",
        Units=1,
        SubType="Standard Thread",
    )
    monkeypatch.setattr(native.catalog, "select", lambda *a: (entry, 0.001))
    for key, value in dict(
        entry, TreatmentType=37, ThreadDescription="M6", ThreadDepthMethod=13
    ).items():
        setattr(hole.HoleData, key, value)
    hole.CreatePhysicalThreadAndReturnStatus.return_value = 6
    result = tools.create_hole(
        hole_type="tapped", thread_size="M6", depth=0.008, thread_depth=0.005, physical_thread=True
    )
    assert result["stage"] == "physical_thread" and result["physical_thread_code"] == 6
    assert result["feature"] == "Hole_1" and result["recovery_required"]
    model.Holes.AddFiniteEx.assert_called_once()
    hole.CreatePhysicalThreadAndReturnStatus.assert_called_once_with(True)
    doc.Recompute.assert_called_once()
    hole.Delete.assert_not_called()


@pytest.mark.parametrize("offset,expected", [(0.0, 0.0004), (0.0006, 0.0006)])
def test_default_start_chamfer(ordered, offset, expected):
    _, _, hole = ordered
    data = hole.HoleData
    data.GetStartChamfer.return_value = (0, offset, 45.0 if offset else 0.0)
    result = tools.create_hole(hole_type="regular", diameter=0.006, depth=0.008)
    assert result["start_chamfer"] == dict(offset_m=expected, angle_deg=45.0)
    assert not result["start_chamfer_skipped"]
    data.SetStartChamfer.assert_called_once_with(1, expected, 45.0)


def test_disable_start_chamfer(ordered):
    _, _, hole = ordered
    result = tools.create_hole(
        hole_type="regular", diameter=0.006, depth=0.008, start_chamfer=False
    )
    assert result["start_chamfer"] is None and not result["start_chamfer_skipped"]
    hole.HoleData.SetStartChamfer.assert_not_called()


def test_shallow_entry_skips_auto(ordered):
    _, _, hole = ordered
    hole.Depth = 0.0003
    result = tools.create_hole(hole_type="regular", diameter=0.006, depth=hole.Depth)
    assert result["start_chamfer_skipped"] and result["start_chamfer"] is None
    hole.HoleData.SetStartChamfer.assert_not_called()


def test_start_chamfer_readback_failure(ordered):
    _, _, hole = ordered
    hole.HoleData.SetStartChamfer.side_effect = None
    result = tools.create_hole(hole_type="regular", diameter=0.006, depth=0.008)
    assert result["stage"] == "start_chamfer" and result["recovery_required"]


def test_legacy_rejects_explicit_chamfer():
    assert "error" in tools.create_hole(diameter=0.006, depth=0.008, start_chamfer=True)


@pytest.mark.parametrize("offset,expected", [(0.0, 0.0004), (0.0006, 0.0006)])
@pytest.mark.parametrize("start,neck", [(None, None), (False, None), (None, False)])
def test_counterbore_chamfers_independent(ordered, offset, expected, start, neck):
    _, _, hole = ordered
    data = hole.HoleData
    data.HoleType = native.HoleTypeConstants.igCounterboreHole
    data.CounterboreDiameter = 0.010
    data.CounterboreDepth = 0.003
    data.CounterboreProfileLocationType = 149
    data.GetNeckChamfer.return_value = (0, offset, 60.0 if offset else 0.0)

    def set_neck(*args):
        data.GetNeckChamfer.return_value = args

    data.SetNeckChamfer.side_effect = set_neck
    result = tools.create_hole(
        hole_type="counterbore",
        diameter=0.006,
        depth=0.008,
        recess_diameter=0.010,
        counterbore_depth=0.003,
        start_chamfer=start,
        neck_chamfer=neck,
    )
    assert bool(result["start_chamfer"]) == (start is None)
    assert not result["neck_chamfer_skipped"]
    if neck is None:
        assert result["neck_chamfer"] == dict(offset_m=expected, angle_deg=60.0)
    else:
        assert result["neck_chamfer"] is None
        data.SetNeckChamfer.assert_not_called()


@pytest.mark.parametrize("shoulder,remaining", [(0.0003, 0.002), (0.002, 0.0002)])
def test_neck_chamfer_needs_room(shoulder, remaining):
    data = MagicMock()
    data.GetNeckChamfer.return_value = (0, 0.0004, 60.0)
    assert native._set_neck_chamfer(data, None, shoulder, remaining) is None
    with pytest.raises(ValueError):
        native._set_neck_chamfer(data, True, shoulder, remaining)
    data.SetNeckChamfer.assert_not_called()


@pytest.mark.parametrize("kind", [None, "regular", "countersink", "tapped"])
def test_neck_requires_counterbore(ordered, kind):
    doc, _, _ = ordered
    assert "error" in tools.create_hole(
        hole_type=kind, diameter=0.006, depth=0.008, neck_chamfer=True
    )
    doc.HoleDataCollection.Add.assert_not_called()


def test_neck_readback_mismatch():
    with pytest.raises(RuntimeError, match="Neck"):
        native._verify_chamfer((1, 0.0005, 60.0), dict(offset_m=0.0004, angle_deg=60.0), "Neck")


@pytest.mark.parametrize(
    "positions",
    [
        [],
        [[0, 0]],
        [[0, 0], [0.01]],
        [[0, 0], [0.01, 0.01, 0.01]],
        [[0.01, 0], [0.01, 0]],
        [[0, 0], [float("inf"), 0.01]],
        [[0, 0], [float("nan"), 0]],
        [[0, 0], [True, 0]],
        [[0, 0], [0.006, 0]],
    ],
)
def test_bad_groups_before_com(ordered, positions):
    doc, _, _ = ordered
    res = tools.create_hole(hole_type="regular", diameter=0.006, depth=0.008, positions=positions)
    assert res["stage"] == "preflight" and not res["may_have_modified"]
    assert not doc.mock_calls


@pytest.mark.parametrize(
    "extra",
    [
        dict(x=0.001),
        dict(y=0.001),
        dict(hole_type=None),
        dict(hole_type="counterbore", recess_diameter=0.012, counterbore_depth=0.002),
    ],
)
def test_ambiguous_or_overlapping_recess(ordered, extra):
    doc, _, _ = ordered
    kw = dict(hole_type="regular", diameter=0.006, depth=0.008, positions=[[0, 0], [0.01, 0]])
    res = tools.create_hole(**(kw | extra))
    assert "error" in res and not doc.mock_calls


@pytest.mark.parametrize(
    "failure", [None, "missing", "uncut", "misplaced", "wrong_count", "native"]
)
def test_one_native_group(ordered, failure):
    doc, model, seed = ordered
    points = [[0.0, 0.0], [0.02, 0.0]]
    profiles = doc.ProfileSets.Add.return_value.Profiles
    second = MagicMock()
    second.Holes2d.Item.return_value.GetCenterPoint.return_value = (0.02, 0.0)
    profiles.__iter__.return_value = [seed.Profile, second]
    seed.Profile.Dimensions.__iter__.return_value = [MagicMock(Formula="SharedDiameter")] * 2
    doc.Variables.GetDisplayName.return_value = "PositionX"
    model.Features.Count = 1
    patterns = model.UserDefinedPatterns
    patterns.Count = 0
    member = MagicMock(
        Status=seed.Status,
        Profile=second,
        CreatePhysicalThread=False,
        Depth=seed.Depth,
        HoleData=seed.HoleData,
    )
    for h in [seed, member]:
        h.Faces.return_value.Count = 1
    group = MagicMock(Name=seed.Name, Status=seed.Status)
    group.GetInputFeatures.return_value = (seed, member)
    group.GetNumberOfOccurrences.return_value = (2, 2)

    def group_profiles(n, items, hole):
        assert n == 2 and items == (seed.Profile, second) and hole is seed
        model.Features.Count += 1
        patterns.Count += 1
        if failure == "missing":
            group.GetInputFeatures.return_value = (seed,)
        if failure == "uncut":
            member.Faces.return_value.Count = 0
        if failure == "misplaced":
            second.Holes2d.Item.return_value.GetCenterPoint.return_value = (0.0, 0.0)
        if failure == "wrong_count":
            model.Features.Count += 1
        if failure == "native":
            raise RuntimeError("group creation failed")
        return group

    patterns.AddByProfiles.side_effect = group_profiles
    result = tools.create_hole(hole_type="regular", diameter=0.006, depth=0.008, positions=points)
    model.Holes.AddFiniteEx.assert_called_once()
    patterns.AddByProfiles.assert_called_once()
    if failure:
        assert result["recovery_required"] and result["may_have_modified"]
        assert result["stage"] == ("group" if failure == "native" else "verification")
        return
    assert result["native_container"] == "UserDefinedPattern"
    assert result["positions"] == points and result["hole_count"] == 2
    assert result["diameter_variable"] == "SharedDiameter"
    assert result["position_variables"] == [{}, {"x": "PositionX"}]
    assert not seed.Profile.Visible and not second.Visible
