from __future__ import annotations

import ctypes
import os


GWL_STYLE = -16
GWL_EXSTYLE = -20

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


def borderless_window_style_values(window_style: int, extended_style: int) -> tuple[int, int]:
    """Remove the native frame while keeping the window in normal app switching."""
    window_style &= ~(WS_CAPTION | WS_THICKFRAME)
    extended_style = (extended_style | WS_EX_APPWINDOW) & ~WS_EX_TOOLWINDOW
    return window_style, extended_style


def apply_windows_borderless_style(root) -> None:
    """Apply custom borderless chrome without using Tk's override-redirect mode."""
    if os.name != "nt":
        return

    hwnd = root.winfo_id()
    user32 = ctypes.windll.user32
    window_style = user32.GetWindowLongW(hwnd, GWL_STYLE)
    extended_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    window_style, extended_style = borderless_window_style_values(
        window_style, extended_style
    )

    user32.SetWindowLongW(hwnd, GWL_STYLE, window_style)
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, extended_style)
    changed = user32.SetWindowPos(
        hwnd,
        0,
        0,
        0,
        0,
        0,
        SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED,
    )
    if not changed:
        error = ctypes.get_last_error()
        raise OSError(error, "Windows could not apply the ABYSS borderless window style.")
