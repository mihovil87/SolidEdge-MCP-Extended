"""A single, long-lived COM worker thread.

COM interface pointers obtained on one apartment must not be used from another
thread without marshaling. FastMCP dispatches synchronous tool functions onto
an anyio worker-thread pool, so without intervention each tool call may run on
a different thread than the one that created the cached ``Application``,
``Document`` and ``Profile`` pointers held by the managers. That produces
``CO_E_NOTINITIALIZED`` on first use and ``RPC_E_WRONG_THREAD`` afterwards.

Every registered tool and resource is wrapped with :func:`on_com_thread`, which
marshals the call onto one dedicated STA thread that calls ``CoInitializeEx``
exactly once. Calls made while already on that thread run inline, so backend
code may call other backend code freely.
"""

from __future__ import annotations

import functools
import math
import os
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor, wait
from typing import Any, ParamSpec, TypeVar

from solidedge_mcp.backends.logging import get_logger

_logger = get_logger(__name__)

P = ParamSpec("P")
R = TypeVar("R")

try:
    import pythoncom
except ImportError:  # pragma: no cover - non-Windows
    pythoncom = None


CALL_TIMEOUT_ENV = "SOLIDEDGE_MCP_CALL_TIMEOUT"
DEFAULT_CALL_TIMEOUT = 120.0
RECOVERY_GUIDANCE = (
    "Resolve any dialog in Solid Edge. After the call finishes, inspect the affected "
    "document and verify its identity, geometry, feature tree and save state before "
    "restarting the development MCP server. A timed-out call may have completed."
)


def call_timeout_seconds() -> float | None:
    try:
        seconds = float(os.environ.get(CALL_TIMEOUT_ENV, DEFAULT_CALL_TIMEOUT))
    except ValueError:
        return DEFAULT_CALL_TIMEOUT
    if not math.isfinite(seconds) or seconds > threading.TIMEOUT_MAX:
        return DEFAULT_CALL_TIMEOUT
    return seconds if seconds > 0 else None


class ComUnavailable(RuntimeError):
    def __init__(self, state: dict[str, Any]) -> None:
        self.state = state
        super().__init__(f"Solid Edge COM unavailable during {state['call']}")


def dialog_status() -> list[dict[str, Any]]:
    """Inspect only the connected process, without using the COM apartment."""
    try:
        from solidedge_mcp.backends.dialogs import open_dialogs
        from solidedge_mcp.managers import connection

        pid = connection.process_id
        return open_dialogs(pid) if pid is not None else []
    except Exception as exc:
        _logger.debug("Could not enumerate Solid Edge dialogs: %s", exc)
        return []


class ComThread:
    """Owns the one thread on which all COM traffic happens."""

    def __init__(self) -> None:
        self._executor: ThreadPoolExecutor | None = None
        self._thread_ident: int | None = None
        self._lock = threading.RLock()
        self._inflight: tuple[Future[Any], str, float] | None = None
        self._recovery_call: str | None = None

    def _initializer(self) -> None:
        self._thread_ident = threading.get_ident()
        if pythoncom is not None:
            try:
                pythoncom.CoInitializeEx(pythoncom.COINIT_APARTMENTTHREADED)
                _logger.debug("COM apartment initialised on worker thread")
            except Exception as exc:  # already initialised, or non-COM host
                _logger.debug(f"CoInitializeEx skipped: {exc}")

    def _get_executor(self) -> ThreadPoolExecutor:
        with self._lock:
            if self._executor is None:
                self._executor = ThreadPoolExecutor(
                    max_workers=1,
                    thread_name_prefix="solidedge-com",
                    initializer=self._initializer,
                )
            return self._executor

    def is_current(self) -> bool:
        """True when called from the COM worker thread itself."""
        return self._thread_ident is not None and threading.get_ident() == self._thread_ident

    def _status_locked(self) -> dict[str, Any]:
        state: dict[str, Any] = {
            "busy": self._inflight is not None,
            "recovery_required": self._recovery_call is not None,
        }
        if self._inflight is not None:
            future, name, started = self._inflight
            state.update(
                call=name, running_seconds=round(time.monotonic() - started, 1),
                still_running=not future.done(),
            )
        elif self._recovery_call is not None:
            state["call"] = self._recovery_call
        return state

    def status(self) -> dict[str, Any]:
        with self._lock:
            return self._status_locked()

    def run(self, fn: Callable[P, R], *args: P.args, **kwargs: P.kwargs) -> R:
        """Run one operation at a time. A timed-out operation quarantines COM."""
        if self.is_current():
            return fn(*args, **kwargs)
        limit = call_timeout_seconds()
        name = getattr(fn, "__name__", "call")
        with self._lock:
            if self._inflight is not None or self._recovery_call is not None:
                raise ComUnavailable(self._status_locked())
            started = time.monotonic()
            future = self._get_executor().submit(fn, *args, **kwargs)
            self._inflight = (future, name, started)

        done, _ = wait((future,), timeout=limit)
        with self._lock:
            if not done:
                self._recovery_call = name
                state = self._status_locked()
                # Release the in-flight slot only when the abandoned call actually finishes.
                future.add_done_callback(self._clear_inflight)
                raise ComUnavailable({**state, "timed_out": True, "timeout_seconds": limit})
            self._inflight = None
        return future.result()

    def _clear_inflight(self, future: Future[Any]) -> None:
        with self._lock:
            if self._inflight is not None and self._inflight[0] is future:
                self._inflight = None

    def shutdown(self) -> None:
        with self._lock:
            if self._executor is not None:
                self._executor.shutdown(wait=False)
                # Retain this executor while a call is running so no new apartment
                # can race it or use its COM proxies.
                if self._inflight is None:
                    self._executor = None
                    self._thread_ident = None


com_thread = ComThread()


def on_com_thread(fn: Callable[P, R]) -> Callable[P, R]:
    """Decorator: run ``fn`` on the COM worker thread.

    Preserves the signature and annotations (via ``functools.wraps`` and
    ``__wrapped__``) so FastMCP still derives the JSON schema from ``fn``.
    """

    @functools.wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return com_thread.run(fn, *args, **kwargs)
        except ComUnavailable as exc:
            result = {"error": str(exc), **exc.state, "dialogs": dialog_status()}
            if exc.state["recovery_required"]:
                result["next_step"] = RECOVERY_GUIDANCE
            return result  # type: ignore[return-value]

    return wrapper
