"""AI & Settings page: providers, sender accounts, SMTP tests and prompts."""

from __future__ import annotations

import os
import re
import smtplib
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

from medhai_app.ai import (
    _DISCOVERED_MODELS_CACHE,
    call_universal_ai_with_failover,
    discover_provider_models_live,
)
from medhai_app.config import (
    CONFIG_PATH,
    DEFAULT_C2C_SIGNATURE,
    DEFAULT_GEM_INSTRUCTION,
    DEFAULT_RESUME_TAILOR_INSTRUCTION,
    DEFAULT_W2_SIGNATURE,
    _normalize_app_password,
    save_config,
)
from medhai_app.linkedin import (
    DEFAULT_COMMENT_SIGNOFF,
    DEFAULT_COMMENT_SIGNOFF_SHORT,
    DEFAULT_LINKEDIN_INSTRUCTION,
    DM_MAX_DEFAULT,
    NOTE_MAX_DEFAULT,
)
from medhai_app.emailer import (
    _WORKING_SMTP_STRATEGY,
    SMTP_PRESETS,
    _clean_16char_app_password,
    _connect_and_authenticate_single_port,
    _response_text,
    send_email_with_attachment,
)
from medhai_app.providers import AI_PROVIDERS
from medhai_app.textutil import _is_gmail_address, _safe_float, _safe_int
from medhai_app.ui.theme import FONTS, ModernText, S, ScrollFrame, Tooltip, make_card


class SettingsMixin:
    """AI & Settings page."""

    def _field_label(self, parent, text: str, row: int, column: int = 0) -> None:
        ttk.Label(parent, text=text, style="Field.TLabel").grid(
            row=row, column=column, sticky="w", padx=(0, S(14)), pady=S(5)
        )

    def _build_account_block(self, parent, column: int, title: str, prefix: str) -> None:
        email_key = f"{prefix}_sender_email"
        pw_key = f"{prefix}_sender_app_password"

        blk = ttk.Frame(parent)
        blk.grid(row=0, column=column, sticky="nsew", padx=(0, S(14)) if column == 0 else (S(14), 0))
        blk.columnconfigure(0, weight=1)

        ttk.Label(blk, text=title, style="Section.TLabel").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, S(8)))

        ttk.Label(blk, text="Email address", style="Field.TLabel").grid(row=1, column=0, columnspan=3, sticky="w")
        em_var = tk.StringVar(value=str(self.config.get(email_key, "")))
        self.setting_vars[email_key] = em_var
        ttk.Entry(blk, textvariable=em_var).grid(row=2, column=0, columnspan=3, sticky="ew", pady=(S(3), S(10)))

        lbl_row = ttk.Frame(blk)
        lbl_row.grid(row=3, column=0, columnspan=3, sticky="ew")
        ttk.Label(lbl_row, text="App password", style="Field.TLabel").pack(side=tk.LEFT)
        len_var = tk.StringVar(value="")
        badge = ttk.Label(lbl_row, textvariable=len_var, style="FieldHint.TLabel")
        badge.pack(side=tk.RIGHT)

        pw_var = tk.StringVar(value=str(self.config.get(pw_key, "")))
        self.setting_vars[pw_key] = pw_var
        pw_entry = ttk.Entry(blk, textvariable=pw_var, show="•")
        pw_entry.grid(row=4, column=0, sticky="ew", pady=(S(3), 0))
        self._secret_entries.append(pw_entry)

        ttk.Button(
            blk, text="Clear", style="SmallGhost.TButton",
            command=lambda: (pw_var.set(""), pw_entry.focus_set()),
        ).grid(row=4, column=1, padx=(S(8), 0), pady=(S(3), 0))
        ttk.Button(
            blk, text="Set & test", style="SmallAccent.TButton",
            command=lambda: self._open_password_test_window(email_key, pw_key, title),
        ).grid(row=4, column=2, padx=(S(6), 0), pady=(S(3), 0))

        pw_var.trace_add("write", lambda *_: self._update_pw_length_badges())
        em_var.trace_add("write", lambda *_: self._update_pw_length_badges())

        setattr(self, f"{prefix}_pw_entry", pw_entry)
        setattr(self, f"{prefix}_pw_len_var", len_var)
        self._pw_badges[pw_key] = (email_key, len_var, badge)

    def _build_settings_tab(self, parent: ttk.Frame) -> None:
        self._page_header(
            parent,
            "AI & Settings",
            "Choose your AI engine, connect sender accounts and fine-tune the instructions MedhAI follows.",
        )

        # Sticky footer with save action
        footer = ttk.Frame(parent, style="App.TFrame")
        footer.pack(side=tk.BOTTOM, fill=tk.X, pady=(S(12), 0))
        ttk.Button(
            footer, text="Save settings", style="Accent.TButton", command=self._save_all_settings
        ).pack(side=tk.RIGHT)
        self.show_secrets_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            footer,
            text="Show API keys & passwords",
            variable=self.show_secrets_var,
            command=self._toggle_show_secrets,
            style="App.TCheckbutton",
        ).pack(side=tk.LEFT)
        footer_note = ttk.Label(
            footer,
            text=f"Stored in plain text at ~/{CONFIG_PATH.name} — keep it private.  Ctrl+S saves.",
            style="AppMuted.TLabel",
        )
        footer_note.pack(side=tk.LEFT, padx=(S(18), 0))
        Tooltip(footer_note, str(CONFIG_PATH))

        scroller = ScrollFrame(parent)
        scroller.pack(fill=tk.BOTH, expand=True)
        page = scroller.inner
        page.columnconfigure(0, weight=1, uniform="settings")
        page.columnconfigure(1, weight=1, uniform="settings")
        gap = S(16)

        # ---- 1. AI provider ----
        ai = make_card(page, "AI provider", "API keys and preferred models are remembered per provider.")
        ai.grid(row=0, column=0, sticky="nsew", padx=(0, gap // 2), pady=(0, gap))
        b = ai.body
        b.columnconfigure(1, weight=1)

        self._field_label(b, "Provider", 0)
        self.settings_provider_combo = ttk.Combobox(
            b, textvariable=self.provider_var, values=list(AI_PROVIDERS.keys()), state="readonly"
        )
        self.settings_provider_combo.grid(row=0, column=1, columnspan=2, sticky="ew", pady=S(5))
        self.settings_provider_combo.bind("<<ComboboxSelected>>", self._on_provider_changed)

        self._field_label(b, "Model", 1)
        self.settings_model_combo = ttk.Combobox(b, textvariable=self.model_var)
        self.settings_model_combo.grid(row=1, column=1, sticky="ew", pady=S(5))
        for seq in ("<<ComboboxSelected>>", "<Return>", "<FocusOut>"):
            self.settings_model_combo.bind(seq, self._on_model_changed)
        ttk.Button(
            b, text="Fetch models", style="Small.TButton", command=self._fetch_live_models_clicked
        ).grid(row=1, column=2, sticky="e", padx=(S(8), 0), pady=S(5))

        self._field_label(b, "API key", 2)
        init_key = self.config.get("provider_api_keys", {}).get(self.provider_var.get(), "")
        self.provider_api_key_var = tk.StringVar(value=init_key)
        api_key_entry = ttk.Entry(b, textvariable=self.provider_api_key_var, show="•")
        api_key_entry.grid(row=2, column=1, columnspan=2, sticky="ew", pady=S(5))
        self._secret_entries.append(api_key_entry)

        self._field_label(b, "Custom API URL", 3)
        self.custom_url_var = tk.StringVar(
            value=self.config.get("custom_ai_base_url", "https://api.together.xyz/v1/chat/completions")
        )
        ttk.Entry(b, textvariable=self.custom_url_var).grid(row=3, column=1, columnspan=2, sticky="ew", pady=S(5))
        ttk.Label(
            b, text="Only used by “Custom OpenAI-Compatible API”.", style="FieldHint.TLabel"
        ).grid(row=4, column=1, columnspan=2, sticky="w")

        ai_btns = ttk.Frame(b)
        ai_btns.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(S(14), 0))
        ttk.Button(
            ai_btns, text="Test connection", style="Accent.TButton", command=self._test_ai_connection
        ).pack(side=tk.LEFT)
        ttk.Checkbutton(
            ai_btns, text="Fail over to other providers", variable=self.cross_fallback_var
        ).pack(side=tk.LEFT, padx=(S(16), 0))

        # ---- 2. Email delivery ----
        mail = make_card(page, "Email delivery", "SMTP server used for applications and follow-ups.")
        mail.grid(row=0, column=1, sticky="nsew", padx=(gap // 2, 0), pady=(0, gap))
        m = mail.body
        m.columnconfigure(1, weight=1)

        current_host = str(self.config.get("smtp_server", "smtp.gmail.com")).strip().lower()
        preset_label = next(
            (lbl for lbl, (host, _p) in SMTP_PRESETS.items() if host and host == current_host),
            "Custom SMTP Server",
        )
        self._field_label(m, "Provider preset", 0)
        self.smtp_preset_var = tk.StringVar(value=preset_label)
        smtp_preset_combo = ttk.Combobox(
            m, textvariable=self.smtp_preset_var, values=list(SMTP_PRESETS.keys()), state="readonly"
        )
        smtp_preset_combo.grid(row=0, column=1, sticky="ew", pady=S(5))
        smtp_preset_combo.bind("<<ComboboxSelected>>", self._on_smtp_preset_changed)

        self._field_label(m, "SMTP host", 1)
        host_row = ttk.Frame(m)
        host_row.grid(row=1, column=1, sticky="ew", pady=S(5))
        self.smtp_server_var = tk.StringVar(value=str(self.config.get("smtp_server", "smtp.gmail.com")))
        self.smtp_port_var = tk.StringVar(value=str(self.config.get("smtp_port", 587)))
        ttk.Entry(host_row, textvariable=self.smtp_port_var, width=6).pack(side=tk.RIGHT)
        ttk.Label(host_row, text="Port", style="Field.TLabel").pack(side=tk.RIGHT, padx=(S(12), S(8)))
        ttk.Entry(host_row, textvariable=self.smtp_server_var).pack(side=tk.LEFT, fill=tk.X, expand=True)

        self._field_label(m, "Delay between emails", 2)
        delay_row = ttk.Frame(m)
        delay_row.grid(row=2, column=1, sticky="w", pady=S(5))
        self.batch_delay_var = tk.StringVar(value=str(self.config.get("batch_delay_seconds", 2)))
        ttk.Entry(delay_row, textvariable=self.batch_delay_var, width=6).pack(side=tk.LEFT)
        ttk.Label(delay_row, text="seconds", style="Muted.TLabel").pack(side=tk.LEFT, padx=(S(8), 0))

        self.allow_insecure_tls_var = tk.BooleanVar(value=self.config.get("allow_insecure_smtp_tls", False))
        insecure_cb = ttk.Checkbutton(
            m, text="Allow unverified TLS (not recommended)", variable=self.allow_insecure_tls_var
        )
        insecure_cb.grid(row=3, column=0, columnspan=2, sticky="w", pady=(S(12), 0))
        Tooltip(
            insecure_cb,
            "Only enable if antivirus or a corporate proxy intercepts TLS and verified\n"
            "connections fail. Without verification your password could be intercepted.",
        )
        ttk.Label(
            m,
            text="Gmail addresses always use smtp.gmail.com and try ports 465 and 587.",
            style="FieldHint.TLabel",
        ).grid(row=4, column=0, columnspan=2, sticky="w", pady=(S(6), 0))

        # ---- 3. Sender accounts ----
        acc = make_card(
            page,
            "Sender accounts",
            "For Gmail, create a 16-character App Password (Google Account → Security) — never use your normal password.",
        )
        acc.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(0, gap))
        a = acc.body
        a.columnconfigure(0, weight=1, uniform="acc")
        a.columnconfigure(1, weight=1, uniform="acc")

        self.setting_vars = {}
        self._build_account_block(a, 0, "Contract (C2C)", "c2c")
        self._build_account_block(a, 1, "Full-time / W2", "w2")

        ttk.Separator(a).grid(row=1, column=0, columnspan=2, sticky="ew", pady=S(18))

        extra = ttk.Frame(a)
        extra.grid(row=2, column=0, columnspan=2, sticky="ew")
        extra.columnconfigure(0, weight=3)
        extra.columnconfigure(1, weight=2)
        ttk.Label(extra, text="Additional accounts", style="Section.TLabel").grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, S(8))
        )
        ttk.Label(extra, text="Email address", style="Field.TLabel").grid(row=1, column=0, sticky="w")
        ttk.Label(extra, text="App password", style="Field.TLabel").grid(row=1, column=1, sticky="w")
        self.extra_email_var = tk.StringVar()
        ttk.Entry(extra, textvariable=self.extra_email_var).grid(
            row=2, column=0, sticky="ew", padx=(0, S(10)), pady=(S(3), 0)
        )
        self.extra_pass_var = tk.StringVar()
        extra_pw_entry = ttk.Entry(extra, textvariable=self.extra_pass_var, show="•")
        extra_pw_entry.grid(row=2, column=1, sticky="ew", pady=(S(3), 0))
        self._secret_entries.append(extra_pw_entry)
        ttk.Button(extra, text="Add account", style="Small.TButton", command=self._add_extra_gmail).grid(
            row=2, column=2, padx=(S(10), 0), pady=(S(3), 0)
        )
        ttk.Button(
            extra, text="Remove all", style="SmallGhost.TButton", command=self._clear_extra_gmails
        ).grid(row=2, column=3, padx=(S(6), 0), pady=(S(3), 0))
        self.extra_accounts_var = tk.StringVar(value="")
        ttk.Label(extra, textvariable=self.extra_accounts_var, style="FieldHint.TLabel").grid(
            row=3, column=0, columnspan=4, sticky="w", pady=(S(6), 0)
        )

        tests = ttk.Frame(a)
        tests.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(S(16), 0))
        ttk.Button(
            tests, text="Test login (465 & 587)", style="Small.TButton", command=self._test_smtp_connections
        ).pack(side=tk.LEFT)
        ttk.Button(
            tests, text="Send test email to myself", style="Small.TButton", command=self._send_real_test_email
        ).pack(side=tk.LEFT, padx=(S(8), 0))

        # ---- 4. Signatures ----
        sig = make_card(page, "Signatures", "Appended to the end of each email when “Append signature” is on.")
        sig.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(0, gap))
        s = sig.body
        s.columnconfigure(0, weight=1, uniform="sig")
        s.columnconfigure(1, weight=1, uniform="sig")
        ttk.Label(s, text="Contract (C2C)", style="Field.TLabel").grid(row=0, column=0, sticky="w", pady=(0, S(4)))
        ttk.Label(s, text="Full-time / W2", style="Field.TLabel").grid(
            row=0, column=1, sticky="w", padx=(S(14), 0), pady=(0, S(4))
        )
        c2c_sig_box = ModernText(s, height=5, mono=True)
        c2c_sig_box.grid(row=1, column=0, sticky="nsew", padx=(0, S(7)))
        self.c2c_sig_text = c2c_sig_box.text
        self.c2c_sig_text.insert("1.0", self.config.get("c2c_signature", DEFAULT_C2C_SIGNATURE))
        w2_sig_box = ModernText(s, height=5, mono=True)
        w2_sig_box.grid(row=1, column=1, sticky="nsew", padx=(S(7), 0))
        self.w2_sig_text = w2_sig_box.text
        self.w2_sig_text.insert("1.0", self.config.get("w2_signature", DEFAULT_W2_SIGNATURE))

        # ---- 5. Job discovery API keys ----
        self._build_discovery_keys_card(page, row=3, gap=gap)

        # ---- 6. AI instructions ----
        prompts = make_card(
            page,
            "AI instructions",
            "What the model is told. These guide the AI — always review generated emails and resume edits.",
        )
        prompts.grid(row=4, column=0, columnspan=2, sticky="nsew")
        ttk.Button(
            prompts.actions, text="Reset to defaults", style="SmallGhost.TButton",
            command=self._reset_prompts_to_latest,
        ).pack(side=tk.RIGHT)
        pb = prompts.body
        pb.columnconfigure(0, weight=1)
        ttk.Label(pb, text="Email writer", style="Field.TLabel").grid(row=0, column=0, sticky="w", pady=(0, S(4)))
        gem_box = ModernText(pb, height=12, font=FONTS["mono_small"])
        gem_box.grid(row=1, column=0, sticky="nsew")
        self.gem_text = gem_box.text
        self.gem_text.insert("1.0", self.config.get("gem_instructions", DEFAULT_GEM_INSTRUCTION))
        ttk.Label(pb, text="Resume tailoring", style="Field.TLabel").grid(
            row=2, column=0, sticky="w", pady=(S(14), S(4))
        )
        tailor_box = ModernText(pb, height=10, font=FONTS["mono_small"])
        tailor_box.grid(row=3, column=0, sticky="nsew")
        self.tailor_text = tailor_box.text
        self.tailor_text.insert(
            "1.0", self.config.get("resume_tailor_instructions", DEFAULT_RESUME_TAILOR_INSTRUCTION)
        )

        # ---- 7. LinkedIn writing style ----
        li = make_card(
            page,
            "LinkedIn writing style",
            "One style guide for every LinkedIn comment, DM and connection note MedhAI writes. "
            "Edit it to sound like you.",
        )
        li.grid(row=5, column=0, columnspan=2, sticky="nsew", pady=(gap, 0))
        ttk.Button(
            li.actions, text="Reset to default", style="SmallGhost.TButton",
            command=self._reset_linkedin_instructions,
        ).pack(side=tk.RIGHT)
        lb = li.body
        lb.columnconfigure(0, weight=1)
        limits = ttk.Frame(lb)
        limits.grid(row=0, column=0, sticky="w", pady=(0, S(8)))
        ttk.Label(limits, text="Connection note limit", style="Field.TLabel").pack(side=tk.LEFT)
        self.li_note_max_var = tk.StringVar(value=str(self.config.get("linkedin_note_max_chars", NOTE_MAX_DEFAULT)))
        note_combo = ttk.Combobox(limits, textvariable=self.li_note_max_var, values=("200", "300"), width=6)
        note_combo.pack(side=tk.LEFT, padx=(S(8), S(4)))
        ttk.Label(limits, text="chars", style="FieldHint.TLabel").pack(side=tk.LEFT, padx=(0, S(24)))
        Tooltip(note_combo, "LinkedIn allows 200 characters in an invitation note on free accounts, 300 with Premium.")
        ttk.Label(limits, text="DM length limit", style="Field.TLabel").pack(side=tk.LEFT)
        self.li_dm_max_var = tk.StringVar(value=str(self.config.get("linkedin_dm_max_chars", DM_MAX_DEFAULT)))
        ttk.Entry(limits, textvariable=self.li_dm_max_var, width=7).pack(side=tk.LEFT, padx=(S(8), S(4)))
        ttk.Label(limits, text="chars", style="FieldHint.TLabel").pack(side=tk.LEFT)
        contact = ttk.Frame(lb)
        contact.grid(row=1, column=0, sticky="w", pady=(0, S(8)))
        ttk.Label(contact, text="Add my contact details to", style="Field.TLabel").pack(side=tk.LEFT, padx=(0, S(10)))
        self.li_contact_dm_var = tk.BooleanVar(value=self.config.get("linkedin_contact_in_dm", True))
        self.li_contact_comment_var = tk.BooleanVar(value=self.config.get("linkedin_contact_in_comment", True))
        self.li_contact_note_var = tk.BooleanVar(value=self.config.get("linkedin_contact_in_note", True))
        ttk.Checkbutton(contact, text="DMs", variable=self.li_contact_dm_var).pack(side=tk.LEFT, padx=(0, S(14)))
        cb_comment = ttk.Checkbutton(contact, text="Comments on hiring posts", variable=self.li_contact_comment_var)
        cb_comment.pack(side=tk.LEFT, padx=(0, S(14)))
        ttk.Checkbutton(contact, text="Connection notes (email, if it fits)",
                        variable=self.li_contact_note_var).pack(side=tk.LEFT)
        Tooltip(contact, "Read from the C2C or W2 signature above (whichever the JD uses): email, phone and\n"
                         "links such as Portfolio or GitHub. Comments are public, so they never get the phone number.")
        Tooltip(cb_comment, "Comments are public: only email and links are added, never your phone number.")
        ttk.Label(lb, text="About me (facts not on your resume)", style="Field.TLabel").grid(
            row=2, column=0, sticky="w", pady=(S(4), S(2)))
        ttk.Label(
            lb, text="Where you live and your time zone, availability, relocation / onsite, visa, preferences. "
            "Used for the fit verdict and lines like “available immediately and ready to relocate to …”.",
            style="FieldHint.TLabel", wraplength=S(900), justify=tk.LEFT,
        ).grid(row=3, column=0, sticky="w", pady=(0, S(4)))
        about_box = ModernText(lb, height=4)
        about_box.grid(row=4, column=0, sticky="nsew")
        self.li_about_text = about_box.text
        self.li_about_text.insert("1.0", self.config.get("linkedin_about_me") or "")

        sign = ttk.Frame(lb)
        sign.grid(row=5, column=0, sticky="ew", pady=(S(10), 0))
        sign.columnconfigure(1, weight=1)
        ttk.Label(sign, text="Comment ending (post has an email)", style="Field.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, S(10)), pady=S(3))
        self.li_signoff_var = tk.StringVar(value=self.config.get("linkedin_comment_signoff") or DEFAULT_COMMENT_SIGNOFF)
        ttk.Entry(sign, textvariable=self.li_signoff_var).grid(row=0, column=1, sticky="ew", pady=S(3))
        ttk.Label(sign, text="Comment ending (no email in post)", style="Field.TLabel").grid(
            row=1, column=0, sticky="w", padx=(0, S(10)), pady=S(3))
        self.li_signoff_short_var = tk.StringVar(
            value=self.config.get("linkedin_comment_signoff_short") or DEFAULT_COMMENT_SIGNOFF_SHORT)
        ttk.Entry(sign, textvariable=self.li_signoff_short_var).grid(row=1, column=1, sticky="ew", pady=S(3))
        ttk.Label(
            sign, text="Placeholders: {website} {email} {github} {phone} {name}, filled from the profile's signature, "
            "then its resume. A part whose value is missing is left out.",
            style="FieldHint.TLabel",
        ).grid(row=2, column=0, columnspan=2, sticky="w")

        ttk.Label(lb, text="Writing style", style="Field.TLabel").grid(row=6, column=0, sticky="w", pady=(S(12), S(4)))
        li_box = ModernText(lb, height=12, font=FONTS["mono_small"])
        li_box.grid(row=7, column=0, sticky="nsew")
        self.linkedin_text = li_box.text
        self.linkedin_text.insert("1.0", self.config.get("linkedin_instructions") or DEFAULT_LINKEDIN_INSTRUCTION)

        self._update_pw_length_badges()
        self._toggle_show_secrets()

    def _build_discovery_keys_card(self, page, row: int, gap: int) -> None:
        """Optional free API keys used by the Job Discovery page."""
        card = make_card(
            page,
            "Job discovery API keys (optional)",
            "Built-in employers, job boards and your inbox work without keys. These add the big job sites.",
        )
        card.grid(row=row, column=0, columnspan=2, sticky="nsew", pady=(0, gap))
        b = card.body
        b.columnconfigure(1, weight=1)
        b.columnconfigure(4, weight=1)
        specs = (
            # (row, col, label, config key, secret, signup url, tooltip)
            (0, 0, "Jooble API key", "jooble_api_key", True, "https://jooble.org/api/about",
             "Free. Jooble aggregates thousands of US job sites and staffing agencies,\n"
             "including many contract / C2C listings. Fill in the short form on jooble.org/api/about."),
            (0, 3, "SerpApi key", "serpapi_api_key", True, "https://serpapi.com/users/sign_up",
             "Google Jobs results (LinkedIn, Indeed, ZipRecruiter, Dice and company sites)\n"
             "through SerpApi's official API. The free plan includes a monthly number of searches."),
            (3, 0, "Adzuna app ID", "adzuna_app_id", False, "https://developer.adzuna.com/signup",
             "Free at developer.adzuna.com. Searches many job sites; descriptions are short snippets."),
            (3, 3, "Adzuna app key", "adzuna_app_key", True, "", ""),
            (1, 0, "JSearch (RapidAPI) key", "jsearch_api_key", True, "https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch",
             "Google for Jobs results, which include LinkedIn, Indeed, Glassdoor and company sites.\n"
             "Free tier on RapidAPI: subscribe to JSearch, then copy your X-RapidAPI-Key."),
            (2, 0, "USAJobs API key", "usajobs_api_key", True, "https://developer.usajobs.gov/apirequest/",
             "US federal government jobs. Free key from developer.usajobs.gov."),
            (2, 3, "USAJobs email", "usajobs_email", False, "", "The email address you registered the USAJobs key with."),
        )
        for r, c, label, key, secret, url, tip in specs:
            lbl = ttk.Label(b, text=label, style="Field.TLabel")
            lbl.grid(row=r, column=c, sticky="w", padx=(0 if c == 0 else S(18), S(10)), pady=S(5))
            var = tk.StringVar(value=str(self.config.get(key, "")))
            self.setting_vars[key] = var
            entry = ttk.Entry(b, textvariable=var)
            entry.grid(row=r, column=c + 1, sticky="ew", pady=S(5))
            if secret:
                self._secret_entries.append(entry)
            if tip:
                Tooltip(lbl, tip)
            if url:
                ttk.Button(
                    b, text="Get key", style="SmallGhost.TButton",
                    command=lambda u=url: webbrowser.open(u),
                ).grid(row=r, column=c + 2, sticky="w", padx=(S(8), 0))
        ttk.Label(
            b,
            text="Keys are stored with your other settings. LinkedIn, Indeed and Dice are never scraped directly; "
                 "SerpApi and JSearch reach their listings legitimately through Google Jobs.",
            style="FieldHint.TLabel",
        ).grid(row=4, column=0, columnspan=6, sticky="w", pady=(S(8), 0))

    def _toggle_show_secrets(self) -> None:
        mask = "" if self.show_secrets_var.get() else "•"
        for entry_w in self._secret_entries:
            try:
                entry_w.configure(show=mask)
            except Exception:
                pass

    def _update_pw_length_badges(self) -> None:
        if not hasattr(self, "setting_vars"):
            return
        for pw_key, (email_key, len_var, badge) in self._pw_badges.items():
            if pw_key not in self.setting_vars or email_key not in self.setting_vars:
                continue
            is_gmail = _is_gmail_address(self.setting_vars[email_key].get())
            n = len(re.sub(r"\s+", "", str(self.setting_vars[pw_key].get() or "")))
            if n == 0:
                len_var.set("Not set")
                style = "FieldHint.TLabel"
            elif not is_gmail:
                len_var.set(f"{n} characters")
                style = "FieldOk.TLabel"
            elif n == 16:
                len_var.set("✓ 16 characters")
                style = "FieldOk.TLabel"
            elif n > 16:
                len_var.set(f"{n} characters — expected 16, click Clear")
                style = "FieldWarn.TLabel"
            else:
                len_var.set(f"{n} of 16 characters")
                style = "FieldWarn.TLabel"
            try:
                badge.configure(style=style)
            except Exception:
                pass

    def _heal_password_for_email(self, email_addr: str, working_pw: str) -> None:
        """Called when SMTP login succeeds using a healed 16-char slice so config is updated permanently."""
        em_low = (email_addr or "").strip().lower()
        if not em_low or not working_pw:
            return

        def _update_ui_and_cfg():
            c2c_em = self.setting_vars["c2c_sender_email"].get().strip().lower()
            w2_em = self.setting_vars["w2_sender_email"].get().strip().lower()
            changed = False
            if c2c_em == em_low and self.setting_vars["c2c_sender_app_password"].get() != working_pw:
                self.setting_vars["c2c_sender_app_password"].set(working_pw)
                self.config["c2c_sender_app_password"] = working_pw
                changed = True
            if w2_em == em_low and self.setting_vars["w2_sender_app_password"].get() != working_pw:
                self.setting_vars["w2_sender_app_password"].set(working_pw)
                self.config["w2_sender_app_password"] = working_pw
                changed = True
            for item in self.config.get("extra_gmail_accounts", []):
                if (item.get("email") or "").strip().lower() == em_low:
                    if item.get("app_password") != working_pw:
                        item["app_password"] = working_pw
                        changed = True
            if changed:
                save_config(self.config)
                self._update_pw_length_badges()

        self.root.after(0, _update_ui_and_cfg)

    def _on_provider_changed(self, _event=None) -> None:
        prev_prov = self._active_provider_for_key_entry
        if prev_prov:
            self.config.setdefault("provider_api_keys", {})[prev_prov] = self.provider_api_key_var.get().strip()

        new_prov = self.provider_var.get()
        self._active_provider_for_key_entry = new_prov
        self.config["ai_provider"] = new_prov

        saved_key = self.config.get("provider_api_keys", {}).get(new_prov, "")
        self.provider_api_key_var.set(saved_key)

        p_info = AI_PROVIDERS.get(new_prov, AI_PROVIDERS["Google Gemini"])
        models_list = list(_DISCOVERED_MODELS_CACHE.get(new_prov) or p_info.get("models", []))
        saved_model = self.config.get("provider_models", {}).get(new_prov) or p_info["default_model"]
        self.ws_model_combo["values"] = models_list
        self.settings_model_combo["values"] = models_list
        self.model_var.set(saved_model)
        save_config(self.config)
        self._update_sidebar_status()

    def _on_model_changed(self, _event=None) -> None:
        prov = self.provider_var.get()
        chosen_model = self.model_var.get().strip()
        if prov and chosen_model:
            if self.config.setdefault("provider_models", {}).get(prov) != chosen_model:
                self.config["provider_models"][prov] = chosen_model
                if prov == "Google Gemini":
                    self.config["gemini_model"] = chosen_model
                save_config(self.config)
        self._update_sidebar_status()

    def _on_smtp_preset_changed(self, _event=None) -> None:
        preset = self.smtp_preset_var.get()
        host, port = SMTP_PRESETS.get(preset, ("", 587))
        if host:
            self.smtp_server_var.set(host)
            self.smtp_port_var.set(str(port))

    def _refresh_provider_and_model_selectors(self) -> None:
        prov = self.provider_var.get()
        if prov not in AI_PROVIDERS:
            prov = "Google Gemini"
            self.provider_var.set(prov)
        self._active_provider_for_key_entry = prov
        p_info = AI_PROVIDERS[prov]
        models_list = list(p_info.get("models", []))
        self.ws_model_combo["values"] = models_list
        self.settings_model_combo["values"] = models_list

        saved_model = (
            self.config.get("provider_models", {}).get(prov)
            or p_info["default_model"]
        )
        self.model_var.set(saved_model)
        self.provider_api_key_var.set(
            self.config.get("provider_api_keys", {}).get(prov, "")
        )

    def _fetch_live_models_clicked(self) -> None:
        self._sync_config_from_ui()
        prov = self.provider_var.get()
        api_key = self.config.get("provider_api_keys", {}).get(prov, "")

        def _bg():
            self._log(f"🔄 Fetching live model list for [{prov}]...")
            _DISCOVERED_MODELS_CACHE.pop(prov, None)
            models = discover_provider_models_live(
                prov, api_key, self.config.get("custom_ai_base_url", "")
            )
            if models:
                def _upd():
                    self.ws_model_combo["values"] = models
                    self.settings_model_combo["values"] = models
                    if self.model_var.get() not in models:
                        self.model_var.set(models[0])
                self.root.after(0, _upd)
                self._log(
                    f"✅ Loaded {len(models)} models for [{prov}]: {', '.join(models[:8])}..."
                )
            else:
                self._log(f"⚠️ Could not fetch live models for [{prov}]; using built-in model list.")

        threading.Thread(target=_bg, daemon=True).start()

    def _test_ai_connection(self) -> None:
        self._sync_config_from_ui()
        prov = self.provider_var.get()
        mod = self.model_var.get().strip()

        def _bg():
            t0 = time.perf_counter()
            try:
                self._log(f"🧪 Testing [{prov} -> {mod}]...")
                data, used_prov, used_mod = call_universal_ai_with_failover(
                    config=self.config,
                    contents='Return JSON: {"status": "ok"}',
                    system_instruction="Respond ONLY with valid JSON.",
                    temperature=0.1,
                    log_fn=self._log,
                )
                dt = time.perf_counter() - t0
                msg = f"✅ [{used_prov} -> {used_mod}] responded in {dt:.1f}s!\nResponse: {data}"
                self._log(msg)
                self.root.after(0, lambda: messagebox.showinfo("AI Test Successful", msg))
            except Exception as exc:
                err_msg = f"❌ AI Test Failed: {exc}"
                self._log(err_msg)
                self.root.after(0, lambda: messagebox.showerror("AI Test Failed", err_msg))

        threading.Thread(target=_bg, daemon=True).start()

    def _reset_prompts_to_latest(self) -> None:
        self.gem_text.delete("1.0", tk.END)
        self.gem_text.insert("1.0", DEFAULT_GEM_INSTRUCTION)
        self.tailor_text.delete("1.0", tk.END)
        self.tailor_text.insert("1.0", DEFAULT_RESUME_TAILOR_INSTRUCTION)
        self._sync_config_from_ui()
        messagebox.showinfo(
            "Prompts Updated",
            "Loaded the latest human-tone Email & Skill-Only Resume Tailoring prompts (with Experience & Role Lock) and saved!",
        )

    def _reset_linkedin_instructions(self) -> None:
        self.linkedin_text.delete("1.0", tk.END)
        self.linkedin_text.insert("1.0", DEFAULT_LINKEDIN_INSTRUCTION)
        self.li_note_max_var.set(str(NOTE_MAX_DEFAULT))
        self.li_signoff_var.set(DEFAULT_COMMENT_SIGNOFF)
        self.li_signoff_short_var.set(DEFAULT_COMMENT_SIGNOFF_SHORT)
        self.li_dm_max_var.set(str(DM_MAX_DEFAULT))
        self._sync_config_from_ui()

    def _get_all_configured_passwords(self) -> list[str]:
        pws = []
        for k in ("c2c_sender_app_password", "w2_sender_app_password"):
            if k in self.setting_vars:
                v = _normalize_app_password(self.setting_vars[k].get(), is_gmail=True)
                if v and v not in pws:
                    pws.append(v)
        for item in self.config.get("extra_gmail_accounts", []):
            v = _normalize_app_password(item.get("app_password") or "", is_gmail=True)
            if v and v not in pws:
                pws.append(v)
        return pws

    def _get_accounts_map(self) -> dict[str, tuple[str, str]]:
        """
        Return unified map of configured sender accounts so the main application,
        Follow-Up sender, and Delivery Test ALWAYS read the exact same credentials.
        """
        accounts = {}
        c2c_email = "".join(self.setting_vars["c2c_sender_email"].get().split()).strip("\"'")
        c2c_pass = _clean_16char_app_password(
            self.setting_vars["c2c_sender_app_password"].get(),
            is_gmail=c2c_email.lower().endswith(("@gmail.com", "@googlemail.com")),
        )
        w2_email = "".join(self.setting_vars["w2_sender_email"].get().split()).strip("\"'")
        w2_pass = _clean_16char_app_password(
            self.setting_vars["w2_sender_app_password"].get(),
            is_gmail=w2_email.lower().endswith(("@gmail.com", "@googlemail.com")),
        )

        # If extra_gmail_accounts has a 16-char password for C2C or W2 while C2C/W2 box is empty, heal it
        for item in self.config.get("extra_gmail_accounts", []):
            em = "".join(str(item.get("email") or "").split()).strip("\"'")
            pw = _clean_16char_app_password(
                item.get("app_password") or "",
                is_gmail=em.lower().endswith(("@gmail.com", "@googlemail.com")),
            )
            if c2c_email and em.lower() == c2c_email.lower() and not c2c_pass and len(pw) == 16:
                c2c_pass = pw
                self.setting_vars["c2c_sender_app_password"].set(pw)
            if w2_email and em.lower() == w2_email.lower() and not w2_pass and len(pw) == 16:
                w2_pass = pw
                self.setting_vars["w2_sender_app_password"].set(pw)

        c2c_label = f"C2C Email ({c2c_email or 'Not Set'})"
        w2_label = f"W2/FT Email ({w2_email or 'Not Set'})"
        accounts[c2c_label] = (c2c_email, c2c_pass)
        accounts[w2_label] = (w2_email, w2_pass)

        for item in self.config.get("extra_gmail_accounts", []):
            em = "".join(str(item.get("email") or "").split()).strip("\"'")
            pw = _clean_16char_app_password(
                item.get("app_password") or "",
                is_gmail=em.lower().endswith(("@gmail.com", "@googlemail.com")),
            )
            if not em:
                continue
            # Avoid conflicting duplicate credentials when the email is already C2C or W2
            if c2c_email and em.lower() == c2c_email.lower():
                continue
            if w2_email and em.lower() == w2_email.lower():
                continue
            lbl = f"Extra Email ({em})"
            accounts[lbl] = (em, pw)

        return accounts

    def _resolve_sender_credentials(
        self,
        preferred_email_or_label: str = "",
        emp_type: str = "",
    ) -> tuple[str, str]:
        """Unified credential resolver used by sending, account tests, and follow-ups."""
        accounts_map = self._get_accounts_map()
        pref = (preferred_email_or_label or "").strip()

        if pref in accounts_map:
            em, pw = accounts_map[pref]
            if em and pw:
                return em, pw

        # Extract email inside parentheses if label was e.g. 'Extra Email (user@gmail.com)'
        m_paren = re.search(r"\(([a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})\)", pref)
        target_email = m_paren.group(1).lower() if m_paren else (pref.lower() if "@" in pref else "")
        if target_email:
            for _, (em, pw) in accounts_map.items():
                if em.strip().lower() == target_email and pw:
                    return em.strip(), pw.strip()

        c2c_em, c2c_pw = list(accounts_map.values())[0]
        w2_em, w2_pw = list(accounts_map.values())[1]

        emp_up = (emp_type or "").upper()
        if "C2C" in emp_up and c2c_em and c2c_pw:
            return c2c_em, c2c_pw
        if ("W2" in emp_up or "FULL" in emp_up) and w2_em and w2_pw:
            return w2_em, w2_pw

        for _, (em, pw) in accounts_map.items():
            if em and pw:
                return em, pw

        for _, (em, pw) in accounts_map.items():
            if em:
                return em, pw

        return pref, ""

    def _refresh_sender_dropdowns(self) -> None:
        accounts_map = self._get_accounts_map()
        labels = list(accounts_map.keys())
        self.c2c_sender_combo["values"] = labels
        self.w2_sender_combo["values"] = labels

        if labels:
            configured_labels = [lbl for lbl, (em, _) in accounts_map.items() if em]
            fallback_lbl = configured_labels[0] if configured_labels else labels[0]

            if self.c2c_sender_choice_var.get() not in labels or "Not Set" in self.c2c_sender_choice_var.get():
                self.c2c_sender_choice_var.set(
                    labels[0] if accounts_map[labels[0]][0] else fallback_lbl
                )
            if self.w2_sender_choice_var.get() not in labels or "Not Set" in self.w2_sender_choice_var.get():
                w2_cand = labels[1] if len(labels) > 1 else labels[0]
                self.w2_sender_choice_var.set(
                    w2_cand if accounts_map[w2_cand][0] else fallback_lbl
                )

        if hasattr(self, "extra_accounts_var"):
            extras = [em for lbl, (em, _pw) in accounts_map.items() if lbl.startswith("Extra Email") and em]
            self.extra_accounts_var.set(
                "Saved: " + ", ".join(extras) if extras else "No additional accounts saved."
            )

        if hasattr(self, "fu_sender_combo"):
            auto_lbl = "Auto (Match Row / Active C2C or W2 Email)"
            fu_values = [auto_lbl] + labels
            self.fu_sender_combo["values"] = fu_values
            if self.fu_sender_choice_var.get() not in fu_values:
                self.fu_sender_choice_var.set(auto_lbl)

    def _add_extra_gmail(self) -> None:
        em = "".join(self.extra_email_var.get().split()).strip("\"'")
        pw = _clean_16char_app_password(
            self.extra_pass_var.get(),
            is_gmail=em.lower().endswith(("@gmail.com", "@googlemail.com")),
        )
        if not em or not pw:
            messagebox.showwarning(
                "Missing Details", "Please enter both the email address and its 16-character App Password."
            )
            return

        if em.lower().endswith(("@gmail.com", "@googlemail.com")) and len(pw) != 16:
            messagebox.showerror(
                "Check App Password",
                f"Received {len(pw)} characters after removing whitespace.\n\n"
                "Expected exactly 16 characters. Paste only the generated Google App Password.",
            )
            return

        c2c_em = "".join(self.setting_vars["c2c_sender_email"].get().split()).strip("\"'")
        w2_em = "".join(self.setting_vars["w2_sender_email"].get().split()).strip("\"'")

        if c2c_em and em.lower() == c2c_em.lower():
            self.setting_vars["c2c_sender_app_password"].set(pw)
        elif w2_em and em.lower() == w2_em.lower():
            self.setting_vars["w2_sender_app_password"].set(pw)
        else:
            extra_list = list(self.config.get("extra_gmail_accounts", []))
            updated = False
            for item in extra_list:
                if (item.get("email") or "").strip().lower() == em.lower():
                    item["email"] = em
                    item["app_password"] = pw
                    updated = True
                    break
            if not updated:
                extra_list.append({"email": em, "app_password": pw})
            self.config["extra_gmail_accounts"] = extra_list

        self.extra_email_var.set("")
        self.extra_pass_var.set("")
        _WORKING_SMTP_STRATEGY.clear()
        self._sync_config_from_ui()
        self._log(f"✅ Saved 16-character App Password for {em}")

    def _clear_extra_gmails(self) -> None:
        self.config["extra_gmail_accounts"] = []
        _WORKING_SMTP_STRATEGY.clear()
        self._sync_config_from_ui()
        self._log("Cleared extra sender accounts.")

    def _open_password_test_window(self, email_key: str, password_key: str, account_label: str) -> None:
        """
        Private App Password popup: captures the password in a fresh entry, checks its length
        (16 characters for Gmail), tests SMTP login on Port 465 (SSL) and Port 587 (STARTTLS)
        in the background, and saves it into Settings and `~/.medhai_config.json` on success.
        """
        current_email = "".join(self.setting_vars[email_key].get().split()).strip("\"'")
        if not current_email:
            messagebox.showwarning(
                "Enter email first",
                f"Please enter the {account_label} email address first.",
                parent=self.root,
            )
            return

        is_gmail = _is_gmail_address(current_email)
        smtp_host = "smtp.gmail.com" if is_gmail else (self.smtp_server_var.get().strip() or "smtp.gmail.com")

        win = self._themed_toplevel(f"Set & test password — {current_email}", 540, 330, modal=True)
        win.resizable(False, False)
        frame = ttk.Frame(win, style="App.TFrame", padding=S(20))
        frame.pack(fill=tk.BOTH, expand=True)
        card = make_card(frame, account_label, current_email)
        card.pack(fill=tk.BOTH, expand=True)
        body = card.body

        ttk.Label(
            body,
            text=(
                "Paste your 16-character Google App Password — not your normal Gmail password."
                if is_gmail
                else f"Paste the SMTP / app password for this account. It will be tested against {smtp_host}."
            ),
            style="Muted.TLabel",
            wraplength=S(440),
            justify=tk.LEFT,
        ).pack(anchor="w", pady=(0, S(10)))

        password_var = tk.StringVar(value="")
        entry = ttk.Entry(body, textvariable=password_var, show="•", font=FONTS["ui"])
        entry.pack(fill=tk.X)

        show_password = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            body,
            text="Show password",
            variable=show_password,
            command=lambda: entry.configure(show="" if show_password.get() else "•"),
        ).pack(anchor="w", pady=(S(8), S(8)))

        status_var = tk.StringVar(value=f"Ready to test {smtp_host} on ports 465 (SSL) and 587 (STARTTLS).")
        ttk.Label(body, textvariable=status_var, style="Muted.TLabel", wraplength=S(440), justify=tk.LEFT).pack(
            anchor="w", fill=tk.X
        )

        buttons = ttk.Frame(body)
        buttons.pack(fill=tk.X, side=tk.BOTTOM, pady=(S(14), 0))
        state = {"busy": False}

        def finish(password: str, results: dict, err_details: list) -> None:
            state["busy"] = False
            if not win.winfo_exists():
                return
            run_btn.configure(state=tk.NORMAL)
            if any(results.values()):
                self.setting_vars[password_key].set(password)
                _WORKING_SMTP_STRATEGY.clear()
                self._sync_config_from_ui()
                summary_lines = [
                    f"Account: {current_email}",
                    f"Port 465 (SSL): {'SUCCESS' if results.get(465) else 'FAILED'}",
                    f"Port 587 (STARTTLS): {'SUCCESS' if results.get(587) else 'FAILED'}",
                    "",
                    "✅ Password verified and saved.",
                ]
                self._log("\n=== SMTP Test & Save ===\n" + "\n".join(summary_lines))
                messagebox.showinfo("Password saved", "\n".join(summary_lines), parent=win)
                password_var.set("")
                win.destroy()
            else:
                fail_msg = (
                    f"{smtp_host} rejected or could not complete login for {current_email} "
                    "on both Port 465 and Port 587.\n\n" + "\n".join(err_details)
                )
                status_var.set("Login failed — see details.")
                self._log("\n=== SMTP Test Failed ===\n" + fail_msg)
                messagebox.showerror("Authentication failed", fail_msg, parent=win)
                entry.focus_set()

        def submit(_event=None):
            if state["busy"]:
                return
            password = "".join(password_var.get().split()).strip("\"'")
            if not password or (is_gmail and len(password) != 16):
                messagebox.showerror(
                    "Check app password",
                    f"Received {len(password)} characters after removing spaces.\n\n"
                    + ("Expected exactly 16 characters. " if is_gmail else "")
                    + "Paste only the generated app password, without quotation marks.",
                    parent=win,
                )
                entry.focus_set()
                return

            state["busy"] = True
            run_btn.configure(state=tk.DISABLED)
            status_var.set(f"Testing {smtp_host} on ports 465 and 587…")

            def worker():
                results = {}
                err_details = []
                for port in (465, 587):
                    try:
                        srv = _connect_and_authenticate_single_port(
                            smtp_host=smtp_host,
                            port=port,
                            sender_email=current_email,
                            password=password,
                            use_verified_ssl=True,
                            log_fn=self._log,
                        )
                        try:
                            srv.quit()
                        except Exception:
                            pass
                        results[port] = True
                    except smtplib.SMTPAuthenticationError as auth_err:
                        results[port] = False
                        err_details.append(
                            f"Port {port}: SMTP {auth_err.smtp_code} — {_response_text(auth_err.smtp_error)}"
                        )
                    except Exception as exc:
                        results[port] = False
                        err_details.append(f"Port {port}: {type(exc).__name__}: {exc}")
                self.root.after(0, lambda: finish(password, results, err_details))

            threading.Thread(target=worker, daemon=True).start()

        def cancel():
            password_var.set("")
            win.destroy()

        run_btn = ttk.Button(buttons, text="Test & save", style="Accent.TButton", command=submit)
        run_btn.pack(side=tk.RIGHT)
        ttk.Button(buttons, text="Cancel", style="CardGhost.TButton", command=cancel).pack(
            side=tk.RIGHT, padx=(0, S(8))
        )

        win.bind("<Return>", submit)
        win.bind("<Escape>", lambda _e: cancel())
        win.protocol("WM_DELETE_WINDOW", cancel)
        win.after(100, entry.focus_set)

    def _test_smtp_connections(self) -> None:
        _WORKING_SMTP_STRATEGY.clear()
        self._sync_config_from_ui()
        accounts_map = self._get_accounts_map()
        seen_emails = set()
        configured = []
        for lbl, (em, pw) in accounts_map.items():
            if em and pw and em.lower() not in seen_emails:
                seen_emails.add(em.lower())
                configured.append((lbl, em, pw))

        if not configured:
            messagebox.showwarning(
                "No Email Configured",
                "Please enter at least one sender email address and its 16-character App Password first "
                "(or use 'Set & test' under AI & Settings → Sender accounts).",
            )
            return

        def _run_test():
            results = []
            for lbl, em, pw in configured:
                clean_pw = _clean_16char_app_password(
                    pw, is_gmail=em.lower().endswith(("@gmail.com", "@googlemail.com"))
                )
                port_statuses = []
                any_ok = False
                last_err = ""
                for port in (465, 587):
                    try:
                        srv = _connect_and_authenticate_single_port(
                            smtp_host="smtp.gmail.com"
                            if em.lower().endswith(("@gmail.com", "@googlemail.com"))
                            else (self.config["smtp_server"] or "smtp.gmail.com"),
                            port=port,
                            sender_email=em,
                            password=clean_pw,
                            use_verified_ssl=True,
                            log_fn=self._log,
                        )
                        try:
                            srv.quit()
                        except Exception:
                            pass
                        port_statuses.append(f"Port {port}: SUCCESS")
                        any_ok = True
                    except smtplib.SMTPAuthenticationError as auth_err:
                        port_statuses.append(f"Port {port}: FAILED (SMTP {auth_err.smtp_code})")
                        last_err = _response_text(auth_err.smtp_error)
                    except Exception as exc:
                        port_statuses.append(f"Port {port}: FAILED ({type(exc).__name__})")
                        last_err = str(exc)

                if any_ok:
                    results.append(
                        f"✅ {lbl} ({len(clean_pw)} chars):\n   " + " | ".join(port_statuses)
                    )
                else:
                    results.append(
                        f"❌ {lbl} ({len(clean_pw)} chars):\n   "
                        + " | ".join(port_statuses)
                        + (f"\n   Server response: {last_err}" if last_err else "")
                    )

            summary = "\n\n".join(results)
            self._log("\n=== SMTP Connection Test (Port 465 SSL & Port 587 STARTTLS) ===\n" + summary)
            self.root.after(
                0, lambda: messagebox.showinfo("SMTP Connection Test", summary)
            )

        threading.Thread(target=_run_test, daemon=True).start()

    def _send_real_test_email(self) -> None:
        """Send a real test email to the sender's own address to verify end-to-end delivery."""
        self._sync_config_from_ui()
        accounts_map = self._get_accounts_map()
        seen_emails = set()
        configured = []
        for lbl, (em, pw) in accounts_map.items():
            if em and pw and em.lower() not in seen_emails:
                seen_emails.add(em.lower())
                configured.append((lbl, em, pw))

        if not configured:
            messagebox.showwarning(
                "No Email Configured",
                "Please configure at least one email address and its App Password under AI & Settings first.",
            )
            return

        def _run_send():
            results = []
            for lbl, em, pw in configured:
                t0 = time.perf_counter()
                try:
                    msg_id = send_email_with_attachment(
                        smtp_server=self.config["smtp_server"],
                        smtp_port=int(self.config["smtp_port"] or 587),
                        sender_email=em,
                        sender_password=pw,
                        recipient_email=em,
                        subject=f"SMTP Delivery Test — {em}",
                        body=(
                            f"Hi,\n\n"
                            f"This is a live test email sent from your MedhAI application "
                            f"using {em}.\n\n"
                            f"Your SMTP configuration and App Password are working properly!"
                        ),
                        attachment_path="",
                        log_fn=self._log,
                        allow_insecure_tls=bool(self.config.get("allow_insecure_smtp_tls")),
                    )
                    dt = time.perf_counter() - t0
                    results.append(
                        f"✅ {lbl}: Sent real test email to {em} in {dt:.1f}s!\n   Message-ID: {msg_id}"
                    )
                except Exception as exc:
                    results.append(f"❌ {lbl}: {exc}")

            summary = "\n\n".join(results)
            self._log("\n=== Live Test Email Send ===\n" + summary)
            self.root.after(
                0, lambda: messagebox.showinfo("Live Test Email Results", summary)
            )

        threading.Thread(target=_run_send, daemon=True).start()

    def _browse_resume(self, target_var: tk.StringVar, config_key: str) -> None:
        prev_cwd = os.getcwd()
        try:
            file_path = filedialog.askopenfilename(
                title="Select Default Resume",
                filetypes=[
                    ("Resume Files", "*.docx *.pdf *.txt"),
                    ("Word Documents (Best for Strict Updates)", "*.docx"),
                    ("PDF Files", "*.pdf"),
                    ("Text Files", "*.txt"),
                    ("All Files", "*.*"),
                ],
            )
        finally:
            try:
                os.chdir(prev_cwd)
            except Exception:
                pass

        if file_path:
            target_var.set(file_path)
            self.config[config_key] = file_path
            save_config(self.config)
            self._refresh_history_table(force_rescan=True)
            self._log(f"Saved default resume for {config_key}: {file_path}")

    def _sync_config_from_ui(self) -> None:
        email_for_password = {
            "c2c_sender_app_password": "c2c_sender_email",
            "w2_sender_app_password": "w2_sender_email",
        }
        for key, var in self.setting_vars.items():
            if "password" in key.lower():
                em_key = email_for_password.get(key, "")
                em_val = self.setting_vars[em_key].get() if em_key in self.setting_vars else ""
                # Only apply Gmail-specific 16-character healing to Gmail accounts; other
                # providers' passwords must be kept exactly as entered.
                raw_v = _clean_16char_app_password(var.get(), is_gmail=_is_gmail_address(em_val))
            else:
                raw_v = "".join(var.get().split()).strip("\"'")
            if var.get() != raw_v:
                var.set(raw_v)
            self.config[key] = raw_v

        # Remove duplicate entries from extra_gmail_accounts that match C2C or W2 so stale passwords never linger
        c2c_em = self.config.get("c2c_sender_email", "").strip().lower()
        c2c_pw = self.config.get("c2c_sender_app_password", "").strip()
        w2_em = self.config.get("w2_sender_email", "").strip().lower()
        w2_pw = self.config.get("w2_sender_app_password", "").strip()
        deduped_extras = []
        for item in self.config.get("extra_gmail_accounts", []):
            em = "".join(str(item.get("email") or "").split()).strip("\"'")
            pw = _clean_16char_app_password(item.get("app_password") or "", is_gmail=_is_gmail_address(em))
            if not em:
                continue
            em_low = em.lower()
            if c2c_em and em_low == c2c_em:
                if not c2c_pw and pw:
                    self.config["c2c_sender_app_password"] = pw
                    self.setting_vars["c2c_sender_app_password"].set(pw)
                continue
            if w2_em and em_low == w2_em:
                if not w2_pw and pw:
                    self.config["w2_sender_app_password"] = pw
                    self.setting_vars["w2_sender_app_password"].set(pw)
                continue
            deduped_extras.append({"email": em, "app_password": pw})
        self.config["extra_gmail_accounts"] = deduped_extras

        prov = self.provider_var.get()
        mod = self.model_var.get().strip()
        key_val = self.provider_api_key_var.get().strip()

        self.config["ai_provider"] = prov
        self.config.setdefault("provider_api_keys", {})[prov] = key_val
        if mod:
            self.config.setdefault("provider_models", {})[prov] = mod
        if prov == "Google Gemini":
            self.config["gemini_api_key"] = key_val
            if mod:
                self.config["gemini_model"] = mod

        self.config["custom_ai_base_url"] = self.custom_url_var.get().strip()
        self.config["cross_provider_fallback"] = self.cross_fallback_var.get()
        self.config["smtp_server"] = self.smtp_server_var.get().strip() or "smtp.gmail.com"
        port = _safe_int(self.smtp_port_var.get(), 587)
        self.config["smtp_port"] = port if 0 < port < 65536 else 587
        self.config["batch_delay_seconds"] = max(0.0, _safe_float(self.batch_delay_var.get(), 2.0))
        self.smtp_port_var.set(str(self.config["smtp_port"]))
        self.batch_delay_var.set(f"{self.config['batch_delay_seconds']:g}")
        self.config["allow_insecure_smtp_tls"] = bool(self.allow_insecure_tls_var.get())

        self.config["c2c_resume_path"] = self.c2c_resume_var.get().strip()
        self.config["w2_resume_path"] = self.w2_resume_var.get().strip()
        self.config["tailor_c2c_resume"] = self.tailor_c2c_var.get()
        self.config["tailor_w2_resume"] = self.tailor_w2_var.get()
        self.config["convert_c2c_pdf"] = self.convert_c2c_pdf_var.get()
        self.config["convert_w2_pdf"] = self.convert_w2_pdf_var.get()
        self.config["append_c2c_sig"] = self.append_c2c_sig_var.get()
        self.config["append_w2_sig"] = self.append_w2_sig_var.get()
        self.config["c2c_signature"] = self.c2c_sig_text.get("1.0", tk.END).strip()
        self.config["w2_signature"] = self.w2_sig_text.get("1.0", tk.END).strip()
        self.config["followup_template"] = self.followup_text.get("1.0", tk.END).strip()
        self.config["gem_instructions"] = self.gem_text.get("1.0", tk.END).strip()
        self.config["resume_tailor_instructions"] = self.tailor_text.get("1.0", tk.END).strip()
        if hasattr(self, "linkedin_text"):
            self.config["linkedin_instructions"] = (
                self.linkedin_text.get("1.0", tk.END).strip() or DEFAULT_LINKEDIN_INSTRUCTION
            )
            self.config["linkedin_note_max_chars"] = max(100, min(300, _safe_int(self.li_note_max_var.get(), NOTE_MAX_DEFAULT)))
            self.config["linkedin_dm_max_chars"] = max(200, min(8000, _safe_int(self.li_dm_max_var.get(), DM_MAX_DEFAULT)))
            self.config["linkedin_contact_in_dm"] = self.li_contact_dm_var.get()
            self.config["linkedin_contact_in_comment"] = self.li_contact_comment_var.get()
            self.config["linkedin_contact_in_note"] = self.li_contact_note_var.get()
            self.config["linkedin_about_me"] = self.li_about_text.get("1.0", tk.END).strip()
            self.config["linkedin_comment_signoff"] = self.li_signoff_var.get().strip() or DEFAULT_COMMENT_SIGNOFF
            self.config["linkedin_comment_signoff_short"] = (
                self.li_signoff_short_var.get().strip() or DEFAULT_COMMENT_SIGNOFF_SHORT)
        self.config["dry_run"] = self.dry_run_var.get()
        self.config["review_before_send"] = self.review_popup_var.get()
        self.config["duplicate_guard"] = self.dup_guard_var.get()
        self.config["prompt_version"] = 5
        if hasattr(self, "_sync_discovery_config"):
            self._sync_discovery_config(save=False)
        save_config(self.config)
        self._refresh_sender_dropdowns()
        self._update_pw_length_badges()
        self._update_sidebar_status()

    def _save_all_settings(self) -> None:
        _WORKING_SMTP_STRATEGY.clear()
        self._sync_config_from_ui()
        self._refresh_history_table(force_rescan=True)
        messagebox.showinfo("Settings Saved", f"Configuration saved to {CONFIG_PATH}")
