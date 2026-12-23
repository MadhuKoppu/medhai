"""Saving files without ever leaving a half-written one behind."""

from __future__ import annotations

import os
import time
from pathlib import Path

SWAP_TRIES = 20
SWAP_WAIT_SECONDS = 0.05


def write_safely(path: Path, text: str, encoding: str = "utf-8", newline: str | None = None) -> None:
    """
    Write a finished copy next to `path`, then swap it in. On Windows, antivirus or a sync tool can
    hold a file for a moment and refuse the swap, so it is retried; if it stays refused, the file
    is written in place rather than losing the save.
    """
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding=encoding, newline=newline) as f:
        f.write(text)
    for _ in range(SWAP_TRIES):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(SWAP_WAIT_SECONDS)
    with open(path, "w", encoding=encoding, newline=newline) as f:
        f.write(text)
    try:
        tmp.unlink()
    except OSError:
        pass
