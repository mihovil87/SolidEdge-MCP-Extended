"""Offline tests for process-scoped dialog inspection."""

from solidedge_mcp.backends import dialogs


def test_reports_dialogs_owned_by_connected_process(monkeypatch):
    def enumerate_windows(pid):
        assert pid == 42
        return [(7, "Solid Edge"), (8, "Stale window")]

    monkeypatch.setattr(dialogs, "_visible_dialogs", enumerate_windows)
    monkeypatch.setattr(dialogs, "_window_process_id", {7: 42, 8: 55}.get)
    monkeypatch.setattr(dialogs, "_dialog_children", lambda hwnd: (["Warning"], [(9, "OK")]))
    assert dialogs.open_dialogs(42) == [
        {"hwnd": 7, "title": "Solid Edge", "text": ["Warning"], "buttons": ["OK"], "process_id": 42}
    ]


def test_without_user32_returns_no_dialogs(monkeypatch):
    monkeypatch.setattr(dialogs, "_user32", lambda: None)
    assert dialogs.open_dialogs(42) == []
