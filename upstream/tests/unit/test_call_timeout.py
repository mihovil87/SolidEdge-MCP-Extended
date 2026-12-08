import threading

import pytest

from solidedge_mcp.backends.com_thread import CALL_TIMEOUT_ENV, ComThread, ComUnavailable


def test_timeout_blocks_all_calls_even_after_worker_finishes(monkeypatch):
    worker = ComThread()
    release = threading.Event()
    entered = threading.Event()
    calls = []

    def pending():
        entered.set()
        release.wait(5)

    monkeypatch.setenv(CALL_TIMEOUT_ENV, "0.1")
    try:
        with pytest.raises(ComUnavailable) as timed_out:
            worker.run(pending)
        assert entered.is_set()
        assert timed_out.value.state["timed_out"] is True
        assert worker.status()["still_running"] is True

        with pytest.raises(ComUnavailable):
            worker.run(calls.append, "queued")

        release.set()
        worker._get_executor().submit(lambda: None).result(timeout=5)
        assert worker.status() == {
            "busy": False, "recovery_required": True, "call": "pending"
        }
        with pytest.raises(ComUnavailable):
            worker.run(calls.append, "after completion")
        assert not calls
    finally:
        release.set()
        worker.shutdown()


def test_backend_timeout_error_does_not_quarantine_com():
    worker = ComThread()

    def raises_timeout():
        raise TimeoutError("backend")

    try:
        with pytest.raises(TimeoutError, match="backend"):
            worker.run(raises_timeout)
        assert worker.status() == {"busy": False, "recovery_required": False}
        assert worker.run(lambda: 42) == 42
    finally:
        worker.shutdown()
