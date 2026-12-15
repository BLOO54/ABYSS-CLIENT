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

WM_NCLBUTTONDOWN = 0x00A1
HTCAPTION = 2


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
    window_style, extended_style = borderless_window_style_values(
        window_style, extended_style
    )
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


def begin_windows_window_drag(root, user32=None) -> bool:
    """Ask Windows to move the frameless app as if its title bar were grabbed."""
    if os.name != "nt":
        return False
    if user32 is None:
        user32 = ctypes.WinDLL("user32", use_last_error=True)

    hwnd = root_window_handle(root, user32)
    release_capture = user32.ReleaseCapture
    release_capture.argtypes = []
    release_capture.restype = wintypes.BOOL
    send_message = user32.SendMessageW
    send_message.argtypes = [
        wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t,
    ]
    send_message.restype = ctypes.c_ssize_t

    # The system handles the entire pointer-tracking/move loop. Tk no longer
    # receives a stream of geometry changes for every intermediate mouse point.
    release_capture()
    send_message(wintypes.HWND(hwnd), WM_NCLBUTTONDOWN, HTCAPTION, 0)
    return True
