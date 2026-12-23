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
from medhai_app.discovery import companies, search_apis
from medhai_app.discovery.companies import (
    ATS_LABELS,
    Board,
    detect_board,
    fetch_board,
    parse_board_spec,
)
from medhai_app.discovery.directory import DIRECTORY, directory_board, directory_boards
from medhai_app.discovery.eligibility import analyze_job
from medhai_app.discovery.quality import FLAG_SPAM, assess_job
from medhai_app.discovery.filters import (
    ANY,
    LEVEL_MANAGER,
    MIN_SHARED_SKILLS,
    REJECT_LABELS,
    STRONG_MATCH,
    SearchQuery,
    classify_job_type,
    is_builder_title,
    wants_us_only,
)
from medhai_app.discovery.http import Cancelled, close_idle, reset_limits
from medhai_app.discovery.inbox import fetch_inbox_jobs
from medhai_app.discovery.links import LINK_AGGREGATOR, LINK_BOARD, LINK_DIRECT, classify_name, classify_url, company_key
from medhai_app.discovery.models import Job, norm_text
from medhai_app.discovery.skills import extract_skills, score_against_resume
from medhai_app.discovery.store import DiscoveryStore
from medhai_app.resume import detect_resume_true_years
from medhai_app.textutil import extract_emails_regex, is_recruiter_address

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
SEARCH_SECONDS = 240  # then show what was found; employers not reached go first next time
NOT_REACHED = "Not reached in time: searched first next time."
_ATS_SOURCES = set(ATS_LABELS.values())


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
    note: str = ""  # why a ticked source was not searched (not an error)


@dataclass
class DiscoveryResult:
    jobs: list[Job]
    reports: list[SourceReport]
    total_fetched: int
    cancelled: bool = False
    funnel: dict[str, int] = field(default_factory=dict)  # reject reason -> count, plus "duplicates"


def pick_contact(emails: list[str]) -> str:
    usable = [e for e in emails if is_recruiter_address(e)]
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
        known = directory_board(spec)
        if known is not None:  # "Capital One": on Workday, which can't be guessed from a name
            found.append(known)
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


class _StopAfter(threading.Event):
    """Set when the user presses Stop or the time for one search is up."""

    def __init__(self, cancel: threading.Event | None, seconds: float):
        super().__init__()
        self._cancel = cancel
        self._end = time.monotonic() + seconds

    def is_set(self) -> bool:
        return super().is_set() or time.monotonic() >= self._end or (self._cancel is not None and self._cancel.is_set())

    def wait(self, timeout: float | None = None) -> bool:
        until = self._end if timeout is None else min(self._end, time.monotonic() + timeout)
        while not self.is_set() and (left := until - time.monotonic()) > 0:
            super().wait(min(left, 0.25))
        return self.is_set()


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

    companies.workday_us_facets = store.us_facets
    reset_limits()

    user_cancel, cancel = cancel, _StopAfter(cancel, SEARCH_SECONDS)
    last: list[tuple[str, Callable[[], list[Job]]]] = []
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
        # Workday sites share one request limit, so they take longest: every other source goes
        # first, then the Workday employers that have waited longest since their last search.
        for b in sorted(directory_boards(), key=lambda b: store.searched.get(f"{b.name} ({ATS_LABELS[b.ats]})", "")):
            if (b.ats, b.slug.lower()) in own_boards:
                continue
            label = f"{b.name} ({ATS_LABELS[b.ats]})"
            groups[label] = DIRECTORY_GROUP
            (last if b.ats == "workday" else tasks).append((label, lambda b=b: fetch_board(b, query, cancel)))
    for sid, (label, fn) in BOARD_SOURCES.items():
        if sid == "arbeitnow" and sid in settings.enabled and wants_us_only(query.locations):
            reports.append(SourceReport(label, note="Skipped: it lists jobs in Europe and you search the US."))
        elif sid in settings.enabled:
            tasks.append((label, lambda fn=fn: fn(query, cancel)))
    # Every link these two return is a redirect to a sign-up site, so with that filter on the
    # search would fetch a few hundred postings and throw all of them away.
    relisters = {"jooble", "adzuna"} & settings.enabled if query.skip_aggregator else set()
    for sid in sorted(relisters):
        reports.append(SourceReport(SOURCE_LABELS[sid], note="Skipped: it only links to sign-up sites. To search it "
                                    "anyway, untick 'Skip sign-up / lead-gen sites'."))
    if "jooble" in settings.enabled - relisters:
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
    if "adzuna" in settings.enabled - relisters:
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

    tasks += last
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
                    if rep.group:
                        store.searched[label] = datetime.now(timezone.utc).isoformat()
                except Cancelled:
                    if user_cancel is not None and user_cancel.is_set():
                        cancelled = True
                        rep.error = "Stopped"
                    else:
                        rep.note = NOT_REACHED
                except Exception as exc:  # one failing source must never stop the others
                    rep.error = str(exc) or exc.__class__.__name__
                    rep.seconds = time.perf_counter() - started
                reports.append(rep)
                done += 1
                on_task_done(done, total)
                progress(f"Searching… {done}/{total} sources done · {len(raw)} postings fetched")
                if user_cancel is not None and user_cancel.is_set():
                    cancelled = True
                    break
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
            close_idle()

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
    resume_years = _resume_years(resume_text)
    city_counts = _mass_posted(raw)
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
        if reason == "keyword_weak" and _strong_fit(job, resume_skills):
            reason = query.basic_reject_reason(job, check_keywords=False)
        if not reason:
            analyze_job(job)  # sponsorship, citizenship, clearance, work mode, level, years, pay
            assess_job(job, query.blocked, store.seen.get(f"k:{job.dedup_key}"))  # spam, scams, ghost jobs
            cities = city_counts.get(_opening_key(job), 0)
            if cities >= MASS_POST_CITIES and job.link_kind != LINK_DIRECT and not job.contact:
                job.quality_flags.setdefault(FLAG_SPAM, f"the same job is posted in {cities} cities")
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

    # The employer's own posting also shows up on boards, often with the place written differently.
    own = {_opening_key(j) for j in accepted.values() if j.source in _ATS_SOURCES}
    copies = [k for k, j in accepted.items() if j.source not in _ATS_SOURCES and not j.contact and _opening_key(j) in own]
    for k in copies:
        del accepted[k]
        funnel["duplicates"] = funnel.get("duplicates", 0) + 1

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
        job.title_hit = query.title_match(job)
        if query.off_target(job):
            funnel["off_target"] = funnel.get("off_target", 0) + 1
            continue
        job.is_new = not store.was_seen(job)
        if query.only_new and not job.is_new:
            funnel["seen"] = funnel.get("seen", 0) + 1
            continue
        job.keyword_hits = query.keyword_hits(job)
        job.dismissed = job.uid in store.dismissed
        job.applied = bool(
            job.uid in store.applied
            or (job.url and job.url in applied_urls)
            or (job.apply_url and job.apply_url in applied_urls)
            or (job.contact and job.contact.lower() in applied_emails)
        )
        job.relevance = relevance_score(
            job, bool(query.keywords), bool(resume_skills), resume_years=resume_years, any_level=query.level == ANY)
        jobs.append(job)
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    jobs.sort(key=lambda j: (j.relevance, j.posted or epoch), reverse=True)
    return jobs


MASS_POST_CITIES = 4  # one staffing "job" listed in this many cities is resume collection, not an opening


def _opening_key(job: Job) -> str:
    """Company + title without the place: the same opening on any site."""
    company = company_key(job.company) or norm_text(job.company)
    title = norm_text(re.sub(r"\([^)]*\)", " ", job.title or "")) or norm_text(job.title)
    return f"{company}|{title}" if company and title else f"?{job.uid}"


def _mass_posted(raw: list[Job]) -> dict[str, int]:
    """How many different cities each opening is listed in (employers' own sites excluded)."""
    cities: dict[str, set[str]] = {}
    for j in raw:
        if j.source not in _ATS_SOURCES and j.location and not j.remote:
            cities.setdefault(_opening_key(j), set()).add(norm_text(j.location.split(",")[0]))
    return {k: len(v) for k, v in cities.items()}


def _resume_years(resume_text: str) -> float | None:
    years = detect_resume_true_years(resume_text or "")
    try:
        return float(years.rstrip("+")) if years else None
    except ValueError:
        return None


def _strong_fit(job: Job, resume_skills: set[str]) -> bool:
    """A developer role whose JD names the keyword once but otherwise fits the resume well."""
    if job.is_snippet or not is_builder_title(job.title):
        return False
    match, shared, _missing = score_against_resume(f"{job.title}\n{job.description}", resume_skills)
    return match is not None and match >= STRONG_MATCH and len(shared) >= MIN_SHARED_SKILLS


def refresh_saved(jobs: list[Job]) -> None:
    """Fill in where each apply link goes for results saved before that was recorded, so the
    'sign-up sites' filter applies to them too."""
    for job in jobs:
        if not job.link_kind:
            job.link_kind = _link_kind(job)


def carry_over(previous: list[Job], fresh: list[Job], query: SearchQuery) -> list[Job]:
    """
    Jobs from the last list to keep under the new ones. With 'Never show a job twice' a search only
    returns new openings; without this, every search would erase the ones you hadn't got to yet.
    """
    uids = {j.uid for j in fresh}
    keys = {j.dedup_key for j in fresh}
    kept = []
    for job in previous:
        if job.uid in uids or job.dedup_key in keys or job.applied or job.dismissed or query.too_old(job):
            continue
        if query.keywords and not job.title_hit and not job.keyword_hits:
            continue
        if query.keywords and query.keyword_reject(job) == "keywords":  # the keywords changed since
            continue
        job.is_new = False
        kept.append(job)
    return kept


def relevance_score(job: Job, has_keywords: bool = True, has_resume: bool = True, *,
                    resume_years: float | None = None, any_level: bool = False) -> int:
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
    score += {LINK_DIRECT: 12, LINK_BOARD: 2, LINK_AGGREGATOR: -15}.get(job.link_kind, 0)
    if job.quality_flags:
        score -= 10
    if resume_years and job.years_min is not None and job.years_min >= resume_years + 3:
        score -= 8  # asks for clearly more experience than the resume shows
    if any_level and job.seniority == LEVEL_MANAGER:
        score -= 8  # managing people, not the hands-on job the keywords describe
    if has_keywords and not job.title_hit and has_resume:
        # "C++ Developer", "Engineer (Go)": the title names another skill you don't have.
        score -= 12 if extract_skills(job.title) & set(job.missing_skills) else 0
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
    if kind != LINK_DIRECT and "·" in job.source:
        # "Google Jobs · Talents by Vaia": re-listers also post under addresses nobody knows.
        named = classify_name(job.source.split("·", 1)[1])
        kind = named if named == LINK_AGGREGATOR else kind or named
    return kind


def _richness(job: Job) -> tuple:
    # When the same opening comes from several sources, keep the copy with the most direct link
    # (the employer's own posting beats a Lensa re-listing of it), then the one with a contact / full JD.
    return (bool(job.contact), _LINK_RANK.get(job.link_kind, 1), len(job.description or ""), job.posted is not None)


__all__ = [
    "ATS_LABELS", "BOARD_SOURCES", "DEFAULT_SOURCES", "DIRECTORY_GROUP", "KEY_SOURCES", "NOT_REACHED", "REJECT_LABELS",
    "SOURCE_COMPANIES", "SOURCE_DIRECTORY", "SOURCE_INBOX", "SOURCE_LABELS",
    "DiscoveryResult", "SourceReport", "SourceSettings", "carry_over", "pick_contact", "postprocess", "refresh_saved", "run_discovery",
]
