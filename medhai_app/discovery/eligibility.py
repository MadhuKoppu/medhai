"""
Reads every job description for work-authorization and other hard requirements:
visa sponsorship, US citizenship / green card, security clearance, work mode,
seniority, years of experience and pay.

Every finding keeps the sentence it came from, so the user can see why a job was flagged.
"""

from __future__ import annotations

import re

from medhai_app.discovery.models import Job

SPONSOR_NO = "No"
SPONSOR_YES = "Yes"

# ---------------------------------------------------------------- helpers

_SENT_SPLIT = re.compile(r"(?<=[.!?;])\s+|\n+|\s+[•·▪]\s+")


def _normalise(text: str) -> str:
    text = (text or "").replace("’", "'").replace("‘", "'").replace("–", "-").replace("—", "-")
    text = text.replace("\xa0", " ")
    # H-1B, H1-B, H 1B, H1B -> h1b
    return re.sub(r"\bh\s*-?\s*1\s*-?\s*b\b", "h1b", text, flags=re.IGNORECASE)


def _sentences(text: str) -> list[str]:
    # A line that continues in lower case is the same sentence wrapped by the JD's HTML
    # ("We are unable to sponsor ... or\nsupport future H1B sponsorship"): rejoin it first.
    text = re.sub(r"(?<![.!?:;])[ \t]*\n+[ \t]*(?=[a-z(])", " ", text)
    return [s.strip() for s in _SENT_SPLIT.split(text) if s and s.strip()]


def _snippet(sentence: str, limit: int = 180) -> str:
    s = re.sub(r"\s+", " ", sentence).strip()
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


# ---------------------------------------------------------------- sponsorship

_NEG = re.compile(
    r"\b(no|not|non|unable|cannot|can't|cant|won't|will not|without|never|neither|nor|unavailable|ineligible|"
    r"isn't|aren't|doesn't|don't|do not|does not|is not|are not|n/a|none|decline|excluded?)\b|n't\b",
    re.IGNORECASE,
)
_SPONSOR_WORD = re.compile(r"\bsponsor(?:ship|ships|ing|ed|s)?\b", re.IGNORECASE)
# "Sponsor" used for something other than immigration.
_SPONSOR_OTHER = re.compile(
    r"\b(executive|project|corporate|business|event|plan|program|clinical|study|trial|team|community|conference|"
    r"charity|title|technical|product|financial|sponsor bank|data) sponsors?\b|\bsponsored by\b|\bsponsors? (of|for) "
    r"(the |our )?(event|conference|meetup|hackathon|team|program)|employer[\s-]sponsored (health|plan|benefit|401)|"
    r"company[\s-]sponsored (health|plan|benefit|event|401)",
    re.IGNORECASE,
)
_VISA_CONTEXT = re.compile(
    r"\b(visa|immigration|h1b|opt|cpt|stem|ead|tn|l-?1|o-?1|e-?3|green card|work authori[sz]ation|employment "
    r"authori[sz]ation|authori[sz]ed to work|eligible to work|legally (authori[sz]ed|able|eligible)|right to work|"
    r"work permit|now or in the future|current or future|future)\b",
    re.IGNORECASE,
)
_SPONSOR_POSITIVE = re.compile(
    r"\b(visa|h1b|immigration)\s+sponsorship\s+(is\s+)?(available|offered|provided|possible|supported)|"
    r"\bsponsorship\s+(is\s+|will be\s+|may be\s+)?(available|offered|provided|possible|supported)|"
    r"\b(we|will|can|able to|happy to|open to|willing to)\s+(\w+\s+){0,2}sponsor(ing)?\b|"
    r"\b(offer|offers|provide|provides|support|supports)\s+(\w+\s+){0,2}(visa|h1b|immigration)?\s*sponsorship|"
    r"\bh1b\s+(transfer|sponsorship)s?\s+(is\s+)?(available|accepted|welcome|ok|possible)|"
    r"\bsponsorship\s*:\s*(yes|available)\b",
    re.IGNORECASE,
)
# Phrases that mean "no sponsorship" without the word "sponsor".
_NO_SPONSOR_PHRASES = re.compile(
    r"\bno\s+(h1b|opt|cpt|ead|visa|tn|l-?1)s?\b|"
    r"\b(h1b|opt|cpt)\s+(candidates|holders|applicants|visa holders)?\s*(are\s+)?(not|cannot|can't)\b|"
    r"\b(not|cannot|can't|unable to)\s+(accept|consider|work with|support)\s+(\w+\s+){0,2}(h1b|opt|cpt|visa|ead)\b|"
    r"\b(h1b|visa)\s+(holders?|candidates?)\s+need not apply",
    re.IGNORECASE,
)

# ---------------------------------------------------------------- citizenship

_CITIZEN_ONLY = re.compile(
    r"\b(must|required to|need to|needs to|shall)\s+(be|have|hold|possess)\s+(a\s+|an\s+)?(active\s+)?"
    r"(u\.?\s?s\.?a?\.?|united states|american)\s+(citizen|citizenship|person)|"
    r"\b(u\.?\s?s\.?a?\.?|united states)\s+citizenship\s+(is\s+)?(required|mandatory|needed|a must|necessary)|"
    r"\brequires?\s+(u\.?\s?s\.?a?\.?|united states)\s+citizenship|"
    r"\b(only\s+)?(u\.?\s?s\.?a?\.?|united states)\s+citizens?\s+only\b|\bonly\s+(u\.?\s?s\.?a?\.?|united states)\s+citizens\b|"
    r"\bcitizenship\s*:\s*(u\.?\s?s\.?a?\.?|united states)\b|\bcitizenship\s+(is\s+)?required\b|"
    r"\b(u\.?\s?s\.?|united states)\s+person\s+(status\s+)?(is\s+)?(required|only)|"
    r"\bqualify as a (u\.?\s?s\.?|united states) person\b",
    re.IGNORECASE,
)
_GC_USC = re.compile(
    r"\b(usc|us citizens?|u\.s\. citizens?|citizens?)\s*(/|,|&|\band\b|\bor\b)\s*(gc|green card|permanent resident)s?"
    r"(\s+holders?)?(\s*(only|required))?|"
    r"\b(gc|green card)(\s+holders?)?\s*(/|,|&|\band\b|\bor\b)\s*(usc|us citizens?|u\.s\. citizens?|citizens?)\b|"
    r"\b(green card|gc)\s+holders?\s+only\b|\bpermanent residents?\s+only\b|"
    r"\b(usc|gc)\s*(/|or)\s*(usc|gc|gc-?ead|h4-?ead)\s+only\b|\b(usc|gc)\s+only\b",
    re.IGNORECASE,
)
_RESTRICT = re.compile(r"\b(only|required|must|open to|accept|accepting|considered|eligible|need|needs)\b", re.I)
# Equal-opportunity boilerplate mentions citizenship without requiring it.
_EEO = re.compile(r"\b(regard to|regardless of|without regard|discriminat|protected|status as)\b", re.IGNORECASE)

# ---------------------------------------------------------------- clearance

_CLEARANCE_NOT_NEEDED = re.compile(
    r"\b(no|not)\s+(\w+\s+){0,2}clearance\s+(is\s+)?(required|needed|necessary)|"
    r"\bclearance\s+(is\s+)?not\s+(required|needed|necessary)|"
    r"\bdoes\s+not\s+require\s+(a\s+|any\s+)?(security\s+)?clearance",
    re.IGNORECASE,
)
_CLEARANCE_LEVELS = (
    # (label, pattern) from most to least restrictive
    ("TS/SCI + Poly", re.compile(
        r"\b(ts\s*/\s*sci|top\s+secret\s*/\s*sci|ts-sci)\b.{0,40}\b(full[\s-]?scope|fs|ci|counter[\s-]?intelligence|"
        r"lifestyle)?\s*poly(graph)?\b|\b(full[\s-]?scope|ci|counter[\s-]?intelligence)\s+poly(graph)?\b",
        re.IGNORECASE)),
    ("TS/SCI", re.compile(r"\bts\s*/\s*sci\b|\bts-sci\b|\btop\s+secret\s*/\s*sci\b|\bsci\s+(eligib|clearance|access)",
                          re.IGNORECASE)),
    ("Top Secret", re.compile(r"\btop[\s-]+secret\b|\bts\s+clearance\b|\bactive\s+ts\b", re.IGNORECASE)),
    ("DOE Q/L", re.compile(r"\b(doe\s+)?[ql][\s-]clearance\b|\bactive\s+(doe\s+)?[ql]\b|\bdoe\s+[ql]\b", re.IGNORECASE)),
    ("Secret", re.compile(
        r"\b(active|current|interim|dod|final)\s+secret\b|\bsecret\s+(security\s+)?clearance\b|"
        r"\bclearance\s*(level)?\s*[:\-]?\s*secret\b|\bsecret\s+or\s+(higher|above|top)", re.IGNORECASE)),
    ("Public Trust", re.compile(r"\bpublic\s+trust\b", re.IGNORECASE)),
    ("Clearance", re.compile(
        r"\b(active|current|existing|dod|government|federal|security)\s+(security\s+)?clearance\b|"
        r"\bclearance\s+(is\s+)?(required|needed|mandatory|a must)\b|"
        r"\b(obtain|maintain|hold|possess|eligible (for|to obtain)|ability to obtain)\s+(and\s+maintain\s+)?(a\s+|an\s+)?"
        r"(\w+\s+)?(security\s+)?clearance\b|\bclearable\b|\bcleared\s+(candidates|applicants|professionals|personnel)\b",
        re.IGNORECASE)),
)

# ---------------------------------------------------------------- work mode

_HYBRID = re.compile(
    r"\bhybrid\s*(work|working|schedule|role|position|model|arrangement|opportunity|[(:]|\s-\s)|"
    r"\b\d\s*(-|to)?\s*\d?\s*days?\s+(a|per|each)\s+week\s+(in|on|at)\s+(the\s+)?(office|site|onsite|on-site)|"
    r"\bin[\s-]office\s+\d\s*(-|to)?\s*\d?\s*days",
    re.IGNORECASE,
)
_REMOTE_JD = re.compile(
    r"\b(fully|100%|completely)\s+remote\b|\bremote\s*[-(]?\s*(us|usa|united states)?\s*\)?\s*"
    r"(position|role|opportunity|job)\b|\bthis (is a |role is |position is )(fully\s+)?remote\b|"
    r"\bwork from (home|anywhere)\b",
    re.IGNORECASE,
)
_NOT_REMOTE = re.compile(r"\b(not|no)\s+(a\s+)?remote\b|\bnon[\s-]remote\b|\bremote\s+(work\s+)?(is\s+)?not\b", re.IGNORECASE)
_ONSITE = re.compile(r"\b(on[\s-]?site|in[\s-]office|in[\s-]person)\b(?!\s+(interview|visit))", re.IGNORECASE)

# ---------------------------------------------------------------- seniority / years / pay

LEVEL_ENTRY = "Entry / junior"
LEVEL_MID = "Mid"
LEVEL_SENIOR = "Senior"
LEVEL_LEAD = "Lead / staff / principal"
LEVEL_MANAGER = "Manager / director"
LEVELS = (LEVEL_ENTRY, LEVEL_MID, LEVEL_SENIOR, LEVEL_LEAD, LEVEL_MANAGER)

_LV_MANAGER = re.compile(r"\b(manager|director|head of|vp|vice president|chief|cto|cio|svp|evp)\b", re.IGNORECASE)
_LV_LEAD = re.compile(r"\b(lead|staff|principal|architect|distinguished|fellow|tech lead|expert)\b", re.IGNORECASE)
_LV_SENIOR = re.compile(r"\b(senior|sr\.?|iii|iv|level\s*(3|4|iii|iv)|(engineer|developer)\s*(3|4))\b", re.IGNORECASE)
_LV_ENTRY = re.compile(
    r"\b(junior|jr\.?|entry|entry[\s-]level|graduate|new grad|associate|apprentice|intern|internship|trainee|"
    r"early career|level\s*(1|i)|(engineer|developer|analyst)\s*(1|i))\b",
    re.IGNORECASE,
)

_YEARS = re.compile(
    r"\b(\d{1,2})\s*\+?\s*(?:-|to)?\s*(?:\d{1,2})?\s*\+?\s*(?:years?|yrs?)\b(?:\s+of)?(?:\s+[\w/#+.,-]+){0,5}?"
    r"\s+(?:experience|exp\b|hands[\s-]on|professional|working|development|programming)",
    re.IGNORECASE,
)

_PAY = re.compile(
    r"\$\s*(\d[\d,]*(?:\.\d+)?)\s*([kK])?(?!\d|[.,]\d|\s*(?:[mMbB]\b|mm\b|million|billion|bn\b))"
    r"(?:\s*(?:-|to)\s*\$?\s*(\d[\d,]*(?:\.\d+)?)\s*([kK])?)?"
    r"(\s*(?:/|per|an|a)\s*(?:hr|hour|h)\b|\s*hourly)?",
)
_PAY_PLAIN = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*([kK])?")
_HOURLY_WORD = re.compile(r"\b(hr|hour|hourly|/h)\b", re.IGNORECASE)


def _annual(value: float, hourly: bool, bare_hourly: bool = True) -> int | None:
    """Annual USD from a pay figure. Small bare numbers count as hourly only when `bare_hourly`."""
    if hourly or (bare_hourly and value < 400):
        return int(value * 2080) if 10 <= value < 400 else None
    if 20_000 <= value <= 1_500_000:
        return int(value)
    return None


def parse_pay(salary: str, description: str = "") -> int | None:
    """Lowest annual pay (USD) stated in the salary field or the JD, or None."""
    if salary:
        hourly = bool(_HOURLY_WORD.search(salary))
        m = _PAY.search(salary) or _PAY_PLAIN.search(salary)
        if m:
            v = float(m.group(1).replace(",", "") or 0) * (1000 if m.group(2) else 1)
            got = _annual(v, hourly or bool(m.re is _PAY and m.group(5)))
            if got:
                return got
    for m in _PAY.finditer(description or ""):
        raw = m.group(1).replace(",", "")
        try:
            v = float(raw) * (1000 if m.group(2) else 1)
        except ValueError:
            continue
        got = _annual(v, bool(m.group(5)), bare_hourly=False)  # "$200 learning budget" is not pay
        if got:
            return got
    return None


def parse_min_pay(text: str) -> int | None:
    """User input such as '120000', '120k', '$60/hr' or '60 hourly' -> annual USD."""
    s = (text or "").strip().lower().replace("$", "").replace(",", "")
    if not s:
        return None
    m = re.match(r"(\d+(?:\.\d+)?)\s*(k)?", s)
    if not m:
        return None
    v = float(m.group(1)) * (1000 if m.group(2) else 1)
    return _annual(v, bool(_HOURLY_WORD.search(s)))


def parse_years(text: str) -> int | None:
    """Most years of experience the JD asks for (the lower bound of each range), or None."""
    best = None
    for m in _YEARS.finditer(text or ""):
        n = int(m.group(1))
        if 0 < n <= 20:
            best = n if best is None else max(best, n)
    return best


# Banks give "Vice President" / "AVP" as a pay grade to hands-on engineers ("Java Developer, Assistant
# Vice President"): it says nothing about managing people when the title also names a hands-on role.
_BANK_GRADE = re.compile(r"\b((assistant|associate|senior|executive)\s+)?vice\s+president\b|\b[as]?vp\b", re.IGNORECASE)
_HANDS_ON = re.compile(r"\b(developer|engineer|programmer|architect|analyst|sde|swe)\b", re.IGNORECASE)


def seniority(title: str) -> str:
    t = title or ""
    if _HANDS_ON.search(t):
        t = _BANK_GRADE.sub(" ", t)
    if _LV_MANAGER.search(t):
        return LEVEL_MANAGER
    if _LV_LEAD.search(t):
        return LEVEL_LEAD
    if _LV_SENIOR.search(t):
        return LEVEL_SENIOR
    if _LV_ENTRY.search(t):
        return LEVEL_ENTRY
    return LEVEL_MID


# ---------------------------------------------------------------- main entry point


def _sponsorship(sentences: list[str]) -> tuple[str, str]:
    """Return (SPONSOR_NO / SPONSOR_YES / "", evidence)."""
    positive = ""
    for s in sentences:
        if "?" in s:  # application questions ("Will you require sponsorship? Yes / No")
            continue
        if _NO_SPONSOR_PHRASES.search(s):
            return SPONSOR_NO, s
        for m in _SPONSOR_WORD.finditer(s):
            if _SPONSOR_OTHER.search(s) and not _VISA_CONTEXT.search(s):
                continue
            window = s[max(0, m.start() - 90): m.end() + 60]
            if _NEG.search(window):
                return SPONSOR_NO, s
            if not positive and _SPONSOR_POSITIVE.search(s):
                positive = s
        # "H1B transfers welcome" says yes without the word "sponsor".
        if not positive and not _SPONSOR_WORD.search(s) and _SPONSOR_POSITIVE.search(s) and not _NEG.search(s):
            positive = s
    return (SPONSOR_YES, positive) if positive else ("", "")


def _citizenship(sentences: list[str]) -> tuple[str, str]:
    gc = ""
    for s in sentences:
        if _EEO.search(s) and not re.search(r"\b(only|required|must)\b", s, re.I):
            continue
        if _CITIZEN_ONLY.search(s) and not re.search(r"\b(or|and|/)\s*(green card|gc|permanent resident)", s, re.I):
            return "US citizen", s
        lst = _AUTH_LIST.search(s)
        if lst and _auth_tokens(lst.group(4)) - {"US citizen", "Green card"}:
            continue  # "Visa: USC, GC, H4 EAD" lists accepted statuses; handled by _work_authorization
        m = _GC_USC.search(s)
        # "USC/GC" shorthand always means a restriction; spelled out, it needs a word such as "only".
        if not gc and m and (re.search(r"\b(usc|gc)\b", m.group(0), re.I) or _RESTRICT.search(s)):
            gc = s
    return ("US citizen / GC", gc) if gc else ("", "")


_PREFERRED = re.compile(r"\b(preferred|a plus|is a bonus|nice to have|desired|desirable|advantageous|bonus)\b", re.I)
PREFERRED_SUFFIX = " (preferred)"


def _clearance(sentences: list[str]) -> tuple[str, str]:
    preferred = None
    for label, pattern in _CLEARANCE_LEVELS:
        for s in sentences:
            if pattern.search(s) and not _CLEARANCE_NOT_NEEDED.search(s):
                if _PREFERRED.search(s) and not re.search(r"\b(required|must)\b", s, re.I):
                    preferred = preferred or (label + PREFERRED_SUFFIX, s)
                    continue
                return label, s
    return preferred or ("", "")


def _work_mode(job: Job, head: str) -> str:
    where = f"{job.location} {job.title}"
    if re.search(r"\bhybrid\b", where, re.I) or _HYBRID.search(head):
        return "Hybrid"
    if job.remote or re.search(r"\b(remote|anywhere|worldwide|work from home|wfh)\b", where, re.I):
        return "Remote"
    if _REMOTE_JD.search(head) and not _NOT_REMOTE.search(head):
        return "Remote"
    if job.location or _ONSITE.search(head):
        return "On-site"
    return ""


# ---------------------------------------------------------------- work authorization

AUTH_USC = "US citizen"
AUTH_GC = "Green card"
AUTH_GC_EAD = "GC-EAD"
AUTH_H4_EAD = "H4-EAD"
AUTH_L2_EAD = "L2-EAD"
AUTH_OPT = "OPT / STEM OPT"
AUTH_CPT = "CPT"
AUTH_H1B = "H1B (transfer)"
AUTH_TN = "TN / E-3"
AUTH_NEW = "Needs new sponsorship"
AUTH_STATUSES = (AUTH_USC, AUTH_GC, AUTH_GC_EAD, AUTH_H4_EAD, AUTH_L2_EAD, AUTH_OPT, AUTH_CPT, AUTH_H1B,
                 AUTH_TN, AUTH_NEW)
_EADS = (AUTH_GC_EAD, AUTH_H4_EAD, AUTH_L2_EAD)
# Statuses that need an employer to file or keep filing for them.
_NEEDS_SPONSOR = (AUTH_OPT, AUTH_CPT, AUTH_H1B, AUTH_TN, AUTH_NEW)

# Order matters: the specific EAD forms before "gc" / "ead".
_AUTH_TOKENS = (
    (r"gc[\s-]?ead", (AUTH_GC_EAD,)),
    (r"h4[\s-]?ead|h-4[\s-]?ead", (AUTH_H4_EAD,)),
    (r"l2[\s-]?ead|l-2[\s-]?ead", (AUTH_L2_EAD,)),
    (r"stem[\s-]?opt|opt[\s-]?ead|opt", (AUTH_OPT,)),
    (r"cpt", (AUTH_CPT,)),
    (r"h1b", (AUTH_H1B,)),
    (r"tn|e-?3", (AUTH_TN,)),
    (r"usc|us citizens?|u\.s\. citizens?|citizens?", (AUTH_USC,)),
    (r"gc|green ?cards?|permanent residents?|lpr", (AUTH_GC,)),
    (r"ead", _EADS),
)
_AUTH_TOKEN_RE = re.compile(r"\b(" + "|".join(p for p, _ in _AUTH_TOKENS) + r")\b", re.IGNORECASE)
# "Visa: USC, GC, H4 EAD" / "Work authorization - GC, GC-EAD only" / "Accepted visas: ..."
_AUTH_LIST = re.compile(
    r"\b(visa(\s+status|\s+type)?s?|work\s+(authori[sz]ation|status|permit)|immigration\s+status|accepted\s+visas?|"
    r"visas?\s+accepted|eligible\s+visas?)\s*[:\-–]\s*(.+)",
    re.IGNORECASE,
)
_AUTH_ANY = re.compile(r"\b(any|all)\s*(visas?|status(es)?|work authori[sz]ations?)?\b|\bno restrictions?\b", re.IGNORECASE)
_VISA_INDEPENDENT = re.compile(r"\bvisa[\s-]+independent\b|\bindependent\s+visas?\b|\bno visa dependen", re.IGNORECASE)
_AUTH_NO = re.compile(
    r"\b(no|not accepting|can(?:not|'t) (?:accept|consider|work with)|not open to|excluding)\s+((?:[\w/,&\s-]{0,4}?"
    r"(?:h1b|opt|cpt|ead|h4|l2|tn|e-?3|stem opt|gc[\s-]?ead|h4[\s-]?ead|l2[\s-]?ead)[\s/,&-]*(?:and|or)?\s*){1,6})",
    re.IGNORECASE,
)
_AUTH_WELCOME = re.compile(
    r"\b(h1b|opt|cpt|stem opt|ead|h4[\s-]?ead|gc[\s-]?ead|l2[\s-]?ead|tn)\b[\w/,&\s-]{0,30}\b(welcome|ok|okay|accepted|"
    r"fine|considered|eligible|can apply|transfers? (welcome|accepted|ok))\b",
    re.IGNORECASE,
)

# Tax terms: W2-only / no corp-to-corp postings, or ones that say C2C is fine.
_NO_C2C = re.compile(
    r"\b(w-?2\s+only|only\s+w-?2|w-?2\s+(candidates|consultants|employees)\s+only|no\s+c2c|c2c\s+(is\s+)?not\s+"
    r"(allowed|accepted|available|possible|an option)|not\s+open\s+to\s+c2c|no\s+corp[\s-]+to[\s-]+corp|"
    r"no\s+third[\s-]+part(y|ies)|no\s+3rd\s+part(y|ies)|no\s+(sub[\s-]?vendors|subcontractors|vendors|layers|"
    r"middle\s+layers)|direct\s+(candidates|applicants)\s+only|no\s+1099|w-?2\s+or\s+1099\s+only)\b",
    re.IGNORECASE,
)
_C2C_YES = re.compile(r"\b(c2c|corp[\s-]+to[\s-]+corp|corp2corp)\b", re.IGNORECASE)
_EVERIFY = re.compile(r"\be-?verify\b", re.IGNORECASE)


def _auth_tokens(text: str) -> set[str]:
    out: set[str] = set()
    for m in _AUTH_TOKEN_RE.finditer(text):
        tok = m.group(1).lower()
        for pattern, statuses in _AUTH_TOKENS:
            if re.fullmatch(pattern, tok, re.IGNORECASE):
                out.update(statuses)
                break
    return out


def _work_authorization(job: Job, sentences: list[str], no_sponsor_ev: str) -> tuple[dict[str, str], list[str]]:
    """Statuses the JD rules out (status -> why) and statuses it explicitly welcomes."""
    blocked: dict[str, str] = {}
    welcome: list[str] = []

    def block(statuses, why):
        for s in statuses:
            blocked.setdefault(s, why)

    if job.citizenship == "US citizen":
        block([s for s in AUTH_STATUSES if s != AUTH_USC], "US citizens only")
    elif job.citizenship:
        block([s for s in AUTH_STATUSES if s not in (AUTH_USC, AUTH_GC)], "US citizens / green card only")
    if job.clearance and not job.clearance.endswith(PREFERRED_SUFFIX):
        block([s for s in AUTH_STATUSES if s != AUTH_USC], f"{job.clearance} clearance (US citizens only)")
    if job.sponsorship == SPONSOR_NO:
        block(_NEEDS_SPONSOR, "no sponsorship")
        if re.search(r"\b(future|now or in the future|at any time)\b", no_sponsor_ev, re.I):
            block((AUTH_H4_EAD, AUTH_L2_EAD), "no sponsorship now or in the future")
    for s in sentences:
        if "?" in s:
            continue
        if _VISA_INDEPENDENT.search(s):
            block((*_NEEDS_SPONSOR,), "visa-independent candidates only")
        for m in _AUTH_NO.finditer(s):
            toks = _auth_tokens(m.group(2))
            if toks:
                block(toks, f"JD says: {_snippet(m.group(0), 60)}")
        m = _AUTH_LIST.search(s)
        if m and not _NEG.search(m.group(4)[:12]):
            listed = _auth_tokens(m.group(4))
            if _AUTH_ANY.search(m.group(4)):
                welcome.extend(AUTH_STATUSES)
            elif len(listed) >= 1 and not _AUTH_WELCOME.search(s):
                welcome.extend(listed)
                block([x for x in AUTH_STATUSES if x not in listed and x != AUTH_USC],
                      f"accepted visas listed: {_snippet(m.group(4), 60)}")
        for m in _AUTH_WELCOME.finditer(s):
            welcome.extend(_auth_tokens(m.group(0)))  # "OPT/CPT welcome" -> both
    if job.sponsorship == SPONSOR_YES:
        welcome.extend(_NEEDS_SPONSOR)
    # An explicit welcome beats a generic rule ("no sponsorship, but H1B transfers welcome"),
    # never a citizenship or clearance requirement.
    hard = job.citizenship or (job.clearance and not job.clearance.endswith(PREFERRED_SUFFIX))
    if not hard:
        for w in welcome:
            if w in blocked and not blocked[w].startswith(("US citizens", "JD says")):
                blocked.pop(w)
    return blocked, sorted(set(welcome), key=AUTH_STATUSES.index)


def _c2c(sentences: list[str]) -> tuple[str, str]:
    yes = ""
    for s in sentences:
        if _NO_C2C.search(s):
            return "No", s
        m = _C2C_YES.search(s)
        if m and not yes and not _NEG.search(s[max(0, m.start() - 40): m.end() + 30]):
            yes = s
    return ("Yes", yes) if yes else ("", "")


def _everify(sentences: list[str]) -> bool:
    return any(_EVERIFY.search(s) and not re.search(r"\b(not|no|does not|doesn't)\b[^.]{0,30}e-?verify", s, re.I)
               for s in sentences)


def auth_blocked_for(job: Job, status: str) -> str:
    """Why the JD rules out `status` ('' when it doesn't)."""
    return (job.auth_blocked or {}).get(status, "")


def analyze_job(job: Job) -> Job:
    """Fill the job's eligibility, work-mode, level, years and pay fields from its title and JD."""
    text = _normalise(f"{job.title}.\n{job.description or ''}")
    sentences = _sentences(text)
    low = text.lower()
    notes: list[str] = []

    # Each check only looks at sentences containing one of its trigger words: most JDs say nothing
    # about visas, so this keeps the analysis to a few milliseconds per job.
    def having(*words):
        if not any(w in low for w in words):
            return []
        return [s for s in sentences if any(w in s.lower() for w in words)]

    visa_words = ("sponsor", "h1b", "opt", "cpt", "ead", "visa", "tn ", "authoriz", "authoris")
    job.sponsorship, ev = _sponsorship(having(*visa_words))
    no_sponsor_ev = ev if job.sponsorship == SPONSOR_NO else ""
    if ev:
        notes.append(f"Sponsorship: {_snippet(ev)}")
    job.citizenship, ev = _citizenship(having("citizen", "usc", "gc", "green card", "permanent resident", "person"))
    if ev:
        notes.append(f"Citizenship: {_snippet(ev)}")
    job.clearance, ev = _clearance(having("clearance", "secret", "sci", "poly", "public trust", "cleared", "clearable",
                                          "doe "))
    if ev:
        notes.append(f"Clearance: {_snippet(ev)}")
    job.auth_blocked, job.auth_welcome = _work_authorization(
        job, having(*visa_words, "independent", "usc", "gc", "citizen", "green card", "e-3", "e3"), no_sponsor_ev)
    job.c2c, ev = _c2c(having("c2c", "corp", "w2", "w-2", "third part", "3rd part", "vendor", "subcontract", "1099",
                              "direct candidates", "direct applicants", "layer"))
    if ev:
        notes.append(f"C2C: {_snippet(ev)}")
    job.everify = _everify(having("verify"))
    if jd_missing(job):
        notes.append("No job description from this source, so sponsorship and clearance couldn't be "
                     "checked. Open the posting to read it.")
    job.eligibility_notes = notes

    job.work_mode = _work_mode(job, text[:6000])
    job.seniority = seniority(job.title)
    job.years_min = parse_years(text)
    job.pay_min = parse_pay(job.salary, text)
    return job


def blocks_visa_holders(job: Job) -> bool:
    """True when the JD rules out candidates who need sponsorship: no sponsorship, citizenship or clearance."""
    required_clearance = bool(job.clearance) and not job.clearance.endswith(PREFERRED_SUFFIX)
    return job.sponsorship == SPONSOR_NO or bool(job.citizenship) or required_clearance


def jd_missing(job: Job) -> bool:
    """The source gave no real description (or only a short snippet), so nothing could be checked."""
    return len((job.description or "").strip()) < 80


def visa_label(job: Job) -> str:
    if job.citizenship:
        return job.citizenship + " only"
    if job.sponsorship == SPONSOR_NO:
        return "No sponsorship"
    if job.sponsorship == SPONSOR_YES:
        return "Sponsors"
    return "Unknown (no JD)" if jd_missing(job) else "Not stated"
