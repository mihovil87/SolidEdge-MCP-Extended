"""Offline regression tests for the registered CAD import implementation."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, PropertyMock

import pytest
from pywintypes import com_error
from solidedge_mcp.backends.connection import SolidEdgeConnection
from solidedge_mcp.backends.documents import DocumentManager
from solidedge_mcp.tools import documents


@pytest.fixture
def cad(tmp_path, monkeypatch):
    source = tmp_path / "source.STEP"
    template = tmp_path / "template.PAR"
    for path in (source, template):
        path.write_bytes(b"offline placeholder")
    body = Mock(IsSolid=True, Volume=6e-6)
    body.GetRange.return_value = ([0., 0., 0.], [0.01, 0.02, 0.03])
    models = Mock(Count=1, **{"Item.return_value": SimpleNamespace(Body=body)})
    doc = Mock(Name="Imported", Type=1, Models=models)
    app = Mock(ActiveDocument=doc)
    app.Documents.OpenWithTemplate.return_value = doc
    app.Documents.Open.return_value = doc
    app.GetDefaultTemplatePath.return_value = str(template)
    connection = SolidEdgeConnection()
    monkeypatch.setattr(connection, "get_application", Mock(return_value=app))
    sketch = Mock()
    manager = DocumentManager(connection, sketch)
    old_doc = Mock()
    manager.active_document = old_doc
    monkeypatch.setattr(documents, "doc_manager", manager)
    return SimpleNamespace(
        source=source, template=template, app=app, doc=doc, body=body, manager=manager,
        sketch=sketch, old_doc=old_doc, connection=connection,
    )


def deny_translation(cad):
    cad.app.Documents.OpenWithTemplate.assert_not_called()
    cad.app.Documents.Open.assert_not_called()
    cad.app.Documents.Add.assert_not_called()
    cad.app.SetDefaultTemplatePath.assert_not_called()
    cad.app.Activate.assert_not_called()
    cad.old_doc.Save.assert_not_called()
    cad.old_doc.Close.assert_not_called()
    cad.old_doc.Activate.assert_not_called()
    cad.sketch.clear_state.assert_not_called()
    assert cad.manager.active_document is cad.old_doc


@pytest.mark.parametrize("target", [None, "auto", "part"])
def test_explicit_template(cad, target):
    source = cad.source.parent / ".." / cad.source.parent.name / cad.source.name
    result = documents.import_file(str(source), target, str(cad.template))
    cad.app.GetDefaultTemplatePath.assert_not_called()
    cad.app.Documents.OpenWithTemplate.assert_called_once_with(str(cad.source), str(cad.template))
    cad.app.Documents.Open.assert_not_called()
    cad.sketch.clear_state.assert_called_once_with()
    assert cad.manager.active_document is cad.doc
    assert (result["status"], result["path"], result["name"], result["type"]) == (
        "imported", str(cad.source), "Imported", "Part"
    )
    assert result["template_source"] == "explicit"
    assert result["template_selection"]["source"] == "explicit"
    assert result["template_selection"]["native_use"] == "result_verified"
    assert result["verification"] == {
        "status": "verified",
        "solid_body_count": 1,
        "bounds_m": {"min": [0., 0., 0.], "max": [0.01, 0.02, 0.03]},
        "volume_m3": 6e-6,
    }


@pytest.mark.parametrize(
    "target,suffix,code,label",
    [("part", ".par", 1, "Part"), ("draft", ".dft", 2, "Draft"),
     ("assembly", ".asm", 3, "Assembly"), ("sheet_metal", ".psm", 4, "SheetMetal")],
)
def test_default_template(cad, target, suffix, code, label):
    template = cad.template.with_name("default" + suffix)
    template.write_bytes(b"template")
    cad.app.GetDefaultTemplatePath.return_value = str(template)
    cad.manager.preference_provider = Mock(
        **{"inspect.return_value": {"preferences": {target: {"state": "unset"}}}}
    )
    cad.doc.Type = code
    result = documents.import_file(str(cad.source), target)
    cad.app.GetDefaultTemplatePath.assert_called_once_with(code)
    cad.app.Documents.OpenWithTemplate.assert_called_once_with(str(cad.source), str(template))
    cad.app.Documents.Open.assert_not_called()
    assert result["status"] == "imported"
    assert result["type"] == label
    assert result["template_source"] == "application_default"
    assert result["template_selection"]["source"] == "native_application_default"
    assert result["template_selection"]["native_lookup_attempted"] is True
    assert result["template_selection"]["effective_path"] is None
    cad.connection.get_application.assert_called_once_with()
    assert result["verification"]["status"] == ("verified" if code == 1 else "not_performed")


def test_legacy_import(cad):
    provider = Mock(**{"inspect.side_effect": AssertionError("legacy import queried preferences")})
    cad.manager.preference_provider = provider
    result = documents.import_file(str(cad.source))
    assert result == {
        "status": "imported", "path": str(cad.source), "name": "Imported", "type": "Part"
    }
    cad.app.Documents.Open.assert_called_once_with(str(cad.source))
    cad.app.Documents.OpenWithTemplate.assert_not_called()
    cad.app.GetDefaultTemplatePath.assert_not_called()
    cad.sketch.clear_state.assert_not_called()
    provider.inspect.assert_not_called()


def test_managed_import_uses_saved_path_without_lookup_or_persistence(cad):
    provider = Mock(**{"inspect.return_value": {"preferences": {
        "part": {"state": "configured", "path": str(cad.template)},
    }}})
    cad.manager.preference_provider = provider
    result = documents.import_file(str(cad.source), "part")
    assert result["status"] == "imported"
    assert result["template"] == str(cad.template)
    assert result["template_source"] == "mcp_user_preference"
    assert result["template_selection"] == {
        "source": "mcp_user_preference", "target_type": "part",
        "selected_path": str(cad.template), "effective_path": None,
        "file_compatibility": "compatible", "native_lookup_attempted": False,
        "native_use": "result_verified",
    }
    cad.app.GetDefaultTemplatePath.assert_not_called()
    cad.app.Documents.OpenWithTemplate.assert_called_once_with(str(cad.source), str(cad.template))
    assert provider.mock_calls == [("inspect", (), {})]


def test_explicit_import_bypasses_unavailable_preference_storage(cad):
    provider = Mock(**{"inspect.side_effect": OSError("offline preference read failure")})
    cad.manager.preference_provider = provider
    result = documents.import_file(str(cad.source), "auto", str(cad.template))
    assert result["status"] == "imported"
    provider.inspect.assert_not_called()
    cad.app.GetDefaultTemplatePath.assert_not_called()


def test_unavailable_preferences_do_not_trigger_import_lookup(cad):
    cad.manager.preference_provider = Mock(
        **{"inspect.side_effect": OSError("offline preference read failure")}
    )
    result = documents.import_file(str(cad.source), "part")
    assert result["reason"] == "preference_storage_unavailable"
    assert result["import_attempted"] is False
    assert result["native_lookup_attempted"] is False
    cad.connection.get_application.assert_not_called()
    cad.app.GetDefaultTemplatePath.assert_not_called()
    deny_translation(cad)


def test_managed_source_conflict_preserves_accepted_selection(cad):
    cad.manager.preference_provider = Mock(**{"inspect.return_value": {"preferences": {
        "part": {"state": "configured", "path": str(cad.template)},
    }}})
    result = documents.import_file(str(cad.template), "part")
    assert result["reason"] == "source_is_template"
    assert result["template_selection"]["selected_path"] == str(cad.template)
    assert result["template_selection"]["native_use"] == "not_attempted"
    cad.connection.get_application.assert_not_called()
    deny_translation(cad)


def test_partial_import_keeps_selected_path(cad):
    cad.app.Documents.OpenWithTemplate.side_effect = RuntimeError("offline translation error")
    result = documents.import_file(str(cad.source), "part", str(cad.template))
    assert result["status"] == "partial"
    assert result["template_selection"]["selected_path"] == str(cad.template)
    assert result["template_selection"]["effective_path"] is None
    assert result["template_selection"]["native_use"] == "unconfirmed"
    cad.app.Documents.OpenWithTemplate.assert_called_once_with(str(cad.source), str(cad.template))


@pytest.mark.parametrize(
    "target,use_template,reason",
    [("auto", False, "target_or_template_required"),
     ("weldment", False, "unsupported_target"),
     ("draft", True, "target_template_conflict")],
)
def test_unresolved_intent(cad, target, use_template, reason):
    result = documents.import_file(str(cad.source), target, str(cad.template) if use_template else None)
    assert result["status"] == "input_required"
    assert result["reason"] == reason
    assert result["import_attempted"] is False
    cad.connection.get_application.assert_not_called()
    deny_translation(cad)


@pytest.mark.parametrize("kind", ["relative", "missing", "directory", "empty", "unreadable"])
@pytest.mark.parametrize("role", ["source", "template"])
def test_path_preflight(cad, monkeypatch, kind, role):
    path = getattr(cad, role)
    match kind:
        case "relative":
            path = Path(path.name)
        case "missing":
            path.unlink()
        case "directory":
            path.unlink()
            path.mkdir()
        case "empty":
            path.write_bytes(b"")
        case "unreadable":
            original_open = Path.open

            def deny_open(self, *args, **kwargs):
                if self == path:
                    raise PermissionError("private diagnostic")
                return original_open(self, *args, **kwargs)

            monkeypatch.setattr(Path, "open", deny_open)
    source = path if role == "source" else cad.source
    template = path if role == "template" else cad.template
    result = documents.import_file(str(source), template=str(template))
    assert result["reason"] == f"invalid_{role}"
    assert result["status"] == ("input_required" if role == "template" else "error")
    assert result["import_attempted"] is False
    assert "private diagnostic" not in repr(result)
    cad.connection.get_application.assert_not_called()
    deny_translation(cad)


@pytest.mark.parametrize("default,resolution_reason", [
    (None, "default_template_missing"),
    ("", "default_template_missing"),
    ("wrong_type", "default_template_type_mismatch"),
    ("missing", "default_template_missing"),
    ("relative.par", "default_template_invalid_path"),
    (r"C:\Templates\NUL.par", "default_template_invalid_path"),
])
def test_unresolved_default(cad, default, resolution_reason):
    if default == "wrong_type":
        other = cad.template.with_suffix(".dft")
        other.write_bytes(b"template")
        default = str(other)
    if default == "missing":
        default = str(cad.template.with_name("missing.par"))
    cad.app.GetDefaultTemplatePath.return_value = default
    result = documents.import_file(str(cad.source), "part")
    assert result["status"] == "input_required"
    assert result["reason"] == "default_template_unresolved"
    assert result["resolution_reason"] == resolution_reason
    assert result["native_lookup_succeeded"] is True
    assert result["doc_type"] == 1
    assert result["expected_extension"] == ".par"
    assert result["import_attempted"] is result["document_may_exist"] is False
    assert "template_path" not in result
    if isinstance(default, str):
        assert result["native_template_path"] == default
    else:
        assert "native_template_path" not in result
    cad.app.GetDefaultTemplatePath.assert_called_once_with(1)
    deny_translation(cad)


def test_unavailable_default_import_never_translates(cad, monkeypatch):
    original_open = Path.open

    def deny_template(path, *args, **kwargs):
        if path == cad.template:
            raise PermissionError("offline denied")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", deny_template)
    result = documents.import_file(str(cad.source), "part")
    assert result["status"] == "input_required"
    assert result["reason"] == "default_template_unresolved"
    assert result["resolution_reason"] == "default_template_unavailable"
    assert result["import_attempted"] is result["document_may_exist"] is False
    deny_translation(cad)


def test_default_import_requires_cached_connected_application(cad, monkeypatch):
    app = cad.app
    cad.connection.application = app
    monkeypatch.setattr(
        cad.connection, "get_application", SolidEdgeConnection.get_application.__get__(cad.connection)
    )
    connect = Mock()
    monkeypatch.setattr(cad.connection, "connect", connect)
    result = documents.import_file(str(cad.source), "part")
    assert result["status"] == "error"
    assert result["reason"] == "application_unavailable"
    assert result["import_attempted"] is result["document_may_exist"] is False
    assert "native_lookup_succeeded" not in result
    connect.assert_not_called()
    app.GetDefaultTemplatePath.assert_not_called()
    deny_translation(cad)


@pytest.mark.parametrize("stage", [
    "template_resolution", "translation", "document_information", "verification",
])
def test_typed_error(cad, monkeypatch, stage):
    monkeypatch.setenv("SOLIDEDGE_MCP_DEBUG", "1")
    private = "private diagnostic"
    error = com_error(-2147352567, private, (0, None, private, None, 0, -2147467259), None)
    if stage == "template_resolution":
        cad.app.GetDefaultTemplatePath.side_effect = error
    elif stage == "translation":
        cad.app.Documents.OpenWithTemplate.side_effect = error
    elif stage == "document_information":
        type(cad.doc).Name = PropertyMock(side_effect=error)
    else:
        cad.body.GetRange.side_effect = error
    result = documents.import_file(str(cad.source), "part")
    attempted = stage != "template_resolution"
    assert result["stage"] == stage
    assert result["hresult"] == "0x80020009"
    assert result["effective_hresult"] == "0x80004005"
    assert result["import_attempted"] is attempted
    assert result["document_may_exist"] is attempted
    assert result["translation_succeeded"] is (stage in {"document_information", "verification"})
    if stage == "template_resolution":
        assert result["reason"] == "default_lookup_failed"
        assert result["native_lookup_succeeded"] is False
    assert private not in repr(result)
    assert "traceback" not in result
    assert cad.app.Documents.OpenWithTemplate.call_count == int(attempted)
    cad.app.Documents.Open.assert_not_called()
    assert cad.sketch.clear_state.call_count == int(attempted)
    expected = {"template_resolution": cad.old_doc, "translation": None}
    assert cad.manager.active_document is expected.get(stage, cad.doc)


@pytest.mark.parametrize("problem", ["wrong_type", "wrong_identity", "no_document", "no_solid", "bad_bounds"])
def test_partial_results(cad, problem):
    match problem:
        case "wrong_type":
            cad.doc.Type = 3
        case "wrong_identity":
            cad.app.ActiveDocument = Mock(Name="Another")
        case "no_document":
            cad.app.Documents.OpenWithTemplate.return_value = None
        case "no_solid":
            cad.body.IsSolid = False
        case "bad_bounds":
            cad.body.GetRange.return_value = ([0., 0., 0.], [0., 0., 0.])
    result = documents.import_file(str(cad.source), template=str(cad.template))
    assert result["status"] == "partial"
    assert result["document_may_exist"] is True
    assert result["translation_succeeded"] is (problem != "no_document")
    cad.app.Documents.OpenWithTemplate.assert_called_once()
    cad.app.Documents.Open.assert_not_called()
    cad.sketch.clear_state.assert_called_once_with()
    expected = {"no_document": None, "wrong_identity": cad.app.ActiveDocument}
    assert cad.manager.active_document is expected.get(problem, cad.doc)


def test_step_part_aggregates_design_solids(cad):
    second = Mock(IsSolid=True, Volume=2e-6)
    second.GetRange.return_value = ([-0.01, 0., 0.], [0.005, 0.05, 0.01])
    cad.doc.Models.Count = 2
    cad.doc.Models.Item.side_effect = [SimpleNamespace(Body=cad.body), SimpleNamespace(Body=second)]
    result = documents.import_file(str(cad.source), template=str(cad.template))
    assert result["verification"] == {
        "status": "verified", "solid_body_count": 2, "volume_m3": 8e-6,
        "bounds_m": {"min": [-0.01, 0., 0.], "max": [0.01, 0.05, 0.03]},
    }
