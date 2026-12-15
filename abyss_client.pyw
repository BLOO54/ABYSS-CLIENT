from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import webbrowser
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from abyss_ui import RoundedButton, RoundedPanel
from abyss_window import apply_windows_borderless_style, move_windows_window

from abyss_updater import (
    APP_VERSION,
    UpdateError,
    download_update,
    get_latest_release,
    is_newer_version,
    normalize_repository,
    start_self_update,
)

from abyss_core import (
    APP_NAME,
    NEXUS_GAME_URL,
    SEVEN_ZIP_URL,
    UE4SS_NEXUS_URL,
    AbyssError,
    AbyssManager,
    launch_game,
    open_folder,
)


# ABYSS CLIENT uses only Python's standard library. Tkinter ships with the
# standard Windows Python installer, so no pip packages are required.

COLORS = {
    # Deep-ocean surfaces with softer contrast; the existing ABYSS mark is unchanged.
    "bg": "#06111B", "chrome": "#081A26", "sidebar": "#091C29",
    "panel": "#0D2230", "panel2": "#112C3C", "panel3": "#183B4D",
    "line": "#17394A", "line_bright": "#286174",
    "text": "#EAF8FA", "muted": "#9AB9C5", "dim": "#668695",
    "accent": "#42D8DE", "accent_hover": "#88EDF0", "accent_ink": "#062329",
    "blue": "#79B9F7", "green": "#76DDB8", "yellow": "#EBC477", "red": "#F0788F",
    "hero": "#0B2A3A", "hero_line": "#22566B", "input": "#081A26",
}


FONT = "Segoe UI"


def resource_path(relative: str) -> Path:
    """Resolve bundled assets in source runs and PyInstaller one-file builds."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative


class AbyssDialogService:
    """Silent ABYSS-branded modals; never opens native Windows message boxes."""

    def __init__(self, root, colors, font):
        self.root, self.colors, self.font = root, colors, font

    def _button(self, parent, label, callback, primary=False):
        c = self.colors
        bg = c["accent"] if primary else c["panel2"]
        fg = c["accent_ink"] if primary else c["text"]
        hover = c["accent_hover"] if primary else c["panel3"]
        return RoundedButton(
            parent, text=label, command=callback, bg=bg, fg=fg,
            activebackground=hover, activeforeground=fg,
            padx=16, pady=9, cursor="hand2", font=(self.font, 9, "bold"),
            radius=10,
        )

    def _show(self, title, message, kind="info", buttons=None, parent=None,
              extra=None, initialvalue=None, text_entry=False):
        c, owner = self.colors, parent or self.root
        result = {"value": None}
        dialog = tk.Toplevel(self.root)
        dialog.overrideredirect(True)
        dialog.transient(self.root)
        dialog.configure(bg=c["line_bright"])

        screen_width = max(1, dialog.winfo_screenwidth())
        screen_height = max(1, dialog.winfo_screenheight())
        max_width = max(280, min(760, screen_width - 32))
        width = max_width
        max_height = max(220, screen_height - 72)
        content_width = max(180, width - 160)

        shell = RoundedPanel(
            dialog, bg=c["panel"], bordercolor=c["line_bright"],
            radius=13, padx=0, pady=0,
        )
        shell.pack(fill="both", expand=True, padx=1, pady=1)
        accent = {"info": c["accent"], "success": c["green"], "warning": c["yellow"],
                  "error": c["red"], "update": c["blue"]}.get(kind, c["accent"])

        titlebar = tk.Frame(shell, bg=c["chrome"], height=42)
        titlebar.pack(side="top", fill="x")
        titlebar.pack_propagate(False)
        tk.Frame(titlebar, bg=accent, width=4).pack(side="left", fill="y")
        tk.Label(titlebar, text=f"  ABYSS  /  {str(title).upper()}",
                 bg=c["chrome"], fg=c["text"], font=(self.font, 8, "bold"),
                 anchor="w").pack(side="left", fill="both", expand=True)

        def finish(value):
            result["value"] = value
            try:
                dialog.grab_release()
                dialog.destroy()
            except tk.TclError:
                pass

        RoundedButton(
            titlebar, text="×", command=lambda: finish(None),
            bg=c["chrome"], fg=c["muted"], activebackground=c["red"],
            activeforeground=c["text"], width=42, height=40,
            radius=9, padx=6, pady=3, font=(self.font, 14),
        ).pack(side="right", fill="y", padx=2, pady=1)

        # Reserve the action row BEFORE packing the expanding body. Tk's packer
        # allocates space in packing order; putting the expanding body first can
        # consume the cavity and leave YES / NO / CANCEL below the visible window.
        field = None
        actions = tk.Frame(shell, bg=c["panel"], padx=20, pady=2, height=58)
        actions.pack(side="bottom", fill="x", pady=(2, 12))
        actions.pack_propagate(False)
        defs = buttons or [("GOT IT", "ok", True)]
        for label, value, primary in defs:
            def handler(selected=value):
                finish(field.get().strip() if selected == "__entry__" and field else selected)
            self._button(actions, label, handler, primary=primary).pack(
                side="right", padx=(8, 0), pady=6
            )

        body = tk.Frame(shell, bg=c["panel"], padx=22, pady=18)
        body.pack(side="top", fill="both", expand=True)
        icon = tk.Canvas(body, width=48, height=48, bg=c["panel"], highlightthickness=0)
        icon.pack(side="left", anchor="n", padx=(0, 16))
        glyph = {"info": "i", "success": "✓", "warning": "!", "error": "×", "update": "↑"}.get(kind, "i")
        icon.create_oval(3, 3, 45, 45, outline=accent, width=2, fill=c["panel2"])
        icon.create_text(24, 23, text=glyph, fill=accent, font=(self.font, 18, "bold"))

        scroll_host = tk.Frame(body, bg=c["panel"])
        scroll_host.pack(side="left", fill="both", expand=True)
        content_canvas = tk.Canvas(
            scroll_host, bg=c["panel"], bd=0, highlightthickness=0,
            width=content_width, height=200,
        )
        scrollbar = tk.Scrollbar(
            scroll_host, orient="vertical", command=content_canvas.yview,
            width=11, bg=c["panel2"], troughcolor=c["panel"],
            activebackground=c["accent"], relief="flat", bd=0,
            highlightthickness=0,
        )
        content_canvas.configure(yscrollcommand=scrollbar.set)
        content_canvas.pack(side="left", fill="both", expand=True)

        content = tk.Frame(content_canvas, bg=c["panel"])
        content_window = content_canvas.create_window(
            (0, 0), window=content, anchor="nw", width=content_width
        )
        title_label = tk.Label(
            content, text=str(title), bg=c["panel"], fg=c["text"],
            font=(self.font, 15, "bold"), anchor="w", justify="left",
            wraplength=max(160, content_width - 8),
        )
        title_label.pack(anchor="w", fill="x", pady=(0, 8))
        message_label = tk.Label(
            content, text=str(message), bg=c["panel"], fg=c["muted"],
            font=(self.font, 9), anchor="w", justify="left",
            wraplength=max(160, content_width - 8),
        )
        message_label.pack(anchor="w", fill="x")
        wrap_labels = [title_label, message_label]

        if extra:
            panel = tk.Frame(content, bg=c["panel2"], padx=11, pady=9)
            panel.pack(fill="x", pady=(12, 0))
            extra_label = tk.Label(
                panel, text=str(extra), bg=c["panel2"], fg=c["accent"],
                font=(self.font, 8, "bold"), justify="left",
                wraplength=max(150, content_width - 30),
            )
            extra_label.pack(anchor="w", fill="x")
            wrap_labels.append(extra_label)

        if text_entry:
            field = tk.Entry(
                content, bg=c["input"], fg=c["text"],
                insertbackground=c["accent"], relief="flat", bd=0,
                font=(self.font, 10), highlightthickness=1,
                highlightbackground=c["line"], highlightcolor=c["accent"],
            )
            field.pack(fill="x", pady=(13, 0), ipady=8)
            field.insert(0, initialvalue or "")

        def refresh_scroll_region(_event=None):
            try:
                if not dialog.winfo_exists():
                    return
                bounds = content_canvas.bbox("all")
                if not bounds:
                    return
                content_canvas.configure(scrollregion=bounds)
                content_height = bounds[3] - bounds[1]
                viewport_height = max(1, content_canvas.winfo_height())
                needs_scrollbar = content_height > viewport_height + 2
                if needs_scrollbar and not scrollbar.winfo_manager():
                    scrollbar.pack(side="right", fill="y")
                elif not needs_scrollbar and scrollbar.winfo_manager():
                    scrollbar.pack_forget()
                    content_canvas.yview_moveto(0)
            except tk.TclError:
                pass

        def resize_content(event):
            try:
                content_canvas.itemconfigure(content_window, width=max(1, event.width))
                wrap_width = max(160, event.width - 8)
                for label in wrap_labels:
                    label.configure(wraplength=wrap_width)
                dialog.after_idle(refresh_scroll_region)
            except tk.TclError:
                pass

        content_canvas.bind("<Configure>", resize_content, add="+")
        content.bind("<Configure>", refresh_scroll_region, add="+")

        def scroll_with_mouse(event):
            if getattr(event, "num", None) == 4:
                units = -1
            elif getattr(event, "num", None) == 5:
                units = 1
            else:
                delta = getattr(event, "delta", 0)
                units = -int(delta / 120) if delta else 0
                if units == 0 and delta:
                    units = -1 if delta > 0 else 1
            if units:
                content_canvas.yview_scroll(units, "units")
            return "break"

        def bind_mousewheel(widget):
            widget.bind("<MouseWheel>", scroll_with_mouse, add="+")
            widget.bind("<Button-4>", scroll_with_mouse, add="+")
            widget.bind("<Button-5>", scroll_with_mouse, add="+")
            for child in widget.winfo_children():
                bind_mousewheel(child)

        bind_mousewheel(content)
        content_canvas.bind("<MouseWheel>", scroll_with_mouse, add="+")
        content_canvas.bind("<Button-4>", scroll_with_mouse, add="+")
        content_canvas.bind("<Button-5>", scroll_with_mouse, add="+")

        # Measure wrapped content, then cap only its viewport to the available
        # screen height. The content scrolls; the action row remains visible.
        dialog.update_idletasks()
        natural_content_height = max(1, content.winfo_reqheight())
        chrome_height = 178
        max_body_height = max(72, max_height - chrome_height)
        body_height = min(max(200, natural_content_height), max_body_height)
        height = min(max_height, body_height + chrome_height)
        content_canvas.configure(height=body_height)

        try:
            owner.update_idletasks()
            ox, oy = owner.winfo_rootx(), owner.winfo_rooty()
            ow, oh = max(owner.winfo_width(), 1), max(owner.winfo_height(), 1)
        except tk.TclError:
            ox = oy = 0
            ow, oh = screen_width, screen_height

        # Center on the owner, then clamp the popup inside the visible desktop.
        x = ox + max(0, (ow - width) // 2)
        y = oy + max(0, (oh - height) // 2)
        x = max(0, min(x, max(0, screen_width - width)))
        y = max(0, min(y, max(0, screen_height - height)))
        dialog.geometry(f"{width}x{height}+{x}+{y}")
        dialog.update_idletasks()
        # Keep the rounded surface and embedded body fitted to the screen-sized
        # viewport instead of allowing long labels to resize the whole dialog.
        shell.fit_to_parent()
        dialog.update_idletasks()

        # Borderless transient windows can open behind the main window on Windows.
        dialog.deiconify()
        try:
            dialog.attributes("-topmost", True)
        except tk.TclError:
            pass
        dialog.lift(owner)
        dialog.grab_set()
        dialog.focus_force()

        def release_topmost():
            try:
                if dialog.winfo_exists():
                    dialog.attributes("-topmost", False)
                    dialog.lift(owner)
            except tk.TclError:
                pass

        dialog.after(700, release_topmost)
        if field:
            field.focus_set()
        dialog.bind("<Escape>", lambda _e: finish(None))
        dialog.bind("<Return>", lambda _e: finish(
            field.get().strip() if field else defs[0][1]
        ))
        dialog.after_idle(refresh_scroll_region)
        self.root.wait_window(dialog)
        return result["value"]

    def showinfo(self, title, message, parent=None, **_kwargs):
        return self._show(title, message, "info", parent=parent)

    def showerror(self, title, message, parent=None, **_kwargs):
        return self._show(title, message, "error", parent=parent)

    def showwarning(self, title, message, parent=None, **_kwargs):
        return self._show(title, message, "warning", parent=parent)

    def askyesno(self, title, message, parent=None, **_kwargs):
        return self._show(title, message, "warning",
                          [("YES", True, True), ("NO", False, False)], parent=parent) is True

    def askyesnocancel(self, title, message, parent=None, **_kwargs):
        return self._show(title, message, "warning",
                          [("YES", True, True), ("NO", False, False),
                           ("CANCEL", None, False)], parent=parent)

    def askstring(self, title, prompt, parent=None, initialvalue=None, **_kwargs):
        return self._show(title, prompt, "info",
                          [("SAVE", "__entry__", True), ("CANCEL", None, False)],
                          parent=parent, initialvalue=initialvalue, text_entry=True)


class AbyssClient:
    def __init__(self):
        self.root = tk.Tk()
        # Background workers must enqueue callbacks rather than calling Tk from
        # their own threads. The queue is drained by the main Tk event loop.
        self._ui_callbacks: queue.Queue = queue.Queue()
        self.root.title("ABYSS CLIENT")
        self.root.overrideredirect(False)
        self.root.geometry("1320x820")
        self.root.minsize(1180, 760)
        self.root.configure(bg=COLORS["line"])
        self.root.option_add("*Font", (FONT, 10))
        self.app_icon_image = None
        self.logo_image = None
        self.title_logo_image = None
        self.hero_image = None
        try:
            self.root.iconbitmap(default=str(resource_path("abyss_icon.ico")))
            icon_path = resource_path("abyss_runtime_icon.png")
            if not icon_path.is_file():
                icon_path = resource_path("abyss_icon.png")
            self.app_icon_image = tk.PhotoImage(file=str(icon_path))
            self.logo_image = self.app_icon_image.subsample(8, 8)
            self.title_logo_image = self.app_icon_image.subsample(12, 12)
            self.hero_image = self.app_icon_image.subsample(4, 4)
            self.root.iconphoto(True, self.title_logo_image, self.logo_image)
        except (tk.TclError, OSError):
            self.app_icon_image = None
            self.logo_image = None
            self.title_logo_image = None
            self.hero_image = None

        self.manager = AbyssManager()
        if not self.manager.game:
            try:
                self.manager.discover_game()
            except Exception:
                pass

        self.current_page = "dashboard"
        self.selected_mod_id = None
        self.activity: list[str] = []
        self.last_update_status = "Not checked"
        self.dashboard_update_status_label: tk.Label | None = None
        self.page_body: tk.Frame | None = None
        self.header_title: tk.Label | None = None
        self.header_subtitle: tk.Label | None = None
        self.game_path_var = tk.StringVar(value=str(self.manager.game.root) if self.manager.game else "Game folder not set")
        self.status_var = tk.StringVar(value="Ready")
        self.mods_tree: ttk.Treeview | None = None
        self.diag_tree: ttk.Treeview | None = None
        self.mod_search_var = tk.StringVar(value="")
        self.mod_filter_var = tk.StringVar(value="All")
        self.mod_details_text: tk.Text | None = None
        self.dialogs = AbyssDialogService(self.root, COLORS, FONT)
        self.update_button: RoundedButton | None = None
        self.install_update_button: RoundedButton | None = None
        self.available_update_release = None
        self._update_install_in_progress = False
        self._window_drag_offset = None
        self._native_move_failed = False
        self._window_maximized = False
        self._restore_geometry = "1320x820"
        self._resize_state = None
        self.maximize_button: RoundedButton | None = None

        self._configure_styles()
        self._build_shell()
        self.show_page("dashboard")
        self.root.bind("<Map>", self._on_root_map, add="+")
        self.root.bind_all("<ButtonPress-1>", self._begin_window_resize, add="+")
        self.root.bind_all("<B1-Motion>", self._perform_window_resize, add="+")
        self.root.bind_all("<ButtonRelease-1>", self._end_window_resize, add="+")
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(160, self._apply_windows_window_style)
        self.root.after(700, self._write_startup_ready_marker)
        self.root.after(50, self._process_ui_callbacks)

    def _configure_styles(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(
            "Abyss.Treeview",
            background=COLORS["panel"],
            fieldbackground=COLORS["panel"],
            foreground=COLORS["text"],
            borderwidth=0,
            relief="flat",
            rowheight=42,
            font=(FONT, 10),
            padding=(8, 6),
        )
        style.configure(
            "Abyss.Treeview.Heading",
            background=COLORS["panel2"],
            foreground=COLORS["dim"],
            relief="flat",
            borderwidth=0,
            font=(FONT, 8, "bold"),
            padding=(12, 13),
        )
        style.map(
            "Abyss.Treeview",
            background=[("selected", COLORS["panel3"])],
            foreground=[("selected", COLORS["text"])],
        )
        style.configure(
            "Abyss.TCombobox",
            fieldbackground=COLORS["input"],
            background=COLORS["panel2"],
            foreground=COLORS["text"],
            arrowcolor=COLORS["accent"],
            bordercolor=COLORS["line"],
            lightcolor=COLORS["line"],
            darkcolor=COLORS["line"],
            padding=(9, 7),
        )
        style.map(
            "Abyss.TCombobox",
            fieldbackground=[("readonly", COLORS["input"])],
            foreground=[("readonly", COLORS["text"])],
            selectbackground=[("readonly", COLORS["panel3"])],
            selectforeground=[("readonly", COLORS["text"])],
        )
        style.configure(
            "Abyss.Vertical.TScrollbar",
            background=COLORS["panel2"],
            troughcolor=COLORS["bg"],
            bordercolor=COLORS["bg"],
            arrowcolor=COLORS["muted"],
            relief="flat",
            width=11,
        )



    def _build_shell(self):
        outer = tk.Frame(
            self.root,
            bg=COLORS["bg"],
            highlightbackground=COLORS["line_bright"],
            highlightthickness=1,
        )
        outer.pack(fill="both", expand=True)
        self._build_window_bar(outer)

        shell = tk.Frame(outer, bg=COLORS["bg"])
        shell.pack(fill="both", expand=True)

        self.sidebar = tk.Frame(shell, bg=COLORS["sidebar"], width=220)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        brand = tk.Frame(self.sidebar, bg=COLORS["sidebar"])
        brand.pack(fill="x", padx=16, pady=(20, 24))
        if self.logo_image:
            tk.Label(
                brand, image=self.logo_image, bg=COLORS["sidebar"], bd=0
            ).pack(side="left")
        else:
            tk.Label(
                brand, text="ABYSS", bg=COLORS["sidebar"],
                fg=COLORS["accent"], font=(FONT, 15, "bold"),
            ).pack(side="left", padx=4)
        brand_text = tk.Frame(brand, bg=COLORS["sidebar"])
        brand_text.pack(side="left", padx=(10, 0))
        tk.Label(
            brand_text, text="ABYSS CLIENT", bg=COLORS["sidebar"],
            fg=COLORS["text"], font=(FONT, 11, "bold"),
        ).pack(anchor="w")
        tk.Label(
            brand_text, text="SUBNAUTICA 2  /  MOD CONTROL",
            bg=COLORS["sidebar"], fg=COLORS["accent"],
            font=(FONT, 6, "bold"),
        ).pack(anchor="w", pady=(3, 0))

        tk.Label(
            self.sidebar, text="WORKSPACE", bg=COLORS["sidebar"],
            fg=COLORS["dim"], font=(FONT, 8, "bold"),
        ).pack(anchor="w", padx=18, pady=(0, 8))

        self.nav_buttons = {}
        for key, glyph, label in [
            ("dashboard", "◈", "Overview"),
            ("mods", "▦", "My Mods"),
            ("dependencies", "⬡", "Dependencies"),
            ("diagnostics", "⌁", "Diagnostics & Settings"),
        ]:
            active = key == "dashboard"
            button = RoundedButton(
                self.sidebar,
                text=f"  {glyph}   {label}",
                command=lambda page=key: self.show_page(page),
                bg=COLORS["panel2"] if active else COLORS["sidebar"],
                fg=COLORS["accent"] if active else COLORS["muted"],
                activebackground=COLORS["panel3"],
                activeforeground=COLORS["text"],
                padx=12,
                pady=11,
                font=(FONT, 9, "bold"),
                anchor="w",
                radius=10,
                highlightthickness=1,
                highlightbackground=COLORS["line"] if active else COLORS["sidebar"],
            )
            button.pack(fill="x", padx=10, pady=3)
            self.nav_buttons[key] = button

        tk.Frame(self.sidebar, bg=COLORS["sidebar"]).pack(fill="both", expand=True)

        game_card = RoundedPanel(
            self.sidebar,
            bg=COLORS["panel"],
            bordercolor=COLORS["line"],
            radius=11,
            padx=0,
            pady=0,
        )
        game_card.pack(fill="x", padx=10, pady=(6, 10))
        tk.Label(
            game_card, text="GAME CONNECTION", bg=COLORS["panel"],
            fg=COLORS["dim"], font=(FONT, 7, "bold"),
        ).pack(anchor="w", padx=12, pady=(11, 5))
        game_row = tk.Frame(game_card, bg=COLORS["panel"])
        game_row.pack(fill="x", padx=12, pady=(0, 7))
        self.game_dot = tk.Label(
            game_row, text="●", bg=COLORS["panel"],
            fg=COLORS["green"] if self.manager.game else COLORS["yellow"],
            font=(FONT, 9),
        )
        self.game_dot.pack(side="left")
        self.game_status_label = tk.Label(
            game_row,
            text="Detected" if self.manager.game else "Not configured",
            bg=COLORS["panel"], fg=COLORS["text"], font=(FONT, 8, "bold"),
        )
        self.game_status_label.pack(side="left", padx=6)
        RoundedButton(
            game_card,
            text="GAME SETTINGS  →",
            command=lambda: self.show_page("diagnostics"),
            bg=COLORS["panel"],
            fg=COLORS["accent"],
            activebackground=COLORS["panel2"],
            activeforeground=COLORS["accent_hover"],
            anchor="w",
            cursor="hand2",
            font=(FONT, 7, "bold"),
            padx=0,
            pady=4,
            radius=7,
        ).pack(fill="x", padx=12, pady=(0, 10))
        tk.Label(
            self.sidebar,
            text=f"ABYSS CLIENT  •  v{APP_VERSION}",
            bg=COLORS["sidebar"],
            fg=COLORS["dim"],
            font=(FONT, 7, "bold"),
        ).pack(anchor="w", padx=15, pady=(0, 13))

        main = tk.Frame(shell, bg=COLORS["bg"])
        main.pack(side="left", fill="both", expand=True)

        topbar = tk.Frame(main, bg=COLORS["bg"], height=78)
        topbar.pack(fill="x", padx=28, pady=(14, 0))
        topbar.pack_propagate(False)
        title_area = tk.Frame(topbar, bg=COLORS["bg"])
        title_area.pack(side="left", fill="y")
        self.header_title = tk.Label(
            title_area,
            text="Overview",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=(FONT, 21, "bold"),
        )
        self.header_title.pack(anchor="w", pady=(4, 1))
        self.header_subtitle = tk.Label(
            title_area,
            text="Your game, your loadout, all in one place.",
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=(FONT, 9),
        )
        self.header_subtitle.pack(anchor="w")

        self.update_button = self._button(
            topbar,
            "↻  CHECK FOR UPDATES",
            self.check_for_updates,
            secondary=True,
            padx=13,
            pady=10,
        )
        self.update_button.pack(side="right", pady=14)

        self.install_update_button = self._button(
            topbar,
            "↓  INSTALL UPDATE",
            self.install_available_update,
            primary=True,
            padx=13,
            pady=10,
        )
        # Kept hidden until GitHub confirms that a newer stable release exists.

        self.page_host = tk.Frame(main, bg=COLORS["bg"])
        self.page_host.pack(fill="both", expand=True, padx=28, pady=(4, 12))

        statusbar = tk.Frame(main, bg=COLORS["chrome"], height=34)
        statusbar.pack(fill="x", side="bottom")
        statusbar.pack_propagate(False)
        tk.Label(
            statusbar,
            textvariable=self.status_var,
            bg=COLORS["chrome"],
            fg=COLORS["muted"],
            font=(FONT, 8),
        ).pack(side="left", padx=15)
        tk.Label(
            statusbar,
            text="LOCAL MOD CONTROL  /  SUBNAUTICA 2",
            bg=COLORS["chrome"],
            fg=COLORS["dim"],
            font=(FONT, 8, "bold"),
        ).pack(side="right", padx=15)

    def _build_window_bar(self, parent):
        bar = tk.Frame(parent, bg=COLORS["chrome"], height=46)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        left = tk.Frame(bar, bg=COLORS["chrome"])
        left.pack(side="left", fill="y", padx=(14, 0))
        if self.title_logo_image:
            tk.Label(left, image=self.title_logo_image, bg=COLORS["chrome"], bd=0).pack(side="left", pady=5)
        tk.Label(left, text="ABYSS CLIENT", bg=COLORS["chrome"], fg=COLORS["text"],
                 font=(FONT, 9, "bold")).pack(side="left", padx=(9, 0))
        tk.Label(left, text=f"v{APP_VERSION}", bg=COLORS["chrome"], fg=COLORS["dim"],
                 font=(FONT, 8)).pack(side="left", padx=(8, 0))

        controls = tk.Frame(bar, bg=COLORS["chrome"])
        controls.pack(side="right", fill="y")
        self._window_control(controls, "—", self._minimize_window, "#1B3548")
        self.maximize_button = self._window_control(controls, "□", self._toggle_maximize, "#1B3548")
        self._window_control(controls, "×", self.on_close, "#963449", close=True)
        session = tk.Frame(bar, bg=COLORS["panel2"], padx=9, pady=4)
        session.pack(side="right", padx=(0, 17), pady=10)
        tk.Label(session, text="●", bg=COLORS["panel2"], fg=COLORS["green"],
                 font=(FONT, 7)).pack(side="left")
        tk.Label(session, text="LOCAL SESSION", bg=COLORS["panel2"], fg=COLORS["muted"],
                 font=(FONT, 7, "bold")).pack(side="left", padx=(5, 0))

        drag_targets = (bar, left, session, *left.winfo_children(), *session.winfo_children())
        for widget in drag_targets:
            widget.bind("<ButtonPress-1>", self._begin_window_drag, add="+")
            widget.bind("<B1-Motion>", self._move_window, add="+")
            widget.bind("<Double-Button-1>", lambda _e: self._toggle_maximize(), add="+")

    def _window_control(self, parent, label, command, hover, close=False):
        button = RoundedButton(
            parent, text=label, command=command,
            bg=COLORS["chrome"], fg=COLORS["red"] if close else COLORS["muted"],
            activebackground=hover, activeforeground=COLORS["text"],
            radius=9, padx=8, pady=4, width=46, height=44,
            font=(FONT, 13 if label != "×" else 16),
        )
        button.pack(side="left", fill="y", padx=2, pady=1)
        return button

    def _begin_window_drag(self, event):
        if self._window_maximized:
            self._window_drag_offset = None
            return

        # Leave the thin outer edge to the existing resize handler.
        if os.name == "nt":
            border = 7
            x = event.x_root - self.root.winfo_rootx()
            y = event.y_root - self.root.winfo_rooty()
            width, height = self.root.winfo_width(), self.root.winfo_height()
            if (
                x <= border or x >= width - border
                or y <= border or y >= height - border
            ):
                self._window_drag_offset = None
                return

        self._native_move_failed = False
        self._window_drag_offset = (
            event.x_root - self.root.winfo_x(),
            event.y_root - self.root.winfo_y(),
        )

    def _move_window(self, event):
        if not self._window_drag_offset or self._window_maximized or self._resize_state:
            return
        x = event.x_root - self._window_drag_offset[0]
        y = event.y_root - self._window_drag_offset[1]
        if os.name == "nt" and not self._native_move_failed:
            try:
                # Move through SetWindowPos on each motion event. Unlike the
                # non-client SendMessage drag loop, this does not re-enter Tk's
                # event handler or hand the click to Windows as a system command.
                move_windows_window(self.root, x, y)
                return
            except Exception as exc:
                self._native_move_failed = True
                self._log(f"Windows window positioning failed; using Tk fallback: {exc}")
        self.root.geometry(f"+{x}+{y}")

    def _minimize_window(self):
        try:
            self.root.iconify()
        except tk.TclError:
            self.root.withdraw()

    def _toggle_maximize(self):
        if not self._window_maximized:
            self._restore_geometry = self.root.geometry()
            left = top = 0
            width, height = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            if os.name == "nt":
                try:
                    import ctypes
                    class RECT(ctypes.Structure):
                        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]
                    rect = RECT()
                    if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
                        left, top = rect.left, rect.top
                        width, height = rect.right - rect.left, rect.bottom - rect.top
                except Exception:
                    pass
            self.root.geometry(f"{width}x{height}+{left}+{top}")
            self._window_maximized = True
            if self.maximize_button:
                self.maximize_button.configure(text="❐")
        else:
            self.root.geometry(self._restore_geometry)
            self._window_maximized = False
            if self.maximize_button:
                self.maximize_button.configure(text="□")

    def _begin_window_resize(self, event):
        if self._window_maximized:
            return
        border = 7
        x = event.x_root - self.root.winfo_rootx()
        y = event.y_root - self.root.winfo_rooty()
        width, height = self.root.winfo_width(), self.root.winfo_height()
        edges = ""
        if x <= border:
            edges += "w"
        elif x >= width - border:
            edges += "e"
        if y <= border:
            edges += "n"
        elif y >= height - border:
            edges += "s"
        if edges:
            self._resize_state = (edges, event.x_root, event.y_root,
                                  self.root.winfo_x(), self.root.winfo_y(), width, height)

    def _perform_window_resize(self, event):
        if not self._resize_state:
            return
        edges, sx, sy, sl, st, sw, sh = self._resize_state
        dx, dy = event.x_root - sx, event.y_root - sy
        left, top, width, height = sl, st, sw, sh
        if "e" in edges:
            width = max(1180, sw + dx)
        if "s" in edges:
            height = max(760, sh + dy)
        if "w" in edges:
            width = max(1180, sw - dx)
            left = sl + sw - width
        if "n" in edges:
            height = max(760, sh - dy)
            top = st + sh - height
        self.root.geometry(f"{width}x{height}+{left}+{top}")

    def _end_window_resize(self, _event=None):
        self._resize_state = None

    def _apply_windows_window_style(self):
        if os.name != "nt":
            return
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BLOO54.ABYSSCLIENT")
            # Remove the frame from the real top-level HWND; Tk's winfo_id() is
            # its client child on Windows, so abyss_window resolves GA_ROOT.
            apply_windows_borderless_style(self.root)
        except Exception as exc:
            self._log(f"Windows custom title bar could not be applied: {exc}")

    def _on_root_map(self, _event=None):
        self.root.after(120, self._apply_windows_window_style)

    def _button(
        self, parent, text, command, primary=False, secondary=False,
        padx=13, pady=9, font=(FONT, 9, "bold"), width=None, height=None,
    ):
        if primary:
            bg, fg, active = COLORS["accent"], COLORS["accent_ink"], COLORS["accent_hover"]
            border = COLORS["accent"]
        elif secondary:
            bg, fg, active = COLORS["panel2"], COLORS["text"], COLORS["panel3"]
            border = COLORS["line"]
        else:
            bg, fg, active = COLORS["panel"], COLORS["muted"], COLORS["panel2"]
            border = COLORS["line"]
        return RoundedButton(
            parent, text=text, command=command, bg=bg, fg=fg,
            activebackground=active, activeforeground=fg,
            padx=padx, pady=pady, cursor="hand2", font=font,
            width=width, height=height,
            highlightthickness=1, highlightbackground=border, radius=11,
        )


    def _label(self, parent, text, size=10, color=None, bold=False, **kwargs):
        return tk.Label(parent, text=text, bg=kwargs.pop("bg", COLORS["panel"]), fg=color or COLORS["text"], font=(FONT, size, "bold" if bold else "normal"), **kwargs)

    def _card(self, parent, padx=18, pady=16):
        return RoundedPanel(
            parent, bg=COLORS["panel"], bordercolor=COLORS["line"],
            radius=14, padx=padx, pady=pady,
        )

    def _clear_page(self):
        for child in self.page_host.winfo_children():
            child.destroy()

    def _set_status(self, message: str):
        self.status_var.set(message)
        self.root.update_idletasks()

    def _log(self, message: str):
        stamp = datetime.now().strftime("%H:%M:%S")
        self.activity.append(f"[{stamp}] {message}")
        self.activity = self.activity[-100:]
        self._set_status(message)

    def _update_game_indicator(self):
        exists = self.manager.game is not None
        self.game_dot.configure(fg=COLORS["green"] if exists else COLORS["yellow"])
        self.game_status_label.configure(text="Detected" if exists else "Not configured")
        self.game_path_var.set(str(self.manager.game.root) if exists else "Game folder not set")

    def show_page(self, page: str):
        self.current_page = page
        self.selected_mod_id = None
        for key, button in self.nav_buttons.items():
            if key == page:
                button.configure(bg=COLORS["panel2"], fg=COLORS["accent"],
                                 highlightthickness=1, highlightbackground=COLORS["panel2"])
            else:
                button.configure(bg=COLORS["sidebar"], fg=COLORS["muted"],
                                 highlightthickness=1, highlightbackground=COLORS["sidebar"])
        titles = {
            "dashboard": ("Overview", "Your Subnautica 2 mod setup, at a glance."),
            "mods": ("My Mods", "Install, enable, disable, and safely remove your mods."),
            "dependencies": ("Dependencies", "Set up the game-side components mods rely on."),
            "diagnostics": ("Diagnostics & Settings", "Check your game folder and troubleshoot the setup."),
        }
        if self.header_title and self.header_subtitle:
            self.header_title.configure(text=titles[page][0])
            self.header_subtitle.configure(text=titles[page][1])
        self._clear_page()
        if page == "dashboard":
            self._render_dashboard()
        elif page == "mods":
            self._render_mods()
        elif page == "dependencies":
            self._render_dependencies()
        else:
            self._render_diagnostics()


    def _refresh_dashboard_update_status(self):
        label = self.dashboard_update_status_label
        if label is None:
            return
        status = self.last_update_status
        color = (
            COLORS["green"] if status == "Up to date"
            else COLORS["yellow"] if status in (
                "Update available", "Checking...", "Check failed", "Download failed"
            )
            else COLORS["muted"]
        )
        try:
            label.configure(text=status, fg=color)
        except tk.TclError:
            self.dashboard_update_status_label = None

    def _render_dashboard(self):
        body = self.page_host
        body.grid_columnconfigure(0, weight=3)
        body.grid_columnconfigure(1, weight=2)
        body.grid_rowconfigure(1, weight=1)

        managed_mods = list(self.manager.mods)
        external_mods = list(self.manager.external_mods())
        enabled_count = sum(1 for mod in managed_mods if mod.get("enabled"))
        has_game_folder = self.manager.game is not None

        hero = RoundedPanel(
            body,
            bg=COLORS["hero"],
            bordercolor=COLORS["hero_line"],
            radius=16,
            height=280,
        )
        hero.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 14))
        hero.grid_propagate(False)

        hero_left = tk.Frame(hero, bg=COLORS["hero"])
        hero_left.pack(
            side="left", fill="both", expand=True,
            padx=25, pady=14,
        )
        self._label(
            hero_left,
            "ABYSS CLIENT  /  SUBNAUTICA 2",
            8,
            COLORS["accent"],
            True,
            bg=COLORS["hero"],
        ).pack(anchor="w")
        self._label(
            hero_left,
            "SUBNAUTICA 2",
            27,
            COLORS["text"],
            True,
            bg=COLORS["hero"],
        ).pack(anchor="w", pady=(8, 3))
        self._label(
            hero_left,
            "Your mods. Your loadout. Ready when you are.",
            11,
            COLORS["muted"],
            bg=COLORS["hero"],
        ).pack(anchor="w")
        self._label(
            hero_left,
            "Manage your installed mods and launch the game from one place.",
            9,
            COLORS["dim"],
            bg=COLORS["hero"],
            wraplength=500,
            justify="left",
        ).pack(anchor="w", pady=(8, 0))

        launch_actions = tk.Frame(hero_left, bg=COLORS["hero"])
        launch_actions.pack(anchor="w", pady=(12, 0))
        self._button(
            launch_actions,
            "▶  LAUNCH GAME",
            self.launch,
            primary=True,
            padx=15,
            pady=16,
            font=(FONT, 12, "bold"),
            height=88,
        ).pack(side="left")
        folder_action_label = "OPEN GAME FOLDER" if has_game_folder else "SET GAME FOLDER"
        folder_action = self.open_game_folder if has_game_folder else self.choose_game_folder
        self._button(
            launch_actions,
            folder_action_label,
            folder_action,
            secondary=True,
            padx=12,
            pady=16,
            font=(FONT, 12, "bold"),
            height=88,
        ).pack(side="left", padx=(8, 0))

        if self.hero_image:
            art = tk.Label(hero, image=self.hero_image, bg=COLORS["hero"], bd=0)
            art.pack(side="right", padx=(0, 20), pady=18)
        else:
            sonar = tk.Canvas(
                hero, width=132, height=132, bg=COLORS["hero"],
                highlightthickness=0,
            )
            sonar.pack(side="right", padx=22, pady=32)
            for inset, color in [
                (4, COLORS["hero_line"]),
                (25, COLORS["panel3"]),
                (46, COLORS["line"]),
            ]:
                sonar.create_oval(
                    inset, inset, 132 - inset, 132 - inset,
                    outline=color, width=1,
                )
            sonar.create_line(66, 7, 66, 125, fill=COLORS["hero_line"])
            sonar.create_line(7, 66, 125, 66, fill=COLORS["hero_line"])
            sonar.create_oval(88, 40, 97, 49, fill=COLORS["accent"], outline="")
            sonar.create_oval(43, 88, 50, 95, fill=COLORS["blue"], outline="")
            sonar.create_oval(61, 61, 71, 71, fill=COLORS["text"], outline="")

        session = tk.Frame(
            hero,
            bg=COLORS["chrome"],
            width=300,
            highlightbackground=COLORS["line"],
            highlightthickness=1,
        )
        session.pack(side="right", fill="y", padx=14, pady=13)
        session.pack_propagate(False)
        self._label(
            session, "CLIENT STATUS", 8, COLORS["dim"], True,
            bg=COLORS["chrome"],
        ).pack(anchor="w", padx=15, pady=(13, 7))

        def add_status(label, value, value_color):
            row = tk.Frame(session, bg=COLORS["chrome"])
            row.pack(fill="x", padx=15, pady=5)
            tk.Label(
                row, text=label, bg=COLORS["chrome"],
                fg=COLORS["muted"], font=(FONT, 8),
            ).pack(side="left")
            value_label = tk.Label(
                row, text=value, bg=COLORS["chrome"],
                fg=value_color, font=(FONT, 8, "bold"),
            )
            value_label.pack(side="right")
            return value_label

        add_status(
            "Game directory",
            "Detected" if has_game_folder else "Not configured",
            COLORS["green"] if has_game_folder else COLORS["yellow"],
        )
        add_status(
            "Managed mods",
            str(len(managed_mods)),
            COLORS["accent"],
        )
        add_status(
            "Enabled",
            str(enabled_count),
            COLORS["green"],
        )
        add_status(
            "External mods",
            str(len(external_mods)),
            COLORS["muted"],
        )
        update_color = (
            COLORS["green"] if self.last_update_status == "Up to date"
            else COLORS["yellow"] if self.last_update_status in (
                "Update available", "Checking...", "Check failed", "Download failed"
            )
            else COLORS["muted"]
        )
        self.dashboard_update_status_label = add_status(
            "Client updates", self.last_update_status, update_color
        )

        mods_card = self._card(body, padx=16, pady=14)
        mods_card.grid(row=1, column=0, sticky="nsew", padx=(0, 7))
        mods_header = tk.Frame(mods_card, bg=COLORS["panel"])
        mods_header.pack(fill="x", pady=(0, 8))
        self._label(
            mods_header, "YOUR MODS", 9, COLORS["text"], True,
        ).pack(side="left")
        self._button(
            mods_header, "VIEW ALL  →",
            lambda: self.show_page("mods"),
            padx=8, pady=4,
        ).pack(side="right")

        if managed_mods:
            for mod in reversed(managed_mods[-4:]):
                row = tk.Frame(
                    mods_card,
                    bg=COLORS["input"],
                    highlightbackground=COLORS["line"],
                    highlightthickness=1,
                )
                row.pack(fill="x", pady=3)
                name_area = tk.Frame(row, bg=COLORS["input"])
                name_area.pack(side="left", fill="x", expand=True, padx=10, pady=7)
                name = str(mod.get("name", "Unnamed mod"))
                mod_type = str(mod.get("type", "Unknown")).upper()
                files = len(mod.get("files", []))
                self._label(
                    name_area, name, 9, COLORS["text"], True,
                    bg=COLORS["input"],
                ).pack(anchor="w")
                self._label(
                    name_area, f"{mod_type}  •  {files} FILES",
                    7, COLORS["dim"], bg=COLORS["input"],
                ).pack(anchor="w", pady=(2, 0))
                is_enabled = bool(mod.get("enabled"))
                tk.Label(
                    row,
                    text="ENABLED" if is_enabled else "DISABLED",
                    bg=COLORS["panel3"] if is_enabled else COLORS["panel2"],
                    fg=COLORS["green"] if is_enabled else COLORS["yellow"],
                    font=(FONT, 7, "bold"),
                    padx=9,
                    pady=5,
                ).pack(side="right", padx=10)
        else:
            self._label(
                mods_card,
                "No managed mods installed yet. Import your first mod from My Mods.",
                9,
                COLORS["muted"],
                bg=COLORS["panel"],
                wraplength=500,
                justify="left",
            ).pack(anchor="w", pady=(10, 6))

        activity_card = self._card(body, padx=16, pady=14)
        activity_card.grid(row=1, column=1, sticky="nsew", padx=(7, 0))
        self._label(
            activity_card, "CLIENT ACTIVITY", 9, COLORS["text"], True,
        ).pack(anchor="w")
        self._label(
            activity_card, "LOCAL SESSION LOG", 7, COLORS["dim"], True,
        ).pack(anchor="w", pady=(3, 8))
        separator = tk.Frame(activity_card, bg=COLORS["line"], height=1)
        separator.pack(fill="x", pady=(0, 6))
        recent_activity = self.activity[-4:]
        if recent_activity:
            for entry in reversed(recent_activity):
                self._label(
                    activity_card,
                    "•  " + entry,
                    8,
                    COLORS["muted"],
                    bg=COLORS["panel"],
                    anchor="w",
                    justify="left",
                    wraplength=350,
                ).pack(fill="x", anchor="w", pady=5)
        else:
            self._label(
                activity_card, "No client activity yet.",
                9, COLORS["muted"],
            ).pack(anchor="w", pady=(10, 0))


    def _render_mods(self):
        body = self.page_host
        body.grid_columnconfigure(0, weight=3)
        body.grid_columnconfigure(1, weight=2)
        body.grid_rowconfigure(2, weight=1)

        intro = tk.Frame(body, bg=COLORS["bg"])
        intro.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        intro_text = tk.Frame(intro, bg=COLORS["bg"])
        intro_text.pack(side="left", fill="y")
        self._label(
            intro_text, "INSTALLED MODS", 10, COLORS["text"], True,
            bg=COLORS["bg"],
        ).pack(anchor="w")
        self._label(
            intro_text, "Manage your installed content and loadout.",
            8, COLORS["muted"], bg=COLORS["bg"],
        ).pack(anchor="w", pady=(2, 0))
        intro_actions = tk.Frame(intro, bg=COLORS["bg"])
        intro_actions.pack(side="right")
        self._button(
            intro_actions, "REFRESH", self.refresh_mods,
            secondary=True, padx=11, pady=8,
        ).pack(side="right")
        self._button(
            intro_actions, "+  IMPORT MOD", self.install_mod_dialog,
            primary=True, padx=13, pady=8,
        ).pack(side="right", padx=(0, 7))

        filters = tk.Frame(body, bg=COLORS["bg"])
        filters.grid(
            row=1, column=0, columnspan=2,
            sticky="ew", pady=(0, 10),
        )
        search = tk.Entry(
            filters,
            textvariable=self.mod_search_var,
            bg=COLORS["input"],
            fg=COLORS["text"],
            insertbackground=COLORS["accent"],
            relief="flat",
            bd=0,
            font=(FONT, 9),
            highlightthickness=1,
            highlightbackground=COLORS["line"],
            highlightcolor=COLORS["accent"],
        )
        search.pack(side="left", fill="x", expand=True, ipady=8)
        search.bind("<KeyRelease>", lambda _event: self._populate_mods())
        self._label(
            filters, "FILTER", 7, COLORS["muted"], True,
            bg=COLORS["bg"],
        ).pack(side="left", padx=(12, 7))
        filter_box = ttk.Combobox(
            filters,
            textvariable=self.mod_filter_var,
            state="readonly",
            values=("All", "Enabled", "Disabled", "External", "Conflicts", "PAK", "UE4SS"),
            width=14,
            style="Abyss.TCombobox",
        )
        filter_box.pack(side="left")
        filter_box.bind(
            "<<ComboboxSelected>>",
            lambda _event: self._populate_mods(),
        )

        table_card = self._card(body, padx=10, pady=10)
        table_card.grid(row=2, column=0, sticky="nsew", padx=(0, 7))
        table_card.grid_rowconfigure(1, weight=1)
        table_card.grid_columnconfigure(0, weight=1)
        library_header = tk.Frame(table_card, bg=COLORS["panel"])
        library_header.grid(row=0, column=0, sticky="ew", padx=4, pady=(0, 8))
        self._label(
            library_header, "YOUR LIBRARY", 8, COLORS["accent"], True,
        ).pack(side="left")
        self.mods_count_label = self._label(
            library_header, "0 MODS", 7, COLORS["dim"], True,
        )
        self.mods_count_label.pack(side="right")

        table_area = tk.Frame(table_card, bg=COLORS["panel"])
        table_area.grid(row=1, column=0, sticky="nsew")
        table_area.grid_rowconfigure(0, weight=1)
        table_area.grid_columnconfigure(0, weight=1)

        # Keep the existing Treeview as the stable data/selection model used by
        # the manager actions. The visible library is rendered as selectable
        # rounded cards rather than the default desktop table.
        cols = ("name", "type", "status", "source", "files")
        tree = ttk.Treeview(
            body,
            columns=cols,
            show="headings",
            style="Abyss.Treeview",
            selectmode="browse",
        )
        tree.place(x=-2000, y=-2000, width=1, height=1)
        self.mods_tree = tree
        tree.tag_configure("enabled", foreground=COLORS["green"])
        tree.tag_configure("external", foreground=COLORS["muted"])
        tree.tag_configure("disabled", foreground=COLORS["yellow"])
        tree.tag_configure("conflict", foreground=COLORS["red"])

        list_canvas = tk.Canvas(
            table_area,
            bg=COLORS["panel"],
            highlightthickness=0,
            bd=0,
        )
        list_canvas.grid(row=0, column=0, sticky="nsew")
        list_scroll = ttk.Scrollbar(
            table_area,
            orient="vertical",
            command=list_canvas.yview,
            style="Abyss.Vertical.TScrollbar",
        )
        list_scroll.grid(row=0, column=1, sticky="ns")
        list_canvas.configure(yscrollcommand=list_scroll.set)
        list_frame = tk.Frame(list_canvas, bg=COLORS["panel"])
        list_window = list_canvas.create_window(
            (0, 0), window=list_frame, anchor="nw",
        )
        list_frame.bind(
            "<Configure>",
            lambda _event: list_canvas.configure(
                scrollregion=list_canvas.bbox("all")
            ),
        )
        list_canvas.bind(
            "<Configure>",
            lambda event: list_canvas.itemconfigure(
                list_window, width=event.width
            ),
        )
        self.mods_list_canvas = list_canvas
        self.mods_list_frame = list_frame

        detail_card = self._card(body, padx=13, pady=12)
        detail_card.grid(row=2, column=1, sticky="nsew", padx=(7, 0))
        detail_card.grid_columnconfigure(0, weight=1)
        detail_card.grid_rowconfigure(1, weight=1)
        detail_heading = tk.Frame(detail_card, bg=COLORS["panel"])
        detail_heading.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 9))
        self._label(
            detail_heading, "MOD DETAILS", 8, COLORS["accent"], True,
            bg=COLORS["panel"],
        ).pack(anchor="w")
        self.mod_title_label = self._label(
            detail_heading, "SELECT A MOD", 13, COLORS["text"], True,
            bg=COLORS["panel"],
        )
        self.mod_title_label.pack(anchor="w", pady=(7, 1))
        self.mod_subtitle_label = self._label(
            detail_heading, "Version, author, files and compatibility",
            8, COLORS["muted"], bg=COLORS["panel"],
        )
        self.mod_subtitle_label.pack(anchor="w")
        details = tk.Text(
            detail_card,
            height=9,
            padx=10,
            pady=9,
            bg=COLORS["input"],
            fg=COLORS["muted"],
            insertbackground=COLORS["accent"],
            relief="flat",
            bd=0,
            font=(FONT, 8),
            wrap="word",
            highlightthickness=1,
            highlightbackground=COLORS["line"],
            highlightcolor=COLORS["accent"],
        )
        details.grid(row=1, column=0, sticky="nsew")
        details_scroll = ttk.Scrollbar(
            detail_card,
            orient="vertical",
            command=details.yview,
            style="Abyss.Vertical.TScrollbar",
        )
        details_scroll.grid(row=1, column=1, sticky="ns", padx=(5, 0))
        details.configure(yscrollcommand=details_scroll.set)
        details.insert(
            "1.0",
            "Select a mod to view its version, author, files, compatibility notes, and conflict checks.",
        )
        details.configure(state="disabled")
        self.mod_details_text = details

        actions = tk.Frame(detail_card, bg=COLORS["panel"])
        actions.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        actions.grid_columnconfigure(0, weight=1)
        actions.grid_columnconfigure(1, weight=1)
        self._button(
            actions, "ENABLE", self.enable_selected,
            secondary=True, padx=7, pady=7,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 4), pady=3)
        self._button(
            actions, "DISABLE", self.disable_selected,
            secondary=True, padx=7, pady=7,
        ).grid(row=0, column=1, sticky="ew", padx=(4, 0), pady=3)
        self._button(
            actions, "UNINSTALL", self.remove_selected,
            secondary=True, padx=7, pady=7,
        ).grid(row=1, column=0, sticky="ew", padx=(0, 4), pady=3)
        self._button(
            actions, "CHECK MOD UPDATES", self.check_mod_updates,
            secondary=True, padx=7, pady=7,
        ).grid(row=1, column=1, sticky="ew", padx=(4, 0), pady=3)
        self._label(
            detail_card,
            "ABYSS only changes files it installed and recorded.",
            7,
            COLORS["dim"],
        ).grid(row=3, column=0, sticky="w", pady=(8, 0))
        self._populate_mods()

    def _render_mod_cards(self):
        """Render the visible mod library as selectable, state-aware cards."""
        if not self.mods_tree or not getattr(self, "mods_list_frame", None):
            return

        frame = self.mods_list_frame
        for child in frame.winfo_children():
            child.destroy()

        items = self.mods_tree.get_children()
        managed_total = len(self.manager.mods)
        external_total = len(self.manager.external_mods())
        if hasattr(self, "mods_count_label"):
            self.mods_count_label.configure(
                text=f"{len(items)} SHOWN  /  {managed_total + external_total} TOTAL"
            )

        if not items:
            empty = tk.Frame(
                frame,
                bg=COLORS["panel2"],
                highlightthickness=1,
                highlightbackground=COLORS["line"],
                padx=16,
                pady=18,
            )
            empty.pack(fill="x", padx=2, pady=4)
            no_mods_installed = (managed_total + external_total) == 0
            title = "YOUR LIBRARY IS EMPTY" if no_mods_installed else "NO MATCHING MODS"
            message = (
                "Import a mod archive or extracted folder to start building your loadout."
                if no_mods_installed
                else "Try another search or switch the filter back to All."
            )
            self._label(
                empty, title, 9, COLORS["text"], True,
                bg=COLORS["panel2"],
            ).pack(anchor="w")
            self._label(
                empty, message, 8, COLORS["muted"],
                bg=COLORS["panel2"], wraplength=360, justify="left",
            ).pack(anchor="w", pady=(5, 0))
            return

        selected_items = set(self.mods_tree.selection())
        for item_id in items:
            name, mod_type, status, source, file_count = self.mods_tree.item(
                item_id, "values"
            )
            tags = set(self.mods_tree.item(item_id, "tags"))
            is_selected = item_id in selected_items
            is_conflict = "conflict" in tags
            is_external = "external" in tags
            status_color = (
                COLORS["red"] if is_conflict
                else COLORS["muted"] if is_external
                else COLORS["green"] if status == "Enabled"
                else COLORS["yellow"]
            )
            status_text = (
                "CONFLICT" if is_conflict
                else "EXTERNAL" if is_external
                else str(status).upper()
            )
            background = COLORS["panel2"] if is_selected else COLORS["input"]
            border = COLORS["accent"] if is_selected else COLORS["line"]

            card = tk.Frame(
                frame,
                bg=background,
                highlightthickness=1,
                highlightbackground=border,
                padx=11,
                pady=9,
                cursor="hand2",
            )
            card.pack(fill="x", padx=2, pady=4)

            top = tk.Frame(card, bg=background)
            top.pack(fill="x")
            marker = tk.Label(
                top,
                text="●",
                bg=background,
                fg=status_color,
                font=(FONT, 9, "bold"),
            )
            marker.pack(side="left", padx=(0, 9))
            name_label = tk.Label(
                top,
                text=str(name),
                bg=background,
                fg=COLORS["text"],
                font=(FONT, 10, "bold"),
                anchor="w",
                justify="left",
            )
            name_label.pack(side="left", fill="x", expand=True)
            badge = tk.Label(
                top,
                text=status_text,
                bg=COLORS["panel3"] if is_selected else COLORS["panel"],
                fg=status_color,
                font=(FONT, 7, "bold"),
                padx=8,
                pady=4,
            )
            badge.pack(side="right", padx=(8, 0))

            metadata = tk.Label(
                card,
                text=f"{str(mod_type).upper()}  •  {str(source).upper()}  •  {file_count} FILES",
                bg=background,
                fg=COLORS["muted"],
                font=(FONT, 7, "bold"),
                anchor="w",
            )
            metadata.pack(anchor="w", padx=(18, 0), pady=(5, 0))

            def choose(_event=None, selected_id=item_id):
                self._select_mod_card(selected_id)
                return "break"

            for widget in (card, top, marker, name_label, badge, metadata):
                widget.bind("<Button-1>", choose, add="+")
            card.configure(takefocus=1)
            card.bind("<Return>", choose, add="+")
            card.bind("<space>", choose, add="+")

    def _select_mod_card(self, mod_id: str):
        if not self.mods_tree or not self.mods_tree.exists(mod_id):
            return
        self.mods_tree.selection_set(mod_id)
        self.selected_mod_id = mod_id
        self._update_mod_details()
        self._render_mod_cards()

    def _populate_mods(self):
        if not self.mods_tree:
            return
        tree = self.mods_tree
        previous_selection = self.selected_mod_id
        for item in tree.get_children():
            tree.delete(item)

        query = self.mod_search_var.get().strip().lower()
        mode = self.mod_filter_var.get()
        entries = [(mod, False) for mod in self.manager.mods]
        entries.extend((mod, True) for mod in self.manager.external_mods())
        visible_ids: set[str] = set()

        for mod, external in entries:
            mod_id = str(mod.get("id", ""))
            metadata = mod.get("metadata") or {}
            mod_type = str(mod.get("type", "Unknown"))
            enabled = bool(mod.get("enabled"))
            if mode == "Enabled" and (external or not enabled):
                continue
            if mode == "Disabled" and (external or enabled):
                continue
            if mode == "External" and not external:
                continue
            if mode == "Conflicts" and (external or not self.manager.mod_conflicts(mod_id)):
                continue
            if mode == "PAK" and "PAK" not in mod_type.upper():
                continue
            if mode == "UE4SS" and "UE4SS" not in mod_type.upper():
                continue

            search_text = " ".join([
                str(mod.get("name", "")), mod_type, str(mod.get("source", "")),
                str(metadata.get("author", "")), str(metadata.get("description", "")),
                str(metadata.get("version", "")),
            ]).lower()
            if query and query not in search_text:
                continue

            warnings = [] if external else self.manager.mod_conflicts(mod_id)
            status = "Detected" if external else ("Enabled" if enabled else "Disabled")
            tag = "external" if external else ("conflict" if warnings else ("enabled" if enabled else "disabled"))
            tree.insert(
                "", "end", iid=mod_id,
                values=(
                    mod.get("name", "Unnamed"), mod_type, status,
                    "External" if external else "ABYSS",
                    mod.get("file_count", len(mod.get("files", []))),
                ),
                tags=(tag,),
            )
            visible_ids.add(mod_id)

        if previous_selection and previous_selection in visible_ids:
            tree.selection_set(previous_selection)
            self.selected_mod_id = previous_selection
            self._update_mod_details()
        else:
            self.selected_mod_id = None
            self._update_mod_details()
        self._render_mod_cards()

    def _update_mod_details(self):
        if not self.mod_details_text:
            return
        selected = self.selected_mod_id
        managed = next((mod for mod in self.manager.mods if mod.get("id") == selected), None)
        external = next((mod for mod in self.manager.external_mods() if mod.get("id") == selected), None)
        lines: list[str] = []
        title = "SELECT A MOD"
        subtitle = "Version, author, files and compatibility"
        if managed:
            meta = managed.get("metadata") or {}
            title = str(managed.get("name", "Unnamed mod")).upper()
            subtitle = f"{str(managed.get('type', 'Unknown')).upper()}  •  MANAGED BY ABYSS"
            lines.extend([
                str(managed.get("name", "Unnamed")),
                f"Type: {managed.get('type', 'Unknown')}  |  Status: {'Enabled' if managed.get('enabled') else 'Disabled'}",
                f"Version: {meta.get('version', 'Not provided')}  |  Author: {meta.get('author', 'Not provided')}",
                f"Files: {len(managed.get('files', []))}  |  Source: {managed.get('source', 'Unknown')}",
            ])
            if meta.get("description"):
                lines.append(meta["description"])
            if meta.get("game_version"):
                lines.append(f"Declared game version: {meta['game_version']} (verify against your installed game).")
            warnings = self.manager.inspect_mod(managed["id"])
            lines.append("Compatibility: " + ("No blocking issues detected." if not warnings else "Review the notes below."))
            lines.extend("• " + warning for warning in warnings)
        elif external:
            title = str(external.get("name", "External mod")).upper()
            subtitle = f"{str(external.get('type', 'Unknown')).upper()}  •  DETECTED EXTERNALLY"
            lines.extend([
                str(external.get("name", "External mod")),
                f"Type: {external.get('type', 'Unknown')}  |  Status: Detected outside ABYSS",
                f"Files detected: {external.get('file_count', 0)}",
                "ABYSS will not enable, disable, update, or remove files it does not own.",
            ])
        else:
            lines.append("Select a mod to view its version, author, files, compatibility notes, and conflict checks.")
        if getattr(self, "mod_title_label", None):
            self.mod_title_label.configure(text=title)
        if getattr(self, "mod_subtitle_label", None):
            self.mod_subtitle_label.configure(text=subtitle)
        self.mod_details_text.configure(state="normal")
        self.mod_details_text.delete("1.0", "end")
        self.mod_details_text.insert("1.0", "\n".join(lines))
        self.mod_details_text.configure(state="disabled")

    def on_mod_select(self, _event=None):
        if not self.mods_tree:
            return
        selected = self.mods_tree.selection()
        self.selected_mod_id = selected[0] if selected else None
        self._update_mod_details()
        self._render_mod_cards()

    def _selected_managed(self):
        if not self.selected_mod_id:
            self.dialogs.showinfo("Select a mod", "Choose a mod from the list first.", parent=self.root)
            return None
        mod = next((m for m in self.manager.mods if m.get("id") == self.selected_mod_id), None)
        if not mod:
            self.dialogs.showinfo("External mod", "This mod is already in the game folder, but ABYSS did not install it. To avoid deleting files it doesn't own, ABYSS leaves external mods alone.", parent=self.root)
            return None
        return mod

    def check_mod_updates(self):
        candidates = [
            mod for mod in self.manager.mods
            if (mod.get("metadata") or {}).get("update_url")
        ]
        if not candidates:
            self.dialogs.showinfo(
                "No mod update sources",
                "None of your installed mods provides an abyss-mod.json GitHub update source yet. "
                "Mods without publisher version information cannot be checked automatically.",
                parent=self.root,
            )
            return
        self._set_status("Checking published mod releases…")
        self._log("Checking GitHub releases for mods with update metadata.")
        threading.Thread(target=self._check_mod_updates_worker, daemon=True).start()

    def _check_mod_updates_worker(self):
        try:
            results = self.manager.check_mod_updates()
            self._schedule_ui(lambda: self._finish_mod_update_check(results, None))
        except Exception as exc:
            self._schedule_ui(lambda error=str(exc): self._finish_mod_update_check([], error))

    def _finish_mod_update_check(self, results: list[dict], error: str | None):
        self._set_status("Ready")
        if error:
            self.dialogs.showerror("Mod update check failed", error, parent=self.root)
            return
        updates = [item for item in results if item.get("available")]
        failures = [item for item in results if item.get("error")]
        lines = []
        for item in updates:
            lines.append(f"{item['name']}: {item['current']} → {item['latest']}")
            self._log(f"Mod update available: {item['name']} {item['latest']}.")
        for item in results:
            if not item.get("available") and not item.get("error"):
                self._log(f"{item['name']} is current ({item['latest']}).")
        for item in failures:
            lines.append(f"{item['name']}: couldn't check ({item['error']})")
        if not updates and not failures:
            self.dialogs.showinfo("Mods are up to date", "No newer releases were found for mods with update metadata.", parent=self.root)
            return
        if not updates and failures:
            self.dialogs.showwarning("Mod update check", "\n".join(lines), parent=self.root)
            return
        message = "New mod releases are available:\n\n" + "\n".join(lines)
        urls = [item.get("url") for item in updates if item.get("url")]
        if failures:
            message += "\n\nSome mods could not be checked:\n" + "\n".join(
                f"{item['name']}: {item['error']}" for item in failures
            )
        if urls and self.dialogs.askyesno("Mod updates available", message + "\n\nOpen the first release page?", parent=self.root):
            webbrowser.open(urls[0])

    def install_mod_dialog(self):
        choice = self.dialogs.askyesnocancel(
            "Install a mod",
            "Choose how to add a mod:\n\nYes  — select a ZIP / 7Z / RAR archive\nNo   — select an extracted mod folder\nCancel — go back",
            parent=self.root,
        )
        if choice is None:
            return
        if choice:
            source = filedialog.askopenfilename(
                parent=self.root,
                title="Select a Subnautica 2 mod archive",
                filetypes=[("Mod archives", "*.zip *.7z *.rar"), ("ZIP archives", "*.zip"), ("All files", "*.*")],
            )
        else:
            source = filedialog.askdirectory(parent=self.root, title="Select the extracted mod folder")
        if not source:
            return
        try:
            self._set_status("Importing mod…")
            self.root.update_idletasks()
            record = self.manager.install_mod(source, enable_after=None)
            state = "enabled" if record.get("enabled") else "added, but left disabled"
            self._log(f"Imported {record['name']} ({state}).")
            self._populate_mods()
            if record.get("type") in ("UE4SS", "Mixed") and not self.manager.ue4ss_installed():
                self.dialogs.showinfo(
                    "UE4SS dependency needed",
                    f"{record['name']} was added to your library but left disabled.\n\nInstall the Subnautica 2 UE4SS package in Dependencies, then enable this mod.",
                    parent=self.root,
                )
            else:
                self.dialogs.showinfo("Mod imported", f"{record['name']} was {state}.", parent=self.root)
        except Exception as exc:
            self._log(f"Import failed: {exc}")
            self.dialogs.showerror("Couldn't install mod", str(exc), parent=self.root)
        finally:
            self._set_status("Ready")

    def enable_selected(self):
        mod = self._selected_managed()
        if not mod:
            return
        try:
            self.manager.set_mod_enabled(mod["id"], True)
            self._log(f"Enabled {mod['name']}.")
            self._populate_mods()
        except Exception as exc:
            self.dialogs.showerror("Couldn't enable mod", str(exc), parent=self.root)

    def disable_selected(self):
        mod = self._selected_managed()
        if not mod:
            return
        if not self.dialogs.askyesno("Disable mod", f"Disable {mod['name']}?", parent=self.root):
            return
        try:
            self.manager.set_mod_enabled(mod["id"], False)
            self._log(f"Disabled {mod['name']}.")
        except Exception as exc:
            self.dialogs.showwarning("Mod disabled with a warning", str(exc), parent=self.root)
        self._populate_mods()

    def remove_selected(self):
        mod = self._selected_managed()
        if not mod:
            return
        if not self.dialogs.askyesno("Uninstall mod", f"Remove {mod['name']} from ABYSS and remove its managed game files?\n\nYour original game files and saves are not touched.", parent=self.root):
            return
        try:
            self.manager.remove_mod(mod["id"])
            self._log(f"Uninstalled {mod['name']}.")
            self._populate_mods()
        except Exception as exc:
            self.dialogs.showerror("Couldn't uninstall mod", str(exc), parent=self.root)

    def refresh_mods(self):
        self._populate_mods()
        self._log("Mod list refreshed.")

    def _render_dependencies(self):
        body = self.page_host
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(1, weight=1)

        banner = tk.Frame(body, bg=COLORS["hero"], highlightbackground=COLORS["hero_line"], highlightthickness=1)
        banner.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 15))
        banner.configure(padx=18, pady=15)
        self._label(banner, "DEPENDENCY SETUP", 8, COLORS["accent"], True, bg=COLORS["hero"]).pack(anchor="w")
        self._label(banner, "Install the right tools once. Then add the mods you want.", 13, COLORS["text"], True, bg=COLORS["hero"]).pack(anchor="w", pady=(5, 2))
        self._label(banner, "PAK mods usually don't need UE4SS. UE4SS script / DLL mods do.", 9, COLORS["muted"], bg=COLORS["hero"]).pack(anchor="w")

        ue4ss = self._card(body, padx=20, pady=18)
        ue4ss.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        head = tk.Frame(ue4ss, bg=COLORS["panel"])
        head.pack(fill="x")
        self._label(head, "01  /  UE4SS FOR SUBNAUTICA 2", 8, COLORS["accent"], True).pack(side="left")
        ue4ss_state = self.manager.ue4ss_state()
        installed = ue4ss_state == "Installed"
        state_color = COLORS["green"] if installed else COLORS["red"] if ue4ss_state == "Partial install" else COLORS["yellow"]
        self._label(ue4ss, ue4ss_state, 19, state_color, True).pack(anchor="w", pady=(13, 3))
        self._label(ue4ss, "UE4SS is required by most gameplay mods, including script/DLL mods and Blueprint mods installed under LogicMods. Simple asset-only PAK/IO Store mods may not need it; check each mod's requirements.", 9, COLORS["muted"], wraplength=420, justify="left").pack(anchor="w")
        self._label(ue4ss, "For playing, choose the non-DEV UE4SS package. The linked Subnautica 2 build is for the stable game branch and does not work on the Experimental branch.", 8, COLORS["yellow"], wraplength=420, justify="left").pack(anchor="w", pady=(11, 13))
        self._label(ue4ss, f"Install target detected by ABYSS: {self.manager.game.win64 if self.manager.game else 'Game folder not set'}", 8, COLORS["dim"], wraplength=420, justify="left").pack(anchor="w", pady=(0, 12))
        row = tk.Frame(ue4ss, bg=COLORS["panel"])
        row.pack(fill="x")
        self._button(row, "DOWNLOAD UE4SS  ↗", lambda: webbrowser.open(UE4SS_NEXUS_URL), primary=True, padx=12, pady=10).pack(side="left")
        self._button(row, "UPDATE UE4SS" if installed else "INSTALL UE4SS PACKAGE", self.install_ue4ss_dialog, secondary=True, padx=12, pady=10).pack(side="left", padx=7)
        if installed:
            self._button(ue4ss, "UNINSTALL UE4SS", self.uninstall_ue4ss, secondary=True, padx=12, pady=8).pack(anchor="w", pady=(12, 0))
        self._label(ue4ss, "Package updates preserve the original-game backups from the first install. ABYSS verifies those backups before restoring them.", 8, COLORS["dim"], wraplength=420, justify="left").pack(anchor="w", pady=(13, 0))

        seven = self._card(body, padx=20, pady=18)
        seven.grid(row=1, column=1, sticky="nsew", padx=(8, 0))
        self._label(seven, "02  /  ARCHIVE SUPPORT", 8, COLORS["accent"], True).pack(anchor="w")
        seven_installed = self.manager.seven_zip_installed()
        self._label(seven, "7-Zip installed" if seven_installed else "7-Zip optional", 19, COLORS["green"] if seven_installed else COLORS["text"], True).pack(anchor="w", pady=(13, 3))
        self._label(seven, "Optional archive helper — ABYSS opens ZIP files by itself. 7-Zip adds support for .7z and .rar archives.", 9, COLORS["muted"], wraplength=420, justify="left").pack(anchor="w")
        self._label(seven, "7-Zip is not a Subnautica 2 mod-loader dependency. Skip it if your mods are ZIP files.", 8, COLORS["dim"], wraplength=420, justify="left").pack(anchor="w", pady=(12, 15))
        row2 = tk.Frame(seven, bg=COLORS["panel"])
        row2.pack(fill="x")
        self._button(row2, "OPEN 7-ZIP WEBSITE  ↗", lambda: webbrowser.open(SEVEN_ZIP_URL), secondary=True, padx=12, pady=10).pack(side="left")
        if not seven_installed and os.name == "nt":
            self._button(row2, "INSTALL WITH WINGET", self.install_7zip_winget, secondary=True, padx=12, pady=10).pack(side="left", padx=7)
        self._label(seven, "No background services are installed by ABYSS. 7-Zip is only used when you import those archive types.", 8, COLORS["dim"], wraplength=420, justify="left").pack(anchor="w", pady=(18, 0))

        note = self._card(body, padx=18, pady=14)
        note.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(15, 0))
        self._label(note, "MOD-SPECIFIC DEPENDENCIES", 8, COLORS["accent"], True).pack(anchor="w")
        self._label(note, "Some mods require another mod or a specific game version. ABYSS will show what it can verify, but mod authors' descriptions remain the source of truth for requirements that are not included inside the mod package.", 8, COLORS["muted"], wraplength=900, justify="left").pack(anchor="w", pady=(6, 0))

    def install_ue4ss_dialog(self):
        if not self.manager.game:
            self.dialogs.showwarning("Game folder required", "Set the Subnautica 2 game folder in Diagnostics first.", parent=self.root)
            return
        archive = filedialog.askopenfilename(
            parent=self.root,
            title="Select the Subnautica 2 UE4SS package you downloaded",
            filetypes=[("UE4SS package", "*.zip *.7z *.rar"), ("All files", "*.*")],
        )
        if not archive:
            return
        try:
            self._set_status("Installing UE4SS and backing up existing files…")
            was_installed = self.manager.ue4ss_state() == "Installed"
            count = self.manager.import_ue4ss_dependency(archive)
            action = "Updated" if was_installed else "Installed"
            self._log(f"{action} Subnautica 2 UE4SS ({count} files).")
            self.dialogs.showinfo("UE4SS package complete", f"Subnautica 2 UE4SS was {action.lower()}.\n\n{count} files copied. Original-game backups were preserved and verified.", parent=self.root)
            self.show_page("dependencies")
        except Exception as exc:
            self._log(f"UE4SS install failed: {exc}")
            self.dialogs.showerror("Couldn't install UE4SS", str(exc), parent=self.root)
        finally:
            self._set_status("Ready")

    def uninstall_ue4ss(self):
        if not self.dialogs.askyesno("Uninstall UE4SS", "Remove the UE4SS files ABYSS installed and restore any files it backed up?\n\nUE4SS script mods must be disabled first.", parent=self.root):
            return
        try:
            restored, warnings = self.manager.uninstall_ue4ss()
            self._log("Uninstalled UE4SS and restored backups where possible.")
            message = f"UE4SS was uninstalled. {restored} original files restored."
            if warnings:
                message += "\n\nSome files were left untouched for safety:\n" + "\n".join(warnings)
            self.dialogs.showinfo("UE4SS removed", message, parent=self.root)
            self.show_page("dependencies")
        except Exception as exc:
            self.dialogs.showerror("Couldn't uninstall UE4SS", str(exc), parent=self.root)

    def install_7zip_winget(self):
        winget = shutil_which("winget")
        if not winget:
            self.dialogs.showwarning("winget not found", "Install 7-Zip from the official website instead.", parent=self.root)
            return
        if not self.dialogs.askyesno("Install 7-Zip", "This will run the Windows Package Manager to install 7-Zip. Continue?", parent=self.root):
            return
        try:
            self._set_status("Installing 7-Zip with Windows Package Manager…")
            self.root.update_idletasks()
            result = subprocess.run([winget, "install", "--id", "7zip.7zip", "-e", "--accept-package-agreements", "--accept-source-agreements"], capture_output=True, text=True, timeout=600)
            if result.returncode not in (0, 3010):
                raise AbyssError((result.stderr or result.stdout or "winget returned an error")[-1500:])
            self._log("7-Zip installation completed.")
            self.dialogs.showinfo("7-Zip", "7-Zip installation completed. Restart ABYSS CLIENT if it doesn't show as installed yet.", parent=self.root)
            self.show_page("dependencies")
        except Exception as exc:
            self.dialogs.showerror("Couldn't install 7-Zip", str(exc), parent=self.root)
        finally:
            self._set_status("Ready")

    def _render_diagnostics(self):
        body = self.page_host
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(2, weight=1)

        path_card = self._card(body, padx=18, pady=16)
        path_card.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        self._label(path_card, "GAME INSTALLATION", 8, COLORS["accent"], True).pack(anchor="w")
        self._label(path_card, "Subnautica 2 folder", 13, COLORS["text"], True).pack(anchor="w", pady=(6, 3))
        path_row = tk.Frame(path_card, bg=COLORS["panel"])
        path_row.pack(fill="x", pady=(7, 0))
        path_entry = tk.Entry(
            path_row, textvariable=self.game_path_var, bg=COLORS["input"],
            fg=COLORS["text"], insertbackground=COLORS["accent"], relief="flat",
            bd=0, font=(FONT, 9), highlightthickness=1,
            highlightbackground=COLORS["line"], highlightcolor=COLORS["accent"],
        )
        path_entry.pack(side="left", fill="x", expand=True, ipady=10, padx=(0, 8))
        self._button(path_row, "BROWSE", self.choose_game_folder, secondary=True, padx=14, pady=9).pack(side="left")
        self._button(path_row, "AUTO-DETECT", self.auto_detect_game, secondary=True, padx=14, pady=9).pack(side="left", padx=(7, 0))

        diag_card = self._card(body, padx=10, pady=10)
        diag_card.grid(row=1, column=0, sticky="ew", pady=(0, 14))
        columns = ("item", "status", "details")
        tree = ttk.Treeview(diag_card, columns=columns, show="headings", height=6, style="Abyss.Treeview")
        self.diag_tree = tree
        for col, label, width in [("item", "CHECK", 175), ("status", "STATUS", 135), ("details", "DETAILS", 670)]:
            tree.heading(col, text=label)
            tree.column(col, width=width, anchor="w", stretch=(col == "details"))
        tree.pack(fill="x", expand=True)
        tree.tag_configure("good", foreground=COLORS["green"])
        tree.tag_configure("warn", foreground=COLORS["yellow"])
        tree.tag_configure("bad", foreground=COLORS["red"])
        self._populate_diagnostics()

        bottom = tk.Frame(body, bg=COLORS["bg"])
        bottom.grid(row=2, column=0, sticky="nsew")
        bottom.grid_columnconfigure(0, weight=1)
        bottom.grid_rowconfigure(0, weight=1)
        log_card = self._card(bottom, padx=16, pady=13)
        log_card.grid(row=0, column=0, sticky="nsew")
        self._label(log_card, "ACTIVITY LOG", 8, COLORS["accent"], True).pack(anchor="w")
        log_text = tk.Text(
            log_card, height=8, bg=COLORS["input"], fg=COLORS["muted"],
            insertbackground=COLORS["accent"], relief="flat", bd=0,
            font=("Consolas", 8), wrap="word", highlightthickness=1,
            highlightbackground=COLORS["line"], highlightcolor=COLORS["accent"],
        )
        log_text.pack(fill="both", expand=True, pady=(9, 0))
        lines = self.activity[-40:] or ["ABYSS CLIENT initialized.", "No errors reported in this session."]
        log_text.insert("1.0", "\n".join(lines))
        log_text.configure(state="disabled")
        buttons = tk.Frame(body, bg=COLORS["bg"])
        buttons.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        self._button(buttons, "OPEN ABYSS DATA", lambda: open_folder(self.manager.data_dir), secondary=True).pack(side="left")
        self._button(buttons, "OPEN GAME FOLDER", self.open_game_folder, secondary=True).pack(side="left", padx=7)
        self._button(buttons, "OPEN UE4SS MODS", self.open_ue4ss_folder, secondary=True).pack(side="left")
        self._button(buttons, "GITHUB UPDATE SETTINGS", self.configure_update_repo, secondary=True).pack(side="left", padx=7)
        self._button(buttons, "REMOVE ALL ABYSS-MANAGED FILES", self.remove_all_managed, secondary=True).pack(side="right")

    def _populate_diagnostics(self):
        if not self.diag_tree:
            return
        tree = self.diag_tree
        for item in tree.get_children():
            tree.delete(item)
        for name, status, details in self.manager.diagnostics():
            tag = "good"
            if status.lower() in ("not set", "not found", "not installed", "optional / missing"):
                tag = "warn"
            if status.lower() in ("partial install", "needs attention") or (
                "conflict(s)" in status.lower() and status.lower() != "0 conflict(s)"
            ):
                tag = "bad"
            tree.insert("", "end", values=(name, status, details), tags=(tag,))

    def configure_update_repo(self):
        current = str(self.manager.settings.get("github_repo", ""))
        value = self.dialogs.askstring(
            "GitHub update settings",
            "Enter your public GitHub repository as username/repository.\n\n"
            "Example: yourname/ABYSS-Client\n"
            "You can also paste the HTTPS GitHub repository URL.",
            initialvalue=current,
            parent=self.root,
        )
        if value is None:
            return False
        try:
            repo = normalize_repository(value)
            self.manager.settings["github_repo"] = repo
            self.manager.save()
            self._log(f"GitHub update source saved: {repo}")
            self.dialogs.showinfo(
                "GitHub updates configured",
                f"ABYSS will check stable releases from:\n{repo}\n\n"
                "The repository needs a published release containing ABYSS.exe and a SHA-256 checksum (GitHub asset digest or SHA256SUMS.txt).",
                parent=self.root,
            )
            return True
        except UpdateError as exc:
            self.dialogs.showerror("Invalid GitHub repository", str(exc), parent=self.root)
            return False
        except Exception as exc:
            self.dialogs.showerror("Couldn't save update settings", str(exc), parent=self.root)
            return False



    def _set_available_update(self, release):
        """Show or hide the persistent install action for a confirmed release."""
        self.available_update_release = release
        button = self.install_update_button
        if not button:
            return
        if release is None:
            button.pack_forget()
            button.configure(state="normal", text="↓  INSTALL UPDATE")
            return
        button.configure(state="normal", text="↓  INSTALL UPDATE")
        if not button.winfo_manager():
            button.pack(side="right", padx=(0, 10), pady=14)


    def install_available_update(self):
        """Download and install the newer release after an explicit button click."""
        release = self.available_update_release
        if release is None or self._update_install_in_progress:
            return
        if not getattr(sys, "frozen", False):
            self.dialogs.showinfo(
                "Packaged app required",
                "One-click replacement only works from the built ABYSS.exe. "
                "I'll open the release page so you can review the update.",
                parent=self.root,
            )
            webbrowser.open(release.release_url)
            return

        self._update_install_in_progress = True
        if self.install_update_button:
            self.install_update_button.configure(state="disabled", text="DOWNLOADING…")
        if self.update_button:
            self.update_button.configure(state="disabled")
        self._set_status(f"Downloading ABYSS {release.tag}…")
        threading.Thread(
            target=self._download_update_worker,
            args=(release,),
            daemon=True,
        ).start()


    def check_for_updates(self):
        if self._update_install_in_progress:
            return
        repo = str(self.manager.settings.get("github_repo", "")).strip()
        if not repo:
            if not self.configure_update_repo():
                return
            repo = str(self.manager.settings.get("github_repo", "")).strip()

        self.last_update_status = "Checking..."
        self._refresh_dashboard_update_status()
        if self.update_button:
            self.update_button.configure(state="disabled", text="CHECKING…")
        self._set_status("Checking GitHub for ABYSS updates…")
        threading.Thread(
            target=self._check_update_worker,
            args=(repo,),
            daemon=True,
        ).start()

    def _schedule_ui(self, callback):
        """Post a callback for the Tk thread without touching Tk from a worker."""
        self._ui_callbacks.put(callback)

    def _process_ui_callbacks(self):
        """Run queued callbacks on Tk's main thread and keep polling safely."""
        while True:
            try:
                callback = self._ui_callbacks.get_nowait()
            except queue.Empty:
                break
            try:
                callback()
            except Exception as exc:
                self._log(f"UI callback failed: {exc}")
        try:
            if self.root.winfo_exists():
                self.root.after(50, self._process_ui_callbacks)
        except tk.TclError:
            pass

    def _check_update_worker(self, repo: str):
        try:
            release = get_latest_release(repo)
            newer = is_newer_version(release.version, APP_VERSION)
            self._schedule_ui(lambda: self._finish_update_check(release, newer, None))
        except Exception as exc:
            self._schedule_ui(lambda error=str(exc): self._finish_update_check(None, False, error))


    def _finish_update_check(self, release, newer: bool, error: str | None):
        if self.update_button:
            self.update_button.configure(state="normal", text="CHECK FOR UPDATES")
        self._set_status("Ready")
        if error:
            self.last_update_status = "Check failed"
            self._refresh_dashboard_update_status()
            self._log(f"Update check failed: {error}")
            self.dialogs.showerror(
                "Couldn't check for updates", error, parent=self.root
            )
            return
        if not release:
            self._set_available_update(None)
            self.last_update_status = "Check failed"
            self._refresh_dashboard_update_status()
            self._log("Update check returned no release information.")
            return
        if not newer:
            self._set_available_update(None)
            self.last_update_status = "Up to date"
            self._refresh_dashboard_update_status()
            self._log(f"ABYSS CLIENT {APP_VERSION} is up to date.")
            self.dialogs.showinfo(
                "You're up to date",
                f"You're running ABYSS CLIENT {APP_VERSION}.\n"
                f"The latest stable release is {release.tag}.",
                parent=self.root,
            )
            return

        self._set_available_update(release)
        self.last_update_status = "Update available"
        self._refresh_dashboard_update_status()
        self._log(f"Update available: {release.tag}")
        notes = release.notes.strip()
        if len(notes) > 600:
            notes = notes[:600].rstrip() + "…"
        message = (
            f"A new ABYSS CLIENT version is available.\n\n"
            f"Installed: {APP_VERSION}\nLatest: {release.tag}\n"
        )
        if notes:
            message += f"\nRelease notes:\n{notes}\n"
        message += (
            "\nUse the INSTALL UPDATE button in the top-right corner to "
            "download and install it. ABYSS will close and restart."
        )
        self.dialogs.showinfo(
            "ABYSS update available", message, parent=self.root
        )

    def _download_update_worker(self, release):
        try:
            downloaded = download_update(release, self.manager.data_dir)
            self._schedule_ui(lambda: self._install_downloaded_update(downloaded, release))
        except Exception as exc:
            self._schedule_ui(lambda error=str(exc): self._finish_update_download_error(error))


    def _finish_update_download_error(self, error: str):
        self._update_install_in_progress = False
        self.last_update_status = "Download failed"
        self._refresh_dashboard_update_status()
        if self.update_button:
            self.update_button.configure(state="normal", text="CHECK FOR UPDATES")
        if self.install_update_button and self.available_update_release:
            self.install_update_button.configure(state="normal", text="↓  INSTALL UPDATE")
        self._set_status("Ready")
        self._log(f"Update download failed: {error}")
        self.dialogs.showerror(
            "Update couldn't be installed", error, parent=self.root
        )


    def _install_downloaded_update(self, downloaded: Path, release):
        try:
            self.manager.save()
            start_self_update(downloaded, Path(sys.executable), self.manager.data_dir)
            self._set_status(f"Installing ABYSS {release.tag}…")
            self.root.destroy()
        except Exception as exc:
            self._update_install_in_progress = False
            if self.update_button:
                self.update_button.configure(state="normal", text="CHECK FOR UPDATES")
            if self.install_update_button and self.available_update_release:
                self.install_update_button.configure(state="normal", text="↓  INSTALL UPDATE")
            self._set_status("Ready")
            self.dialogs.showerror("Couldn't start the installer", str(exc), parent=self.root)

    def choose_game_folder(self):
        folder = filedialog.askdirectory(parent=self.root, title="Select your Subnautica 2 installation folder")
        if not folder:
            return
        try:
            game = self.manager.set_game(folder)
            self._update_game_indicator()
            self._log(f"Game folder set: {game.root}")
            if self.current_page == "diagnostics":
                self.show_page("diagnostics")
            else:
                self.show_page("dashboard")
        except Exception as exc:
            self.dialogs.showerror("Game folder not recognized", str(exc), parent=self.root)

    def auto_detect_game(self):
        game = self.manager.discover_game()
        if game:
            self._update_game_indicator()
            self._log(f"Auto-detected Subnautica 2: {game.root}")
            self.dialogs.showinfo("Game found", f"Subnautica 2 was found at:\n{game.root}", parent=self.root)
        else:
            self.dialogs.showwarning("Game not found", "I couldn't auto-detect Subnautica 2. Use Browse to select its install folder.", parent=self.root)
        self.show_page("diagnostics")

    def launch(self):
        if not self.manager.game:
            self.dialogs.showwarning("Game folder required", "Set your Subnautica 2 folder first.", parent=self.root)
            self.show_page("diagnostics")
            return
        try:
            launch_game(self.manager.game)
            self._log("Launching Subnautica 2 through Steam.")
        except Exception as exc:
            self.dialogs.showerror("Couldn't launch game", str(exc), parent=self.root)

    def open_game_folder(self):
        if not self.manager.game:
            self.dialogs.showinfo("Game folder not set", "Set your game folder first.", parent=self.root)
            return
        try:
            open_folder(self.manager.game.root)
        except Exception as exc:
            self.dialogs.showerror("Couldn't open folder", str(exc), parent=self.root)

    def open_ue4ss_folder(self):
        if not self.manager.game:
            self.dialogs.showinfo("Game folder not set", "Set your game folder first.", parent=self.root)
            return
        open_folder(self.manager.game.ue4ss_mods_dir)

    def remove_all_managed(self):
        if not self.manager.mods and not self.manager.dependencies.get("ue4ss"):
            self.dialogs.showinfo("Nothing to remove", "ABYSS has no managed mods or UE4SS files installed.", parent=self.root)
            return
        confirmed = self.dialogs.askyesno(
            "Remove ABYSS-managed files",
            "This removes every mod installed through ABYSS and uninstalls the UE4SS package installed by ABYSS, restoring files it backed up.\n\n"
            "It does NOT remove mods installed by other tools, and it does not touch your saves or original game files.\n\nContinue?",
            parent=self.root,
        )
        if not confirmed:
            return
        try:
            mod_count, restored, warnings = self.manager.remove_all_managed()
            self._log(f"Removed {mod_count} ABYSS-managed mods; restored {restored} dependency backup files.")
            self.show_page("diagnostics")
            message = f"Removed {mod_count} managed mods. Restored {restored} original dependency files."
            if warnings:
                message += "\n\nWarnings:\n" + "\n".join(warnings)
            self.dialogs.showinfo("Managed files removed", message, parent=self.root)
        except Exception as exc:
            self._log(f"Managed cleanup stopped: {exc}")
            self.dialogs.showwarning("Cleanup stopped for safety", str(exc), parent=self.root)
            self.show_page("diagnostics")

    def _write_startup_ready_marker(self):
        """Tell the updater that the frozen app passed Python and UI initialization."""
        if not getattr(sys, "frozen", False):
            return
        try:
            updates_dir = self.manager.data_dir / "Updates"
            updates_dir.mkdir(parents=True, exist_ok=True)
            marker = updates_dir / "startup-ok.txt"
            temporary = updates_dir / "startup-ok.txt.tmp"
            temporary.write_text(
                f"ABYSS CLIENT {APP_VERSION}\nPID={os.getpid()}\n",
                encoding="utf-8",
            )
            temporary.replace(marker)
        except OSError as exc:
            self._log(f"Could not write updater startup marker: {exc}")

    def on_close(self):
        try:
            self.manager.save()
        except Exception:
            pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def shutil_which(command: str):
    import shutil
    return shutil.which(command)


def _run_packaged_runtime_smoke_test() -> int:
    """Exercise the frozen Python/Tk runtime without opening the full UI."""
    if not getattr(sys, "frozen", False):
        return 2
    bundle_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    required_assets = ("abyss_icon.ico", "abyss_runtime_icon.png", "vcruntime140.dll")
    if any(not (bundle_dir / name).is_file() for name in required_assets):
        return 3
    try:
        import ctypes
        if os.name == "nt":
            ctypes.WinDLL(str(bundle_dir / "vcruntime140.dll"))
        interpreter = tk.Tcl()
        interpreter.eval("info patchlevel")
    except Exception:
        return 4
    return 0


if __name__ == "__main__":
    if "--abyss-runtime-smoke-test" in sys.argv[1:]:
        raise SystemExit(_run_packaged_runtime_smoke_test())
    AbyssClient().run()
