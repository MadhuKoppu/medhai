"""History & Follow-ups page."""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from medhai_app.config import DEFAULT_FOLLOWUP_TEMPLATE, SCRIPT_DIR, save_config
from medhai_app.emailer import SmtpConnectionPool, send_email_with_attachment
from medhai_app.history import (
    CSV_HEADERS,
    _write_all_history_to_targets,
    get_active_csv_path,
    load_sent_history,
)
from medhai_app.ui.theme import FONTS, PALETTE, ModernText, S, Tooltip, make_card


class HistoryMixin:
    """History & Follow-ups page."""

    def _build_history_tab(self, parent: ttk.Frame) -> None:
        P = PALETTE
        self.csv_status_var = tk.StringVar(value=f"{get_active_csv_path(self.config)}  ·  0 applications")
        actions = self._page_header(parent, "History & Follow-ups", subtitle_var=self.csv_status_var)
        ttk.Button(actions, text="Link CSV…", style="Ghost.TButton", command=self._browse_custom_csv).pack(
            side=tk.LEFT
        )
        ttk.Button(actions, text="Open in Excel", style="Ghost.TButton", command=self._open_csv_in_excel).pack(
            side=tk.LEFT, padx=(S(8), 0)
        )
        ttk.Button(actions, text="Refresh", command=lambda: self._refresh_history_table(force_rescan=True)).pack(side=tk.LEFT, padx=(S(8), 0))

        history_paned = ttk.PanedWindow(parent, orient=tk.VERTICAL)
        history_paned.pack(fill=tk.BOTH, expand=True)

        # 1. Applications table
        table_card = make_card(history_paned, "Sent applications")
        self.history_filter_var = tk.StringVar()
        search = ttk.Entry(table_card.actions, textvariable=self.history_filter_var, width=34)
        search.pack(side=tk.RIGHT)
        ttk.Label(table_card.actions, text="Search", style="Field.TLabel").pack(side=tk.RIGHT, padx=(0, S(8)))
        self.history_filter_var.trace_add("write", lambda *_: self._render_history_rows(keep_selection=True))

        cols = (
            "timestamp",
            "emp_type",
            "sender_email",
            "recipient_email",
            "subject",
            "attachment_name",
            "edits_count",
            "jd_preview",
        )
        tree_wrap = ttk.Frame(table_card.body)
        tree_wrap.pack(fill=tk.BOTH, expand=True)
        tree_wrap.rowconfigure(0, weight=1)
        tree_wrap.columnconfigure(0, weight=1)
        self.history_tree = ttk.Treeview(tree_wrap, columns=cols, show="headings", selectmode="extended", height=6)
        vsb = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.history_tree.yview)
        hsb = ttk.Scrollbar(tree_wrap, orient="horizontal", command=self.history_tree.xview)
        self.history_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.history_tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns", padx=(S(4), 0))
        hsb.grid(row=1, column=0, sticky="ew", pady=(S(4), 0))

        headings = {
            "timestamp": ("Date", 130, False),
            "emp_type": ("Mode", 110, False),
            "sender_email": ("From", 190, False),
            "recipient_email": ("Recruiter", 200, False),
            "subject": ("Subject", 300, True),
            "attachment_name": ("Resume", 170, False),
            "edits_count": ("Edits", 60, False),
            "jd_preview": ("Job description", 260, True),
        }
        for col, (lbl, width, stretch) in headings.items():
            self.history_tree.heading(col, text=lbl, anchor="w")
            self.history_tree.column(
                col, width=S(width), minwidth=S(50), anchor="center" if col == "edits_count" else "w", stretch=stretch
            )
        self.history_tree.tag_configure("odd", background=P["surface_alt"])
        self.history_tree.tag_configure("even", background=P["surface"])
        self.history_tree.tag_configure("dry", foreground=P["text_muted"])

        self.history_tree.bind("<<TreeviewSelect>>", self._on_history_row_selected)
        self.history_tree.bind("<Double-1>", self._on_history_row_double_clicked)
        history_paned.add(table_card, weight=3)

        # Bottom row: saved JD (left) and follow-up composer (right), side by side
        bottom = ttk.PanedWindow(history_paned, orient=tk.HORIZONTAL)
        history_paned.add(bottom, weight=2)

        # 2. Saved JD viewer
        jd_card = make_card(bottom, "Saved job description")
        jd_btns = ttk.Frame(jd_card.body)
        jd_btns.pack(side=tk.BOTTOM, fill=tk.X, pady=(S(10), 0))
        ttk.Button(jd_btns, text="Copy", style="SmallGhost.TButton",
                   command=self._copy_selected_jd_to_clipboard).pack(side=tk.LEFT)
        ttk.Button(jd_btns, text="Load into Applications", style="SmallGhost.TButton",
                   command=self._load_selected_jd_into_tab1).pack(side=tk.LEFT, padx=(S(6), 0))
        ttk.Button(jd_btns, text="Open full view", style="SmallGhost.TButton",
                   command=self._open_selected_jd_popup).pack(side=tk.LEFT, padx=(S(6), 0))
        self.jd_ref_meta_var = tk.StringVar(value="Select an application above to see its saved job description.")
        meta_lbl = ttk.Label(jd_card.body, textvariable=self.jd_ref_meta_var, style="Muted.TLabel")
        meta_lbl.pack(anchor="w", fill=tk.X)
        meta_lbl.bind("<Configure>", lambda e: meta_lbl.configure(wraplength=max(S(120), e.width)))
        viewer = ModernText(jd_card.body, height=4, mono=True, readonly=True)
        viewer.pack(fill=tk.BOTH, expand=True, pady=(S(6), 0))
        self.saved_jd_viewer = viewer.text
        bottom.add(jd_card, weight=1)

        # 3. Follow-up
        fu_card = make_card(bottom, "Follow-up", "Replies in the original thread · {subject} {date} {signature}")
        fu_row = ttk.Frame(fu_card.body)
        fu_row.pack(side=tk.BOTTOM, fill=tk.X, pady=(S(10), 0))
        self.followup_btn = ttk.Button(
            fu_row, text="Send follow-up", style="Accent.TButton", command=self._send_selected_followups
        )
        self.followup_btn.pack(side=tk.RIGHT)
        Tooltip(self.followup_btn, "Sends to every selected row in the table above")
        ttk.Label(fu_row, text="From", style="Field.TLabel").pack(side=tk.LEFT)
        self.fu_sender_choice_var = tk.StringVar(value="Auto (Match Row / Active C2C or W2 Email)")
        self.fu_sender_combo = ttk.Combobox(fu_row, textvariable=self.fu_sender_choice_var, state="readonly", width=30)
        self.fu_sender_combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(S(8), S(10)))
        fu_box = ModernText(fu_card.body, height=4)
        fu_box.pack(fill=tk.BOTH, expand=True)
        self.followup_text = fu_box.text
        self.followup_text.insert("1.0", self.config.get("followup_template", DEFAULT_FOLLOWUP_TEMPLATE))
        bottom.add(fu_card, weight=1)

    def _get_first_selected_history_row(self) -> dict | None:
        selected_ids = self.history_tree.selection()
        if not selected_ids:
            return None
        try:
            idx = int(selected_ids[0])
            if 0 <= idx < len(self._history_rows_cache):
                return self._history_rows_cache[idx]
        except Exception:
            pass
        return None

    def _on_history_row_selected(self, _event=None) -> None:
        row = self._get_first_selected_history_row()
        if not row:
            return

        ts = row.get("timestamp", "")
        mode = row.get("emp_type", "")
        rec = row.get("recipient_email", "")
        subj = row.get("subject", "")
        jd_val = (row.get("jd_text") or "").strip()

        self.jd_ref_meta_var.set(f"[{ts}]  {mode}  |  To: {rec}  |  {subj[:65]}")

        self.saved_jd_viewer.configure(state=tk.NORMAL)
        self.saved_jd_viewer.delete("1.0", tk.END)
        if jd_val:
            header_summary = (
                f"=== APPLICATION & JD RECORD ===\n"
                f"Date/Time       : {ts}\n"
                f"Employment Mode : {mode}\n"
                f"From Email      : {row.get('sender_email', '')}\n"
                f"Recruiter Email : {rec}\n"
                f"Subject         : {subj}\n"
                f"Resume Attached : {row.get('attachment_name', '')} ({row.get('edits_count', '0')} edits)\n"
                f"{'=' * 70}\n\n"
                f"{jd_val}\n"
            )
            self.saved_jd_viewer.insert("1.0", header_summary)
        else:
            self.saved_jd_viewer.insert(
                "1.0",
                f"Application Subject: {subj}\n"
                f"Recruiter Email: {rec}\n"
                f"Date Sent: {ts}\n\n"
                "(Note: This older record was saved before JD preservation was enabled. "
                "All new C2C and W2/Full-Time submissions automatically save their full JD text here.)",
            )
        self.saved_jd_viewer.configure(state=tk.DISABLED)

    def _on_history_row_double_clicked(self, _event=None) -> None:
        self._open_selected_jd_popup()

    def _copy_selected_jd_to_clipboard(self) -> None:
        row = self._get_first_selected_history_row()
        if not row:
            messagebox.showinfo(
                "Select a Row", "Please select an application row in the table first."
            )
            return
        jd_val = (row.get("jd_text") or "").strip()
        if not jd_val:
            messagebox.showwarning(
                "No JD Stored",
                "This older application row does not have a saved JD text.",
            )
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(jd_val)
        messagebox.showinfo("Copied", "Saved Job Description (JD) copied to clipboard!")

    def _load_selected_jd_into_tab1(self) -> None:
        row = self._get_first_selected_history_row()
        if not row:
            messagebox.showinfo(
                "Select a Row", "Please select an application row in the table first."
            )
            return
        jd_val = (row.get("jd_text") or "").strip()
        if not jd_val:
            messagebox.showwarning(
                "No JD Stored",
                "This older application row does not have a saved JD text.",
            )
            return
        mode = (row.get("emp_type") or "").upper()
        if "W2" in mode or "FULL" in mode:
            self.w2_jd_text.delete("1.0", tk.END)
            self.w2_jd_text.insert("1.0", jd_val)
            target_box_name = "W2 / Full-Time"
        else:
            self.c2c_jd_text.delete("1.0", tk.END)
            self.c2c_jd_text.insert("1.0", jd_val)
            target_box_name = "C2C (Corp-to-Corp)"

        self.notebook.select(0)
        self._log(f"🔁 Loaded saved JD from history back into Applications ({target_box_name}).")

    def _open_selected_jd_popup(self) -> None:
        row = self._get_first_selected_history_row()
        if not row:
            messagebox.showinfo("Select a row", "Please select an application in the table first.")
            return

        subj = row.get("subject", "Saved JD")
        win = self._themed_toplevel(f"Job description — {subj}", 900, 700)
        frame = ttk.Frame(win, style="App.TFrame", padding=S(20))
        frame.pack(fill=tk.BOTH, expand=True)
        ttk.Label(frame, text=subj or "Saved job description", style="PageTitle.TLabel", wraplength=S(840)).pack(
            anchor="w"
        )
        meta = "   ·   ".join(
            v
            for v in (
                row.get("timestamp", ""),
                row.get("emp_type", ""),
                f"To {row.get('recipient_email', '')}" if row.get("recipient_email") else "",
                row.get("attachment_name", ""),
            )
            if v
        )
        ttk.Label(frame, text=meta, style="PageSub.TLabel").pack(anchor="w", pady=(S(4), S(14)))

        box = ModernText(frame, mono=True, font=(FONTS["mono_family"], 11))
        box.pack(fill=tk.BOTH, expand=True)
        jd_val = (row.get("jd_text") or "").strip()
        box.text.insert(
            "1.0",
            jd_val or "(No job description was stored for this older record. New submissions save it automatically.)",
        )
        box.text.configure(state=tk.DISABLED)

    def _browse_custom_csv(self) -> None:
        prev_cwd = os.getcwd()
        try:
            file_path = filedialog.askopenfilename(
                title="Select or Link Local sent_applications.csv File",
                initialdir=str(SCRIPT_DIR),
                filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")],
            )
        finally:
            try:
                os.chdir(prev_cwd)
            except Exception:
                pass

        if file_path:
            self.config["custom_csv_path"] = file_path
            save_config(self.config)
            self._refresh_history_table(force_rescan=True)
            self._log(f"Linked CSV history file: {file_path}")

    def _open_csv_in_excel(self) -> None:
        self._refresh_history_table()
        csv_path = get_active_csv_path(self.config)
        if not csv_path.exists():
            _write_all_history_to_targets([], self.config)
        try:
            if os.name == "nt":
                os.startfile(str(csv_path))
            elif shutil.which("xdg-open"):
                subprocess.Popen(["xdg-open", str(csv_path)])
            elif shutil.which("open"):
                subprocess.Popen(["open", str(csv_path)])
            else:
                messagebox.showinfo("CSV Path", f"CSV is located at:\n{csv_path}")
        except Exception as exc:
            messagebox.showinfo(
                "CSV Location", f"CSV file path:\n{csv_path}\n\n({exc})"
            )

    def _refresh_history_table(self, force_rescan: bool = False) -> None:
        if not hasattr(self, "history_tree"):
            return
        rows = load_sent_history(self.config, force_rescan=force_rescan)
        self._history_rows_cache = list(reversed(rows))
        self._render_history_rows(keep_selection=False)
        if hasattr(self, "csv_status_var"):
            self.csv_status_var.set(
                f"{get_active_csv_path(self.config)}  ·  {len(rows)} application(s)"
            )

    def _render_history_rows(self, keep_selection: bool = False) -> None:
        tree = self.history_tree
        previous = tree.selection() if keep_selection else ()
        tree.delete(*tree.get_children())
        query = (self.history_filter_var.get() if hasattr(self, "history_filter_var") else "").strip().lower()

        shown = 0
        for idx, r in enumerate(self._history_rows_cache):
            if query:
                haystack = " ".join(str(r.get(k, "")) for k in CSV_HEADERS if k != "message_id").lower()
                if query not in haystack:
                    continue
            raw_jd = (r.get("jd_text") or "").strip()
            one_line_jd = " ".join(raw_jd.split())[:120] if raw_jd else "—"
            tags = ["odd" if shown % 2 else "even"]
            if "DRY RUN" in (r.get("emp_type") or "").upper():
                tags.append("dry")
            tree.insert(
                "",
                tk.END,
                iid=str(idx),
                values=(
                    r.get("timestamp", ""),
                    r.get("emp_type", ""),
                    r.get("sender_email", ""),
                    r.get("recipient_email", ""),
                    r.get("subject", ""),
                    r.get("attachment_name", ""),
                    r.get("edits_count", "0"),
                    one_line_jd,
                ),
                tags=tuple(tags),
            )
            shown += 1

        keep = [iid for iid in previous if tree.exists(iid)]
        children = tree.get_children()
        if keep:
            tree.selection_set(keep)
        elif children:
            tree.selection_set(children[0])
        else:
            self.jd_ref_meta_var.set(
                "No applications match your search." if query else "No applications recorded yet."
            )
            self.saved_jd_viewer.configure(state=tk.NORMAL)
            self.saved_jd_viewer.delete("1.0", tk.END)
            self.saved_jd_viewer.configure(state=tk.DISABLED)
            return
        self._on_history_row_selected()

    def _send_selected_followups(self) -> None:
        self._sync_config_from_ui()
        selected_ids = self.history_tree.selection()
        if not selected_ids:
            messagebox.showwarning(
                "No Application Selected",
                "Please select one or more sent applications in the table first.",
            )
            return

        chosen_rows = [self._history_rows_cache[int(iid)] for iid in selected_ids]
        # Dry-run rows were never actually emailed, so there is nothing to follow up on.
        selected_rows = [
            r for r in chosen_rows if "DRY RUN" not in (r.get("emp_type") or "").upper()
        ]
        skipped_dry = len(chosen_rows) - len(selected_rows)
        if not selected_rows:
            messagebox.showwarning(
                "Only previews selected",
                "The selected row(s) are dry-run previews that were never sent, so there is nothing to follow up on.",
            )
            return
        confirm_msg = f"Send {len(selected_rows)} follow-up email(s) now?"
        if skipped_dry:
            confirm_msg += f"\n\n{skipped_dry} dry-run preview row(s) will be skipped."
        if not messagebox.askyesno("Send follow-ups", confirm_msg):
            return
        template = self.config.get("followup_template", DEFAULT_FOLLOWUP_TEMPLATE)
        override_choice = self.fu_sender_choice_var.get().strip()
        all_pws = self._get_all_configured_passwords()

        self.followup_btn.configure(state=tk.DISABLED)

        def _run_followups():
            sent_count = 0
            smtp_pool = SmtpConnectionPool()
            try:
                for row in selected_rows:
                    row_sender = (row.get("sender_email") or "").strip()
                    recipient_email = (row.get("recipient_email") or "").strip()
                    orig_subject = (row.get("subject") or "").strip()
                    sent_date = (row.get("timestamp") or "").split(" ")[0]
                    msg_id = (row.get("message_id") or "").strip()
                    emp_type = row.get("emp_type", "C2C")

                    pref_key = (
                        override_choice
                        if not override_choice.startswith("Auto")
                        else row_sender
                    )
                    sender_email, sender_pass = self._resolve_sender_credentials(
                        pref_key, emp_type
                    )

                    if not sender_email or not sender_pass:
                        self._log(
                            f"❌ Cannot follow up to {recipient_email}: please enter a sender email and "
                            "App Password under AI & Settings and click Save."
                        )
                        continue

                    sig = (
                        self.config["c2c_signature"]
                        if "C2C" in emp_type.upper()
                        else self.config["w2_signature"]
                    )
                    fu_subject = (
                        orig_subject
                        if orig_subject.lower().startswith("re:")
                        else f"Re: {orig_subject}"
                    )
                    fu_body = (
                        template.replace("{subject}", orig_subject)
                        .replace("{date}", sent_date)
                        .replace("{signature}", sig)
                    )

                    send_email_with_attachment(
                        smtp_server=self.config["smtp_server"],
                        smtp_port=int(self.config["smtp_port"] or 587),
                        sender_email=sender_email,
                        sender_password=sender_pass,
                        recipient_email=recipient_email,
                        subject=fu_subject,
                        body=fu_body,
                        attachment_path="",
                        in_reply_to=msg_id,
                        log_fn=self._log,
                        fallback_passwords=all_pws,
                        on_password_healed=self._heal_password_for_email,
                        allow_insecure_tls=bool(self.config.get("allow_insecure_smtp_tls")),
                        smtp_pool=smtp_pool,
                    )
                    sent_count += 1
                    self._log(
                        f"✅ Sent threaded Follow-Up: {sender_email} -> {recipient_email} ({fu_subject})"
                    )
                self.root.after(
                    0,
                    lambda: messagebox.showinfo(
                        "Follow-Ups Complete",
                        f"Successfully sent {sent_count} of {len(selected_rows)} follow-up email(s).",
                    ),
                )
            except Exception as exc:
                self._log(f"❌ Follow-Up Error: {exc}")
            finally:
                smtp_pool.close_all()
                self.root.after(0, lambda: self.followup_btn.configure(state=tk.NORMAL))

        threading.Thread(target=_run_followups, daemon=True).start()
