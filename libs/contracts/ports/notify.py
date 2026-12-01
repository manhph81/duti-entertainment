"""NotifyPort (ADR-0025, G5.2): the LINE client of the studio — what services/notify/line_api.py LineClient does, same
names and parameters. Adapter: services/notify/port.py (one LineClient per process: the token stays in notify).
Callers do not use this port directly: libs/contracts/notify.py PortLine is the LineSender the gateway hands the runner.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class NotifyPort(Protocol):
    def reply(self, reply_token: str, messages: list[dict]) -> bool: ...

    def push(self, to: str, messages: list[dict]) -> bool: ...

    def content(self, message_id: str, max_bytes: int) -> bytes | None:
        """A file / audio the user sent (api-data.line.me). None on error, dry run or too big."""
        ...

    def webhook_info(self) -> dict | None:
        """{"endpoint", "active"} of the OA; None on a dry run; {"error"} when LINE cannot be asked."""
        ...

    def set_webhook(self, url: str) -> dict:
        """Point the OA's webhook at url and ask LINE to call it once → {"ok", "set", "test", "error"}."""
        ...

    def sent(self) -> list[dict]:
        """Every message sent so far ({"endpoint", **payload}) — LineClient.sent (tests, the golden run)."""
        ...
