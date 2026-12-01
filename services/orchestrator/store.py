"""SQLite job queue for the LINE runner (projects/studio.db, gitignored with projects/).

The pipeline's source of truth stays in checkpoints; this table only tracks the
runner's view: who asked, whether it is queued/running/waiting/paused, resume time.
"""

from __future__ import annotations

from services.orchestrator.repo import SCHEMA, STATES, Store  # noqa: F401 (moved to repo.py, ADR-0021)
