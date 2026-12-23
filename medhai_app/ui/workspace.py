"""Applications page: JD input, live log and the generate/send pipeline."""

from __future__ import annotations

import os
import re
import threading
import time
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from tkinter import messagebox, ttk

from medhai_app.ai import process_jd_single_shot_ai
from medhai_app.emailer import SmtpConnectionPool, send_email_with_attachment
from medhai_app.history import (
    _default_sender_for_emp_type,
    append_sent_history,
    find_previous_submission,
)
from medhai_app.linkedin import analyze_text, generate_linkedin_messages
from medhai_app.providers import AI_PROVIDERS
from medhai_app.resume import (
    apply_surgical_edits_to_resume_copy,
    convert_docx_to_pdf_fast,
    detect_resume_true_years,
    get_cached_resume_data,
)
from medhai_app.textutil import extract_emails_regex, recruiter_emails, split_batch_jds
from medhai_app.ui.theme import FONTS, PALETTE, ModernText, S, Tooltip, make_card

# ================= Batch Pipeline Helpers =================

PREFETCH_WORKERS = 2  # JDs prepared in parallel ahead of the one being sent
_PDF_CONVERT_LOCK = threading.Lock()


class _TaskCancelled(Exception):
    """Raised inside a background preparation when the user pressed Stop."""


class _TaskLog:
    """
    Buffers a JD's log lines while it is prepared in the background, then replays them (and
    streams new ones live) once that JD becomes the current one, so the log stays in order.
    """

    def __init__(self, app):
        self._app = app
        self._lock = threading.Lock()
        self._buffer: list[str] = []
        self._status: str | None = None
        self._live = False

    def log(self, message: str) -> None:
        with self._lock:
            if not self._live:
                self._buffer.append(message)
                return
            self._app._log(message)

    def status(self, text: str) -> None:
        with self._lock:
            self._status = text
            if self._live:
                self._app._set_step_status(text)

    def go_live(self) -> None:
        with self._lock:
            self._live = True
            for message in self._buffer:
                self._app._log(message)
            self._buffer.clear()
            if self._status:
                self._app._set_step_status(self._status)


class WorkspaceMixin:
    """Applications page and batch pipeline."""

    def _build_jd_card(self, parent, column: int, title: str, badge: str, prefix: str) -> dict:
        card = make_card(parent, title=title)
        card.grid(row=0, column=column, sticky="nsew", padx=(0, S(8)) if column == 0 else (S(8), 0))
        ttk.Label(card.actions, text=badge, style="Badge.TLabel").pack(side=tk.RIGHT)

        body = card.body
        body.columnconfigure(1, weight=1)

        ttk.Label(body, text="Send from", style="Field.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, S(12)), pady=S(4)
        )
        sender_var = tk.StringVar()
        sender_combo = ttk.Combobox(body, textvariable=sender_var, state="readonly")
        sender_combo.grid(row=0, column=1, columnspan=2, sticky="ew", pady=S(4))

        ttk.Label(body, text="Resume", style="Field.TLabel").grid(
            row=1, column=0, sticky="w", padx=(0, S(12)), pady=S(4)
        )
        resume_key = f"{prefix}_resume_path"
        resume_var = tk.StringVar(value=self.config.get(resume_key, ""))
        ttk.Entry(body, textvariable=resume_var).grid(row=1, column=1, sticky="ew", pady=S(4))
        ttk.Button(
            body,
            text="Browse…",
            style="Small.TButton",
            command=lambda: self._browse_resume(resume_var, resume_key),
        ).grid(row=1, column=2, sticky="e", padx=(S(8), 0), pady=S(4))

        ttk.Label(body, text="Note to AI", style="Field.TLabel").grid(
            row=2, column=0, sticky="w", padx=(0, S(12)), pady=S(4)
        )
        note_var = tk.StringVar()
        note_entry = ttk.Entry(body, textvariable=note_var)
        note_entry.grid(row=2, column=1, columnspan=2, sticky="ew", pady=S(4))
        Tooltip(note_entry, "Optional extra instruction for this batch, e.g. “emphasise Kafka and AWS”.")

        opts = ttk.Frame(body)
        opts.grid(row=3, column=0, columnspan=3, sticky="w", pady=(S(8), S(6)))
        tailor_var = tk.BooleanVar(value=self.config.get(f"tailor_{prefix}_resume", False))
        pdf_var = tk.BooleanVar(value=self.config.get(f"convert_{prefix}_pdf", False))
        sig_var = tk.BooleanVar(value=self.config.get(f"append_{prefix}_sig", True))
        tailor_cb = ttk.Checkbutton(opts, text="Tailor resume", variable=tailor_var)
        tailor_cb.pack(side=tk.LEFT, padx=(0, S(18)))
        Tooltip(tailor_cb, "Edit skills & bullet points in a copy of your .docx resume to match the JD.\n"
                           "Years of experience, titles, clients and dates stay locked.")
        ttk.Checkbutton(opts, text="Attach as PDF", variable=pdf_var).pack(side=tk.LEFT, padx=(0, S(18)))
        ttk.Checkbutton(opts, text="Append signature", variable=sig_var).pack(side=tk.LEFT)

        jd_head = ttk.Frame(body)
        jd_head.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(S(6), S(4)))
        ttk.Label(jd_head, text="Job description(s)", style="Field.TLabel").pack(side=tk.LEFT)
        linked_in_btn = ttk.Button(
            jd_head,
            text="LinkedIn…",
            style="SmallAccent.TButton",
            command=lambda: self._linkedin_from_jd_box(
                jd_box.text, resume_var.get(), prefix,
                engagement="C2C (Corp-to-Corp) contract" if prefix == "c2c" else "Full-time / W2",
            ),
        )
        linked_in_btn.pack(side=tk.RIGHT, padx=(S(8), 0))
        Tooltip(linked_in_btn, "Write a LinkedIn comment, DM or connection note for this JD or LinkedIn post.\n"
                               "Uses the selected text, or every JD in this box.")
        ttk.Label(jd_head, text="Separate multiple JDs with a line of ===", style="FieldHint.TLabel").pack(
            side=tk.RIGHT
        )

        jd_box = ModernText(body, height=4, mono=True)
        jd_box.grid(row=5, column=0, columnspan=3, sticky="nsew")
        body.rowconfigure(5, weight=1)

        return {
            "sender_var": sender_var,
            "sender_combo": sender_combo,
            "resume_var": resume_var,
            "note_var": note_var,
            "tailor_var": tailor_var,
            "pdf_var": pdf_var,
            "sig_var": sig_var,
            "jd_text": jd_box.text,
        }

    def _build_workspace_tab(self, parent: ttk.Frame) -> None:
        actions = self._page_header(
            parent,
            "Applications",
            "Paste job descriptions, tailor with AI, review and send.",
        )

        # ---- Engine selector (header) ----
        ttk.Label(actions, text="Provider", style="AppMuted.TLabel").pack(side=tk.LEFT, padx=(0, S(6)))
        self.provider_var = tk.StringVar(value=self.config.get("ai_provider", "Google Gemini"))
        self.ws_provider_combo = ttk.Combobox(
            actions,
            textvariable=self.provider_var,
            values=list(AI_PROVIDERS.keys()),
            state="readonly",
            width=26,
        )
        self.ws_provider_combo.pack(side=tk.LEFT, padx=(0, S(14)))
        self.ws_provider_combo.bind("<<ComboboxSelected>>", self._on_provider_changed)

        ttk.Label(actions, text="Model", style="AppMuted.TLabel").pack(side=tk.LEFT, padx=(0, S(6)))
        self.model_var = tk.StringVar(
            value=self.config.get("provider_models", {}).get(self.provider_var.get(), "gemini-3.8-flash")
        )
        self.ws_model_combo = ttk.Combobox(actions, textvariable=self.model_var, width=28)
        self.ws_model_combo.pack(side=tk.LEFT)
        for seq in ("<<ComboboxSelected>>", "<Return>", "<FocusOut>"):
            self.ws_model_combo.bind(seq, self._on_model_changed)
        refresh_btn = ttk.Button(
            actions, text="↻", width=3, style="Ghost.TButton", command=self._fetch_live_models_clicked
        )
        refresh_btn.pack(side=tk.LEFT, padx=(S(6), 0))
        Tooltip(refresh_btn, "Fetch the live model list for this provider")

        self.cross_fallback_var = tk.BooleanVar(value=self.config.get("cross_provider_fallback", True))

        # ---- Resizable split: inputs on top, run console below ----
        self.workspace_paned = ttk.PanedWindow(parent, orient=tk.VERTICAL)
        self.workspace_paned.pack(fill=tk.BOTH, expand=True)

        self.top_inputs_container = ttk.Frame(self.workspace_paned, style="App.TFrame")
        self.workspace_paned.add(self.top_inputs_container, weight=1)

        columns_frame = ttk.Frame(self.top_inputs_container, style="App.TFrame")
        columns_frame.pack(fill=tk.BOTH, expand=True)
        columns_frame.columnconfigure(0, weight=1, uniform="jd")
        columns_frame.columnconfigure(1, weight=1, uniform="jd")
        columns_frame.rowconfigure(0, weight=1)

        c2c = self._build_jd_card(columns_frame, 0, "Contract role", "C2C", "c2c")
        self.c2c_sender_choice_var = c2c["sender_var"]
        self.c2c_sender_combo = c2c["sender_combo"]
        self.c2c_resume_var = c2c["resume_var"]
        self.c2c_note_var = c2c["note_var"]
        self.tailor_c2c_var = c2c["tailor_var"]
        self.convert_c2c_pdf_var = c2c["pdf_var"]
        self.append_c2c_sig_var = c2c["sig_var"]
        self.c2c_jd_text = c2c["jd_text"]

        w2 = self._build_jd_card(columns_frame, 1, "Full-time role", "W2 / FT", "w2")
        self.w2_sender_choice_var = w2["sender_var"]
        self.w2_sender_combo = w2["sender_combo"]
        self.w2_resume_var = w2["resume_var"]
        self.w2_note_var = w2["note_var"]
        self.tailor_w2_var = w2["tailor_var"]
        self.convert_w2_pdf_var = w2["pdf_var"]
        self.append_w2_sig_var = w2["sig_var"]
        self.w2_jd_text = w2["jd_text"]

        # ---- Run panel ----
        self.bottom_monitor_container = ttk.Frame(self.workspace_paned, style="App.TFrame")
        self.workspace_paned.add(self.bottom_monitor_container, weight=1)

        run_card = make_card(self.bottom_monitor_container)
        run_card.pack(fill=tk.BOTH, expand=True)
        body = run_card.body

        top = ttk.Frame(body)
        top.pack(fill=tk.X)

        self.big_timer_var = tk.StringVar(value="00.0s")
        self.big_timer_label = tk.Label(
            top,
            textvariable=self.big_timer_var,
            font=FONTS["timer"],
            fg=PALETTE["accent_text"],
            bg=PALETTE["surface"],
        )
        self.big_timer_label.pack(side=tk.LEFT, padx=(0, S(16)))

        # Buttons are packed (right side) before the status column so they never get squeezed.
        self.submit_btn = ttk.Button(
            top, text="Generate & send", style="Accent.TButton", command=self._on_submit
        )
        self.submit_btn.pack(side=tk.RIGHT)
        Tooltip(self.submit_btn, "Ctrl+Enter")
        self.cancel_btn = ttk.Button(
            top, text="Stop", style="Danger.TButton", command=self._on_cancel, state=tk.DISABLED
        )
        self.cancel_btn.pack(side=tk.RIGHT, padx=(0, S(8)))
        self.toggle_inputs_btn = ttk.Button(
            top, text="Expand log", style="CardGhost.TButton", command=self._toggle_maximize_live_view
        )
        self.toggle_inputs_btn.pack(side=tk.RIGHT, padx=(0, S(8)))
        popout_btn = ttk.Button(
            top, text="Pop out", style="CardGhost.TButton", command=self._open_popout_monitor
        )
        popout_btn.pack(side=tk.RIGHT, padx=(0, S(8)))
        Tooltip(popout_btn, "Open the live log in its own window (e.g. on a second monitor)")

        status_col = ttk.Frame(top)
        status_col.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, S(16)))
        self.status_label_var = tk.StringVar(value="Ready — paste a job description and press Generate")
        self.status_banner_label = ttk.Label(status_col, textvariable=self.status_label_var, style="Status.TLabel")
        self.status_banner_label.pack(anchor="w", fill=tk.X)
        self.status_banner_label.bind(
            "<Configure>", lambda e: self.status_banner_label.configure(wraplength=max(S(120), e.width))
        )
        self.progress_bar = ttk.Progressbar(
            status_col, mode="determinate", value=0, style="Accent.Horizontal.TProgressbar"
        )
        self.progress_bar.pack(fill=tk.X, pady=(S(6), 0))

        ttk.Separator(body).pack(fill=tk.X, pady=S(10))

        opts = ttk.Frame(body)
        opts.pack(fill=tk.X)
        self.dry_run_var = tk.BooleanVar(value=self.config.get("dry_run", False))
        self.review_popup_var = tk.BooleanVar(value=self.config.get("review_before_send", False))
        self.dup_guard_var = tk.BooleanVar(value=self.config.get("duplicate_guard", True))
        ttk.Checkbutton(opts, text="Preview only (dry run)", variable=self.dry_run_var).pack(
            side=tk.LEFT, padx=(0, S(18))
        )
        ttk.Checkbutton(opts, text="Review before sending", variable=self.review_popup_var).pack(
            side=tk.LEFT, padx=(0, S(18))
        )
        ttk.Checkbutton(opts, text="Warn on duplicate recruiter", variable=self.dup_guard_var).pack(
            side=tk.LEFT, padx=(0, S(18))
        )
        fallback_cb = ttk.Checkbutton(opts, text="Provider failover", variable=self.cross_fallback_var)
        fallback_cb.pack(side=tk.LEFT)
        Tooltip(fallback_cb, "If the selected provider fails, try other providers that have an API key saved")
        self.dry_run_var.trace_add("write", lambda *_: self._update_run_mode_ui())

        ttk.Button(opts, text="A+", width=3, style="SmallGhost.TButton",
                   command=lambda: self._adjust_log_font(1)).pack(side=tk.RIGHT)
        ttk.Button(opts, text="A−", width=3, style="SmallGhost.TButton",
                   command=lambda: self._adjust_log_font(-1)).pack(side=tk.RIGHT, padx=(0, S(4)))
        ttk.Button(opts, text="Clear log", style="SmallGhost.TButton",
                   command=self._clear_log_box).pack(side=tk.RIGHT, padx=(0, S(8)))
        ttk.Button(opts, text="Clear JDs", style="SmallGhost.TButton",
                   command=self._clear_jds).pack(side=tk.RIGHT, padx=(0, S(6)))

        console = ModernText(body, height=6, console=True, readonly=True)
        console.pack(fill=tk.BOTH, expand=True, pady=(S(10), 0))
        self.log_box = console.text
        self._configure_log_tags(self.log_box)

    def _configure_log_tags(self, text_widget: tk.Text) -> None:
        f_sz = self._log_font_size
        mono = FONTS.get("mono_family", "Consolas")
        text_widget.configure(font=(mono, f_sz))
        text_widget.tag_configure("header", foreground="#a5b4fc", font=(mono, f_sz, "bold"))
        text_widget.tag_configure("success", foreground="#34d399", font=(mono, f_sz, "bold"))
        text_widget.tag_configure("step", foreground="#fcd34d", font=(mono, f_sz))
        text_widget.tag_configure("skill_edit", foreground="#c4b5fd", font=(mono, f_sz))
        text_widget.tag_configure("warn", foreground="#fb923c", font=(mono, f_sz, "bold"))
        text_widget.tag_configure("error", foreground="#f87171", font=(mono, f_sz, "bold"))
        text_widget.tag_configure("normal", foreground="#cbd5e1", font=(mono, f_sz))

    def _classify_log_tag(self, message: str) -> str:
        s = message.strip()
        if s.startswith("===") or s.startswith("---") or s.startswith("⚡") or s.startswith("▶"):
            return "header"
        if "✅" in s or "🏁" in s:
            return "success"
        if "❌" in s or "🛑" in s or "ERROR:" in s:
            return "error"
        if "⚠️" in s or "⏭" in s:
            return "warn"
        if "Step 1/4" in s or "Step 2/4" in s or "Step 3/4" in s or "Step 4/4" in s:
            return "step"
        if "[ADDED POINT]" in s or "[UPDATED SKILL/POINT]" in s or "->" in s:
            return "skill_edit"
        return "normal"

    def _adjust_log_font(self, delta: int) -> None:
        self._log_font_size = max(8, min(18, self._log_font_size + delta))
        self._configure_log_tags(self.log_box)
        if self._popout_log_box is not None and self._popout_log_box.winfo_exists():
            self._configure_log_tags(self._popout_log_box)

    def _clear_log_box(self) -> None:
        self.log_box.configure(state=tk.NORMAL)
        self.log_box.delete("1.0", tk.END)
        self.log_box.configure(state=tk.DISABLED)
        if self._popout_log_box is not None and self._popout_log_box.winfo_exists():
            self._popout_log_box.configure(state=tk.NORMAL)
            self._popout_log_box.delete("1.0", tk.END)
            self._popout_log_box.configure(state=tk.DISABLED)

    def _toggle_maximize_live_view(self) -> None:
        try:
            if not self._inputs_collapsed:
                self.workspace_paned.forget(self.top_inputs_container)
                self._inputs_collapsed = True
                self.toggle_inputs_btn.configure(text="Show inputs")
            else:
                self.workspace_paned.insert(0, self.top_inputs_container, weight=1)
                self._inputs_collapsed = False
                self.toggle_inputs_btn.configure(text="Expand log")
        except Exception:
            pass

    def _open_popout_monitor(self) -> None:
        if self._popout_log_win is not None and self._popout_log_win.winfo_exists():
            self._popout_log_win.lift()
            self._popout_log_win.focus_force()
            return

        P = PALETTE
        win = self._themed_toplevel("MedhAI — Live monitor", 1080, 760)
        self._popout_log_win = win

        frame = ttk.Frame(win, style="App.TFrame", padding=S(18))
        frame.pack(fill=tk.BOTH, expand=True)

        card = make_card(frame)
        card.pack(fill=tk.BOTH, expand=True)
        top = ttk.Frame(card.body)
        top.pack(fill=tk.X, pady=(0, S(12)))
        tk.Label(
            top, textvariable=self.big_timer_var, font=FONTS["timer"], fg=P["accent_text"], bg=P["surface"]
        ).pack(side=tk.LEFT, padx=(0, S(18)))
        ttk.Label(top, textvariable=self.status_label_var, style="Status.TLabel").pack(
            side=tk.LEFT, fill=tk.X, expand=True
        )

        console = ModernText(card.body, console=True)
        console.pack(fill=tk.BOTH, expand=True)
        pop_box = console.text
        self._configure_log_tags(pop_box)

        existing_text = self.log_box.get("1.0", tk.END)
        if existing_text.strip():
            for line in existing_text.splitlines():
                pop_box.insert(tk.END, line + "\n", self._classify_log_tag(line))
            pop_box.see(tk.END)
        pop_box.configure(state=tk.DISABLED)
        self._popout_log_box = pop_box

    def _clear_jds(self) -> None:
        self.c2c_jd_text.delete("1.0", tk.END)
        self.w2_jd_text.delete("1.0", tk.END)
        self.c2c_note_var.set("")
        self.w2_note_var.set("")

    def _log(self, message: str) -> None:
        def _append():
            tag = self._classify_log_tag(message)
            self.log_box.configure(state=tk.NORMAL)
            self.log_box.insert(tk.END, message + "\n", tag)
            self.log_box.see(tk.END)
            self.log_box.configure(state=tk.DISABLED)

            if self._popout_log_box is not None and self._popout_log_box.winfo_exists():
                self._popout_log_box.configure(state=tk.NORMAL)
                self._popout_log_box.insert(tk.END, message + "\n", tag)
                self._popout_log_box.see(tk.END)
                self._popout_log_box.configure(state=tk.DISABLED)

        self.root.after(0, _append)

    def _set_step_status(self, step_text: str) -> None:
        self._current_step_text = step_text

    def _tick_timer(self) -> None:
        if not self._is_running:
            return
        elapsed = time.perf_counter() - self._run_start_time
        self.big_timer_var.set(f"{elapsed:04.1f}s")
        self.status_label_var.set(self._current_step_text)
        self.root.after(150, self._tick_timer)

    def _on_cancel(self) -> None:
        self._cancel_requested = True
        self._log("🛑 Stop requested — finishing current network call and halting...")
        self._current_step_text = "Stopping after the current step…"
        self.status_label_var.set(self._current_step_text)

    def _ask_yes_no_main_thread(self, title: str, prompt: str) -> bool:
        result_holder = {"ans": False}
        done_event = threading.Event()

        def _show():
            result_holder["ans"] = messagebox.askyesno(title, prompt, parent=self.root)
            done_event.set()

        self.root.after(0, _show)
        done_event.wait()
        return result_holder["ans"]

    def _show_quick_edit_popup_main_thread(
        self,
        emp_type: str,
        sender_email: str,
        recipient_email: str,
        subject: str,
        body: str,
        attachment_path: str,
        applied_edits: list[dict],
    ) -> dict | None:
        result_holder = {"data": None}
        done_event = threading.Event()

        def _open_modal():
            dry = bool(self.config.get("dry_run"))
            win = self._themed_toplevel(f"Review email — {emp_type}", 860, 760, modal=True)
            frm = ttk.Frame(win, style="App.TFrame", padding=S(20))
            frm.pack(fill=tk.BOTH, expand=True)

            ttk.Label(frm, text="Review before sending", style="PageTitle.TLabel").pack(anchor="w")
            ttk.Label(
                frm,
                text=f"{emp_type}   ·   From {sender_email or '(not configured)'}   ·   "
                f"{os.path.basename(attachment_path)} ({len(applied_edits)} resume edit(s))",
                style="PageSub.TLabel",
            ).pack(anchor="w", pady=(S(4), S(14)))

            btn_bar = ttk.Frame(frm, style="App.TFrame")
            btn_bar.pack(side=tk.BOTTOM, fill=tk.X, pady=(S(14), 0))

            card = make_card(frm)
            card.pack(fill=tk.BOTH, expand=True)
            b = card.body
            b.columnconfigure(1, weight=1)

            ttk.Label(b, text="To", style="Field.TLabel").grid(row=0, column=0, sticky="w", padx=(0, S(14)), pady=S(5))
            rec_var = tk.StringVar(value=recipient_email)
            ttk.Entry(b, textvariable=rec_var).grid(row=0, column=1, sticky="ew", pady=S(5))
            ttk.Label(b, text="Subject", style="Field.TLabel").grid(
                row=1, column=0, sticky="w", padx=(0, S(14)), pady=S(5)
            )
            sub_var = tk.StringVar(value=subject)
            ttk.Entry(b, textvariable=sub_var).grid(row=1, column=1, sticky="ew", pady=S(5))

            ttk.Label(b, text="Message", style="Field.TLabel").grid(row=2, column=0, columnspan=2, sticky="w", pady=(S(10), S(4)))
            body_box = ModernText(b, height=14)
            body_box.grid(row=3, column=0, columnspan=2, sticky="nsew")
            body_box.text.insert("1.0", body)
            b.rowconfigure(3, weight=3)

            if applied_edits:
                ttk.Label(b, text=f"Resume changes ({len(applied_edits)})", style="Field.TLabel").grid(
                    row=4, column=0, columnspan=2, sticky="w", pady=(S(12), S(4))
                )
                edits_box = ModernText(b, height=5, font=FONTS["mono_small"])
                edits_box.grid(row=5, column=0, columnspan=2, sticky="nsew")
                lines = []
                for i, e in enumerate(applied_edits, 1):
                    lines.append(f"{i}. [{e.get('action', 'EDIT')}] {e.get('replacement_text', '')}")
                edits_box.text.insert("1.0", "\n".join(lines))
                edits_box.text.configure(state=tk.DISABLED)
                b.rowconfigure(5, weight=1)

            def _approve():
                result_holder["data"] = {
                    "recipient_email": rec_var.get().strip(),
                    "subject": sub_var.get().strip(),
                    "body": body_box.text.get("1.0", tk.END).strip(),
                }
                win.destroy()
                done_event.set()

            def _skip():
                result_holder["data"] = None
                win.destroy()
                done_event.set()

            win.protocol("WM_DELETE_WINDOW", _skip)
            ttk.Button(btn_bar, text="Skip this JD", style="Ghost.TButton", command=_skip).pack(side=tk.LEFT)
            ttk.Button(
                btn_bar,
                text="Approve" if dry else "Approve & send",
                style="Accent.TButton",
                command=_approve,
            ).pack(side=tk.RIGHT)

        self.root.after(0, _open_modal)
        done_event.wait()
        return result_holder["data"]

    def _on_submit(self) -> None:
        self._sync_config_from_ui()

        c2c_raw = self.c2c_jd_text.get("1.0", tk.END).strip()
        w2_raw = self.w2_jd_text.get("1.0", tk.END).strip()

        c2c_jds = split_batch_jds(c2c_raw)
        w2_jds = split_batch_jds(w2_raw)

        if not c2c_jds and not w2_jds:
            messagebox.showwarning(
                "No JD Provided",
                "Please paste at least one Job Description into Input 1 (C2C) or Input 2 (W2/Full-Time).",
            )
            return

        if c2c_jds and (
            not self.config["c2c_resume_path"]
            or not os.path.isfile(self.config["c2c_resume_path"])
        ):
            messagebox.showerror(
                "Missing C2C Resume",
                "Please select a valid Default C2C Resume file in Input 1.",
            )
            return

        if w2_jds and (
            not self.config["w2_resume_path"]
            or not os.path.isfile(self.config["w2_resume_path"])
        ):
            messagebox.showerror(
                "Missing W2 Resume",
                "Please select a valid Default W2 / Full-Time Resume file in Input 2.",
            )
            return

        tasks = []
        if c2c_jds:
            c2c_sender_email, c2c_sender_pass = self._resolve_sender_credentials(
                self.c2c_sender_choice_var.get(), "C2C"
            )
            for idx, jd_item in enumerate(c2c_jds, 1):
                tasks.append(
                    {
                        "emp_type": f"C2C #{idx}" if len(c2c_jds) > 1 else "C2C (Corp-to-Corp)",
                        "jd_text": jd_item,
                        "resume_path": self.config["c2c_resume_path"],
                        "should_tailor": self.tailor_c2c_var.get(),
                        "convert_pdf": self.convert_c2c_pdf_var.get(),
                        "signature_block": (
                            self.config["c2c_signature"]
                            if self.append_c2c_sig_var.get()
                            else ""
                        ),
                        "custom_note": self.c2c_note_var.get().strip(),
                        "sig_prefix": "c2c",
                        "sender_email": c2c_sender_email,
                        "sender_password": c2c_sender_pass,
                    }
                )
        if w2_jds:
            w2_sender_email, w2_sender_pass = self._resolve_sender_credentials(
                self.w2_sender_choice_var.get(), "W2"
            )
            for idx, jd_item in enumerate(w2_jds, 1):
                tasks.append(
                    {
                        "emp_type": f"W2/FT #{idx}" if len(w2_jds) > 1 else "W2 / Full-Time",
                        "jd_text": jd_item,
                        "resume_path": self.config["w2_resume_path"],
                        "should_tailor": self.tailor_w2_var.get(),
                        "convert_pdf": self.convert_w2_pdf_var.get(),
                        "signature_block": (
                            self.config["w2_signature"]
                            if self.append_w2_sig_var.get()
                            else ""
                        ),
                        "custom_note": self.w2_note_var.get().strip(),
                        "sig_prefix": "w2",
                        "sender_email": w2_sender_email,
                        "sender_password": w2_sender_pass,
                    }
                )

        self._cancel_requested = False
        self._is_running = True
        self._run_start_time = time.perf_counter()
        self.submit_btn.configure(state=tk.DISABLED)
        self.cancel_btn.configure(state=tk.NORMAL)
        self.progress_bar.configure(mode="indeterminate")
        self.progress_bar.start(12)
        self._tick_timer()

        threading.Thread(target=self._process_tasks_streaming, args=(tasks,), daemon=True).start()

    def _own_addresses(self) -> set[str]:
        """Every address that is yours, so a pasted signature never becomes the recipient."""
        cfg = self.config
        own = {cfg.get("c2c_sender_email", ""), cfg.get("w2_sender_email", "")}
        own |= {str(a.get("email") or "") for a in cfg.get("extra_gmail_accounts", [])}
        for key in ("c2c_signature", "w2_signature"):
            own |= set(extract_emails_regex(cfg.get(key, "")))
        return own - {""}

    def _prepare_task(self, idx: int, total_tasks: int, task: dict, tlog: "_TaskLog") -> dict:
        """Steps 1-3 for one JD (resume read, AI call, resume edits, PDF). Runs ahead in the background."""
        task_t0 = time.perf_counter()
        emp_type = task["emp_type"]
        jd_text = task["jd_text"]
        resume_path = task["resume_path"]
        should_tailor = task["should_tailor"]
        convert_pdf = task["convert_pdf"]
        custom_note = task["custom_note"]
        sender_email = task["sender_email"]
        signature_block = task["signature_block"]
        active_prov = self.config.get("ai_provider", "Google Gemini")
        active_mod = self.config.get("provider_models", {}).get(active_prov, "")

        # Step 1: Fast Resume Read & Regex Email Scan
        tlog.status(
            f"[{idx}/{total_tasks}] {emp_type}: Step 1/4 — Reading resume & extracting email"
        )
        plain_res, _ = get_cached_resume_data(resume_path)
        true_yrs = detect_resume_true_years(plain_res)
        regex_emails = recruiter_emails(jd_text, self._own_addresses() | {sender_email})
        tlog.log(
            f"  • [{time.perf_counter() - task_t0:.1f}s] Step 1/4: Resume loaded "
            f"(Locked Experience: {true_yrs or 'preserved'} yrs). "
            f"Recruiter email(s) in text: {', '.join(regex_emails) if regex_emails else 'none'}"
        )

        if self._cancel_requested:
            raise _TaskCancelled()

        if not regex_emails:
            # No address in the text (a LinkedIn post, or a JD without a contact). Never let the AI
            # guess one: write the LinkedIn messages that fit instead.
            info = analyze_text(jd_text, sender_email=sender_email)
            tlog.status(f"[{idx}/{total_tasks}] {emp_type}: No email — writing LinkedIn messages")
            tlog.log(
                f"  • [{time.perf_counter() - task_t0:.1f}s] No email address in the text "
                f"({info['kind_label']}). Writing LinkedIn messages instead of an email..."
            )
            li = generate_linkedin_messages(
                self.config, jd_text, plain_res, info["suggested"], extra_note=custom_note,
                signature=self.config.get(f"{task['sig_prefix']}_signature", ""),
                engagement=emp_type.split(" #")[0], log_fn=tlog.log,
            )
            return {"task_t0": task_t0, "linkedin": li}

        # Step 2: Universal Single-Shot AI Call with Auto-Failover
        tlog.status(
            f"[{idx}/{total_tasks}] {emp_type}: Step 2/4 — Calling {active_prov} ({active_mod})"
        )
        tlog.log(
            f"  • [{time.perf_counter() - task_t0:.1f}s] Step 2/4: Calling {active_prov} ({active_mod})..."
        )
        ai_out = process_jd_single_shot_ai(
            config=self.config,
            employment_type=emp_type,
            jd_text=jd_text,
            resume_path=resume_path,
            should_tailor=should_tailor,
            custom_note=custom_note,
            signature_block=signature_block,
            log_fn=tlog.log,
        )
        tlog.log(
            f"  • [{time.perf_counter() - task_t0:.1f}s] Step 2/4: "
            f"[{ai_out['provider_used']} -> {ai_out['model_used']}] generated email & skill plan!"
        )

        if self._cancel_requested:
            raise _TaskCancelled()

        # Step 3: Apply 80%+ JD Skill Additions & Updates + Optional PDF Export
        attachment_to_send = resume_path
        applied_edits = []
        if (should_tailor or custom_note) and ai_out.get("edits"):
            tlog.status(
                f"[{idx}/{total_tasks}] {emp_type}: Step 3/4 — Applying format-locked skill additions & updates"
            )
            attachment_to_send, applied_edits = apply_surgical_edits_to_resume_copy(
                source_resume_path=resume_path,
                employment_type=emp_type,
                edits=ai_out["edits"],
            )
            if applied_edits:
                added_cnt = sum(
                    1 for e in applied_edits if "ADDED" in e.get("action", "")
                )
                upd_cnt = len(applied_edits) - added_cnt
                tlog.log(
                    f"  • [{time.perf_counter() - task_t0:.1f}s] Step 3/4: Applied {len(applied_edits)} skill/point change(s) "
                    f"({added_cnt} new bullet(s) added, {upd_cnt} skill/point line(s) updated — Experience & Format Locked):"
                )
                for e_idx, edit in enumerate(applied_edits, 1):
                    tag = edit.get("action", "EDIT")
                    tlog.log(
                        f"      [{e_idx}] [{tag}] '{edit['original_text']}'\n"
                        f"          -> '{edit['replacement_text']}'"
                    )

        if convert_pdf and attachment_to_send.lower().endswith(".docx"):
            tlog.status(
                f"[{idx}/{total_tasks}] {emp_type}: Step 3/4 — Converting .docx to .pdf"
            )
            with _PDF_CONVERT_LOCK:  # Word/LibreOffice must not run two conversions at once
                attachment_to_send = convert_docx_to_pdf_fast(attachment_to_send)

        return {
            "task_t0": task_t0,
            "regex_emails": regex_emails,
            "ai_out": ai_out,
            "attachment_to_send": attachment_to_send,
            "applied_edits": applied_edits,
        }

    def _process_tasks_streaming(self, tasks: list[dict]) -> None:
        batch_start = time.perf_counter()
        total_tasks = len(tasks)
        delay_sec = float(self.config.get("batch_delay_seconds") or 0)
        active_prov = self.config.get("ai_provider", "Google Gemini")
        active_mod = self.config.get("provider_models", {}).get(active_prov, "")
        all_pws = self._get_all_configured_passwords()
        allow_insecure_tls = bool(self.config.get("allow_insecure_smtp_tls"))
        counts = {"sent": 0, "preview": 0, "failed": 0, "linkedin": 0}
        linkedin_items: list[dict] = []
        linkedin_ctx: dict = {}
        smtp_pool = SmtpConnectionPool()
        # Upcoming JDs are prepared (AI + resume edits) in the background while the current one
        # is reviewed / sent / waits out the batch delay. Emails still go out one at a time, in order.
        prep_pool = ThreadPoolExecutor(max_workers=PREFETCH_WORKERS, thread_name_prefix="medhai-prep")
        loggers = [_TaskLog(self) for _ in tasks]
        futures = [
            prep_pool.submit(self._prepare_task, i + 1, total_tasks, task, loggers[i])
            for i, task in enumerate(tasks)
        ]

        try:
            self._log("=" * 78)
            self._log(
                f"⚡ Starting {total_tasks} application(s) via [{active_prov} -> {active_mod}] "
                "(Skills & Points Only — Experience & Format Locked)..."
            )

            for idx, task in enumerate(tasks, 1):
                if self._cancel_requested:
                    self._log("🛑 Stopped by user.")
                    break

                emp_type = task["emp_type"]
                jd_text = task["jd_text"]
                sender_email = task["sender_email"]
                sender_password = task["sender_password"]

                self._log("-" * 78)
                self._log(
                    f"▶ [{idx}/{total_tasks}] Processing [{emp_type}] (From: {sender_email or 'Not Set'})..."
                )
                loggers[idx - 1].go_live()

                try:
                    prep = futures[idx - 1].result()
                    task_t0 = prep["task_t0"]
                    if prep.get("linkedin"):
                        li = prep["linkedin"]
                        if li.get("assessment"):
                            self._log(f"  🧭 Fit check: {li['assessment']}")
                        for kind, text in li["messages"].items():
                            self._log(f"  💬 LinkedIn {kind.replace('_', ' ')} ({len(text)} chars):\n{text}\n")
                        self._log(
                            f"  ✅ [{time.perf_counter() - task_t0:.1f}s] Nothing emailed: no address in the text. "
                            "LinkedIn messages are ready to copy (opening the LinkedIn writer at the end)."
                        )
                        linkedin_items.append({"text": jd_text, "result": li})
                        linkedin_ctx.setdefault("resume", task["resume_path"])
                        linkedin_ctx.setdefault("sig_prefix", task["sig_prefix"])
                        counts["linkedin"] += 1
                        continue
                    regex_emails = prep["regex_emails"]
                    ai_out = prep["ai_out"]
                    attachment_to_send = prep["attachment_to_send"]
                    applied_edits = prep["applied_edits"]

                    if self._cancel_requested:
                        break

                    # Only an address that is literally in the pasted text: never one the AI produced.
                    recipient_email = regex_emails[0] if regex_emails else ""
                    if not recipient_email or "@" not in recipient_email:
                        self._log(
                            f"  ❌ ERROR: No valid recruiter email found in [{emp_type}] JD."
                        )
                        if applied_edits and attachment_to_send:
                            self._log(f"  📎 Tailored resume still saved: {attachment_to_send}")
                        posting = re.search(r"^Posting:\s*(\S+)", jd_text, re.MULTILINE)
                        if posting:
                            self._log(f"  🔗 Apply through the posting instead: {posting.group(1)}")
                        else:
                            self._log("  💡 Add a line like 'Contact: name@company.com' to the JD to send it.")
                        continue

                    subject = ai_out["subject"]
                    body = ai_out["body"]

                    # Duplicate Recruiter Guard
                    if self.config.get("duplicate_guard"):
                        prev = find_previous_submission(recipient_email, self.config)
                        if prev:
                            proceed = self._ask_yes_no_main_thread(
                                "Duplicate Recruiter Email Detected",
                                f"You already emailed {recipient_email} on {prev.get('timestamp')}\n"
                                f"Subject: {prev.get('subject')}\n\n"
                                "Do you still want to send this email?",
                            )
                            if not proceed:
                                self._log(
                                    f"  ⏭ Skipped duplicate recipient: {recipient_email}"
                                )
                                continue

                    # Optional Quick Edit Popup Before Sending
                    if self.config.get("review_before_send"):
                        edited = self._show_quick_edit_popup_main_thread(
                            emp_type=emp_type,
                            sender_email=sender_email,
                            recipient_email=recipient_email,
                            subject=subject,
                            body=body,
                            attachment_path=attachment_to_send,
                            applied_edits=applied_edits,
                        )
                        if edited is None:
                            self._log(f"  ⏭ Skipped [{emp_type}] via Quick Edit popup.")
                            continue
                        recipient_email = edited["recipient_email"]
                        subject = edited["subject"]
                        body = edited["body"]

                    self._log(f"  • From Email : {sender_email or '(Not Configured)'}")
                    self._log(f"  • To Email   : {recipient_email}")
                    self._log(f"  • Attachment : {os.path.basename(attachment_to_send)}")
                    self._log(f"  • Subject    : {subject}")
                    self._log(f"  • Body:\n{body}\n")

                    # Step 4: Send via Direct SMTP (and log to CSV History with preserved JD text)
                    if self.config.get("dry_run"):
                        self._log(
                            f"  ✅ [{time.perf_counter() - task_t0:.1f}s] [DRY RUN] Ready (not sent): {sender_email} -> {recipient_email}"
                        )
                        append_sent_history(
                            {
                                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                                "emp_type": f"{emp_type} [DRY RUN]",
                                "sender_email": sender_email or _default_sender_for_emp_type(emp_type, self.config),
                                "recipient_email": recipient_email,
                                "subject": subject,
                                "attachment_name": os.path.basename(attachment_to_send),
                                "edits_count": str(len(applied_edits)),
                                "message_id": "",
                                "jd_text": jd_text,
                            },
                            self.config,
                        )
                        counts["preview"] += 1
                        self.root.after(0, self._refresh_history_table)
                    else:
                        if not sender_email or not sender_password:
                            raise ValueError(
                                f"Sender Email or App Password for [{emp_type}] is missing under AI & Settings."
                            )
                        self._set_step_status(
                            f"[{idx}/{total_tasks}] {emp_type}: Step 4/4 — Sending email to {recipient_email}"
                        )
                        send_t0 = time.perf_counter()
                        msg_id = send_email_with_attachment(
                            smtp_server=self.config["smtp_server"],
                            smtp_port=int(self.config["smtp_port"] or 587),
                            sender_email=sender_email,
                            sender_password=sender_password,
                            recipient_email=recipient_email,
                            subject=subject,
                            body=body,
                            attachment_path=attachment_to_send,
                            log_fn=self._log,
                            fallback_passwords=all_pws,
                            on_password_healed=self._heal_password_for_email,
                            allow_insecure_tls=allow_insecure_tls,
                            smtp_pool=smtp_pool,
                        )
                        counts["sent"] += 1
                        send_dt = time.perf_counter() - send_t0
                        total_task_dt = time.perf_counter() - task_t0
                        self._log(
                            f"  ✅ Sent [{emp_type}] email to {recipient_email} in {send_dt:.1f}s "
                            f"(Total JD time: {total_task_dt:.1f}s)!"
                        )

                        append_sent_history(
                            {
                                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                                "emp_type": emp_type,
                                "sender_email": sender_email,
                                "recipient_email": recipient_email,
                                "subject": subject,
                                "attachment_name": os.path.basename(attachment_to_send),
                                "edits_count": str(len(applied_edits)),
                                "message_id": msg_id,
                                "jd_text": jd_text,
                            },
                            self.config,
                        )
                        self.root.after(0, self._refresh_history_table)

                        if idx < total_tasks and delay_sec > 0 and not self._cancel_requested:
                            self._set_step_status(
                                f"Waiting {delay_sec:.0f}s before next JD..."
                            )
                            wait_until = time.perf_counter() + delay_sec
                            while time.perf_counter() < wait_until and not self._cancel_requested:
                                time.sleep(0.1)

                except _TaskCancelled:
                    break
                except Exception as task_exc:
                    counts["failed"] += 1
                    self._log(f"  ❌ Error on [{emp_type}]: {task_exc}")
                    continue

            total_dt = time.perf_counter() - batch_start
            summary = f"{counts['sent']} sent · {counts['preview']} previewed · {counts['failed']} failed"
            if counts["linkedin"]:
                summary += f" · {counts['linkedin']} LinkedIn-only (no email)"
                self.root.after(0, lambda: self._open_linkedin_writer(
                    linkedin_items, linkedin_ctx.get("resume", ""), sig_prefix=linkedin_ctx.get("sig_prefix", "")))
            if self._cancel_requested:
                self._log(f"🛑 Stopped after {total_dt:.1f}s ({summary}).")
                final_status = f"Stopped — {summary}"
            else:
                self._log(f"🏁 Finished {total_tasks} task(s) in {total_dt:.1f}s ({summary}).")
                final_status = f"Done in {total_dt:.1f}s — {summary}"
            self.root.after(
                0,
                lambda: (
                    self.big_timer_var.set(f"{total_dt:04.1f}s"),
                    self.status_label_var.set(final_status),
                ),
            )

        except Exception as exc:
            self._log(f"❌ Error: {exc}")
            self.root.after(
                0, lambda: self.status_label_var.set("Error — see the log below")
            )
        finally:
            prep_pool.shutdown(wait=False, cancel_futures=True)
            smtp_pool.close_all()
            self._is_running = False
            self.root.after(0, self._reset_action_buttons)

    def _reset_action_buttons(self) -> None:
        self.progress_bar.stop()
        self.progress_bar.configure(mode="determinate", value=0)
        self.submit_btn.configure(state=tk.NORMAL)
        self.cancel_btn.configure(state=tk.DISABLED)
