"""
Public job boards with open JSON APIs (no key needed).

Their terms ask for attribution and a link back, which MedhAI keeps: every job shows
its source and opens the original posting on that board.
"""

from __future__ import annotations

import html
import re
import threading
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

from medhai_app.discovery.companies import MAX_KEYWORD_QUERIES
from medhai_app.discovery.filters import SearchQuery
from medhai_app.discovery.http import HttpError, build_url, request_json
from medhai_app.discovery.models import Job
from medhai_app.discovery.textclean import fix_mojibake, html_to_text, parse_date


def _terms(query: SearchQuery) -> list[str]:
    return (query.keywords or [""])[:MAX_KEYWORD_QUERIES]


def remotive(query: SearchQuery, cancel: threading.Event | None = None) -> list[Job]:
    jobs: dict[str, Job] = {}
    for term in _terms(query):
        data = request_json(build_url("https://remotive.com/api/remote-jobs", {"search": term, "limit": 200}), cancel=cancel)
        for j in data.get("jobs", []):
            jobs.setdefault(str(j.get("id")), Job(
                source="Remotive", title=j.get("title", ""), company=j.get("company_name", ""),
                location=f"Remote ({j.get('candidate_required_location') or 'Anywhere'})", remote=True,
                employment=(j.get("job_type") or "").replace("_", " "), posted=parse_date(j.get("publication_date")),
                url=j.get("url", ""), apply_url=j.get("url", ""), description=html_to_text(j.get("description", "")),
                salary=j.get("salary", ""), external_id=str(j.get("id")),
            ))
    return list(jobs.values())


def remoteok(query: SearchQuery, cancel: threading.Event | None = None) -> list[Job]:
    data = request_json("https://remoteok.com/api", cancel=cancel)
    jobs = []
    for j in data[1:] if isinstance(data, list) else []:  # item 0 is the API's legal notice
        if not isinstance(j, dict) or not j.get("position"):
            continue
        salary = ""
        if j.get("salary_min") or j.get("salary_max"):
            salary = f"${j.get('salary_min') or '?'}–${j.get('salary_max') or '?'}"
        jobs.append(Job(
            source="Remote OK", title=fix_mojibake(j.get("position", "")), company=fix_mojibake(j.get("company", "")),
            location=f"Remote ({j.get('location') or 'Anywhere'})", remote=True,
            posted=parse_date(j.get("epoch") or j.get("date")), url=j.get("url", ""),
            apply_url=j.get("apply_url") or j.get("url", ""), description=fix_mojibake(html_to_text(j.get("description", ""))),
            salary=salary, external_id=str(j.get("id")),
        ))
    return jobs


def himalayas(query: SearchQuery, cancel: threading.Event | None = None) -> list[Job]:
    jobs: dict[str, Job] = {}
    for term in _terms(query):
        for page in (1, 2, 3):
            data = request_json(build_url("https://himalayas.app/jobs/api/search", {"q": term, "page": page}), cancel=cancel)
            batch = data.get("jobs") or []
            for j in batch:
                regions = list(j.get("locationRestrictions") or [])
                for home in ("United States", "Canada", "United Kingdom", "India"):
                    if home in regions:  # keep common countries visible when the list is shortened
                        regions.remove(home)
                        regions.insert(0, home)
                salary = ""
                if j.get("minSalary") or j.get("maxSalary"):
                    salary = f"{j.get('currency') or ''} {j.get('minSalary') or '?'}–{j.get('maxSalary') or '?'} {j.get('salaryPeriod') or ''}".strip()
                key = j.get("guid") or j.get("applicationLink")
                jobs.setdefault(key, Job(
                    source="Himalayas", title=j.get("title", ""), company=j.get("companyName", ""),
                    location=f"Remote ({', '.join(regions[:4]) + ('…' if len(regions) > 4 else '') if regions else 'Anywhere'})",
                    remote=True, employment=j.get("employmentType", ""), posted=parse_date(j.get("pubDate")),
                    url=j.get("applicationLink") or j.get("guid", ""), apply_url=j.get("applicationLink", ""),
                    description=html_to_text(j.get("description") or j.get("excerpt", "")), salary=salary,
                    external_id=key or "",
                ))
            if len(batch) < 20:
                break
    return list(jobs.values())


def arbeitnow(query: SearchQuery, cancel: threading.Event | None = None) -> list[Job]:
    jobs = []
    for page in (1, 2, 3):
        data = request_json(build_url("https://www.arbeitnow.com/api/job-board-api", {"page": page}), cancel=cancel, timeout=40)
        batch = data.get("data") or []
        for j in batch:
            jobs.append(Job(
                source="Arbeitnow", title=j.get("title", ""), company=j.get("company_name", ""),
                location=j.get("location", ""), remote=bool(j.get("remote")),
                employment=", ".join(j.get("job_types") or []), posted=parse_date(j.get("created_at")),
                url=j.get("url", ""), apply_url=j.get("url", ""), description=html_to_text(j.get("description", "")),
                external_id=j.get("slug", ""),
            ))
        if not (data.get("links") or {}).get("next"):
            break
        # Feed is newest-first; stop once a page is older than the age filter.
        if query.max_age_days and jobs and (jobs[-1].age_days() or 0) > query.max_age_days:
            break
    return jobs


def jobicy(query: SearchQuery, cancel: threading.Event | None = None) -> list[Job]:
    """Jobicy remote jobs API (https://jobicy.com/jobs-rss-feed): searched by tag, newest first."""
    jobs: dict[str, Job] = {}
    tags = [t.lower() for t in _terms(query)] or [""]
    for tag in tags:
        data = request_json(build_url("https://jobicy.com/api/v2/remote-jobs", {"count": 100, "tag": tag}), cancel=cancel, timeout=40)
        for j in data.get("jobs") or []:
            salary = ""
            if j.get("salaryMin") or j.get("salaryMax"):
                salary = f"{j.get('salaryCurrency') or ''} {j.get('salaryMin') or '?'}–{j.get('salaryMax') or '?'} {j.get('salaryPeriod') or ''}".strip()
            geo = re.sub(r"\s*,\s*", ", ", j.get("jobGeo") or "Anywhere")
            jobs.setdefault(str(j.get("id")), Job(
                source="Jobicy", title=html.unescape(j.get("jobTitle", "")), company=html.unescape(j.get("companyName", "")),
                location=f"Remote ({geo})", remote=True, employment=", ".join(j.get("jobType") or []),
                posted=parse_date(j.get("pubDate")), url=j.get("url", ""), apply_url=j.get("url", ""),
                description=html_to_text(j.get("jobDescription") or j.get("jobExcerpt", "")), salary=salary,
                external_id=str(j.get("id")),
            ))
    return list(jobs.values())


_WWR_FEEDS = (
    "https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-front-end-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-devops-sysadmin-jobs.rss",
    "https://weworkremotely.com/categories/remote-programming-jobs.rss",
    "https://weworkremotely.com/remote-jobs.rss",
)


def weworkremotely(query: SearchQuery, cancel: threading.Event | None = None) -> list[Job]:
    """We Work Remotely's public RSS feeds (tech categories plus the latest-jobs feed)."""
    def fetch(url):
        try:
            return request_json(url, text=True, cancel=cancel, timeout=40)
        except HttpError:
            return ""

    with ThreadPoolExecutor(max_workers=3) as pool:
        feeds = list(pool.map(fetch, _WWR_FEEDS))
    if not any(feeds):
        raise HttpError(0, "We Work Remotely feeds could not be loaded")
    jobs: dict[str, Job] = {}
    for xml_text in feeds:
        try:
            root = ET.fromstring(xml_text.encode("utf-8"))
        except ET.ParseError:
            continue
        for item in root.iter("item"):
            def tag(name, item=item):
                return (item.findtext(name) or "").strip()
            raw_title = tag("title")
            company, _, title = raw_title.partition(":")
            if not title:
                company, title = "", raw_title
            region = tag("region")
            country = re.sub(r"[^\w\s,.'()&-]", "", tag("country")).strip()
            loc = ", ".join(x for x in (country, region) if x and x.lower() not in ("anywhere in the world",)) or "Anywhere"
            link = tag("link") or tag("guid")
            jobs.setdefault(link, Job(
                source="We Work Remotely", title=title.strip(), company=company.strip(), location=f"Remote ({loc})",
                remote=True, employment=tag("type"), posted=parse_date(tag("pubDate")), url=link, apply_url=link,
                description=html_to_text(tag("description")), external_id=link,
            ))
    return list(jobs.values())


def workingnomads(query: SearchQuery, cancel: threading.Event | None = None) -> list[Job]:
    """Working Nomads' public feed of recent remote jobs."""
    data = request_json("https://www.workingnomads.com/api/exposed_jobs/", cancel=cancel, timeout=40)
    jobs = []
    for j in data if isinstance(data, list) else []:
        loc = j.get("location") or "Anywhere"
        jobs.append(Job(
            source="Working Nomads", title=j.get("title", ""), company=j.get("company_name", ""),
            location=f"Remote ({loc})", remote=True, posted=parse_date(j.get("pub_date")),
            url=j.get("url", ""), apply_url=j.get("url", ""), description=html_to_text(j.get("description", "")),
            external_id=j.get("url", ""),
        ))
    return jobs


_HN_AT = re.compile(r"\s*(?:\[\s*at\s*\]|\(\s*at\s*\)|\{\s*at\s*\}|<\s*at\s*>|\s+at\s+(?=[\w-]+\s*(?:\[|\(|\{|<)\s*dot))\s*", re.I)
_HN_DOT = re.compile(r"\s*(?:\[\s*dot\s*\]|\(\s*dot\s*\)|\{\s*dot\s*\}|<\s*dot\s*>)\s*", re.I)
_HN_LOC = re.compile(r"remote|onsite|on-site|hybrid|in[- ]office|relocat|\b[A-Z][a-z]+,\s*[A-Z]{2}\b|\bUSA?\b|\bUK\b|"
                     r"\bEU\b|europe|canada|london|berlin|new york|nyc|san francisco|sf\b|bay area|seattle|boston|austin", re.I)


_HN_NOT_ROLE = re.compile(
    r"https?://|www\.|\.com\b|\$|€|£|\d+k\b|full[- ]?time|part[- ]?time|contract|visa|citizen|clearance|equity|"
    r"salary|series [a-e]|seed|funded|yc [swf]\d|\b[swf]\d{2}\b|interns?hips?\b", re.I)
_HN_ROLE = re.compile(r"engineer|developer|scientist|architect|designer|manager|lead|analyst|sre|devops|"
                      r"programmer|researcher|founding|head of|director|admin", re.I)


def _hn_job(c: dict, story_id: int) -> Job | None:
    raw = c.get("text") or ""
    if not raw or c.get("author") in (None, "") or "|" not in raw.split("<p>", 1)[0]:
        return None
    header = html_to_text(raw.split("<p>", 1)[0]).strip()
    parts = [p.strip() for p in header.split("|") if p.strip()]
    if len(parts) < 2:
        return None
    company = re.sub(r"\s*\(.*?\)\s*$", "", parts[0])[:80]
    loc_parts = [p for p in parts[1:] if _HN_LOC.search(p)]
    role_parts = [p for p in parts[1:] if p not in loc_parts and not _HN_NOT_ROLE.search(p)]
    # Prefer segments that read like job titles.
    role_parts.sort(key=lambda p: not _HN_ROLE.search(p))
    title = " / ".join(role_parts[:2]) or parts[1]
    text = html_to_text(raw)
    deobf = _HN_DOT.sub(".", _HN_AT.sub("@", text))
    emails = re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", deobf)
    employment = next((p for p in parts if re.search(r"full[- ]?time|part[- ]?time|contract|intern", p, re.I)), "")
    return Job(
        source="Hacker News", title=title[:160], company=company, location=", ".join(loc_parts)[:160],
        remote=bool(re.search(r"remote", " ".join(loc_parts), re.I)), employment=employment,
        posted=parse_date(c.get("created_at")), url=f"https://news.ycombinator.com/item?id={c.get('id')}",
        apply_url=f"https://news.ycombinator.com/item?id={c.get('id')}",
        description=f"{header}\n\n{deobf}", emails=list(dict.fromkeys(e.rstrip(".") for e in emails)),
        external_id=f"{story_id}:{c.get('id')}",
    )


def hackernews(query: SearchQuery, cancel: threading.Event | None = None) -> list[Job]:
    """
    The monthly "Ask HN: Who is hiring?" thread via the public HN Algolia API.
    Posts are written by the hiring company itself and often include a direct email.
    """
    hits = request_json(build_url("https://hn.algolia.com/api/v1/search_by_date",
                                  {"tags": "story,author_whoishiring", "hitsPerPage": 6}), cancel=cancel).get("hits") or []
    threads = [h for h in hits if "who is hiring" in (h.get("title") or "").lower()]
    if not threads:
        return []
    # The latest thread, plus last month's when the age filter reaches back that far.
    take = 2 if (not query.max_age_days or query.max_age_days > 25) else 1
    jobs: list[Job] = []
    for h in threads[:take]:
        story = request_json(f"https://hn.algolia.com/api/v1/items/{h['objectID']}", cancel=cancel, timeout=40)
        for c in story.get("children") or []:
            job = _hn_job(c, int(h["objectID"]))
            if job:
                jobs.append(job)
    return jobs
