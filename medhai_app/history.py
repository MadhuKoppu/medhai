"""Local CSV application history: discovery, sync and lookup."""

from __future__ import annotations

import csv
import io
import os
import threading
from pathlib import Path

from medhai_app.config import (
    BACKUP_HISTORY_CSV_PATH,
    INITIAL_CWD,
    LEGACY_HISTORY_CSV_PATH,
    PRIMARY_HISTORY_CSV_PATH,
    load_config,
)
from medhai_app.files import write_safely

# ================= Multi-Path Local CSV History Discovery & Sync =================

# The default limit (128 KB per cell) stops reading the file at the first very long JD, and the
# rows after it would then be dropped when the merged history is written back.
csv.field_size_limit(10_000_000)

CSV_HEADERS = [
    "timestamp",
    "emp_type",
    "sender_email",
    "recipient_email",
    "subject",
    "attachment_name",
    "edits_count",
    "message_id",
    "jd_text",
]


def _get_candidate_csv_paths(config: dict | None = None) -> list[Path]:
    """Return all candidate locations where `sent_applications.csv` may exist on the user's PC."""
    cfg = config or load_config()
    candidates = []

    custom_p = (cfg.get("custom_csv_path") or "").strip()
    if custom_p:
        candidates.append(Path(custom_p))

    candidates.extend(
        [
            PRIMARY_HISTORY_CSV_PATH,
            BACKUP_HISTORY_CSV_PATH,
            LEGACY_HISTORY_CSV_PATH,
            INITIAL_CWD / "sent_applications.csv",
            Path.cwd() / "sent_applications.csv",
            Path.home() / "sent_applications.csv",
            Path.home() / "Desktop" / "sent_applications.csv",
            Path.home() / "Downloads" / "sent_applications.csv",
        ]
    )

    for key in ("c2c_resume_path", "w2_resume_path"):
        res_p = (cfg.get(key) or "").strip()
        if res_p:
            try:
                res_dir = Path(res_p).resolve().parent
                candidates.append(res_dir / "sent_applications.csv")
            except Exception:
                pass

    unique_paths = []
    seen = set()
    for p in candidates:
        try:
            norm = os.path.normcase(os.path.abspath(str(p)))
        except Exception:
            norm = str(p)
        if norm not in seen:
            seen.add(norm)
            unique_paths.append(p)
    return unique_paths


def _read_single_csv_file(csv_path: Path) -> list[dict]:
    """Read a CSV file resiliently (handles Excel UTF-8 BOM `utf-8-sig`, CP1252 fallback)."""
    if not csv_path.exists() or not csv_path.is_file():
        return []

    raw_text = ""
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            with open(csv_path, "r", encoding=enc, newline="") as f:
                raw_text = f.read()
            break
        except Exception:
            continue

    if not raw_text.strip():
        return []

    rows = []
    try:
        # Parse the raw text directly (not pre-split lines) so multi-line quoted
        # fields such as `jd_text` keep their blank lines / paragraph breaks.
        reader = csv.reader(io.StringIO(raw_text, newline=""))
        all_raw_rows = list(reader)
        if not all_raw_rows:
            return []

        first_row = [c.strip().lower() for c in all_raw_rows[0]]
        has_header = any(
            h in first_row
            for h in ("timestamp", "date", "recipient_email", "sender_email", "subject", "emp_type")
        )

        if has_header:
            header_map = {}
            for idx, col_name in enumerate(first_row):
                if col_name in ("timestamp", "date", "date / time", "time"):
                    header_map["timestamp"] = idx
                elif col_name in ("emp_type", "mode", "type"):
                    header_map["emp_type"] = idx
                elif col_name in ("sender_email", "from", "from gmail", "sender"):
                    header_map["sender_email"] = idx
                elif col_name in ("recipient_email", "to", "recruiter email", "recipient"):
                    header_map["recipient_email"] = idx
                elif col_name in ("subject", "role", "title"):
                    header_map["subject"] = idx
                elif col_name in ("attachment_name", "resume", "resume sent", "attachment"):
                    header_map["attachment_name"] = idx
                elif col_name in ("edits_count", "edits"):
                    header_map["edits_count"] = idx
                elif col_name in ("message_id", "msgid", "id"):
                    header_map["message_id"] = idx
                elif col_name in ("jd_text", "jd", "job_description", "job description"):
                    header_map["jd_text"] = idx

            for data_row in all_raw_rows[1:]:
                if not any(cell.strip() for cell in data_row):
                    continue
                item = {}
                for key in CSV_HEADERS:
                    col_idx = header_map.get(key)
                    item[key] = (
                        data_row[col_idx].strip()
                        if col_idx is not None and col_idx < len(data_row)
                        else ""
                    )
                if item.get("recipient_email") or item.get("subject"):
                    rows.append(item)
        else:
            for data_row in all_raw_rows:
                if not any(cell.strip() for cell in data_row):
                    continue
                item = {}
                for idx, key in enumerate(CSV_HEADERS):
                    item[key] = data_row[idx].strip() if idx < len(data_row) else ""
                if item.get("recipient_email") or item.get("subject"):
                    rows.append(item)
    except Exception:
        pass

    return rows


def get_active_csv_path(config: dict | None = None) -> Path:
    """Return the active CSV path used for displaying/opening in History."""
    cfg = config or load_config()
    custom_p = (cfg.get("custom_csv_path") or "").strip()
    if custom_p:
        return Path(custom_p)
    return PRIMARY_HISTORY_CSV_PATH


def _default_sender_for_emp_type(emp_type: str, config: dict) -> str:
    """Return the best configured sender email for `emp_type` when a CSV row has a blank sender."""
    c2c_em = (config.get("c2c_sender_email") or "").strip()
    w2_em = (config.get("w2_sender_email") or "").strip()
    extras = [
        (item.get("email") or "").strip()
        for item in config.get("extra_gmail_accounts", [])
        if (item.get("email") or "").strip()
    ]
    if "C2C" in emp_type.upper() and c2c_em:
        return c2c_em
    if ("W2" in emp_type.upper() or "FULL" in emp_type.upper()) and w2_em:
        return w2_em
    return c2c_em or w2_em or (extras[0] if extras else "")


# Merged history kept in memory after the first disk scan, so sending an email no longer
# re-reads and rewrites every candidate CSV (that made each send slower as history grew).
_HISTORY_CACHE: list[dict] | None = None
_HISTORY_LOCK = threading.RLock()


def load_sent_history(config: dict | None = None, force_rescan: bool = False) -> list[dict]:
    """
    Return all application records. The first call (or `force_rescan=True`, e.g. the History
    "Refresh" button) scans all candidate CSV files on disk, merges & deduplicates records,
    backfills blank `sender_email` values, and syncs the CSV files. Later calls use memory.
    """
    global _HISTORY_CACHE
    with _HISTORY_LOCK:
        if _HISTORY_CACHE is not None and not force_rescan:
            return list(_HISTORY_CACHE)
        merged = _scan_and_sync_history_from_disk(config)
        _HISTORY_CACHE = merged
        return list(merged)


def _scan_and_sync_history_from_disk(config: dict | None = None) -> list[dict]:
    cfg = config or load_config()
    merged = []
    seen_keys = set()
    healed_any = False

    for csv_path in _get_candidate_csv_paths(cfg):
        for row in _read_single_csv_file(csv_path):
            raw_sender = (row.get("sender_email") or "").strip()
            if not raw_sender or raw_sender.lower() in ("dry run", "not set", "(not configured)"):
                inferred = _default_sender_for_emp_type(row.get("emp_type", ""), cfg)
                if inferred:
                    row["sender_email"] = inferred
                    healed_any = True

            dedup_key = (
                (row.get("timestamp") or "").strip(),
                (row.get("recipient_email") or "").strip().lower(),
                (row.get("subject") or "").strip(),
            )
            if dedup_key not in seen_keys:
                seen_keys.add(dedup_key)
                merged.append(row)

    if merged or healed_any:
        _write_all_history_to_targets(merged, cfg)

    return merged


def _write_all_history_to_targets(rows: list[dict], config: dict | None = None) -> None:
    """Write the complete merged history list to primary, backup, and optional custom CSVs."""
    targets = [PRIMARY_HISTORY_CSV_PATH, BACKUP_HISTORY_CSV_PATH]
    cfg = config or load_config()
    custom_p = (cfg.get("custom_csv_path") or "").strip()
    if custom_p:
        targets.append(Path(custom_p))

    seen = set()
    for t_path in targets:
        try:
            norm = os.path.normcase(os.path.abspath(str(t_path)))
            if norm in seen:
                continue
            seen.add(norm)
            t_path.parent.mkdir(parents=True, exist_ok=True)
            out = io.StringIO(newline="")
            writer = csv.DictWriter(out, fieldnames=CSV_HEADERS)
            writer.writeheader()
            for r in rows:
                writer.writerow({k: r.get(k, "") for k in CSV_HEADERS})
            write_safely(t_path, out.getvalue(), encoding="utf-8-sig", newline="")
        except Exception:
            pass


def _history_target_paths(config: dict | None = None) -> list[Path]:
    cfg = config or load_config()
    targets = [PRIMARY_HISTORY_CSV_PATH, BACKUP_HISTORY_CSV_PATH]
    custom_p = (cfg.get("custom_csv_path") or "").strip()
    if custom_p:
        targets.append(Path(custom_p))
    unique, seen = [], set()
    for t_path in targets:
        norm = os.path.normcase(os.path.abspath(str(t_path)))
        if norm not in seen:
            seen.add(norm)
            unique.append(t_path)
    return unique


def append_sent_history(record: dict, config: dict | None = None) -> None:
    """Append one record to memory and append a single row to each synced CSV file."""
    row = {k: str(record.get(k, "")) for k in CSV_HEADERS}
    with _HISTORY_LOCK:
        load_sent_history(config)  # one-time disk scan if the cache is empty
        _HISTORY_CACHE.append(row)
        for t_path in _history_target_paths(config):
            try:
                t_path.parent.mkdir(parents=True, exist_ok=True)
                is_new = not t_path.exists() or t_path.stat().st_size == 0
                # A new file gets the Excel-friendly BOM + header; existing files are appended to.
                with open(t_path, "a", encoding="utf-8-sig" if is_new else "utf-8", newline="") as f:
                    writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
                    if is_new:
                        writer.writeheader()
                    writer.writerow(row)
            except Exception:
                pass


def find_previous_submission(recipient_email: str, config: dict | None = None) -> dict | None:
    """Return the most recent submission to `recipient_email` if one exists (ignoring Dry Runs)."""
    target = recipient_email.strip().lower()
    if not target:
        return None
    for row in reversed(load_sent_history(config)):
        emp_mode = (row.get("emp_type") or "").upper()
        if "DRY RUN" in emp_mode:
            continue
        if (row.get("recipient_email") or "").strip().lower() == target:
            return row
    return None
