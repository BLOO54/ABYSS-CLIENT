from __future__ import annotations

import ctypes
from ctypes import wintypes
import os


GWL_STYLE = -16
GWL_EXSTYLE = -20
GA_ROOT = 2

WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_SYSMENU = 0x00080000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WS_EX_APPWINDOW = 0x00040000
WS_EX_TOOLWINDOW = 0x00000080

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_FRAMECHANGED = 0x0020
SWP_NOACTIVATE = 0x0010


def borderless_window_style_values(window_style: int, extended_style: int) -> tuple[int, int]:
    """Remove the native caption/frame while keeping a normal Alt+Tab app window."""
    window_style &= ~(WS_CAPTION | WS_THICKFRAME)
    extended_style = (extended_style | WS_EX_APPWINDOW) & ~WS_EX_TOOLWINDOW
    return window_style, extended_style


def root_window_handle(root, user32=None) -> int:
    """Return Tk's actual top-level HWND, not its child client-area HWND."""
    client_hwnd = int(root.winfo_id())
    if user32 is None:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
    get_ancestor = user32.GetAncestor
    get_ancestor.argtypes = [wintypes.HWND, wintypes.UINT]
    get_ancestor.restype = wintypes.HWND
    top_level = get_ancestor(wintypes.HWND(client_hwnd), GA_ROOT)
    return int(top_level or client_hwnd)


def apply_windows_borderless_style(root) -> None:
    """Apply custom ABYSS chrome to the real Windows top-level window."""
    if os.name != "nt":
        return

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    hwnd = root_window_handle(root, user32)

    get_long = user32.GetWindowLongW
    get_long.argtypes = [wintypes.HWND, ctypes.c_int]
    get_long.restype = wintypes.LONG
    set_long = user32.SetWindowLongW
    set_long.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
    set_long.restype = wintypes.LONG
    set_pos = user32.SetWindowPos
    set_pos.argtypes = [
        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, wintypes.UINT,
    ]
    set_pos.restype = wintypes.BOOL

    window_style = get_long(wintypes.HWND(hwnd), GWL_STYLE)
    extended_style = get_long(wintypes.HWND(hwnd), GWL_EXSTYLE)
    new_window_style, new_extended_style = borderless_window_style_values(
        window_style, extended_style
    )
    # WM_MAP can fire again after restoring the app. Avoid issuing redundant
    # frame-change requests, which can cause unnecessary redraws and flicker.
    if (new_window_style, new_extended_style) == (window_style, extended_style):
        return

    set_long(wintypes.HWND(hwnd), GWL_STYLE, new_window_style)
    set_long(wintypes.HWND(hwnd), GWL_EXSTYLE, new_extended_style)
    changed = set_pos(
        wintypes.HWND(hwnd), None, 0, 0, 0, 0,
        SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED,
    )
    if not changed:
        error = ctypes.get_last_error()
        raise OSError(error, "Windows could not apply the ABYSS borderless window style.")

 
def move_windows_window(root, x: int, y: int, user32=None) -> bool:
    """Move the top-level ABYSS window without entering the Win32 modal drag loop."""
    if os.name != "nt":
        return False
    if user32 is None:
        user32 = ctypes.WinDLL("user32", use_last_error=True)

    hwnd = root_window_handle(root, user32)
    set_pos = user32.SetWindowPos
    set_pos.argtypes = [
        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, wintypes.UINT,
    ]
    set_pos.restype = wintypes.BOOL
    moved = set_pos(
        wintypes.HWND(hwnd), None, int(x), int(y), 0, 0,
        SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE,
    )
    if not moved:
        error = ctypes.get_last_error()
        raise OSError(error, "Windows could not move the ABYSS window.")
    return True
