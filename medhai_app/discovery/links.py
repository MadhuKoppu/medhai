"""Where an apply link really goes: the employer, a real job board, or a sign-up / lead-gen site.

Aggregators such as Lensa, Jooble, JobLeads or Talents by Vaia re-list other sites' jobs, put a
sign-up wall or a "create a profile" form in front of the real posting, and then email you more
listings. They match keywords well but rarely lead anywhere: the same opening is almost always on
the employer's own careers site (an ATS) or a real board, and that is the link worth opening.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

LINK_DIRECT = "direct"  # employer careers site / applicant tracking system
LINK_BOARD = "board"  # established job board: you apply there or are sent to the employer
LINK_AGGREGATOR = "aggregator"  # re-lister with sign-up walls / lead capture
LINK_UNKNOWN = ""

LINK_LABELS = {
    LINK_DIRECT: "Company site",
    LINK_BOARD: "Job board",
    LINK_AGGREGATOR: "Sign-up site",
    LINK_UNKNOWN: "Other site",
}

# Applicant tracking systems: applying here goes straight to the employer.
_ATS = (
    "myworkdayjobs.com", "myworkdaysite.com", "workday.com", "greenhouse.io", "lever.co", "ashbyhq.com",
    "smartrecruiters.com", "icims.com", "taleo.net", "oraclecloud.com", "successfactors.com",
    "successfactors.eu", "sapsf.com", "jobvite.com", "workable.com", "bamboohr.com", "recruitee.com",
    "adp.com", "ultipro.com", "ukg.com", "paylocity.com", "breezy.hr", "applytojob.com", "jazzhr.com",
    "dayforcehcm.com", "ceridian.com", "phenompeople.com", "avature.net", "eightfold.ai", "brassring.com",
    "kenexa.com", "silkroad.com", "paycomonline.net", "paycor.com", "rippling.com", "teamtailor.com",
    "personio.de", "personio.com", "pinpointhq.com", "comeet.com", "recruiterbox.com", "hire.trakstar.com",
    "careers-page.com", "jobs.gem.com", "dover.com", "zohorecruit.com", "ceipal.com", "jobdiva.com",
    "bullhornstaffing.com", "catsone.com", "csod.com", "cornerstoneondemand.com", "peopleadmin.com",
    "governmentjobs.com", "usajobs.gov", "clearcompany.com", "hrmdirect.com", "apply.workable.com",
)
# Established boards. Most need an account to apply, but the posting is real and often links to
# the employer; recruiters on Dice / LinkedIn are reachable directly.
_BOARDS = (
    "linkedin.com", "dice.com", "indeed.com", "glassdoor.com", "ziprecruiter.com", "monster.com",
    "builtin.com", "wellfound.com", "angel.co", "ycombinator.com", "hired.com", "careerbuilder.com",
    "simplyhired.com", "weworkremotely.com", "remotive.com", "remoteok.com", "himalayas.app",
    "jobicy.com", "workingnomads.com", "arbeitnow.com", "news.ycombinator.com", "otta.com",
    "welcometothejungle.com", "techfetch.com", "clearancejobs.com", "efinancialcareers.com",
    "flexjobs.com", "levels.fyi", "theladders.com", "hiring.cafe", "jobright.ai",
)
# Re-listers that wall the posting behind a sign-up or collect your details for more mail.
_AGGREGATORS = (
    "lensa.com", "jooble.org", "jooble.com", "adzuna.com", "adzuna.co.uk", "jobleads.com", "vaia.com",
    "fish4jobs.co.uk", "jobrapido.com", "careerjet.com", "talent.com", "neuvoo.com", "whatjobs.com",
    "jobsora.com", "jobilize.com", "learn4good.com", "snagajob.com", "equest.com", "experteer.com",
    "experteer.it", "nexxt.com", "tmp.com", "appcast.io", "sojobs.us", "oneredcent.com", "salary.com",
    "getwork.com", "jobcase.com", "joblist.com", "myjobhelper.com", "jobs2careers.com", "jobtome.com",
    "jobsinnetwork.com", "monstercareers.com", "allthetopbananas.com", "recruit.net", "jobisjob.com",
    "trabajo.org", "jobinventory.com", "teal.com", "jobhat.com", "bebee.com", "jobvertise.com",
    "geebo.com", "postjobfree.com", "jobsearcher.com", "localjobnetwork.com", "jobget.com",
    "mediabistro.com", "jobs.net", "careerbuilder.co", "jobtarget.com", "upward.net",
    "grabjobs.co", "jobzmall.com", "hirelifescience.com", "diversityjobs.com", "jobs.institutedata.com",
    "jobted.com", "dailyremote.com", "remoterocketship.com",
)
# Source / publisher names as the APIs report them ("Jooble · Lensa.com", "Google Jobs · JobLeads").
_AGGREGATOR_NAMES = re.compile(
    r"\b(lensa|jooble|adzuna|jobleads|vaia|talents by vaia|fish4jobs|jobrapido|careerjet|talent\.com|neuvoo|"
    r"whatjobs|jobsora|jobilize|learn4good|snagajob|equest|experteer|nexxt|tmp\.com|appcast|sojobs|oneredcent|"
    r"salary\.com|getwork|jobcase|joblist|myjobhelper|jobs2careers|jobtome|bebee|jobvertise|geebo|"
    r"postjobfree|jobsearcher|jobget|jobted|upward)\b",
    re.IGNORECASE,
)
_BOARD_NAMES = re.compile(
    r"\b(linkedin|dice|indeed|glassdoor|ziprecruiter|monster|built ?in|wellfound|careerbuilder|simplyhired|"
    r"hired|techfetch|clearancejobs|efinancialcareers|ladders)\b",
    re.IGNORECASE,
)


def _host(url: str) -> str:
    try:
        host = urlparse(url if "://" in url else f"https://{url}").netloc.lower()
    except ValueError:
        return ""
    return host.split("@")[-1].split(":")[0].removeprefix("www.")


def _matches(host: str, domains: tuple[str, ...]) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


def company_key(company: str) -> str:
    """First distinctive word of a company name ("The Acme Group, Inc." -> "acme")."""
    words = [w for w in re.split(r"[^a-z0-9]+", (company or "").lower())
             if w and w not in ("inc", "llc", "ltd", "corp", "corporation", "co", "company", "the", "group",
                                "technologies", "technology", "solutions", "services", "systems", "global")]
    return words[0] if words and len(words[0]) >= 3 else ""


def classify_url(url: str, company: str = "") -> str:
    """direct / board / aggregator / '' for one link. `company` lets careers.<company>.com count as direct."""
    host = _host(url)
    if not host:
        return LINK_UNKNOWN
    if _matches(host, _AGGREGATORS):
        return LINK_AGGREGATOR
    if _matches(host, _ATS):
        return LINK_DIRECT
    if _matches(host, _BOARDS):
        return LINK_BOARD
    key = company_key(company)
    if key and key in host.replace("-", ""):
        return LINK_DIRECT  # the employer's own site (careers.acme.com, acme.wd5...)
    if re.match(r"(careers?|jobs|apply|work|join|talent|recruiting)\.", host) or re.search(r"/careers?\b", url or "", re.I):
        return LINK_DIRECT  # an employer careers subdomain / page we don't know by name
    return LINK_UNKNOWN


def classify_name(name: str) -> str:
    """Classify a publisher / 'via' name when there is no usable URL (Jooble's links all go through jooble.org)."""
    if not name:
        return LINK_UNKNOWN
    if _AGGREGATOR_NAMES.search(name):
        return LINK_AGGREGATOR
    host = _host(name) if "." in name else ""
    if host:
        kind = classify_url(host)
        if kind:
            return kind
    if _BOARD_NAMES.search(name):
        return LINK_BOARD
    return LINK_UNKNOWN


_RANK = {LINK_DIRECT: 0, LINK_BOARD: 1, LINK_UNKNOWN: 2, LINK_AGGREGATOR: 3}


def best_link(options: list[tuple[str, str]], company: str = "") -> tuple[str, str, list[tuple[str, str]]]:
    """
    Pick the most direct apply link from (label, url) options.
    Returns (url, kind, other options in preference order). Preference: the employer / its ATS,
    then a real board (LinkedIn before Dice before Indeed ...), then anything else, aggregators last.
    """
    scored = []
    board_order = ("linkedin", "dice", "indeed", "glassdoor", "ziprecruiter", "monster", "builtin", "wellfound")
    for i, (label, url) in enumerate(options):
        if not url:
            continue
        kind = classify_url(url, company)
        if kind == LINK_UNKNOWN:
            kind = classify_name(label) or LINK_UNKNOWN
        host = _host(url)
        sub = next((n for n, b in enumerate(board_order) if b in host), len(board_order))
        scored.append((_RANK[kind], sub, i, url, kind, label))
    if not scored:
        return "", LINK_UNKNOWN, []
    scored.sort()
    top = scored[0]
    return top[3], top[4], [(s[5], s[3]) for s in scored[1:]]
