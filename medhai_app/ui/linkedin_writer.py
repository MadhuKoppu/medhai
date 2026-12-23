"""LinkedIn writer window: paste a JD or a LinkedIn post, get a comment, DM and/or connection note."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk

from medhai_app.linkedin import (
    KIND_LABELS,
    KINDS,
    analyze_text,
    generate_linkedin_messages,
    limits_from_config,
)
from medhai_app.resume import detect_resume_true_years, get_cached_resume_data
from medhai_app.textutil import split_batch_jds
from medhai_app.ui.theme import PALETTE, ModernText, S, ScrollFrame, Tooltip, make_card


class LinkedInMixin:
    """The LinkedIn writer, opened from the Applications page and for JDs that have no email."""

    def _linkedin_from_jd_box(
        self, jd_widget: tk.Text, resume_path: str, sig_prefix: str, engagement: str = ""
    ) -> None:
        """Open the writer for the selected text in a JD box, or for every JD in it."""
        try:
            raw = jd_widget.get(tk.SEL_FIRST, tk.SEL_LAST).strip()
        except tk.TclError:
            raw = ""
        if not raw:
            raw = jd_widget.get("1.0", tk.END).strip()
        items = [{"text": jd, "result": None} for jd in split_batch_jds(raw)] or [{"text": "", "result": None}]
        self._open_linkedin_writer(items, resume_path, sig_prefix=sig_prefix, auto_write=bool(raw),
                                   engagement=engagement)

    def _open_linkedin_writer(
        self, items: list[dict], resume_path: str = "", signature: str = "", auto_write: bool = False,
        engagement: str = "", sig_prefix: str = "",
    ) -> None:
        """`sig_prefix` ('c2c' / 'w2') reads that signature when writing, so edits in Settings apply;
        its email, phone and links are added to the messages (see linkedin.add_contact_details)."""
        P = PALETTE
        win = self._themed_toplevel("MedhAI — LinkedIn writer", 900, 860)
        # Fit the screen (laptops / display scaling) and scroll the rest, so nothing is cut off.
        try:
            win.update_idletasks()
            w = min(S(900), int(win.winfo_screenwidth() * 0.9))
            h = min(S(860), int(win.winfo_screenheight() * 0.85))
            x = max(0, (win.winfo_screenwidth() - w) // 2)
            y = max(0, (win.winfo_screenheight() - h) // 3)
            win.geometry(f"{w}x{h}+{x}+{y}")
        except tk.TclError:
            pass
        win.minsize(S(520), S(360))
        win.resizable(True, True)
        scroller = ScrollFrame(win)
        scroller.pack(fill=tk.BOTH, expand=True, padx=(0, S(4)), pady=S(4))
        frm = ttk.Frame(scroller.inner, style="App.TFrame", padding=S(20))
        frm.pack(fill=tk.BOTH, expand=True)
        ttk.Label(frm, text="LinkedIn writer", style="PageTitle.TLabel").pack(anchor="w")
        ttk.Label(
            frm,
            text="Paste a job description or a LinkedIn post. MedhAI works out what to write: a comment, "
            "a direct message or a connection note. Style: AI & Settings → LinkedIn writing style.",
            style="PageSub.TLabel",
            wraplength=S(840),
            justify=tk.LEFT,
        ).pack(anchor="w", pady=(S(4), S(12)))

        state = {"idx": 0, "busy": False, "touched": False}
        resume_var = tk.StringVar(value=resume_path)

        nav = ttk.Frame(frm, style="App.TFrame")
        nav_label = tk.StringVar()
        if len(items) > 1:
            nav.pack(fill=tk.X, pady=(0, S(8)))
            ttk.Button(nav, text="◀ Previous", style="SmallGhost.TButton",
                       command=lambda: _go(-1)).pack(side=tk.LEFT)
            ttk.Label(nav, textvariable=nav_label, style="AppMuted.TLabel").pack(side=tk.LEFT, padx=S(12))
            ttk.Button(nav, text="Next ▶", style="SmallGhost.TButton",
                       command=lambda: _go(1)).pack(side=tk.LEFT)

        # ---- Input ----
        src_card = make_card(frm, "What you pasted")
        src_card.pack(fill=tk.BOTH, expand=True)
        sb = src_card.body
        sb.columnconfigure(1, weight=1)
        src_box = ModernText(sb, height=8)
        src_box.grid(row=0, column=0, columnspan=3, sticky="nsew")
        sb.rowconfigure(0, weight=1)
        detect_var = tk.StringVar(value="")
        ttk.Label(sb, textvariable=detect_var, style="FieldHint.TLabel").grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(S(6), S(4)))

        kind_vars = {k: tk.BooleanVar(value=False) for k in KINDS}
        kinds_row = ttk.Frame(sb)
        kinds_row.grid(row=2, column=0, columnspan=3, sticky="w", pady=(S(2), S(6)))
        ttk.Label(kinds_row, text="Write", style="Field.TLabel").pack(side=tk.LEFT, padx=(0, S(10)))
        for k in KINDS:
            ttk.Checkbutton(kinds_row, text=KIND_LABELS[k], variable=kind_vars[k],
                            command=lambda: state.update(touched=True)).pack(side=tk.LEFT, padx=(0, S(14)))

        ttk.Label(sb, text="Note to AI", style="Field.TLabel").grid(row=3, column=0, sticky="w", padx=(0, S(10)))
        note_var = tk.StringVar()
        note_entry = ttk.Entry(sb, textvariable=note_var)
        note_entry.grid(row=3, column=1, sticky="ew")
        Tooltip(note_entry, "Optional, for this one only, e.g. “mention I'm on H-1B and open to relocate”.")
        write_btn = ttk.Button(sb, text="Write", style="Accent.TButton", command=lambda: _write())
        write_btn.grid(row=3, column=2, sticky="e", padx=(S(10), 0))

        # Profile = the resume (source of truth for every fact, years included) + its signature (contact details).
        profiles = {
            "C2C — contract resume": ("c2c", "C2C (Corp-to-Corp) contract"),
            "W2 / Full-time resume": ("w2", "Full-time / W2"),
        }
        start = next((k for k, (pre, _e) in profiles.items() if pre == sig_prefix), None)
        if start is None:
            start = next((k for k, (pre, _e) in profiles.items()
                          if resume_path and self.config.get(f"{pre}_resume_path") == resume_path),
                         "C2C — contract resume")
        profile_var = tk.StringVar(value=start)
        contact_var = tk.BooleanVar(value=True)
        years_var = tk.StringVar()

        ttk.Label(sb, text="Profile", style="Field.TLabel").grid(row=4, column=0, sticky="w", padx=(0, S(10)), pady=(S(6), 0))
        res_row = ttk.Frame(sb)
        res_row.grid(row=4, column=1, columnspan=2, sticky="ew", pady=(S(6), 0))
        prof_combo = ttk.Combobox(res_row, textvariable=profile_var, values=list(profiles), state="readonly", width=24)
        prof_combo.pack(side=tk.LEFT)
        Tooltip(prof_combo, "Which resume is the source of truth (skills, employers, years of experience) and\n"
                            "which signature supplies your email, phone and links.")
        ttk.Label(res_row, textvariable=years_var, style="FieldHint.TLabel").pack(side=tk.LEFT, padx=(S(10), 0))
        ttk.Checkbutton(res_row, text="Add my contact details", variable=contact_var).pack(side=tk.RIGHT)

        def _profile_changed(_e=None) -> None:
            pre, _eng = profiles[profile_var.get()]
            path = (self.config.get(f"{pre}_resume_path") or "").strip()
            if pre == sig_prefix or not sig_prefix:
                path = path or resume_path
            resume_var.set(path)
            years = ""
            if path:
                try:
                    years = detect_resume_true_years(get_cached_resume_data(path)[0]) or ""
                except Exception:
                    years = ""
            name = path.replace("\\", "/").rsplit("/", 1)[-1] if path else "no resume selected"
            years_var.set(f"{name}  ·  " + (f"resume says {years} years: the only figure used" if years
                                              else "no total years on the resume: none will be claimed"))

        prof_combo.bind("<<ComboboxSelected>>", _profile_changed)
        _profile_changed()

        # ---- Output ----
        out_card = make_card(frm, "Messages")
        out_card.pack(fill=tk.BOTH, expand=True, pady=(S(12), 0))
        ob = out_card.body
        # Fit verdict first: whether this one is worth your time, and why.
        verdict_colors = {"good": P["success"], "try": P["accent_text"], "reach": P["warning"], "skip": P["danger"]}
        verdict_names = {"good": "GOOD FIT", "try": "WORTH A TRY", "reach": "A REACH", "skip": "SKIP"}
        assess_frame = tk.Frame(ob, bg=P["surface"])
        verdict_lbl = tk.Label(assess_frame, text="", font=("Segoe UI", 9, "bold"), bg=P["surface"], anchor="w")
        verdict_lbl.pack(anchor="w")
        assess_lbl = tk.Label(assess_frame, text="", font=("Segoe UI", 10), bg=P["surface"], fg=P["text"],
                              justify=tk.LEFT, anchor="w", wraplength=S(800))
        assess_lbl.pack(anchor="w", fill=tk.X, pady=(S(2), S(4)))
        ob.bind("<Configure>", lambda e: assess_lbl.configure(wraplength=max(S(300), e.width - S(10))))
        ob.columnconfigure(0, weight=1)
        status_var = tk.StringVar(value="")
        boxes: dict[str, dict] = {}
        limits = limits_from_config(self.config)

        for row, k in enumerate(KINDS):
            sec = ttk.Frame(ob)
            head = ttk.Frame(sec)
            head.pack(fill=tk.X, pady=(S(6), S(3)))
            ttk.Label(head, text=KIND_LABELS[k], style="Field.TLabel").pack(side=tk.LEFT)
            count = tk.Label(head, text="", font=("Segoe UI", 9), bg=P["surface"], fg=P["text_muted"])
            count.pack(side=tk.LEFT, padx=(S(10), 0))
            ttk.Button(head, text="Copy", style="SmallAccent.TButton",
                       command=lambda k=k: _copy(k)).pack(side=tk.RIGHT)
            box = ModernText(sec, height=6 if k == "dm" else 3)
            box.pack(fill=tk.BOTH, expand=True)
            box.text.bind("<KeyRelease>", lambda _e, k=k: _count(k))
            boxes[k] = {"frame": sec, "box": box, "count": count, "row": row}

        ttk.Label(ob, textvariable=status_var, style="AppMuted.TLabel").grid(
            row=len(KINDS) + 1, column=0, sticky="w", pady=(S(8), 0))

        def _count(k: str) -> None:
            n = len(boxes[k]["box"].text.get("1.0", tk.END).strip())
            over = n > limits[k]
            boxes[k]["count"].configure(
                text=f"{n} / {limits[k]} characters" + ("  — too long for LinkedIn" if over else ""),
                fg=P["danger"] if over else P["text_muted"],
            )

        def _copy(k: str) -> None:
            text = boxes[k]["box"].text.get("1.0", tk.END).strip()
            if not text:
                return
            win.clipboard_clear()
            win.clipboard_append(text)
            status_var.set(f"Copied the {KIND_LABELS[k].lower()} to the clipboard.")

        def _show_results(messages: dict, res: dict | None = None) -> None:
            text = (res or {}).get("assessment", "")
            verdict = (res or {}).get("verdict", "")
            if text:
                verdict_lbl.configure(text=verdict_names.get(verdict, "FIT CHECK"),
                                      fg=verdict_colors.get(verdict, P["text_muted"]))
                assess_lbl.configure(text=text)
                assess_frame.grid(row=0, column=0, sticky="ew", pady=(0, S(4)))
            else:
                assess_frame.grid_remove()
            for k in KINDS:
                b = boxes[k]
                b["box"].text.delete("1.0", tk.END)
                if k in messages:
                    b["box"].text.insert("1.0", messages[k])
                    b["frame"].grid(row=b["row"] + 1, column=0, sticky="nsew")
                    _count(k)
                else:
                    b["frame"].grid_remove()

        def _detect() -> None:
            text = src_box.text.get("1.0", tk.END).strip()
            if not text:
                detect_var.set("Paste a job description or a LinkedIn post above.")
                return
            info = analyze_text(text)
            hint = info["summary"]
            if info["has_email"]:
                hint += f"  ·  email found: {info['emails'][0]} (Generate & send can email it)"
            detect_var.set("Detected: " + hint)
            if not state["touched"]:
                for k in KINDS:
                    kind_vars[k].set(k in info["suggested"])

        detect_job = {"id": None}

        def _on_key(_e=None) -> None:
            if detect_job["id"]:
                win.after_cancel(detect_job["id"])
            detect_job["id"] = win.after(350, _detect)

        src_box.text.bind("<KeyRelease>", _on_key)
        src_box.text.bind("<<Paste>>", lambda _e: win.after(50, _detect))

        def _save_current() -> None:
            item = items[state["idx"]]
            item["text"] = src_box.text.get("1.0", tk.END).strip()
            if item.get("result"):
                item["result"]["messages"] = {
                    k: boxes[k]["box"].text.get("1.0", tk.END).strip()
                    for k in item["result"]["messages"]
                }

        def _load(idx: int) -> None:
            state.update(idx=idx, touched=False)
            item = items[idx]
            src_box.text.delete("1.0", tk.END)
            src_box.text.insert("1.0", item.get("text", ""))
            nav_label.set(f"{idx + 1} of {len(items)}")
            _detect()
            res = item.get("result")
            if res:
                for k in KINDS:
                    kind_vars[k].set(k in res["messages"])
                state["touched"] = True
                _show_results(res["messages"], res)
                status_var.set(f"Written by {res.get('provider', '')} · {res.get('model', '')}")
            else:
                _show_results({})
                status_var.set("")

        def _go(step: int) -> None:
            if state["busy"]:
                return
            _save_current()
            _load((state["idx"] + step) % len(items))
            item = items[state["idx"]]
            if auto_write and not item.get("result") and item.get("text"):
                _write()

        def _write() -> None:
            if state["busy"]:
                return
            text = src_box.text.get("1.0", tk.END).strip()
            if not text:
                messagebox.showwarning("LinkedIn writer", "Paste a job description or a LinkedIn post first.", parent=win)
                return
            kinds = [k for k in KINDS if kind_vars[k].get()]
            if not kinds:
                messagebox.showwarning("LinkedIn writer", "Tick at least one thing to write.", parent=win)
                return
            self._sync_config_from_ui()  # pick up unsaved style edits from Settings
            limits.update(limits_from_config(self.config))
            state["busy"] = True
            write_btn.configure(state=tk.DISABLED)
            status_var.set("Writing…")
            idx = state["idx"]
            path = resume_var.get().strip()
            note = note_var.get()
            chosen, profile_engagement = profiles[profile_var.get()]
            sig = self.config.get(f"{chosen}_signature", "") if contact_var.get() else ""

            def _bg() -> None:
                resume_text = ""
                if path:
                    try:
                        resume_text = get_cached_resume_data(path)[0]
                    except Exception as exc:
                        msg = f"Could not read the resume ({exc}); writing without it…"
                        self.root.after(0, lambda: status_var.set(msg))
                try:
                    res = generate_linkedin_messages(
                        self.config, text, resume_text, kinds, extra_note=note, signature=sig,
                        engagement=profile_engagement, log_fn=self._log,
                    )
                    err = None
                except Exception as exc:
                    res, err = None, exc

                def _done() -> None:
                    state["busy"] = False
                    if not win.winfo_exists():
                        return
                    write_btn.configure(state=tk.NORMAL)
                    if err is not None:
                        status_var.set(f"Could not write: {err}")
                        return
                    items[idx]["text"] = text
                    items[idx]["result"] = res
                    if state["idx"] == idx:
                        _show_results(res["messages"], res)
                        who = f" · to {res['poster_name']}" if res.get("poster_name") else ""
                        status_var.set(f"Written by {res['provider']} · {res['model']}{who}. Edit, then Copy.")

                self.root.after(0, _done)

            threading.Thread(target=_bg, daemon=True).start()

        _load(0)
        if auto_write and not items[0].get("result") and items[0].get("text"):
            win.after(100, _write)
