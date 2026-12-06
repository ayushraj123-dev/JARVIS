"""Safe Windows window management via user32 APIs (never force-closes apps)."""

from __future__ import annotations

import ctypes
from ctypes import wintypes

_SW_MINIMIZE = 6
_SW_MAXIMIZE = 3
_SW_RESTORE = 9
_WM_COMMAND = 0x0111
_MIN_ALL = 419
_MIN_ALL_UNDO = 416


def list_open_windows() -> list[tuple[int, str]]:
    """Return visible top-level (hwnd, title) pairs."""
    user32 = ctypes.windll.user32
    results: list[tuple[int, str]] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def _enum_cb(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value.strip()
                if title:
                    results.append((int(hwnd), title))
        return True

    user32.EnumWindows(_enum_cb, 0)
    return results


def minimize_all_windows() -> str:
    """Minimize all open windows cleanly via Shell_TrayWnd."""
    user32 = ctypes.windll.user32
    tray = user32.FindWindowW("Shell_TrayWnd", None)
    if tray:
        user32.SendMessageW(tray, _WM_COMMAND, _MIN_ALL, 0)
        return "Minimized all windows."
    raise RuntimeError("Could not locate Windows taskbar shell.")


def restore_all_windows() -> str:
    """Restore previously minimized windows via Shell_TrayWnd."""
    user32 = ctypes.windll.user32
    tray = user32.FindWindowW("Shell_TrayWnd", None)
    if tray:
        user32.SendMessageW(tray, _WM_COMMAND, _MIN_ALL_UNDO, 0)
        return "Restored minimized windows."
    raise RuntimeError("Could not locate Windows taskbar shell.")


def maximize_active_window() -> str:
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        raise RuntimeError("No active window found.")
    user32.ShowWindow(hwnd, _SW_MAXIMIZE)
    return "Maximized the active window."


def minimize_active_window() -> str:
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        raise RuntimeError("No active window found.")
    user32.ShowWindow(hwnd, _SW_MINIMIZE)
    return "Minimized the active window."


def switch_to_window(app_query: str) -> str:
    """Bring an open window matching app_query to the foreground."""
    q = app_query.strip().lower()
    if not q:
        raise ValueError("Specify an application or window name to switch to.")
    user32 = ctypes.windll.user32
    for hwnd, title in list_open_windows():
        if q in title.lower():
            user32.ShowWindow(hwnd, _SW_RESTORE)
            user32.SetForegroundWindow(hwnd)
            return f"Switched to {title}."
    raise LookupError(f"No open window matching '{app_query}' was found.")
