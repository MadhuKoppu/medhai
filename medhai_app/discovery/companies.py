"""
Company career pages served by public applicant-tracking-system (ATS) APIs.

None of these need an API key: they are the same public feeds the companies' own
careers pages load. Supported: Greenhouse, Lever, Ashby, SmartRecruiters, Workable,
Recruitee, Workday, Oracle Cloud (JPMorgan, Goldman Sachs, Amex...) and Amazon.
"""

from __future__ import annotations

import re
import threading
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from medhai_app.discovery.filters import SearchQuery, in_us, location_matches, wants_us_only
from medhai_app.discovery.http import HttpError, build_url, request_json
from medhai_app.discovery.models import Job
from medhai_app.discovery.textclean import (
    html_to_text,
    parse_date,
    parse_relative_posted,
)

ATS_LABELS = {
    "greenhouse": "Greenhouse",
    "lever": "Lever",
    "ashby": "Ashby",
    "smartrecruiters": "SmartRecruiters",
    "workable": "Workable",
    "recruitee": "Recruitee",
    "workday": "Workday",
    "oracle": "Oracle Cloud",
    "amazon": "Amazon Jobs",
}
# These need a full careers-site address, not just a name.
_URL_ONLY = ("workday", "oracle")
# Order used when guessing which ATS a company uses from its name.
PROBE_ORDER = ("greenhouse", "lever", "ashby", "workable", "smartrecruiters", "recruitee")

MAX_DETAIL_FETCHES = 50  # per board, for APIs whose list endpoint has no description
MAX_KEYWORD_QUERIES = 5


@dataclass(frozen=True)
class Board:
    ats: str
    slug: str
    host: str = ""  # Workday / Oracle, e.g. nvidia.wd5.myworkdayjobs.com
    site: str = ""  # Workday / Oracle, e.g. NVIDIAExternalCareerSite, CX_1001
    name: str = ""  # display name, when known (built-in directory)

    @property
    def label(self) -> str:
        return self.name or f"{ATS_LABELS.get(self.ats, self.ats)}: {self.slug}"

    @property
    def company(self) -> str:
        return self.name or pretty_company(self.slug)

    def to_spec(self) -> str:
        if self.ats == "workday":
            return f"https://{self.host}/{self.site}"
        if self.ats == "oracle":
            return f"https://{self.host}/hcmUI/CandidateExperience/en/sites/{self.site}"
        return f"{self.ats}:{self.slug}"


# ---------------- Parsing what the user typed ----------------

_URL_PATTERNS = [
    ("greenhouse", re.compile(r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board\?for=)?([\w\-]+)", re.I)),
    ("greenhouse", re.compile(r"boards-api\.greenhouse\.io/v1/boards/([\w\-]+)", re.I)),
    ("lever", re.compile(r"jobs\.(?:eu\.)?lever\.co/([\w\-.]+)", re.I)),
    ("ashby", re.compile(r"jobs\.ashbyhq\.com/([\w\-.%]+)", re.I)),
    ("smartrecruiters", re.compile(r"(?:jobs|careers)\.smartrecruiters\.com/([\w\-]+)", re.I)),
    ("workable", re.compile(r"apply\.workable\.com/([\w\-]+)", re.I)),
    ("workable", re.compile(r"([\w\-]+)\.workable\.com", re.I)),
    ("recruitee", re.compile(r"([\w\-]+)\.recruitee\.com", re.I)),
]
_WORKDAY_RE = re.compile(r"([\w\-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([\w\-]+)", re.I)
_ORACLE_RE = re.compile(r"([\w\-.]+\.oraclecloud\.com)/hcmUI/CandidateExperience/[\w\-]+/sites/([\w\-]+)", re.I)


def parse_board_spec(line: str) -> Board | str | None:
    """
    Turn one line of the companies box into a Board.
    Accepts a careers URL, `ats:slug` (e.g. `lever:palantir`), or a plain company
    name, which is returned as a string so it can be auto-detected.
    """
    text = (line or "").strip()
    if not text or text.startswith("#"):
        return None
    m = _WORKDAY_RE.search(text)
    if m:
        tenant, wd, site = m.group(1), m.group(2), m.group(3)
        return Board("workday", tenant.lower(), host=f"{tenant.lower()}.{wd.lower()}.myworkdayjobs.com", site=site)
    m = _ORACLE_RE.search(text)
    if m:
        return Board("oracle", m.group(1).lower(), host=m.group(1).lower(), site=m.group(2))
    if re.search(r"\bamazon\.jobs\b", text, re.I) or text.lower() == "amazon":
        return Board("amazon", "amazon", name="Amazon")
    for ats, pat in _URL_PATTERNS:
        m = pat.search(text)
        if m and m.group(1).lower() not in ("www", "apply", "jobs", "careers"):
            return Board(ats, urllib.parse.unquote(m.group(1)))
    m = re.match(r"^\s*([a-z]+)\s*:\s*(\S.*)$", text, re.I)
    if m and m.group(1).lower() in ATS_LABELS and m.group(1).lower() not in _URL_ONLY:
        return Board(m.group(1).lower(), m.group(2).strip())
    return text  # company name to auto-detect


def slug_candidates(name: str) -> list[str]:
    base = name.strip()
    low = base.lower()
    cands = [
        re.sub(r"[^a-z0-9]", "", low),
        re.sub(r"[^a-z0-9]+", "-", low).strip("-"),
        re.sub(r"[^a-z0-9]+", "_", low).strip("_"),
        re.sub(r"[^A-Za-z0-9]", "", base),  # SmartRecruiters identifiers are case-sensitive
    ]
    out = []
    for c in cands:
        if c and c not in out:
            out.append(c)
    return out


# ---------------- Fetchers ----------------


def pretty_company(slug: str) -> str:
    """'palantir' -> 'Palantir', 'scale-ai' -> 'Scale Ai'; mixed-case names are kept."""
    return slug.replace("-", " ").replace("_", " ").title() if slug.islower() else slug


def _greenhouse_job(board: Board, j: dict) -> Job:
    loc = (j.get("location") or {}).get("name", "")
    meta = {str(m.get("name", "")).lower(): m.get("value") for m in (j.get("metadata") or []) if isinstance(m, dict)}
    employment = next((str(v) for k, v in meta.items() if "employment" in k or "job type" in k), "")
    return Job(
        source="Greenhouse", title=j.get("title", ""), company=board.name or j.get("company_name") or pretty_company(board.slug),
        location=loc, remote="remote" in loc.lower(), employment=employment,
        posted=parse_date(j.get("first_published") or j.get("updated_at")),
        url=j.get("absolute_url", ""), apply_url=j.get("absolute_url", ""),
        description=html_to_text(j.get("content", "")), external_id=f"{board.slug}:{j.get('id')}",
    )


def _greenhouse(board: Board, query: SearchQuery, cancel) -> list[Job]:
    # The plain list is small (no descriptions); fetch descriptions only for postings worth it.
    base = f"https://boards-api.greenhouse.io/v1/boards/{urllib.parse.quote(board.slug)}/jobs"
    listing = request_json(base, cancel=cancel, timeout=30).get("jobs", [])
    previews = [(j, _greenhouse_job(board, j)) for j in listing]
    wanted = [(j, pv) for j, pv in previews if query.worth_fetching(pv)]
    if not wanted:
        return []
    wanted = [j for j, _pv in _best_first(wanted, query)]

    def detail(j):
        try:
            return request_json(f"{base}/{j.get('id')}", cancel=cancel, retries=1)
        except HttpError:
            return j

    with ThreadPoolExecutor(max_workers=6) as pool:
        return [_greenhouse_job(board, d) for d in pool.map(detail, wanted)]


_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _best_first(pairs: list[tuple], query: SearchQuery) -> list[tuple]:
    """(raw, preview Job) pairs, keyword-in-title first, then newest; capped for detail downloads."""
    pairs = sorted(pairs, key=lambda x: (query.title_match(x[1]), x[1].posted or _EPOCH), reverse=True)
    return pairs[:MAX_DETAIL_FETCHES]


def _older(a, b):
    """The earlier of two dates. Workday's 'Posted 30+ Days Ago' label and the posting's start date
    can disagree when an old opening is reposted; the older one is the honest posting date."""
    if a and b:
        # Compare calendar days so a date-only start date isn't "older" than today's label by hours.
        return a if a.date() <= b.date() else b
    return a or b


def _skip(query: SearchQuery, title: str, location: str, remote: bool, posted) -> bool:
    """Cheap check before converting a description: drops postings that can't match."""
    return not query.worth_fetching(Job(source="", title=title, location=location, remote=remote, posted=posted))


def _lever(board: Board, query: SearchQuery, cancel) -> list[Job]:
    slug = urllib.parse.quote(board.slug)
    try:
        data = request_json(f"https://api.lever.co/v0/postings/{slug}?mode=json", cancel=cancel, timeout=30)
    except HttpError as exc:
        if exc.status != 404:
            raise
        data = request_json(f"https://api.eu.lever.co/v0/postings/{slug}?mode=json", cancel=cancel, timeout=30)
    jobs = []
    for j in data if isinstance(data, list) else []:
        cats = j.get("categories") or {}
        loc = cats.get("location") or ", ".join(cats.get("allLocations") or [])
        if _skip(query, j.get("text", ""), loc, (j.get("workplaceType") == "remote") or "remote" in loc.lower(),
                 parse_date(j.get("createdAt"))):
            continue
        parts = [j.get("descriptionPlain") or html_to_text(j.get("description", ""))]
        for lst in j.get("lists") or []:
            parts.append(f"\n{lst.get('text', '')}\n{html_to_text(lst.get('content', ''))}")
        parts.append(j.get("additionalPlain") or html_to_text(j.get("additional", "")))
        sal = j.get("salaryRange") or {}
        salary = ""
        if sal.get("min") or sal.get("max"):
            salary = f"{sal.get('currency', '')} {sal.get('min', '')}–{sal.get('max', '')} {sal.get('interval', '')}".strip()
        jobs.append(Job(
            source="Lever", title=j.get("text", ""), company=board.company, location=loc,
            remote=(j.get("workplaceType") == "remote") or "remote" in loc.lower(),
            employment=cats.get("commitment", ""), posted=parse_date(j.get("createdAt")),
            url=j.get("hostedUrl", ""), apply_url=j.get("applyUrl", ""),
            description="\n".join(p for p in parts if p).strip(), salary=salary,
            external_id=f"{board.slug}:{j.get('id')}",
        ))
    return jobs


def _ashby(board: Board, query: SearchQuery, cancel) -> list[Job]:
    data = request_json(
        f"https://api.ashbyhq.com/posting-api/job-board/{urllib.parse.quote(board.slug)}?includeCompensation=true",
        cancel=cancel, timeout=30,
    )
    jobs = []
    for j in data.get("jobs", []):
        if j.get("isListed") is False:
            continue
        comp = (j.get("compensation") or {}).get("compensationTierSummary") or ""
        loc = j.get("location", "")
        extra = [s.get("location", "") for s in (j.get("secondaryLocations") or []) if isinstance(s, dict)]
        if extra:
            loc = ", ".join([loc] + extra)
        if _skip(query, j.get("title", ""), loc, bool(j.get("isRemote")) or j.get("workplaceType") == "Remote",
                 parse_date(j.get("publishedAt"))):
            continue
        jobs.append(Job(
            source="Ashby", title=j.get("title", ""), company=board.company, location=loc,
            remote=bool(j.get("isRemote")) or j.get("workplaceType") == "Remote",
            employment=j.get("employmentType", ""), posted=parse_date(j.get("publishedAt")),
            url=j.get("jobUrl", ""), apply_url=j.get("applyUrl", ""),
            description=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml", "")),
            salary=comp, external_id=f"{board.slug}:{j.get('id')}",
        ))
    return jobs


def _workable(board: Board, query: SearchQuery, cancel) -> list[Job]:
    data = request_json(
        f"https://apply.workable.com/api/v1/widget/accounts/{urllib.parse.quote(board.slug)}?details=true",
        cancel=cancel, timeout=30,
    )
    company = board.name or data.get("name") or board.slug
    jobs = []
    for j in data.get("jobs", []):
        loc = ", ".join(x for x in (j.get("city"), j.get("state"), j.get("country")) if x)
        if _skip(query, j.get("title", ""), loc, bool(j.get("telecommuting")),
                 parse_date(j.get("published_on") or j.get("created_at"))):
            continue
        jobs.append(Job(
            source="Workable", title=j.get("title", ""), company=company, location=loc,
            remote=bool(j.get("telecommuting")), employment=j.get("employment_type", ""),
            posted=parse_date(j.get("published_on") or j.get("created_at")),
            url=j.get("url") or j.get("shortlink", ""), apply_url=j.get("application_url", ""),
            description=html_to_text(j.get("description", "")), external_id=f"{board.slug}:{j.get('shortcode')}",
        ))
    return jobs


def _recruitee(board: Board, query: SearchQuery, cancel) -> list[Job]:
    data = request_json(f"https://{urllib.parse.quote(board.slug)}.recruitee.com/api/offers/", cancel=cancel, timeout=30)
    jobs = []
    for j in data.get("offers", []):
        if _skip(query, j.get("title", ""), j.get("location", ""), bool(j.get("remote")), parse_date(j.get("published_at"))):
            continue
        desc = html_to_text(j.get("description", ""))
        req = html_to_text(j.get("requirements", ""))
        jobs.append(Job(
            source="Recruitee", title=j.get("title", ""), company=j.get("company_name") or board.slug,
            location=j.get("location", ""), remote=bool(j.get("remote")),
            employment=(j.get("employment_type_code") or "").replace("_", " "),
            posted=parse_date(j.get("published_at")), url=j.get("careers_url", ""),
            apply_url=j.get("careers_apply_url", ""), description=f"{desc}\n\n{req}".strip(),
            external_id=f"{board.slug}:{j.get('id') or j.get('slug')}",
        ))
    return jobs


def _search_terms(query: SearchQuery) -> list[str]:
    return (query.keywords or [""])[:MAX_KEYWORD_QUERIES]


def _smartrecruiters(board: Board, query: SearchQuery, cancel) -> list[Job]:
    slug = urllib.parse.quote(board.slug)
    postings: dict[str, dict] = {}
    for term in _search_terms(query):
        for offset in (0, 100):
            data = request_json(
                build_url(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings",
                          {"limit": 100, "offset": offset, "q": term}),
                cancel=cancel,
            )
            for p in data.get("content", []):
                postings.setdefault(str(p.get("id")), p)
            if data.get("totalFound", 0) <= offset + 100:
                break
    # The API already ran our keywords as a full-text search; check the rest before fetching details.
    def preview(p) -> Job:
        loc = p.get("location") or {}
        return Job(source="", title=p.get("name", ""), company=board.name or (p.get("company") or {}).get("name", ""),
                   location=loc.get("fullLocation") or loc.get("city") or "",
                   remote=bool(loc.get("remote")), posted=parse_date(p.get("releasedDate")))

    wanted = [p for p in postings.values() if query.worth_fetching(preview(p), server_searched=bool(query.keywords))]
    wanted.sort(key=lambda p: p.get("releasedDate") or "", reverse=True)
    wanted = wanted[:MAX_DETAIL_FETCHES]

    def detail(p):
        try:
            return request_json(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{p.get('id')}", cancel=cancel)
        except HttpError:
            return {}

    with ThreadPoolExecutor(max_workers=6) as pool:
        details = list(pool.map(detail, wanted))
    jobs = []
    for p, d in zip(wanted, details, strict=True):
        loc = p.get("location") or {}
        sections = ((d or {}).get("jobAd") or {}).get("sections") or {}
        desc = "\n\n".join(
            f"{(sections.get(k) or {}).get('title', '')}\n{html_to_text((sections.get(k) or {}).get('text', ''))}".strip()
            for k in ("jobDescription", "qualifications", "additionalInformation", "companyDescription")
            if (sections.get(k) or {}).get("text")
        )
        pid = p.get("id")
        jobs.append(Job(
            source="SmartRecruiters", title=p.get("name", ""),
            company=board.name or (p.get("company") or {}).get("name") or board.slug,
            location=(loc.get("fullLocation") or ", ".join(x for x in (loc.get("city"), loc.get("country")) if x)).replace(", ,", ","),
            remote=bool(loc.get("remote")), employment=(p.get("typeOfEmployment") or {}).get("label", ""),
            posted=parse_date(p.get("releasedDate")),
            url=(d or {}).get("postingUrl") or f"https://jobs.smartrecruiters.com/{board.slug}/{pid}",
            apply_url=(d or {}).get("applyUrl", ""), description=desc, external_id=f"{board.slug}:{pid}",
        ))
    return jobs


def _place(query: SearchQuery, places: list[str], country: str = "") -> str:
    """
    One readable location for a posting open in several places: the first one the user searched
    for, plus how many others. The country is added when the place alone doesn't show it is in
    the US ("Sysco Corporate", "Home Office"), otherwise the location filter would drop it.
    """
    places = list(dict.fromkeys(p.strip() for p in places if p and p.strip()))
    if not places:
        return country
    probe = [Job(source="", title="", location=p, remote="remote" in p.lower()) for p in places]
    best = next((j.location for j in probe if query.locations and location_matches(j, query.locations)), places[0])
    if re.search(r"united states|^us$|^usa$", country, re.I) and not in_us(best):
        best = f"{best}, United States"
    return best + (f" (+{len(places) - 1} other{'s' if len(places) > 2 else ''})" if len(places) > 1 else "")


def _us_facet(facets: list) -> dict[str, list[str]]:
    """Workday's own 'United States' filter, found in the filters the site offers (names differ per site)."""
    for f in facets or []:
        values = f.get("values") or []
        for v in values:
            if v.get("id") and re.fullmatch(r"united states( of america)?|usa?", (v.get("descriptor") or "").strip(), re.I):
                return {f["facetParameter"]: [v["id"]]}
        nested = _us_facet([v for v in values if v.get("values")])
        if nested:
            return nested
    return {}


# host/site -> that site's "United States" filter ({} = it has none). The engine points this at the
# saved store, so each site is asked for its filters once instead of on every search.
workday_us_facets: dict[str, dict] = {}
WORKDAY_MAX_ROWS = 120  # per keyword; results come by relevance, so a fresh opening can sit deep


def _workday(board: Board, query: SearchQuery, cancel) -> list[Job]:
    api = f"https://{board.host}/wday/cxs/{board.slug}/{board.site}"
    found: dict[str, dict] = {}
    us_applied = False

    def page_of(term: str, offset: int, facets: dict) -> dict:
        return request_json(
            f"{api}/jobs", method="POST",
            body={"appliedFacets": facets, "limit": 20, "offset": offset, "searchText": term}, cancel=cancel,
        ) or {}

    us_only = wants_us_only(query.locations)
    site_key = f"{board.host}/{board.site}"
    for term in _search_terms(query):
        # Let the site drop other countries: a bank's first 100 hits can all be in India.
        facets: dict[str, list[str]] = dict(workday_us_facets.get(site_key) or {}) if us_only else {}
        try:
            data = page_of(term, 0, facets)
        except HttpError as exc:
            if not facets or exc.status not in (400, 422):
                raise
            workday_us_facets.pop(site_key, None)  # the site changed its filters: look them up again
            facets = {}
            data = page_of(term, 0, facets)
        if us_only and not facets and site_key not in workday_us_facets and data.get("facets"):
            facets = _us_facet(data["facets"])
            if facets or (data.get("total") or 0) > 20:  # a few hits may just not include a US one
                workday_us_facets[site_key] = facets
            if facets and len(data.get("jobPostings") or []) < (data.get("total") or 0):
                data = page_of(term, 0, facets)
            else:
                facets = {}  # everything is on this page already
        us_applied = us_applied or bool(facets)
        total = data.get("total") or 0  # only the first page reports it
        offset = 0
        while True:
            page = data.get("jobPostings") or []
            for p in page:
                if p.get("externalPath"):
                    found.setdefault(p["externalPath"], {**p, "_us": bool(facets)})
            offset += 20
            if len(page) < 20 or offset >= min(total, WORKDAY_MAX_ROWS):
                break
            try:
                data = page_of(term, offset, facets)
            except HttpError:
                break  # keep the pages we already have
    # Workday's search covers the whole posting, so "java" finds "Software Engineer" roles that need
    # Java. Check location and date from the listing before downloading each description.

    def preview(p) -> Job:
        loc = p.get("locationsText") or ""
        if p["_us"] and not in_us(loc) and not re.match(r"\d+\s+locations?", loc, re.I):
            loc = f"{loc}, United States".lstrip(", ")
        return Job(source="", title=p.get("title", ""), company=board.company, location=loc,
                   remote="remote" in loc.lower(), posted=parse_relative_posted(p.get("postedOn") or ""))

    previews = [(p, preview(p)) for p in found.values()]
    wanted = [(p, pv) for p, pv in previews if query.worth_fetching(pv, server_searched=bool(query.keywords))]
    wanted = [p for p, _pv in _best_first(wanted, query)]

    def detail(p):
        try:
            return request_json(f"{api}{p['externalPath']}", cancel=cancel).get("jobPostingInfo") or {}
        except HttpError:
            return {}

    with ThreadPoolExecutor(max_workers=6) as pool:
        details = list(pool.map(detail, wanted))
    jobs = []
    for p, d in zip(wanted, details, strict=True):
        country = (d.get("country") or {}).get("descriptor", "") if isinstance(d.get("country"), dict) else ""
        if us_applied and p["_us"] and not d.get("additionalLocations"):
            country = "United States"
        loc = _place(query, [d.get("location") or p.get("locationsText") or "", *(d.get("additionalLocations") or [])], country)
        url = d.get("externalUrl") or f"https://{board.host}/{board.site}{p['externalPath']}"
        jobs.append(Job(
            source="Workday", title=d.get("title") or p.get("title", ""), company=board.company,
            location=loc, remote="remote" in f"{loc} {d.get('remoteType') or ''}".lower().replace("not remote", ""),
            employment=d.get("timeType", ""),
            posted=_older(parse_date(d.get("startDate")), parse_relative_posted(p.get("postedOn") or "")),
            url=url, apply_url=url, description=html_to_text(d.get("jobDescription", "")),
            external_id=f"{board.slug}:{d.get('jobReqId') or p['externalPath']}",
        ))
    return jobs


def _listing_cutoff(query: SearchQuery) -> datetime | None:
    """Newest-first feeds can stop here; one spare day because listings only give a date."""
    if not query.max_age_days:
        return None
    return datetime.now(timezone.utc) - timedelta(days=query.max_age_days + 1)


ORACLE_PAGE = 100
ORACLE_MAX_PAGES = 5


def _oracle(board: Board, query: SearchQuery, cancel) -> list[Job]:
    """Oracle Cloud careers sites (JPMorgan Chase, Goldman Sachs, American Express, BNY...)."""
    base = f"https://{board.host}/hcmRestApi/resources/latest"
    cutoff = _listing_cutoff(query)
    found: dict[str, dict] = {}
    for term in _search_terms(query):
        # Commas and semicolons separate the finder's own arguments, so they can't be in the keyword.
        kw = urllib.parse.quote(re.sub(r"[,;=\"]+", " ", term).strip())
        for page in range(ORACLE_MAX_PAGES):
            data = request_json(
                f"{base}/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations"
                f"&finder=findReqs;siteNumber={board.site},limit={ORACLE_PAGE},offset={page * ORACLE_PAGE}"
                + (f",keyword={kw}" if kw else "") + ",sortBy=POSTING_DATES_DESC",
                cancel=cancel, timeout=40,
            )
            rows = ((data.get("items") or [{}])[0]).get("requisitionList") or []
            for r in rows:
                found.setdefault(str(r.get("Id")), r)
            last = parse_date(rows[-1].get("PostedDate")) if rows else None
            if len(rows) < ORACLE_PAGE or (cutoff and last and last < cutoff):
                break

    def places(r) -> list[str]:
        return [r.get("PrimaryLocation") or "", *(x.get("Name") or "" for x in r.get("secondaryLocations") or [])]

    def preview(r) -> Job:
        loc = _place(query, places(r), r.get("PrimaryLocationCountry") or "")
        return Job(source="", title=r.get("Title", ""), company=board.company, location=loc,
                   remote="remote" in f"{loc} {r.get('WorkplaceType') or ''}".lower(), posted=parse_date(r.get("PostedDate")))

    previews = [(r, preview(r)) for r in found.values()]
    wanted = [r for r, _pv in _best_first(
        [(r, pv) for r, pv in previews if query.worth_fetching(pv, server_searched=bool(query.keywords))], query)]

    def detail(r):
        try:
            data = request_json(
                f"{base}/recruitingCEJobRequisitionDetails?expand=all&onlyData=true"
                f"&finder=ById;Id=%22{r.get('Id')}%22,siteNumber={board.site}", cancel=cancel)
            return (data.get("items") or [{}])[0]
        except HttpError:
            return {}

    with ThreadPoolExecutor(max_workers=6) as pool:
        details = list(pool.map(detail, wanted))
    jobs = []
    for r, d in zip(wanted, details, strict=True):
        pv = preview(r)
        url = f"https://{board.host}/hcmUI/CandidateExperience/en/sites/{board.site}/job/{r.get('Id')}"
        desc = "\n\n".join(html_to_text(d.get(k) or "") for k in (
            "ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr",
            "OrganizationDescriptionStr", "CorporateDescriptionStr") if d.get(k))
        jobs.append(Job(
            source="Oracle Cloud", title=pv.title, company=board.company, location=pv.location, remote=pv.remote,
            employment=d.get("JobSchedule") or r.get("JobSchedule") or "", posted=pv.posted, url=url, apply_url=url,
            description=desc or r.get("ShortDescriptionStr") or "", external_id=f"{board.slug}:{r.get('Id')}",
        ))
    return jobs


def _amazon(board: Board, query: SearchQuery, cancel) -> list[Job]:
    """amazon.jobs: the listing already includes the full description."""
    cutoff = _listing_cutoff(query)
    jobs: dict[str, Job] = {}
    for term in _search_terms(query):
        for offset in range(0, 500, 100):
            data = request_json(build_url("https://www.amazon.jobs/en/search.json", {
                "base_query": term, "country": "USA" if wants_us_only(query.locations) else None,
                "result_limit": 100, "offset": offset, "sort": "recent"}), cancel=cancel, timeout=40)
            rows = data.get("jobs") or []
            posted = None
            for j in rows:
                try:
                    posted = datetime.strptime(j.get("posted_date") or "", "%B %d, %Y").replace(tzinfo=timezone.utc)
                except ValueError:
                    posted = None
                loc = j.get("normalized_location") or j.get("location") or ""
                if _skip(query, j.get("title", ""), loc, "virtual" in loc.lower(), posted):
                    continue
                url = f"https://www.amazon.jobs{j.get('job_path', '')}"
                quals = "\n\n".join(f"{name}:\n{html_to_text(j[k])}" for name, k in (
                    ("Basic qualifications", "basic_qualifications"), ("Preferred qualifications", "preferred_qualifications"))
                    if j.get(k))
                jobs.setdefault(str(j.get("id_icims") or j.get("id")), Job(
                    source="Amazon Jobs", title=j.get("title", ""), company=board.company, location=loc,
                    remote="virtual" in loc.lower(), employment=j.get("job_schedule_type") or "", posted=posted,
                    url=url, apply_url=url, description=f"{html_to_text(j.get('description') or '')}\n\n{quals}".strip(),
                    external_id=f"amazon:{j.get('id_icims') or j.get('id')}",
                ))
            if len(rows) < 100 or (cutoff and posted and posted < cutoff):
                break
    return list(jobs.values())


FETCHERS = {
    "greenhouse": _greenhouse,
    "lever": _lever,
    "ashby": _ashby,
    "smartrecruiters": _smartrecruiters,
    "workable": _workable,
    "recruitee": _recruitee,
    "workday": _workday,
    "oracle": _oracle,
    "amazon": _amazon,
}


def fetch_board(board: Board, query: SearchQuery, cancel: threading.Event | None = None) -> list[Job]:
    return FETCHERS[board.ats](board, query, cancel)


# ---------------- Auto-detection ----------------


def _board_has_jobs(ats: str, slug: str, cancel) -> bool:
    q = urllib.parse.quote(slug)
    try:
        if ats == "greenhouse":
            return "jobs" in request_json(f"https://boards-api.greenhouse.io/v1/boards/{q}/jobs", retries=0, timeout=10, cancel=cancel)
        if ats == "lever":
            return isinstance(request_json(f"https://api.lever.co/v0/postings/{q}?mode=json&limit=1", retries=0, timeout=10, cancel=cancel), list)
        if ats == "ashby":
            return "jobs" in request_json(f"https://api.ashbyhq.com/posting-api/job-board/{q}", retries=0, timeout=10, cancel=cancel)
        if ats == "workable":
            return "jobs" in request_json(f"https://apply.workable.com/api/v1/widget/accounts/{q}", retries=0, timeout=10, cancel=cancel)
        if ats == "smartrecruiters":
            d = request_json(f"https://api.smartrecruiters.com/v1/companies/{q}/postings?limit=1", retries=0, timeout=10, cancel=cancel)
            return (d.get("totalFound") or 0) > 0  # unknown companies return an empty list, not 404
        if ats == "recruitee":
            return "offers" in request_json(f"https://{q}.recruitee.com/api/offers/", retries=0, timeout=10, cancel=cancel)
    except HttpError:
        return False
    return False


def detect_board(name: str, cancel: threading.Event | None = None) -> Board | None:
    """Guess which public ATS a company uses by probing each one with likely slugs."""
    probes = [(ats, slug) for ats in PROBE_ORDER for slug in slug_candidates(name)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda a: _board_has_jobs(a[0], a[1], cancel), probes))
    for (ats, slug), ok in zip(probes, results, strict=True):
        if ok:
            return Board(ats, slug)
    return None
