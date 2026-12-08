"""COM-free tests for the registered Ordered Part dimension operation."""

from dataclasses import dataclass
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pywintypes import com_error

import sketch_dimension as sketch
from solidedge_mcp.backends.constants import UnitTypeConstants


class Collection:
    def __init__(self, *values):
        self.values = list(values)

    @property
    def Count(self):
        return len(self.values)

    def Item(self, index):
        return self.values[index - 1]


class Dimension:
    Key = "native-key"
    DimensionType = 1
    Value = 0.04
    UnitsType = UnitTypeConstants.igUnitDistance
    Formula = ""

    def __init__(self, line, *, driving=True):
        self.line = line
        self.Constraint = driving

    @property
    def StatusOfDimension(self):
        return 3 if self.Constraint else 4

    def GetRelatedCount(self):
        return 1

    def GetRelated(self, index):
        assert index == 1
        return self.line, 0, 0, 0, False


@dataclass
class UnhashableIdentity:
    """Equal for different proxies of one native object, like PyIUnknown."""

    pointer: int


@pytest.fixture
def cad(monkeypatch):
    line = SimpleNamespace(Length=0.04)
    other_line = SimpleNamespace(Length=0.04)
    dimension = Dimension(line)
    dimensions = Collection()
    profile = SimpleNamespace(Dimensions=dimensions, Lines2d=Collection(line, other_line),
                              IsConstructionElement=Mock(return_value=False))
    name = "Dimension 1"
    variables = SimpleNamespace(Query=Mock(return_value=Collection()))

    def put_name(dim, new_name):
        nonlocal name
        assert dim is dimension
        name = new_name

    variables.GetDisplayName = Mock(side_effect=lambda dim: name)
    variables.Item = Mock(side_effect=lambda key: dimension if key == name else None)
    variables.PutName = Mock(side_effect=put_name)
    doc = SimpleNamespace(Type=1, ModelingMode=2, ReadOnly=False, Variables=variables,
                          ProfileSets=Collection(SimpleNamespace(Profiles=Collection(profile))))
    manager = SimpleNamespace(active_profile=profile)
    target_guard = Mock(return_value=doc)
    monkeypatch.setattr(sketch, "writable", target_guard)
    monkeypatch.setattr(sketch, "identity", id)
    dispatch = Mock(side_effect=lambda obj: obj)
    monkeypatch.setattr(sketch.gencache, "EnsureDispatch", dispatch)
    monkeypatch.setattr(sketch, "sketch_manager", manager)
    fresh_doc = Mock(return_value=doc)
    monkeypatch.setattr(sketch.doc_manager, "get_active_document", fresh_doc)

    def add(selected):
        assert selected is line
        dimensions.values.insert(0, dimension)
        return dimension

    dimensions.AddLength = Mock(side_effect=add)
    return SimpleNamespace(doc=doc, manager=manager, profile=profile, line=line,
                           other_line=other_line, dimension=dimension, dimensions=dimensions,
                           variables=variables, guard=target_guard, fresh_doc=fresh_doc,
                           dispatch=dispatch, add=add)


def add_length(**overrides):
    return sketch.sketch_dimension(**{
        "action": "add_length", "profile_set_index": 1, "line_index": 1,
        "target_token": "current", **overrides,
    })


def test_typed_result_and_verified_variable_naming(cad):
    result = add_length(variable_name="Width")
    assert result == {
        "status": "created",
        "dimension": {
            "index": 1, "key": "native-key", "dimension_type": 1,
            "value": 0.04, "constraint": True, "driving": True,
            "status_code": 3, "dimension_status": "driving", "line_indices": [1],
            "units_type": UnitTypeConstants.igUnitDistance, "units": "distance",
            "variable": {"name": "Width", "formula": "", "value": 0.04,
                         "units_type": UnitTypeConstants.igUnitDistance, "units": "distance"},
        },
    }
    cad.variables.PutName.assert_called_once_with(cad.dimension, "Width")
    cad.dimensions.AddLength.assert_called_once_with(cad.line)
    cad.dispatch.assert_any_call(cad.dimensions)
    cad.dispatch.assert_any_call(cad.dimension)
    assert cad.guard.call_args.args == ("current",)
    assert cad.fresh_doc.call_args.kwargs == {"allow_cached": False}


def test_numeric_result_recovers_reordered_collection_and_drives(cad):
    cad.dimension.Constraint = False
    existing = Dimension(cad.other_line)
    cad.dimensions.values.append(existing)

    def numeric(line):
        cad.add(line)
        return 0.04

    cad.dimensions.AddLength.side_effect = numeric
    result = add_length()
    assert result["status"] == "created"
    assert result["dimension"]["index"] == 1
    assert result["dimension"]["line_indices"] == [1]
    assert cad.dimension.Constraint is True
    cad.variables.PutName.assert_not_called()


@pytest.mark.parametrize("numeric_return", [False, True])
def test_unhashable_com_identity_for_inspection_and_creation(cad, monkeypatch, numeric_return):
    existing = Dimension(cad.other_line)
    line_alias = SimpleNamespace(Length=cad.line.Length)
    returned_alias = Dimension(line_alias)
    cad.dimension.line = line_alias
    aliases = {id(line_alias): id(cad.line), id(returned_alias): id(cad.dimension)}
    cad.dimensions.values.append(existing)
    cad.variables.GetDisplayName.side_effect = lambda dim: (
        "Width" if dim is cad.dimension else "Existing"
    )
    cad.variables.Item.side_effect = lambda name: (
        returned_alias if name == "Width" else existing
    )
    monkeypatch.setattr(sketch, "identity",
                        lambda obj: UnhashableIdentity(aliases.get(id(obj), id(obj))))

    previous = sketch.sketch_dimension("inspect", 1)
    assert previous["status"] == "inspected"
    assert previous["dimensions"][0]["line_indices"] == [2]

    def add(selected):
        native = cad.add(selected)
        return native.Value if numeric_return else returned_alias

    cad.dimensions.AddLength.side_effect = add
    result = add_length()
    assert result["status"] == "created"
    assert result["dimension"]["line_indices"] == [1]
    assert result["dimension"]["variable"]["name"] == "Width"
    assert sketch.sketch_dimension("inspect", 1)["count"] == 2


@pytest.mark.parametrize("unavailable", [False, True])
def test_ambiguous_or_unavailable_line_identity_stops_before_mutation(cad, monkeypatch, unavailable):
    duplicate = SimpleNamespace(Length=0.04)
    cad.profile.Lines2d.values.append(duplicate)

    def native_key(obj):
        if obj is duplicate and unavailable:
            raise ValueError("Native identity unavailable")
        return UnhashableIdentity(id(cad.line) if obj is duplicate else id(obj))

    monkeypatch.setattr(sketch, "identity", native_key)
    result = add_length()
    assert result["status"] == "rejected"
    assert result["may_have_modified"] is False
    cad.dimensions.AddLength.assert_not_called()


def test_inspect_distinguishes_reference_and_does_not_require_retained_profile(cad):
    cad.manager.active_profile = None
    cad.dimension.Constraint = False
    cad.dimensions.values.append(cad.dimension)
    result = sketch.sketch_dimension("inspect", 1)
    assert result["count"] == 1
    dim = result["dimensions"][0]
    assert (dim["constraint"], dim["driving"], dim["dimension_status"]) == (False, False, "driven")
    assert dim["variable"]["name"] == "Dimension 1"
    cad.guard.assert_not_called()
    cad.dimensions.AddLength.assert_not_called()


@pytest.mark.parametrize("index", [None, 0, 3, True])
def test_invalid_line_selection_never_adds(cad, index):
    assert add_length(line_index=index)["status"] == "rejected"
    cad.dimensions.AddLength.assert_not_called()


@pytest.mark.parametrize("reason", ["missing", "stale", "draft", "synchronous",
                                    "identity", "token", "duplicate", "variable_conflict",
                                    "invalid_name", "name_query_failure", "construction"])
def test_preflight_guards(cad, reason):
    name = None
    if reason in ("missing", "stale"):
        cad.manager.active_profile = None if reason == "missing" else object()
    elif reason == "draft":
        cad.doc.Type = 2
    elif reason == "synchronous":
        cad.doc.ModelingMode = 1
    elif reason == "identity":
        cad.fresh_doc.return_value = object()
    elif reason == "token":
        cad.guard.side_effect = ValueError("The live document differs from the identified target")
    elif reason == "duplicate":
        cad.dimensions.values.append(cad.dimension)
    elif reason in ("variable_conflict", "invalid_name", "name_query_failure"):
        name = "bad name" if reason == "invalid_name" else "Width"
        if reason == "variable_conflict":
            cad.variables.Query.return_value = Collection(cad.dimension)
        if reason == "name_query_failure":
            cad.variables.Query.side_effect = com_error(-2147467259, "query failed", None, None)
    elif reason == "construction":
        cad.profile.IsConstructionElement.return_value = True
    result = add_length(variable_name=name)
    assert result["status"] == "rejected"
    assert result["may_have_modified"] is False
    cad.dimensions.AddLength.assert_not_called()


@pytest.mark.parametrize("reason", ["wrong_attachment", "ambiguous_delta", "wrong_return",
                                    "unknown_driving_status", "variable_mismatch", "naming_error",
                                    "unavailable_value"])
def test_partial_results_never_repeat_add_or_remove(cad, reason):
    def add(selected):
        cad.add(selected)
        if reason == "wrong_attachment":
            cad.dimension.line = cad.other_line
            return 0.04
        if reason == "ambiguous_delta":
            cad.dimensions.values.append(Dimension(cad.other_line))
            return 0.04
        if reason == "wrong_return":
            return Dimension(selected)
        return cad.dimension

    cad.dimensions.AddLength.side_effect = add
    if reason == "unknown_driving_status":
        cad.dimension.__class__ = type("UnverifiedDimension", (Dimension,), {"StatusOfDimension": 2})
    elif reason == "variable_mismatch":
        cad.variables.Item.return_value = object()
        cad.variables.Item.side_effect = None
    elif reason == "naming_error":
        cad.variables.PutName.side_effect = com_error(-2147467259, "naming failed", None, None)
    elif reason == "unavailable_value":
        cad.dimension.Value = float("nan")

    result = add_length(variable_name="Width" if reason == "naming_error" else None)
    assert result["status"] == "partial"
    assert result["may_have_modified"] is True
    assert result["dimension_added"] is (None if reason == "ambiguous_delta" else True)
    assert cad.dimension in cad.dimensions.values
    cad.dimensions.AddLength.assert_called_once_with(cad.line)


def test_com_exception_in_constructor_keeps_mutation_uncertain(cad):
    cad.dimensions.AddLength.side_effect = com_error(-2147467259, "native failure", None, None)
    result = add_length()
    assert result["status"] == "partial"
    assert result["stage"] == "add_length"
    assert result["hresult"] == "0x80004005"
    assert result["dimension_added"] is None
    cad.dimensions.AddLength.assert_called_once()


def test_unavailable_measurement_and_status_are_not_invented(cad):
    cad.dimension.Value = float("inf")

    def status(_):
        raise com_error(-2147467259, "status unavailable", None, None)

    cad.dimension.__class__ = type("UnreadableStatus", (Dimension,),
                                   {"StatusOfDimension": property(status)})
    cad.dimensions.values.append(cad.dimension)
    dim = sketch.sketch_dimension("inspect", 1)["dimensions"][0]
    assert dim["value"] is None
    assert dim["driving"] is None
    assert dim["readback_errors"]["status_code"]["hresult"] == "0x80004005"


def test_zero_based_native_attachment_probe(cad):
    def related(index):
        if index:
            raise com_error(-2147352565, "invalid index", None, None)
        return cad.line, 0, 0, 0, False

    cad.dimension.GetRelated = related
    assert add_length()["dimension"]["line_indices"] == [1]


def test_target_switch_after_creation_prevents_secondary_writes(cad):
    cad.dimension.Constraint = False
    cad.guard.side_effect = [cad.doc, cad.doc, ValueError("target changed")]
    result = add_length(variable_name="Width")
    assert result["status"] == "partial"
    assert result["dimension_added"] is True
    assert cad.dimension.Constraint is False
    cad.variables.PutName.assert_not_called()


def test_selected_existing_profile_is_available_to_guarded_dimension(cad, monkeypatch):
    import profile_selection

    profile_set = cad.doc.ProfileSets.Item(1)
    profile_set.Name = "ProfileSet_1"
    profile_set.Profiles.Parent = profile_set
    cad.doc.ProfileSets.Parent = cad.doc
    cad.profile.Parent = profile_set
    cad.profile.Name = "Profile_1"
    cad.profile.Plane = None
    cad.manager.active_profile = None
    cad.manager.accumulated_profiles = []
    monkeypatch.setattr(profile_selection, "identity", id)
    monkeypatch.setattr(profile_selection, "writable", cad.guard)
    monkeypatch.setattr(profile_selection, "sketch_manager", cad.manager)

    assert add_length()["status"] == "rejected"
    selected = profile_selection.se_select_existing_profile("current", 1, 1, "ProfileSet_1")
    assert selected["status"] == "selected"
    assert cad.manager.accumulated_profiles == []
    assert add_length()["status"] == "created"
    assert cad.doc.ProfileSets.Count == 1
