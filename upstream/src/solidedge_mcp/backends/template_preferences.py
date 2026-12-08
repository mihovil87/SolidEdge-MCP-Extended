"""Windows per-user template preferences. This service is independent of MCP and COM."""

from __future__ import annotations

import errno
import hashlib
import json
import math
import os
import re
import stat
import tempfile
import time
import tomllib
from contextlib import contextmanager, suppress
from datetime import date, datetime
from datetime import time as wall_time
from pathlib import Path, PureWindowsPath
from typing import TYPE_CHECKING, Any

from .templates import TARGETS, assess_native_default, ordinary_windows_path

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

_CHANNELS = ("stable", "development")
_TABLE = "template_preferences"
_VERSION = 1
_MISSING = object()


class PreferenceError(Exception):
    """A classified failure suitable for an eventual management response."""

    def __init__(self, reason: str, message: str, *, revision: str | None = None) -> None:
        super().__init__(message)
        self.reason = reason
        self.revision = revision


def _windows_profile() -> tuple[Path, str]:
    # Shell known-folder lookup with the don't-verify flag. Neither directory
    # creation nor COM initialization is needed. The token SID scopes revisions.
    import ctypes
    from uuid import UUID

    import win32api
    import win32con
    import win32security

    folder_id = UUID("F1B32785-6FBA-4FCF-9D55-7B8E7F157091")
    identifier = (ctypes.c_ubyte * 16).from_buffer_copy(folder_id.bytes_le)
    access = win32con.TOKEN_QUERY | win32con.TOKEN_IMPERSONATE | win32con.TOKEN_DUPLICATE
    token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), access)
    root = ctypes.c_wchar_p()
    try:
        result = ctypes.windll.shell32.SHGetKnownFolderPath(
            ctypes.byref(identifier), 0x4000, ctypes.c_void_p(int(token)), ctypes.byref(root)
        )
        if result != 0 or root.value is None:
            raise PreferenceError(
                "profile_unavailable",
                f"LocalAppData lookup failed (0x{result & 0xFFFFFFFF:08X}).",
            )
        path = Path(root.value)
        sid, _ = win32security.GetTokenInformation(token, win32security.TokenUser)
        user = win32security.ConvertSidToStringSid(sid)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(ctypes.cast(root, ctypes.c_void_p))
        token.Close()
    _qualify_windows_profile(path)
    return path, user


def _check_path(path: Path, *, directory: bool = False) -> bool:
    try:
        info = path.lstat()
    except OSError as exc:
        # Windows maps some network and device errors to ENOENT as well.
        # Only native file/path-not-found codes establish a missing entry.
        if getattr(exc, "winerror", None) in (2, 3):
            return False
        raise PreferenceError(
            "configuration_unreadable", "Cannot read preference storage."
        ) from exc
    if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise PreferenceError("unsafe_location", "Preference storage traverses a reparse point.")
    if directory:
        valid = stat.S_ISDIR(info.st_mode)
    else:
        valid = stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    if not valid:
        raise PreferenceError("unsafe_location", "Unexpected file type in preference storage.")
    return True


def _qualify_windows_profile(root: Path) -> None:
    """Qualify the existing directory without opening or creating preference files."""
    import ntsecuritycon
    import pywintypes
    import win32api
    import win32con
    import win32file

    if not root.is_absolute() or re.fullmatch(r"[A-Za-z]:", root.drive) is None:
        raise PreferenceError("unsupported_profile_volume", "LocalAppData needs a local drive.")
    if ".." in root.parts:
        raise PreferenceError("unsafe_location", "LocalAppData must be a canonical path.")

    try:
        # Reject obvious remote and absent roots before traversing the profile.
        if win32file.GetDriveType(root.anchor) != win32con.DRIVE_FIXED:
            raise PreferenceError(
                "unsupported_profile_volume", "LocalAppData needs a fixed local volume."
            )
        mapping = win32file.QueryDosDevice(root.drive).split("\0", 1)[0]
        if re.fullmatch(r"\\Device\\HarddiskVolume[0-9]+", mapping, re.IGNORECASE) is None:
            raise PreferenceError(
                "unsupported_profile_volume", "LocalAppData drive mapping is unverified."
            )
        for directory in (*reversed(root.parents), root):
            if not _check_path(directory, directory=True):
                raise PreferenceError("profile_unavailable", "LocalAppData directory is missing.")
        volume = win32file.GetVolumePathName(str(root))
        if PureWindowsPath(volume) != PureWindowsPath(root.anchor):
            raise PreferenceError(
                "unsupported_profile_volume", "LocalAppData is on a redirected volume."
            )
        _, serial, _, flags, filesystem = win32api.GetVolumeInformation(volume)
        if (
            filesystem.casefold() != "ntfs"
            or not flags & win32con.FILE_PERSISTENT_ACLS
            or flags & win32con.FILE_READ_ONLY_VOLUME
        ):
            raise PreferenceError(
                "unsupported_profile_filesystem", "LocalAppData needs writable NTFS with ACLs."
            )
        handle = win32file.CreateFile(
            str(root),
            ntsecuritycon.FILE_LIST_DIRECTORY | ntsecuritycon.FILE_READ_ATTRIBUTES,
            win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE | win32con.FILE_SHARE_DELETE,
            None,
            win32con.OPEN_EXISTING,
            win32file.FILE_FLAG_BACKUP_SEMANTICS | win32file.FILE_FLAG_OPEN_REPARSE_POINT,
            None,
        )
        try:
            final = win32file.GetFinalPathNameByHandle(handle, 0)
            file_info = win32file.GetFileInformationByHandle(handle)
        finally:
            handle.Close()
        attributes, directory_serial = file_info[0], file_info[4]
        if (
            not final.startswith("\\\\?\\")
            or PureWindowsPath(final[4:]) != PureWindowsPath(root)
            or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not attributes & stat.FILE_ATTRIBUTE_DIRECTORY
            or (directory_serial & 0xFFFFFFFF) != (serial & 0xFFFFFFFF)
        ):
            raise PreferenceError(
                "unsafe_location", "LocalAppData handle did not match its volume."
            )
    except pywintypes.error as exc:
        raise PreferenceError(
            "profile_volume_query_failed",
            f"Windows profile-volume check failed in {exc.funcname} ({exc.winerror}).",
        ) from exc


@contextmanager
def _exclusive_lock(path: Path, timeout: float) -> Iterator[None]:
    import msvcrt

    _check_path(path)
    with path.open("a+b") as lock:
        lock.seek(0)
        deadline = time.monotonic() + timeout
        while True:
            try:
                # Byte zero can be locked beyond EOF. Closing the handle
                # releases the lock, including on process termination.
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise PreferenceError("lock_timeout", "Preference storage is busy.") from exc
                time.sleep(min(0.025, remaining))
        yield


def _quoted(value: str) -> str:
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


def _toml_value(value: Any) -> str:
    """Emit the data model produced by tomllib, including unknown values."""
    if isinstance(value, str):
        return _quoted(value)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and math.isnan(value):
        return "-nan" if math.copysign(1, value) < 0 else "nan"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, (datetime, date, wall_time)):
        return value.isoformat()
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    if isinstance(value, dict):
        values = (f"{_quoted(key)} = {_toml_value(item)}" for key, item in value.items())
        return "{ " + ", ".join(values) + " }"
    raise TypeError(f"Unsupported TOML value: {type(value).__name__}")


def _encode(data: dict[str, Any]) -> bytes:
    lines = [
        f"{_quoted(key)} = {_toml_value(value)}"
        for key, value in data.items()
        if key != _TABLE
    ]
    lines.extend(("", f"[{_TABLE}]"))
    lines.extend(f"{_quoted(key)} = {_toml_value(value)}" for key, value in data[_TABLE].items())
    output = "\n".join(lines) + "\n"
    # Canonical serialization provides type-sensitive comparison, including
    # NaN, signed zero, datetimes and nested unknown values.
    original = {key: _toml_value(value) for key, value in data.items()}
    encoded = {key: _toml_value(value) for key, value in tomllib.loads(output).items()}
    if original != encoded:
        raise ValueError("TOML values changed during serialization.")
    return output.encode("utf-8")


def _path_problem(value: Any, suffix: str) -> str | None:
    if type(value) is not str:
        return "invalid_value_type"
    if not value or ordinary_windows_path(value) is None:
        return "invalid_template_path"
    if PureWindowsPath(value).suffix.lower() != suffix:
        return "template_type_mismatch"
    return None


class TemplatePreferenceStore:
    """Create at the trusted installation boundary with an explicit channel.

    The profile and file probe hooks are for isolated fixtures. A request can
    select a template file but cannot select a configuration location.
    """

    def __init__(
        self,
        channel: str,
        *,
        profile: Callable[[], tuple[Path, str]] = _windows_profile,
        probe: Callable[..., Any] = assess_native_default,
        lock_timeout: float = 2.0,
    ) -> None:
        if type(channel) is not str or channel not in _CHANNELS:
            raise PreferenceError("invalid_channel", "Select stable or development.")
        if not math.isfinite(lock_timeout) or lock_timeout < 0:
            raise ValueError("Lock timeout must be finite and nonnegative.")
        try:
            root, user = profile()
        except PreferenceError:
            raise
        except Exception as exc:
            raise PreferenceError(
                "profile_unavailable", "Cannot resolve current-user LocalAppData."
            ) from exc
        if not root.is_absolute() or not root.drive or root.drive.startswith("\\") or not user:
            raise PreferenceError("profile_unavailable", "A local user profile is required.")
        self.channel = channel
        self._profile_root = root
        self.path = root / "SolidEdgeMCP" / channel / "template-preferences.toml"
        self._scope = hashlib.sha256(
            json.dumps([user, channel, os.path.normcase(str(root))]).encode("utf-8")
        ).hexdigest()
        self._probe = probe
        self._lock_timeout = lock_timeout

    def _check_location(self) -> bool:
        for parent in reversed(self.path.parents):
            if not _check_path(parent, directory=True):
                if self._profile_root.is_relative_to(parent):
                    raise PreferenceError(
                        "profile_unavailable", "Current-user LocalAppData is not available."
                    )
                return False
        return _check_path(self.path)

    def _read_bytes(self) -> bytes | None:
        if not self._check_location():
            return None
        try:
            return self.path.read_bytes()
        except OSError as exc:
            winerror = getattr(exc, "winerror", None)
            # The Windows CRT-backed file read can lose the native error.
            # Recheck the ancestry and entry before accepting apparent absence.
            missing = winerror in (2, 3) or (winerror is None and exc.errno == errno.ENOENT)
            if missing and not self._check_location():
                return None
            raise PreferenceError(
                "configuration_unreadable", "Cannot read preference storage."
            ) from exc

    def _revision(self, raw: bytes | None) -> str:
        digest = "missing" if raw is None else hashlib.sha256(raw).hexdigest()
        return f"v1:{self._scope}:{digest}"

    def _read(self) -> tuple[bytes | None, dict[str, Any]]:
        raw = self._read_bytes()
        if raw is None:
            return None, {"schema_version": _VERSION}
        try:
            data = tomllib.loads(raw.decode("utf-8"))
        except (ValueError, RecursionError) as exc:
            raise PreferenceError("configuration_corrupt", "Preference TOML is malformed.") from exc
        version = data.get("schema_version")
        if type(version) is not int or version != _VERSION:
            raise PreferenceError("unsupported_schema", "Expected integer schema_version = 1.")
        if not isinstance(data.get(_TABLE, {}), dict):
            raise PreferenceError("configuration_corrupt", "template_preferences must be a table.")
        return raw, data

    def _snapshot(self, raw: bytes | None, data: dict[str, Any]) -> dict[str, Any]:
        values = data.get(_TABLE, {})
        entries = {}
        for target, (suffix, _, _) in TARGETS.items():
            if target not in values:
                entries[target] = {"state": "unset"}
                continue
            value = values[target]
            reason = _path_problem(value, suffix)
            entries[target] = (
                {"state": "invalid", "reason": reason}
                if reason else {"state": "configured", "path": value}
            )
        return {
            "scope": "mcp_user",
            "channel": self.channel,
            "schema_version": _VERSION,
            "revision": self._revision(raw),
            "preferences": entries,
        }

    def inspect(self) -> dict[str, Any]:
        """Return structural diagnostics without probing template files or writing."""
        return self._snapshot(*self._read())

    def update(
        self,
        *,
        action: str,
        target_type: str,
        expected_revision: str,
        confirm: bool = False,
        template: str | object = _MISSING,
    ) -> dict[str, Any]:
        """Apply one explicitly approved mutation against an inspected revision."""
        if confirm is not True:
            raise PreferenceError("confirmation_required", "Explicit user approval is required.")
        if type(action) is not str or action not in ("set", "remove"):
            raise PreferenceError("invalid_request", "Select set or remove.")
        if type(target_type) is not str or target_type not in TARGETS:
            raise PreferenceError("invalid_request", "Select a supported template document type.")
        if type(expected_revision) is not str or not re.fullmatch(
            r"v1:[a-f0-9]{64}:(?:missing|[a-f0-9]{64})", expected_revision
        ):
            raise PreferenceError("invalid_request", "Supply the revision returned by inspection.")
        if not expected_revision.startswith(f"v1:{self._scope}:"):
            raise PreferenceError("preference_conflict", "Revision belongs to another profile.")
        suffix, code, _ = TARGETS[target_type]
        if action == "set":
            problem = _path_problem(template, suffix)
            if problem is not None:
                raise PreferenceError(problem, f"Supply an absolute {suffix} template path.")
        elif template is not _MISSING:
            raise PreferenceError("invalid_request", "Removal does not take a template path.")

        raw, data = self._read()
        self._require_revision(raw, expected_revision)
        if action == "remove" and target_type not in data.get(_TABLE, {}):
            return {"status": "unchanged", **self._snapshot(raw, data)}
        if action == "set":
            # The probe can reach a UNC share. Run it before taking the lock.
            _, reason, _ = self._probe(template, code, suffix)
            if reason:
                raise PreferenceError(reason, "The selected template file is not usable.")
        return self._update_locked(action, target_type, expected_revision, template)

    def _require_revision(self, raw: bytes | None, expected: str) -> None:
        actual = self._revision(raw)
        if actual != expected:
            raise PreferenceError(
                "preference_conflict", "Inspect preferences again.", revision=actual
            )

    def _update_locked(
        self, action: str, target: str, expected: str, template: Any
    ) -> dict[str, Any]:
        try:
            self._require_revision(self._read_bytes(), expected)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._check_location()
            lock_path = self.path.with_suffix(".lock")
            with _exclusive_lock(lock_path, self._lock_timeout):
                raw, data = self._read()
                self._require_revision(raw, expected)
                previous = self._snapshot(raw, data)["preferences"][target]
                values = data.setdefault(_TABLE, {})
                if action == "set":
                    if values.get(target) == template:
                        return {"status": "unchanged", **self._snapshot(raw, data)}
                    values[target] = template
                else:
                    del values[target]
                try:
                    output = _encode(data)
                except (ValueError, TypeError, RecursionError) as exc:
                    raise PreferenceError(
                        "serialization_failed", "Cannot preserve configuration values."
                    ) from exc
                self._replace(output, expected)
                return {"status": "updated", "previous": previous, **self._snapshot(output, data)}
        except OSError as exc:
            raise PreferenceError("write_failed", "Could not write preference storage.") from exc

    def _replace(self, output: bytes, expected: str) -> None:
        temporary: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=self.path.parent, prefix=".template-preferences-", suffix=".tmp", delete=False
            ) as stream:
                temporary = Path(stream.name)
                stream.write(output)
                stream.flush()
                os.fsync(stream.fileno())
            deadline = time.monotonic() + self._lock_timeout
            while True:
                self._require_revision(self._read_bytes(), expected)
                try:
                    os.replace(temporary, self.path)
                except OSError as exc:
                    observed = self._observe_revision()
                    if observed != expected:
                        raise PreferenceError(
                            "completion_uncertain", "Inspect preferences before retrying.",
                            revision=observed,
                        ) from exc
                    remaining = deadline - time.monotonic()
                    if getattr(exc, "winerror", None) not in (32, 33) or remaining <= 0:
                        raise
                    time.sleep(min(0.025, remaining))
                else:
                    temporary = None
                    break
            observed = self._observe_revision()
            if observed != self._revision(output):
                raise PreferenceError(
                    "completion_uncertain", "Inspect preferences before retrying.",
                    revision=observed,
                )
        finally:
            if temporary is not None:
                # Preserve the primary outcome if cleanup is blocked.
                with suppress(OSError):
                    temporary.unlink(missing_ok=True)

    def _observe_revision(self) -> str | None:
        try:
            return self._revision(self._read_bytes())
        except PreferenceError:
            return None
