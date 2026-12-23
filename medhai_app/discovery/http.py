"""Tiny JSON-over-HTTPS client (standard library only) with polite retries and reused connections."""

from __future__ import annotations

import gzip
import http.client
import json
import ssl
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


# A search makes a few thousand requests to a few hundred hosts. Opening a new TLS connection for
# each one is slow (on Windows it also re-reads the certificate store), so connections are kept
# open and shared: one certificate context, and a small pool of idle connections per host.
_IDLE_SECONDS = 20
_MAX_IDLE_PER_HOST = 8
_pool: dict[str, list[tuple[http.client.HTTPSConnection, float]]] = {}
_pool_lock = threading.Lock()
_context: ssl.SSLContext | None = None


class _Gate:
    """
    Paces requests to one service. Workday counts requests per visitor across every employer it
    hosts and answers "429 Too Many Requests" for a while after a burst, so all its sites share one
    gate: a steady rate, and when one request is throttled every other one waits too.
    """

    def __init__(self, interval: float, parallel: int):
        self.base = self.interval = interval
        self._ok_run = 0
        self.slots = threading.BoundedSemaphore(parallel)
        self._lock = threading.Lock()
        self._next = 0.0
        self._pauses = 0
        self._paused_until = 0.0

    def wait(self, cancel: threading.Event | None) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                at = max(self._next, self._paused_until)
                if at <= now:
                    self._next = now + self.interval
                    return
            _sleep(min(at - now, 1.0), cancel)

    def throttled(self, retry_after: float) -> None:
        with self._lock:
            now = time.monotonic()
            if now < self._paused_until:
                return  # a request sent before the pause: already handled
            self._pauses += 1
            self._paused_until = now + max(retry_after, min(30.0, 5.0 * 2 ** (self._pauses - 1)))
            self._ok_run = 0
            self.interval = min(1.0, self.interval * 1.4)

    def ok(self) -> None:
        with self._lock:
            self._pauses = 0
            self._ok_run += 1
            if self._ok_run >= SPEED_UP_AFTER and self.interval > self.base:
                # Ease back to the normal pace, or one bad moment slows the whole search for good.
                self._ok_run = 0
                self.interval = max(self.base, self.interval * 0.8)


# Services that host many employers behind one request limit: (seconds between requests, parallel).
_SHARED_LIMITS = {"myworkdayjobs.com": (0.15, 8)}
MAX_PER_HOST = 4
SPEED_UP_AFTER = 40  # answers in a row without a "429" before going a little faster again
MAX_THROTTLES = 6  # give up on a request after this many "429" answers
_gates: dict[str, _Gate] = {}


def _limit_key(host: str) -> str:
    return next((d for d in _SHARED_LIMITS if host.endswith("." + d)), host)


def _gate(url: str) -> _Gate:
    key = _limit_key(urllib.parse.urlsplit(url).netloc)
    with _pool_lock:
        if key not in _gates:
            _gates[key] = _Gate(*_SHARED_LIMITS.get(key, (0.0, MAX_PER_HOST)))
        return _gates[key]


def reset_limits() -> None:
    """Forget slow-downs from an earlier search."""
    with _pool_lock:
        _gates.clear()


def _ssl_context() -> ssl.SSLContext:
    global _context
    with _pool_lock:
        if _context is None:
            _context = ssl.create_default_context()
        return _context


def _take(host: str) -> http.client.HTTPSConnection | None:
    with _pool_lock:
        idle = _pool.get(host) or []
        while idle:
            conn, since = idle.pop()
            if time.monotonic() - since < _IDLE_SECONDS:
                return conn
            conn.close()
    return None


def _give_back(host: str, conn: http.client.HTTPSConnection) -> None:
    with _pool_lock:
        idle = _pool.setdefault(host, [])
        if len(idle) < _MAX_IDLE_PER_HOST:
            idle.append((conn, time.monotonic()))
            return
    conn.close()


def close_idle() -> None:
    """Close every idle connection (called when a search ends)."""
    with _pool_lock:
        conns = [c for idle in _pool.values() for c, _since in idle]
        _pool.clear()
    for c in conns:
        c.close()


def _unzip(raw: bytes, encoding: str | None) -> bytes:
    return gzip.decompress(raw) if (encoding or "").lower() == "gzip" and raw else raw


def _fetch(url: str, method: str, headers: dict, data: bytes | None, timeout: float) -> bytes:
    """The response body; raises urllib's HTTPError / URLError like urlopen does."""
    parts = urllib.parse.urlsplit(url)
    headers = {**headers, "Accept-Encoding": "gzip"}
    shared_limit = _limit_key(parts.netloc) in _SHARED_LIMITS
    # Workday throttles pooled connections after a few requests; a plain urlopen at a steady pace is fine.
    if parts.scheme == "https" and not shared_limit and not urllib.request.getproxies():
        path = urllib.parse.urlunsplit(("", "", parts.path or "/", parts.query, ""))
        host = parts.netloc
        conn = _take(host)
        while True:
            reused = conn is not None
            if conn is None:
                conn = http.client.HTTPSConnection(host, timeout=timeout, context=_ssl_context())
            elif conn.sock is not None:
                conn.sock.settimeout(timeout)
            try:
                conn.request(method, path, body=data, headers=headers)
                resp = conn.getresponse()
                raw = resp.read()
            except (http.client.HTTPException, ConnectionError, ssl.SSLError) as exc:
                conn.close()
                conn = None
                if reused:  # the server had closed the idle connection: try again on a new one
                    continue
                raise urllib.error.URLError(exc) from exc
            except Exception:
                conn.close()
                raise
            if resp.will_close:
                conn.close()
            else:
                _give_back(host, conn)
            if resp.status in (301, 302, 303, 307, 308):
                break  # rare: let urllib follow the redirect below
            if resp.status >= 400:
                raise urllib.error.HTTPError(url, resp.status, resp.reason, resp.headers, None)
            return _unzip(raw, resp.headers.get("Content-Encoding"))
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout, context=None if shared_limit else _ssl_context()) as resp:
        return _unzip(resp.read(), resp.headers.get("Content-Encoding"))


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
    gate = _gate(url)
    attempt = -1
    throttled = 0
    while attempt < retries:
        attempt += 1
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        try:
            with gate.slots:
                gate.wait(cancel)
                raw = _fetch(url, method, hdrs, data, timeout)
            gate.ok()
            if text:
                return raw.decode("utf-8", errors="replace")
            return json.loads(raw.decode("utf-8", errors="replace") or "null")
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and retries and throttled < MAX_THROTTLES:
                # Being throttled is not a failure of the source: the gate makes everyone wait, then go on.
                gate.throttled(_retry_after(exc))
                throttled += 1
                attempt -= 1
                last_exc = exc
                continue
            if exc.code in (500, 502, 503, 504) and attempt < retries:
                _sleep(_retry_after(exc) or 1.5 * (attempt + 1), cancel)
                last_exc = exc
                continue
            raise HttpError(exc.code, f"HTTP {exc.code} {exc.reason}") from exc
        except (OSError, http.client.HTTPException, EOFError) as exc:  # URLError and timeouts are OSErrors
            last_exc = exc
            if attempt < retries:
                _sleep(1.5 * (attempt + 1), cancel)
                continue
            reason = getattr(exc, "reason", exc)
            raise HttpError(0, f"Network error: {reason}") from exc
        except json.JSONDecodeError as exc:
            raise HttpError(0, "Response was not JSON") from exc
    raise HttpError(0, f"Request failed: {last_exc}")


def _retry_after(exc: urllib.error.HTTPError) -> float:
    """Seconds the server asked us to wait (capped), or 0 when it didn't say."""
    try:
        return min(15.0, max(0.0, float((exc.headers or {}).get("Retry-After") or 0)))
    except ValueError:
        return 0.0


def _sleep(seconds: float, cancel: threading.Event | None) -> None:
    if cancel is None:
        time.sleep(seconds)
    elif cancel.wait(seconds):
        raise Cancelled()
