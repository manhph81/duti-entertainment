"""What the orchestrator needs from notify's LINE client (ADR-0018 §2): the client object is built by the app
(services/edge/app.py) and handed to the runner, which only sends. services.notify.line_api.LineClient implements it.
"""

from __future__ import annotations

from typing import Protocol


class LineSender(Protocol):
    sent: list[dict]                 # dry run (no token): every message, for tests and the golden run

    def reply(self, reply_token: str, messages: list[dict]) -> bool: ...

    def push(self, to: str, messages: list[dict]) -> bool: ...


class PortLine:
    """The LineSender of the gateway when notify runs as its own process (ADR-0025): every call goes through
    ports.notify(), so the LINE token stays in notify. Notify not answering acts like LINE unreachable in the source:
    push / reply False, content None, webhook_info / set_webhook an error — logged, never raised into a job's step."""

    @staticmethod
    def _port():
        from libs.common import ports
        return ports.notify()

    def _call(self, name: str, fallback, *args):
        from libs.common.rpc import ServiceUnavailable
        try:
            return getattr(self._port(), name)(*args)
        except ServiceUnavailable as exc:
            print(f"LINE {name} lỗi: {exc}", flush=True)
            return fallback

    @property
    def sent(self) -> list[dict]:
        return self._call("sent", [])

    def reply(self, reply_token: str, messages: list[dict]) -> bool:
        return self._call("reply", False, reply_token, messages)

    def push(self, to: str, messages: list[dict]) -> bool:
        return self._call("push", False, to, messages)

    def content(self, message_id: str, max_bytes: int) -> bytes | None:
        return self._call("content", None, message_id, max_bytes)

    def webhook_info(self) -> dict | None:
        return self._call("webhook_info", {"error": "notify không trả lời"})

    def set_webhook(self, url: str) -> dict:
        return self._call("set_webhook", {"ok": False, "set": False, "test": None,
                                          "error": "service notify không trả lời — xem log của gateway"}, url)
