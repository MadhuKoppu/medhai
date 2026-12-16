"""Runs every enabled source in parallel and turns the raw postings into a ranked list."""

from __future__ import annotations

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable

from medhai_app.discovery import boards as board_sources
from medhai_app.discovery import search_apis
from medhai_app.discovery.companies import (
    ATS_LABELS,
    Board,
    detect_board,
    fetch_board,
    parse_board_spec,
)
from medhai_app.discovery.directory import DIRECTORY, directory_boards
from medhai_app.discovery.eligibility import analyze_job
from medhai_app.discovery.quality import assess_job
from medhai_app.discovery.filters import REJECT_LABELS, SearchQuery, classify_job_type
from medhai_app.discovery.http import Cancelled
from medhai_app.discovery.inbox import fetch_inbox_jobs
from medhai_app.discovery.links import LINK_AGGREGATOR, LINK_BOARD, LINK_DIRECT, classify_url
from medhai_app.discovery.models import Job
from medhai_app.discovery.skills import extract_skills, score_against_resume
from medhai_app.discovery.store import DiscoveryStore
from medhai_app.textutil import extract_emails_regex

# Source ids used in settings and the UI.
SOURCE_COMPANIES = "companies"
SOURCE_DIRECTORY = "directory"
SOURCE_INBOX = "inbox"
BOARD_SOURCES = {
    "hackernews": ("Hacker News: Who is hiring", board_sources.hackernews),
    "weworkremotely": ("We Work Remotely", board_sources.weworkremotely),
    "remotive": ("Remotive", board_sources.remotive),
    "remoteok": ("Remote OK", board_sources.remoteok),
    "himalayas": ("Himalayas", board_sources.himalayas),
    "jobicy": ("Jobicy", board_sources.jobicy),
    "workingnomads": ("Working Nomads", board_sources.workingnomads),
    "arbeitnow": ("Arbeitnow (Europe)", board_sources.arbeitnow),
}
KEY_SOURCES = ("jooble", "serpapi", "jsearch", "adzuna", "usajobs")
SOURCE_LABELS = {
    SOURCE_COMPANIES: "Company career pages",
    SOURCE_DIRECTORY: f"Top employers ({len(DIRECTORY)} built in)",
    SOURCE_INBOX: "Recruiter emails (inbox)",
    "jooble": "Jooble",
    "serpapi": "Google Jobs (SerpApi)",
    "adzuna": "Adzuna",
    "jsearch": "JSearch (Google for Jobs)",
    "usajobs": "USAJobs",
    **{k: v[0] for k, v in BOARD_SOURCES.items()},
}
# Sources that need no setup: on by default and added for existing users once.
DEFAULT_SOURCES = [SOURCE_DIRECTORY, *BOARD_SOURCES]
DIRECTORY_GROUP = "Top employers"
MAX_WORKERS = 24
_ATS_SOURCES = set(ATS_LABELS.values())

# Addresses in JDs that are not a recruiter you can email about the role.
_NON_CONTACT = re.compile(
    r"(noreply|no-reply|donotreply|privacy|gdpr|accommodation|accessibility|legal|security|abuse|"
    r"unsubscribe|support@|help@|press@|media@|investor|example\.(com|org)|sentry|wixpress)",
    re.IGNORECASE,
)


@dataclass
class SourceSettings:
    enabled: set[str] = field(default_factory=set)
    companies: list[str] = field(default_factory=list)
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    adzuna_country: str = "us"
    jsearch_key: str = ""
    jsearch_country: str = "us"
    usajobs_key: str = ""
    usajobs_email: str = ""
    jooble_key: str = ""
    serpapi_key: str = ""
    inbox_accounts: list[tuple[str, str]] = field(default_factory=list)  # (address, app password)
    inbox_days: int = 7
    inbox_max: int = 200
    smtp_host: str = ""
    allow_insecure_tls: bool = False


@dataclass
class SourceReport:
    label: str
    fetched: int = 0
    kept: int = 0  # how many of its postings passed your filters
    error: str = ""
    seconds: float = 0.0
    group: str = ""  # set for the built-in employers, which are summarised as one line



@dataclass
class DiscoveryResult:
    jobs: list[Job]
    reports: list[SourceReport]
    total_fetched: int
    cancelled: bool = False
    funnel: dict[str, int] = field(default_factory=dict)  # reject reason -> count, plus "duplicates"


def pick_contact(emails: list[str]) -> str:
    usable = [e for e in emails if not _NON_CONTACT.search(e)]
    if not usable:
        return ""
    preferred = [e for e in usable if re.search(r"recruit|talent|hiring|hr@|jobs@|careers@|staffing|resume", e, re.I)]
    return (preferred or usable)[0]


def resolve_boards(
    lines: list[str], store: DiscoveryStore, cancel: threading.Event | None, progress: Callable[[str], None]
) -> tuple[list[Board], list[str]]:
    """Turn the companies box into boards, auto-detecting (and caching) plain company names."""
    found: list[Board] = []
    unresolved: list[str] = []
    to_detect: list[str] = []
    for line in lines:
        spec = parse_board_spec(line)
        if spec is None:
            continue
        if isinstance(spec, Board):
            found.append(spec)
            continue
        cached = store.boards.get(spec.lower())
        if cached is not None:
            b = parse_board_spec(cached) if cached else None
            if isinstance(b, Board):
                found.append(b)
            else:
                unresolved.append(spec)
        else:
            to_detect.append(spec)
    for name in to_detect:
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        progress(f"Detecting careers page for {name}…")
        board = detect_board(name, cancel)
        store.boards[name.lower()] = board.to_spec() if board else ""
        if board:
            found.append(board)
        else:
            unresolved.append(name)
    unique = list(dict.fromkeys(found))
    return unique, unresolved


def run_discovery(
    query: SearchQuery,
    settings: SourceSettings,
    store: DiscoveryStore,
    *,
    resume_text: str = "",
    applied_urls: set[str] | None = None,
    applied_emails: set[str] | None = None,
    progress: Callable[[str], None] = lambda _m: None,
    on_task_done: Callable[[int, int], None] = lambda _d, _t: None,
    cancel: threading.Event | None = None,
) -> DiscoveryResult:
    tasks: list[tuple[str, Callable[[], list[Job]]]] = []
    reports: list[SourceReport] = []
    if query.only_new:
        # Lets sources skip downloading descriptions of jobs an earlier search already found.
        query.seen_keys = frozenset(k for k in store.seen if k.startswith("k:"))
        query.seen_skips.clear()

    groups: dict[str, str] = {}
    own_boards: set[tuple[str, str]] = set()
    if SOURCE_COMPANIES in settings.enabled and settings.companies:
        boards, unresolved = resolve_boards(settings.companies, store, cancel, progress)
        for name in unresolved:
            reports.append(SourceReport(
                f"Company: {name}", error="No public Greenhouse/Lever/Ashby/Workable/SmartRecruiters/Recruitee "
                "board found. Paste the careers-page URL instead (required for Workday).",
            ))
        for b in boards:
            own_boards.add((b.ats, b.slug.lower()))
            tasks.append((b.label, lambda b=b: fetch_board(b, query, cancel)))
    if SOURCE_DIRECTORY in settings.enabled:
        # Lever and Ashby feeds include every description and take longest: start them first.
        for b in sorted(directory_boards(), key=lambda b: b.ats not in ("ashby", "lever")):
            if (b.ats, b.slug.lower()) in own_boards:
                continue
            label = f"{b.name} ({ATS_LABELS[b.ats]})"
            groups[label] = DIRECTORY_GROUP
            tasks.append((label, lambda b=b: fetch_board(b, query, cancel)))
    for sid, (label, fn) in BOARD_SOURCES.items():
        if sid in settings.enabled:
            tasks.append((label, lambda fn=fn: fn(query, cancel)))
    if "jooble" in settings.enabled:
        if settings.jooble_key:
            tasks.append(("Jooble", lambda: search_apis.jooble(query, settings.jooble_key, settings.adzuna_country, cancel)))
        else:
            reports.append(SourceReport("Jooble", error="Add your free Jooble API key under AI & Settings."))
    if "serpapi" in settings.enabled:
        if settings.serpapi_key:
            tasks.append(("Google Jobs (SerpApi)", lambda: search_apis.serpapi_google_jobs(
                query, settings.serpapi_key, settings.adzuna_country, cancel)))
        else:
            reports.append(SourceReport("Google Jobs (SerpApi)", error="Add your SerpApi key under AI & Settings."))
    if "adzuna" in settings.enabled:
        if settings.adzuna_app_id and settings.adzuna_app_key:
            tasks.append(("Adzuna", lambda: search_apis.adzuna(
                query, settings.adzuna_app_id, settings.adzuna_app_key, settings.adzuna_country, cancel)))
        else:
            reports.append(SourceReport("Adzuna", error="Add your Adzuna app ID and key under AI & Settings."))
    if "jsearch" in settings.enabled:
        if settings.jsearch_key:
            tasks.append(("JSearch", lambda: search_apis.jsearch(query, settings.jsearch_key, settings.jsearch_country, cancel)))
        else:
            reports.append(SourceReport("JSearch", error="Add your RapidAPI key for JSearch under AI & Settings."))
    if "usajobs" in settings.enabled:
        if settings.usajobs_key and settings.usajobs_email:
            tasks.append(("USAJobs", lambda: search_apis.usajobs(query, settings.usajobs_key, settings.usajobs_email, cancel)))
        else:
            reports.append(SourceReport("USAJobs", error="Add your USAJobs API key and registered email under AI & Settings."))
    if SOURCE_INBOX in settings.enabled:
        if not settings.inbox_accounts:
            reports.append(SourceReport("Inbox", error="No sender account with an app password is configured."))
        own = {a for a, _ in settings.inbox_accounts}
        for addr, pw in settings.inbox_accounts:
            tasks.append((f"Inbox: {addr}", lambda addr=addr, pw=pw: fetch_inbox_jobs(
                addr, pw, smtp_host=settings.smtp_host, days=settings.inbox_days, max_messages=settings.inbox_max,
                own_addresses=own, cancel=cancel, allow_insecure_tls=settings.allow_insecure_tls)))

    raw: list[Job] = []
    cancelled = False
    total = len(tasks)
    done = 0
    on_task_done(0, total)
    if tasks:
        progress(f"Searching {total} source(s)…")
        pool = ThreadPoolExecutor(max_workers=MAX_WORKERS)
        started = time.perf_counter()
        futures = {pool.submit(_timed, fn): label for label, fn in tasks}
        try:
            for fut in as_completed(futures):
                label = futures[fut]
                rep = SourceReport(label, group=groups.get(label, ""))
                try:
                    jobs, rep.seconds = fut.result()
                    rep.fetched = len(jobs)
                    for j in jobs:
                        j.origin = label
                    raw.extend(jobs)
                except Cancelled:
                    cancelled = True
                    rep.error = "Stopped"
                except Exception as exc:  # one failing source must never stop the others
                    rep.error = str(exc) or exc.__class__.__name__
                    rep.seconds = time.perf_counter() - started
                reports.append(rep)
                done += 1
                on_task_done(done, total)
                progress(f"Searching… {done}/{total} sources done · {len(raw)} postings fetched")
                if cancel is not None and cancel.is_set():
                    cancelled = True
                    break
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

    funnel: dict[str, int] = {}
    if query.seen_skips:
        funnel["seen"] = len(query.seen_skips)
    jobs = postprocess(raw, query, store, resume_text, applied_urls or set(), applied_emails or set(), funnel)
    kept: dict[str, int] = {}
    for j in jobs:
        kept[j.origin] = kept.get(j.origin, 0) + 1
    for rep in reports:
        rep.kept = kept.get(rep.label, 0)
    return DiscoveryResult(jobs=jobs, reports=reports, total_fetched=len(raw), cancelled=cancelled, funnel=funnel)


def _timed(fn):
    t0 = time.perf_counter()
    out = fn()
    return out, time.perf_counter() - t0


def postprocess(
    raw: list[Job],
    query: SearchQuery,
    store: DiscoveryStore,
    resume_text: str,
    applied_urls: set[str],
    applied_emails: set[str],
    funnel: dict[str, int] | None = None,
) -> list[Job]:
    """Enrich, filter, de-duplicate, score and flag jobs. `funnel` receives why postings were dropped."""
    funnel = funnel if funnel is not None else {}
    resume_skills = extract_skills(resume_text)
    accepted: dict[str, Job] = {}
    by_uid: set[str] = set()
    for job in raw:
        if job.uid in by_uid:
            funnel["duplicates"] = funnel.get("duplicates", 0) + 1
            continue
        by_uid.add(job.uid)
        if not job.emails:
            job.emails = extract_emails_regex(job.description)
        # On employer careers sites you apply through the posting; addresses in those JDs are
        # accommodation / HR mailboxes, not someone to send a resume to.
        if not job.contact and job.source not in _ATS_SOURCES:
            job.contact = pick_contact(job.emails)
        job.job_type = classify_job_type(job)
        if not job.link_kind:
            job.link_kind = _link_kind(job)
        reason = query.basic_reject_reason(job)
        if not reason:
            analyze_job(job)  # sponsorship, citizenship, clearance, work mode, level, years, pay
            assess_job(job, query.blocked, store.seen.get(f"k:{job.dedup_key}"))  # spam, scams, ghost jobs
            reason = query.detail_reject_reason(job)
        if reason:
            funnel[reason] = funnel.get(reason, 0) + 1
            continue
        key = job.dedup_key
        prev = accepted.get(key)
        if prev is not None:
            funnel["duplicates"] = funnel.get("duplicates", 0) + 1
        if prev is None or _richness(job) > _richness(prev):
            accepted[key] = job

    jobs = []
    for job in accepted.values():
        job.match, job.matched_skills, job.missing_skills = score_against_resume(
            f"{job.title}\n{job.description}", resume_skills
        )
        if job.is_snippet:
            job.match = None  # a 300-character preview names 2-3 skills: any % from it is noise
        if query.match_rejected(job):
            funnel["match"] = funnel.get("match", 0) + 1
            continue
        job.is_new = not store.was_seen(job)
        if query.only_new and not job.is_new:
            funnel["seen"] = funnel.get("seen", 0) + 1
            continue
        job.title_hit = query.title_match(job)
        job.keyword_hits = query.keyword_hits(job)
        job.dismissed = job.uid in store.dismissed
        job.applied = bool(
            job.uid in store.applied
            or (job.url and job.url in applied_urls)
            or (job.apply_url and job.apply_url in applied_urls)
            or (job.contact and job.contact.lower() in applied_emails)
        )
        job.relevance = relevance_score(job, bool(query.keywords), bool(resume_skills))
        jobs.append(job)
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    jobs.sort(key=lambda j: (j.relevance, j.posted or epoch), reverse=True)
    return jobs


def relevance_score(job: Job, has_keywords: bool = True, has_resume: bool = True) -> int:
    """
    0-100 ranking that works for any search: how central your keywords are, how well the full JD
    matches your resume, whether there is a real JD to act on, how fresh it is and whether you can
    email someone. Snippet-only and passing-mention jobs sink below real matches instead of
    crowding the top of the list.
    """
    score = 0.0
    if has_keywords:
        score += 35 if job.title_hit else 0
        score += min(job.keyword_hits, 6) * 2.5  # up to 15: the keyword runs through the JD
    else:
        score += 25
    if job.match is not None:
        score += job.match * 0.25  # up to 25
    elif not has_resume:
        score += 10
    score += 0 if job.is_snippet else 10  # a full JD: eligibility checks actually ran on it
    age = job.age_days()
    if age is not None:
        score += max(0.0, 10 - 2 * age)  # up to 10: today's postings get the most replies
    if job.contact:
        score += 5
    score += {LINK_DIRECT: 6, LINK_BOARD: 2, LINK_AGGREGATOR: -15}.get(job.link_kind, 0)
    if job.quality_flags:
        score -= 10
    return max(0, min(100, round(score)))


_BOARD_SOURCE_NAMES = {"Remotive", "Remote OK", "Himalayas", "Arbeitnow", "Jobicy", "We Work Remotely",
                       "Working Nomads", "Hacker News"}
_LINK_RANK = {LINK_DIRECT: 3, LINK_BOARD: 2, "": 1, LINK_AGGREGATOR: 0}


def _link_kind(job: Job) -> str:
    if job.source in _ATS_SOURCES:
        return LINK_DIRECT
    if job.source == "Inbox":
        return ""  # a recruiter email, not a link
    kind = classify_url(job.apply_url or job.url, job.company)
    if not kind and job.source in _BOARD_SOURCE_NAMES:
        kind = LINK_BOARD
    return kind


def _richness(job: Job) -> tuple:
    # When the same opening comes from several sources, keep the copy with the most direct link
    # (the employer's own posting beats a Lensa re-listing of it), then the one with a contact / full JD.
    return (bool(job.contact), _LINK_RANK.get(job.link_kind, 1), len(job.description or ""), job.posted is not None)


__all__ = [
    "ATS_LABELS", "BOARD_SOURCES", "DEFAULT_SOURCES", "DIRECTORY_GROUP", "KEY_SOURCES", "REJECT_LABELS",
    "SOURCE_COMPANIES", "SOURCE_DIRECTORY", "SOURCE_INBOX", "SOURCE_LABELS",
    "DiscoveryResult", "SourceReport", "SourceSettings", "pick_contact", "postprocess", "run_discovery",
]
