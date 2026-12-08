"""Native template types and operation-specific file preflight."""

from __future__ import annotations

import errno
import os
import re
import stat
from pathlib import Path, PureWindowsPath
from typing import Any

from .constants import DocumentTypeConstants as Types
from .validation import validate_path

_NATIVE_STORAGE_SIGNATURE = bytes.fromhex("D0 CF 11 E0 A1 B1 1A E1")


# Native template suffixes are checked independently of the source filename.
# Type values were checked against the installed Solid Edge 2021 constant.tlb.
TARGETS = {
    "part": (".par", Types.igPartDocument, "Part"),
    "assembly": (".asm", Types.igAssemblyDocument, "Assembly"),
    "sheet_metal": (".psm", Types.igSheetMetalDocument, "SheetMetal"),
    "draft": (".dft", Types.igDraftDocument, "Draft"),
}
SUFFIX_TYPES = {suffix: target for target, (suffix, _, _) in TARGETS.items()}
DEFAULT_TEMPLATE_EXTENSIONS = {code: suffix for suffix, code, _ in TARGETS.values()}
_WINDOWS_DEVICE_NAME = re.compile(
    r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]", re.I | re.ASCII
)
_WINDOWS_FORBIDDEN_CHARS = re.compile(r'[<>:"|?*\x00-\x1f\x7f]')


def ordinary_windows_path(value: str) -> PureWindowsPath | None:
    """Recognize ordinary drive and UNC paths before requesting filesystem access."""
    path = PureWindowsPath(value)
    if not path.is_absolute() or value.endswith(("/", "\\")):
        return None

    drive = path.drive
    parts = value.replace("/", "\\").split("\\")
    if re.fullmatch(r"[A-Za-z]:", drive):
        names = parts[1:]
    else:
        # Inspect the raw server/share pair so pathlib cannot hide an empty
        # component, and reject device namespaces before probing anything.
        if parts[:2] != ["", ""] or len(parts) < 5:
            return None
        server, share = parts[2:4]
        if not server or not share or server in (".", "..", "?") or share in (".", ".."):
            return None
        names = parts[2:]

    if names[-1] in (".", ".."):
        return None
    for name in names:
        if not name or name in (".", ".."):
            continue
        if (
            _WINDOWS_FORBIDDEN_CHARS.search(name)
            or name.endswith((" ", "."))
            or _WINDOWS_DEVICE_NAME.fullmatch(name.split(".", 1)[0].rstrip(" "))
        ):
            return None
    return path


def assess_native_default(
    value: Any, doc_type: int, expected_extension: str
) -> tuple[Path | None, str | None, dict[str, Any]]:
    """Check basic path usability at inspection time.

    Extension, regular-file and read checks cannot verify native template
    contents or prevent filesystem changes between inspection and use.
    """
    evidence: dict[str, Any] = {
        "doc_type": doc_type,
        "expected_extension": expected_extension,
        "native_lookup_succeeded": True,
    }
    if type(value) is not str:
        evidence["native_value_type"] = "null" if value is None else "non_string"
        reason = "default_template_missing" if value is None else "default_template_invalid_path"
        if value is None:
            evidence["path_issue"] = "no_path"
        return None, reason, evidence

    evidence["native_template_path"] = value
    if not value:
        evidence["path_issue"] = "no_path"
        return None, "default_template_missing", evidence
    native_path = ordinary_windows_path(value)
    if native_path is None:
        return None, "default_template_invalid_path", evidence
    evidence["actual_extension"] = native_path.suffix.lower()
    if evidence["actual_extension"] != expected_extension:
        return None, "default_template_type_mismatch", evidence

    try:
        resolved = Path(value).resolve(strict=True)
        resolved_path = ordinary_windows_path(str(resolved))
        if resolved_path is None:
            return None, "default_template_invalid_path", evidence
        if resolved_path.suffix.lower() != expected_extension:
            evidence["resolved_extension"] = resolved_path.suffix.lower()
            return None, "default_template_type_mismatch", evidence
        if not stat.S_ISREG(resolved.stat().st_mode):
            return None, "default_template_invalid_path", evidence
        with resolved.open("rb") as stream:
            if not stream.read(1):
                return None, "default_template_invalid_path", evidence
    except (ValueError, RuntimeError):
        return None, "default_template_invalid_path", evidence
    except OSError as exc:
        # The Windows error can distinguish an unavailable network name or
        # device from absence even when the exception uses an ENOENT mapping.
        winerror = getattr(exc, "winerror", None)
        if winerror in (123, 161, 267) or (
            winerror is None and exc.errno in (errno.ENOTDIR, errno.ELOOP)
        ):
            return None, "default_template_invalid_path", evidence
        if winerror in (2, 3) or (winerror is None and exc.errno == errno.ENOENT):
            evidence["path_issue"] = "file_not_found"
            return None, "default_template_missing", evidence
        return None, "default_template_unavailable", evidence
    return resolved, None, evidence


def readable_file(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        raise ValueError("absolute path required")
    path = path.resolve(strict=True)
    if not path.is_file():
        raise ValueError("regular file required")
    with path.open("rb") as stream:
        if not stream.read(1):
            raise ValueError("nonempty file required")
    return path


def check_storage_signature(path: Path) -> None:
    """Check the compound storage header after resolving the template path."""
    with path.open("rb") as stream:
        if stream.read(len(_NATIVE_STORAGE_SIGNATURE)) != _NATIVE_STORAGE_SIGNATURE:
            raise ValueError("Template must use native Solid Edge compound storage.")


def creation_template(template: str, suffix: str) -> Path:
    """Preflight the file and storage signature. Solid Edge validates the native format."""
    normalized, error = validate_path(template)
    if error:
        raise ValueError(error["error"])
    path = readable_file(os.path.abspath(normalized))
    if path.suffix.lower() != suffix:
        raise ValueError(f"Template must use the {suffix} extension.")
    check_storage_signature(path)
    return path
