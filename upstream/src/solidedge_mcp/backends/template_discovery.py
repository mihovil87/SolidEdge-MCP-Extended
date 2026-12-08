"""Read-only native candidate inventory. Production registration stays disabled."""

from __future__ import annotations

from asyncio import CancelledError
from dataclasses import dataclass
from pathlib import PureWindowsPath
from threading import Lock
from typing import TYPE_CHECKING, Any, Literal

from .errors import com_hresult, is_disconnected_error, raw_com_hresult
from .templates import (
    SUFFIX_TYPES,
    TARGETS,
    assess_native_default,
    check_storage_signature,
    ordinary_windows_path,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from .connection import SolidEdgeConnection

MAX_CANDIDATES = 64
_LIST_TYPES = {0: "unknown", 1: "standard", 2: "user", 3: "custom"}
# Explicit unsupported-member results permit using the independent list API.
_OPTIONAL_DIRECTORY_HRESULTS = frozenset({
    0x80004001,  # E_NOTIMPL
    0x80020003,  # DISP_E_MEMBERNOTFOUND
    0x80020006,  # DISP_E_UNKNOWNNAME
})


@dataclass(frozen=True, slots=True)
class DiscoveryEvidence:
    build: str | None
    worker_ready: bool = False


@dataclass(frozen=True, slots=True)
class DiscoveryGate:
    """Offline injection seam. No startup or request configuration supplies it."""

    accepted_builds: frozenset[str]
    evidence: Callable[[], DiscoveryEvidence | None]

    def refusal(self) -> str | None:
        try:
            evidence = self.evidence()
        except Exception:
            return "discovery_evidence_unavailable"
        if not isinstance(evidence, DiscoveryEvidence) or not evidence.build:
            return "discovery_build_unverified"
        if evidence.build not in self.accepted_builds:
            return "discovery_build_unsupported"
        if evidence.worker_ready is not True:
            return "discovery_worker_unavailable"
        return None


def _failure(reason: str, *, attempted: bool | None = False, **evidence: Any) -> dict[str, Any]:
    return {
        "status": "unavailable", "reason": reason, "coverage": "unavailable",
        "list_state": "unavailable", "truncated": False, "native_lookup_attempted": attempted,
        "candidates": [], **evidence,
    }


def _issue(member: str, reason: str, exc: BaseException | None = None) -> dict[str, Any]:
    issue = {"member": member, "reason": reason}
    if exc is not None:
        outer = raw_com_hresult(exc)
        effective = com_hresult(exc)
        if outer is not None:
            issue["hresult"] = f"0x{outer:08X}"
        if effective is not None and effective != outer:
            issue["effective_hresult"] = f"0x{effective:08X}"
    return issue


def _active_templates(manager: Any) -> Any:
    """Use the verified makepy argument descriptors for all three out slots."""
    import pythoncom

    out = pythoncom.PARAMFLAG_FOUT
    flags = pythoncom.VT_BYREF
    return manager._oleobj_.InvokeTypes(
        3, 0, pythoncom.DISPATCH_METHOD, (pythoncom.VT_VOID, 0),
        (
            (flags | pythoncom.VT_BSTR, out),
            (flags | pythoncom.VT_I4, out),
            (flags | pythoncom.VT_ARRAY | pythoncom.VT_BSTR, out),
        ),
        pythoncom.Missing, pythoncom.Missing, pythoncom.Missing,
    )


def _bstr(value: Any) -> str | None:
    if type(value) is not str or len(value) > 32767:
        return None
    try:
        value.encode("utf-8")
    except UnicodeError:
        return None
    return value


def _capture_list(documents: Any) -> dict[str, Any]:
    issues = []
    directory = None
    try:
        directory = _bstr(documents.TemplatePath)
        if directory is None:
            issues.append(_issue("Documents.TemplatePath", "malformed_metadata"))
    except (Exception, CancelledError) as exc:
        if is_disconnected_error(exc):
            reason = "native_connection_unavailable"
        elif com_hresult(exc) in _OPTIONAL_DIRECTORY_HRESULTS:
            reason = "optional_metadata_unsupported"
        else:
            reason = "native_discovery_failed"
        issues.append(_issue("Documents.TemplatePath", reason, exc))
        if reason != "optional_metadata_unsupported":
            return _failure(
                reason, attempted=True, template_directory=None, native_state="uncertain",
                issues=issues,
            )

    member = "Documents.TemplateManager"
    try:
        manager = documents.TemplateManager
        if manager is None:
            issues.append(_issue(member, "native_output_unavailable"))
            return _failure(
                "native_output_unavailable", attempted=True, template_directory=directory,
                issues=issues,
            )
        member = "TemplateManager.GetActiveTemplates"
        result = _active_templates(manager)
    except Exception as exc:
        issues.append(_issue(member, "native_discovery_failed", exc))
        return _failure(
            "native_discovery_failed", attempted=True, template_directory=directory, issues=issues,
        )

    if type(result) is not tuple or len(result) != 3:
        issues.append(_issue(member, "malformed_native_output"))
        return _failure(
            "malformed_native_output", attempted=True, template_directory=directory, issues=issues,
        )
    list_path, list_type, paths = result
    list_path = _bstr(list_path)
    if list_path is None:
        issues.append(_issue(member, "malformed_active_list_path"))
    if type(list_type) is not int or not -(2**31) <= list_type < 2**31:
        list_type = None
        issues.append(_issue(member, "malformed_active_list_type"))
    metadata = {
        "template_directory": directory,
        "active_list_path": list_path,
        "active_list_type": {"value": list_type, "name": _LIST_TYPES.get(list_type, "unrecognized")}
        if list_type is not None else None,
    }
    if paths is None:
        issues.append(_issue(member, "native_list_unavailable"))
        return _failure("native_list_unavailable", attempted=True, issues=issues, **metadata)
    if type(paths) not in (tuple, list):
        issues.append(_issue(member, "malformed_native_output"))
        return _failure("malformed_native_output", attempted=True, issues=issues, **metadata)
    bounded = paths[:MAX_CANDIDATES]
    if any(type(value) in (tuple, list) for value in bounded):
        issues.append(_issue(member, "malformed_array_rank"))
        return _failure("malformed_native_output", attempted=True, issues=issues, **metadata)
    captured = tuple(_bstr(value) or None for value in bounded)
    if None in captured:
        issues.append(_issue(member, "malformed_candidate"))
    truncated = len(paths) > len(captured)
    return {
        **metadata, "status": "partial" if issues or truncated else "ok",
        "coverage": "partial" if issues or truncated else "active_list",
        "list_state": "populated" if paths else "empty", "truncated": truncated,
        "native_lookup_attempted": True, "native_candidate_count": len(paths),
        "classified_count": len(captured), "issues": issues, "captured_paths": captured,
    }


def _candidate(
    supplied: str | None, target: str, operation: Literal["create", "import"],
) -> tuple[dict[str, Any], Path | None]:
    windows_path = PureWindowsPath(supplied) if supplied else None
    inferred = SUFFIX_TYPES.get(windows_path.suffix.lower()) if windows_path else None
    candidate = {
        "supplied_path": supplied, "canonical_path": None, "inferred_type": inferred,
        "file_compatibility": "not_checked", "file_availability": "not_checked",
        "selectable": False, "verified_aliases": [],
    }
    if not supplied:
        return {**candidate, "reason": "malformed_candidate"}, None
    if ordinary_windows_path(supplied) is None:
        reason = (
            "invalid_template_path" if windows_path and windows_path.is_absolute()
            else "relative_path_unresolved"
        )
        return {**candidate, "reason": reason}, None
    if inferred != target:
        reason = "unsupported_template_type" if inferred is None else "target_template_conflict"
        return {**candidate, "reason": reason, "file_compatibility": "incompatible"}, None

    suffix, code, _ = TARGETS[target]
    resolved, reason, detail = assess_native_default(supplied, code, suffix)
    if resolved is None:
        unavailable = reason in ("default_template_missing", "default_template_unavailable")
        availability = "not_established"
        if unavailable:
            availability = "missing" if reason == "default_template_missing" else "unavailable"
        return {
            **candidate,
            "reason": (reason or "default_template_invalid_path").removeprefix("default_"),
            "file_compatibility": "unavailable" if unavailable else "incompatible",
            "file_availability": availability,
            **{
                key: detail[key]
                for key in ("actual_extension", "resolved_extension")
                if key in detail
            },
        }, None

    candidate["canonical_path"] = str(resolved)
    if operation == "create":
        try:
            check_storage_signature(resolved)
        except ValueError:
            return {
                **candidate, "reason": "invalid_storage_signature",
                "file_compatibility": "incompatible", "file_availability": "available",
            }, None
        except OSError:
            return {
                **candidate, "reason": "template_unavailable",
                "file_compatibility": "unavailable", "file_availability": "unavailable",
            }, None
    return {
        **candidate, "reason": None, "file_compatibility": "compatible",
        "file_availability": "available", "selectable": True,
    }, resolved


def _local_file_identity(path: Path) -> tuple[str, int, int] | None:
    drive = PureWindowsPath(path).drive
    if len(drive) != 2 or not drive.endswith(":"):
        return None
    try:
        info = path.stat()
    except OSError:
        return None
    if not info.st_dev or not info.st_ino:
        return None
    return drive.casefold(), info.st_dev, info.st_ino


def _classify(
    paths: tuple[str | None, ...], target: str, operation: Literal["create", "import"],
) -> list[dict[str, Any]]:
    candidates = []
    by_path: dict[str, dict[str, Any]] = {}
    by_id: dict[tuple[str, int, int], dict[str, Any]] = {}
    for supplied in paths:
        candidate, resolved = _candidate(supplied, target, operation)
        if resolved is None:
            candidates.append(candidate)
            continue
        canonical = str(resolved)
        existing = by_path.get(canonical)
        verification = "canonical_path"
        if existing is None:
            file_id = _local_file_identity(resolved)
            if file_id is not None:
                existing = by_id.setdefault(file_id, candidate)
                verification = "file_identity"
            by_path[canonical] = existing if existing is not None else candidate
        if existing is None or existing is candidate:
            candidates.append(candidate)
        elif existing["supplied_path"] != supplied:
            alias = {
                "supplied_path": supplied, "canonical_path": canonical,
                "verification": verification,
            }
            if alias not in existing["verified_aliases"]:
                existing["verified_aliases"].append(alias)
    return candidates


class NativeTemplateDiscovery:
    """Capture native values on the existing worker, classify them after it returns."""

    def __init__(
        self, connection: SolidEdgeConnection,
        run_on_worker: Callable[[Callable[[], dict[str, Any]]], dict[str, Any]],
        gate: DiscoveryGate | None = None,
    ) -> None:
        self._connection = connection
        self._run_on_worker = run_on_worker
        self._gate = gate
        self._inflight = Lock()

    def discover(self, target: str, operation: Literal["create", "import"]) -> dict[str, Any]:
        if self._gate is None:
            return {"status": "unavailable", "reason": "discovery_not_enabled"}
        refusal = self._gate.refusal()
        if refusal:
            return _failure(refusal)
        if not self._inflight.acquire(blocking=False):
            return _failure("discovery_worker_unavailable")
        try:
            try:
                captured = self._run_on_worker(self._capture)
            except Exception as exc:
                return _failure(
                    "discovery_worker_unavailable", attempted=None, native_state="uncertain",
                    issues=[_issue("COM worker", "discovery_worker_unavailable", exc)],
                )
        finally:
            self._inflight.release()

        paths = captured.pop("captured_paths", None)
        if paths is not None:
            captured["candidates"] = _classify(paths, target, operation)
        return {"source": "native_available", **captured}

    def _capture(self) -> dict[str, Any]:
        assert self._gate is not None
        refusal = self._gate.refusal()
        if refusal:
            return _failure(refusal)
        try:
            app = self._connection.get_application()
        except Exception as exc:
            return _failure(
                "application_unavailable",
                issues=[_issue("cached application", "unavailable", exc)],
            )
        try:
            documents = app.Documents
        except Exception as exc:
            return _failure(
                "native_discovery_failed", attempted=True,
                issues=[_issue("Application.Documents", "native_discovery_failed", exc)],
            )
        if documents is None:
            return _failure(
                "native_output_unavailable", attempted=True,
                issues=[_issue("Application.Documents", "native_output_unavailable")],
            )
        return _capture_list(documents)
