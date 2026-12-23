"""Data model shared by every job source."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone


def norm_text(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


@dataclass
class Job:
    """One job posting, normalised from any source."""

    source: str  # e.g. "Greenhouse", "Remotive", "Inbox"
    title: str
    company: str = ""
    location: str = ""
    remote: bool = False
    employment: str = ""  # raw employment label reported by the source
    posted: datetime | None = None  # timezone-aware (UTC) when known
    url: str = ""  # human-readable posting page
    apply_url: str = ""
    description: str = ""  # plain text
    salary: str = ""
    external_id: str = ""
    contact: str = ""  # best recruiter email found (if any)
    emails: list[str] = field(default_factory=list)

    # Computed by the engine after fetching
    job_type: str = ""  # "Contract (C2C)", "Contract", "Full-time", "Part-time", "Internship" or ""
    match: int | None = None  # % of the JD's recognised skills that appear in your resume
    matched_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)
    title_hit: bool = False  # a keyword is in the title (not only in the description)
    keyword_hits: int = 0  # how often your keywords appear in the JD
    relevance: int = 0  # 0-100 ranking score (engine.relevance_score)
    # Read from the JD by eligibility.analyze_job
    sponsorship: str = ""  # "No", "Yes" or "" (not stated)
    citizenship: str = ""  # "US citizen", "US citizen / GC" or ""
    clearance: str = ""  # "TS/SCI", "Secret", "Public Trust", "Clearance", "... (preferred)" or ""
    eligibility_notes: list[str] = field(default_factory=list)  # the sentences behind the three flags
    auth_blocked: dict[str, str] = field(default_factory=dict)  # work-authorization status -> why the JD rules it out
    auth_welcome: list[str] = field(default_factory=list)  # statuses the JD explicitly accepts
    c2c: str = ""  # "No" (W2 only / no third parties), "Yes" (C2C mentioned as OK) or ""
    everify: bool = False  # employer says it uses E-Verify (needed for STEM OPT)
    # Set by quality.assess_job: why the posting looks like spam, a scam or a ghost job
    quality_flags: dict[str, str] = field(default_factory=dict)  # flag -> evidence
    work_mode: str = ""  # "Remote", "Hybrid", "On-site" or ""
    seniority: str = ""
    years_min: int | None = None  # most years of experience the JD asks for
    pay_min: int | None = None  # lowest annual pay stated (USD)
    origin: str = ""  # the search source that returned it (Source report label)
    link_kind: str = ""  # links.LINK_*: where the apply link goes (company site, job board, sign-up site)
    other_links: list = field(default_factory=list)  # [[label, url], ...] other places to apply, best first
    is_new: bool = False
    applied: bool = False
    dismissed: bool = False

    @property
    def is_snippet(self) -> bool:
        """Only a short preview of the JD (Jooble, Adzuna, ...): skills, visa and pay can't be judged from it."""
        desc = self.description or ""
        return len(desc) < 700 or "shows a snippet" in desc or "shows a short snippet" in desc

    @property
    def uid(self) -> str:
        """Stable identity used to remember seen / dismissed jobs."""
        ident = self.external_id or self.url or f"{self.company}|{self.title}|{self.location}"
        return f"{self.source.lower()}:{ident}"

    @property
    def dedup_key(self) -> str:
        """The same opening is often listed on several boards; this key groups those copies."""
        loc = norm_text(self.location).split(" ")[0] if self.location else ""
        return f"{norm_text(self.company)}|{norm_text(self.title)}|{loc}"

    def age_days(self, now: datetime | None = None) -> float | None:
        if not self.posted:
            return None
        now = now or datetime.now(timezone.utc)
        return max(0.0, (now - self.posted).total_seconds() / 86400.0)

    def posted_label(self) -> str:
        days = self.age_days()
        if days is None:
            return "—"
        if (self.posted.hour, self.posted.minute, self.posted.second) == (0, 0, 0):
            # Date-only value: label by calendar day rather than hours since midnight UTC.
            days = max(0, (datetime.now().date() - self.posted.date()).days)
        if days < 1:
            return "Today"
        if days < 2:
            return "Yesterday"
        if days < 30:
            return f"{int(days)}d ago"
        return self.posted.strftime("%Y-%m-%d")

    def to_dict(self) -> dict:
        d = asdict(self)
        d["posted"] = self.posted.isoformat() if self.posted else None
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Job":
        d = dict(d)
        posted = d.get("posted")
        try:
            d["posted"] = datetime.fromisoformat(posted) if posted else None
        except (TypeError, ValueError):
            d["posted"] = None
        known = cls.__dataclass_fields__.keys()
        return cls(**{k: v for k, v in d.items() if k in known})
