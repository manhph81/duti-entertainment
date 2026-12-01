"""The store of beat (ADR-0004, ADR-0021): <data>/_beat/<id>/beat.json — the only module of the service that writes
or reads it (the read side other services use is libs/contracts/beats.py, ADR-0018). Moved word for word from
services/beat/beat.py (_write, and the read of item()), which calls these."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

FILE = "beat.json"


def write(d: Path, data: dict) -> dict:
    from libs.contracts import schemas
    schemas.validate("beat", data)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".beat.")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, d / FILE)
    return data


def read(d: Path) -> dict:
    return json.loads((d / FILE).read_text(encoding="utf-8"))
