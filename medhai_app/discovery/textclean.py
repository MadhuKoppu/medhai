"""HTML-to-text conversion and date parsing helpers for job sources."""

from __future__ import annotations

import html
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser

_BLOCK_TAGS = {
    "p", "div", "br", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "table", "tr",
    "section", "article", "header", "footer", "blockquote", "pre", "hr",
}


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "li":
            self.parts.append("\n- ")
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)
        elif tag in _BLOCK_TAGS or tag == "li":
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(raw: str | None) -> str:
    """Convert (possibly double-escaped) HTML into readable plain text."""
    if not raw:
        return ""
    text = str(raw)
    # Some APIs (Greenhouse, Arbeitnow) return HTML that is itself entity-escaped.
    if "&lt;" in text and "<" not in text[:200]:
        text = html.unescape(text)
    if "<" not in text:
        return _tidy(html.unescape(text))
    parser = _TextExtractor()
    try:
        parser.feed(text)
        parser.close()
    except Exception:
        return _tidy(re.sub(r"<[^>]+>", " ", text))
    return _tidy("".join(parser.parts))


def _tidy(text: str) -> str:
    text = text.replace("\xa0", " ").replace("​", "")
    lines = [re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in text.split("\n")]
    out: list[str] = []
    for ln in lines:
        if ln in ("-", "•"):
            continue
        if not ln and (not out or not out[-1]):
            continue
        out.append(ln)
    return "\n".join(out).strip()


_MOJIBAKE = re.compile("[ÂÃâ][\u0080-¿‘-›€ŒœŠšŸŽžƒˆ˜]")


def fix_mojibake(text: str) -> str:
    """Repair UTF-8 text that was decoded as Latin-1/cp1252 somewhere upstream ('â€”' -> '—')."""
    if not text or not _MOJIBAKE.search(text):
        return text or ""
    for codec in ("cp1252", "latin-1"):
        try:
            return text.encode(codec).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
    return text


def strip_tags(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


def parse_date(value) -> datetime | None:
    """Parse the many date shapes job APIs use into an aware UTC datetime."""
    if value in (None, "", 0):
        return None
    try:
        if isinstance(value, (int, float)):
            ts = float(value)
            if ts > 1e12:  # milliseconds
                ts /= 1000.0
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        s = str(value).strip()
        if s.isdigit():
            return parse_date(int(s))
        s = s.replace(" UTC", "+00:00").replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(s)
        except ValueError:
            try:
                dt = parsedate_to_datetime(s)
            except (TypeError, ValueError):
                dt = datetime.strptime(s[:10], "%Y-%m-%d")
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def parse_relative_posted(label: str) -> datetime | None:
    """Parse labels such as 'Posted Today', 'Posted 30+ Days Ago', '17 hours ago' or '2 weeks ago'."""
    s = (label or "").lower()
    now = datetime.now(timezone.utc)
    if "today" in s or "just now" in s:
        return now
    if "yesterday" in s:
        return now - timedelta(days=1)
    m = re.search(r"(\d+)\+?\s*(minute|min|hour|hr|day|week|month)", s)
    if m:
        n, unit = int(m.group(1)), m.group(2)
        delta = {"minute": timedelta(minutes=n), "min": timedelta(minutes=n), "hour": timedelta(hours=n),
                 "hr": timedelta(hours=n), "day": timedelta(days=n), "week": timedelta(weeks=n),
                 "month": timedelta(days=30 * n)}[unit]
        return now - delta
    return None
