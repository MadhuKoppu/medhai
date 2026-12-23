"""Remembers seen and dismissed jobs, detected company boards and the last results."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from medhai_app.files import write_safely
from medhai_app.discovery.models import Job

STORE_PATH = Path.home() / ".medhai_discovery.json"
SEEN_RETENTION_DAYS = 365
MAX_SAVED_RESULTS = 5000
_KEY_PREFIX = "k:"  # seen entries keyed by company|title|place, so a repost or another board's copy also counts


class DiscoveryStore:
    def __init__(self, path: Path = STORE_PATH):
        self.path = path
        self._lock = threading.RLock()
        self.seen: dict[str, str] = {}
        self.dismissed: set[str] = set()
        self.applied: set[str] = set()  # jobs marked applied by hand (applied on the employer's site)
        self.boards: dict[str, str] = {}  # company name (lower) -> board spec, or "" if none found
        self.us_facets: dict[str, dict] = {}  # Workday site -> its "United States" filter
        self.searched: dict[str, str] = {}  # built-in employer -> when it was last searched in full
        self.results: list[Job] = []
        self.last_run: str = ""
        self.load()

    def load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        self.seen = dict(data.get("seen") or {})
        self.dismissed = set(data.get("dismissed") or [])
        self.applied = set(data.get("applied") or [])
        self.boards = dict(data.get("boards") or {})
        self.us_facets = dict(data.get("us_facets") or {})
        self.searched = dict(data.get("searched") or {})
        self.last_run = data.get("last_run") or ""
        self.results = []
        for d in data.get("results") or []:
            try:
                self.results.append(Job.from_dict(d))
            except Exception:
                continue

    def save(self) -> None:
        with self._lock:
            cutoff = (datetime.now(timezone.utc) - timedelta(days=SEEN_RETENTION_DAYS)).isoformat()
            self.seen = {k: v for k, v in self.seen.items() if v >= cutoff}
            data = {
                "seen": self.seen,
                "dismissed": sorted(self.dismissed),
                "applied": sorted(self.applied),
                "boards": self.boards,
                "us_facets": self.us_facets,
                "searched": self.searched,
                "last_run": self.last_run,
                "results": [j.to_dict() for j in self.results[:MAX_SAVED_RESULTS]],
            }
            try:
                write_safely(self.path, json.dumps(data, indent=1))
            except OSError:
                pass

    def mark_seen(self, jobs: list[Job]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            for j in jobs:
                self.seen.setdefault(j.uid, now)
                self.seen.setdefault(_KEY_PREFIX + j.dedup_key, now)

    def was_seen(self, job: Job) -> bool:
        """Found by an earlier search: same job id, or the same company + title + place on any source."""
        return job.uid in self.seen or (_KEY_PREFIX + job.dedup_key) in self.seen

    def seen_count(self) -> int:
        return sum(1 for k in self.seen if not k.startswith(_KEY_PREFIX))

    def forget_seen(self) -> None:
        with self._lock:
            self.seen.clear()
            for j in self.results:
                j.is_new = True

    def set_applied(self, uids: list[str], applied: bool) -> None:
        with self._lock:
            if applied:
                self.applied.update(uids)
            else:
                self.applied.difference_update(uids)

    def set_dismissed(self, uids: list[str], dismissed: bool) -> None:
        with self._lock:
            if dismissed:
                self.dismissed.update(uids)
            else:
                self.dismissed.difference_update(uids)
            for j in self.results:
                if j.uid in uids:
                    j.dismissed = dismissed
