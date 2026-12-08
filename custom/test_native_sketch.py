"""SE2021 Sketch ownership and positioning tests, without a CAD session."""

from dataclasses import dataclass
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import native_sketch as sketch
import parametric_sketch
import sketch_position as position
from test_sketch_dimension import Collection


@dataclass
class NativeIdentity:
    pointer: int


def line(x1, y1, x2, y2):
    return SimpleNamespace(GetStartPoint=lambda: (x1, y1), GetEndPoint=lambda: (x2, y2),
                           construction=False, Delete=Mock())


def point(x, y):
    return SimpleNamespace(GetPoint=lambda: (x, y), construction=False, Delete=Mock())


def relation(kind, *participants):
    return SimpleNamespace(Type=kind, GetRelatedObjectCount=lambda: len(participants),
                           GetRelatedObject=lambda i: participants[i - 1], Delete=Mock())


def add_to(collection, constructor):
    def create(*args):
        obj = constructor(*args)
        collection.values.append(obj)
        return obj
    return Mock(side_effect=create)


@pytest.fixture
def cad(monkeypatch):
    plane = object()
    doc = SimpleNamespace(Type=1, ModelingMode=2, RefPlanes=Collection(plane),
                          Sketches=Collection(), Variables=Mock())
    doc.Sketches.Parent = doc
    context = SimpleNamespace(active_profile=None, active_sketch=None, active_plane_index=None,
                              active_refaxis=None, accumulated_profiles=[])
    token = Mock(return_value=doc)

    def create_sketch():
        owner = SimpleNamespace(Name=f"Sketch_{doc.Sketches.Count + 1}", Parent=doc,
                                Profiles=Collection(), Delete=Mock())
        owner.Profiles.Parent = owner

        def create_profile(ref):
            profile = SimpleNamespace(Name="Profile_1", Visible=True, Parent=owner, Plane=ref,
                                      Lines2d=Collection(), Points2d=Collection(),
                                      Dimensions=Collection(), Relations2d=Collection(), Delete=Mock())
            profile.IsConstructionElement = lambda obj: obj.construction
            profile.ToggleConstruction = Mock(side_effect=lambda obj: setattr(obj, "construction", not obj.construction))
            profile.Lines2d.AddBy2Points = add_to(profile.Lines2d, line)
            profile.Points2d.Add = add_to(profile.Points2d, point)
            profile.Relations2d.AddFix = add_to(profile.Relations2d, lambda obj: relation(position._FIX, (obj, -1)))
            profile.Relations2d.AddKeypoint = add_to(profile.Relations2d,
                lambda first, a, second, b: relation(position._COINCIDENCE, (first, a), (second, b)))
            return profile

        owner.Profiles.Add = add_to(owner.Profiles, create_profile)
        return owner

    doc.Sketches.Add = add_to(doc.Sketches, create_sketch)
    monkeypatch.setattr(sketch, "writable", token)
    monkeypatch.setattr(sketch.doc_manager, "get_active_document", Mock(return_value=doc))
    for module in (sketch, position, parametric_sketch):
        monkeypatch.setattr(module, "identity", lambda obj: NativeIdentity(id(obj)))
    # The shared legacy plane readback has its own identity import.
    monkeypatch.setattr("profile_selection.identity", lambda obj: NativeIdentity(id(obj)))
    monkeypatch.setattr(sketch, "sketch_manager", context)
    monkeypatch.setattr(position, "sketch_manager", context)
    monkeypatch.setattr(sketch.gencache, "EnsureDispatch", lambda obj: obj)
    return SimpleNamespace(doc=doc, plane=plane, context=context, token=token)


def select(action="select", **kwargs):
    return sketch.se_native_sketch_profile(
        action, **{"sketch_index": 1, "profile_index": 1, "expected_sketch_name": "Sketch_1",
                   "target_token": "fixture" if action == "select" else None, **kwargs}
    )


def place(action, **kwargs):
    return position.se_sketch_position(action, "fixture", 1, 1, "Sketch_1", **kwargs)


def test_native_sketch_creation_and_owned_inspection(cad):
    result = sketch.se_create_persistent_sketch("fixture")
    assert result == {"status": "created", "owner": "native_sketch", "sketch_index": 1,
                      "sketch_name": "Sketch_1", "profile_index": 1, "profile_name": "Profile_1",
                      "plane_index": 1, "persistence_verified": False}
    owner = cad.doc.Sketches.Item(1)
    assert cad.context.active_sketch is owner
    assert cad.context.active_profile is owner.Profiles.Item(1)
    assert cad.context.accumulated_profiles == []
    owner.Profiles.Add.assert_called_once_with(cad.plane)
    cad.context.active_profile = None
    assert select("inspect")["geometry"]["lines"] == []
    assert cad.context.active_profile is None
    assert select()["status"] == "selected"
    assert cad.context.active_profile is owner.Profiles.Item(1)


@pytest.mark.parametrize("reason", ["plane", "document", "parent", "token"])
def test_native_sketch_creation_rejects_bad_targets(cad, reason):
    plane = 1
    if reason == "plane":
        plane = 2
    elif reason == "document":
        sketch.doc_manager.get_active_document.return_value = object()
    elif reason == "parent":
        cad.doc.Sketches.Parent = object()
    else:
        cad.token.side_effect = ValueError("Invalid live document token")
    assert sketch.se_create_persistent_sketch("fixture", plane)["status"] == "rejected"
    cad.doc.Sketches.Add.assert_not_called()


def test_partial_profile_creation_preserves_added_native_sketch(cad):
    add = cad.doc.Sketches.Add.side_effect

    def create():
        owner = add()
        owner.Profiles.Add.side_effect = RuntimeError("native profile failure")
        return owner

    cad.doc.Sketches.Add.side_effect = create
    result = sketch.se_create_persistent_sketch("fixture")
    assert (result["status"], result["stage"], result["sketch_index"]) == ("partial", "add_profile", 1)
    assert result["may_have_modified"] is True
    assert cad.doc.Sketches.Count == 1 and cad.context.active_profile is None
    cad.doc.Sketches.Item(1).Delete.assert_not_called()


@pytest.mark.parametrize("reason", ["wrong_parent", "duplicate_sketch_name", "duplicate_profile",
                                    "wrong_profile_name", "wrong_index"])
def test_native_profile_selection_rejects_ambiguous_or_foreign_targets(cad, reason):
    assert sketch.se_create_persistent_sketch("fixture")["status"] == "created"
    owner = cad.doc.Sketches.Item(1)
    original = cad.context.active_profile
    args = {}
    if reason == "wrong_parent":
        original.Parent = object()
    elif reason == "duplicate_sketch_name":
        cad.doc.Sketches.Add().Name = owner.Name
    elif reason == "duplicate_profile":
        owner.Profiles.values.append(original)
    elif reason == "wrong_profile_name":
        args["expected_profile_name"] = "Stale"
    else:
        args["sketch_index"] = 2
    assert select(**args)["status"] == "rejected"
    assert cad.context.active_profile is original


def test_repeated_selection_reuses_queued_profile(cad):
    sketch.se_create_persistent_sketch("fixture")
    profile = cad.context.active_profile
    cad.context.accumulated_profiles.append(profile)
    for _ in range(2):
        assert select()["accumulated_profiles"] == 1
        assert cad.context.active_profile is profile
    assert cad.context.accumulated_profiles == [profile]


def test_native_dimension_route_reuses_guarded_backend(cad, monkeypatch):
    sketch.se_create_persistent_sketch("fixture")
    active = cad.context.active_profile

    def dimensions(action, sketch_index, profile_index, line, token, name, resolve):
        assert (action, sketch_index, profile_index, line, token, name) == ("add_length", 1, 1, 1, "fixture", "Width")
        assert resolve(cad.doc, sketch_index, profile_index) is active
        return {"status": "created"}

    monkeypatch.setattr(sketch, "run_dimension_action", dimensions)
    assert select("add_length", target_token="fixture", line_index=1, variable_name="Width")["status"] == "created"


def key(kind, index, endpoint):
    return position.Keypoint(kind=kind, index=index, keypoint=endpoint)


def rectangle(cad):
    sketch.se_create_persistent_sketch("fixture")
    profile = cad.context.active_profile
    corners = [(-.02, -.02), (.02, -.02), (.02, .02), (-.02, .02)]
    profile.Lines2d.values = [line(*a, *b) for a,b in zip(corners, corners[1:] + corners[:1])]
    return profile


def test_construction_diagonal_origin_and_three_native_coincidences(cad):
    p = rectangle(cad)
    original = p.Lines2d.values[:]
    assert place("add_construction_line", start=(-.02, -.02), end=(.02, .02))["line_index"] == 5
    assert place("add_fixed_origin")["point_index"] == 1
    for first, second in (
        (key("line", 5, 0), key("line", 1, 0)),
        (key("line", 5, 1), key("line", 3, 0)),
        (key("line", 5, 2), key("point", 1, 0)),
    ):
        assert place("coincide", first=first, second=second)["status"] == "created"
    assert p.Lines2d.values[:4] == original
    assert p.Lines2d.Item(5).construction and p.Points2d.Item(1).construction
    assert [r.Type for r in p.Relations2d.values] == [position._FIX] + [position._COINCIDENCE] * 3
    assert p.Relations2d.Item(4).GetRelatedObject(1) == (p.Lines2d.Item(5), 2)
    assert place("add_fixed_origin")["status"] == "rejected"
    assert place("coincide", first=key("point", 1, 0), second=key("line", 5, 2))["status"] == "rejected"
    assert p.Relations2d.Count == 4


def test_positioning_stale_or_noncoincident_selection_never_writes(cad):
    p = rectangle(cad)
    assert place("coincide", first=key("line", 1, 0), second=key("line", 2, 0))["status"] == "rejected"
    assert place("coincide", first=key("line", 1, 0), second=key("point", 1, 0))["status"] == "rejected"
    cad.context.active_profile = object()
    result = place("add_fixed_origin")
    assert result["status"] == "rejected"
    p.Points2d.Add.assert_not_called()
    p.Relations2d.AddKeypoint.assert_not_called()


@pytest.mark.parametrize("action", ["add_construction_line", "add_fixed_origin"])
def test_partial_construction_failure_does_not_delete(cad, action):
    p = rectangle(cad)
    p.ToggleConstruction.side_effect = RuntimeError("native toggle failed")
    args = {"start": (-.02,-.02), "end": (.02,.02)} if action == "add_construction_line" else {}
    result = place(action, **args)
    assert result["status"] == "partial" and result["stage"] == "flag_construction"
    obj = p.Lines2d.Item(5) if action == "add_construction_line" else p.Points2d.Item(1)
    obj.Delete.assert_not_called()
