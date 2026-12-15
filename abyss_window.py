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


def begin_native_window_drag(root, user32=None) -> bool:
    """Use Windows' native move loop for a custom borderless title bar."""
    if os.name != "nt" and user32 is None:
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

    # Release Tk's client-area mouse capture before asking Windows to move the
    # top-level window as though the user had grabbed its title bar.
    release_capture()
    send_message(wintypes.HWND(hwnd), WM_NCLBUTTONDOWN, HTCAPTION, 0)
    return True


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
    set_long(wintypes.HWND(hwnd), GWL_STYLE, window_style)
    set_long(wintypes.HWND(hwnd), GWL_EXSTYLE, extended_style)
    changed = set_pos(
        wintypes.HWND(hwnd), None, 0, 0, 0, 0,
        SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED,
    )
    if not changed:
        error = ctypes.get_last_error()
        raise OSError(error, "Windows could not apply the ABYSS borderless window style.")
