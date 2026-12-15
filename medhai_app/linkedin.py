"""LinkedIn outreach: read what was pasted (a JD or a LinkedIn post) and write comments, DMs and notes.

Handles every case without assuming an email exists:
- a LinkedIn hiring post that asks for comments ("comment 'interested'") -> a comment (+ a DM to the poster)
- a post that says "DM me" / "message me" -> a direct message
- a job description with no email -> a connection note for the recruiter / hiring manager and a DM
- anything else (a general post) -> a thoughtful comment

Everything the model writes is checked here: length limits, no markdown, no placeholders,
and no email address or link that was not in the pasted text, the resume or the signature.
"""

from __future__ import annotations

import re

from medhai_app.textutil import extract_emails_regex

KIND_COMMENT = "comment"
KIND_DM = "dm"
KIND_NOTE = "connection_note"
KINDS = (KIND_COMMENT, KIND_DM, KIND_NOTE)
KIND_LABELS = {
    KIND_COMMENT: "Comment on the post",
    KIND_DM: "Direct message / InMail",
    KIND_NOTE: "Connection request note",
}

# LinkedIn's own limits. Free accounts get 200 characters for an invitation note, Premium 300.
COMMENT_MAX = 1250
DM_MAX_DEFAULT = 900
NOTE_MAX_DEFAULT = 200

DEFAULT_LINKEDIN_INSTRUCTION = (
    "You write LinkedIn messages for a job seeker, in their own voice: a working professional writing "
    "to a recruiter, not a marketer and not an AI.\n\n"
    "STYLE (applies to everything):\n"
    "- Plain, direct, friendly. Contractions are fine (I'm, I'll). Sound like a real person on LinkedIn.\n"
    "- Use only facts from the candidate's resume and the ABOUT ME notes. Never invent experience, years, "
    "employers, metrics, visa status or contact details.\n"
    "- Name the exact role from the post. List the JD's own technologies that the resume really has, with "
    "versions when the resume gives them (Java 17, React 18), and name 1-3 clients from the resume where "
    "that work happened (the bank / retailer / company the project was for; the consulting employer only "
    "when no client is named).\n"
    "- No em dashes, no hashtags, no emojis, no markdown, no bullet lists, no subject line.\n"
    "- Never use: thrilled, excited to, delighted, passionate, synergy, leverage, delve, testament, "
    "game-changer, I came across your profile, I hope this message finds you well.\n\n"
    "COMMENT ON A HIRING POST (the main use):\n"
    "- When the poster's name is known: 'Hi <first name>, I'm interested in the <exact role> role.' "
    "When the post asks people to comment a word, or there is no name: start with that word or "
    "'Interested!' and say what you are: 'I'm a <title> with <years> years building ...'.\n"
    "- Then one or two sentences of matching stack and where it was used: 'I work with Java 17, Spring Boot, "
    "microservices, REST APIs and Kafka on AWS EKS, building production systems at <employer> and <employer>.'\n"
    "- Then availability and location from ABOUT ME, fitted to the post: 'I'm available immediately and "
    "ready to relocate to <city> to work fully onsite.' / 'I'm based in <city> and available immediately "
    "for remote work.' / 'I can attend the onsite interview in <city>.'\n"
    "- Stop there: the contact sentence ('You can see my work at ... I'll email my resume to you. "
    "Thank you!') is added automatically. Never say the resume was already sent.\n"
    "- Example shape (made-up person): 'Hi Dana, I'm interested in the Senior Python Engineer role. I build "
    "Python 3.11/FastAPI services and data pipelines on GCP (BigQuery, Pub/Sub, GKE) with Terraform and "
    "GitHub Actions, for production systems at Acme Bank and Northwind. I'm available immediately and "
    "ready to relocate to Austin to work onsite.'\n"
    "- For a non-hiring post: a genuine point of view on the topic in 2-3 sentences. No flattery.\n\n"
    "DIRECT MESSAGE / INMAIL:\n"
    "- 3 short paragraphs at most: the role you're writing about, the fit in concrete terms, one clear "
    "ask (a quick call, or where to send the resume).\n\n"
    "CONNECTION NOTE:\n"
    "- One or two sentences, inside the character limit: the role, one fit point, an ask to connect."
)

# sha256 (first 16 hex) of earlier built-in styles: a saved copy of one of these is upgraded on load,
# an edited style is never touched.
OLD_DEFAULT_LINKEDIN_HASHES = {"36c24026a91b17c8"}

# Added after a comment on a hiring post. {website} {email} {phone} {github} {name}: a sentence or
# " | " part whose value is missing is left out, so the line never shows an empty gap.
DEFAULT_COMMENT_SIGNOFF = (
    "You can see my work at {website}, and you can reach me at {email}. I'll email my resume to you. Thank you!"
)
# When the post gives no email to send a resume to (and often no name either).
DEFAULT_COMMENT_SIGNOFF_SHORT = "Portfolio: {website} | {email}"

_HASHTAG = re.compile(r"(?<!\w)#[A-Za-z][\w]+")
_ASKS_COMMENT = re.compile(
    r"\bcomment\s+(?:below|here|with|your|interested|yes)\b|\bcomment\s+[\"'“‘]|"
    r"\bin the comments\b|\bdrop (?:a|your) (?:comment|resume|cv|email) (?:below|in the comments)\b|"
    r"\bdrop (?:a|your) comment\b",
    re.IGNORECASE,
)
_ASKS_DM = re.compile(
    r"\b(dm|d\.m\.|direct message|message me|inbox me|ping me|send (?:me )?a message|reach out to me|"
    r"connect with me|drop (?:me )?a (?:dm|message)|slide into)\b",
    re.IGNORECASE,
)
_HIRING = re.compile(
    r"\b(hiring|we'?re hiring|#hiring|looking for|job opening|opening for|position|role|requirement|"
    r"opportunity|immediate need|c2c|w2|full[\s\-]?time|contract|candidates?|resume|cv)\b",
    re.IGNORECASE,
)
# Lines LinkedIn adds around a copied post: reactions, "• 2nd", "3h •", "Follow", "Promoted".
_POST_CHROME = re.compile(
    r"^\s*(\d+[hdwmy]\s*•|•\s*(1st|2nd|3rd\+?)|follow|promoted|like|comment|repost|send|\d+\s+(comments?|reposts?|reactions?)|"
    r"see more|…see more|view job|edited\s*•)\b",
    re.IGNORECASE | re.MULTILINE,
)
_COMMENT_WORD = re.compile(
    r"\bcomment\s+(?:below\s+)?(?:with\s+)?[\"'“‘]([^\"'”’\n]{1,24})[\"'”’]|\bcomment\s+(interested|yes)\b",
    re.IGNORECASE,
)
# What a job description looks like, whatever words it uses: labelled fields, a years requirement,
# a bulleted list of skills. A JD often never says "hiring", "role" or "position".
_JD_FIELD = re.compile(
    r"^\W*(location|experience|duration|rate|pay|salary|visa|work authorization|job (?:title|type|id|description)|"
    r"client|employment type|start date|interview|skills?|required skills|must have|requirements?|"
    r"responsibilities|qualifications|mode|type)\s*[:\-–]",
    re.IGNORECASE | re.MULTILINE,
)
_YEARS_REQ = re.compile(r"\b\d{1,2}\s*\+?\s*(?:years?|yrs?)\b", re.IGNORECASE)
_BULLET = re.compile(r"^\s*(?:[-*•·▪◦●]|\d+[.)])\s+\S", re.MULTILINE)
_URL = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_PLACEHOLDER = re.compile(r"\[[^\]\n]{1,40}\]|\{[^}\n]{1,40}\}|<[^>\n]{1,40}>")
_DASHES = re.compile(r"\s*[—–]\s*")


def analyze_text(text: str, sender_email: str = "") -> dict:
    """What the pasted text is and which LinkedIn messages make sense for it."""
    text = text or ""
    emails = extract_emails_regex(text, sender_email=sender_email)
    hashtags = _HASHTAG.findall(text)
    asks_comment = bool(_ASKS_COMMENT.search(text))
    asks_dm = bool(_ASKS_DM.search(text))
    chrome = len(_POST_CHROME.findall(text))
    words = len(text.split())
    jd_signals = (
        min(len(_JD_FIELD.findall(text)), 3)
        + bool(_YEARS_REQ.search(text))
        + (len(_BULLET.findall(text)) >= 3)
        + bool(emails)
    )
    is_jd = jd_signals >= 2
    hiring = is_jd or bool(_HIRING.search(text))
    # A LinkedIn post: hashtags, "comment below", copied LinkedIn chrome, a short "DM me" blurb,
    # or plain text that is neither a JD nor about a job (an opinion post to comment on).
    is_post = (bool(hashtags) or asks_comment or chrome >= 2 or "linkedin.com/" in text.lower()
               or (asks_dm and words < 350 and not is_jd) or not hiring)
    m = _COMMENT_WORD.search(text)
    comment_word = (m.group(1) or m.group(2) or "").strip() if m else ""

    if is_post:
        if asks_dm and not asks_comment:
            kinds = [KIND_DM, KIND_NOTE]  # "DM me": a comment is not what they asked for
        else:
            kinds = [KIND_COMMENT]
        kind_label = "LinkedIn hiring post" if hiring else "LinkedIn post"
    else:
        kinds = [KIND_COMMENT]  # a JD pasted from a LinkedIn post: comment on it (tick DM / note for more)
        kind_label = "Job description"

    reasons = []
    if emails:
        reasons.append(f"recruiter email {emails[0]} (send the email with Generate & send)")
    else:
        reasons.append("no email address in the text")
    if asks_comment:
        reasons.append(f"asks for a comment{f' ({comment_word!r})' if comment_word else ''}")
    if asks_dm:
        reasons.append("asks for a DM")
    if hashtags:
        reasons.append(f"{len(hashtags)} hashtag(s)")
    return {
        "emails": emails,
        "has_email": bool(emails),
        "is_post": is_post,
        "is_hiring": hiring,
        "is_jd": is_jd,
        "asks_comment": asks_comment,
        "asks_dm": asks_dm,
        "comment_word": comment_word,
        "kind_label": kind_label,
        "suggested": kinds,
        "summary": f"{kind_label}" + (f": {', '.join(reasons)}" if reasons else ""),
    }


# ---------- Contact details from the signature ----------

_PHONE = re.compile(r"(?<!\w)(\+?\d[\d\s().\-]{8,}\d)(?!\w)")
_LINK = re.compile(r"(?:https?://|www\.)\S+|\b[a-z0-9\-]+(?:\.[a-z0-9\-]+)*\.(?:com|dev|io|me|net|org|app|ai|co|tech|site|page|xyz)(?:/\S*)?\b", re.IGNORECASE)
_LABEL = re.compile(r"^\s*([A-Za-z][A-Za-z /&]{1,24}):\s*(.+)$")
_SIGNOFF = re.compile(r"^(best|regards|best regards|kind regards|thanks|thank you|sincerely|cheers|warm regards)[,!.]?$", re.I)
_PLACEHOLDER_CONTACT = re.compile(r"example\.(com|org)|^0{3}[\-. ]?0{3}|your\.|yourname", re.IGNORECASE)


def contact_details(signature: str, resume_text: str = "") -> dict:
    """
    Name, email, phone and links (portfolio, GitHub, website) from the signature, keeping its labels
    ("Portfolio: https://..."). Anything the signature lacks is taken from the resume's header (its
    first lines), so each profile uses its own resume's email. Template placeholders are ignored.
    The LinkedIn profile link is skipped: the message is already on LinkedIn.
    """
    out = _parse_contact_lines(signature or "")
    if resume_text:
        head = _parse_contact_lines("\n".join(
            part.strip() for line in resume_text.splitlines()[:6] for part in re.split(r"\s[|•·]\s", line)))
        for key in ("email", "phone"):
            out[key] = out[key] or head[key]
        known = {u.lower() for _l, u in out["links"]}
        out["links"] += [(lab, u) for lab, u in head["links"] if u.lower() not in known]
        out["name"] = out["name"] or head["name"].title()
    links = out["links"]
    github = next((u for lab, u in links if "github" in (lab + u).lower()), "")
    website = next((u for lab, u in links if re.search(r"portfolio|website|site|web", lab, re.I)), "") or next(
        (u for lab, u in links if "github" not in (lab + u).lower()), "")
    out["github"] = github
    out["website"] = website
    return out


def _parse_contact_lines(text: str) -> dict:
    out = {"name": "", "email": "", "phone": "", "links": []}  # links: [(label, url)]
    for raw in text.splitlines():
        line = raw.strip()
        if not line or _SIGNOFF.match(line):
            continue
        m = _LABEL.match(line)
        label, value = (m.group(1).strip(), m.group(2).strip()) if m else ("", line)
        emails = extract_emails_regex(value)
        if emails:
            if not out["email"] and not _PLACEHOLDER_CONTACT.search(emails[0]):
                out["email"] = emails[0]
            continue
        link = _LINK.search(value)
        if link and (label or link.group(0) == value or value.startswith(("http", "www"))) \
                and not re.fullmatch(r"\d[\d.]*", link.group(0)):
            url = link.group(0).rstrip(".,;)")
            if "linkedin.com" not in url.lower() and not _PLACEHOLDER_CONTACT.search(url):
                out["links"].append((label or "Website", url))
            continue
        phone = _PHONE.search(value)
        if phone and (not label or "phone" in label.lower() or "mobile" in label.lower() or "cell" in label.lower()):
            if not out["phone"] and not _PLACEHOLDER_CONTACT.search(phone.group(1)):
                out["phone"] = phone.group(1).strip()
            continue
        if (not out["name"] and not label and len(line.split()) <= 5 and not re.search(r"\d|@", line)
                and not re.match(r"your\b", line, re.IGNORECASE)):
            out["name"] = line
    return out


def _short_url(url: str) -> str:
    return re.sub(r"^https?://(www\.)?", "", url).rstrip("/")


def render_signoff(template: str, details: dict) -> str:
    """Fill {website} {email} {phone} {github} {name}; drop any sentence / ', and' / ' | ' part whose value is missing."""
    values = {
        "website": _short_url(details.get("website", "")), "email": details.get("email", ""),
        "phone": details.get("phone", ""), "github": _short_url(details.get("github", "")),
        "name": details.get("name", ""),
    }
    pieces = re.split(r"((?<=[.!?])\s+|,\s+and\s+|\s+\|\s+|\n)", template or "")
    kept: list[str] = []
    for i in range(0, len(pieces), 2):
        part = pieces[i]
        names = re.findall(r"\{(\w+)\}", part)
        if any(not values.get(n) for n in names):
            continue
        sep = pieces[i + 1] if i + 1 < len(pieces) else ""
        kept.append(part.format(**{n: values[n] for n in names}) if names else part)
        kept.append(sep)
    text = "".join(kept).strip()
    text = re.sub(r"(,\s+and|\s+\|)\s*$", "", text)  # a separator left dangling at the end
    if re.match(r"(and|\|)\s", text):
        text = text.split(" ", 1)[1]
    # ", and you can reach me" with nothing before it: make it a sentence again (not an address or link).
    first = text.split(" ", 1)[0] if text else ""
    if text and not re.search(r"[@./]", first):
        text = text[:1].upper() + text[1:]
    return text.strip()


def contact_block(details: dict, *, phone: bool, links: bool = True, sep: str = " | ") -> str:
    """'Email: a@b.com | Phone: ... | Portfolio: https://...' with only the parts that exist."""
    parts = []
    if details.get("email"):
        parts.append(f"Email: {details['email']}")
    if phone and details.get("phone"):
        parts.append(f"Phone: {details['phone']}")
    if links:
        parts.extend(f"{label}: {url}" for label, url in details.get("links", []))
    return sep.join(parts)


def add_contact_details(messages: dict, details: dict, info: dict, config: dict, limits: dict) -> dict:
    """
    Append the signature's contact details where they help, in code so they are always exact:
    - DM: name + email, phone and links (private, so the full set)
    - comment on a hiring post: email and links only (comments are public: no phone)
    - connection note: email only, and only when it still fits the limit
    Anything the model already wrote is not repeated.
    """
    out = dict(messages)

    def _missing(text: str, value: str) -> bool:
        return bool(value) and value.lower() not in text.lower()

    if KIND_DM in out and config.get("linkedin_contact_in_dm", True):
        d = dict(details)
        d["links"] = [(lab, u) for lab, u in d.get("links", []) if _missing(out[KIND_DM], u)]
        if not _missing(out[KIND_DM], d.get("email", "")):
            d["email"] = ""
        if not _missing(out[KIND_DM], d.get("phone", "")):
            d["phone"] = ""
        block = contact_block(d, phone=True, sep="\n")
        name = details.get("name", "")
        tail = "\n".join(x for x in (name if _missing(out[KIND_DM], name) else "", block) if x)
        if tail:
            room = limits[KIND_DM] - len(tail) - 2
            out[KIND_DM] = f"{fit_to_limit(out[KIND_DM], max(room, 80))}\n\n{tail}"
    if KIND_COMMENT in out and info.get("is_hiring") and config.get("linkedin_contact_in_comment", True):
        d = dict(details, phone="")  # comments are public: never the phone number
        for key in ("email", "website", "github"):
            if d.get(key) and _short_url(d[key]).lower() in out[KIND_COMMENT].lower():
                d[key] = ""
        if info.get("has_email"):
            template = config.get("linkedin_comment_signoff") or DEFAULT_COMMENT_SIGNOFF
        else:
            template = config.get("linkedin_comment_signoff_short") or DEFAULT_COMMENT_SIGNOFF_SHORT
        tail = render_signoff(template, d)
        if tail:
            body = out[KIND_COMMENT].rstrip()
            joiner = "\n" if "|" in tail or tail.lower().startswith(("portfolio", "email")) else " "
            out[KIND_COMMENT] = fit_to_limit(body, limits[KIND_COMMENT] - len(tail) - 1) + joiner + tail
    if KIND_NOTE in out and config.get("linkedin_contact_in_note", True) and _missing(out[KIND_NOTE], details.get("email", "")):
        extra = f" {details['email']}"
        if len(out[KIND_NOTE]) + len(extra) <= limits[KIND_NOTE]:
            out[KIND_NOTE] += extra
    return out


# ---------- Years-of-experience lock (the resume is the only source of truth) ----------

# "10+ years of", "8 yrs in", "12 years' experience", "5 years building": a claim about the person.
# Durations ("12 month contract", "a 2-year contract") don't match.
_YEARS_CLAIM = re.compile(
    r"(?<![\d.])(?:over\s+|more than\s+|nearly\s+|almost\s+|about\s+|around\s+)?(\d{1,2}(?:\.\d{1,2})?)\s*\+?\s*(?:years?|yrs?)(?:['’]s?)?"
    r"(?=\s+(?:of|in|with|across|building|working|developing|designing|delivering|leading|hands[\s-]on|"
    r"professional|industry|total|experience|as|on|doing)\b)",
    re.IGNORECASE,
)
_EXPERIENCE_OF = re.compile(
    r"\bexperience\s+of\s+(?:over\s+|more than\s+)?(\d{1,2}(?:\.\d{1,2})?)\s*\+?\s*(?:years?|yrs?)\b", re.IGNORECASE)
# "Experience: 10+ Years", "8+ years of experience", "minimum 6 years": what the JD asks for.
_JD_YEARS = re.compile(
    r"(?:experience\W{0,3}(?:required|level)?\W{0,3}|minimum\s+(?:of\s+)?|at least\s+)?(\d{1,2})\s*\+?\s*(?:years?|yrs?)",
    re.IGNORECASE,
)


def jd_years_required(text: str) -> int | None:
    """Most years of experience the post asks for (ignores durations like '12 month' / '2-year contract')."""
    found = []
    for m in _JD_YEARS.finditer(text or ""):
        after = (text or "")[m.end(): m.end() + 30].lower()
        if re.match(r"\W*(contract|project|assignment|duration|term)\b", after):
            continue
        n = int(m.group(1))
        if 1 <= n <= 30:
            found.append(n)
    return max(found) if found else None


def lock_years(text: str, true_years: str | None) -> str:
    """
    Every years-of-experience claim says exactly what the resume says ("9+"), whatever the JD asks
    for or the model guessed. With no figure on the resume, the number is dropped
    ("10 years of experience with Java" -> "experience with Java").
    """
    if not text:
        return text
    if true_years:
        unit = "year" if true_years.rstrip("+") == "1" else "years"
        text = _EXPERIENCE_OF.sub(f"experience of {true_years} {unit}", text)
        return _YEARS_CLAIM.sub(
            lambda m: f"{true_years} {unit}" + ("'" if re.search(r"['’]", m.group(0)) else ""), text)
    text = _EXPERIENCE_OF.sub("experience", text)
    text = re.sub(_YEARS_CLAIM.pattern + r"\s+of\s+", "", text, flags=re.IGNORECASE)
    text = _YEARS_CLAIM.sub("experience", text)
    return re.sub(r"\bexperience\s+experience\b", "experience", text)


def limits_from_config(config: dict) -> dict:
    def _int(key: str, default: int, lo: int, hi: int) -> int:
        try:
            return max(lo, min(hi, int(config.get(key) or default)))
        except (TypeError, ValueError):
            return default

    return {
        KIND_COMMENT: COMMENT_MAX,
        KIND_DM: _int("linkedin_dm_max_chars", DM_MAX_DEFAULT, 200, 8000),
        KIND_NOTE: _int("linkedin_note_max_chars", NOTE_MAX_DEFAULT, 100, 300),
    }


def clean_message(text: str, allowed_text: str) -> str:
    """Strip markdown, placeholders, em dashes, and any email or link that was not in `allowed_text`."""
    t = str(text or "").replace("\r\n", "\n").strip().strip('"').strip()
    t = re.sub(r"\*\*?|__|^#+\s*", "", t, flags=re.MULTILINE)
    t = re.sub(r"^\s*subject:.*\n+", "", t, flags=re.IGNORECASE)
    t = _PLACEHOLDER.sub("", t)
    t = re.sub(r"^(Hi|Hello|Hey),?\s*,", r"\1,", t, flags=re.IGNORECASE)
    t = re.sub(r"^(Hi|Hello|Hey)\s+,", r"\1,", t, flags=re.IGNORECASE)
    t = _DASHES.sub(", ", t)
    allowed = (allowed_text or "").lower()
    bad = [a for a in extract_emails_regex(t) if a.lower() not in allowed]
    bad += [u for u in _URL.findall(t) if u.rstrip(".,)").lower() not in allowed]
    if bad:
        # Drop the whole sentence that carries an invented address or link, not just the address.
        pieces = re.split(r"((?<=[.!?])[ \t]+|\n)", t)  # sentences with their separators kept
        out = []
        for i in range(0, len(pieces), 2):
            if not any(b in pieces[i] for b in bad):
                out.append(pieces[i] + (pieces[i + 1] if i + 1 < len(pieces) else ""))
        t = "".join(out)
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r" ([,.!?])", r"\1", t)
    t = re.sub(r",\s*,", ",", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def fit_to_limit(text: str, limit: int) -> str:
    """Cut at the last full sentence (or word) that fits, never mid-word."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "), cut.rfind("\n"))
    if end >= limit * 0.4:
        return cut[: end + 1].strip()
    return cut[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"


_VERDICT_ORDER = ("good", "try", "reach", "skip")
_VERDICT_WORDS = (
    ("skip", r"\bskip\b|not worth|wouldn'?t apply|poor fit|not a fit"),
    ("reach", r"\breach\b|long shot|stretch"),
    ("try", r"worth a (?:try|shot)|could work|partial|decent"),
    ("good", r"good fit|fits you well|strong (?:fit|match)|great fit|close match"),
)


def _settle_verdict(raw: str, assessment: str, true_years: str | None, jd_years: int | None) -> str:
    """The model's verdict (or one read from its wording), never better than the years gap allows."""
    verdict = raw.strip().lower()
    if verdict not in _VERDICT_ORDER:
        verdict = next((v for v, pat in _VERDICT_WORDS if re.search(pat, assessment or "", re.I)), "")
    if true_years and jd_years:
        have = float(re.sub(r"[^\d.]", "", true_years) or 0)
        gap = jd_years - have
        cap = "reach" if gap > 2 else "try" if gap > 0 else "good"
        if not verdict or _VERDICT_ORDER.index(verdict) < _VERDICT_ORDER.index(cap):
            verdict = cap
    return verdict


def generate_linkedin_messages(
    config: dict,
    source_text: str,
    resume_text: str = "",
    kinds: list[str] | None = None,
    extra_note: str = "",
    signature: str = "",
    engagement: str = "",
    log_fn=None,
) -> dict:
    """
    Write the requested LinkedIn messages in one AI call.
    Returns {"messages": {kind: text}, "poster_name": str, "info": analyze_text(...), "provider": str, "model": str}.
    """
    from medhai_app.ai import call_universal_ai_with_failover  # avoid an import cycle at load time

    from medhai_app.resume import detect_resume_true_years

    from medhai_app.discovery.skills import extract_skills

    info = analyze_text(source_text)
    true_years = detect_resume_true_years(resume_text or "")
    jd_years = jd_years_required(source_text) if info["is_hiring"] else None
    jd_skills = extract_skills(source_text) if info["is_hiring"] else set()
    resume_skills = extract_skills(resume_text or "")
    have, lacking = sorted(jd_skills & resume_skills), sorted(jd_skills - resume_skills)
    about_me = str(config.get("linkedin_about_me") or "").strip()
    kinds = [k for k in (kinds or info["suggested"]) if k in KINDS] or info["suggested"]
    limits = limits_from_config(config)
    style = (config.get("linkedin_instructions") or DEFAULT_LINKEDIN_INSTRUCTION).strip()

    wanted = "\n".join(
        f'- "{k}": {KIND_LABELS[k]}, at most {limits[k]} characters including spaces' for k in kinds
    )
    facts = []
    if true_years:
        facts.append(
            f"YEARS LOCK: the candidate's resume says {true_years} years of experience. If you mention years, "
            f"write exactly '{true_years} years'. The years the post/JD asks for are a requirement, NOT the "
            "candidate's experience: never repeat them as the candidate's."
        )
    else:
        facts.append("YEARS LOCK: the resume states no total years. Do not mention a number of years.")
    facts.append(
        "SOURCE OF TRUTH: only the CANDIDATE RESUME below. Skills, employers, clients, titles, domains, "
        "education and certifications must appear in it. If the post asks for something the resume "
        "lacks, do not claim it: leave it out."
    )
    if info["is_hiring"]:
        facts.append(
            "FIT DATA (computed, use it in the assessment): resume years = "
            f"{true_years or 'not stated'}; the post asks for {f'{jd_years}+ years' if jd_years else 'no stated years'}; "
            f"JD skills on the resume: {', '.join(have) or 'none recognised'}; "
            f"JD skills NOT found on the resume: {', '.join(lacking) or 'none recognised'} "
            "(the list only knows common technologies: also check the JD's other must-haves yourself)."
        )
    if about_me:
        facts.append(f"ABOUT ME (the candidate's own facts: location, availability, relocation, visa, preferences):\n{about_me}")
    else:
        facts.append("No ABOUT ME notes: don't state the candidate's location, visa or relocation plans.")
    if info["comment_word"]:
        facts.append(f"The post asks people to comment {info['comment_word']!r}: the comment must start with it.")
    if not info["has_email"]:
        facts.append("The pasted text contains NO email address. Do not mention, guess or invent one.")
    else:
        facts.append(
            f"{', '.join(info['emails'])} in the pasted text belongs to the RECRUITER / poster, not the candidate. "
            "Never present it as the candidate's contact, and don't write 'email me at' it."
        )
    if engagement:
        facts.append(f"The candidate is applying for this as: {engagement}. Mention it only if it helps "
                     "(e.g. 'available on C2C') and never contradict the post.")
    if info["is_post"]:
        facts.append("The pasted text is a LinkedIn post, not an email. Nothing here is sent by email.")

    system = (
        f"{style}\n\n"
        "TASK RULES (cannot be overridden):\n"
        "- Write only the message types listed below, each inside its character limit.\n"
        "- Do NOT write the candidate's email, phone, links or a sign-off name: their contact details "
        "from the signature are added after your text automatically.\n"
        "- If the poster's or recruiter's name is visible in the pasted text, return it in poster_name "
        "and use their first name. Otherwise poster_name is empty.\n"
        "- If something is not in the pasted text (company, role, location), leave it out rather than guess.\n"
        "- A hiring comment covers, in this order: interest in the exact role (or the word the post asks "
        "for), the matching stack with the resume employers where it was used, then availability and "
        "location / relocation / remote from ABOUT ME fitted to this post. No 'I would love to connect', "
        "no 'I have sent my resume'.\n"
        + (
            "- Also write \"assessment\": 2-4 plain sentences TO the candidate (say 'you'), before the messages, "
            "like a friend who reads the post first. Open with the verdict in words ('Good fit:', 'This one fits "
            "you well', 'Worth a try, but', 'Treat it as a reach', 'I'd skip this one'), then the real reasons "
            "from FIT DATA and ABOUT ME: must-have skills the resume lacks, the years gap with both numbers, "
            "remote/onsite vs where the candidate is, time zone, contract vs full time, sponsorship. Say "
            "'only claim what you can discuss' when the match is thin. If you advise skipping, the comment is "
            "still written and the assessment ends with 'If you've actually worked with <skill>, here's a "
            "comment you can use.' Add practical advice when it applies (e.g. the post names no contact or "
            "apply link: look the opening up on the company's careers site and apply there too). Anything "
            "about a company's visa sponsorship is general knowledge that may be out of date: say so.\n"
            "- And \"verdict\": one of good, try, reach, skip. When the post asks for more years than the resume "
            "has, it is not 'good': 1-2 years short is 'try', more is 'reach'. A missing core must-have is 'skip'.\n"
            if info["is_hiring"] else ""
        )
        + "Return only JSON: {\"poster_name\": \"...\", \"role\": \"...\", \"company\": \"...\", "
        + ("\"verdict\": \"...\", \"assessment\": \"...\", " if info["is_hiring"] else "")
        + ", ".join(f'"{k}": "..."' for k in kinds)
        + "}"
    )
    user = (
        f"WHAT TO WRITE:\n{wanted}\n\n"
        + ("FACTS:\n" + "\n".join(f"- {f}" for f in facts) + "\n\n" if facts else "")
        + (f"EXTRA INSTRUCTION FROM THE CANDIDATE FOR THIS ONE:\n{extra_note.strip()}\n\n" if extra_note.strip() else "")
        + f"PASTED TEXT ({info['kind_label']}):\n{source_text.strip()[:9000]}\n\n"
        + f"CANDIDATE RESUME:\n{(resume_text or '(not provided)')[:6000]}\n\n"
        + (f"CANDIDATE SIGNATURE / CONTACT:\n{signature.strip()}\n" if signature.strip() else "")
    )

    # Only the candidate's own details may appear: an address or link from the pasted text is the
    # recruiter's / poster's, and a sentence presenting it is dropped (see clean_message).
    allowed = f"{resume_text}\n{signature}"
    data, provider, model = call_universal_ai_with_failover(
        config=config, contents=user, system_instruction=system, temperature=0.4, log_fn=log_fn
    )
    messages = {k: clean_message(data.get(k, ""), allowed) for k in kinds}

    # One focused retry for anything over its limit, then a clean cut as the last resort.
    too_long = [k for k in kinds if len(messages[k]) > limits[k]]
    if too_long:
        try:
            fix, _p, _m = call_universal_ai_with_failover(
                config=config,
                contents="\n\n".join(
                    f'"{k}" ({len(messages[k])} characters, limit {limits[k]}):\n{messages[k]}' for k in too_long
                ),
                system_instruction=(
                    "Shorten each message to fit its character limit. Keep the meaning, names and facts; "
                    "drop filler first. Return only JSON with the same keys: "
                    + ", ".join(f'"{k}"' for k in too_long)
                ),
                temperature=0.2,
                log_fn=log_fn,
            )
            for k in too_long:
                if fix.get(k):
                    messages[k] = clean_message(fix[k], allowed)
        except Exception as exc:
            if log_fn:
                log_fn(f"  ⚠️ Could not shorten LinkedIn text: {exc}")
    for k in kinds:
        messages[k] = fit_to_limit(lock_years(messages[k], true_years), limits[k])
    messages = add_contact_details(messages, contact_details(signature, resume_text), info, config, limits)
    # The assessment compares both figures ("asks for 8+ vs your 4.5"), so it is not years-locked.
    assessment = clean_message(str(data.get("assessment") or ""), allowed)
    verdict = _settle_verdict(str(data.get("verdict") or ""), assessment, true_years, jd_years)

    return {
        "messages": messages,
        "poster_name": str(data.get("poster_name") or "").strip(),
        "role": str(data.get("role") or "").strip(),
        "company": str(data.get("company") or "").strip(),
        "info": info,
        "resume_years": true_years or "",
        "jd_years": jd_years,
        "skills_have": have,
        "skills_missing": lacking,
        "assessment": assessment if info["is_hiring"] else "",
        "verdict": verdict if info["is_hiring"] else "",
        "provider": provider,
        "model": model,
    }
