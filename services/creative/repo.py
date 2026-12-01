"""The store of series (ADR-0004, ADR-0021): <data>/_series/<id>/series.json — written only here (the read side
is libs/contracts/series.py, ADR-0018; the one lock is libs/contracts/series.LOCK). Moved word for word from
services/creative/series.py save() / list_all(), which call these."""

from __future__ import annotations

import json
import os

from libs.contracts.series import root, sdir

FILE = "series.json"


def write(data: dict) -> dict:
    """Atomic write of a series.json that was validated by the caller (services/creative/series.py save)."""
    d = sdir(data["id"])
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / ".series.json.tmp"                                # atomic: a crash never leaves half a file
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, d / FILE)
    return data


def read_all() -> list[dict]:
    """Every series.json that reads (a broken one is skipped), unsorted."""
    out = []
    for f in sorted(root().glob(f"S*/{FILE}")) if root().is_dir() else []:
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except ValueError:
            continue
    return out
