"""Small text and parsing helpers shared across MedhAI."""

from __future__ import annotations

import re


_OBFUSCATED_AT = re.compile(r"\s*(?:\[\s*at\s*\]|\(\s*at\s*\)|\{\s*at\s*\}|\s+at\s+)\s*", re.IGNORECASE)
_OBFUSCATED_DOT = re.compile(r"\s*(?:\[\s*dot\s*\]|\(\s*dot\s*\)|\{\s*dot\s*\}|\s+dot\s+)\s*", re.IGNORECASE)
_OBFUSCATED_EMAIL = re.compile(
    r"\b[a-zA-Z0-9._%+\-]+(?:\s*(?:\[\s*at\s*\]|\(\s*at\s*\)|\{\s*at\s*\}))\s*[a-zA-Z0-9\-]+"
    r"(?:(?:\s*(?:\[\s*dot\s*\]|\(\s*dot\s*\)|\{\s*dot\s*\}|\s+dot\s+)\s*|\.)[a-zA-Z0-9\-]+)+",
    re.IGNORECASE,
)


def _deobfuscate_emails(text: str) -> str:
    """Turn 'jane [at] acme [dot] com' / 'jane(at)acme.com' (common in LinkedIn posts) into real addresses."""
    def _fix(m: re.Match) -> str:
        s = _OBFUSCATED_AT.sub("@", m.group(0), count=1)
        return _OBFUSCATED_DOT.sub(".", s)
    return _OBFUSCATED_EMAIL.sub(_fix, text or "")


def extract_emails_regex(text: str, sender_email: str = "") -> list[str]:
    """Extract all valid email addresses from raw JD text using regex (obfuscated forms included)."""
    pattern = r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}"
    found = re.findall(pattern, _deobfuscate_emails(text or ""))
    seen = set()
    unique = []
    for email_addr in found:
        cleaned = email_addr.strip(".,;:()[]<>\"'")
        if cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            unique.append(cleaned)

    if len(unique) > 1 and sender_email:
        sender_lower = sender_email.strip().lower()
        others = [e for e in unique if e.lower() != sender_lower]
        self_matches = [e for e in unique if e.lower() == sender_lower]
        return others + self_matches

    return unique


# Mailboxes in a JD that are not a recruiter: a resume must never be sent to them.
_NON_CONTACT = re.compile(
    r"^(no-?reply|do-?not-?reply|privacy|gdpr|accommodat|accessib|unsubscribe|abuse|webmaster|postmaster)|"
    r"^(legal|security|support|help|helpdesk|press|media|investors?|investor-?relations|compliance|eeo|ada)"
    r"([._+\-].*)?@|@(.*\.)?(example\.(com|org)|sentry\.io|wixpress\.com)$",
    re.IGNORECASE,
)


def is_recruiter_address(addr: str) -> bool:
    return bool(addr) and not _NON_CONTACT.search(addr.strip())


def recruiter_emails(text: str, own_addresses=()) -> list[str]:
    """Addresses in a JD you can send a resume to: not your own, and not accommodation / no-reply mailboxes."""
    own = {str(a).strip().lower() for a in own_addresses if a}
    return [e for e in extract_emails_regex(text) if e.lower() not in own and is_recruiter_address(e)]


def split_batch_jds(raw_text: str) -> list[str]:
    """Split a text box into multiple JDs if separated by `===`."""
    text = raw_text.strip()
    if not text:
        return []
    parts = re.split(r"^\s*={3,}\s*$", text, flags=re.MULTILINE)
    return [p.strip() for p in parts if p.strip()]


def _is_gmail_address(addr: str) -> bool:
    return "".join(str(addr or "").split()).lower().endswith(("@gmail.com", "@googlemail.com"))


def _safe_int(raw, default: int) -> int:
    try:
        return int(float(str(raw).strip()))
    except (TypeError, ValueError):
        return default


def _safe_float(raw, default: float) -> float:
    try:
        return float(str(raw).strip())
    except (TypeError, ValueError):
        return default
