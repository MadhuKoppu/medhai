"""Job Discovery page: search public job sources and your inbox, then send picks to Applications."""

from __future__ import annotations

import csv
import os
import re
import threading
import time
import tkinter as tk
import webbrowser
from datetime import datetime, timezone
from tkinter import filedialog, messagebox, ttk

from medhai_app.config import save_config
from medhai_app.discovery.companies import Board, detect_board, parse_board_spec
from medhai_app.discovery.directory import DIRECTORY, directory_summary
from medhai_app.discovery.engine import (
    BOARD_SOURCES,
    DIRECTORY_GROUP,
    NOT_REACHED,
    REJECT_LABELS,
    SOURCE_COMPANIES,
    SOURCE_DIRECTORY,
    SOURCE_INBOX,
    SourceSettings,
    carry_over,
    refresh_saved,
    run_discovery,
)
from medhai_app.discovery.eligibility import (
    SPONSOR_YES,
    analyze_job,
    auth_blocked_for,
    blocks_visa_holders,
    jd_missing,
    parse_min_pay,
    visa_label,
)
from medhai_app.discovery.export import export_jobs_xlsx, pay_text
from medhai_app.discovery.filters import (
    ANY,
    AUTH_CHOICES,
    CLEARANCE_CHOICES,
    JOB_TYPE_CHOICES,
    LEVEL_CHOICES,
    SPONSOR_CHOICES,
    WORK_MODE_CHOICES,
    SearchQuery,
    is_contract_type,
    split_terms,
)
from medhai_app.discovery.links import LINK_AGGREGATOR, LINK_LABELS
from medhai_app.discovery.models import Job
from medhai_app.discovery.quality import FLAG_LABELS, FREE_MAIL, assess_job, email_domain
from medhai_app.discovery.search_apis import ADZUNA_COUNTRIES
from medhai_app.discovery.store import DiscoveryStore
from medhai_app.history import load_sent_history
from medhai_app.resume import get_cached_resume_data
from medhai_app.ui.theme import PALETTE, ModernText, S, ScrollFrame, Tooltip, make_card

AGE_CHOICES = {"1 day": 1, "3 days": 3, "7 days": 7, "14 days": 14, "30 days": 30, "Any time": None}
MAX_JD_CHARS = 9000  # keeps each JD well inside AI prompt limits
_URL_RE = re.compile(r"https?://[^\s<>\"')]+")

COLUMNS = {
    # id: (heading, width, stretch, anchor)
    "flag": ("", 34, False, "center"),
    "match": ("Match", 66, False, "center"),
    "title": ("Title", 300, True, "w"),
    "company": ("Company", 150, False, "w"),
    "location": ("Location", 170, False, "w"),
    "type": ("Type", 116, False, "w"),
    "visa": ("Visa", 120, False, "w"),
    "clearance": ("Clearance", 104, False, "w"),
    "posted": ("Posted", 84, False, "w"),
    "source": ("Source", 128, False, "w"),
    "contact": ("Recruiter email", 190, False, "w"),
}
# Results views: everything, jobs you can email about, jobs you apply to on the employer's site.
VIEWS = {"all": "All", "email": "Email recruiter", "apply": "Apply on site"}


class DiscoveryMixin:
    """Job Discovery page."""

    # ------------------------------------------------------------------ build

    def _build_discovery_tab(self, parent: ttk.Frame) -> None:
        self._disc_store = DiscoveryStore()
        self._disc_jobs: list[Job] = list(self._disc_store.results)
        refresh_saved(self._disc_jobs)
        self._disc_by_iid: dict[str, Job] = {}
        self._disc_cancel: threading.Event | None = None
        self._disc_running = False
        self._disc_reports: list = []
        self._disc_sort = ("best", True)

        self.disc_status_var = tk.StringVar(value="")
        actions = self._page_header(parent, "Job Discovery", subtitle_var=self.disc_status_var)
        self.disc_report_btn = ttk.Button(actions, text="Source report", style="Ghost.TButton",
                                          command=self._disc_show_report, state=tk.DISABLED)
        self.disc_report_btn.pack(side=tk.LEFT)
        export_btn = ttk.Button(actions, text="Export ▾", style="Ghost.TButton")
        export_btn.pack(side=tk.LEFT, padx=(S(8), 0))
        menu = tk.Menu(export_btn, tearoff=0)
        menu.add_command(label="Excel workbook (.xlsx)…", command=self._disc_export_xlsx)
        menu.add_command(label="CSV (current view)…", command=self._disc_export_csv)
        export_btn.configure(command=lambda: menu.tk_popup(
            export_btn.winfo_rootx(), export_btn.winfo_rooty() + export_btn.winfo_height()))
        Tooltip(export_btn, "Excel: separate sheets for 'Email recruiters' and 'Apply on site', clickable\n"
                            "posting links, a Status drop-down and filters on every column.")
        self.disc_stop_btn = ttk.Button(actions, text="Stop", style="Danger.TButton",
                                        command=self._disc_stop, state=tk.DISABLED)
        self.disc_stop_btn.pack(side=tk.LEFT, padx=(S(8), 0))
        self.disc_find_btn = ttk.Button(actions, text="Find jobs", style="Accent.TButton", command=self._disc_start)
        self.disc_find_btn.pack(side=tk.LEFT, padx=(S(8), 0))
        Tooltip(self.disc_find_btn, "Search every selected source (F5)")

        self.disc_progress = ttk.Progressbar(parent, mode="determinate", value=0, style="Accent.Horizontal.TProgressbar")
        self.disc_progress.pack(fill=tk.X, pady=(0, S(12)))

        paned = ttk.PanedWindow(parent, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(paned, style="App.TFrame")
        scroller = ScrollFrame(left)
        scroller.canvas.configure(width=S(340))
        scroller.pack(fill=tk.BOTH, expand=True, padx=(0, S(10)))
        paned.add(left, weight=0)
        self._disc_build_criteria(scroller.inner)
        self._disc_build_sources(scroller.inner)

        right = ttk.PanedWindow(paned, orient=tk.VERTICAL)
        paned.add(right, weight=1)
        self._disc_build_results(right)
        self._disc_build_details(right)

        self._disc_render()
        self.disc_status_var.set(self._disc_idle_status())  # needs the filters built above
        self._disc_backfill_saved()

    def _disc_backfill_saved(self) -> None:
        """Results saved by an older version were never read for visa, spam or ghost signals: do it once."""
        todo = [j for j in self._disc_jobs if not j.seniority]
        if not todo:
            return
        blocked = split_terms(self.config.get("discovery_blocked", ""))

        def work():
            for j in todo:
                analyze_job(j)
                assess_job(j, blocked)
            self.root.after(0, self._disc_render)

        threading.Thread(target=work, daemon=True).start()

    def _disc_build_criteria(self, page) -> None:
        cfg = self.config
        card = make_card(page, "What to look for", "Applied to every source.")
        card.pack(fill=tk.X, pady=(0, S(14)))
        b = card.body
        b.columnconfigure(0, weight=1)

        def field(row, label, var, hint="", tip=""):
            lbl = ttk.Label(b, text=label, style="Field.TLabel")
            lbl.grid(row=row, column=0, sticky="w", pady=(S(6) if row else 0, S(3)))
            entry = ttk.Entry(b, textvariable=var)
            entry.grid(row=row + 1, column=0, sticky="ew")
            if hint:
                ttk.Label(b, text=hint, style="FieldHint.TLabel").grid(row=row + 2, column=0, sticky="w", pady=(S(2), 0))
            if tip:
                Tooltip(lbl, tip)
            return entry

        self.disc_keywords_var = tk.StringVar(value=cfg.get("discovery_keywords", ""))
        kw = field(0, "Job titles / keywords", self.disc_keywords_var,
                   "Comma-separated, e.g. java, spring boot, data engineer",
                   "A job title matches when it contains every word of any one term.\n"
                   "Skills (java, react, spring boot, java developer…) also match the description\n"
                   "of technical roles, so 'java' finds 'Backend Engineer' jobs that need Java.")
        kw.bind("<Return>", lambda _e: self._disc_start())
        self.disc_exclude_var = tk.StringVar(value=cfg.get("discovery_exclude", ""))
        field(3, "Exclude", self.disc_exclude_var, "e.g. manager, intern, principal",
              "Hide jobs whose title or company contains any of these.")
        self.disc_locations_var = tk.StringVar(value=cfg.get("discovery_locations", ""))
        field(6, "Locations", self.disc_locations_var, "e.g. Remote US, Dallas, New York  (blank = anywhere)",
              "Any one must match. 'US' also matches US states. 'Remote' matches any remote job;\n"
              "'Remote US' matches remote jobs open to the US.")

        row = ttk.Frame(b)
        row.grid(row=9, column=0, sticky="ew", pady=(S(10), 0))
        row.columnconfigure(0, weight=1)
        row.columnconfigure(1, weight=1)
        ttk.Label(row, text="Posted within", style="Field.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(row, text="Job type", style="Field.TLabel").grid(row=0, column=1, sticky="w", padx=(S(10), 0))
        age = cfg.get("discovery_max_age_days", 7)
        age_label = next((k for k, v in AGE_CHOICES.items() if v == age), "7 days")
        self.disc_age_var = tk.StringVar(value=age_label)
        ttk.Combobox(row, textvariable=self.disc_age_var, values=list(AGE_CHOICES), state="readonly", width=12).grid(
            row=1, column=0, sticky="ew", pady=(S(3), 0))
        jt = cfg.get("discovery_job_type", JOB_TYPE_CHOICES[0])
        self.disc_type_var = tk.StringVar(value=jt if jt in JOB_TYPE_CHOICES else JOB_TYPE_CHOICES[0])
        type_combo = ttk.Combobox(row, textvariable=self.disc_type_var, values=list(JOB_TYPE_CHOICES), state="readonly", width=16)
        type_combo.grid(row=1, column=1, sticky="ew", padx=(S(10), 0), pady=(S(3), 0))
        Tooltip(type_combo, "Contract includes C2C, 1099 and contract-to-hire.\n"
                            "Most company boards don't state a type, so 'Full-time' also keeps unlabeled jobs.\n"
                            "Employers' own careers sites list mostly full-time roles. For C2C, use\n"
                            "'Scan my inbox', Jooble and Google Jobs (SerpApi): that's where staffing firms post.")

        ttk.Label(row, text="Work mode", style="Field.TLabel").grid(row=2, column=0, sticky="w", pady=(S(8), 0))
        ttk.Label(row, text="Experience level", style="Field.TLabel").grid(
            row=2, column=1, sticky="w", padx=(S(10), 0), pady=(S(8), 0))
        mode = cfg.get("discovery_work_mode", ANY)
        self.disc_mode_var = tk.StringVar(value=mode if mode in WORK_MODE_CHOICES else ANY)
        mode_combo = ttk.Combobox(row, textvariable=self.disc_mode_var, values=list(WORK_MODE_CHOICES),
                                  state="readonly", width=12)
        mode_combo.grid(row=3, column=0, sticky="ew", pady=(S(3), 0))
        Tooltip(mode_combo, "Read from the location and the JD ('Hybrid - 3 days in office', 'fully remote').")
        level = cfg.get("discovery_level", ANY)
        self.disc_level_var = tk.StringVar(value=level if level in LEVEL_CHOICES else ANY)
        level_combo = ttk.Combobox(row, textvariable=self.disc_level_var, values=list(LEVEL_CHOICES),
                                   state="readonly", width=16)
        level_combo.grid(row=3, column=1, sticky="ew", padx=(S(10), 0), pady=(S(3), 0))
        Tooltip(level_combo, "From the job title: Junior / Associate, Senior / Sr / III, Lead / Staff / Principal /\n"
                             "Architect, Manager / Director. Titles with none of these count as Mid.")

        checks = ttk.Frame(b)
        checks.grid(row=10, column=0, sticky="w", pady=(S(12), 0))
        self.disc_desc_var = tk.BooleanVar(value=cfg.get("discovery_search_description", False))
        self.disc_email_only_var = tk.BooleanVar(value=cfg.get("discovery_only_with_email", False))
        self.disc_hide_applied_var = tk.BooleanVar(value=cfg.get("discovery_hide_applied", True))
        self.disc_hide_dismissed_var = tk.BooleanVar(value=cfg.get("discovery_hide_dismissed", True))
        for i, (text, var, live, tip) in enumerate((
            ("Also match keywords in the description", self.disc_desc_var, False,
             "Finds more jobs, but with more noise."),
            ("Only jobs with a recruiter email", self.disc_email_only_var, True,
             "MedhAI can only send an email when the JD includes a recruiter address."),
            ("Hide jobs I've already applied to", self.disc_hide_applied_var, True,
             "Uses your History: the posting link or recruiter email was already used."),
            ("Hide dismissed jobs", self.disc_hide_dismissed_var, True, ""),
        )):
            cb = ttk.Checkbutton(checks, text=text, variable=var,
                                 command=self._disc_render if live else None)
            cb.grid(row=i, column=0, sticky="w", pady=S(2))
            if tip:
                Tooltip(cb, tip)

        self._disc_build_requirements(page)

    def _disc_build_requirements(self, page) -> None:
        cfg = self.config
        b = None

        def label(r, c, text, tip="", span=1):
            lbl = ttk.Label(b, text=text, style="Field.TLabel")
            lbl.grid(row=r, column=c, columnspan=span, sticky="w",
                     padx=(S(10) if c else 0, 0), pady=(S(8) if r else 0, S(3)))
            if tip:
                Tooltip(lbl, tip)

        def combo(r, var, values, tip):
            cb = ttk.Combobox(b, textvariable=var, values=list(values), state="readonly")
            cb.grid(row=r, column=0, columnspan=2, sticky="ew")
            Tooltip(cb, tip)

        def check(r, text, key, default, tip=""):
            var = tk.BooleanVar(value=cfg.get(key, default))
            cb = ttk.Checkbutton(b, text=text, variable=var)
            cb.grid(row=r, column=0, columnspan=2, sticky="w", pady=(S(2), 0))
            if tip:
                Tooltip(cb, tip)
            return var

        # --- Visa & work authorization
        card = make_card(page, "Visa & work authorization", "Strict rules read from every JD.")
        card.pack(fill=tk.X, pady=(0, S(14)))
        b = card.body
        b.columnconfigure(0, weight=1)
        b.columnconfigure(1, weight=1)
        wa = cfg.get("discovery_work_auth", ANY)
        self.disc_auth_var = tk.StringVar(value=wa if wa in AUTH_CHOICES else ANY)
        label(0, 0, "My work authorization", span=2)
        combo(1, self.disc_auth_var, AUTH_CHOICES,
              "Drops every JD that rules your status out, for example:\n"
              "• H1B / OPT / CPT / TN: 'unable to sponsor', 'No H1B', 'visa independent only', 'USC/GC only'\n"
              "• H4-EAD / L2-EAD: also 'no sponsorship now or in the future', 'No EAD'\n"
              "• Green card / GC-EAD: 'US citizens only', required security clearance\n"
              "• Accepted-visa lists such as 'Visa: USC, GC, H4 EAD' drop every status not listed.\n"
              "An explicit 'H1B transfers welcome' or 'OPT/CPT OK' overrides a general rule.")
        sp = cfg.get("discovery_sponsorship", ANY)
        self.disc_sponsor_var = tk.StringVar(value=sp if sp in SPONSOR_CHOICES else ANY)
        label(2, 0, "Visa sponsorship", span=2)
        combo(3, self.disc_sponsor_var, SPONSOR_CHOICES,
              "'Exclude' drops every JD that says it won't sponsor ('unable to sponsor', 'without\n"
              "sponsorship now or in the future', 'No H1B / OPT'), that is for US citizens or green-card\n"
              "holders only ('USC/GC', 'must be a US citizen'), or that requires a security clearance.\n"
              "'Only jobs that say they sponsor' keeps just JDs that state sponsorship is available.\n"
              "The Visa column and the job details quote the sentence behind each flag.")
        cl = cfg.get("discovery_clearance", ANY)
        self.disc_clearance_var = tk.StringVar(value=cl if cl in CLEARANCE_CHOICES else ANY)
        label(4, 0, "Security clearance", span=2)
        combo(5, self.disc_clearance_var, CLEARANCE_CHOICES,
              "Finds TS/SCI, polygraph, Top Secret, Secret, DOE Q/L, Public Trust and 'must obtain a clearance'.\n"
              "'Exclude only required clearance' keeps JDs where a clearance is only preferred or a plus.")
        ttk.Frame(b, height=S(8)).grid(row=6, column=0)
        self.disc_no_c2c_var = check(7, "Exclude W2-only / no-C2C jobs", "discovery_exclude_no_c2c", False,
                                     "Drops JDs that say 'W2 only', 'No C2C', 'no third parties', 'no vendors'\n"
                                     "or 'direct candidates only'. Turn on when you work Corp-to-Corp.")
        self.disc_everify_var = check(8, "Only employers that use E-Verify", "discovery_everify_only", False,
                                      "STEM OPT extensions need an E-Verify employer. Keeps only JDs that\n"
                                      "mention E-Verify (many E-Verify employers don't say so in the JD).")
        self.disc_no_jd_var = check(9, "Hide jobs with no JD to check", "discovery_hide_no_jd", False,
                                    "Some sources give only a title or a short snippet, so sponsorship and\n"
                                    "clearance can't be checked. Tick to drop those instead of showing 'Unknown'.")

        # --- Other JD requirements
        card = make_card(page, "Strict JD checks", "Every job description is read for these.")
        card.pack(fill=tk.X, pady=(0, S(14)))
        b = card.body
        b.columnconfigure(0, weight=1)
        b.columnconfigure(1, weight=1)

        self.disc_max_years_var = tk.StringVar(value=str(cfg.get("discovery_max_years", "") or ""))
        self.disc_min_pay_var = tk.StringVar(value=str(cfg.get("discovery_min_pay", "") or ""))
        label(4, 0, "Max years asked", "Hide jobs whose JD asks for more years of experience than this.\n"
                                       "Jobs that don't say are kept. Blank = no limit.")
        label(4, 1, "Min pay", "Annual ('120k', '150000') or hourly ('65/hr').\n"
                               "Jobs that don't list pay are kept unless you tick the box below.")
        ttk.Entry(b, textvariable=self.disc_max_years_var, width=8).grid(row=5, column=0, sticky="ew")
        ttk.Entry(b, textvariable=self.disc_min_pay_var, width=10).grid(row=5, column=1, sticky="ew", padx=(S(10), 0))

        self.disc_min_match_var = tk.StringVar(value=str(cfg.get("discovery_min_match", "") or ""))
        label(6, 0, "Min resume match %", "Hide jobs whose skills match your resume less than this.\n"
                                          "Jobs with too few skills to score are kept.")
        ttk.Entry(b, textvariable=self.disc_min_match_var, width=8).grid(row=7, column=0, sticky="ew")

        self.disc_jd_must_var = tk.StringVar(value=cfg.get("discovery_jd_must", ""))
        label(8, 0, "Must mention", "Every term must appear in the title or JD, e.g. 'spring boot, aws'.", span=2)
        ttk.Entry(b, textvariable=self.disc_jd_must_var).grid(row=9, column=0, columnspan=2, sticky="ew")
        self.disc_jd_exclude_var = tk.StringVar(value=cfg.get("discovery_jd_exclude", ""))
        label(10, 0, "Skip if JD mentions", "Hide jobs whose title or JD contains any of these,\n"
                                             "e.g. 'polygraph, w2 only, no c2c, relocation'.", span=2)
        ttk.Entry(b, textvariable=self.disc_jd_exclude_var).grid(row=11, column=0, columnspan=2, sticky="ew")

        ttk.Frame(b, height=S(8)).grid(row=12, column=0)
        self.disc_pay_required_var = check(13, "Only jobs that list pay", "discovery_pay_required", False)
        self.disc_undated_var = check(14, "Hide jobs with no posted date", "discovery_hide_undated", True,
                                      "A job whose source gives no date could be months old. With 'Posted within'\n"
                                      "set, these are hidden. Untick to keep them.")
        self.disc_only_new_var = tk.BooleanVar(value=cfg.get("discovery_only_new", True))
        new_cb = ttk.Checkbutton(b, text="Never show a job twice", variable=self.disc_only_new_var)
        new_cb.grid(row=15, column=0, sticky="w", pady=(S(2), 0))
        Tooltip(new_cb, "Each search shows only jobs no earlier search found: the same job ID, or the same\n"
                        "company + title + city from any source. Remembered for a year.")
        self.disc_forget_btn = ttk.Button(b, text="Forget found jobs", style="SmallGhost.TButton",
                                          command=self._disc_forget_seen)
        self.disc_forget_btn.grid(row=15, column=1, sticky="e", pady=(S(2), 0))
        self.disc_seen_var = tk.StringVar()
        ttk.Label(b, textvariable=self.disc_seen_var, style="FieldHint.TLabel").grid(
            row=16, column=0, columnspan=2, sticky="w", pady=(S(2), 0))
        self._disc_refresh_seen()

        # --- Spam, scams and ghost jobs
        card = make_card(page, "Spam & ghost jobs", "Skip postings that aren't worth applying to.")
        card.pack(fill=tk.X, pady=(0, S(14)))
        b = card.body
        b.columnconfigure(0, weight=1)
        self.disc_skip_vars = {
            "scam": check(0, "Skip possible scams", "discovery_skip_scam", True,
                          "Interviews on Telegram / WhatsApp / Hangouts, upfront or training fees, cheques to buy\n"
                          "equipment, reshipping, 'earn $500 a day', requests for your SSN or bank details."),
            "spam": check(1, "Skip vendor spam (hotlists, bench sales)", "discovery_skip_spam", True,
                          "Staffing 'hotlists' and bench-sales mail advertise consultants: they aren't jobs.\n"
                          "Also skips shouty titles ('URGENT!!!', '$$$')."),
            "ghost": check(2, "Skip ghost / evergreen postings", "discovery_skip_ghost", True,
                           "'General application', 'Talent community / pool', 'Future opportunities', 'evergreen\n"
                           "requisition', 'not tied to a current opening': postings with no real vacancy."),
            "repost": check(3, "Skip old openings reposted as new", "discovery_skip_repost", True,
                            "The same company + title + city was first found 30+ days ago but now shows a newer\n"
                            "posted date: usually a ghost job that is bumped to look fresh."),
            "no_company": check(4, "Skip jobs that name no company", "discovery_skip_no_company", True,
                                "'Confidential', 'Our client', a blank company, or a gmail/yahoo sender."),
            "free_email": check(5, "Skip recruiters with gmail / yahoo / outlook emails", "discovery_skip_free_email",
                                True, "Real recruiters and vendors usually write from their company domain."),
            "contacted": check(6, "Skip recruiters I've already emailed", "discovery_skip_contacted", False,
                               "Uses your History: drops JDs whose recruiter email domain you already sent an\n"
                               "application to (free-mail domains are ignored)."),
            "aggregator": check(7, "Skip sign-up / lead-gen sites (Lensa, Jooble, JobLeads…)", "discovery_skip_aggregator",
                                True, "Re-listing sites that put a sign-up wall or 'create a profile' form in front of\n"
                                "the posting and then email you more listings. A job is only hidden when it has\n"
                                "no better link (company site or a real board) and no recruiter email."),
            "off_target": check(8, "Skip jobs that only mention my keyword", "discovery_skip_off_target", True,
                                "The keyword isn't in the title and most skills the JD asks for aren't on your\n"
                                "resume (under 45% match), e.g. a C++ role that lists Java as a plus."),
        }
        lbl = ttk.Label(b, text="Block list", style="Field.TLabel")
        lbl.grid(row=9, column=0, sticky="w", pady=(S(10), S(3)))
        Tooltip(lbl, "One per line or comma-separated: a company name ('Acme Staffing'), an email domain\n"
                     "('spamvendor.com') or a website. Matching jobs never show up. 'Block' in the\n"
                     "job details adds to this list.")
        box = ModernText(b, height=3, mono=True)
        box.grid(row=10, column=0, sticky="ew")
        self.disc_blocked_text = box.text
        self.disc_blocked_text.insert("1.0", cfg.get("discovery_blocked", ""))
        self.disc_blocked_text.bind("<KeyRelease>", lambda _e: self._disc_schedule_render())

        # Every criteria change re-filters the results on screen (debounced), no new search needed.
        for var in (self.disc_age_var, self.disc_type_var, self.disc_mode_var, self.disc_level_var,
                    self.disc_locations_var, self.disc_exclude_var, self.disc_auth_var, self.disc_sponsor_var,
                    self.disc_clearance_var, self.disc_no_c2c_var, self.disc_everify_var, self.disc_no_jd_var,
                    self.disc_max_years_var, self.disc_min_pay_var, self.disc_min_match_var, self.disc_jd_must_var,
                    self.disc_jd_exclude_var, self.disc_pay_required_var, self.disc_undated_var,
                    *self.disc_skip_vars.values()):
            var.trace_add("write", lambda *_: self._disc_schedule_render())

    def _disc_refresh_seen(self) -> None:
        if hasattr(self, "disc_seen_var"):
            n = self._disc_store.seen_count()
            self.disc_seen_var.set(f"{n:,} jobs found so far" if n else "No jobs found yet")

    def _disc_forget_seen(self) -> None:
        n = self._disc_store.seen_count()
        if not n:
            return
        if not messagebox.askyesno(
            "Forget found jobs",
            f"Forget the {n:,} jobs earlier searches found? The next search can show them again.\n\n"
            "Jobs you dismissed or marked applied stay that way.",
        ):
            return
        self._disc_store.forget_seen()
        threading.Thread(target=self._disc_store.save, daemon=True).start()
        self._disc_refresh_seen()
        self._disc_render()

    def _disc_build_sources(self, page) -> None:
        cfg = self.config
        enabled = set(cfg.get("discovery_sources") or [])
        self.disc_source_vars: dict[str, tk.BooleanVar] = {}

        def src_var(sid):
            var = tk.BooleanVar(value=sid in enabled)
            self.disc_source_vars[sid] = var
            return var

        # --- Built-in employers
        card = make_card(page, "Top employers", "Free, no key. Full job descriptions straight from the employer.")
        card.pack(fill=tk.X, pady=(0, S(14)))
        b = card.body
        b.columnconfigure(0, weight=1)
        dir_cb = ttk.Checkbutton(b, text=f"Search {len(DIRECTORY)} built-in employers",
                                 variable=src_var(SOURCE_DIRECTORY))
        dir_cb.grid(row=0, column=0, sticky="w")
        ttk.Button(b, text="View list", style="SmallGhost.TButton",
                   command=lambda: self._disc_text_dialog("Built-in employers", directory_summary())).grid(
            row=0, column=1, sticky="e")
        ttk.Label(
            b, text="Banks, insurers, healthcare, defense, retail and tech companies (JPMorgan Chase, Capital One, "
                    "Citi, Walmart, Amazon, Visa, Stripe…) read from their public careers feeds.",
            style="FieldHint.TLabel", wraplength=S(300), justify=tk.LEFT,
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(S(6), 0))
        Tooltip(dir_cb, "Workday, Oracle Cloud, Amazon, Greenhouse, Lever, Ashby and SmartRecruiters careers sites.\n"
                        "A search stops after about 4 minutes, because careers sites limit how fast they\n"
                        "can be read. Employers it did not reach go first next time.")

        # --- Company career pages
        card = make_card(page, "Your companies", "Add any employer's careers page.")
        card.pack(fill=tk.X, pady=(0, S(14)))
        b = card.body
        b.columnconfigure(0, weight=1)
        companies_cb = ttk.Checkbutton(b, text="Search these companies", variable=src_var(SOURCE_COMPANIES))
        companies_cb.grid(row=0, column=0, sticky="w")
        box = ModernText(b, height=6, mono=True)
        box.grid(row=1, column=0, sticky="ew", pady=(S(8), S(4)))
        self.disc_companies_text = box.text
        self.disc_companies_text.insert("1.0", cfg.get("discovery_companies", ""))
        ttk.Label(
            b, text="One per line: a company name (auto-detected) or its careers-page URL. "
                    "Workday and Oracle sites need the URL, unless built in.",
            style="FieldHint.TLabel", wraplength=S(300), justify=tk.LEFT,
        ).grid(row=2, column=0, sticky="w")
        btns = ttk.Frame(b)
        btns.grid(row=3, column=0, sticky="w", pady=(S(8), 0))
        check_btn = ttk.Button(btns, text="Check companies", style="SmallGhost.TButton",
                               command=self._disc_check_companies)
        check_btn.pack(side=tk.LEFT)
        ttk.Button(btns, text="Add examples", style="SmallGhost.TButton",
                   command=self._disc_add_examples).pack(side=tk.LEFT, padx=(S(8), 0))
        Tooltip(check_btn, "Find which careers system each company uses and confirm it has a public feed.")
        Tooltip(
            companies_cb,
            "Supported: Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Recruitee, Workday, Oracle Cloud.\n"
            "Examples:  Stripe   |   https://jobs.lever.co/palantir   |\n"
            "https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite",
        )

        # --- Job boards
        card = make_card(page, "Job boards", "Free, no key. Mostly remote roles; Hacker News posts often list an email.")
        card.pack(fill=tk.X, pady=(0, S(14)))
        b = card.body
        for i, (sid, (label, _fn)) in enumerate(BOARD_SOURCES.items()):
            ttk.Checkbutton(b, text=label, variable=src_var(sid)).grid(
                row=i // 2, column=i % 2, sticky="w", padx=(0, S(26)), pady=S(2))

        # --- Search APIs
        card = make_card(page, "Search APIs", "Many employers at once; free API key in AI & Settings.")
        card.pack(fill=tk.X, pady=(0, S(14)))
        b = card.body
        b.columnconfigure(1, weight=1)
        self._disc_key_labels: dict[str, ttk.Label] = {}
        key_sources = (
            ("jooble", "Jooble", "Staffing agencies and re-listed jobs. Every link goes through a sign-up site, so it is\n"
                                 "skipped while 'Skip sign-up / lead-gen sites' is on."),
            ("serpapi", "Google Jobs (SerpApi)", "Google's job search: LinkedIn, Indeed, ZipRecruiter, Dice and company sites."),
            ("jsearch", "JSearch (Google for Jobs)", "Includes LinkedIn, Indeed, Glassdoor and company-site listings."),
            ("adzuna", "Adzuna", "Re-lists other job sites with short snippets. Skipped while 'Skip sign-up / lead-gen sites' is on."),
            ("usajobs", "USAJobs", "US federal government jobs."),
        )
        for i, (sid, label, tip) in enumerate(key_sources):
            cb = ttk.Checkbutton(b, text=label, variable=src_var(sid))
            cb.grid(row=i, column=0, sticky="w", pady=S(2))
            Tooltip(cb, tip)
            status = ttk.Label(b, text="", style="FieldHint.TLabel")
            status.grid(row=i, column=1, sticky="e", padx=(S(8), 0))
            self._disc_key_labels[sid] = status
        crow = ttk.Frame(b)
        crow.grid(row=len(key_sources), column=0, columnspan=2, sticky="ew", pady=(S(8), 0))
        ttk.Label(crow, text="Country", style="Field.TLabel").pack(side=tk.LEFT)
        self.disc_country_var = tk.StringVar(value=cfg.get("discovery_country", "us"))
        ttk.Combobox(crow, textvariable=self.disc_country_var, values=list(ADZUNA_COUNTRIES),
                     state="readonly", width=5).pack(side=tk.LEFT, padx=(S(8), 0))
        ttk.Button(crow, text="Add keys…", style="SmallGhost.TButton",
                   command=lambda: self._select_page(1)).pack(side=tk.RIGHT)
        self._disc_refresh_key_status()

        # --- Inbox
        card = make_card(page, "Recruiter emails (C2C)", "JDs recruiters sent to your sender accounts.")
        card.pack(fill=tk.X)
        b = card.body
        b.columnconfigure(0, weight=1)
        ttk.Checkbutton(b, text="Scan my inbox", variable=src_var(SOURCE_INBOX)).grid(row=0, column=0, sticky="w")
        irow = ttk.Frame(b)
        irow.grid(row=1, column=0, sticky="w", pady=(S(8), 0))
        ttk.Label(irow, text="Look back", style="Field.TLabel").pack(side=tk.LEFT)
        self.disc_inbox_days_var = tk.StringVar(value=str(cfg.get("discovery_inbox_days", 7)))
        ttk.Entry(irow, textvariable=self.disc_inbox_days_var, width=4).pack(side=tk.LEFT, padx=(S(8), S(4)))
        ttk.Label(irow, text="days, up to", style="Muted.TLabel").pack(side=tk.LEFT)
        self.disc_inbox_max_var = tk.StringVar(value=str(cfg.get("discovery_inbox_max", 200)))
        ttk.Entry(irow, textvariable=self.disc_inbox_max_var, width=5).pack(side=tk.LEFT, padx=(S(6), S(4)))
        ttk.Label(irow, text="emails", style="Muted.TLabel").pack(side=tk.LEFT)
        ttk.Label(
            b, text="Read-only over IMAP with your sender accounts' app passwords. Nothing is marked as read, "
                    "moved or sent. These JDs usually include the recruiter's email.",
            style="FieldHint.TLabel", wraplength=S(300), justify=tk.LEFT,
        ).grid(row=2, column=0, sticky="w", pady=(S(8), 0))

    def _disc_build_results(self, right) -> None:
        P = PALETTE
        card = make_card(right, "Results")
        self.disc_filter_var = tk.StringVar()
        ent = ttk.Entry(card.actions, textvariable=self.disc_filter_var, width=28)
        ent.pack(side=tk.RIGHT)
        ttk.Label(card.actions, text="Filter", style="Field.TLabel").pack(side=tk.RIGHT, padx=(0, S(8)))
        self.disc_filter_var.trace_add("write", lambda *_: self._disc_render())
        self.disc_count_var = tk.StringVar(value="")
        ttk.Label(card.actions, textvariable=self.disc_count_var, style="Muted.TLabel").pack(
            side=tk.RIGHT, padx=(0, S(16)))

        # Always-visible action row: acts on the selected rows.
        send = ttk.Frame(card.body)
        send.pack(side=tk.BOTTOM, fill=tk.X, pady=(S(10), 0))
        ttk.Label(send, text="Send selected to Applications", style="Field.TLabel").pack(side=tk.LEFT)
        auto_btn = ttk.Button(send, text="Auto by job type", style="SmallAccent.TButton",
                              command=lambda: self._disc_send_selected("auto"))
        auto_btn.pack(side=tk.RIGHT)
        Tooltip(auto_btn, "Contract and C2C jobs go to the Contract panel, everything else to Full-time.")
        ttk.Button(send, text="Full-time (W2)", style="SmallGhost.TButton",
                   command=lambda: self._disc_send_selected("w2")).pack(side=tk.RIGHT, padx=(0, S(6)))
        ttk.Button(send, text="Contract (C2C)", style="SmallGhost.TButton",
                   command=lambda: self._disc_send_selected("c2c")).pack(side=tk.RIGHT, padx=(0, S(6)))

        views = ttk.Frame(card.body)
        views.pack(side=tk.TOP, fill=tk.X, pady=(0, S(8)))
        view = self.config.get("discovery_view", "all")
        self._disc_view = view if view in VIEWS else "all"
        self._disc_view_btns: dict[str, ttk.Button] = {}
        for vid, text in VIEWS.items():
            btn = ttk.Button(views, text=text, style="SmallGhost.TButton", command=lambda v=vid: self._disc_set_view(v))
            btn.pack(side=tk.LEFT, padx=(0, S(6)))
            self._disc_view_btns[vid] = btn
        Tooltip(self._disc_view_btns["email"], "Jobs whose JD includes a recruiter email: send them to Applications\n"
                                               "and MedhAI emails your tailored resume.")
        Tooltip(self._disc_view_btns["apply"], "Jobs without a recruiter email: open the posting and apply on the\n"
                                               "employer's site, then 'Applied'. Export to Excel to work through later.")

        wrap = ttk.Frame(card.body)
        wrap.pack(fill=tk.BOTH, expand=True)
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        tree = ttk.Treeview(wrap, columns=list(COLUMNS), show="headings", selectmode="extended", height=8)
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        hsb = ttk.Scrollbar(wrap, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns", padx=(S(4), 0))
        hsb.grid(row=1, column=0, sticky="ew", pady=(S(4), 0))
        for col, (label, width, stretch, anchor) in COLUMNS.items():
            tree.heading(col, text=label, anchor=anchor if anchor == "center" else "w",
                         command=lambda c=col: self._disc_sort_by(c))
            tree.column(col, width=S(width), minwidth=S(30), stretch=stretch, anchor=anchor)
        tree.tag_configure("odd", background=P["surface_alt"])
        tree.tag_configure("even", background=P["surface"])
        tree.tag_configure("new", foreground=P["text"])
        tree.tag_configure("seen", foreground=P["text_muted"])
        tree.tag_configure("applied", foreground=P["success"])
        tree.tag_configure("dismissed", foreground=P["text_faint"])
        tree.bind("<<TreeviewSelect>>", lambda _e: self._disc_show_selected())
        tree.bind("<Double-1>", lambda _e: self._disc_open_posting())
        tree.bind("<Return>", lambda _e: self._disc_open_posting())
        tree.bind("<Delete>", lambda _e: self._disc_toggle_dismiss())
        tree.bind("<Control-a>", lambda _e: (tree.selection_set(tree.get_children()), "break")[1])
        self.disc_tree = tree
        Tooltip(tree, "● new since your last search   ✓ already applied\n"
                      "Double-click: open posting   Delete: dismiss   Ctrl+A: select all", delay_ms=1200)
        right.add(card, weight=3)

    def _disc_build_details(self, right) -> None:
        card = make_card(right, "Job details")
        btn_bar = card.actions
        self.disc_open_btn = ttk.Button(btn_bar, text="Open", style="SmallGhost.TButton", width=-4,
                                        command=self._disc_open_posting)
        self.disc_open_btn.pack(side=tk.LEFT)
        Tooltip(self.disc_open_btn, "Open the posting in your browser (or double-click the row).")
        ttk.Button(btn_bar, text="Copy JD", style="SmallGhost.TButton", width=-4, command=self._disc_copy_jd).pack(
            side=tk.LEFT, padx=(S(6), 0))
        li_btn = ttk.Button(btn_bar, text="LinkedIn…", style="SmallGhost.TButton", width=-4,
                            command=self._disc_linkedin_selected)
        li_btn.pack(side=tk.LEFT, padx=(S(6), 0))
        Tooltip(li_btn, "Write a LinkedIn connection note or DM for the selected job(s): for jobs with no\n"
                        "recruiter email, message the recruiter or hiring manager on LinkedIn instead.")
        self.disc_dismiss_btn = ttk.Button(btn_bar, text="Dismiss", style="SmallGhost.TButton", width=-4,
                                           command=self._disc_toggle_dismiss)
        self.disc_dismiss_btn.pack(side=tk.LEFT, padx=(S(6), 0))
        self.disc_applied_btn = ttk.Button(btn_bar, text="Applied", style="SmallGhost.TButton", width=-4,
                                           command=self._disc_toggle_applied)
        self.disc_applied_btn.pack(side=tk.LEFT, padx=(S(6), 0))
        Tooltip(self.disc_applied_btn, "For jobs you applied to on the employer's site. Applied jobs are hidden\n"
                                       "while 'Hide jobs I've already applied to' is ticked.")
        block_btn = ttk.Button(btn_bar, text="Block", style="SmallGhost.TButton", width=-4,
                               command=self._disc_block_selected)
        block_btn.pack(side=tk.LEFT, padx=(S(6), 0))
        Tooltip(block_btn, "Adds the company (or the recruiter's email domain) to the block list in\n"
                           "'Spam & ghost jobs': its jobs disappear now and never come back.")

        body = card.body
        body.columnconfigure(0, weight=1)
        body.rowconfigure(2, weight=1)
        self.disc_meta_var = tk.StringVar(value="Select a job to see its description.")
        meta = ttk.Label(body, textvariable=self.disc_meta_var, style="Muted.TLabel", justify=tk.LEFT)
        meta.grid(row=0, column=0, sticky="ew")
        meta.bind("<Configure>", lambda e: meta.configure(wraplength=max(S(200), e.width)))
        self.disc_skills_var = tk.StringVar(value="")
        skills = ttk.Label(body, textvariable=self.disc_skills_var, style="FieldHint.TLabel", justify=tk.LEFT)
        skills.grid(row=1, column=0, sticky="ew", pady=(S(4), S(8)))
        skills.bind("<Configure>", lambda e: skills.configure(wraplength=max(S(200), e.width)))
        viewer = ModernText(body, height=5, readonly=True)
        viewer.grid(row=2, column=0, sticky="nsew")
        self.disc_viewer = viewer.text

        right.add(card, weight=2)

    # ------------------------------------------------------------------ settings

    def _disc_idle_status(self) -> str:
        last = getattr(self, "_disc_store", None) and self._disc_store.last_run
        if last:
            try:
                when = datetime.fromisoformat(last).astimezone().strftime("%b %d, %H:%M")
                saved = len(self._disc_jobs)
                if saved and not self._disc_base_jobs():
                    return f"Last search {when} · all {saved} saved jobs are now hidden (too old or filtered out): search again"
                return f"Last search {when} · {saved} jobs saved"
            except ValueError:
                pass
        return "Find openings on company career pages, job boards, search APIs and your inbox."

    def _disc_refresh_key_status(self) -> None:
        if not hasattr(self, "_disc_key_labels"):
            return
        cfg = self.config
        have = {
            "adzuna": bool(cfg.get("adzuna_app_id") and cfg.get("adzuna_app_key")),
            "jsearch": bool(cfg.get("jsearch_api_key")),
            "usajobs": bool(cfg.get("usajobs_api_key") and cfg.get("usajobs_email")),
            "jooble": bool(cfg.get("jooble_api_key")),
            "serpapi": bool(cfg.get("serpapi_api_key")),
        }
        for sid, lbl in self._disc_key_labels.items():
            lbl.configure(text="key added" if have[sid] else "needs key",
                          style="FieldOk.TLabel" if have[sid] else "FieldHint.TLabel")

    def _sync_discovery_config(self, save: bool = True) -> None:
        if not hasattr(self, "disc_keywords_var"):
            return
        cfg = self.config
        cfg.update(self._disc_read_criteria())
        # Show the cleaned-up values (e.g. an unreadable 'Min pay' is cleared).
        self.disc_max_years_var.set(cfg["discovery_max_years"])
        self.disc_min_match_var.set(cfg["discovery_min_match"])
        if self.disc_min_pay_var.get().strip() and not cfg["discovery_min_pay"]:
            self.disc_min_pay_var.set("")
        cfg["discovery_view"] = self._disc_view
        cfg["discovery_hide_applied"] = bool(self.disc_hide_applied_var.get())
        cfg["discovery_hide_dismissed"] = bool(self.disc_hide_dismissed_var.get())
        cfg["discovery_sources"] = [sid for sid, var in self.disc_source_vars.items() if var.get()]
        cfg["discovery_companies"] = self.disc_companies_text.get("1.0", tk.END).strip()
        cfg["discovery_country"] = self.disc_country_var.get() or "us"
        cfg["discovery_inbox_days"] = max(1, min(90, _int(self.disc_inbox_days_var.get(), 7)))
        cfg["discovery_inbox_max"] = max(10, min(2000, _int(self.disc_inbox_max_var.get(), 200)))
        self.disc_inbox_days_var.set(str(cfg["discovery_inbox_days"]))
        self.disc_inbox_max_var.set(str(cfg["discovery_inbox_max"]))
        self._disc_refresh_key_status()
        if save:
            save_config(cfg)

    def _disc_read_criteria(self) -> dict:
        """The search criteria as config values, read from the controls without changing them."""
        years = _int(self.disc_max_years_var.get(), -1)
        pay = self.disc_min_pay_var.get().strip()
        match = _int(self.disc_min_match_var.get(), -1)
        mode = self.disc_mode_var.get()
        crit = {
            "discovery_keywords": self.disc_keywords_var.get().strip(),
            "discovery_exclude": self.disc_exclude_var.get().strip(),
            "discovery_locations": self.disc_locations_var.get().strip(),
            "discovery_max_age_days": AGE_CHOICES.get(self.disc_age_var.get(), 7),
            "discovery_job_type": self.disc_type_var.get(),
            "discovery_work_mode": mode,
            "discovery_remote_only": mode == "Remote",
            "discovery_level": self.disc_level_var.get(),
            "discovery_sponsorship": self.disc_sponsor_var.get(),
            "discovery_clearance": self.disc_clearance_var.get(),
            "discovery_work_auth": self.disc_auth_var.get(),
            "discovery_exclude_no_c2c": bool(self.disc_no_c2c_var.get()),
            "discovery_everify_only": bool(self.disc_everify_var.get()),
            "discovery_hide_no_jd": bool(self.disc_no_jd_var.get()),
            "discovery_max_years": "" if years < 0 else str(min(years, 40)),
            "discovery_min_pay": pay if parse_min_pay(pay) else "",
            "discovery_min_match": "" if match <= 0 else str(min(match, 100)),
            "discovery_pay_required": bool(self.disc_pay_required_var.get()),
            "discovery_hide_undated": bool(self.disc_undated_var.get()),
            "discovery_jd_must": self.disc_jd_must_var.get().strip(),
            "discovery_jd_exclude": self.disc_jd_exclude_var.get().strip(),
            "discovery_only_new": bool(self.disc_only_new_var.get()),
            "discovery_search_description": bool(self.disc_desc_var.get()),
            "discovery_only_with_email": bool(self.disc_email_only_var.get()),
            "discovery_blocked": self.disc_blocked_text.get("1.0", tk.END).strip(),
        }
        for key, var in self.disc_skip_vars.items():
            crit[f"discovery_skip_{key}"] = bool(var.get())
        return crit

    def _disc_contacted_domains(self) -> frozenset:
        """Company email domains you already applied to (from History), cached for live filtering."""
        if getattr(self, "_disc_contacted_cache", None) is None:
            _urls, emails = self._disc_applied_sets()
            self._disc_contacted_cache = frozenset(
                d for d in (email_domain(e) for e in emails) if d and d not in FREE_MAIL)
        return self._disc_contacted_cache

    def _disc_build_query(self, crit: dict | None = None) -> SearchQuery:
        cfg = crit or self.config
        return SearchQuery(
            keywords=split_terms(cfg["discovery_keywords"]),
            exclude=split_terms(cfg["discovery_exclude"]),
            locations=split_terms(cfg["discovery_locations"]),
            max_age_days=cfg["discovery_max_age_days"],
            job_type=cfg["discovery_job_type"],
            search_description=cfg["discovery_search_description"],
            only_with_email=cfg["discovery_only_with_email"],
            work_mode=cfg["discovery_work_mode"],
            sponsorship=cfg["discovery_sponsorship"],
            clearance=cfg["discovery_clearance"],
            level=cfg["discovery_level"],
            max_years=int(cfg["discovery_max_years"]) if cfg["discovery_max_years"] else None,
            min_pay=parse_min_pay(cfg["discovery_min_pay"]),
            pay_required=cfg["discovery_pay_required"],
            jd_must=split_terms(cfg["discovery_jd_must"]),
            jd_exclude=split_terms(cfg["discovery_jd_exclude"]),
            min_match=int(cfg["discovery_min_match"]) if cfg["discovery_min_match"] else None,
            only_new=cfg["discovery_only_new"],
            hide_undated=cfg["discovery_hide_undated"],
            work_auth=cfg["discovery_work_auth"],
            exclude_no_c2c=cfg["discovery_exclude_no_c2c"],
            everify_only=cfg["discovery_everify_only"],
            hide_no_jd=cfg["discovery_hide_no_jd"],
            skip_scam=cfg["discovery_skip_scam"],
            skip_spam=cfg["discovery_skip_spam"],
            skip_ghost=cfg["discovery_skip_ghost"],
            skip_repost=cfg["discovery_skip_repost"],
            skip_no_company=cfg["discovery_skip_no_company"],
            skip_free_email=cfg["discovery_skip_free_email"],
            skip_aggregator=cfg.get("discovery_skip_aggregator", True),
            skip_off_target=cfg.get("discovery_skip_off_target", True),
            blocked=split_terms(cfg["discovery_blocked"]),
            skip_domains=self._disc_contacted_domains() if cfg["discovery_skip_contacted"] else frozenset(),
        )

    def _disc_schedule_render(self) -> None:
        """Re-filter the list shortly after the user stops changing criteria (keeps typing smooth)."""
        if not hasattr(self, "disc_tree"):
            return
        pending = getattr(self, "_disc_render_job", None)
        if pending:
            self.root.after_cancel(pending)
        self._disc_render_job = self.root.after(250, self._disc_render)

    def _disc_build_sources_settings(self) -> SourceSettings:
        cfg = self.config
        inbox_accounts = []
        if SOURCE_INBOX in cfg["discovery_sources"]:
            seen = set()
            for email_addr, pw in self._get_accounts_map().values():
                if email_addr and pw and email_addr.lower() not in seen:
                    seen.add(email_addr.lower())
                    inbox_accounts.append((email_addr, pw))
        return SourceSettings(
            enabled=set(cfg["discovery_sources"]),
            companies=[ln for ln in cfg["discovery_companies"].splitlines() if ln.strip()],
            adzuna_app_id=cfg.get("adzuna_app_id", ""),
            adzuna_app_key=cfg.get("adzuna_app_key", ""),
            adzuna_country=cfg["discovery_country"],
            jsearch_key=cfg.get("jsearch_api_key", ""),
            jsearch_country=cfg["discovery_country"],
            usajobs_key=cfg.get("usajobs_api_key", ""),
            usajobs_email=cfg.get("usajobs_email", ""),
            jooble_key=cfg.get("jooble_api_key", ""),
            serpapi_key=cfg.get("serpapi_api_key", ""),
            inbox_accounts=inbox_accounts,
            inbox_days=cfg["discovery_inbox_days"],
            inbox_max=cfg["discovery_inbox_max"],
            smtp_host=str(cfg.get("smtp_server", "")),
            allow_insecure_tls=bool(cfg.get("allow_insecure_smtp_tls")),
        )

    def _disc_resume_text(self) -> str:
        parts = []
        for key in ("c2c_resume_path", "w2_resume_path"):
            path = (self.config.get(key) or "").strip()
            if path:
                try:
                    parts.append(get_cached_resume_data(path)[0])
                except Exception:
                    pass
        return "\n".join(dict.fromkeys(parts))

    def _disc_applied_sets(self) -> tuple[set[str], set[str]]:
        urls, emails = set(), set()
        try:
            for row in load_sent_history(self.config):
                emails.add((row.get("recipient_email") or "").strip().lower())
                urls.update(u.rstrip(".,;") for u in _URL_RE.findall(row.get("jd_text") or ""))
        except Exception:
            pass
        emails.discard("")
        return urls, emails

    # ------------------------------------------------------------------ search

    def _disc_start(self) -> None:
        if self._disc_running:
            return
        self._sync_config_from_ui()  # saves all settings, including this page's
        cfg = self.config
        if not cfg["discovery_sources"]:
            messagebox.showwarning("Job Discovery", "Select at least one source on the left.")
            return
        if SOURCE_COMPANIES in cfg["discovery_sources"] and not cfg["discovery_companies"].strip() \
                and len(cfg["discovery_sources"]) == 1:
            messagebox.showwarning("Job Discovery", "Add at least one company, or select another source.")
            return
        self._disc_contacted_cache = None  # History may have changed since the last search
        query = self._disc_build_query()
        if not query.keywords and not messagebox.askyesno(
            "No keywords",
            "Without keywords every job from the selected sources is returned, which can be thousands.\n\nContinue?",
        ):
            return
        settings = self._disc_build_sources_settings()
        resume_text = self._disc_resume_text()
        applied_urls, applied_emails = self._disc_applied_sets()

        self._disc_running = True
        self._disc_cancel = threading.Event()
        self.disc_find_btn.configure(state=tk.DISABLED)
        self.disc_stop_btn.configure(state=tk.NORMAL)
        self.disc_progress.configure(mode="indeterminate")
        self.disc_progress.start(12)
        self.disc_status_var.set("Starting search…")
        started = time.perf_counter()
        cancel = self._disc_cancel

        def progress(msg: str) -> None:
            self.root.after(0, lambda: self.disc_status_var.set(msg))

        def task_done(done: int, total: int) -> None:
            def upd():
                if total and str(self.disc_progress.cget("mode")) != "determinate":
                    self.disc_progress.stop()
                    self.disc_progress.configure(mode="determinate", maximum=total)
                if total:
                    self.disc_progress.configure(value=done)
            self.root.after(0, upd)

        def worker():
            try:
                result = run_discovery(
                    query, settings, self._disc_store, resume_text=resume_text,
                    applied_urls=applied_urls, applied_emails=applied_emails,
                    progress=progress, on_task_done=task_done, cancel=cancel,
                )
                err = None
            except Exception as exc:
                result, err = None, exc
            self.root.after(0, lambda: self._disc_finish(result, err, time.perf_counter() - started, query))

        threading.Thread(target=worker, daemon=True).start()

    def _disc_stop(self) -> None:
        if self._disc_cancel is not None:
            self._disc_cancel.set()
            self.disc_status_var.set("Stopping after the current requests…")
            self.disc_stop_btn.configure(state=tk.DISABLED)

    def _disc_finish(self, result, err, seconds: float, query: SearchQuery) -> None:
        self._disc_running = False
        self.disc_progress.stop()
        self.disc_progress.configure(mode="determinate", value=0)
        self.disc_find_btn.configure(state=tk.NORMAL)
        self.disc_stop_btn.configure(state=tk.DISABLED)
        if err is not None:
            if err.__class__.__name__ == "Cancelled":
                self.disc_status_var.set("Search stopped.")
                return
            self.disc_status_var.set(f"Search failed: {err}")
            messagebox.showerror("Job Discovery", f"Search failed:\n{err}")
            return

        store = self._disc_store
        older = carry_over(self._disc_jobs, result.jobs, query) if query.only_new else []
        self._disc_jobs = result.jobs + older
        self._disc_reports = result.reports
        store.results = self._disc_jobs
        store.mark_seen(result.jobs)
        store.last_run = datetime.now(timezone.utc).isoformat()
        threading.Thread(target=store.save, daemon=True).start()
        self._disc_refresh_seen()

        failed = [r for r in result.reports if r.error and r.error != "Stopped"]
        new = sum(1 for j in result.jobs if j.is_new)
        with_email = sum(1 for j in result.jobs if j.contact)
        waiting = sum(1 for r in result.reports if r.note == NOT_REACHED)
        sources_ok = sum(1 for r in result.reports if not r.error and not r.note)
        status = (f"{len(result.jobs)} jobs" + (" new" if query.only_new else f" · {new} new")
                  + (f" · {len(older)} still open from earlier" if older else "")
                  + f" · {with_email} to email · {len(result.jobs) - with_email} to apply on site · "
                  f"{sources_ok} source(s) searched in {seconds:.0f}s")
        if failed:
            status += f" · {len(failed)} issue(s), see Source report"
        if waiting:
            status += f" · {waiting} employer(s) left for the next search"
        if result.cancelled:
            status = "Stopped early · " + status
        self.disc_status_var.set(status)
        self.disc_report_btn.configure(state=tk.NORMAL)
        self._disc_funnel = (result.total_fetched, dict(result.funnel), len(result.jobs))
        self._disc_sort = ("best", True)
        self._disc_render()
        self._log(f"🔎 Job Discovery: {status} ({result.total_fetched} postings scanned).")
        if not result.jobs and not result.cancelled:
            self._disc_text_dialog("No matching jobs", self._disc_zero_help(result.total_fetched, result.funnel))

    def _disc_funnel_text(self, fetched: int, funnel: dict) -> str:
        lines = [f"{fetched:,} postings fetched"]
        for key, label in REJECT_LABELS.items():
            if funnel.get(key):
                lines.append(f"  − {funnel[key]:,} {label}")
        if funnel.get("duplicates"):
            lines.append(f"  − {funnel['duplicates']:,} were duplicates of the same opening")
        return "\n".join(lines)

    def _disc_zero_help(self, fetched: int, funnel: dict) -> str:
        cfg = self.config
        tips = []
        if funnel.get("age", 0) and cfg.get("discovery_max_age_days") in (1, 3):
            tips.append("• Widen 'Posted within' to 7 or 14 days: many jobs were just a little older.")
        if funnel.get("location", 0):
            tips.append("• Loosen 'Locations' (e.g. 'US' instead of a city), or leave it blank.")
        if funnel.get("type", 0):
            tips.append("• Set 'Job type' to Any: most career sites don't say contract vs. full-time.")
        if funnel.get("email", 0):
            tips.append("• Untick 'Only jobs with a recruiter email': few public postings include one.")
        if funnel.get("seen", 0):
            tips.append("• Every match was already found by an earlier search ('Never show a job twice'). "
                        "Widen the search, or click 'Forget found jobs' to see them again.")
        if funnel.get("sponsorship", 0) and cfg.get("discovery_sponsorship") != ANY:
            tips.append("• 'Visa sponsorship' removed jobs. 'Only jobs that say they sponsor' is very strict: most JDs "
                        "don't mention sponsorship. 'Exclude no-sponsorship / citizen-only' keeps those.")
        if funnel.get("clearance", 0) and cfg.get("discovery_clearance") != ANY:
            tips.append("• 'Security clearance' removed jobs. Try 'Exclude only required clearance'.")
        if funnel.get("auth", 0):
            tips.append("• Many JDs rule out your work authorization. That is the JD's rule, not a fault: widen "
                        "'Posted within' or add sources (Jooble, SerpApi, inbox) to find more employers that hire you.")
        for key, tip in (("undated", "Untick 'Hide jobs with no posted date' (those jobs may be old)."),
                         ("c2c", "Untick 'Exclude W2-only / no-C2C jobs'."),
                         ("everify", "Untick 'Only employers that use E-Verify': most JDs don't mention it."),
                         ("no_jd", "Untick 'Hide jobs with no JD to check'."),
                         ("free_email", "Untick 'Skip recruiters with gmail / yahoo / outlook emails'."),
                         ("no_company", "Untick 'Skip jobs that name no company'."),
                         ("mode", "Set 'Work mode' to Any."), ("level", "Set 'Experience level' to Any."),
                         ("years", "Raise or clear 'Max years asked'."), ("pay", "Lower 'Min pay' or untick "
                         "'Only jobs that list pay'."), ("jd_must", "Remove some 'Must mention' terms."),
                         ("jd_exclude", "Remove some 'Skip if JD mentions' terms."),
                         ("match", "Lower 'Min resume match %'.")):
            if funnel.get(key, 0):
                tips.append("• " + tip)
        if funnel.get("keywords", 0):
            tips.append("• Use broader keywords (e.g. 'java' rather than 'senior java spring microservices developer'), "
                        "or tick 'Also match keywords in the description'.")
        enabled = set(cfg.get("discovery_sources") or [])
        if SOURCE_DIRECTORY not in enabled:
            tips.append(f"• Turn on 'Top employers': {len(DIRECTORY)} large employers, no key needed.")
        if not {"jooble", "serpapi", "jsearch"} & enabled:
            tips.append("• Add a free Jooble or SerpApi key (AI & Settings) to search the big job sites.")
        if "inbox" not in enabled:
            tips.append("• Turn on 'Scan my inbox' to pick up JDs recruiters emailed you (best for C2C).")
        body = self._disc_funnel_text(fetched, funnel)
        return (f"Nothing matched every filter.\n\n{body}\n\nTry:\n" + "\n".join(tips or ["• Broaden your criteria."]))

    # ------------------------------------------------------------------ table

    def _disc_set_view(self, view: str) -> None:
        self._disc_view = view
        self.config["discovery_view"] = view
        self._disc_render()

    def _disc_visible_jobs(self, view: str | None = None, base: list[Job] | None = None) -> list[Job]:
        """Jobs passing the live filters; `view` defaults to the selected tab ('all' ignores it)."""
        view = view or self._disc_view
        out = [j for j in (self._disc_base_jobs() if base is None else base)
               if view == "all" or (view == "email") == bool(j.contact)]
        col, desc = self._disc_sort
        epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
        keyf = {
            # Default order: relevance (keyword in title / through the JD, resume match, full JD, fresh, email).
            "best": lambda j: (j.relevance, j.title_hit, j.match if j.match is not None else -1, j.posted or epoch),
            "flag": lambda j: (j.is_new, not j.applied),
            "match": lambda j: (j.match if j.match is not None else -1, j.posted or epoch),
            "title": lambda j: j.title.lower(),
            "company": lambda j: j.company.lower(),
            "location": lambda j: j.location.lower(),
            "type": lambda j: j.job_type,
            "visa": lambda j: (j.sponsorship == SPONSOR_YES, not blocks_visa_holders(j), visa_label(j)),
            "clearance": lambda j: (bool(j.clearance), j.clearance),
            "posted": lambda j: j.posted or epoch,
            "source": lambda j: j.source.lower(),
            "contact": lambda j: (bool(j.contact), j.contact),
        }[col]
        out.sort(key=keyf, reverse=desc)
        return out

    def _disc_base_jobs(self) -> list[Job]:
        """
        Results that pass every current filter, before the view tab. The search criteria are
        re-applied here, so changing 'Posted within', a visa rule or a spam option updates the
        list at once (also for results saved by an earlier search).
        """
        q = (self.disc_filter_var.get() or "").strip().lower()
        try:
            live = self._disc_build_query(self._disc_read_criteria())
        except Exception:  # half-built page during start-up
            live = None
        hide_applied = self.disc_hide_applied_var.get()
        hide_dismissed = self.disc_hide_dismissed_var.get()
        out = []
        for j in self._disc_jobs:
            if hide_applied and j.applied:
                continue
            if hide_dismissed and j.dismissed:
                continue
            if live is not None and live.live_reject_reason(j):
                continue
            if q and q not in (f"{j.title} {j.company} {j.location} {j.source} {j.job_type} {j.contact} "
                               f"{visa_label(j)} {j.clearance} {j.work_mode} {j.seniority}").lower():
                continue
            out.append(j)
        return out

    def _disc_sort_by(self, col: str) -> None:
        cur, desc = self._disc_sort
        text_cols = ("title", "company", "location", "type", "source", "clearance")
        self._disc_sort = (col, not desc) if col == cur else (col, col not in text_cols)
        self._disc_render()

    def _disc_render(self) -> None:
        self._disc_render_job = None
        if not hasattr(self, "disc_tree") or not hasattr(self, "_disc_view_btns"):
            return
        tree = self.disc_tree
        selected_uids = {self._disc_by_iid[i].uid for i in tree.selection() if i in self._disc_by_iid}
        tree.delete(*tree.get_children())
        self._disc_by_iid = {}
        base = self._disc_base_jobs()
        n_email = sum(1 for j in base if j.contact)
        counts = {"all": len(base), "email": n_email, "apply": len(base) - n_email}
        for vid, btn in self._disc_view_btns.items():
            btn.configure(text=f"{VIEWS[vid]} ({counts[vid]})",
                          style="SmallAccent.TButton" if vid == self._disc_view else "SmallGhost.TButton")
        jobs = self._disc_visible_jobs(base=base)
        my_status = self.disc_auth_var.get()
        reselect = []
        for n, j in enumerate(jobs):
            iid = f"j{n}"
            self._disc_by_iid[iid] = j
            flag = "✓" if j.applied else ("●" if j.is_new else "")
            state = "dismissed" if j.dismissed else ("applied" if j.applied else ("new" if j.is_new else "seen"))
            tree.insert("", tk.END, iid=iid, tags=("odd" if n % 2 else "even", state), values=(
                flag, f"{j.match}%" if j.match is not None else ("snippet" if j.is_snippet else "—"), j.title, j.company, j.location,
                j.job_type or "—", _visa_short(j, my_status), j.clearance or "—", j.posted_label(), j.source, j.contact or "—",
            ))
            if j.uid in selected_uids:
                reselect.append(iid)
        for col, (label, *_rest) in COLUMNS.items():
            arrow = ""
            if col == self._disc_sort[0] and label:
                arrow = " ▼" if self._disc_sort[1] else " ▲"
            tree.heading(col, text=label + arrow)
        hidden = len(self._disc_jobs) - len(base)
        self.disc_count_var.set(f"{len(jobs)} shown" + (f" · {hidden} hidden" if hidden else ""))
        if reselect:
            tree.selection_set(reselect)
        else:
            self._disc_show_job(None)

    def _disc_selected_jobs(self) -> list[Job]:
        return [self._disc_by_iid[i] for i in self.disc_tree.selection() if i in self._disc_by_iid]

    def _disc_show_selected(self) -> None:
        jobs = self._disc_selected_jobs()
        self._disc_show_job(jobs[0] if jobs else None, count=len(jobs))

    def _disc_show_job(self, job: Job | None, count: int = 0) -> None:
        self.disc_viewer.configure(state=tk.NORMAL)
        self.disc_viewer.delete("1.0", tk.END)
        if job is None:
            self.disc_meta_var.set("Select a job to see its description.")
            self.disc_skills_var.set("")
            self.disc_viewer.configure(state=tk.DISABLED)
            return
        pay = pay_text(job)
        bits = [job.company, job.location, job.work_mode, job.job_type or job.employment, job.seniority,
                f"{job.years_min}+ yrs asked" if job.years_min is not None else "", f"Posted {job.posted_label()}",
                job.source, f"Pay {pay}" if pay else "",
                f"Recruiter: {job.contact}" if job.contact else "No recruiter email: apply on site"]
        meta = job.title + (f"   ({count} selected)" if count > 1 else "")
        if job.applied:
            meta += "   ✓ already applied"
        meta += "\n" + "  ·  ".join(x for x in bits if x)
        checks = [f"Visa: {visa_label(job)}", f"Clearance: {job.clearance or 'none mentioned'}"]
        if job.c2c:
            checks.append("C2C OK" if job.c2c == "Yes" else "W2 only / no C2C")
        if job.everify:
            checks.append("E-Verify employer")
        if blocks_visa_holders(job):
            checks.append("⚠ not open to candidates who need sponsorship")
        meta += "\n" + "  ·  ".join(checks)
        link = job.apply_url or job.url
        if link:
            host = re.sub(r"^https?://(www\.)?", "", link).split("/")[0]
            mark = "⚠" if job.link_kind == LINK_AGGREGATOR else "↗"
            meta += f"\n{mark} Apply link: {LINK_LABELS.get(job.link_kind, 'Other site')} · {host}"
            if job.link_kind == LINK_AGGREGATOR:
                meta += "  (sign-up / lead-gen site: search the company's careers page for this opening instead)"
        if job.other_links:
            meta += "\n   Also on: " + ", ".join(
                f"{lab or re.sub(r'^https?://(www[.])?', '', u).split('/')[0]}" for lab, u in job.other_links[:4])
        my_status = self.disc_auth_var.get()
        if my_status != ANY:
            why = auth_blocked_for(job, my_status)
            meta += (f"\n✗ Rules out {my_status}: {why}" if why else f"\n✓ Open to {my_status} as far as the JD says")
        if job.auth_blocked:
            meta += "\nRules out: " + ", ".join(job.auth_blocked)
        if job.auth_welcome:
            meta += "\nWelcomes: " + ", ".join(job.auth_welcome)
        for flag, ev in (job.quality_flags or {}).items():
            meta += f"\n⚠ {FLAG_LABELS.get(flag, flag)}: {ev}"
        for note in job.eligibility_notes:
            meta += f"\n   “{note}”"
        self.disc_meta_var.set(meta)
        if job.match is None and job.is_snippet and job.description:
            self.disc_skills_var.set(
                "This source only gives a short preview of the JD, so the skill match, visa and pay checks "
                "can't be trusted. Open the posting to read the full description."
            )
        elif job.match is None:
            if not self._disc_resume_text():
                self.disc_skills_var.set("Select a resume on the Applications page to see how well each job matches.")
            else:
                named = len(job.matched_skills) + len(job.missing_skills)
                self.disc_skills_var.set(
                    f"Too few recognised skills in this JD to score it ({named} found"
                    + (f": {', '.join(job.matched_skills + job.missing_skills)}" if named else "") + ")."
                )
        else:
            have = ", ".join(job.matched_skills[:14]) or "none"
            miss = ", ".join(job.missing_skills[:14]) or "none"
            self.disc_skills_var.set(f"Skill match {job.match}%.  On your resume: {have}.  Not on your resume: {miss}.")
        self.disc_viewer.insert("1.0", job.description or "(This source gave no description. Open the posting.)")
        self.disc_viewer.configure(state=tk.DISABLED)
        self.disc_open_btn.configure(state=tk.NORMAL if (job.url or job.apply_url) else tk.DISABLED)
        self.disc_dismiss_btn.configure(text="Restore" if job.dismissed else "Dismiss")
        self.disc_applied_btn.configure(text="Unmark" if job.applied else "Applied")

    # ------------------------------------------------------------------ actions

    def _disc_open_posting(self) -> None:
        jobs = self._disc_selected_jobs()[:10]
        for j in jobs:
            if j.url or j.apply_url:
                webbrowser.open(j.url or j.apply_url)

    def _disc_copy_jd(self) -> None:
        jobs = self._disc_selected_jobs()
        if not jobs:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append("\n===\n".join(self._disc_jd_text(j) for j in jobs))
        self.disc_status_var.set(f"Copied {len(jobs)} job description(s).")

    def _disc_toggle_dismiss(self) -> None:
        jobs = self._disc_selected_jobs()
        if not jobs:
            return
        dismiss = not all(j.dismissed for j in jobs)
        self._disc_store.set_dismissed([j.uid for j in jobs], dismiss)
        for j in jobs:
            j.dismissed = dismiss
        threading.Thread(target=self._disc_store.save, daemon=True).start()
        self._disc_render()
        self._disc_show_selected()

    def _disc_block_selected(self) -> None:
        jobs = self._disc_selected_jobs()
        if not jobs:
            messagebox.showinfo("Block company", "Select one or more jobs first.")
            return
        current = split_terms(self.disc_blocked_text.get("1.0", tk.END))
        have = {c.lower() for c in current}
        added = []
        for j in jobs:
            company = (j.company or "").strip()
            domain = email_domain(j.contact)
            # A real company name, else the recruiter's own (non-free-mail) domain.
            entry = company if company and company.lower() not in FREE_MAIL and "." not in company else ""
            if not entry and domain and domain not in FREE_MAIL:
                entry = domain
            if not entry and j.contact:
                entry = j.contact.lower()  # a gmail recruiter: block that one address
            if entry and entry.lower() not in have:
                have.add(entry.lower())
                added.append(entry)
        if not added:
            return
        if not messagebox.askyesno("Block company", "Never show jobs from:\n\n  " + "\n  ".join(added)
                                   + "\n\nYou can remove them from the block list in 'Spam & ghost jobs'."):
            return
        self.disc_blocked_text.delete("1.0", tk.END)
        self.disc_blocked_text.insert("1.0", "\n".join(current + added))
        self._sync_discovery_config(save=True)
        self._disc_render()
        self.disc_status_var.set(f"Blocked {', '.join(added)}.")

    def _disc_toggle_applied(self) -> None:
        jobs = self._disc_selected_jobs()
        if not jobs:
            return
        applied = not all(j.applied for j in jobs)
        self._disc_store.set_applied([j.uid for j in jobs], applied)
        for j in jobs:
            j.applied = applied
        threading.Thread(target=self._disc_store.save, daemon=True).start()
        self.disc_status_var.set(f"Marked {len(jobs)} job(s) as {'applied' if applied else 'not applied'}.")
        self._disc_render()
        self._disc_show_selected()

    @staticmethod
    def _disc_jd_text(job: Job) -> str:
        lines = [f"{job.title} — {job.company}" if job.company else job.title]
        if job.location:
            lines.append(f"Location: {job.location}" + (" (Remote)" if job.remote and "remote" not in job.location.lower() else ""))
        if job.job_type or job.employment:
            lines.append(f"Type: {job.job_type or job.employment}")
        if job.salary:
            lines.append(f"Pay: {job.salary}")
        if job.url or job.apply_url:
            lines.append(f"Posting: {job.url or job.apply_url}")
        if job.contact:
            lines.append(f"Contact: {job.contact}")
        desc = (job.description or "").strip()
        if len(desc) > MAX_JD_CHARS:
            desc = desc[:MAX_JD_CHARS].rsplit("\n", 1)[0] + "\n[…description shortened…]"
        return "\n".join(lines) + ("\n\n" + desc if desc else "")

    def _disc_linkedin_selected(self) -> None:
        jobs = self._disc_selected_jobs()[:10]
        if not jobs:
            messagebox.showinfo("Job Discovery", "Select one or more jobs first.")
            return
        contract = jobs[0].job_type.startswith("Contract")
        prefix = "c2c" if contract else "w2"
        self._open_linkedin_writer(
            [{"text": self._disc_jd_text(j), "result": None} for j in jobs],
            self.config.get(f"{prefix}_resume_path", ""), sig_prefix=prefix, auto_write=True,
            engagement="C2C (Corp-to-Corp) contract" if contract else "Full-time / W2",
        )

    def _disc_send_selected(self, target: str) -> None:
        jobs = self._disc_selected_jobs()
        if not jobs:
            messagebox.showinfo("Job Discovery", "Select one or more jobs first (Ctrl+A selects all).")
            return
        boxes = {"c2c": self.c2c_jd_text, "w2": self.w2_jd_text}
        added = {"c2c": 0, "w2": 0}
        skipped = 0
        for job in jobs:
            panel = target if target in boxes else ("c2c" if is_contract_type(job.job_type) else "w2")
            box = boxes[panel]
            existing = box.get("1.0", tk.END).strip()
            link = job.url or job.apply_url
            if (link and link in existing) or (not link and job.title in existing and job.contact in existing):
                skipped += 1
                continue
            jd = self._disc_jd_text(job)
            box.delete("1.0", tk.END)
            box.insert("1.0", f"{existing}\n===\n{jd}" if existing else jd)
            added[panel] += 1
        total = added["c2c"] + added["w2"]
        no_email = sum(1 for j in jobs if not j.contact)
        parts = []
        if added["c2c"]:
            parts.append(f"{added['c2c']} to Contract (C2C)")
        if added["w2"]:
            parts.append(f"{added['w2']} to Full-time (W2)")
        msg = (f"Added {' and '.join(parts)}." if total else "Nothing new to add.")
        if skipped:
            msg += f"\n{skipped} already in the Applications page, skipped."
        if no_email and total:
            msg += (f"\n\n{no_email} of the selected jobs have no recruiter email: apply through the posting link. "
                    "MedhAI writes LinkedIn messages for those instead of an email. To email one, add a line "
                    "like 'Contact: name@company.com' to its JD.")
        self._log(f"🔎 Job Discovery: {msg.splitlines()[0]}")
        if total:
            self._select_page(0)
        messagebox.showinfo("Sent to Applications", msg)

    def _disc_add_examples(self) -> None:
        examples = (
            "# Examples - edit or delete these lines (lines starting with # are ignored)\n"
            "Stripe\n"
            "https://jobs.lever.co/palantir\n"
            "https://jobs.ashbyhq.com/notion\n"
            "https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite\n"
        )
        current = self.disc_companies_text.get("1.0", tk.END).strip()
        self.disc_companies_text.delete("1.0", tk.END)
        self.disc_companies_text.insert("1.0", (current + "\n" if current else "") + examples)
        self.disc_source_vars[SOURCE_COMPANIES].set(True)

    def _disc_check_companies(self) -> None:
        lines = [ln for ln in self.disc_companies_text.get("1.0", tk.END).splitlines() if ln.strip()]
        if not lines:
            messagebox.showinfo("Check companies", "Add company names or careers-page URLs first, one per line.")
            return
        self.disc_status_var.set("Checking companies…")
        store = self._disc_store

        def worker():
            rows = []
            for line in lines:
                spec = parse_board_spec(line)
                if spec is None:
                    continue
                if isinstance(spec, Board):
                    rows.append(f"✓  {line.strip()}\n     → {spec.label}")
                    continue
                board = detect_board(spec)
                store.boards[spec.lower()] = board.to_spec() if board else ""
                if board:
                    rows.append(f"✓  {spec}\n     → {board.label}")
                else:
                    rows.append(f"✗  {spec}\n     → no public board found. Open the company's careers page and "
                                "paste its URL here (Workday sites always need the URL).")
            store.save()
            self.root.after(0, lambda: self._disc_text_dialog("Company check", "\n\n".join(rows) or "Nothing to check."))
            self.root.after(0, lambda: self.disc_status_var.set(self._disc_idle_status()))

        threading.Thread(target=worker, daemon=True).start()

    def _disc_show_report(self) -> None:
        if not self._disc_reports:
            return
        lines = []
        funnel = getattr(self, "_disc_funnel", None)
        if funnel:
            fetched, counts, shown = funnel
            lines.append(self._disc_funnel_text(fetched, counts) + f"\n  = {shown:,} jobs shown\n")
        grouped = [r for r in self._disc_reports if r.group == DIRECTORY_GROUP]
        others = [r for r in self._disc_reports if r.group != DIRECTORY_GROUP]
        for r in sorted(others, key=lambda r: (not r.error, r.label.lower())):
            if r.error:
                lines.append(f"✗  {r.label}\n     {r.error}")
            elif r.note:
                lines.append(f"–  {r.label}\n     {r.note}")
            else:
                lines.append(f"✓  {r.label}: {r.kept} kept of {r.fetched} postings in {r.seconds:.1f}s")
        if grouped:
            ok = [r for r in grouped if not r.error and not r.note]
            lines.append(f"✓  {DIRECTORY_GROUP}: {len(ok)} of {len(grouped)} employers searched, "
                         f"{sum(r.kept for r in ok):,} kept of {sum(r.fetched for r in ok):,} postings")
            for r in sorted((r for r in grouped if r.error), key=lambda r: r.label.lower()):
                lines.append(f"     ✗ {r.label}: {r.error}")
            waiting = sorted((r.label.rsplit(" (", 1)[0] for r in grouped if r.note), key=str.lower)
            if waiting:
                lines.append(f"     – {len(waiting)} not reached in the time for one search; they go first next time: "
                             + ", ".join(waiting))
            top = sorted(ok, key=lambda r: -r.fetched)[:8]
            if top and top[0].fetched:
                lines.append("     Most postings: " + ", ".join(f"{r.label} {r.fetched}" for r in top if r.fetched))
        useless = [r.label for r in others if not r.error and r.fetched >= 20 and r.kept == 0]
        if useless:
            lines.append(
                "\nNothing kept from: " + ", ".join(useless) + ".\nThese sources don't carry jobs for this search: "
                "untick them on the left to search faster."
            )
        lines.append(
            "\n'Postings' means listings fetched that looked relevant; your filters then decide what is shown.\n"
            "Job boards ask for attribution: every job keeps its source and a link to the original posting."
        )
        self._disc_text_dialog("Source report", "\n".join(lines))

    def _disc_text_dialog(self, title: str, text: str) -> None:
        win = self._themed_toplevel(title, 640, 460)
        frame = ttk.Frame(win, style="App.TFrame", padding=S(16))
        frame.pack(fill=tk.BOTH, expand=True)
        box = ModernText(frame, height=10, mono=True)
        box.pack(fill=tk.BOTH, expand=True)
        box.text.insert("1.0", text)
        box.text.configure(state=tk.DISABLED)
        ttk.Button(frame, text="Close", command=win.destroy).pack(anchor="e", pady=(S(12), 0))

    def _disc_export_csv(self) -> None:
        jobs = self._disc_visible_jobs()
        if not jobs:
            messagebox.showinfo("Export CSV", "There are no jobs to export.")
            return
        path = filedialog.asksaveasfilename(
            title="Export jobs", defaultextension=".csv",
            initialfile=f"medhai_jobs_{datetime.now():%Y%m%d_%H%M}.csv",
            filetypes=[("CSV Files", "*.csv")],
        )
        if not path:
            return
        cols = ["title", "company", "location", "work_mode", "job_type", "visa_sponsorship", "clearance",
                "ok_for_visa_holders", "level", "years_asked", "pay", "match", "posted", "source", "contact",
                "url", "apply_url", "job_id", "applied", "why_flagged", "description"]
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(cols)
                for j in jobs:
                    w.writerow([
                        j.title, j.company, j.location, j.work_mode, j.job_type, visa_label(j), j.clearance,
                        "no" if blocks_visa_holders(j) else "yes", j.seniority,
                        "" if j.years_min is None else j.years_min, pay_text(j),
                        "" if j.match is None else j.match, j.posted.strftime("%Y-%m-%d") if j.posted else "",
                        j.source, j.contact, j.url, j.apply_url, j.external_id or j.uid, j.applied,
                        " | ".join(j.eligibility_notes), j.description,
                    ])
        except OSError as exc:
            messagebox.showerror("Export CSV", f"Could not write the file:\n{exc}")
            return
        self.disc_status_var.set(f"Exported {len(jobs)} jobs to {path}")

    def _disc_export_xlsx(self) -> None:
        jobs = self._disc_visible_jobs(view="all")
        if not jobs:
            messagebox.showinfo("Export to Excel", "There are no jobs to export.")
            return
        path = filedialog.asksaveasfilename(
            title="Export jobs to Excel", defaultextension=".xlsx",
            initialfile=f"medhai_jobs_{datetime.now():%Y%m%d_%H%M}.xlsx",
            filetypes=[("Excel workbook", "*.xlsx")],
        )
        if not path:
            return
        self._sync_discovery_config(save=False)  # record the criteria as they are on screen
        cfg = self.config
        criteria = [
            ("Keywords", cfg.get("discovery_keywords", "")),
            ("Exclude", cfg.get("discovery_exclude", "")),
            ("Locations", cfg.get("discovery_locations", "") or "anywhere"),
            ("Posted within", self.disc_age_var.get()),
            ("Job type", cfg.get("discovery_job_type", "")),
            ("Work mode", cfg.get("discovery_work_mode", "")),
            ("Experience level", cfg.get("discovery_level", "")),
            ("My work authorization", cfg.get("discovery_work_auth", "")),
            ("Visa sponsorship", cfg.get("discovery_sponsorship", "")),
            ("Exclude W2-only / no C2C", "yes" if cfg.get("discovery_exclude_no_c2c") else "no"),
            ("Only E-Verify employers", "yes" if cfg.get("discovery_everify_only") else "no"),
            ("Skip scams / spam / ghost / reposts", ", ".join(
                k for k in ("scam", "spam", "ghost", "repost", "no_company", "free_email", "contacted")
                if cfg.get(f"discovery_skip_{k}")) or "none"),
            ("Block list", cfg.get("discovery_blocked", "").replace("\n", ", ")),
            ("Security clearance", cfg.get("discovery_clearance", "")),
            ("Max years asked", cfg.get("discovery_max_years", "") or "no limit"),
            ("Min pay", cfg.get("discovery_min_pay", "") or "none"),
            ("Must mention", cfg.get("discovery_jd_must", "")),
            ("Skip if JD mentions", cfg.get("discovery_jd_exclude", "")),
            ("Min resume match %", cfg.get("discovery_min_match", "") or "none"),
        ]
        try:
            counts = export_jobs_xlsx(path, jobs, criteria)
        except OSError as exc:
            messagebox.showerror("Export to Excel", f"Could not write the file (is it open in Excel?):\n{exc}")
            return
        self.disc_status_var.set(
            f"Exported {len(jobs)} jobs to {path}: {counts['Email recruiters']} to email, "
            f"{counts['Apply on site']} to apply on site.")
        if messagebox.askyesno("Export to Excel", f"Saved {len(jobs)} jobs:\n\n"
                               f"  • Email recruiters: {counts['Email recruiters']}\n"
                               f"  • Apply on site: {counts['Apply on site']}\n\nOpen the file now?"):
            try:
                os.startfile(path)  # type: ignore[attr-defined]  # Windows
            except (AttributeError, OSError):
                webbrowser.open(f"file:///{path}")


def _visa_short(job: Job, my_status: str = ANY) -> str:
    if my_status != ANY and auth_blocked_for(job, my_status):
        return f"✗ Not for {my_status.split(' ')[0]}"
    if job.citizenship:
        return "USC/GC only" if "GC" in job.citizenship else "Citizens only"
    if job.sponsorship == "No":
        return "✗ No sponsorship"
    if job.sponsorship == SPONSOR_YES:
        return "✓ Sponsors"
    return "? no JD" if jd_missing(job) else "—"


def _int(raw, default: int) -> int:
    try:
        return int(float(str(raw).strip()))
    except (TypeError, ValueError):
        return default
