"""
Find job descriptions that recruiters emailed you (the usual C2C workflow).

Reads your inbox over IMAP with the same app password MedhAI uses for SMTP. The mailbox
is opened read-only and messages are fetched with BODY.PEEK, so nothing is marked read,
moved or deleted. Nothing is sent anywhere: matching happens on your computer.
"""

from __future__ import annotations

import email
import email.policy
import imaplib
import re
import ssl
import threading
from datetime import datetime, timedelta, timezone
from email.utils import getaddresses, parseaddr

from medhai_app.discovery.http import Cancelled
from medhai_app.discovery.models import Job
from medhai_app.discovery.textclean import html_to_text, parse_date

IMAP_TIMEOUT_SECONDS = 30
FETCH_BATCH = 25

# Words that show up in recruiter JD emails. A message needs several to count as a JD.
_JD_SIGNALS = (
    "job description", "requirement", "responsibilit", "qualification", "must have", "required skills",
    "position", "role", "duration", "rate", "c2c", "corp to corp", "w2", "1099", "contract",
    "visa", "h1b", "gc", "location", "onsite", "on-site", "hybrid", "remote", "experience",
    "years", "skills", "client", "interview", "submission", "resume",
)
_BLOCKED_SENDER_PARTS = (
    "noreply", "no-reply", "donotreply", "do-not-reply", "notifications", "notification@", "mailer-daemon",
    "postmaster", "alerts@", "jobalerts", "newsletter",
)
_BLOCKED_DOMAINS = (
    "linkedin.com", "indeed.com", "glassdoor.com", "ziprecruiter.com", "monster.com", "dice.com",
    "google.com", "facebookmail.com", "github.com", "medium.com", "substack.com",
)
_FIELD_RE = {
    "location": re.compile(r"^\s*(?:job\s+)?location\s*[:\-–]\s*(.+)$", re.IGNORECASE | re.MULTILINE),
    "rate": re.compile(r"^\s*(?:pay\s+)?rate\s*[:\-–]\s*(.+)$", re.IGNORECASE | re.MULTILINE),
    "title": re.compile(r"^\s*(?:job\s+title|position|role|title)\s*[:\-–]\s*(.+)$", re.IGNORECASE | re.MULTILINE),
    "client": re.compile(r"^\s*client\s*[:\-–]\s*(.+)$", re.IGNORECASE | re.MULTILINE),
}


def imap_host_for(address: str, smtp_host: str = "") -> str:
    domain = address.rsplit("@", 1)[-1].lower() if "@" in address else ""
    if domain in ("gmail.com", "googlemail.com") or "gmail" in smtp_host:
        return "imap.gmail.com"
    if domain in ("outlook.com", "hotmail.com", "live.com", "msn.com") or "office365" in smtp_host or "outlook" in smtp_host:
        return "outlook.office365.com"
    if domain.startswith("yahoo.") or "yahoo" in smtp_host:
        return "imap.mail.yahoo.com"
    if domain in ("icloud.com", "me.com", "mac.com") or "mail.me.com" in smtp_host:
        return "imap.mail.me.com"
    if domain.startswith("zoho") or "zoho" in smtp_host:
        return "imap.zoho.com"
    if smtp_host.startswith("smtp."):
        return "imap." + smtp_host[5:]
    return smtp_host or ("imap." + domain if domain else "")


def _body_text(msg) -> str:
    plain, html_part = None, None
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.get_content_maintype() == "multipart" or part.get_filename():
            continue
        ctype = part.get_content_type()
        try:
            content = part.get_content()
        except Exception:
            payload = part.get_payload(decode=True) or b""
            content = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        if ctype == "text/plain" and plain is None:
            plain = content
        elif ctype == "text/html" and html_part is None:
            html_part = content
    if plain and plain.strip():
        return plain.replace("\r\n", "\n").strip()
    return html_to_text(html_part or "")


def _strip_quoted(text: str) -> str:
    """Drop quoted reply history so old JDs in a thread are not counted twice."""
    cut = re.search(r"^\s*(On .+ wrote:|-{2,}\s*Original Message\s*-{2,}|From:\s.+\nSent:\s)", text, re.MULTILINE)
    return text[: cut.start()].strip() if cut and cut.start() > 200 else text


def looks_like_jd(subject: str, body: str) -> bool:
    hay = f"{subject}\n{body[:6000]}".lower()
    hits = sum(1 for s in _JD_SIGNALS if s in hay)
    return hits >= 4 and len(body) >= 200


def _sender_blocked(addr: str) -> bool:
    a = addr.lower()
    return any(p in a for p in _BLOCKED_SENDER_PARTS) or any(a.endswith("@" + d) or a.endswith("." + d) for d in _BLOCKED_DOMAINS)


def _clean_subject(subject: str) -> str:
    s = re.sub(r"^\s*((fw|fwd)\s*:\s*)+", "", subject or "", flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", s).strip() or "(no subject)"


def message_to_job(raw: bytes, own_addresses: set[str]) -> Job | None:
    """Turn one RFC 822 message into a Job if it looks like a recruiter JD."""
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    subject = str(msg.get("Subject", "") or "")
    if re.match(r"^\s*re\s*:", subject, re.IGNORECASE):
        return None  # replies to your own applications are not new JDs
    from_name, from_addr = parseaddr(str(msg.get("From", "") or ""))
    from_addr = from_addr.lower()
    if not from_addr or from_addr in own_addresses or _sender_blocked(from_addr):
        return None
    body = _strip_quoted(_body_text(msg))
    if not looks_like_jd(subject, body):
        return None

    reply_to = [a.lower() for _n, a in getaddresses([str(msg.get("Reply-To", "") or "")]) if a]
    contact = next((a for a in reply_to if a not in own_addresses), from_addr)
    fields = {k: (m.group(1).strip()[:120] if (m := pat.search(body)) else "") for k, pat in _FIELD_RE.items()}
    domain = from_addr.rsplit("@", 1)[-1]
    company = fields["client"] or (from_name.split(" - ")[-1].strip() if " - " in from_name else "") or domain
    title = fields["title"] or _clean_subject(subject)
    loc = fields["location"]
    msg_id = str(msg.get("Message-ID", "") or "").strip()
    return Job(
        source="Inbox", title=title[:160], company=company, location=loc,
        remote="remote" in loc.lower() or "remote" in subject.lower(),
        posted=parse_date(str(msg.get("Date", "") or "")),
        description=f"Subject: {_clean_subject(subject)}\nFrom: {from_name} <{from_addr}>\n\n{body}",
        salary=fields["rate"], contact=contact, external_id=msg_id or f"{from_addr}|{subject}",
    )


def fetch_inbox_jobs(
    address: str,
    password: str,
    *,
    smtp_host: str = "",
    days: int = 7,
    max_messages: int = 200,
    own_addresses: set[str] | None = None,
    cancel: threading.Event | None = None,
    allow_insecure_tls: bool = False,
) -> list[Job]:
    host = imap_host_for(address, smtp_host)
    if not host:
        raise ValueError(f"Could not work out the IMAP server for {address}")
    own = {a.lower() for a in (own_addresses or set())} | {address.lower()}
    ctx = ssl.create_default_context()
    if allow_insecure_tls:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    conn = imaplib.IMAP4_SSL(host, 993, ssl_context=ctx, timeout=IMAP_TIMEOUT_SECONDS)
    jobs: list[Job] = []
    try:
        try:
            conn.login(address, password)
        except imaplib.IMAP4.error as exc:
            raise PermissionError(
                f"IMAP login failed for {address} ({host}). Check the app password and that IMAP is enabled "
                f"for this mailbox. Details: {exc}"
            ) from exc
        status, _ = conn.select("INBOX", readonly=True)
        if status != "OK":
            raise RuntimeError(f"Could not open INBOX for {address}")
        since = (datetime.now(timezone.utc) - timedelta(days=max(1, days))).strftime("%d-%b-%Y")
        status, data = conn.search(None, f"(SINCE {since})")
        ids = (data[0] or b"").split() if status == "OK" and data else []
        ids = ids[-max_messages:][::-1]  # newest first
        for i in range(0, len(ids), FETCH_BATCH):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            chunk = b",".join(ids[i : i + FETCH_BATCH]).decode()
            status, parts = conn.fetch(chunk, "(BODY.PEEK[])")
            if status != "OK":
                continue
            for part in parts:
                if isinstance(part, tuple) and len(part) >= 2:
                    try:
                        job = message_to_job(part[1], own)
                    except Exception:
                        job = None
                    if job:
                        jobs.append(job)
    finally:
        try:
            conn.logout()
        except Exception:
            pass
    return jobs
