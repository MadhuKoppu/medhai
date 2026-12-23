"""
Job-search APIs that cover many employers and need a free API key:

- Adzuna:  https://developer.adzuna.com/  (app id + app key; descriptions are short snippets)
- JSearch: https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch  (aggregates Google for Jobs,
           which includes LinkedIn, Indeed, Glassdoor, ZipRecruiter and company sites)
- USAJobs: https://developer.usajobs.gov/  (US federal jobs; key + the email you registered with)
- Jooble:  https://jooble.org/api/about  (free key; aggregates thousands of US job sites and staffing agencies)
- SerpApi: https://serpapi.com/google-jobs-api  (Google Jobs results; free plan has a monthly search quota)
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone

from medhai_app.discovery.companies import MAX_KEYWORD_QUERIES
from medhai_app.discovery.filters import (
    JOB_TYPE_CONTRACT,
    JOB_TYPE_FULLTIME,
    SearchQuery,
)
from medhai_app.discovery.http import HttpError, build_url, request_json
from medhai_app.discovery.links import LINK_AGGREGATOR, LINK_BOARD, LINK_DIRECT, best_link, classify_name
from medhai_app.discovery.models import Job
from medhai_app.discovery.skills import skill_part
from medhai_app.discovery.textclean import (
    html_to_text,
    parse_date,
    parse_relative_posted,
    strip_tags,
)

ADZUNA_COUNTRIES = ("us", "gb", "ca", "au", "in", "de", "fr", "nl", "sg", "nz", "za", "br", "pl", "it", "es", "at", "be", "ch", "mx")


def _terms(query: SearchQuery) -> list[str]:
    return (query.keywords or [""])[:MAX_KEYWORD_QUERIES]


def _google_terms(query: SearchQuery) -> list[str]:
    """
    Google Jobs reads the search as a phrase: "java" alone returns whatever is tagged Java, while
    "java developer" and "java software engineer" return the real roles. A bare skill is searched
    as those two; job titles are searched as typed. At most 3 searches, to protect the monthly quota.
    """
    out: list[str] = []
    for term in _terms(query):
        if term and skill_part(term) == term.strip().lower():
            out += [f"{term} developer", f"{term} software engineer"]
        else:
            out.append(term)
    return list(dict.fromkeys(out))[:3]


_PLACE_NAMES = {"us": "United States", "usa": "United States", "u.s.": "United States", "america": "United States",
                "uk": "United Kingdom", "u.k.": "United Kingdom"}


def _first_location(query: SearchQuery) -> str:
    """First real place in the Locations box, spelled out (search APIs want 'United States', not 'US')."""
    for loc in query.locations:
        place = " ".join(w for w in loc.split() if w.lower() != "remote").strip()
        if place and place.lower() not in ("anywhere", "worldwide"):
            return _PLACE_NAMES.get(place.lower(), place)
    return ""


def adzuna(query: SearchQuery, app_id: str, app_key: str, country: str = "us",
           cancel: threading.Event | None = None) -> list[Job]:
    country = (country or "us").lower()
    jobs: dict[str, Job] = {}
    for term in _terms(query):
        for page in (1, 2):
            params = {
                "app_id": app_id, "app_key": app_key, "results_per_page": 50, "what": term,
                "where": _first_location(query), "max_days_old": query.max_age_days or None,
                "content-type": "application/json",
            }
            if query.job_type == JOB_TYPE_CONTRACT:
                params["contract"] = 1
            elif query.job_type == JOB_TYPE_FULLTIME:
                params["permanent"] = 1
            data = request_json(build_url(f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}", params), cancel=cancel)
            batch = data.get("results") or []
            for j in batch:
                salary = ""
                if j.get("salary_min"):
                    salary = f"{int(j['salary_min']):,}–{int(j.get('salary_max') or j['salary_min']):,}"
                    if str(j.get("salary_is_predicted")) == "1":
                        salary += " (estimated)"
                loc = (j.get("location") or {}).get("display_name", "")
                jobs.setdefault(str(j.get("id")), Job(
                    source="Adzuna", title=strip_tags(j.get("title", "")),
                    company=(j.get("company") or {}).get("display_name", ""), location=loc,
                    remote="remote" in (loc + j.get("title", "")).lower(),
                    employment=" ".join(x for x in (j.get("contract_type"), j.get("contract_time")) if x),
                    posted=parse_date(j.get("created")), url=j.get("redirect_url", ""),
                    apply_url=j.get("redirect_url", ""),
                    description=strip_tags(j.get("description", "")) + "\n\n(Adzuna shows a short snippet; open the posting for the full description.)",
                    salary=salary, external_id=str(j.get("id")), link_kind=LINK_AGGREGATOR,
                ))
            if len(batch) < 50:
                break
    return list(jobs.values())


_JSEARCH_DATE = ((1, "today"), (3, "3days"), (7, "week"), (31, "month"))


def jsearch(query: SearchQuery, api_key: str, country: str = "us",
            cancel: threading.Event | None = None) -> list[Job]:
    date_posted = "all"
    if query.max_age_days:
        date_posted = next((label for days, label in _JSEARCH_DATE if query.max_age_days <= days), "all")
    headers = {"x-rapidapi-key": api_key, "x-rapidapi-host": "jsearch.p.rapidapi.com"}
    loc = _first_location(query)
    jobs: dict[str, Job] = {}
    for term in _google_terms(query):  # free tier quota is small
        params = {
            "query": f"{term} in {loc}" if loc else term, "page": 1, "num_pages": 2,
            "date_posted": date_posted, "country": (country or "us").lower(),
            "remote_jobs_only": "true" if query.remote_only else None,
            "employment_types": {JOB_TYPE_CONTRACT: "CONTRACTOR", JOB_TYPE_FULLTIME: "FULLTIME"}.get(query.job_type),
        }
        data = request_json(build_url("https://jsearch.p.rapidapi.com/search", params), headers=headers, cancel=cancel, timeout=40)
        for j in data.get("data") or []:
            loc_txt = j.get("job_location") or ", ".join(
                x for x in (j.get("job_city"), j.get("job_state"), j.get("job_country")) if x)
            publisher = j.get("job_publisher") or ""
            salary = ""
            if j.get("job_min_salary"):
                salary = f"{j.get('job_min_salary')}–{j.get('job_max_salary') or ''} {j.get('job_salary_period') or ''}".strip()
            options = [(publisher, j.get("job_apply_link", ""))] + [
                (o.get("publisher", ""), o.get("apply_link", "")) for o in j.get("apply_options") or []]
            direct = [(lab, u) for lab, u in options[1:] if u and any(
                o.get("is_direct") and o.get("apply_link") == u for o in j.get("apply_options") or [])]
            apply, kind, others = best_link(direct + options, j.get("employer_name", ""))
            if j.get("job_apply_is_direct") and apply == j.get("job_apply_link"):
                kind = LINK_DIRECT
            jobs.setdefault(str(j.get("job_id")), Job(
                source=f"JSearch · {publisher}" if publisher else "JSearch", title=j.get("job_title", ""),
                company=j.get("employer_name", ""), location=loc_txt or ("Remote" if j.get("job_is_remote") else ""),
                remote=bool(j.get("job_is_remote")), employment=j.get("job_employment_type", ""),
                posted=parse_date(j.get("job_posted_at_datetime_utc") or j.get("job_posted_at_timestamp")),
                url=apply or j.get("job_google_link", ""), apply_url=apply,
                description=j.get("job_description", ""), salary=salary, external_id=str(j.get("job_id")),
                link_kind=kind, other_links=[list(o) for o in others[:5]],
            ))
    return list(jobs.values())


def usajobs(query: SearchQuery, api_key: str, email: str, cancel: threading.Event | None = None) -> list[Job]:
    headers = {"Host": "data.usajobs.gov", "User-Agent": email, "Authorization-Key": api_key}
    jobs: dict[str, Job] = {}
    for term in _terms(query):
        params = {
            "Keyword": term, "LocationName": _first_location(query), "ResultsPerPage": 100,
            "DatePosted": min(query.max_age_days, 60) if query.max_age_days else None,
            "RemoteIndicator": "True" if query.remote_only else None,
        }
        data = request_json(build_url("https://data.usajobs.gov/api/search", params), headers=headers, cancel=cancel)
        items = ((data.get("SearchResult") or {}).get("SearchResultItems")) or []
        for item in items:
            d = item.get("MatchedObjectDescriptor") or {}
            details = ((d.get("UserArea") or {}).get("Details")) or {}
            duties = details.get("MajorDuties") or []
            if isinstance(duties, str):
                duties = [duties]
            desc = "\n\n".join(x for x in (
                details.get("JobSummary", ""),
                "Duties:\n" + "\n".join(f"- {html_to_text(x)}" for x in duties) if duties else "",
                "Qualifications:\n" + d.get("QualificationSummary", "") if d.get("QualificationSummary") else "",
                "Education:\n" + details.get("Education", "") if details.get("Education") else "",
            ) if x)
            pay = (d.get("PositionRemuneration") or [{}])[0]
            salary = f"${pay.get('MinimumRange', '?')}–${pay.get('MaximumRange', '?')} {pay.get('Description', '')}".strip() if pay else ""
            schedule = ", ".join(s.get("Name", "") for s in d.get("PositionSchedule") or [])
            loc = d.get("PositionLocationDisplay", "")
            jobs.setdefault(str(d.get("PositionID") or item.get("MatchedObjectId")), Job(
                source="USAJobs", title=d.get("PositionTitle", ""), company=d.get("OrganizationName", ""),
                location=loc, remote="remote" in loc.lower() or str(details.get("RemoteIndicator")).lower() == "true",
                employment=schedule, posted=parse_date(d.get("PublicationStartDate")),
                url=d.get("PositionURI", ""), apply_url=(d.get("ApplyURI") or [""])[0], description=desc,
                salary=salary, external_id=str(d.get("PositionID") or item.get("MatchedObjectId")),
                link_kind=LINK_DIRECT,
            ))
    return list(jobs.values())


JOOBLE_NOTE = "\n\n(Jooble shows a snippet; open the posting for the full description.)"
_COUNTRY_NAMES = {"us": "United States", "gb": "United Kingdom", "ca": "Canada", "au": "Australia", "in": "India",
                  "de": "Germany", "fr": "France", "nl": "Netherlands", "sg": "Singapore", "nz": "New Zealand",
                  "za": "South Africa", "br": "Brazil", "pl": "Poland", "it": "Italy", "es": "Spain",
                  "at": "Austria", "be": "Belgium", "ch": "Switzerland", "mx": "Mexico"}


def _place(query: SearchQuery, country: str) -> str:
    return _first_location(query) or _COUNTRY_NAMES.get((country or "us").lower(), "")


def jooble(query: SearchQuery, api_key: str, country: str = "us", cancel: threading.Event | None = None) -> list[Job]:
    jobs: dict[str, Job] = {}
    loc = _place(query, country)
    for term in _terms(query):
        for page in (1, 2, 3):
            body = {"keywords": term, "location": loc, "page": str(page), "ResultOnPage": "50"}
            if query.max_age_days:
                body["datecreatedfrom"] = (datetime.now(timezone.utc) - timedelta(days=query.max_age_days)).strftime("%Y-%m-%d")
            data = request_json(f"https://jooble.org/api/{api_key}", method="POST", body=body, cancel=cancel, timeout=40)
            batch = data.get("jobs") or []
            for j in batch:
                loc_txt = j.get("location", "")
                jobs.setdefault(str(j.get("id") or j.get("link")), Job(
                    source=f"Jooble · {j['source']}" if j.get("source") else "Jooble",
                    title=strip_tags(j.get("title", "")), company=j.get("company", ""), location=loc_txt,
                    remote="remote" in (loc_txt + j.get("title", "")).lower(), employment=j.get("type", ""),
                    posted=parse_date(j.get("updated")), url=j.get("link", ""), apply_url=j.get("link", ""),
                    description=html_to_text(j.get("snippet", "")) + JOOBLE_NOTE,
                    salary=j.get("salary", ""), external_id=str(j.get("id") or j.get("link")),
                    # Every Jooble link goes through jooble.org to the re-lister it came from.
                    link_kind=LINK_BOARD if classify_name(j.get("source", "")) in (LINK_BOARD, LINK_DIRECT)
                    else LINK_AGGREGATOR,
                ))
            if len(batch) < 50:
                break
    return list(jobs.values())


# Each page is 10 jobs and one search from the monthly quota (free plan: 250 a month).
SERPAPI_PAGES = 2


def serpapi_google_jobs(query: SearchQuery, api_key: str, country: str = "us",
                        cancel: threading.Event | None = None) -> list[Job]:
    """Google Jobs via SerpApi: LinkedIn, Indeed, ZipRecruiter, Dice and company sites in one search."""
    jobs: dict[str, Job] = {}
    loc = _first_location(query)
    # Ask Google for the 'Posted within' window up front; without it most of the 30 results are
    # older postings that the age filter then throws away.
    chips = None
    if query.max_age_days:
        label = next((lab for days, lab in _JSEARCH_DATE if query.max_age_days <= days), None)
        chips = f"date_posted:{label}" if label else None
    for term in _google_terms(query):  # each page is one search from the monthly quota
        q = term + (" remote" if query.remote_only and "remote" not in term.lower() else "")
        if query.job_type == JOB_TYPE_CONTRACT:
            q += " contract"
        token = None
        for _page in range(SERPAPI_PAGES):
            params = {"engine": "google_jobs", "q": q, "location": loc or _COUNTRY_NAMES.get((country or "us").lower()),
                      "gl": (country or "us").lower(), "hl": "en", "api_key": api_key, "next_page_token": token,
                      "chips": chips}
            data = request_json(build_url("https://serpapi.com/search.json", params), cancel=cancel, timeout=60)
            if data.get("error") and not data.get("jobs_results"):
                if "hasn't returned any results" in str(data["error"]):
                    break
                raise HttpError(0, f"SerpApi: {data['error']}")
            for j in data.get("jobs_results") or []:
                ext = j.get("detected_extensions") or {}
                # Google lists several places to apply; the first is often a sign-up site. Take the
                # employer's own site, then a real board, never an aggregator if anything else exists.
                options = [(o.get("title", ""), o.get("link", "")) for o in j.get("apply_options") or []]
                apply, kind, others = best_link(options, j.get("company_name", ""))
                if not options:
                    kind = classify_name(j.get("via") or "")
                highlights = "\n\n".join(
                    f"{h.get('title', '')}:\n" + "\n".join(f"- {x}" for x in h.get("items") or [])
                    for h in j.get("job_highlights") or [] if h.get("items"))
                via = (j.get("via") or "").replace("via ", "")
                jobs.setdefault(str(j.get("job_id")), Job(
                    source=f"Google Jobs · {via}" if via else "Google Jobs", title=j.get("title", ""),
                    company=j.get("company_name", ""), location=j.get("location", ""),
                    remote=bool(ext.get("work_from_home")) or "remote" in (j.get("location") or "").lower(),
                    employment=ext.get("schedule_type", ""), posted=parse_relative_posted(ext.get("posted_at", "")),
                    url=apply or j.get("share_link", ""), apply_url=apply,
                    description=(j.get("description") or "") + (f"\n\n{highlights}" if highlights else ""),
                    salary=ext.get("salary", ""), external_id=str(j.get("job_id"))[:200],
                    link_kind=kind, other_links=[list(o) for o in others[:5]],
                ))
            token = (data.get("serpapi_pagination") or {}).get("next_page_token")
            if not token:
                break
    return list(jobs.values())
