"""Dark desktop theme, fonts, scaling and reusable themed widgets."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk

# ================= Modern Desktop Theme =================

PALETTE = {
    "bg": "#0b1020",
    "sidebar": "#080c18",
    "sidebar_hover": "#10162a",
    "sidebar_active": "#161d35",
    "surface": "#111729",
    "surface_alt": "#0e1426",
    "elevated": "#1b2338",
    "input": "#0c1222",
    "border": "#1e263b",
    "border_strong": "#2a3450",
    "text": "#e6e9f2",
    "text_muted": "#97a0b8",
    "text_faint": "#5f6982",
    "accent": "#6366f1",
    "accent_hover": "#7c7ff5",
    "accent_pressed": "#4f46e5",
    "accent_disabled": "#2b2d63",
    "accent_soft": "#1f2152",
    "accent_text": "#a5b4fc",
    "selection": "#3730a3",
    "success": "#34d399",
    "warning": "#fbbf24",
    "danger": "#f87171",
    "danger_bg": "#2a1419",
    "danger_hover": "#4a1c24",
    "danger_border": "#5b2129",
    "console": "#070b16",
}

FONTS: dict = {}
UI_SCALE = 1.0


def S(px: float) -> int:
    """Scale a pixel measurement for the current display DPI."""
    return max(1, int(round(px * UI_SCALE)))


def _enable_windows_dpi_awareness() -> None:
    """Render crisp (non-blurry) text on high-DPI Windows displays. Must run before tk.Tk()."""
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _apply_dark_titlebar(win) -> None:
    """Use a dark native title bar on Windows 10/11 so the window chrome matches the theme."""
    if os.name != "nt":
        return
    try:
        import ctypes

        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        on = ctypes.c_int(1)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (new / old builds)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(on), ctypes.sizeof(on)
            ) == 0:
                break
        hex_bg = PALETTE["sidebar"].lstrip("#")
        colorref = ctypes.c_int(int(hex_bg[4:6] + hex_bg[2:4] + hex_bg[0:2], 16))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(  # DWMWA_CAPTION_COLOR (Windows 11)
            hwnd, 35, ctypes.byref(colorref), ctypes.sizeof(colorref)
        )
    except Exception:
        pass


def _make_app_icon(root) -> "tk.PhotoImage | None":
    """Draw a small rounded indigo app icon (no image files needed)."""
    try:
        size = 32
        radius = 8
        img = tk.PhotoImage(width=size, height=size)
        accent = PALETTE["accent"]
        for y in range(size):
            for x in range(size):
                dx = max(radius - x, 0, x - (size - 1 - radius))
                dy = max(radius - y, 0, y - (size - 1 - radius))
                if dx * dx + dy * dy > radius * radius:
                    continue  # leave corner pixels transparent
                # Simple white "M": two stems plus two diagonals meeting in the middle
                stems = 9 <= y <= 22 and (9 <= x <= 11 or 20 <= x <= 22)
                diag = 9 <= y <= 16 and (
                    abs(x - (11 + (y - 9) * 0.64)) <= 1.1 or abs(x - (20 - (y - 9) * 0.64)) <= 1.1
                )
                img.put("#ffffff" if (stems or diag) else accent, (x, y))
        return img
    except Exception:
        return None


def apply_modern_theme(root) -> None:
    """Configure a flat, dark, modern ttk theme for the whole application."""
    global UI_SCALE
    import tkinter.font as tkfont

    P = PALETTE
    try:
        UI_SCALE = min(2.5, max(1.0, root.winfo_fpixels("1i") / 96.0))
    except Exception:
        UI_SCALE = 1.0

    families = set(tkfont.families(root))
    ui = next(
        (
            f
            for f in (
                "Segoe UI Variable Text",
                "Segoe UI",
                "Inter",
                "SF Pro Text",
                "Helvetica Neue",
                "Ubuntu",
                "Cantarell",
                "DejaVu Sans",
                "Arial",
            )
            if f in families
        ),
        "TkDefaultFont",
    )
    ui_display = next(
        (f for f in ("Segoe UI Variable Display", "Segoe UI Semibold", ui) if f in families),
        ui,
    )
    mono = next(
        (
            f
            for f in (
                "Cascadia Mono",
                "Cascadia Code",
                "JetBrains Mono",
                "Consolas",
                "SF Mono",
                "Menlo",
                "DejaVu Sans Mono",
                "Courier New",
            )
            if f in families
        ),
        "TkFixedFont",
    )

    FONTS.clear()
    FONTS.update(
        {
            "ui_family": ui,
            "mono_family": mono,
            "ui": (ui, 9),
            "ui_bold": (ui, 9, "bold"),
            "small": (ui, 8),
            "small_bold": (ui, 8, "bold"),
            "caption": (ui, 7, "bold"),
            "h1": (ui_display, 16, "bold"),
            "h2": (ui, 11, "bold"),
            "section": (ui, 9, "bold"),
            "brand": (ui_display, 14, "bold"),
            "logo": (ui_display, 14, "bold"),
            "nav_icon": (ui, 11),
            "mono": (mono, 9),
            "mono_small": (mono, 8),
            "timer": (mono, 18, "bold"),
            "button": (ui, 9),
            "button_bold": (ui, 9, "bold"),
        }
    )

    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont"):
        try:
            tkfont.nametofont(name).configure(family=ui, size=9)
        except tk.TclError:
            pass

    root.configure(bg=P["bg"])
    # Combobox drop-down list colours
    root.option_add("*TCombobox*Listbox.background", P["elevated"])
    root.option_add("*TCombobox*Listbox.foreground", P["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", P["accent"])
    root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
    root.option_add("*TCombobox*Listbox.font", FONTS["ui"])
    root.option_add("*TCombobox*Listbox.borderWidth", 0)
    root.option_add("*TCombobox*Listbox.relief", "flat")
    # The mouse wheel must scroll the page, never silently change a drop-down's value
    # (ttk's default steps through the values when the pointer passes over a combobox).
    for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        root.bind_class("TCombobox", seq, lambda _e: None)

    style = ttk.Style(root)
    style.theme_use("clam")

    style.configure(
        ".",
        background=P["surface"],
        foreground=P["text"],
        fieldbackground=P["input"],
        bordercolor=P["border"],
        lightcolor=P["surface"],
        darkcolor=P["surface"],
        troughcolor=P["input"],
        focuscolor=P["surface"],
        selectbackground=P["selection"],
        selectforeground="#ffffff",
        insertcolor=P["text"],
        font=FONTS["ui"],
        relief="flat",
    )
    style.map(".", foreground=[("disabled", P["text_faint"])])

    # ---- Frames & labels ----
    style.configure("TFrame", background=P["surface"])
    style.configure("App.TFrame", background=P["bg"])
    style.configure("TLabel", background=P["surface"], foreground=P["text"])
    style.configure("App.TLabel", background=P["bg"], foreground=P["text"])
    style.configure("AppMuted.TLabel", background=P["bg"], foreground=P["text_muted"], font=FONTS["small"])
    style.configure("PageTitle.TLabel", background=P["bg"], foreground=P["text"], font=FONTS["h1"])
    style.configure("PageSub.TLabel", background=P["bg"], foreground=P["text_muted"], font=FONTS["ui"])
    style.configure("CardTitle.TLabel", background=P["surface"], foreground=P["text"], font=FONTS["h2"])
    style.configure("Section.TLabel", background=P["surface"], foreground=P["text"], font=FONTS["section"])
    style.configure("Muted.TLabel", background=P["surface"], foreground=P["text_muted"], font=FONTS["small"])
    style.configure("Field.TLabel", background=P["surface"], foreground=P["text_muted"], font=FONTS["small_bold"])
    style.configure("FieldHint.TLabel", background=P["surface"], foreground=P["text_faint"], font=FONTS["small"])
    style.configure("FieldOk.TLabel", background=P["surface"], foreground=P["success"], font=FONTS["small_bold"])
    style.configure("FieldWarn.TLabel", background=P["surface"], foreground=P["warning"], font=FONTS["small_bold"])
    style.configure("Status.TLabel", background=P["surface"], foreground=P["text"], font=FONTS["ui_bold"])
    style.configure(
        "Badge.TLabel",
        background=P["accent_soft"],
        foreground=P["accent_text"],
        font=FONTS["caption"],
        padding=(S(8), S(2)),
    )
    style.configure("TSeparator", background=P["border"])

    # ---- Buttons ----
    btn_pad = (S(12), S(5))
    style.configure(
        "TButton",
        background=P["elevated"],
        foreground=P["text"],
        bordercolor=P["border_strong"],
        lightcolor=P["elevated"],
        darkcolor=P["elevated"],
        focuscolor=P["elevated"],
        focusthickness=0,
        padding=btn_pad,
        font=FONTS["button"],
        anchor="center",
    )
    style.map(
        "TButton",
        background=[("disabled", P["surface"]), ("pressed", P["border"]), ("active", P["border_strong"])],
        lightcolor=[("disabled", P["surface"]), ("pressed", P["border"]), ("active", P["border_strong"])],
        darkcolor=[("disabled", P["surface"]), ("pressed", P["border"]), ("active", P["border_strong"])],
        bordercolor=[("focus", P["accent"]), ("disabled", P["border"])],
        foreground=[("disabled", P["text_faint"])],
    )

    def _variant(name, bg, fg, hover, pressed, border=None, disabled_bg=None, disabled_fg=None, font=None,
                 padding=None, disabled_border=None):
        border = border or bg
        style.configure(
            name,
            background=bg,
            foreground=fg,
            bordercolor=border,
            lightcolor=bg,
            darkcolor=bg,
            focuscolor=bg,
            font=font or FONTS["button"],
            padding=padding or btn_pad,
        )
        dbg = disabled_bg or P["surface"]
        style.map(
            name,
            background=[("disabled", dbg), ("pressed", pressed), ("active", hover)],
            lightcolor=[("disabled", dbg), ("pressed", pressed), ("active", hover)],
            darkcolor=[("disabled", dbg), ("pressed", pressed), ("active", hover)],
            bordercolor=[("disabled", disabled_border or dbg), ("focus", P["accent_text"]), ("active", hover)],
            foreground=[("disabled", disabled_fg or P["text_faint"])],
        )

    _variant(
        "Accent.TButton", P["accent"], "#ffffff", P["accent_hover"], P["accent_pressed"],
        disabled_bg=P["accent_disabled"], disabled_fg="#8b90c9", font=FONTS["button_bold"],
    )
    _variant(
        "Danger.TButton", P["danger_bg"], P["danger"], P["danger_hover"], P["danger_border"],
        border=P["danger_border"], font=FONTS["button_bold"], disabled_border=P["border"],
    )
    _variant("Ghost.TButton", P["bg"], P["text_muted"], P["elevated"], P["border"], border=P["border_strong"])
    _variant("CardGhost.TButton", P["surface"], P["text_muted"], P["elevated"], P["border"], border=P["border_strong"])
    small_pad = (S(9), S(3))
    _variant(
        "Small.TButton", P["elevated"], P["text"], P["border_strong"], P["border"],
        border=P["border_strong"], font=FONTS["small"], padding=small_pad,
    )
    _variant(
        "SmallAccent.TButton", P["accent"], "#ffffff", P["accent_hover"], P["accent_pressed"],
        disabled_bg=P["accent_disabled"], font=FONTS["small_bold"], padding=small_pad,
    )
    _variant(
        "SmallGhost.TButton", P["surface"], P["text_muted"], P["elevated"], P["border"],
        border=P["border_strong"], font=FONTS["small"], padding=small_pad,
    )
    style.map("Ghost.TButton", foreground=[("disabled", P["text_faint"]), ("active", P["text"])])
    style.map("CardGhost.TButton", foreground=[("disabled", P["text_faint"]), ("active", P["text"])])
    style.map("SmallGhost.TButton", foreground=[("disabled", P["text_faint"]), ("active", P["text"])])

    # ---- Inputs ----
    entry_pad = (S(8), S(4))
    style.configure(
        "TEntry",
        fieldbackground=P["input"],
        foreground=P["text"],
        bordercolor=P["border_strong"],
        lightcolor=P["input"],
        darkcolor=P["input"],
        insertcolor=P["text"],
        padding=entry_pad,
    )
    style.map(
        "TEntry",
        bordercolor=[("focus", P["accent"])],
        lightcolor=[("focus", P["input"])],
        fieldbackground=[("disabled", P["surface"]), ("readonly", P["surface"])],
    )
    style.configure(
        "TCombobox",
        fieldbackground=P["input"],
        background=P["input"],
        foreground=P["text"],
        bordercolor=P["border_strong"],
        lightcolor=P["input"],
        darkcolor=P["input"],
        arrowcolor=P["text_muted"],
        arrowsize=S(13),
        insertcolor=P["text"],
        padding=entry_pad,
        selectbackground=P["input"],
        selectforeground=P["text"],
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", P["input"]), ("disabled", P["surface"])],
        background=[("active", P["elevated"]), ("readonly", P["input"])],
        bordercolor=[("focus", P["accent"]), ("active", P["border_strong"])],
        lightcolor=[("focus", P["input"])],
        darkcolor=[("focus", P["input"])],
        arrowcolor=[("active", P["text"])],
        selectbackground=[("focus", P["input"])],
        selectforeground=[("focus", P["text"])],
        foreground=[("readonly", P["text"]), ("disabled", P["text_faint"])],
    )

    for name, bg in (("TCheckbutton", P["surface"]), ("App.TCheckbutton", P["bg"])):
        style.configure(
            name,
            background=bg,
            foreground=P["text"],
            indicatorbackground=P["input"],
            indicatorforeground="#ffffff",
            indicatormargin=(0, 0, S(8), 0),
            indicatorsize=S(14),
            upperbordercolor=P["border_strong"],
            lowerbordercolor=P["border_strong"],
            focuscolor=bg,
            focusthickness=0,
            padding=(0, S(3)),
            font=FONTS["ui"],
        )
        style.map(
            name,
            background=[("active", bg)],
            foreground=[("disabled", P["text_faint"]), ("active", "#ffffff")],
            indicatorbackground=[
                ("disabled", P["surface"]),
                ("pressed", P["accent_pressed"]),
                ("selected", P["accent"]),
                ("active", P["elevated"]),
            ],
            upperbordercolor=[("selected", P["accent"]), ("active", P["accent_text"])],
            lowerbordercolor=[("selected", P["accent"]), ("active", P["accent_text"])],
        )

    # Replace clam's "X" indicator with rounded, modern checkbox images
    try:
        box = S(15)
        gap = S(8)
        _THEME_IMAGES.clear()
        img_off = _render_checkbox_image(box, gap, P["input"], P["border_strong"], None)
        img_hover = _render_checkbox_image(box, gap, P["elevated"], P["accent_text"], None)
        img_on = _render_checkbox_image(box, gap, P["accent"], P["accent"], "#ffffff")
        img_on_hover = _render_checkbox_image(box, gap, P["accent_hover"], P["accent_hover"], "#ffffff")
        img_dis = _render_checkbox_image(box, gap, P["surface"], P["border"], None)
        img_on_dis = _render_checkbox_image(box, gap, P["accent_disabled"], P["accent_disabled"], "#8b90c9")
        _THEME_IMAGES.extend([img_off, img_hover, img_on, img_on_hover, img_dis, img_on_dis])
        style.element_create(
            "Modern.Checkbutton.indicator",
            "image",
            img_off,
            ("disabled", "selected", img_on_dis),
            ("disabled", img_dis),
            ("active", "selected", img_on_hover),
            ("selected", img_on),
            ("active", img_hover),
        )
        check_layout = [
            (
                "Checkbutton.padding",
                {
                    "sticky": "nswe",
                    "children": [
                        ("Modern.Checkbutton.indicator", {"side": "left", "sticky": ""}),
                        ("Checkbutton.label", {"side": "left", "sticky": "nswe"}),
                    ],
                },
            )
        ]
        style.layout("TCheckbutton", check_layout)
        style.layout("App.TCheckbutton", check_layout)
    except tk.TclError:
        pass  # fall back to the default clam indicator

    # ---- Scrollbars (thin, arrow-less) ----
    for orient, sticky in (("Vertical", "ns"), ("Horizontal", "ew")):
        layout = [
            (
                f"{orient}.Scrollbar.trough",
                {"sticky": sticky, "children": [(f"{orient}.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]},
            )
        ]
        for prefix, trough in (("", P["surface"]), ("App.", P["bg"]), ("Input.", P["input"]), ("Console.", P["console"])):
            sb_style = f"{prefix}{orient}.TScrollbar"
            style.layout(sb_style, layout)
            style.configure(
                sb_style,
                troughcolor=trough,
                background=P["border_strong"],
                bordercolor=trough,
                lightcolor=P["border_strong"],
                darkcolor=P["border_strong"],
                arrowsize=S(9),
                gripcount=0,
                relief="flat",
            )
            style.map(
                sb_style,
                background=[("pressed", P["text_faint"]), ("active", P["text_faint"])],
                lightcolor=[("pressed", P["text_faint"]), ("active", P["text_faint"])],
                darkcolor=[("pressed", P["text_faint"]), ("active", P["text_faint"])],
            )

    # ---- Progress bar ----
    style.configure(
        "Accent.Horizontal.TProgressbar",
        troughcolor=P["input"],
        background=P["accent"],
        bordercolor=P["input"],
        lightcolor=P["accent"],
        darkcolor=P["accent"],
        thickness=S(4),
    )

    # ---- Treeview ----
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    style.configure(
        "Treeview",
        background=P["surface"],
        fieldbackground=P["surface"],
        foreground=P["text"],
        bordercolor=P["surface"],
        lightcolor=P["surface"],
        darkcolor=P["surface"],
        rowheight=S(27),
        font=FONTS["ui"],
    )
    style.map(
        "Treeview",
        background=[("selected", P["selection"])],
        foreground=[("selected", "#ffffff")],
    )
    style.configure(
        "Treeview.Heading",
        background=P["surface_alt"],
        foreground=P["text_muted"],
        bordercolor=P["border"],
        lightcolor=P["surface_alt"],
        darkcolor=P["surface_alt"],
        relief="flat",
        padding=(S(8), S(6)),
        font=FONTS["small_bold"],
    )
    style.map("Treeview.Heading", background=[("active", P["elevated"])], foreground=[("active", P["text"])])

    # ---- Notebook with hidden tabs (navigation lives in the sidebar) ----
    style.layout("Hidden.TNotebook.Tab", [])
    style.layout("Hidden.TNotebook", [("Notebook.client", {"sticky": "nswe"})])
    style.configure(
        "Hidden.TNotebook",
        background=P["bg"],
        borderwidth=0,
        bordercolor=P["bg"],
        lightcolor=P["bg"],
        darkcolor=P["bg"],
        tabmargins=0,
        padding=0,
    )

    # ---- Paned windows ----
    style.configure("TPanedwindow", background=P["bg"])
    style.configure(
        "Sash",
        sashthickness=S(10),
        gripcount=0,
        background=P["bg"],
        lightcolor=P["bg"],
        darkcolor=P["bg"],
        bordercolor=P["bg"],
    )


_THEME_IMAGES: list = []  # keep references so Tk does not garbage-collect theme images


def _render_checkbox_image(size: int, pad_right: int, fill: str, border: str, check: str | None):
    """Draw a rounded checkbox (optionally with a checkmark) as a PhotoImage."""
    img = tk.PhotoImage(width=size + pad_right, height=size)
    radius = max(2, size // 4)
    bw = max(1, round(size / 14))

    def seg_dist(px, py, ax, ay, bx, by):
        vx, vy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / float(vx * vx + vy * vy)))
        cx, cy = ax + t * vx, ay + t * vy
        return ((px - cx) ** 2 + (py - cy) ** 2) ** 0.5

    p1 = (size * 0.24, size * 0.52)
    p2 = (size * 0.43, size * 0.71)
    p3 = (size * 0.77, size * 0.31)
    stroke = max(1.0, size * 0.085)
    for y in range(size):
        row = []
        for x in range(size):
            dx = max(radius - x, 0, x - (size - 1 - radius))
            dy = max(radius - y, 0, y - (size - 1 - radius))
            d2 = dx * dx + dy * dy
            if d2 > radius * radius:
                row.append(None)
                continue
            edge = x < bw or y < bw or x >= size - bw or y >= size - bw or d2 > (radius - bw) ** 2
            color = border if edge else fill
            if check is not None:
                cxp, cyp = x + 0.5, y + 0.5
                if min(seg_dist(cxp, cyp, *p1, *p2), seg_dist(cxp, cyp, *p2, *p3)) <= stroke:
                    color = check
            row.append(color)
        for x, color in enumerate(row):
            if color:
                img.put(color, (x, y))
    return img


def _draw_rounded_rect(canvas, x1, y1, x2, y2, r, **kwargs):
    points = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
        x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


class Tooltip:
    """Lightweight hover tooltip."""

    def __init__(self, widget, text: str, delay_ms: int = 450):
        self.widget = widget
        self.text = text
        self.delay_ms = delay_ms
        self._after_id = None
        self._tip = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _event=None):
        self._cancel()
        self._after_id = self.widget.after(self.delay_ms, self._show)

    def _cancel(self):
        if self._after_id:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _show(self):
        if self._tip or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + S(4)
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + S(6)
            tip = tk.Toplevel(self.widget)
            tip.wm_overrideredirect(True)
            tip.configure(bg=PALETTE["border_strong"])
            tk.Label(
                tip,
                text=self.text,
                bg=PALETTE["elevated"],
                fg=PALETTE["text"],
                font=FONTS.get("small"),
                padx=S(8),
                pady=S(4),
                justify=tk.LEFT,
            ).pack(padx=1, pady=1)
            tip.wm_geometry(f"+{x}+{y}")
            self._tip = tip
        except Exception:
            self._tip = None

    def _hide(self, _event=None):
        self._cancel()
        if self._tip is not None:
            try:
                self._tip.destroy()
            except Exception:
                pass
            self._tip = None


class ModernText(tk.Frame):
    """A flat, themed multi-line text box with a thin scrollbar. The tk.Text is `.text`."""

    def __init__(
        self,
        parent,
        *,
        height: int = 6,
        mono: bool = False,
        readonly: bool = False,
        console: bool = False,
        font=None,
        wrap=tk.WORD,
    ):
        P = PALETTE
        bg = P["console"] if console else P["input"]
        super().__init__(
            parent,
            bg=bg,
            highlightthickness=1,
            highlightbackground=P["border"] if console else P["border_strong"],
            highlightcolor=P["border_strong"],
        )
        self._idle_border = P["border"] if console else P["border_strong"]
        self.text = tk.Text(
            self,
            wrap=wrap,
            height=height,
            bg=bg,
            fg=P["text"],
            insertbackground=P["text"],
            selectbackground=P["selection"],
            selectforeground="#ffffff",
            inactiveselectbackground=P["selection"],
            relief=tk.FLAT,
            borderwidth=0,
            highlightthickness=0,
            padx=S(10),
            pady=S(7),
            font=font or (FONTS["mono"] if (mono or console) else FONTS["ui"]),
            undo=not readonly,
            spacing1=S(1),
            spacing3=S(1),
        )
        sb_style = "Console.Vertical.TScrollbar" if console else "Input.Vertical.TScrollbar"
        self.vsb = ttk.Scrollbar(self, orient=tk.VERTICAL, command=self.text.yview, style=sb_style)
        self.text.configure(yscrollcommand=self.vsb.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        self.vsb.grid(row=0, column=1, sticky="ns", padx=(0, S(3)), pady=S(3))
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        if readonly:
            self.text.configure(state=tk.DISABLED)
        else:
            self.text.bind("<FocusIn>", lambda _e: self.configure(highlightbackground=P["accent"]), add="+")
            self.text.bind("<FocusOut>", lambda _e: self.configure(highlightbackground=self._idle_border), add="+")


def make_card(parent, title: str | None = None, subtitle: str | None = None, padding: int | None = None):
    """Create a bordered surface card. Returns the card; put content in `card.body`,
    header buttons/badges in `card.actions`."""
    P = PALETTE
    pad = S(15) if padding is None else padding
    card = tk.Frame(
        parent,
        bg=P["surface"],
        highlightthickness=1,
        highlightbackground=P["border"],
        highlightcolor=P["border"],
    )
    card.actions = None
    if title:
        head = ttk.Frame(card)
        head.pack(fill=tk.X, padx=pad, pady=(pad, 0))
        left = ttk.Frame(head)
        left.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Label(left, text=title, style="CardTitle.TLabel").pack(anchor="w")
        if subtitle:
            ttk.Label(left, text=subtitle, style="Muted.TLabel").pack(anchor="w", pady=(S(2), 0))
        card.actions = ttk.Frame(head)
        card.actions.pack(side=tk.RIGHT, anchor="n")
    card.body = ttk.Frame(card)
    card.body.pack(fill=tk.BOTH, expand=True, padx=pad, pady=(S(10) if title else pad, pad))
    return card


class ScrollFrame(ttk.Frame):
    """Vertically scrollable container. Put children in `.inner`."""

    def __init__(self, parent):
        super().__init__(parent, style="App.TFrame")
        self.canvas = tk.Canvas(self, bg=PALETTE["bg"], highlightthickness=0, bd=0)
        self.vsb = ttk.Scrollbar(self, orient=tk.VERTICAL, command=self.canvas.yview, style="App.Vertical.TScrollbar")
        self.inner = ttk.Frame(self.canvas, style="App.TFrame")
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.vsb.pack(side=tk.RIGHT, fill=tk.Y, padx=(S(6), 0))
        self.inner.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind(
            "<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width - S(2))
        )
        self.bind_all("<MouseWheel>", self._on_wheel, add="+")
        self.bind_all("<Button-4>", self._on_wheel, add="+")
        self.bind_all("<Button-5>", self._on_wheel, add="+")

    def _on_wheel(self, event):
        try:
            if not self.winfo_ismapped():
                return
            widget = self.winfo_containing(event.x_root, event.y_root)
        except Exception:
            return
        if getattr(event, "num", None) == 4:
            step = -1
        elif getattr(event, "num", None) == 5:
            step = 1
        else:
            step = -1 if event.delta > 0 else 1
            step *= max(1, abs(event.delta) // 120)
        node = widget
        while node is not None:
            if isinstance(node, (ttk.Treeview, tk.Listbox)):
                return  # let scrollable children handle their own wheel
            if isinstance(node, tk.Text):
                # A text box scrolls itself while it can; at its top / bottom (or when it all fits)
                # the wheel moves the page, so a page full of text boxes can still be scrolled.
                try:
                    first, last = node.yview()
                except Exception:
                    return
                if (step < 0 and first > 0.0) or (step > 0 and last < 1.0):
                    return
            if node is self:
                break
            node = getattr(node, "master", None)
        if node is not self:
            return
        first, last = self.canvas.yview()
        if first <= 0.0 and last >= 1.0:
            return
        self.canvas.yview_scroll(step * 3, "units")
