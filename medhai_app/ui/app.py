"""Main MedhAI window: shell, sidebar navigation and page wiring."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from medhai_app.config import load_config
from medhai_app.ui.theme import (
    FONTS,
    PALETTE,
    S,
    Tooltip,
    _apply_dark_titlebar,
    _draw_rounded_rect,
    _enable_windows_dpi_awareness,
    _make_app_icon,
    apply_modern_theme,
)

from .discovery import DiscoveryMixin
from .history import HistoryMixin
from .linkedin_writer import LinkedInMixin
from .settings import SettingsMixin
from .workspace import WorkspaceMixin


class MedhAIApp(WorkspaceMixin, SettingsMixin, HistoryMixin, DiscoveryMixin, LinkedInMixin):
    """MedhAI desktop interface for multi-provider AI career workflows."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("MedhAI — Intelligent Career Automation")
        apply_modern_theme(self.root)

        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        win_w = min(S(1440), int(screen_w * 0.92))
        win_h = min(S(940), int(screen_h * 0.88))
        pos_x = max(0, (screen_w - win_w) // 2)
        pos_y = max(0, (screen_h - win_h) // 3)
        self.root.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")
        self.root.minsize(min(S(1100), win_w), min(S(700), win_h))
        self._app_icon = _make_app_icon(self.root)
        if self._app_icon is not None:
            try:
                self.root.iconphoto(True, self._app_icon)
            except Exception:
                pass

        self.config = load_config()
        self._cancel_requested = False
        self._is_running = False
        self._run_start_time = 0.0
        self._current_step_text = "Ready"
        self._history_rows_cache = []
        self._active_provider_for_key_entry = self.config.get("ai_provider", "Google Gemini")
        self._log_font_size = 9
        self._inputs_collapsed = False
        self._popout_log_win = None
        self._popout_log_box = None
        self._secret_entries = []
        self._nav_items = []
        self._active_page = 0
        self._pw_badges = {}

        self._build_ui()
        self._refresh_provider_and_model_selectors()
        self._refresh_sender_dropdowns()
        self._refresh_history_table()
        self._update_run_mode_ui()
        _apply_dark_titlebar(self.root)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_close(self) -> None:
        """Closing the window stops a run half way and used to drop unsaved settings."""
        if self._is_running and not messagebox.askyesno(
            "Applications are still running",
            "MedhAI is still writing or sending applications. Close anyway? The remaining ones won't be sent.",
        ):
            return
        self._cancel_requested = True
        try:
            self._sync_config_from_ui()
        except Exception as exc:
            print(f"Warning: could not save settings on exit: {exc}")
        self.root.destroy()

    def _build_ui(self) -> None:
        shell = tk.Frame(self.root, bg=PALETTE["bg"])
        shell.pack(fill=tk.BOTH, expand=True)

        self._build_sidebar(shell)

        content = ttk.Frame(shell, style="App.TFrame")
        content.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.notebook = ttk.Notebook(content, style="Hidden.TNotebook")
        self.notebook.pack(fill=tk.BOTH, expand=True)

        page_pad = (S(24), S(18), S(24), S(16))
        workspace_tab = ttk.Frame(self.notebook, style="App.TFrame", padding=page_pad)
        settings_tab = ttk.Frame(self.notebook, style="App.TFrame", padding=page_pad)
        history_tab = ttk.Frame(self.notebook, style="App.TFrame", padding=page_pad)
        discovery_tab = ttk.Frame(self.notebook, style="App.TFrame", padding=page_pad)
        self.notebook.add(workspace_tab, text="Applications")
        self.notebook.add(settings_tab, text="AI & Settings")
        self.notebook.add(history_tab, text="History & Follow-ups")
        self.notebook.add(discovery_tab, text="Job Discovery")

        self._build_workspace_tab(workspace_tab)
        self._build_settings_tab(settings_tab)
        self._build_history_tab(history_tab)
        self._build_discovery_tab(discovery_tab)

        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        self._set_nav_active(0)

        # Keyboard shortcuts
        self.root.bind_all("<Control-Key-1>", lambda _e: self._select_page(0))
        self.root.bind_all("<Control-Key-2>", lambda _e: self._select_page(1))
        self.root.bind_all("<Control-Key-3>", lambda _e: self._select_page(2))
        self.root.bind_all("<Control-Key-4>", lambda _e: self._select_page(3))
        self.root.bind_all("<F5>", lambda _e: self._disc_start() if self._active_page == 3 else None)
        self.root.bind_all(
            "<Control-Return>", lambda _e: None if self._is_running else self._on_submit()
        )
        self.root.bind_all("<Control-s>", lambda _e: self._save_all_settings())

    def _build_sidebar(self, parent) -> None:
        P = PALETTE
        side = tk.Frame(parent, bg=P["sidebar"], width=S(240))
        side.pack(side=tk.LEFT, fill=tk.Y)
        side.pack_propagate(False)
        tk.Frame(parent, bg=P["border"], width=1).pack(side=tk.LEFT, fill=tk.Y)

        brand = tk.Frame(side, bg=P["sidebar"])
        brand.pack(fill=tk.X, padx=S(20), pady=(S(26), S(30)))
        logo = tk.Canvas(
            brand, width=S(38), height=S(38), bg=P["sidebar"], highlightthickness=0, bd=0
        )
        logo.pack(side=tk.LEFT)
        _draw_rounded_rect(logo, 1, 1, S(38) - 1, S(38) - 1, S(11), fill=P["accent"], outline="")
        logo.create_text(S(19), S(19), text="M", fill="#ffffff", font=FONTS["logo"])
        words = tk.Frame(brand, bg=P["sidebar"])
        words.pack(side=tk.LEFT, padx=(S(12), 0))
        tk.Label(
            words, text="MedhAI", font=FONTS["brand"], fg=P["text"], bg=P["sidebar"]
        ).pack(anchor="w")
        tk.Label(
            words, text="Career automation", font=FONTS["small"], fg=P["text_muted"], bg=P["sidebar"]
        ).pack(anchor="w")

        tk.Label(
            side, text="WORKSPACE", font=FONTS["caption"], fg=P["text_faint"], bg=P["sidebar"]
        ).pack(anchor="w", padx=S(26), pady=(0, S(8)))

        nav_spec = (
            ("✦", "Applications", "Ctrl+1"),
            ("⚙", "AI & Settings", "Ctrl+2"),
            ("◷", "History & Follow-ups", "Ctrl+3"),
            ("⌕", "Job Discovery", "Ctrl+4"),
        )
        for idx, (glyph, label, shortcut) in enumerate(nav_spec):
            item = tk.Frame(side, bg=P["sidebar"], cursor="hand2")
            item.pack(fill=tk.X, padx=S(12), pady=S(2))
            bar = tk.Frame(item, bg=P["sidebar"], width=S(3))
            bar.pack(side=tk.LEFT, fill=tk.Y)
            icon = tk.Label(
                item, text=glyph, font=FONTS["nav_icon"], fg=P["text_muted"], bg=P["sidebar"], width=2
            )
            icon.pack(side=tk.LEFT, padx=(S(10), S(6)), pady=S(9))
            lbl = tk.Label(
                item, text=label, font=FONTS["ui"], fg=P["text_muted"], bg=P["sidebar"], anchor="w"
            )
            lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
            Tooltip(lbl, shortcut)
            for w in (item, bar, icon, lbl):
                w.bind("<Button-1>", lambda _e, i=idx: self._select_page(i))
                w.bind("<Enter>", lambda _e, i=idx: self._hover_nav(i, True))
                w.bind("<Leave>", lambda _e, i=idx: self._hover_nav(i, False))
            self._nav_items.append({"frame": item, "bar": bar, "icon": icon, "label": lbl})

        foot = tk.Frame(
            side, bg=P["surface"], highlightthickness=1, highlightbackground=P["border"]
        )
        foot.pack(side=tk.BOTTOM, fill=tk.X, padx=S(14), pady=S(16))
        inner = tk.Frame(foot, bg=P["surface"])
        inner.pack(fill=tk.X, padx=S(14), pady=S(12))
        tk.Label(
            inner, text="AI ENGINE", font=FONTS["caption"], fg=P["text_faint"], bg=P["surface"]
        ).pack(anchor="w")
        self.engine_status_var = tk.StringVar(value="")
        tk.Label(
            inner,
            textvariable=self.engine_status_var,
            font=FONTS["small"],
            fg=P["text"],
            bg=P["surface"],
            justify=tk.LEFT,
            anchor="w",
            wraplength=S(180),
        ).pack(anchor="w", fill=tk.X, pady=(S(4), S(10)))
        self.mode_status_label = tk.Label(
            inner, text="", font=FONTS["small_bold"], bg=P["surface"], fg=P["success"], anchor="w"
        )
        self.mode_status_label.pack(anchor="w")

    def _hover_nav(self, idx: int, hovering: bool) -> None:
        if idx == self._active_page or idx >= len(self._nav_items):
            return
        color = PALETTE["sidebar_hover"] if hovering else PALETTE["sidebar"]
        item = self._nav_items[idx]
        for key in ("frame", "bar", "icon", "label"):
            item[key].configure(bg=color)

    def _set_nav_active(self, idx: int) -> None:
        P = PALETTE
        self._active_page = idx
        for i, item in enumerate(self._nav_items):
            active = i == idx
            bg = P["sidebar_active"] if active else P["sidebar"]
            for key in ("frame", "icon", "label"):
                item[key].configure(bg=bg)
            item["bar"].configure(bg=P["accent"] if active else bg)
            item["icon"].configure(fg=P["accent_text"] if active else P["text_muted"])
            item["label"].configure(
                fg=P["text"] if active else P["text_muted"],
                font=FONTS["ui_bold"] if active else FONTS["ui"],
            )

    def _select_page(self, idx: int) -> None:
        try:
            self.notebook.select(idx)
        except Exception:
            pass

    def _page_header(self, parent, title: str, subtitle: str = "", subtitle_var=None):
        """Create a page title row and return the right-hand frame for page actions."""
        hdr = ttk.Frame(parent, style="App.TFrame")
        hdr.pack(fill=tk.X, pady=(0, S(14)))
        actions = ttk.Frame(hdr, style="App.TFrame")
        actions.pack(side=tk.RIGHT, anchor="s", padx=(S(20), 0))
        left = ttk.Frame(hdr, style="App.TFrame")
        left.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Label(left, text=title, style="PageTitle.TLabel").pack(anchor="w")
        if subtitle_var is not None:
            ttk.Label(left, textvariable=subtitle_var, style="PageSub.TLabel").pack(anchor="w", pady=(S(2), 0))
        elif subtitle:
            ttk.Label(left, text=subtitle, style="PageSub.TLabel").pack(anchor="w", pady=(S(2), 0))
        return actions

    def _themed_toplevel(self, title: str, width: int, height: int, modal: bool = False) -> tk.Toplevel:
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=PALETTE["bg"])
        w, h = S(width), S(height)
        try:
            self.root.update_idletasks()
            rx, ry = self.root.winfo_rootx(), self.root.winfo_rooty()
            rw, rh = self.root.winfo_width(), self.root.winfo_height()
            x = max(0, rx + (rw - w) // 2)
            y = max(0, ry + (rh - h) // 3)
            win.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:
            win.geometry(f"{w}x{h}")
        if modal:
            win.transient(self.root)
            win.grab_set()
        _apply_dark_titlebar(win)
        return win

    def _update_sidebar_status(self) -> None:
        if not hasattr(self, "engine_status_var") or not hasattr(self, "provider_var"):
            return
        prov = self.provider_var.get()
        short_prov = prov.split(" (")[0]
        mod = self.model_var.get().strip() if hasattr(self, "model_var") else ""
        self.engine_status_var.set(f"{short_prov}\n{mod or 'default model'}")
        if hasattr(self, "dry_run_var") and self.dry_run_var.get():
            self.mode_status_label.configure(text="●  Preview mode (dry run)", fg=PALETTE["warning"])
        else:
            self.mode_status_label.configure(text="●  Live sending", fg=PALETTE["success"])

    def _update_run_mode_ui(self) -> None:
        if hasattr(self, "submit_btn"):
            self.submit_btn.configure(
                text="Generate preview" if self.dry_run_var.get() else "Generate & send"
            )
        self._update_sidebar_status()

    def _on_tab_changed(self, _event=None) -> None:
        try:
            current_tab = self.notebook.index(self.notebook.select())
        except Exception:
            return
        self._set_nav_active(current_tab)
        if current_tab == 2:
            self._refresh_history_table()
        elif current_tab == 3:
            self._disc_refresh_key_status()


def main() -> None:
    _enable_windows_dpi_awareness()
    root_window = tk.Tk()
    MedhAIApp(root_window)
    root_window.mainloop()
