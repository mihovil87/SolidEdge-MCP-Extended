"""Independent tests for the additive sketch package. No CAD session is required."""
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

import parametric_sketch as sketch


class Collection:
    def __init__(self, values):
        self.values = values

    @property
    def Count(self):
        return len(self.values)

    def Item(self, index):
        return self.values[index - 1]


def test_rectangle_builds_native_driving_relations():
    profile = Mock()
    lines = [Mock() for _ in range(5)]
    profile.Lines2d.AddBy2Points.side_effect = lines
    length, height = Mock(Constraint=False, Value=.36), Mock(Constraint=True, Value=.35)
    profile.Dimensions.AddLength.side_effect = [length, height]
    profile.End.return_value = 0
    variables = Mock()
    variables.GetDisplayName.side_effect = ["PlateWidth", "PlateDepth"]

    assert sketch.build_rectangle(profile, variables, .36, .35, ("PlateWidth", "PlateDepth")) == 0
    assert profile.Lines2d.AddBy2Points.call_args_list[0] == call(-.18, -.175, .18, -.175)
    assert profile.ToggleConstruction.call_args_list == [call(lines[4]), call(profile.Points2d.Add.return_value)]
    relations = profile.Relations2d
    assert relations.AddHorizontal.call_args_list == [call(lines[0]), call(lines[2])]
    assert relations.AddVertical.call_args_list == [call(lines[1]), call(lines[3])]
    assert relations.AddKeypoint.call_args_list[:4] == [
        call(lines[i], 1, lines[(i + 1) % 4], 0) for i in range(4)
    ]
    assert relations.AddKeypoint.call_args_list[-1] == call(lines[4], 2, profile.Points2d.Add.return_value, 0)
    relations.AddFix.assert_called_once_with(profile.Points2d.Add.return_value)
    assert length.Constraint is True
    assert variables.PutName.call_args_list == [call(length, "PlateWidth"), call(height, "PlateDepth")]
    profile.End.assert_called_once_with(13)


def test_token_rejected_before_profile_creation(monkeypatch):
    create = Mock()
    monkeypatch.setattr(sketch.sketch_manager, "create_sketch_on_plane_index", create)
    monkeypatch.setattr(sketch, "writable", Mock(side_effect=ValueError("target mismatch")))
    with pytest.raises(ValueError, match="target mismatch"):
        sketch.se_create_parametric_rectangle("stale", .35, .35, "Width", "Depth")
    create.assert_not_called()


@pytest.mark.parametrize("validation_code", [0, -103])
def test_queues_only_valid_profiles(monkeypatch, validation_code):
    profile = Mock()
    sets = Collection([])
    entry = Mock()
    entry.Delete.side_effect = sets.values.pop
    doc = SimpleNamespace(ProfileSets=sets, RefPlanes=Collection([Mock()]), Variables=Mock())
    manager = SimpleNamespace(active_sketch=None, active_profile=None, active_plane_index=None,
                              active_refaxis=None, accumulated_profiles=[])

    def create(index):
        assert index == 1
        sets.values.append(entry)
        manager.active_sketch = entry
        manager.active_profile = profile
        return {"sketch_id": "test"}

    manager.create_sketch_on_plane_index = create
    monkeypatch.setattr(sketch, "sketch_manager", manager)
    monkeypatch.setattr(sketch, "writable", lambda token: doc)
    monkeypatch.setattr(sketch.doc_manager, "get_active_document", lambda: doc)
    monkeypatch.setattr(sketch.query_manager, "_find_variable", lambda *_: None)
    monkeypatch.setattr(sketch, "identity", id)
    monkeypatch.setattr(sketch, "build_rectangle", lambda *args: validation_code)

    result = sketch.se_create_parametric_rectangle("current", .35, .35, "Width", "Depth", 1)
    assert result["validation_code"] == validation_code
    if validation_code == 0:
        assert manager.accumulated_profiles == [profile]
        assert result["profile_set_index"] == 1
    else:
        assert manager.accumulated_profiles == []
        assert manager.active_profile is None
        assert result["profile_set_rolled_back"]


def test_inspection_returns_coordinates_construction_and_native_constraints(monkeypatch):
    line = Mock()
    line.GetStartPoint.return_value = (-.175, -.175)
    line.GetEndPoint.return_value = (.175, -.175)
    point = Mock()
    point.GetPoint.return_value = (0.0, 0.0)
    relation = Mock(Type=-280074960)
    relation.GetRelatedObjectCount.return_value = 1
    relation.GetRelatedObject.return_value = (line, -1)
    dim = Mock(Constraint=True, Value=.35, DimensionType=4)
    profile = Mock(Lines2d=Collection([line]), Points2d=Collection([point]), Circles2d=Collection([]),
                   Relations2d=Collection([relation]), Dimensions=Collection([dim]))
    profile.IsConstructionElement.side_effect = lambda obj: obj is point
    doc = Mock()
    doc.Variables.GetDisplayName.return_value = "PlateWidth"
    monkeypatch.setattr(sketch, "inspect_profile", lambda *args: (doc, profile))
    monkeypatch.setattr(sketch.gencache, "EnsureDispatch", lambda obj: obj)
    monkeypatch.setattr(sketch, "identity", id)

    geometry = sketch.se_get_sketch_geometry()
    assert geometry["lines"][0] == {"index": 1, "start": [-.175, -.175], "end": [.175, -.175], "construction": False}
    assert geometry["points"][0]["coordinates"] == [0.0, 0.0]
    assert geometry["points"][0]["construction"]
    constraints = sketch.se_get_sketch_constraints()
    assert constraints["relations"][0]["related"] == [{"element": "line", "index": 1, "keypoint": -1}]
    assert constraints["dimensions"][0]["name"] == "PlateWidth"
    assert constraints["dimensions"][0]["driving"]
    assert constraints["degrees_of_freedom"] is None

@pytest.mark.parametrize("width,height", [(0, .35), (.35, float("inf")), (-.35, .35)])
def test_invalid_sizes_do_not_query_planes(monkeypatch, width, height):
    plane = Mock()
    monkeypatch.setattr(sketch, "writable", Mock())
    monkeypatch.setattr(sketch, "plane_index", plane)
    with pytest.raises(ValueError, match="positive finite"):
        sketch.se_create_parametric_rectangle("current", width, height, "Width", "Depth")
    plane.assert_not_called()


def test_xy_plane_uses_world_normal_and_location(monkeypatch):
    x = Mock()
    x.GetNormal.return_value = (1, 0, 0)
    x.GetRootPoint.return_value = (0, 0, 0)
    offset = Mock()
    offset.GetNormal.return_value = (0, 0, 1)
    offset.GetRootPoint.return_value = (0, 0, .1)
    xy = Mock()
    xy.GetNormal.return_value = (0, 0, -1)
    xy.GetRootPoint.return_value = (0, 0, 0)
    monkeypatch.setattr(sketch.gencache, "EnsureDispatch", lambda obj: obj)
    doc = SimpleNamespace(RefPlanes=Collection([x, offset, xy]))
    assert sketch.plane_index(doc, "XY") == 3
    assert sketch.plane_index(doc, 2) == 2
