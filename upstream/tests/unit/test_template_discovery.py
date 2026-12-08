"""MAINT-03d-3 discovery tests using simulated dispatch and offline files."""

import asyncio
import os
import sys
import threading
from asyncio import CancelledError
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, PropertyMock

import pytest
import pythoncom
from fastmcp import Client, FastMCP
from pywintypes import com_error

from solidedge_mcp import server
from solidedge_mcp.backends import template_discovery as discovery
from solidedge_mcp.backends.template_discovery import (
    MAX_CANDIDATES,
    DiscoveryEvidence,
    DiscoveryGate,
    NativeTemplateDiscovery,
)
from solidedge_mcp.tools import template_management

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows template paths")
NATIVE_HEADER = bytes.fromhex("D0 CF 11 E0 A1 B1 1A E1")
DISCOVER = {"action": "discover", "target_type": "part", "operation": "create"}


@pytest.fixture
def native():
    events = []
    dispatch = Mock(spec_set=["InvokeTypes"])
    dispatch.InvokeTypes.side_effect = lambda *args: (
        events.append("GetActiveTemplates"), fixture.output
    )[1]
    manager = SimpleNamespace(_oleobj_=dispatch)

    class Documents:
        @property
        def TemplatePath(self):  # noqa: N802 - native Automation spelling
            events.append("TemplatePath")
            return fixture.directory

        @property
        def TemplateManager(self):  # noqa: N802 - native Automation spelling
            events.append("TemplateManager")
            return manager

    documents = Documents()

    class Application:
        @property
        def Documents(self):  # noqa: N802 - native Automation spelling
            events.append("Documents")
            return documents

    app = Application()
    connection = Mock(spec_set=["get_application"])
    connection.get_application.side_effect = lambda: (events.append("cached application"), app)[1]
    evidence = Mock(return_value=DiscoveryEvidence("offline-fixture-build", True))
    gate = DiscoveryGate(frozenset({"offline-fixture-build"}), evidence)
    worker = Mock(side_effect=lambda fn: fn())
    fixture = SimpleNamespace(
        service=NativeTemplateDiscovery(connection, worker, gate), worker=worker,
        dispatch=dispatch, manager=manager, events=events, evidence=evidence, gate=gate,
        connection=connection, directory=r"C:\Native\Templates",
        output=(r"Lists\Standard", 1, ()), documents=documents, app=app,
    )
    return fixture


def _file(tmp_path, name, data=NATIVE_HEADER):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_registered_default_discovery_stays_disabled_and_no_gate_inputs(native, monkeypatch):
    monkeypatch.setattr(template_management, "connection", native.connection)
    monkeypatch.setattr(template_management.com_thread, "run", native.worker)

    async def verify():
        async with Client(server.create_server()) as client:
            response = (await client.call_tool("inspect_templates", DISCOVER)).data
            assert response["reason"] == "discovery_not_enabled"
            assert response["native_lookup_attempted"] is False
            rejected = await client.call_tool(
                "inspect_templates", {**DISCOVER, "enable": True, "build": "offline-fixture-build"},
                raise_on_error=False,
            )
            assert rejected.is_error or rejected.data["reason"] == "invalid_request"

    asyncio.run(verify())
    native.worker.assert_not_called()
    native.connection.get_application.assert_not_called()


@pytest.mark.parametrize(("evidence", "reason"), [
    (None, "discovery_build_unverified"),
    (DiscoveryEvidence(None, True), "discovery_build_unverified"),
    (DiscoveryEvidence("unknown-build", True), "discovery_build_unsupported"),
    (DiscoveryEvidence("offline-fixture-build"), "discovery_worker_unavailable"),
])
def test_gate_blocks_missing_or_unsupported_build_and_uncertain_worker(native, evidence, reason):
    native.evidence.return_value = evidence
    result = native.service.discover("part", "create")
    assert result["reason"] == reason
    assert result["native_lookup_attempted"] is False
    native.worker.assert_not_called()
    assert not native.events


def test_gate_is_rechecked_before_native_capture(native):
    native.evidence.side_effect = [DiscoveryEvidence("offline-fixture-build", True), None]
    result = native.service.discover("part", "create")
    assert result["reason"] == "discovery_build_unverified"
    assert not native.events
    native.worker.assert_called_once()


def test_registered_injected_gate_captures_exact_dispatch_contract(native, monkeypatch, tmp_path):
    template = _file(tmp_path, "metric.par")
    native.output = (r"Lists\Custom", 3, (str(template),))
    monkeypatch.setattr(template_management, "connection", native.connection)
    monkeypatch.setattr(template_management.com_thread, "run", native.worker)
    provider = Mock()
    mcp = FastMCP()
    template_management.register(mcp, provider, discovery_gate=native.gate)

    async def verify():
        async with Client(mcp) as client:
            result = (await client.call_tool("inspect_templates", DISCOVER)).data
            assert result["status"] == "ok"
            assert result["native_lookup_attempted"] is True
            assert result["native_execution_attempted"] is False
            assert result["native_use"] == "not_attempted"
            assert result["coverage"] == "active_list"
            assert result["source"] == "native_available"
            assert result["active_list_type"] == {"value": 3, "name": "custom"}
            assert result["active_list_path"] == r"Lists\Custom"
            assert result["template_directory"] == r"C:\Native\Templates"
            assert result["candidates"] == [{
                "supplied_path": str(template), "canonical_path": str(template.resolve()),
                "inferred_type": "part", "file_compatibility": "compatible",
                "file_availability": "available", "selectable": True, "reason": None,
                "verified_aliases": [],
            }]

    asyncio.run(verify())
    assert native.events == [
        "cached application", "Documents", "TemplatePath", "TemplateManager", "GetActiveTemplates",
    ]
    native.dispatch.InvokeTypes.assert_called_once_with(
        3, 0, 1, (24, 0), ((16392, 2), (16387, 2), (24584, 2)),
        pythoncom.Missing, pythoncom.Missing, pythoncom.Missing,
    )
    assert not provider.mock_calls
    assert template.read_bytes() == NATIVE_HEADER


def test_registered_terminal_discovery_does_not_read_manager(native, monkeypatch):
    getter = PropertyMock(side_effect=com_error(
        -2147352567, "fixture", (0, None, None, None, 0, -2147417848), None,
    ))
    monkeypatch.setattr(type(native.documents), "TemplatePath", getter)
    monkeypatch.setattr(template_management, "connection", native.connection)
    monkeypatch.setattr(template_management.com_thread, "run", native.worker)
    provider = Mock()
    mcp = FastMCP()
    template_management.register(mcp, provider, discovery_gate=native.gate)

    async def verify():
        async with Client(mcp) as client:
            result = (await client.call_tool("inspect_templates", DISCOVER)).data
            assert result["reason"] == "native_connection_unavailable"
            assert result["candidates"] == []
            assert result["issues"] == [{
                "member": "Documents.TemplatePath", "reason": "native_connection_unavailable",
                "hresult": "0x80020009", "effective_hresult": "0x80010108",
            }]

    asyncio.run(verify())
    assert native.events == ["cached application", "Documents"]
    native.dispatch.InvokeTypes.assert_not_called()
    assert not provider.mock_calls


@pytest.mark.parametrize(("code", "label"), [
    (0, "unknown"), (1, "standard"), (2, "user"), (3, "custom"), (42, "unrecognized"),
])
def test_empty_list_and_list_type_evidence(native, code, label):
    native.output = ("", code, ())
    result = native.service.discover("part", "import")
    assert (result["status"], result["list_state"], result["candidates"]) == ("ok", "empty", [])
    assert result["active_list_type"] == {"value": code, "name": label}


@pytest.mark.parametrize(("output", "reason"), [
    (None, "malformed_native_output"),
    ((None, 1, None), "native_list_unavailable"),
    (("list", 1, "file.par"), "malformed_native_output"),
    (("list", 2, (("v1.par",),)), "malformed_native_output"),
    (("list", 1), "malformed_native_output"),
])
def test_malformed_and_unavailable_are_not_empty(native, output, reason):
    native.output = output
    result = native.service.discover("part", "import")
    assert result["status"] == result["coverage"] == result["list_state"] == "unavailable"
    assert result["reason"] == reason
    assert result["candidates"] == []


def test_partial_metadata_and_bad_entry_keep_good_candidates(native, tmp_path):
    template = _file(tmp_path, "valid.psm")
    wrapper = object()
    native.directory = wrapper
    native.output = (None, True, (str(template), wrapper))
    result = native.service.discover("sheet_metal", "create")
    assert result["status"] == result["coverage"] == "partial"
    assert result["active_list_type"] is None
    assert result["template_directory"] is None
    assert result["candidates"][0]["selectable"] is True
    assert result["candidates"][1]["reason"] == "malformed_candidate"
    assert result["candidates"][1]["supplied_path"] is None


def test_cached_connection_required_and_no_retry(native):
    native.connection.get_application.side_effect = RuntimeError("offline unavailable")
    result = native.service.discover("part", "create")
    assert result["reason"] == "application_unavailable"
    assert result["native_lookup_attempted"] is False
    native.connection.get_application.assert_called_once_with()
    native.dispatch.InvokeTypes.assert_not_called()


def test_missing_manager_returns_unavailable_without_retry(native, monkeypatch):
    monkeypatch.setattr(type(native.documents), "TemplateManager", PropertyMock(return_value=None))
    result = native.service.discover("part", "import")
    assert result["reason"] == "native_output_unavailable"
    assert result["list_state"] == "unavailable"
    assert result["issues"][0]["member"] == "Documents.TemplateManager"
    native.dispatch.InvokeTypes.assert_not_called()


def test_unexpected_worker_failure_does_not_assert_native_work_stopped(native):
    native.worker.side_effect = TimeoutError("simulated worker failure")
    result = native.service.discover("part", "import")
    assert result["reason"] == "discovery_worker_unavailable"
    assert result["native_lookup_attempted"] is None
    assert result["native_state"] == "uncertain"
    native.worker.assert_called_once()


def test_native_exception_preserves_outer_and_effective_hresult(native):
    native.dispatch.InvokeTypes.side_effect = com_error(
        -2147352567, "private fixture", (0, None, None, None, 0, -2147467259), None,
    )
    result = native.service.discover("part", "create")
    assert result["reason"] == "native_discovery_failed"
    assert result["native_lookup_attempted"] is True
    assert result["issues"] == [{
        "member": "TemplateManager.GetActiveTemplates", "reason": "native_discovery_failed",
        "hresult": "0x80020009", "effective_hresult": "0x80004005",
    }]
    native.dispatch.InvokeTypes.assert_called_once()


@pytest.mark.parametrize(("hresult", "wrapped"), [
    (0x80010108, False), (0x80010108, True),
    (0x800706BA, False), (0x800706BE, False), (0x800401E3, False), (0x8001010A, False),
])
def test_directory_connection_failure_stops_native_capture(native, monkeypatch, hresult, wrapped):
    outer = 0x80020009 if wrapped else hresult
    details = (0, None, None, None, 0, hresult - 2**32) if wrapped else None
    getter = PropertyMock(side_effect=com_error(outer - 2**32, "fixture", details, None))
    monkeypatch.setattr(type(native.documents), "TemplatePath", getter)

    result = native.service.discover("draft", "create")

    issue = {
        "member": "Documents.TemplatePath", "reason": "native_connection_unavailable",
        "hresult": f"0x{outer:08X}",
    }
    if wrapped:
        issue["effective_hresult"] = f"0x{hresult:08X}"
    assert result["issues"] == [issue]
    assert result["reason"] == "native_connection_unavailable"
    assert result["status"] == result["coverage"] == result["list_state"] == "unavailable"
    assert result["candidates"] == []
    assert result["native_lookup_attempted"] is True
    assert result["native_state"] == "uncertain"
    getter.assert_called_once_with()
    native.worker.assert_called_once()
    native.connection.get_application.assert_called_once()
    assert native.events == ["cached application", "Documents"]
    native.dispatch.InvokeTypes.assert_not_called()


@pytest.mark.parametrize("failure", [
    TimeoutError("fixture"), CancelledError("fixture"), RuntimeError("fixture"),
    *(com_error(code - 2**32, "fixture", None, None) for code in (
        0x800705B4,  # Windows timeout
        0x8001010E,  # RPC_E_WRONG_THREAD
        0x80010001,  # RPC_E_CALL_REJECTED
        0x80004004,  # E_ABORT
        0x80004005,  # E_FAIL
        0x80020009,  # DISP_E_EXCEPTION with no effective HRESULT
    )),
])
def test_uncertain_directory_failure_stops_native_capture(native, monkeypatch, failure):
    getter = PropertyMock(side_effect=failure)
    monkeypatch.setattr(type(native.documents), "TemplatePath", getter)

    result = native.service.discover("draft", "create")

    assert result["reason"] == "native_discovery_failed"
    assert result["status"] == result["coverage"] == "unavailable"
    assert result["candidates"] == []
    assert result["native_state"] == "uncertain"
    if isinstance(failure, com_error):
        assert result["issues"][0]["hresult"] == f"0x{failure.hresult & 0xFFFFFFFF:08X}"
    getter.assert_called_once_with()
    native.worker.assert_called_once()
    native.connection.get_application.assert_called_once()
    assert native.events == ["cached application", "Documents"]
    native.dispatch.InvokeTypes.assert_not_called()


@pytest.mark.parametrize("hresult", [0x80004001, 0x80020003, 0x80020006])
def test_unsupported_directory_getter_preserves_populated_list(
    native, monkeypatch, tmp_path, hresult,
):
    template = _file(tmp_path, "valid.dft")
    monkeypatch.setattr(type(native.documents), "TemplatePath", PropertyMock(
        side_effect=com_error(hresult - 2**32, "fixture", None, None),
    ))
    native.output = ("list", 2, (str(template),))
    result = native.service.discover("draft", "create")
    assert result["status"] == "partial"
    assert result["issues"] == [{
        "member": "Documents.TemplatePath", "reason": "optional_metadata_unsupported",
        "hresult": f"0x{hresult:08X}",
    }]
    assert result["candidates"][0]["selectable"] is True


def test_relative_unc_unsupported_and_inaccessible_files(native, tmp_path, monkeypatch):
    missing = tmp_path / "missing.par"
    inaccessible = _file(tmp_path, "unreadable.par")
    invalid = _file(tmp_path, "text.par", b"text")
    unc = r"\\cad-fixture\templates\supported.PAR"
    original_probe = discovery.assess_native_default
    original_signature = discovery.check_storage_signature
    original_open = Path.open

    def open_file(path, *args, **kwargs):
        if path == inaccessible.resolve():
            raise PermissionError("fixture")
        return original_open(path, *args, **kwargs)

    def probe(path, code, suffix):
        if path == unc:
            return Path(unc), None, {}
        return original_probe(path, code, suffix)

    monkeypatch.setattr(Path, "open", open_file)
    monkeypatch.setattr(discovery, "assess_native_default", probe)
    native.output = ("list", 2, (
        "relative.par", unc, str(missing), str(inaccessible),
        str(invalid), str(invalid.with_suffix(".pwd")), str(invalid.with_suffix(".asm")),
    ))
    result = native.service.discover("part", "import")
    assert [item["reason"] for item in result["candidates"]] == [
        "relative_path_unresolved", None, "template_missing", "template_unavailable",
        None, "unsupported_template_type", "target_template_conflict",
    ]
    assert result["candidates"][1]["canonical_path"] == unc
    # Use a normal readable UNC-path stand-in for the extra creation header
    # check, with no attempt to reach a network server.
    monkeypatch.setattr(discovery, "check_storage_signature", lambda path: (
        original_signature(path) if str(path) != unc else None
    ))
    created = native.service.discover("part", "create")
    assert created["candidates"][4]["reason"] == "invalid_storage_signature"
    assert created["candidates"][4]["canonical_path"] == str(invalid.resolve())


def test_aliases_are_verified_and_same_names_can_be_distinct(native, tmp_path):
    first = _file(tmp_path, "A/Metric.asm")
    other = _file(tmp_path, "B/Metric.asm")
    variant = str(first.parent) + r"\..\A\Metric.asm"
    hard_link = first.parent / "Alias.asm"
    os.link(first, hard_link)
    native.output = ("list", 1, (str(first), variant, str(hard_link), str(other)))
    result = native.service.discover("assembly", "create")
    assert len(result["candidates"]) == 2
    assert [item["canonical_path"] for item in result["candidates"]] == [
        str(first.resolve()), str(other.resolve()),
    ]
    assert {item["supplied_path"]: item["verification"]
            for item in result["candidates"][0]["verified_aliases"]} == {
        variant: "canonical_path", str(hard_link): "file_identity",
    }


def test_candidate_limit_bounds_probes_not_filesystem_latency(native, monkeypatch, tmp_path):
    template = _file(tmp_path, "same.par")
    probe = Mock(wraps=discovery.assess_native_default)
    monkeypatch.setattr(discovery, "assess_native_default", probe)
    native.output = ("list", 1, (str(template),) * (MAX_CANDIDATES + 9))
    result = native.service.discover("part", "import")
    assert probe.call_count == result["classified_count"] == MAX_CANDIDATES
    assert result["native_candidate_count"] == MAX_CANDIDATES + 9
    assert result["status"] == result["coverage"] == "partial"
    assert result["truncated"] is True
    assert len(result["candidates"]) == 1


def test_worker_released_before_classification_and_order_never_sets_default(
    native, monkeypatch, tmp_path,
):
    first = _file(tmp_path, "first.par")
    second = _file(tmp_path, "second.par")
    original_probe = discovery.assess_native_default
    caller_thread = threading.get_ident()

    with ThreadPoolExecutor(max_workers=1) as worker:
        capture_thread = worker.submit(threading.get_ident).result(timeout=3)

        def probe(*args):
            assert threading.get_ident() == caller_thread != capture_thread
            assert worker.submit(threading.get_ident).result(timeout=3) == capture_thread
            return original_probe(*args)

        monkeypatch.setattr(discovery, "assess_native_default", probe)
        service = NativeTemplateDiscovery(
            native.connection, lambda fn: worker.submit(fn).result(timeout=3), native.gate,
        )
        for paths in ((first, second), (second, first)):
            native.output = ("list", 1, tuple(map(str, paths)))
            result = service.discover("part", "create")
            assert [item["supplied_path"] for item in result["candidates"]] == list(map(str, paths))
            assert "template_selection" not in result
            assert all("default" not in item for item in result["candidates"])


def test_inflight_discovery_refuses_competing_discovery(native):
    def run_capture(fn):
        other = service.discover("part", "create")
        assert other["reason"] == "discovery_worker_unavailable"
        assert other["native_lookup_attempted"] is False
        return fn()

    service = NativeTemplateDiscovery(native.connection, run_capture, native.gate)
    assert service.discover("part", "create")["status"] == "ok"
    native.dispatch.InvokeTypes.assert_called_once()
