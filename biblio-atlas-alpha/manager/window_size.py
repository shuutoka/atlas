"""Save and restore the client window owned by the native launcher."""

import ctypes
from ctypes import wintypes
import os
import threading
import time


def start(profile):
    if os.name != "nt":
        return
    threading.Thread(target=monitor, args=(profile,), daemon=True).start()


def monitor(profile):
    from project import read_file, write_file

    user = ctypes.WinDLL("user32", use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumWindows.argtypes = (callback_type, wintypes.LPARAM)
    user.GetWindowThreadProcessId.argtypes = (
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    )
    user.IsWindowVisible.argtypes = (wintypes.HWND,)
    user.IsIconic.argtypes = (wintypes.HWND,)
    user.IsZoomed.argtypes = (wintypes.HWND,)
    user.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    user.SetWindowPos.argtypes = (
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    )
    file = profile / "window-size.json"
    previous = read_file(file, [])
    window = []

    @callback_type
    def locate(hwnd, _):
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getppid() and user.IsWindowVisible(hwnd):
            window.append(hwnd)
            return False
        return True

    for _ in range(120):
        user.EnumWindows(locate, 0)
        if window:
            break
        time.sleep(0.25)
    if not window:
        return
    hwnd = window[0]
    if len(previous) == 2 and all(
        isinstance(v, int) and 300 <= v <= 16000 for v in previous
    ):
        user.SetWindowPos(hwnd, None, 0, 0, *previous, 0x0002 | 0x0004 | 0x0010)
    while True:
        time.sleep(0.35)
        rect = wintypes.RECT()
        if (
            user.IsIconic(hwnd)
            or user.IsZoomed(hwnd)
            or not user.GetWindowRect(hwnd, ctypes.byref(rect))
        ):
            continue
        size = [rect.right - rect.left, rect.bottom - rect.top]
        if size != previous and min(size) > 0:
            write_file(file, size)
            previous = size
