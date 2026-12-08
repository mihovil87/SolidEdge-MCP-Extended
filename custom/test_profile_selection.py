"""Rebind profiles without a CAD session or a native sketch write."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import profile_selection as selection
from solidedge_mcp.backends.documents import DocumentManager
from solidedge_mcp.backends.sketching import SketchManager
from test_sketch_dimension import Collection


def make_document():
    plane = object()
    doc = SimpleNamespace(RefPlanes=Collection(plane))
    first, second = SimpleNamespace(Name="FirstSet"), SimpleNamespace(Name="SecondSet")
    for profile_set, names in ((first, ["First"]), (second, ["Other", "Target"])):
        profiles = [
            SimpleNamespace(Name=name, Parent=profile_set, Plane=plane,
                            Lines2d=Collection(object()), Relations2d=Collection(object()),
                            End=Mock())
            for name in names
        ]
        profile_set.Profiles = Collection(*profiles)
        profile_set.Profiles.Parent = profile_set
        profile_set.Profiles.Add = Mock()
    doc.ProfileSets = Collection(first, second)
    doc.ProfileSets.Parent = doc
    doc.ProfileSets.Add = Mock()
    return doc


@pytest.fixture
def cad(monkeypatch):
    doc = make_document()
    other = make_document()
    foreground = SimpleNamespace(ActiveDocument=doc)
    connection = SimpleNamespace(get_application=lambda: foreground)
    docs = DocumentManager(connection)
    sketches = SketchManager(docs)
    docs.sketch_manager = sketches
    docs.active_document = doc
    writable = Mock(side_effect=lambda token: {"first": doc, "second": other}[token])
    monkeypatch.setattr(selection, "doc_manager", docs)
    monkeypatch.setattr(selection, "sketch_manager", sketches)
    monkeypatch.setattr(selection, "identity", id)
    monkeypatch.setattr(selection, "writable", writable)
    monkeypatch.setattr("solidedge_mcp.backends.documents._native_document_identity", id)
    return SimpleNamespace(doc=doc, other=other, foreground=foreground,
                           docs=docs, sketches=sketches, writable=writable)


def select(**changes):
    return selection.se_select_existing_profile(**{
        "target_token": "first", "profile_set_index": 1, "profile_index": 1,
        "expected_profile_set_name": "FirstSet", **changes,
    })


def test_select_existing_profile_preserves_native_contents(cad):
    profile_set = cad.doc.ProfileSets.Item(1)
    profile = profile_set.Profiles.Item(1)
    lines, relations = profile.Lines2d.values[:], profile.Relations2d.values[:]
    outcome = select()
    assert outcome == {"status": "selected", "profile_set_index": 1,
                       "profile_set_name": "FirstSet", "profile_index": 1,
                       "profile_name": "First", "plane_index": 1, "already_queued": False,
                       "accumulated_profiles": 0, "native_editability_verified": False}
    assert cad.sketches.active_sketch is profile_set
    assert cad.sketches.active_profile is profile
    assert profile.Lines2d.values == lines and profile.Relations2d.values == relations
    assert cad.doc.ProfileSets.Count == 2 and profile_set.Profiles.Count == 1
    cad.doc.ProfileSets.Add.assert_not_called()
    profile_set.Profiles.Add.assert_not_called()
    profile.End.assert_not_called()


def test_multi_profile_set_requires_unique_expected_native_name(cad):
    assert select(profile_set_index=2, profile_index=2, expected_profile_set_name="SecondSet")[
        "status"] == "rejected"
    assert select(profile_set_index=2, profile_index=2, expected_profile_set_name="SecondSet",
                  expected_profile_name="Target")["status"] == "selected"
    assert cad.sketches.active_profile is cad.doc.ProfileSets.Item(2).Profiles.Item(2)
    cad.doc.ProfileSets.Item(2).Profiles.Item(1).Name = "Target"
    assert select(profile_set_index=2, profile_index=2, expected_profile_set_name="SecondSet",
                  expected_profile_name="Target")["status"] == "rejected"


@pytest.mark.parametrize("changes", [
    {"profile_set_index": 0}, {"profile_set_index": 3}, {"profile_index": 0},
    {"profile_index": 2}, {"profile_index": True},
    {"expected_profile_set_name": "OldName"}, {"expected_profile_name": "OldName"},
])
def test_bad_indices_or_stale_names_do_not_bind(cad, changes):
    assert select(**changes)["status"] == "rejected"
    assert cad.sketches.active_profile is None


@pytest.mark.parametrize("target", ["foreign_collection", "foreign_profile", "aliased_set",
                                    "aliased_profile", "duplicate_set_name", "duplicate_queue"])
def test_foreign_or_ambiguous_identity_is_rejected(cad, target):
    sets = cad.doc.ProfileSets
    profile_set = sets.Item(1)
    profile = profile_set.Profiles.Item(1)
    if target == "foreign_collection":
        sets.Parent = cad.other
    elif target == "foreign_profile":
        profile.Parent = cad.other.ProfileSets.Item(1)
    elif target == "aliased_set":
        sets.values.append(profile_set)
    elif target == "aliased_profile":
        profile_set.Profiles.values.append(profile)
    elif target == "duplicate_set_name":
        sets.Item(2).Name = profile_set.Name
    else:
        cad.sketches.accumulated_profiles.extend([profile, profile])
    assert select()["status"] == "rejected"
    assert cad.sketches.active_profile is None


def test_profile_replacement_during_selection_is_rejected(cad):
    profiles = cad.doc.ProfileSets.Item(1).Profiles

    def replace(token):
        assert token == "first"
        original = profiles.Item(1)
        profiles.values[0] = SimpleNamespace(**vars(original))
        return cad.doc

    cad.writable.side_effect = lambda token: cad.doc if cad.writable.call_count == 1 else replace(token)
    assert select()["status"] == "rejected"
    assert cad.sketches.active_profile is None


def test_repeated_selection_keeps_exact_queued_proxy_without_duplication(cad, monkeypatch):
    stored = cad.doc.ProfileSets.Item(1).Profiles.Item(1)
    proxy = SimpleNamespace(**vars(stored))
    monkeypatch.setattr(selection, "identity", lambda obj: id(stored) if obj is proxy else id(obj))
    cad.sketches.accumulated_profiles.append(proxy)
    for _ in range(2):
        assert select()["already_queued"]
        assert cad.sketches.active_profile is proxy
    assert cad.sketches.accumulated_profiles == [proxy]
    proxy.End.return_value = 0
    assert cad.sketches.close_sketch()["accumulated_profiles"] == 1


def test_document_switch_clears_old_state_and_requires_matching_token(cad):
    assert select()["status"] == "selected"
    cad.sketches.active_refaxis = object()
    cad.sketches.accumulated_profiles.append(cad.sketches.active_profile)
    cad.foreground.ActiveDocument = cad.other
    assert select()["status"] == "rejected"
    assert cad.sketches.active_profile is None
    assert not cad.sketches.accumulated_profiles
    assert cad.sketches.active_refaxis is None
    assert select(target_token="second")["status"] == "selected"
    assert cad.sketches.active_profile is cad.other.ProfileSets.Item(1).Profiles.Item(1)
    cad.docs.on_connection_lost()
    assert cad.sketches.active_profile is None


def test_document_change_after_first_lookup_is_rejected(cad):
    cad.writable.side_effect = [cad.doc, cad.other]
    assert select()["status"] == "rejected"
    assert cad.sketches.active_profile is None
