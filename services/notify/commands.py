"""Parse LINE text messages and postback data into commands.

Since ADR-0018 the parser lives in libs/contracts/commands.py (the command contract edge / bff / orchestrator share);
notify still owns it. Re-exported here so `services.notify.commands` keeps working.
"""

from __future__ import annotations

from libs.contracts.commands import HELP, _JOB, Command, _job, parse_postback, parse_text  # noqa: F401
