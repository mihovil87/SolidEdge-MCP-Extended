"""Verify native default lookup offline, including actual MCP argument binding."""

import asyncio
import errno
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from fastmcp import Client, FastMCP
from pywintypes import com_error
from solidedge_mcp.backends.com_thread import com_thread
from solidedge_mcp.backends.connection import SolidEdgeConnection
from solidedge_mcp.tools import connection as connection_tools
from solidedge_mcp.tools import documents as document_tools


@pytest.fixture
def lookup():
    connection = SolidEdgeConnection()
    connection.application = Mock()
    connection._is_connected = True
    return connection


def assert_no_mutations(app):
    app.Activate.assert_not_called()
    app.SetDefaultTemplatePath.assert_not_called()
    app.Documents.Add.assert_not_called()
    app.Documents.Open.assert_not_called()
    app.Documents.OpenWithTemplate.assert_not_called()
    app.ActiveDocument.Save.assert_not_called()
    app.ActiveDocument.Close.assert_not_called()


@pytest.mark.parametrize("code,suffix", [(1, ".PAR"), (2, ".dft"), (3, ".asm"), (4, ".psm")])
def test_compatible_native_path_keeps_exact_success_shape(lookup, tmp_path, code, suffix):
    directory = tmp_path / "Template Folder"
    directory.mkdir()
    template = directory / ("Template" + suffix)
    template.write_bytes(b"fixture")
    raw = template.as_posix().replace("/Template Folder/", "/./Template Folder/")
    app = lookup.application
    app.GetDefaultTemplatePath.return_value = raw
    assert lookup.get_default_template_path(code) == {
        "status": "success", "doc_type": code, "template_path": raw,
    }
    app.GetDefaultTemplatePath.assert_called_once_with(code)
    assert_no_mutations(app)


@pytest.mark.parametrize("code", [0, 5, -1, True, False, "1", 1.0, None])
def test_invalid_backend_doc_type_precedes_proxy_access(lookup, code):
    with patch.object(lookup, "_get_app") as acquire:
        result = lookup.get_default_template_path(code)
    acquire.assert_not_called()
    assert result["status"] == "error"
    assert result["stage"] == "preflight"
    assert result["reason"] == "unsupported_doc_type"


@pytest.mark.parametrize("raw", [
    "relative.par", r"X:relative.par", r"\rooted.par", "  ", "X:/bad\x00.par",
    "X:/bad\t.par", r"X:\dir\bad?.par", r"X:\dir\trailing.\file.par",
    r"X:\dir\trailing \file.par", r"X:\dir\name.par:stream",
    r"X:\dir\name.par::$DATA", r"X:\dir\NUL.par", r"X:\dir\Con .par",
    r"X:\dir\COM¹.par", r"X:\dir\Lpt9\file.par", r"X:\CONOUT$.par",
    r"\\?\X:\template.par", r"\\.\X:\template.par", r"\??\X:\template.par",
    r"//?/UNC/server/share/template.par", r"\\server\share",
    r"\\server\\share\template.par", r"\\\server\share\template.par",
    r"\\server\..\template.par", "X:/file.par/",
])
def test_malformed_and_special_paths_are_rejected_without_io(lookup, raw):
    app = lookup.application
    app.GetDefaultTemplatePath.return_value = raw
    with patch.object(Path, "resolve") as resolve, patch.object(Path, "open") as open_file:
        result = lookup.get_default_template_path(1)
    resolve.assert_not_called()
    open_file.assert_not_called()
    assert result["reason"] == "default_template_invalid_path"
    assert result["status"] == "input_required"
    assert result["native_template_path"] == raw
    assert result["native_lookup_succeeded"] is True
    assert "template_path" not in result
    assert_no_mutations(app)


@pytest.mark.parametrize("raw", [r"\\server\share\Template Folder\Temp.PAR",
                                 "//server/share/Template Folder/Temp.PAR"])
def test_proper_unc_is_eligible_for_file_inspection(lookup, tmp_path, raw):
    template = tmp_path / "Temp.PAR"
    template.write_bytes(b"fixture")
    lookup.application.GetDefaultTemplatePath.return_value = raw
    with patch.object(Path, "resolve", autospec=True, return_value=template) as resolve:
        result = lookup.get_default_template_path(1)
    resolve.assert_called_once_with(Path(raw), strict=True)
    assert result == {"status": "success", "doc_type": 1, "template_path": raw}


@pytest.mark.parametrize("value,reason,kind", [
    (None, "default_template_missing", "null"),
    ("", "default_template_missing", None),
    (False, "default_template_invalid_path", "non_string"),
    (1, "default_template_invalid_path", "non_string"),
    (b"C:/x.par", "default_template_invalid_path", "non_string"),
    (Mock(__str__=Mock(side_effect=AssertionError("must not stringify"))),
     "default_template_invalid_path", "non_string"),
])
def test_invalid_native_returns_produce_safe_evidence(lookup, value, reason, kind):
    lookup.application.GetDefaultTemplatePath.return_value = value
    result = lookup.get_default_template_path(1)
    assert result["status"] == "input_required"
    assert result["reason"] == reason
    assert result.get("native_value_type") == kind
    if kind is None:
        assert result["native_template_path"] == value
    else:
        assert "native_template_path" not in result
    if value is None or value == "":
        assert result["path_issue"] == "no_path"


@pytest.mark.parametrize("suffix,exists", [(".par", True), (".par", False), ("", False)])
def test_wrong_suffix_has_precedence_over_file_access(lookup, tmp_path, suffix, exists):
    candidate = tmp_path / ("Iso Metric Part" + suffix)
    if exists:
        candidate.write_bytes(b"fixture")
    lookup.application.GetDefaultTemplatePath.return_value = str(candidate)
    with patch.object(Path, "resolve") as resolve:
        result = lookup.get_default_template_path(2)
    resolve.assert_not_called()
    assert result["reason"] == "default_template_type_mismatch"
    assert result["doc_type"] == 2
    assert result["expected_extension"] == ".dft"
    assert result["actual_extension"] == suffix
    assert result["native_lookup_succeeded"] is True
    assert result["native_template_path"] == str(candidate)
    assert "template_path" not in result
    assert "Native default document creation can omit the template." in result["message"]
    lookup.application.GetDefaultTemplatePath.assert_called_once_with(2)
    assert_no_mutations(lookup.application)


def test_resolved_link_suffix_must_also_match(lookup, tmp_path):
    link = tmp_path / "selected.dft"
    target = tmp_path / "actual.par"
    target.write_bytes(b"fixture")
    lookup.application.GetDefaultTemplatePath.return_value = str(link)
    # Simulate the resolved target without needing Windows symlink privileges.
    with patch.object(Path, "resolve", return_value=target), patch.object(Path, "open") as open_file:
        result = lookup.get_default_template_path(2)
    open_file.assert_not_called()
    assert result["reason"] == "default_template_type_mismatch"
    assert result["native_template_path"] == str(link)
    assert result["actual_extension"] == ".dft"
    assert result["resolved_extension"] == ".par"


@pytest.mark.parametrize("case,reason", [
    ("missing", "default_template_missing"),
    ("empty", "default_template_invalid_path"),
    ("directory", "default_template_invalid_path"),
])
def test_real_file_state(lookup, tmp_path, case, reason):
    path = tmp_path / "fixture.par"
    if case == "empty":
        path.touch()
    elif case == "directory":
        path.mkdir()
    lookup.application.GetDefaultTemplatePath.return_value = str(path)
    result = lookup.get_default_template_path(1)
    assert result["reason"] == reason
    assert result["status"] == "input_required"
    assert result["native_lookup_succeeded"] is True
    if case == "missing":
        assert result["path_issue"] == "file_not_found"


@pytest.mark.parametrize("method,error,reason", [
    ("resolve", FileNotFoundError(errno.ENOENT, "broken link"), "default_template_missing"),
    ("open", FileNotFoundError(errno.ENOENT, "disappeared"), "default_template_missing"),
    ("open", PermissionError(errno.EACCES, "denied"), "default_template_unavailable"),
    ("stat", OSError(errno.EIO, "I/O failed"), "default_template_unavailable"),
    ("resolve", OSError(errno.ENOENT, "network path", None, 53), "default_template_unavailable"),
    ("resolve", OSError(errno.ENOENT, "network share", None, 67), "default_template_unavailable"),
    ("resolve", OSError(errno.EINVAL, "bad component", None, 123), "default_template_invalid_path"),
    ("resolve", NotADirectoryError(errno.ENOTDIR, "invalid parent"), "default_template_invalid_path"),
    ("resolve", RuntimeError("link loop"), "default_template_invalid_path"),
])
def test_filesystem_failure_classification(lookup, tmp_path, method, error, reason):
    path = tmp_path / "fixture.par"
    path.write_bytes(b"fixture")
    lookup.application.GetDefaultTemplatePath.return_value = str(path)
    with patch.object(Path, method, side_effect=error):
        result = lookup.get_default_template_path(1)
    assert result["status"] == "input_required"
    assert result["reason"] == reason
    assert result["native_template_path"] == str(path)
    assert (result.get("path_issue") == "file_not_found") is (reason == "default_template_missing")
    assert_no_mutations(lookup.application)


@pytest.mark.parametrize("exception,expected", [
    (com_error(-2147467259, "error", None, None), {"hresult": "0x80004005"}),
    (com_error(-2147352567, "error", (0, "", "", "", 0, -2147467259), None),
     {"hresult": "0x80004005", "outer_hresult": "0x80020009"}),
    (com_error(-2147417848, "error", None, None),
     {"hresult": "0x80010108", "disconnected": True}),
    (RuntimeError("no COM code"), {}),
])
def test_native_exception_keeps_getter_hresult_convention(lookup, exception, expected):
    app = lookup.application
    app.GetDefaultTemplatePath.side_effect = exception
    with patch.object(lookup, "connect") as connect:
        result = lookup.get_default_template_path(1)
    connect.assert_not_called()
    assert result["reason"] == "default_lookup_failed"
    assert result["status"] == "error"
    assert result["stage"] == "template_resolution"
    assert result["native_lookup_succeeded"] is False
    assert {key: result[key] for key in ("hresult", "outer_hresult", "disconnected")
            if key in result} == expected
    assert "native_template_path" not in result
    assert_no_mutations(app)
    app.GetDefaultTemplatePath.assert_called_once_with(1)


def test_missing_cached_application_never_connects():
    connection = SolidEdgeConnection()
    with patch.object(connection, "connect") as connect:
        result = connection.get_default_template_path(2)
    connect.assert_not_called()
    assert result["reason"] == "application_unavailable"
    assert "native_lookup_succeeded" not in result


@pytest.fixture
def registered_server(lookup, monkeypatch):
    worker = Mock(side_effect=lambda fn, *args, **kwargs: fn(*args, **kwargs))
    monkeypatch.setattr(com_thread, "run", worker)
    monkeypatch.setattr(connection_tools, "connection", lookup)
    server = FastMCP("offline-registered-tool")
    connection_tools.register(server)
    return server, worker


def call_registered(server, name, arguments):
    async def call():
        async with Client(server) as client:
            return await client.call_tool(name, arguments, raise_on_error=False)

    return asyncio.run(call())


@pytest.mark.parametrize("wire_value,native_argument", [
    pytest.param({}, 1, id="omitted-default-1"),
    pytest.param({"doc_type": 1}, 1, id="integer-1"),
    pytest.param({"doc_type": 2}, 2, id="integer-2"),
    pytest.param({"doc_type": 3}, 3, id="integer-3"),
    pytest.param({"doc_type": 4}, 4, id="integer-4"),
    pytest.param({"doc_type": 99}, None, id="integer-99"),
    pytest.param({"doc_type": 0}, None, id="integer-0"),
    pytest.param({"doc_type": -1}, None, id="integer-negative"),
    pytest.param({"doc_type": True}, None, id="true"),
    pytest.param({"doc_type": False}, None, id="false"),
    pytest.param({"doc_type": "2"}, None, id="numeric-string"),
    pytest.param({"doc_type": "draft"}, None, id="nonnumeric-string"),
    pytest.param({"doc_type": 2.0}, None, id="integral-float"),
    pytest.param({"doc_type": 2.5}, None, id="fractional-float"),
    pytest.param({"doc_type": None}, None, id="null"),
    pytest.param({"doc_type": [2]}, None, id="array"),
    pytest.param({"doc_type": {"value": 2}}, None, id="object"),
])
def test_registered_app_config_doc_type_binding(
    lookup, tmp_path, monkeypatch, registered_server, wire_value, native_argument
):
    server, worker = registered_server
    app = lookup.application
    observed = Mock(wraps=lookup.get_default_template_path)
    monkeypatch.setattr(lookup, "get_default_template_path", observed)
    if native_argument is not None:
        suffix = {1: ".par", 2: ".dft", 3: ".asm", 4: ".psm"}[native_argument]
        path = tmp_path / ("template" + suffix)
        path.write_bytes(b"fixture")
        app.GetDefaultTemplatePath.return_value = str(path)

    response = call_registered(server, "app_config", {"property": "get_template", **wire_value})
    assert not response.is_error
    if native_argument is None:
        assert response.structured_content == {
            "status": "error",
            "stage": "preflight",
            "reason": "unsupported_doc_type",
            "error": "Choose a native document type: 1=Part, 2=Draft, 3=Assembly, 4=SheetMetal.",
        }
        worker.assert_not_called()
        observed.assert_not_called()
        app.GetDefaultTemplatePath.assert_not_called()
    else:
        assert response.structured_content == {
            "status": "success", "doc_type": native_argument, "template_path": str(path),
        }
        worker.assert_called_once()
        observed.assert_called_once_with(doc_type=native_argument)
        app.GetDefaultTemplatePath.assert_called_once_with(native_argument)
    assert_no_mutations(app)


def test_registered_getter_keeps_native_mismatch_contract(lookup, registered_server):
    server, worker = registered_server
    raw = r"C:\Template\Part.par"
    lookup.application.GetDefaultTemplatePath.return_value = raw
    response = call_registered(server, "app_config", {"property": "get_template", "doc_type": 2})
    assert not response.is_error
    assert response.structured_content["status"] == "input_required"
    assert response.structured_content["reason"] == "default_template_type_mismatch"
    assert response.structured_content["native_template_path"] == raw
    assert response.structured_content["native_lookup_succeeded"] is True
    worker.assert_called_once()
    lookup.application.GetDefaultTemplatePath.assert_called_once_with(2)
    assert_no_mutations(lookup.application)


@pytest.mark.parametrize("wire_value,bound_value", [(True, 1), ("2", 2), (3.0, 3), (99, 99)])
def test_registered_setter_preserves_argument_binding(
    lookup, registered_server, wire_value, bound_value
):
    server, worker = registered_server
    path = r"C:\Template\fixture.dft"
    response = call_registered(server, "app_config", {
        "property": "set_template", "doc_type": wire_value, "template_path": path,
    })
    assert not response.is_error
    assert response.structured_content == {
        "status": "set", "doc_type": bound_value, "template_path": path,
    }
    worker.assert_called_once()
    lookup.application.SetDefaultTemplatePath.assert_called_once_with(bound_value, path)
    lookup.application.GetDefaultTemplatePath.assert_not_called()


@pytest.mark.parametrize("wire_value,is_error", [(True, False), (99, False), (None, True)])
def test_other_app_config_action_preserves_argument_binding(
    lookup, registered_server, wire_value, is_error
):
    server, worker = registered_server
    lookup.application.Visible = True
    response = call_registered(server, "app_config", {"property": "get_visible", "doc_type": wire_value})
    assert response.is_error is is_error
    if is_error:
        worker.assert_not_called()
    else:
        worker.assert_called_once()
        assert response.structured_content == {"status": "success", "visible": True}
    lookup.application.GetDefaultTemplatePath.assert_not_called()


def test_unrelated_registered_tools_still_dispatch(registered_server, lookup, monkeypatch):
    server, worker = registered_server
    active_command = Mock(return_value={"status": "probe"})
    monkeypatch.setattr(lookup, "get_active_command", active_command)
    manager = Mock()
    manager.create_part.return_value = {"status": "created"}
    monkeypatch.setattr(document_tools, "doc_manager", manager)
    document_tools.register(server)

    command = call_registered(server, "get_active_command", {})
    assert command.structured_content == {"status": "probe"}
    active_command.assert_called_once_with()
    created = call_registered(server, "create_document", {})
    assert created.structured_content == {"status": "created"}
    manager.create_part.assert_called_once_with(template=None)
    assert worker.call_count == 2
    assert_no_mutations(lookup.application)
