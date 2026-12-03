"""Tiny JSON-over-HTTPS client (standard library only) with polite retries."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "JobDiscovery/1.0 (desktop app)"
DEFAULT_TIMEOUT = 20


class HttpError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class Cancelled(Exception):
    """Raised when the user stops a search."""


def build_url(base: str, params: dict | None = None) -> str:
    if not params:
        return base
    clean = {k: v for k, v in params.items() if v not in (None, "")}
    return f"{base}?{urllib.parse.urlencode(clean)}"


def request_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict | None = None,
    body: dict | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    retries: int = 2,
    cancel: threading.Event | None = None,
    text: bool = False,
):
    """Return decoded JSON (or the body as text with text=True). Retries on 429/5xx and network errors."""
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/rss+xml, text/xml, */*" if text else "application/json"}
    hdrs.update(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")

    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
            if text:
                return raw.decode("utf-8", errors="replace")
            return json.loads(raw.decode("utf-8", errors="replace") or "null")
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                try:
                    wait = min(10.0, float(retry_after)) if retry_after else 1.5 * (attempt + 1)
                except ValueError:
                    wait = 1.5 * (attempt + 1)
                _sleep(wait, cancel)
                last_exc = exc
                continue
            raise HttpError(exc.code, f"HTTP {exc.code} {exc.reason}") from exc
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last_exc = exc
            if attempt < retries:
                _sleep(1.5 * (attempt + 1), cancel)
                continue
            reason = getattr(exc, "reason", exc)
            raise HttpError(0, f"Network error: {reason}") from exc
        except json.JSONDecodeError as exc:
            raise HttpError(0, "Response was not JSON") from exc
    raise HttpError(0, f"Request failed: {last_exc}")


def _sleep(seconds: float, cancel: threading.Event | None) -> None:
    if cancel is None:
        time.sleep(seconds)
    elif cancel.wait(seconds):
        raise Cancelled()
