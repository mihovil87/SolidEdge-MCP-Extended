"""Inspect visible Solid Edge modal dialogs without COM or window input."""

from __future__ import annotations

import ctypes
import sys
from typing import Any

_DIALOG_CLASS = "#32770"
_BUTTON_CLASS = "button"


def _user32() -> Any | None:
    if sys.platform != "win32":
        return None
    return getattr(ctypes, "windll", None) and ctypes.windll.user32


def _visible_dialogs(process_id: int) -> list[tuple[int, str]]:
    """Return visible dialog handles and titles for the requested process."""
    user32 = _user32()
    if user32 is None:
        return []
    callback = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    found: list[tuple[int, str]] = []

    def on_window(hwnd: int, _: Any) -> bool:
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(ctypes.c_void_p(hwnd), cls, len(cls))
        if cls.value == _DIALOG_CLASS and _window_process_id(hwnd) == process_id:
            if user32.IsWindowVisible(ctypes.c_void_p(hwnd)):
                title = ctypes.create_unicode_buffer(512)
                user32.GetWindowTextW(ctypes.c_void_p(hwnd), title, len(title))
                found.append((hwnd, title.value))
        return True

    user32.EnumWindows(callback(on_window), 0)
    return found


def _window_process_id(hwnd: int) -> int | None:
    user32 = _user32()
    if user32 is None:
        return None
    pid = ctypes.c_ulong(0)
    user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
    return int(pid.value) or None


def _dialog_children(hwnd: int) -> tuple[list[str], list[tuple[int, str]]]:
    """(static texts, [(button hwnd, caption)]) of one dialog."""
    user32 = _user32()
    texts: list[str] = []
    buttons: list[tuple[int, str]] = []
    if user32 is None:
        return texts, buttons
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def on_child(child: Any, _: Any) -> bool:
        text = ctypes.create_unicode_buffer(1024)
        # GetWindowText cannot retrieve foreign-process control text.
        # WM_GETTEXT is a system message marshalled by Windows.
        copied = ctypes.c_size_t()
        user32.SendMessageTimeoutW(
            ctypes.c_void_p(child), 0x000D, ctypes.c_size_t(len(text)), text,
            0x0002, 100, ctypes.byref(copied),
        )
        if not text.value:
            return True
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(ctypes.c_void_p(child), cls, len(cls))
        if cls.value.lower() == _BUTTON_CLASS:
            buttons.append((int(child), text.value.replace("&", "")))
        else:
            texts.append(text.value)
        return True

    user32.EnumChildWindows(ctypes.c_void_p(hwnd), proto(on_child), 0)
    return texts, buttons


def open_dialogs(process_id: int) -> list[dict[str, Any]]:
    """Visible dialog boxes: ``hwnd``, ``title``, ``text``, ``buttons``, ``process_id``.

    """
    found: list[dict[str, Any]] = []
    for hwnd, title in _visible_dialogs(process_id):
        if _window_process_id(hwnd) != process_id:
            continue
        texts, buttons = _dialog_children(hwnd)
        found.append(
            {
                "hwnd": hwnd,
                "title": title,
                "text": texts,
                "buttons": [caption for _, caption in buttons],
                "process_id": process_id,
            }
        )
    return found
