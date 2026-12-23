"""
Spots postings that are not worth applying to: scams, vendor spam, ghost / evergreen
postings, reposts of old openings, and postings with no real company behind them.

Every flag keeps the words that triggered it so the user can see why a job was dropped.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from medhai_app.discovery.models import Job

FLAG_SCAM = "scam"
FLAG_SPAM = "spam"
FLAG_GHOST = "ghost"
FLAG_REPOST = "repost"
FLAG_NO_COMPANY = "no_company"
FLAG_FREE_EMAIL = "free_email"
FLAG_BLOCKED = "blocked"
FLAG_LABELS = {
    FLAG_SCAM: "Possible scam",
    FLAG_SPAM: "Vendor spam",
    FLAG_GHOST: "Ghost / evergreen posting",
    FLAG_REPOST: "Reposted old opening",
    FLAG_NO_COMPANY: "No company named",
    FLAG_FREE_EMAIL: "Recruiter uses a free email address",
    FLAG_BLOCKED: "On your block list",
}

REPOST_DAYS = 30  # same company + title first found this long ago, but listed as newly posted

# Scam shapes only: product names such as WhatsApp, Cash App or Zelle appear in real JDs (Meta, Block, banks),
# so a messaging app counts only as the place the "interview" or "contact" happens.
_SCAM = re.compile(
    r"\b(interview|interviews|contact\s+(us|me|the\s+recruiter)|reach\s+(out|us|me)|text\s+(us|me)|message\s+(us|me)|"
    r"chat\s+with\s+(us|me))\b[^.\n]{0,40}\b(on|via|through|using|over)\s+(telegram|whats\s?app|signal|google\s+"
    r"hangouts?|hangouts|wickr|kik)\b|\b(telegram|whats\s?app|wickr|kik)\s+(id|number|handle|username)\s*[:\-]|"
    r"\b(upfront|registration|training|processing|application|onboarding)\s+fees?\b|"
    r"\bpay\s+(a\s+)?(small\s+)?(refundable\s+)?fee\s+(to|for|before)\b|"
    r"\b(purchase|buy)\s+(your\s+own\s+)?(equipment|laptop|software|supplies)\b[^.\n]{0,60}\b(reimburs|check|cheque)|"
    r"\b(check|cheque)\s+(to|for)\s+(purchase|buy)|\bre-?ship(ping|per)\b|\bpackage\s+(forwarding|reshipping)\b|"
    r"\bmystery\s+shopper\b|\bpaid\s+(in|with|via)\s+(gift\s+cards?|bitcoin|crypto)|"
    r"\bearn\s+(up\s+to\s+)?\$\s?\d[\d,]*\s*(\+\s*)?(per|a|/|each)\s*(day|week)\b|"
    r"\bsend\s+(us\s+|me\s+)?(your\s+)?(ssn|social\s+security|bank\s+(account|details|info)|driver'?s\s+licen[cs]e)\b|"
    r"\bdata\s+entry\b[^.\n]{0,60}\b(earn|from home|\$\s?\d)|\bno\s+(experience|interview)\s+(needed|required)\b"
    r"[^.\n]{0,60}\b(earn|\$\s?\d|immediate(ly)?\s+start)",
    re.IGNORECASE,
)
# Training shops advertise courses as jobs ("we've helped thousands of candidates land jobs at Google").
_TRAINING_AD = re.compile(
    r"\bhelped\s+(thousands|hundreds|\d[\d,]*\+?)\s+(of\s+)?(candidates|job\s*seekers|graduates|students)\b[^.\n]{0,60}"
    r"\b(land|get|find|secure)\b|\bjob\s+placement\s+(program|assistance|guarantee)|"
    r"\btraining\s+(and|&|\+|with)\s+(job\s+)?placement\b|\bplacement\s+(and|&)\s+training\b|"
    r"\bmarket\s+your\s+(resume|profile)\s+to\b|\bjob\s+offers\s+of\s+\$\s?\d|\bopt\s*/?\s*cpt\s+training\b",
    re.IGNORECASE,
)
# Staffing "hotlists" and bench-sales mail advertise consultants: they are not jobs.
_SPAM = re.compile(
    r"\bhot\s?list\b|\bbench\s+(sales|consultants?|list|resources)\b|\b(our|my)\s+(available|bench)\s+consultants?\b|"
    r"\bconsultants?\s+(are\s+)?available\s+(for|immediately)\b|\bavailable\s+consultants?\b|"
    r"\b(submit|send)\s+(your\s+)?(resume|profile|candidate)\b[^.\n]{0,60}\b(pay\s*rate|vendor|corp.?to.?corp|c2c|w2)\b|"
    r"\b(we|our\s+vendors?)\s+(have|currently\s+have)\s+(multiple|several)\s+(openings?|requirements?|positions?)\b|"
    r"\b(updated|daily)\s+hot\s?list\b|\bunsubscribe\b[^.\n]{0,40}\b(hotlist|requirements)\b",
    re.IGNORECASE,
)
_GHOST_TITLE = re.compile(
    r"\b(general\s+(application|applicant|interest)|talent\s+(community|pool|network|pipeline)|future\s+"
    r"(opportunit(y|ies)|openings?|roles?|positions?)|open\s+application|expression\s+of\s+interest|evergreen|"
    r"pipeline\s+(role|requisition|req|position|opportunit(y|ies))|(talent|candidate)\s+pipeline|always\s+hiring|"
    r"join\s+our\s+talent|spontaneous\s+application|submit\s+your\s+(resume|cv))\b",
    re.IGNORECASE,
)
_GHOST_BODY = re.compile(
    r"\bevergreen\s+(role|position|requisition|req|posting|opening|job)\b|"
    r"\bthis\s+(role|position|posting|requisition|req|job|opening)\b[^.\n]{0,80}\b(is\s+)?(an?\s+)?(evergreen|pipeline|"
    r"not\s+(tied|linked|attached)\s+to\s+(a|an|any)\s+(current|specific|open)|for\s+future\s+(openings|opportunities|"
    r"needs|hiring)|ongoing\s+basis|continuous(ly)?\s+(open|posted))|"
    r"\bno\s+(current|immediate)\s+(opening|vacanc(y|ies))\b|\bnot\s+(a|an)\s+(current|active)\s+(opening|vacancy)\b|"
    r"\bwe\s+are\s+(building|growing)\s+(a|our)\s+(talent\s+)?(pipeline|pool|bench)\b|"
    r"\b(applications|resumes)\s+will\s+be\s+(kept|held|retained)\s+on\s+file\b|"
    r"\b(until|till|during|due\s+to|because\s+of)\s+(the\s+)?(covid|pandemic)",  # an ad copied from 2020-2021
    re.IGNORECASE,
)
_SCAM_WORDS = ("telegram", "whatsapp", "whats app", "signal", "hangout", "wickr", "kik", " fee", "purchase", "buy ",
               "check", "cheque", "reship", "re-ship", "package", "mystery", "paid in", "paid with", "paid via", "earn",
               "send", "data entry", "no experience", "no interview")
_SPAM_WORDS = ("hotlist", "hot list", "bench", "consultant", "unsubscribe", "submit your resume",
               "send your resume", "pay rate", "vendor")
_GHOST_WORDS = ("evergreen", "pipeline", "future", "ongoing", "continuous", "no current", "no immediate",
                "not a current", "not an active", "on file", "talent pool", "talent bench", "covid", "pandemic")
_SHOUTY = re.compile(r"!{2,}|\${3,}|\b(urgent|immediate|asap)\b[^a-z]{0,3}!+", re.IGNORECASE)
_NO_COMPANY = {"", "confidential", "company", "n/a", "na", "none", "hiring company", "stealth", "stealth startup",
               "private", "undisclosed", "anonymous", "employer", "our client", "client", "confidential company",
               "unknown", "-"}
FREE_MAIL = {
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.in", "ymail.com", "rocketmail.com", "hotmail.com",
    "outlook.com", "live.com", "msn.com", "aol.com", "icloud.com", "me.com", "mac.com", "protonmail.com",
    "proton.me", "rediffmail.com", "mail.com", "gmx.com", "gmx.us", "yandex.com", "zoho.in", "inbox.com", "usa.com",
}


def email_domain(addr: str) -> str:
    return addr.rsplit("@", 1)[-1].strip().lower() if addr and "@" in addr else ""


def _host(url: str) -> str:
    m = re.match(r"https?://([^/:?#]+)", url or "", re.IGNORECASE)
    return m.group(1).lower() if m else ""


def _hit(pattern: re.Pattern, text: str) -> str:
    m = pattern.search(text)
    if not m:
        return ""
    a, b = max(0, m.start() - 40), min(len(text), m.end() + 40)
    return re.sub(r"\s+", " ", text[a:b]).strip()


def matches_block_list(job: Job, blocked: list[str]) -> str:
    """The block-list entry (company name, email domain or website) the job matches, or ''."""
    if not blocked:
        return ""
    company = (job.company or "").lower()
    domains = {email_domain(job.contact), *(email_domain(e) for e in job.emails[:5]), _host(job.url), _host(job.apply_url)}
    domains.discard("")
    for entry in blocked:
        e = entry.strip().lower()
        if "@" in e.lstrip("@"):  # one recruiter's address
            if e in {(job.contact or "").lower(), *(x.lower() for x in job.emails[:5])}:
                return entry
            continue
        e = e.lstrip("@")
        if not e:
            continue
        if "." in e and " " not in e:  # a domain: matches the email domain or the site, including subdomains
            if any(d == e or d.endswith("." + e) for d in domains):
                return entry
        if company and (company == e or re.search(rf"(?<![a-z0-9]){re.escape(e)}(?![a-z0-9])", company)):
            return entry
    return ""


def assess_job(job: Job, blocked: list[str] | None = None, first_seen: str | None = None) -> Job:
    """Fill job.quality_flags. `first_seen` is when an earlier search first found the same opening."""
    flags: dict[str, str] = {}
    title = job.title or ""
    body = job.description or ""
    head = body[:8000]
    low = f"{title}\n{head}".lower()

    # Cheap substring gates before each large regex keep this to well under a millisecond per job.
    if any(w in low for w in _SCAM_WORDS):
        ev = _hit(_SCAM, f"{title}\n{head}")
        if ev:
            flags[FLAG_SCAM] = ev
    ev = _hit(_SPAM, f"{title}\n{head[:3000]}") if any(w in low for w in _SPAM_WORDS) else ""
    if ev:
        flags[FLAG_SPAM] = ev
    elif _SHOUTY.search(title):
        flags[FLAG_SPAM] = f"title: {title}"
    elif job.link_kind != "direct" and ("placement" in low or "helped" in low or "offers of" in low or "training" in low
                                        or "market your" in low):
        ev = _hit(_TRAINING_AD, f"{title}\n{head}")
        if ev:
            flags[FLAG_SPAM] = f"advertises training, not a job: {ev}"
    ev = _hit(_GHOST_TITLE, title)
    if ev:
        flags[FLAG_GHOST] = f"title: {title}"
    elif any(w in low for w in _GHOST_WORDS):
        ev = _hit(_GHOST_BODY, head)
        if ev:
            flags[FLAG_GHOST] = ev
    # An inbox JD's company falls back to the sender's domain; a free-mail domain is not a company.
    company = (job.company or "").strip().lower()
    if company in _NO_COMPANY or company in FREE_MAIL:
        flags[FLAG_NO_COMPANY] = job.company or "(blank)"
    if job.contact and email_domain(job.contact) in FREE_MAIL:
        flags[FLAG_FREE_EMAIL] = job.contact
    hit = matches_block_list(job, blocked or [])
    if hit:
        flags[FLAG_BLOCKED] = hit
    if first_seen and job.posted:
        try:
            first = datetime.fromisoformat(first_seen)
            if (datetime.now(timezone.utc) - first).days >= REPOST_DAYS and job.posted > first:
                flags[FLAG_REPOST] = f"first found {first.date()}, now listed as posted {job.posted.date()}"
        except ValueError:
            pass
    job.quality_flags = flags
    return job
