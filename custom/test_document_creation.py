"""Offline coverage for the native creation backend and its COM call boundary."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import pythoncom
from pywintypes import com_error
from solidedge_mcp.backends.documents import DocumentManager
from solidedge_mcp.tools import documents as tools

NATIVE_HEADER = bytes.fromhex("D0 CF 11 E0 A1 B1 1A E1")
CASES = (
    ("part", ".par", "Part", 1),
    ("assembly", ".asm", "Assembly", 3),
    ("sheet_metal", ".psm", "SheetMetal", 4),
    ("draft", ".dft", "Draft", 2),
)


@pytest.fixture
def backend():
    class Inventory(list):
        Count = property(len)
        Add = Mock()

        def Item(self, index):
            return self[index - 1]

    docs = Inventory()
    app = SimpleNamespace(
        Documents=docs, ActiveDocument=None, Activate=Mock(), GetDefaultTemplatePath=Mock(),
    )
    connection = SimpleNamespace(get_application=Mock(return_value=app))
    sketch = Mock()
    manager = DocumentManager(connection, sketch)

    def create(type_code=1, name="Disposable", path=""):
        doc = SimpleNamespace(
            Type=type_code, Name=name, FullName=path, Close=Mock(), Save=Mock(),
            Activate=Mock(), _oleobj_=pythoncom.CreateStreamOnHGlobal(),
        )
        docs.append(doc)
        app.ActiveDocument = doc
        return doc

    return manager, app, docs, sketch, create


@pytest.mark.parametrize("target,suffix,label,type_code", CASES)
@pytest.mark.parametrize("explicit", [False, True])
def test_native_add_arguments(
    backend, monkeypatch, tmp_path, target, suffix, label, type_code, explicit
):
    manager, app, docs, sketch, create = backend
    monkeypatch.setattr(tools, "doc_manager", manager)
    docs.Add.side_effect = lambda *args: create(type_code)
    args = {"type": target}
    expected = (f"SolidEdge.{label}Document",)
    if explicit:
        template = tmp_path / f"fixture{suffix.upper()}"
        template.write_bytes(NATIVE_HEADER)
        args["template"] = str(template)
        expected += (str(template.resolve()),)

    result = tools.create_document(**args)
    assert result.pop("template_selection") == {
        "source": "explicit" if explicit else "native_progid_only",
        "target_type": target,
        "selected_path": expected[1] if explicit else None,
        "effective_path": None,
        "file_compatibility": "compatible" if explicit else "not_checked",
        "native_lookup_attempted": False,
        "native_use": "result_verified",
    }
    assert result == {
        "status": "created",
        "type": label,
        "name": "Disposable",
        "path": "untitled",
    }
    docs.Add.assert_called_once_with(*expected)
    manager.connection.get_application.assert_called_once_with()
    app.GetDefaultTemplatePath.assert_not_called()
    assert docs.Count == 1
    assert manager.active_document is app.ActiveDocument
    sketch.clear_state.assert_called_once()


@pytest.mark.parametrize(
    "kind", ["missing", "empty", "wrong_suffix", "non_native", "unreadable", "directory", "blank"]
)
def test_invalid_templates_are_refused_before_add(backend, tmp_path, monkeypatch, kind):
    manager, _, docs, sketch, _ = backend
    monkeypatch.setattr(tools, "doc_manager", manager)
    template = tmp_path / ("wrong.asm" if kind == "wrong_suffix" else "fixture.par")
    supplied = str(template)
    if kind == "directory":
        template.mkdir()
    elif kind == "blank":
        supplied = ""
    elif kind != "missing":
        data = {"empty": b"", "non_native": b"not a template"}.get(kind, NATIVE_HEADER)
        template.write_bytes(data)
    if kind == "unreadable":
        original_open = Path.open

        def guarded_open(path, *args, **kwargs):
            if path == template:
                raise PermissionError("test fixture is unreadable")
            return original_open(path, *args, **kwargs)

        monkeypatch.setattr(Path, "open", guarded_open)

    result = tools.create_document(type="part", template=supplied)
    assert result["stage"] == "preflight"
    assert result["creation_attempted"] is result["document_may_exist"] is False
    assert result["reason"] == ("template_not_found" if kind == "missing" else "invalid_template")
    docs.Add.assert_not_called()
    manager.connection.get_application.assert_not_called()
    sketch.clear_state.assert_not_called()


def test_com_exception_preserves_outer_and_effective_codes_and_does_not_clean_up(backend):
    manager, app, docs, sketch, create = backend

    def fail(*args):
        create()
        raise com_error(-2147352567, "Exception occurred.", (0, "", "", "", 0, -2147221005), None)

    docs.Add.side_effect = fail
    result = manager.create_part()
    assert result["stage"] == "creation"
    assert result["hresult"] == "0x80020009"
    assert result["effective_hresult"] == "0x800401F3"
    assert result["status"] == "partial"
    assert result["creation_attempted"] is result["document_may_exist"] is True
    assert docs.Count == 1 and manager.active_document is None
    docs.Add.assert_called_once_with("SolidEdge.PartDocument")
    sketch.clear_state.assert_called_once()
    app.ActiveDocument.Close.assert_not_called()
    app.ActiveDocument.Save.assert_not_called()


@pytest.mark.parametrize(
    "case,reason",
    [
        ("wrong_type", "document_type_mismatch"),
        ("other_active", "document_identity_unverified"),
        ("empty_name", "document_metadata_invalid"),
        ("missing_proxy", "missing_document"),
        ("no_growth", "unexpected_document_count"),
        ("extra_growth", "unexpected_document_count"),
    ],
)
def test_partial_results_are_preserved(backend, case, reason):
    manager, app, docs, sketch, create = backend
    made = []

    def partial(*args):
        doc = create(3 if case == "wrong_type" else 1, "" if case == "empty_name" else "New")
        made.append(doc)
        if case == "other_active":
            app.ActiveDocument = SimpleNamespace(_oleobj_=pythoncom.CreateStreamOnHGlobal())
        if case == "no_growth":
            docs.clear()
        if case == "extra_growth":
            create()
        return None if case == "missing_proxy" else doc

    docs.Add.side_effect = partial
    result = manager.create_part()
    assert result["status"] == "partial"
    assert result["stage"] == "verification"
    assert result["reason"] == reason
    assert result["document_may_exist"] is True
    assert manager.active_document is None
    docs.Add.assert_called_once()
    sketch.clear_state.assert_called_once()
    made[0].Close.assert_not_called()
    made[0].Save.assert_not_called()


def test_native_readback_exception_preserves_hresult(backend):
    manager, app, docs, _, _ = backend

    class UnreadableDocument:
        _oleobj_ = pythoncom.CreateStreamOnHGlobal()

        @property
        def Type(self):
            raise com_error(-2147467259, "Unspecified error", None, None)

    def add(*args):
        app.ActiveDocument = UnreadableDocument()
        docs.append(app.ActiveDocument)
        return app.ActiveDocument

    docs.Add.side_effect = add
    result = manager.create_part()
    assert result["stage"] == "verification"
    assert result["reason"] == "document_readback_failed"
    assert result["hresult"] == "0x80004005"
    assert "effective_hresult" not in result
    docs.Add.assert_called_once()


@pytest.mark.parametrize("case,reason", [
    ("same_name", "document_identity_unverified"),
    ("same_path", "document_identity_unverified"),
    ("pre_existing_returned", "document_identity_unverified"),
    ("returned_not_listed", "document_identity_unverified"),
    ("removed", "unexpected_document_count"),
    ("replaced", "unexpected_document_inventory"),
    ("duplicate", "document_readback_failed"),
    ("unreadable", "document_readback_failed"),
])
def test_unverified_inventory_or_identity_is_partial(backend, case, reason):
    manager, app, docs, sketch, create = backend
    previous = create()
    manager.active_document = previous
    created = []

    def add(*args):
        doc = create(name="New", path="" if case == "same_name" else r"C:\scratch\New.par")
        created.append(doc)
        if case in {"same_name", "same_path", "returned_not_listed", "replaced"}:
            other = create(
                name=doc.Name if case != "same_path" else "Other",
                path=doc.FullName if case == "same_path" else "",
            )
            created.append(other)
            if case == "replaced":
                docs.remove(previous)
            else:
                docs.pop()
                if case == "returned_not_listed":
                    docs[-1] = other
        elif case == "pre_existing_returned":
            app.ActiveDocument = previous
            return previous
        elif case == "removed":
            docs.remove(previous)
        elif case == "duplicate":
            docs[-1] = previous
        elif case == "unreadable":
            docs[-1] = SimpleNamespace()
        return doc

    docs.Add.side_effect = add
    result = manager.create_part()
    assert result["status"] == "partial"
    assert result["reason"] == reason
    assert result["creation_attempted"] is result["document_may_exist"] is True
    assert manager.active_document is None
    docs.Add.assert_called_once_with("SolidEdge.PartDocument")
    sketch.clear_state.assert_called_once()
    app.Activate.assert_not_called()
    for doc in [previous, *created]:
        doc.Save.assert_not_called()
        doc.Close.assert_not_called()
        doc.Activate.assert_not_called()


def test_separate_wrappers_share_canonical_identity(backend):
    manager, app, docs, _, create = backend
    retained = create(name="Retained")

    def add(*args):
        listed = create(name="New", path=r"C:\scratch\New.par")
        docs[0] = SimpleNamespace(**vars(retained))
        app.ActiveDocument = SimpleNamespace(**vars(listed))
        returned = SimpleNamespace(**vars(listed))
        # QueryInterface produces distinct Python objects for one native identity.
        first = listed._oleobj_.QueryInterface(pythoncom.IID_IUnknown)
        second = returned._oleobj_.QueryInterface(pythoncom.IID_IUnknown)
        assert first is not second and first == second
        return returned

    docs.Add.side_effect = add
    result = manager.create_part()
    assert result.pop("template_selection")["native_use"] == "result_verified"
    assert result == {
        "status": "created", "type": "Part", "name": "New", "path": r"C:\scratch\New.par",
    }


@pytest.mark.parametrize("target,suffix,label,type_code", CASES)
def test_managed_creation(backend, tmp_path, target, suffix, label, type_code):
    manager, app, docs, _, create = backend
    template = tmp_path / f"managed{suffix}"
    template.write_bytes(NATIVE_HEADER)
    provider = Mock()
    provider.inspect.return_value = {
        "preferences": {target: {"state": "configured", "path": str(template)}}
    }
    manager.preference_provider = provider
    docs.Add.side_effect = lambda *args: create(type_code)

    result = getattr(manager, f"create_{target}")()

    docs.Add.assert_called_once_with(f"SolidEdge.{label}Document", str(template.resolve()))
    app.GetDefaultTemplatePath.assert_not_called()
    assert provider.mock_calls == [("inspect", (), {})]
    assert result["template_selection"] == {
        "source": "mcp_user_preference", "target_type": target,
        "selected_path": str(template.resolve()), "effective_path": None,
        "file_compatibility": "compatible", "native_lookup_attempted": False,
        "native_use": "result_verified",
    }


def test_configured_but_unset_preference_keeps_native_progid(backend):
    manager, app, docs, _, create = backend
    manager.preference_provider = Mock(
        **{"inspect.return_value": {"preferences": {"part": {"state": "unset"}}}}
    )
    docs.Add.side_effect = lambda *args: create()
    assert manager.create_part()["template_selection"]["source"] == "native_progid_only"
    docs.Add.assert_called_once_with("SolidEdge.PartDocument")
    app.GetDefaultTemplatePath.assert_not_called()


def test_creation_resolution_stops_before_native_access(backend, tmp_path):
    manager, app, docs, _, _ = backend
    provider = Mock()
    provider.inspect.return_value = {
        "preferences": {"part": {"state": "configured", "path": str(tmp_path / "missing.par")}}
    }
    manager.preference_provider = provider
    result = manager.create_part()
    assert result["reason"] == "invalid_stored_preference"
    assert result["resolution_reason"] == "template_missing"
    assert result["template_selection"]["native_use"] == "not_attempted"
    assert result["creation_attempted"] is False
    manager.connection.get_application.assert_not_called()
    docs.Add.assert_not_called()
    app.GetDefaultTemplatePath.assert_not_called()


def test_partial_creation_keeps_selected_path(backend, tmp_path):
    manager, _, docs, _, _ = backend
    template = tmp_path / "explicit.par"
    template.write_bytes(NATIVE_HEADER)
    docs.Add.side_effect = RuntimeError("offline Add error")
    result = manager.create_part(str(template))
    docs.Add.assert_called_once_with("SolidEdge.PartDocument", str(template.resolve()))
    assert result["status"] == "partial"
    assert result["template_selection"]["selected_path"] == str(template.resolve())
    assert result["template_selection"]["effective_path"] is None
    assert result["template_selection"]["native_use"] == "unconfirmed"


@pytest.mark.parametrize("bad_type", [True, False, 1.0, "1", None, Mock(), 3])
def test_creation_requires_plain_native_type_integer(backend, bad_type):
    manager, _, docs, _, create = backend
    docs.Add.side_effect = lambda *args: create(type_code=bad_type)
    result = manager.create_part()
    assert result["status"] == "partial"
    assert result["reason"] == "document_type_mismatch"
    assert result["actual_type"] == (bad_type if type(bad_type) is int else None)


@pytest.mark.parametrize("attribute,value", [
    ("Name", True), ("Name", "   "), ("Name", "New\0"),
    ("FullName", False), ("FullName", None), ("FullName", Mock()),
    ("FullName", "   "), ("FullName", "path\0"),
])
def test_invalid_name_or_path_is_partial(backend, attribute, value):
    manager, _, docs, _, create = backend

    def add(*args):
        doc = create()
        setattr(doc, attribute, value)
        return doc

    docs.Add.side_effect = add
    result = manager.create_part()
    assert result["status"] == "partial"
    assert result["reason"] == "document_metadata_invalid"


@pytest.mark.parametrize("stage", ["preflight", "verification"])
def test_identity_query_failure_preserves_hresult(backend, stage):
    manager, app, docs, sketch, create = backend
    error = com_error(-2147352567, "Exception occurred.", (0, "", "", "", 0, -2147221005), None)

    def unreadable():
        doc = create()
        doc._oleobj_ = SimpleNamespace(QueryInterface=Mock(side_effect=error))
        return doc

    if stage == "preflight":
        manager.active_document = unreadable()
    else:
        docs.Add.side_effect = lambda *args: unreadable()
    result = manager.create_part()
    assert result["stage"] == stage
    assert result["hresult"] == "0x80020009"
    assert result["effective_hresult"] == "0x800401F3"
    if stage == "preflight":
        assert result["reason"] == "document_inventory_unavailable"
        assert result["creation_attempted"] is result["document_may_exist"] is False
        docs.Add.assert_not_called()
        sketch.clear_state.assert_not_called()
        assert manager.active_document is app.ActiveDocument
    else:
        assert result["reason"] == "document_readback_failed"
        assert result["status"] == "partial"
        docs.Add.assert_called_once()
        sketch.clear_state.assert_called_once()
    app.ActiveDocument.Close.assert_not_called()
    app.ActiveDocument.Save.assert_not_called()
    app.Activate.assert_not_called()


@pytest.mark.parametrize("case", ["duplicate", "missing", "null_identity", "changing_count", "invalid_count"])
def test_refuses_unverified_pre_creation_inventory(backend, monkeypatch, case):
    manager, app, docs, sketch, create = backend
    existing = create()
    if case == "duplicate":
        docs.append(existing)
    elif case == "missing":
        docs[0] = None
    elif case == "null_identity":
        existing._oleobj_ = SimpleNamespace(QueryInterface=Mock(return_value=None))
    else:
        counts = iter([1, 2] if case == "changing_count" else [True])
        monkeypatch.setattr(type(docs), "Count", property(lambda _: next(counts)))

    result = manager.create_part()
    assert result["reason"] == "document_inventory_unavailable"
    assert result["creation_attempted"] is result["document_may_exist"] is False
    docs.Add.assert_not_called()
    sketch.clear_state.assert_not_called()
    app.Activate.assert_not_called()
    existing.Close.assert_not_called()
    existing.Save.assert_not_called()


def test_weldment_default_stays_blocked(backend):
    manager, _, docs, _, _ = backend
    assert manager.create_weldment()["unsupported"] is True
    docs.Add.assert_not_called()


def test_explicit_weldment_stays_outside_managed_resolver(backend, tmp_path):
    manager, _, docs, _, create = backend
    template = tmp_path / "weldment.pwd"
    template.write_bytes(b"fixture")
    manager.preference_provider = Mock()
    docs.Add.side_effect = lambda *args: create()
    result = manager.create_weldment(str(template))
    docs.Add.assert_called_once_with(str(template))
    assert result["type"] == "Weldment"
    assert "template_selection" not in result
    manager.preference_provider.inspect.assert_not_called()
