"""Search criteria, keyword/location matching and employment-type classification."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

from medhai_app.discovery.eligibility import (
    AUTH_STATUSES,
    LEVEL_LEAD,
    LEVEL_MANAGER,
    LEVEL_MID,
    LEVEL_SENIOR,
    LEVELS,
    PREFERRED_SUFFIX,
    SPONSOR_YES,
    analyze_job,
    auth_blocked_for,
    blocks_visa_holders,
    jd_missing,
)
from medhai_app.discovery.quality import (
    FLAG_BLOCKED,
    FLAG_FREE_EMAIL,
    FLAG_GHOST,
    FLAG_NO_COMPANY,
    FLAG_REPOST,
    FLAG_SCAM,
    FLAG_SPAM,
    assess_job,
    email_domain,
    matches_block_list,
)
from medhai_app.discovery.models import Job
from medhai_app.discovery.skills import skill_part

JOB_TYPE_ANY = "Any"
JOB_TYPE_CONTRACT = "Contract / C2C"
JOB_TYPE_FULLTIME = "Full-time / W2"
JOB_TYPE_CHOICES = (JOB_TYPE_ANY, JOB_TYPE_CONTRACT, JOB_TYPE_FULLTIME)

ANY = "Any"
SPONSOR_EXCLUDE = "Exclude no-sponsorship / citizen-only"
SPONSOR_ONLY = "Only jobs that say they sponsor"
SPONSOR_CHOICES = (ANY, SPONSOR_EXCLUDE, SPONSOR_ONLY)
CLEARANCE_EXCLUDE = "Exclude jobs that mention clearance"
CLEARANCE_EXCLUDE_REQUIRED = "Exclude only required clearance"
CLEARANCE_ONLY = "Only clearance jobs"
CLEARANCE_CHOICES = (ANY, CLEARANCE_EXCLUDE, CLEARANCE_EXCLUDE_REQUIRED, CLEARANCE_ONLY)
AUTH_CHOICES = (ANY, *AUTH_STATUSES)
WORK_MODE_CHOICES = (ANY, "Remote", "Hybrid", "On-site", "Remote or hybrid")
LEVEL_CHOICES = (ANY, *LEVELS, "Mid & senior", "Senior & above")
_LEVEL_GROUPS = {
    "Mid & senior": {LEVEL_MID, LEVEL_SENIOR},
    "Senior & above": {LEVEL_SENIOR, LEVEL_LEAD, LEVEL_MANAGER},
}


def split_terms(raw: str) -> list[str]:
    """Split a comma / newline / semicolon separated list, dropping blanks and duplicates."""
    seen, out = set(), []
    for part in re.split(r"[,\n;]+", raw or ""):
        term = part.strip()
        if term and term.lower() not in seen:
            seen.add(term.lower())
            out.append(term)
    return out


def _words(text: str) -> list[str]:
    return [w for w in re.split(r"[^a-z0-9+#.]+", (text or "").lower()) if w]


def term_in_text(term: str, text: str) -> bool:
    """True when every word of `term` appears in `text` as a whole word (order-independent)."""
    hay = f" {' '.join(_words(text))} "
    words = _words(term)
    return bool(words) and all(f" {w} " in hay for w in words)


def term_count(term: str, text: str) -> int:
    """How many times `term` appears as a phrase (1 when only its words appear, scattered)."""
    words = _words(term)
    if not words:
        return 0
    hay = f" {' '.join(_words(text))} "
    n = hay.count(f" {' '.join(words)} ")
    if n == 0 and all(f" {w} " in hay for w in words):
        n = 1
    return n


# A keyword that is not in the title must be a real part of the JD, not one passing mention
# ("Kotlin/Java a plus" in an Android role, "Java" in an avionics test list).
MIN_BODY_MENTIONS = 2


# ---------- Location ----------

_US_STATES = (
    "alabama alaska arizona arkansas california colorado connecticut delaware florida georgia hawaii "
    "idaho illinois indiana iowa kansas kentucky louisiana maine maryland massachusetts michigan "
    "minnesota mississippi missouri montana nebraska nevada ohio oklahoma oregon pennsylvania "
    "tennessee texas utah vermont virginia washington wisconsin wyoming"
).split() + ["new hampshire", "new jersey", "new mexico", "new york", "north carolina", "north dakota",
             "rhode island", "south carolina", "south dakota", "west virginia", "district of columbia"]
# Two-letter codes, minus ones that collide with common country codes (IN = India, DE = Germany).
_US_CODES = (
    "AL AK AZ AR CA CO CT FL GA HI ID IL IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND "
    "OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC"
).split()
_US_CITIES = (
    "new york city|nyc|manhattan|brooklyn|san francisco|bay area|sf bay|silicon valley|seattle|bellevue|redmond|"
    "boston|cambridge, ma|austin|dallas|houston|san antonio|plano|irving|frisco|denver|boulder|chicago|atlanta|miami|"
    "tampa|orlando|charlotte|raleigh|durham|nashville|phoenix|scottsdale|salt lake|los angeles|santa monica|"
    "san diego|san jose|palo alto|mountain view|sunnyvale|menlo park|oakland|portland|philadelphia|pittsburgh|"
    "detroit|minneapolis|st\\. louis|kansas city|columbus|cleveland|cincinnati|indianapolis|baltimore|"
    "washington, d\\.?c|arlington, va|reston|mclean|herndon|richmond|jersey city|newark|hoboken|stamford|"
    "hartford|providence|las vegas|sacramento|irvine|wilmington|milwaukee|omaha|des moines|boise|honolulu"
)
_US_STRONG = re.compile(
    r"\b(united states|usa|u\.s\.a?\.?|us)\b|"
    + r"\b(" + "|".join(_US_STATES) + r")\b|"
    + r"\b(north america|americas|" + _US_CITIES + r")\b",
    re.IGNORECASE,
)
_US_CODE_RE = re.compile(r",\s*(" + "|".join(_US_CODES) + r")\b")
# A state code alone ("Chennai, TN, India") is not enough when another country is named.
_FOREIGN = re.compile(
    r"\b(india|bengaluru|bangalore|hyderabad|chennai|pune|noida|gurgaon|gurugram|mumbai|kolkata|canada|toronto|"
    r"vancouver|montreal|mexico|brazil|argentina|colombia|chile|costa rica|uk|united kingdom|england|london|ireland|"
    r"dublin|germany|berlin|munich|france|paris|spain|madrid|barcelona|portugal|lisbon|italy|netherlands|amsterdam|"
    r"belgium|switzerland|zurich|austria|poland|warsaw|krakow|romania|bulgaria|serbia|hungary|czech|ukraine|sweden|"
    r"norway|denmark|finland|israel|tel aviv|turkey|uae|dubai|egypt|nigeria|kenya|south africa|singapore|malaysia|"
    r"philippines|manila|vietnam|indonesia|thailand|japan|tokyo|china|hong kong|taiwan|korea|seoul|australia|"
    r"sydney|melbourne|new zealand|pakistan|bangladesh|sri lanka|emea|apac|latam|europe)\b",
    re.IGNORECASE,
)


# The country or a full state name: stronger evidence than a city ("San Jose" is also in Costa Rica).
_US_DEFINITE = re.compile(
    r"\b(united states|usa|u\.s\.a?\.?|us|" + "|".join(_US_STATES) + r")\b", re.IGNORECASE
)


def in_us(loc: str) -> bool:
    # "Costa Rica, San Jose": a foreign country wins over a US-sounding city, unless the US or a
    # state is named too ("Dublin, Ohio", "Albuquerque, New Mexico", "Remote - US or Canada").
    if _FOREIGN.search(loc) and not _US_DEFINITE.search(loc):
        return False
    if _US_STRONG.search(loc):
        return True
    return bool(_US_CODE_RE.search(loc))


def wants_us_only(locations: list[str]) -> bool:
    """True when every wanted location is the US as a whole, so a source can filter by country itself."""
    return bool(locations) and all(loc.strip().lower() in _US_ALIASES - {"north america", "americas"} for loc in locations)


_US_ALIASES = {"us", "usa", "u.s.", "u.s.a.", "united states", "united states of america", "america",
               "north america", "americas"}
_UK_ALIASES = {"uk", "u.k.", "united kingdom", "england", "britain", "great britain"}
_UK_PATTERN = re.compile(r"\b(uk|united kingdom|england|scotland|wales|london|gb)\b", re.IGNORECASE)


_OPEN_WORDS = re.compile(
    r"\b(remote|anywhere|worldwide|global|globally|in the world|work from home|wfh|fully|100%|location|flexible|"
    r"distributed|any|n/?a|tbd|multiple locations?|first)\b|[\s()\[\],;:/|\-–·]+",
    re.IGNORECASE,
)


def is_open_remote(job: Job) -> bool:
    """Remote with no country restriction ("Remote", "Anywhere", "Worldwide"): open to every location."""
    loc = job.location or ""
    if not (job.remote or re.search(r"remote|anywhere|worldwide|global", loc, re.IGNORECASE)):
        return False
    return not _OPEN_WORDS.sub("", loc).strip()


def location_matches(job: Job, wanted: list[str]) -> bool:
    if not wanted:
        return True
    loc = job.location or ""
    is_remote = job.remote or any(w in loc.lower() for w in ("remote", "anywhere", "worldwide"))
    if is_open_remote(job):
        return True
    for alt in wanted:
        a = alt.strip().lower()
        if not a:
            continue
        # "Remote US" / "US remote": remote AND in that place.
        words = a.split()
        if len(words) > 1 and "remote" in words:
            rest = " ".join(w for w in words if w != "remote")
            if is_remote and location_matches(job, [rest]):
                return True
            continue
        if a in ("remote", "anywhere", "worldwide"):
            if job.remote or "remote" in loc.lower() or "anywhere" in loc.lower() or "worldwide" in loc.lower():
                return True
            continue
        if a in _US_ALIASES:
            if in_us(loc):
                return True
            continue
        if a in _UK_ALIASES:
            if _UK_PATTERN.search(loc):
                return True
            continue
        if a in loc.lower():
            return True
    return False


# ---------- Employment type ----------

_C2C_RE = re.compile(r"\b(c2c|corp[\s\-]*to[\s\-]*corp|corp2corp|1099)\b", re.IGNORECASE)
_CONTRACT_RE = re.compile(
    r"\b(contract|contractor|contract[\s\-]to[\s\-]hire|c2h|freelance|temporary|temp)\b", re.IGNORECASE
)
_DURATION_RE = re.compile(r"\b(duration|\d+\s*\+?\s*months?)\b", re.IGNORECASE)
_FULLTIME_RE = re.compile(r"\b(full[\s\-]?time|permanent|fte|w2 only|direct hire)\b", re.IGNORECASE)
_PARTTIME_RE = re.compile(r"\bpart[\s\-]?time\b", re.IGNORECASE)
_INTERN_RE = re.compile(r"\b(intern|internship|co-op|apprentice)\b", re.IGNORECASE)


def classify_job_type(job: Job) -> str:
    """Best-effort label from the source's employment field, title and description."""
    label = (job.employment or "").lower().replace("_", " ")
    head = (job.description or "")[:4000]
    title = job.title or ""
    c2c = bool(_C2C_RE.search(title) or _C2C_RE.search(head))
    if _INTERN_RE.search(title):  # internships are often labelled "Full time" by the careers system
        return "Internship"

    if label:
        if any(k in label for k in ("contract", "freelance", "temporary", "temp", "contractor")):
            return "Contract (C2C)" if c2c else "Contract"
        if "intern" in label:
            return "Internship"
        if "part" in label:
            return "Part-time"
        if any(k in label for k in ("full", "permanent", "regular")):
            return "Contract (C2C)" if c2c else "Full-time"

    if c2c:
        return "Contract (C2C)"
    if _INTERN_RE.search(title):
        return "Internship"
    if _CONTRACT_RE.search(title):
        return "Contract"
    if _CONTRACT_RE.search(head[:1500]) and _DURATION_RE.search(head):
        return "Contract"
    if _PARTTIME_RE.search(title) or _PARTTIME_RE.search(head[:800]):
        return "Part-time"
    if _FULLTIME_RE.search(title) or _FULLTIME_RE.search(head):
        return "Full-time"
    return ""


def is_contract_type(job_type: str) -> bool:
    return job_type.startswith("Contract")


# ---------- Query ----------


# Titles that are plausibly technical: used to decide which postings are worth fetching in full
# when a skill keyword (e.g. "java") might only appear in the description.
_TECH_TITLE_RE = re.compile(
    r"\b(engineer|engineering|developer|programmer|architect|sde|swe|software|backend|back[\s\-]end|frontend|"
    r"front[\s\-]end|full[\s\-]?stack|devops|sre|reliability|platform|data|analytics|analyst|scientist|ml|ai|"
    r"cloud|infrastructure|security|qa|test|automation|integration|technical|technology|tech|it|systems?|"
    r"application|applications|mobile|ios|android|web|database|dba|etl|consultant|lead|staff|principal)\b",
    re.IGNORECASE,
)


# Titles of people who write the software. One mention of the keyword is enough for these when the
# rest of the JD fits the resume; a tester's or security analyst's JD mentions Java in passing.
_BUILDER_TITLE_RE = re.compile(
    r"\b(developer|programmer|software\s+(development\s+)?engineer(ing)?|full[\s\-]?stack|back[\s\-]?end|"
    r"application\s+engineer|applications?\s+architect|solutions?\s+architect|software\s+architect|sde|swe|"
    r"member\s+of\s+technical\s+staff)\b", re.IGNORECASE)
_NOT_BUILDER_RE = re.compile(
    r"\b(test|tester|testing|qa|sdet|quality|security|network|sales|support|firmware|embedded|hardware|"
    r"intern|internship|ui|front[\s\-]?end|business|data\s+scientist)\b", re.IGNORECASE)
STRONG_MATCH = 70  # resume match that makes a single mention count
OFF_TARGET_MATCH = 45  # below this, a job that only mentions the keyword is about other skills
MIN_SHARED_SKILLS = 5  # "100% match" on two recognised skills proves nothing


def is_builder_title(title: str) -> bool:
    return bool(_BUILDER_TITLE_RE.search(title or "")) and not _NOT_BUILDER_RE.search(title or "")


@dataclass
class SearchQuery:
    keywords: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    locations: list[str] = field(default_factory=list)
    max_age_days: int | None = 7
    job_type: str = JOB_TYPE_ANY
    remote_only: bool = False
    search_description: bool = False
    only_with_email: bool = False
    # Read from each JD (see eligibility.py)
    work_mode: str = ANY
    sponsorship: str = ANY
    clearance: str = ANY
    level: str = ANY
    max_years: int | None = None  # hide jobs asking for more years of experience than this
    min_pay: int | None = None  # annual USD
    pay_required: bool = False  # hide jobs that don't state pay
    jd_must: list[str] = field(default_factory=list)  # every term must be in the title or JD
    jd_exclude: list[str] = field(default_factory=list)  # no term may be in the title or JD
    min_match: int | None = None  # resume match %, applied after scoring
    only_new: bool = False  # hide jobs found by an earlier search
    hide_undated: bool = True  # with a 'Posted within' window, drop jobs whose source gives no date
    # Work authorization (strict visa rules)
    work_auth: str = ANY  # one of eligibility.AUTH_STATUSES: drop JDs that rule this status out
    exclude_no_c2c: bool = False  # drop "W2 only / no C2C / no third parties" JDs
    everify_only: bool = False  # keep only employers that say they use E-Verify (STEM OPT)
    hide_no_jd: bool = False  # drop jobs whose source gave no description (nothing could be checked)
    # Spam, scams and ghost jobs (see quality.py)
    skip_scam: bool = True
    skip_spam: bool = True
    skip_ghost: bool = True
    skip_repost: bool = True
    skip_no_company: bool = True
    skip_free_email: bool = False
    skip_aggregator: bool = True  # hide jobs whose only link is a sign-up / lead-gen re-lister
    skip_off_target: bool = True  # hide jobs that only mention the keyword and barely fit the resume
    blocked: list[str] = field(default_factory=list)  # company names, email domains or websites
    skip_domains: frozenset = field(default_factory=frozenset, repr=False)  # recruiter domains you already emailed
    # Set by the engine when only_new is on: "k:<dedup key>" of every job found before, so
    # sources skip downloading those descriptions. `seen_skips` counts the skips (thread-safe append).
    seen_keys: frozenset = field(default_factory=frozenset, repr=False)
    seen_skips: list = field(default_factory=list, repr=False)

    def __post_init__(self):
        if self.remote_only and self.work_mode == ANY:
            self.work_mode = "Remote"
        self.remote_only = self.work_mode == "Remote"

    def _body_terms(self) -> list[str]:
        """
        What may also match in the description: the technology of a skill keyword
        ("java developer" -> "java"), or every keyword when 'search description' is on.
        """
        out = []
        for t in self.keywords:
            skill = skill_part(t)
            if skill:
                out.append(skill)
            elif self.search_description:
                out.append(t)
        return out

    def title_match(self, job: Job) -> bool:
        return not self.keywords or any(term_in_text(t, job.title) for t in self.keywords)

    def keyword_hits(self, job: Job) -> int:
        """Most mentions of any one keyword (or its skill) in the JD."""
        body = job.description or ""
        terms = list(dict.fromkeys([*self.keywords, *self._body_terms()]))
        return max((term_count(t, body) for t in terms), default=0) if body else 0

    def keyword_match(self, job: Job) -> bool:
        return self.keyword_reject(job) is None

    def keyword_reject(self, job: Job) -> str | None:
        """None when the job matches the keywords; else 'keywords' or 'keyword_weak'."""
        if not job.title:
            return "keywords"
        if self.title_match(job):
            return None
        body = job.description or ""
        if not body:
            return "keywords"
        # A skill mentioned only in the description counts for technical roles; with
        # "search description" on, any role counts.
        if not self.search_description and not _TECH_TITLE_RE.search(job.title or ""):
            return "keywords"
        terms = self._body_terms()
        if not any(term_in_text(t, body) for t in terms):
            return "keywords"
        # Snippets are too short to count mentions: one is enough there.
        need = 1 if job.is_snippet else MIN_BODY_MENTIONS
        if max(term_count(t, body) for t in terms) < need:
            return "keyword_weak"
        return None

    def too_old(self, job: Job) -> bool:
        if not self.max_age_days:
            return False
        age = job.age_days()
        if age is None:
            return False
        p = job.posted
        if (p.hour, p.minute, p.second) == (0, 0, 0):
            # Date-only values ("2026-12-02") are stored as midnight UTC: compare calendar days, so
            # "within 1 day" keeps today's and yesterday's postings in any time zone.
            return (datetime.now().date() - p.date()).days > self.max_age_days
        return age > self.max_age_days

    def exclude_match(self, job: Job) -> bool:
        return any(term_in_text(t, job.title) or term_in_text(t, job.company) for t in self.exclude)

    def worth_fetching(self, job: Job, *, server_searched: bool = False) -> bool:
        """
        Cheap check on a listing that has no description yet (title / location / date only),
        used to decide whether to download the full posting. Unknown fields never reject.
        `server_searched` means the source already ran our keywords as a full-text search.
        """
        if not job.title or self.exclude_match(job):
            return False
        if self.blocked and job.company and matches_block_list(job, self.blocked):
            return False
        if self.keywords and not self.title_match(job):
            # These would be rejected after the download (see keyword_reject): save the request.
            if not self._body_terms():
                return False
            if not _TECH_TITLE_RE.search(job.title) and not (server_searched and self.search_description):
                return False
        if job.location and not re.fullmatch(r"\d+\s+locations?", job.location.strip(), re.IGNORECASE):
            if self.locations and not location_matches(job, self.locations):
                return False
            if self.remote_only and not (job.remote or "remote" in job.location.lower()):
                return False
        if self.too_old(job):
            return False
        # Already found by an earlier search: don't spend a download on it (checked last so
        # the count only includes jobs that would otherwise have been fetched).
        if self.only_new and job.company and f"k:{job.dedup_key}" in self.seen_keys:
            self.seen_skips.append(1)
            return False
        return True

    def basic_reject_reason(self, job: Job, *, check_keywords: bool = True) -> str | None:
        """The cheap checks (title, date, place, type, email), run before the JD is analysed."""
        if check_keywords:
            kw = self.keyword_reject(job)
            if kw:
                return kw
        if self.exclude_match(job):
            return "exclude"
        if self.too_old(job):
            return "age"
        if self.max_age_days and self.hide_undated and job.posted is None:
            return "undated"
        if self.locations and not location_matches(job, self.locations):
            return "location"
        if self.job_type == JOB_TYPE_CONTRACT and not is_contract_type(job.job_type):
            return "type"
        # Most company boards do not state a type; unknown counts as full-time.
        if self.job_type == JOB_TYPE_FULLTIME and job.job_type not in ("Full-time", ""):
            return "type"
        if self.only_with_email and not job.contact:
            return "email"
        # A re-lister link is only a problem when there's nothing else: a recruiter email still works.
        if self.skip_aggregator and job.link_kind == "aggregator" and not job.contact:
            return "aggregator"
        return None

    def detail_reject_reason(self, job: Job, live: bool = False) -> str | None:
        """Checks on what analyze_job read from the JD. Unknown values pass unless a filter says 'only'."""
        mode = self.work_mode
        if mode != ANY:
            ok = {"Remote": ("Remote",), "Hybrid": ("Hybrid",), "On-site": ("On-site",),
                  "Remote or hybrid": ("Remote", "Hybrid")}.get(mode, ())
            if job.work_mode not in ok:
                return "mode"
        if self.hide_no_jd and jd_missing(job):
            return "no_jd"
        if self.work_auth != ANY and auth_blocked_for(job, self.work_auth):
            return "auth"
        if self.exclude_no_c2c and job.c2c == "No":
            return "c2c"
        if self.everify_only and not job.everify:
            return "everify"
        if self.sponsorship == SPONSOR_ONLY and job.sponsorship != SPONSOR_YES:
            return "sponsorship"
        if self.sponsorship == SPONSOR_EXCLUDE and blocks_visa_holders(job):
            return "sponsorship"
        if self.clearance == CLEARANCE_EXCLUDE and job.clearance:
            return "clearance"
        if self.clearance == CLEARANCE_EXCLUDE_REQUIRED and job.clearance and not job.clearance.endswith(PREFERRED_SUFFIX):
            return "clearance"
        if self.clearance == CLEARANCE_ONLY and not job.clearance:
            return "clearance"
        if self.level != ANY and job.seniority not in _LEVEL_GROUPS.get(self.level, {self.level}):
            return "level"
        if self.max_years is not None and job.years_min is not None and job.years_min > self.max_years:
            return "years"
        if self.pay_required and job.pay_min is None:
            return "pay"
        if self.min_pay and job.pay_min is not None and job.pay_min < self.min_pay:
            return "pay"
        if self.jd_must or self.jd_exclude:
            text = f"{job.title}\n{job.description}"
            if any(not term_in_text(t, text) for t in self.jd_must):
                return "jd_must"
            if any(term_in_text(t, text) for t in self.jd_exclude):
                return "jd_exclude"
        return self.quality_reject_reason(job, live=live)

    def quality_reject_reason(self, job: Job, live: bool = False) -> str | None:
        """Spam, scam and ghost checks on what quality.assess_job found. `live` re-reads the block list."""
        flags = job.quality_flags or {}
        if live:
            if matches_block_list(job, self.blocked):
                return FLAG_BLOCKED
        elif FLAG_BLOCKED in flags:
            return FLAG_BLOCKED
        for flag, on in ((FLAG_SCAM, self.skip_scam), (FLAG_SPAM, self.skip_spam),
                         (FLAG_GHOST, self.skip_ghost), (FLAG_REPOST, self.skip_repost),
                         (FLAG_NO_COMPANY, self.skip_no_company), (FLAG_FREE_EMAIL, self.skip_free_email)):
            if on and flag in flags:
                return flag
        if self.skip_domains and job.contact and email_domain(job.contact) in self.skip_domains:
            return "contacted"
        return None

    def live_reject_reason(self, job: Job) -> str | None:
        """
        Re-checks a job already in the results against the current criteria, so changing a filter
        updates the list at once. Uses the stored analysis (no regex over the JD except 'Must mention'
        and 'Skip if JD mentions'). Keywords are not re-checked: changing them needs a new search.
        """
        return (self.basic_reject_reason(job, check_keywords=False) or self.detail_reject_reason(job, live=True)
                or ("match" if self.match_rejected(job) else None)
                or ("off_target" if self.off_target(job) else None))

    def reject_reason(self, job: Job) -> str | None:
        """Why a job is filtered out (a key of REJECT_LABELS), or None when it is accepted."""
        reason = self.basic_reject_reason(job)
        if reason:
            return reason
        analyze_job(job)
        assess_job(job, self.blocked)
        return self.detail_reject_reason(job)

    def match_rejected(self, job: Job) -> bool:
        """Below the minimum resume match (jobs without a score are kept)."""
        return bool(self.min_match) and job.match is not None and job.match < self.min_match

    def off_target(self, job: Job) -> bool:
        """The keyword is only in the JD, and most skills the JD asks for are not on the resume."""
        return (self.skip_off_target and bool(self.keywords) and not job.title_hit
                and job.match is not None and job.match < OFF_TARGET_MATCH)

    def accepts(self, job: Job) -> bool:
        return self.reject_reason(job) is None


# Order matters: it is the order the filters run in, shown as a funnel when nothing matches.
REJECT_LABELS = {
    "keywords": "didn't match your keywords",
    "keyword_weak": "mentioned your keyword only once in passing (not in the title)",
    "exclude": "matched an Exclude word",
    "age": "were older than 'Posted within'",
    "undated": "had no posted date (so they could be old)",
    "location": "were in other locations",
    "type": "were a different job type",
    "email": "had no recruiter email",
    "aggregator": "only linked to sign-up / lead-gen sites (Lensa, Jooble, JobLeads…), not the employer",
    "mode": "had a different work mode (remote / hybrid / on-site)",
    "no_jd": "had no job description to check",
    "auth": "rule out your work authorization",
    "c2c": "were W2-only / no C2C / no third parties",
    "everify": "didn't say they use E-Verify",
    "sponsorship": "failed the visa sponsorship check",
    "clearance": "failed the security clearance check",
    "level": "were a different experience level",
    "years": "asked for more years of experience than your maximum",
    "pay": "paid below your minimum, or listed no pay",
    "jd_must": "didn't mention every 'Must mention' term",
    "jd_exclude": "mentioned a 'Skip if JD mentions' term",
    "blocked": "are on your block list",
    "scam": "looked like scams (fees, Telegram/WhatsApp interviews, cheques for equipment…)",
    "spam": "were vendor spam (hotlists, bench sales, shouty titles)",
    "ghost": "were ghost / evergreen postings (talent pool, general application…)",
    "repost": "were old openings reposted with a new date",
    "no_company": "named no company",
    "free_email": "came from recruiters using gmail / yahoo / outlook addresses",
    "contacted": "were from recruiters you already emailed",
    "off_target": "only mention your keyword and mostly ask for skills not on your resume",
    "match": "were below your minimum resume match",
    "seen": "were already found by an earlier search (never shown twice)",
}
