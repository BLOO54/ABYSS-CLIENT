from __future__ import annotations

import math
import tkinter as tk
from tkinter import font as tkfont


def rounded_rectangle_points(
    width: float, height: float, radius: float, steps: int = 7
) -> tuple[tuple[float, float], ...]:
    """Return clockwise points for a rounded polygon, suitable for a Tk Canvas."""
    width, height = float(width), float(height)
    if width <= 0 or height <= 0:
        return ()

    inset = 0.75
    left = top = inset
    right = max(left, width - inset)
    bottom = max(top, height - inset)
    corner = max(0.0, min(float(radius), (right - left) / 2, (bottom - top) / 2))
    if corner <= 0:
        return ((left, top), (right, top), (right, bottom), (left, bottom))

    corners = (
        (left + corner, top + corner, 180, 270),
        (right - corner, top + corner, 270, 360),
        (right - corner, bottom - corner, 0, 90),
        (left + corner, bottom - corner, 90, 180),
    )
    count = max(2, int(steps))
    points: list[tuple[float, float]] = []
    for cx, cy, start, end in corners:
        for index in range(count + 1):
            angle = math.radians(start + (end - start) * index / count)
            points.append((cx + corner * math.cos(angle), cy + corner * math.sin(angle)))
    return tuple(points)


class RoundedButton(tk.Canvas):
    """A dependency-free, keyboard-accessible rounded button drawn on a Canvas."""

    def __init__(
        self,
        master,
        text: str,
        command=None,
        *,
        bg: str | None = None,
        fg: str = "#EAF8FA",
        activebackground: str | None = None,
        activeforeground: str | None = None,
        highlightbackground: str | None = None,
        highlightthickness: int = 0,
        padx: int = 14,
        pady: int = 8,
        font=("Segoe UI", 9, "bold"),
        radius: int = 11,
        anchor: str = "center",
        width: int | None = None,
        height: int | None = None,
        state: str = "normal",
        cursor: str = "hand2",
    ):
        try:
            surface = str(master.cget("bg"))
        except (AttributeError, tk.TclError):
            surface = "#06111B"

        self._text = str(text)
        self._command = command
        self._background = bg or "#112C3C"
        self._foreground = fg
        self._active_background = activebackground or self._background
        self._active_foreground = activeforeground or fg
        self._border_color = highlightbackground or self._background
        self._border_width = max(0, int(highlightthickness))
        self._padx = max(0, int(padx))
        self._pady = max(0, int(pady))
        self._font = tkfont.Font(master=master, font=font)
        self._radius = max(0, int(radius))
        self._anchor = anchor
        self._state = state
        self._hovered = False
        self._pressed = False
        self._focused = False
        self._fixed_width = width
        self._fixed_height = height
        requested_width = int(width) if width is not None else (
            self._font.measure(self._text) + self._padx * 2 + self._border_width * 2 + 2
        )
        requested_height = int(height) if height is not None else (
            self._font.metrics("linespace") + self._pady * 2 + self._border_width * 2 + 2
        )

        super().__init__(
            master,
            width=max(2, requested_width),
            height=max(2, requested_height),
            bg=surface,
            bd=0,
            highlightthickness=0,
            relief="flat",
            takefocus=1,
            cursor=cursor,
        )
        self._surface = surface
        self.bind("<Configure>", self._on_configure, add="+")
        self.bind("<Enter>", self._on_enter, add="+")
        self.bind("<Leave>", self._on_leave, add="+")
        self.bind("<ButtonPress-1>", self._on_press, add="+")
        self.bind("<ButtonRelease-1>", self._on_release, add="+")
        self.bind("<space>", self._on_key_press, add="+")
        self.bind("<Return>", self._on_key_press, add="+")
        self.bind("<FocusIn>", self._on_focus_in, add="+")
        self.bind("<FocusOut>", self._on_focus_out, add="+")
        self._redraw()

    def _fill_and_text(self) -> tuple[str, str]:
        if self._state == "disabled":
            return self._background, "#668695"
        if self._hovered or self._pressed:
            return self._active_background, self._active_foreground
        return self._background, self._foreground

    def _redraw(self) -> None:
        if not self.winfo_exists():
            return
        width = max(2, self.winfo_width())
        height = max(2, self.winfo_height())
        fill, text_color = self._fill_and_text()
        self.delete("all")

        points = rounded_rectangle_points(
            width, height, min(self._radius, height / 2, width / 2)
        )
        coordinates = [coordinate for point in points for coordinate in point]
        outline = self._active_foreground if self._focused else self._border_color
        outline_width = max(1, self._border_width) if self._focused else self._border_width
        if coordinates:
            self.create_polygon(
                *coordinates,
                fill=fill,
                outline=outline,
                width=outline_width,
                smooth=True,
                splinesteps=16,
            )

        if self._anchor in {"w", "e"}:
            x = self._padx + self._border_width + 1 if self._anchor == "w" else width - self._padx - self._border_width - 1
            anchor = self._anchor
        else:
            x, anchor = width / 2, "center"
        self.create_text(
            x, height / 2,
            text=self._text,
            fill=text_color,
            font=self._font,
            anchor=anchor,
        )

    def _on_configure(self, _event=None) -> None:
        self._redraw()

    def _on_enter(self, _event=None) -> None:
        self._hovered = True
        self._redraw()

    def _on_leave(self, _event=None) -> None:
        self._hovered = False
        self._pressed = False
        self._redraw()

    def _on_press(self, event=None):
        if self._state != "disabled":
            self._pressed = True
            self.focus_set()
            self._redraw()
        return "break"

    def _on_release(self, event=None):
        should_invoke = (
            self._state != "disabled"
            and self._pressed
            and event is not None
            and 0 <= event.x < self.winfo_width()
            and 0 <= event.y < self.winfo_height()
        )
        self._pressed = False
        self._redraw()
        if should_invoke and self._command:
            self._command()
        return "break"

    def _on_key_press(self, _event=None):
        if self._state != "disabled" and self._command:
            self._command()
        return "break"

    def _on_focus_in(self, _event=None):
        self._focused = True
        self._redraw()

    def _on_focus_out(self, _event=None):
        self._focused = False
        self._redraw()

    def configure(self, cnf=None, **kwargs):
        """Support the common Tk Button configuration options used by ABYSS."""
        if isinstance(cnf, str):
            return self.cget(cnf)
        if cnf:
            kwargs = {**cnf, **kwargs}

        recalculate_size = False
        for key, value in kwargs.items():
            if key in {"text"}:
                self._text = str(value)
                recalculate_size = True
            elif key == "command":
                self._command = value
            elif key in {"bg", "background"}:
                self._background = str(value)
            elif key in {"fg", "foreground"}:
                self._foreground = str(value)
            elif key == "activebackground":
                self._active_background = str(value)
            elif key == "activeforeground":
                self._active_foreground = str(value)
            elif key in {"highlightbackground", "bordercolor"}:
                self._border_color = str(value)
            elif key == "highlightthickness":
                self._border_width = max(0, int(value))
            elif key == "padx":
                self._padx = max(0, int(value))
                recalculate_size = True
            elif key == "pady":
                self._pady = max(0, int(value))
                recalculate_size = True
            elif key == "font":
                self._font.configure(**tkfont.Font(self, font=value).actual())
                recalculate_size = True
            elif key == "radius":
                self._radius = max(0, int(value))
            elif key == "anchor":
                self._anchor = str(value)
            elif key == "state":
                self._state = str(value)
                self._pressed = False
            elif key == "width":
                self._fixed_width = int(value)
                recalculate_size = True
            elif key == "height":
                self._fixed_height = int(value)
                recalculate_size = True
            elif key == "cursor":
                super().configure(cursor=value)
            elif key in {"relief", "bd", "borderwidth", "overrelief", "highlightcolor"}:
                continue
            else:
                super().configure(**{key: value})

        if recalculate_size:
            requested_width = self._fixed_width
            requested_height = self._fixed_height
            if requested_width is None:
                requested_width = self._font.measure(self._text) + self._padx * 2 + self._border_width * 2 + 2
            if requested_height is None:
                requested_height = self._font.metrics("linespace") + self._pady * 2 + self._border_width * 2 + 2
            super().configure(width=max(2, requested_width), height=max(2, requested_height))
        self._redraw()

    config = configure

    def cget(self, key: str):
        values = {
            "text": self._text,
            "command": self._command,
            "bg": self._background,
            "background": self._background,
            "fg": self._foreground,
            "foreground": self._foreground,
            "activebackground": self._active_background,
            "activeforeground": self._active_foreground,
            "highlightbackground": self._border_color,
            "highlightthickness": self._border_width,
            "padx": self._padx,
            "pady": self._pady,
            "radius": self._radius,
            "anchor": self._anchor,
            "state": self._state,
        }
        if key in values:
            return values[key]
        return super().cget(key)
