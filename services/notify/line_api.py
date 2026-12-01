"""Minimal LINE Messaging API client (stdlib only) + message builders.

Docs: https://developers.line.biz/en/reference/messaging-api/
- Webhook signature: base64(HMAC-SHA256(channel_secret, raw_body)) == X-Line-Signature
- reply: free, token valid ~1 min · push: counts toward the OA monthly quota
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

# Builders + signature check live in libs since ADR-0018 (the runner builds messages too); the client stays here.
from libs.common.line_messages import (MAX_TEXT, audio, buttons, image, quick, text, video,  # noqa: F401
                                       verify_signature)

API = "https://api.line.me/v2/bot/message"
DATA_API = "https://api-data.line.me/v2/bot/message"      # message content (files, audio)
CHANNEL_API = "https://api.line.me/v2/bot/channel"        # webhook endpoint: set + test (services/edge/public_url.py)


class LineClient:
    """Sends messages. `dry_run=True` (no token) just records them — used by tests and local runs."""

    def __init__(self, access_token: str | None, dry_run: bool | None = None):
        self.token = access_token or ""
        self.dry_run = (not self.token) if dry_run is None else dry_run
        self.sent: list[dict] = []

    def _post(self, endpoint: str, payload: dict) -> bool:
        self.sent.append({"endpoint": endpoint, **payload})
        if self.dry_run:
            return True
        req = urllib.request.Request(f"{API}/{endpoint}", data=json.dumps(payload).encode(),
                                     headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=15):
                return True
        except urllib.error.HTTPError as exc:
            print(f"LINE {endpoint} lỗi {exc.code}: {exc.read()[:300]!r}")
            return False
        except OSError as exc:
            print(f"LINE {endpoint} lỗi mạng: {exc}")
            return False

    def content(self, message_id: str, max_bytes: int) -> bytes | None:
        """Download a file/audio the user sent (api-data.line.me). None on error, dry run or too big."""
        if self.dry_run or not message_id.isdigit():
            return None
        req = urllib.request.Request(f"{DATA_API}/{message_id}/content", headers={"Authorization": f"Bearer {self.token}"})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read(max_bytes + 1)
        except (urllib.error.HTTPError, OSError) as exc:
            print(f"LINE content lỗi: {exc}")
            return None
        return data if len(data) <= max_bytes else None

    def reply(self, reply_token: str, messages: list[dict]) -> bool:
        return self._post("reply", {"replyToken": reply_token, "messages": messages[:5]})

    def push(self, to: str, messages: list[dict]) -> bool:
        return self._post("push", {"to": to, "messages": messages[:5]})

    def _channel(self, method: str, endpoint: str, payload: dict) -> tuple[int, dict]:
        """Messaging API channel settings (webhook endpoint). → (HTTP status, JSON body); 0 = network error."""
        req = urllib.request.Request(f"{CHANNEL_API}/{endpoint}", data=json.dumps(payload).encode(), method=method,
                                     headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read()
                return resp.status, (json.loads(raw) if raw.strip() else {})
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, json.loads(exc.read() or b"{}")
            except ValueError:
                return exc.code, {}
        except (OSError, ValueError) as exc:
            return 0, {"message": str(exc)}

    def webhook_info(self) -> dict | None:
        """What LINE has now: {"endpoint", "active"} — active = the *Use webhook* switch on LINE Developers (no API turns
        it on). None on a dry run; {"error"} when LINE cannot be asked."""
        if self.dry_run:
            return None
        req = urllib.request.Request(f"{CHANNEL_API}/webhook/endpoint", headers={"Authorization": f"Bearer {self.token}"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                body = json.loads(resp.read() or b"{}")
            return {"endpoint": body.get("endpoint") or "", "active": bool(body.get("active"))}
        except urllib.error.HTTPError as exc:
            return {"error": f"HTTP {exc.code}"}
        except (OSError, ValueError) as exc:
            return {"error": str(exc)[:120]}

    def set_webhook(self, url: str) -> dict:
        """Point the OA's webhook at `url` (LINE Developers → Webhook URL), then ask LINE to call it once.
        → {"ok", "set", "test": {...LINE's answer...} | None, "error"}. Dry run (no token): nothing is sent."""
        if self.dry_run:
            return {"ok": False, "set": False, "test": None, "error": "chưa có LINE_CHANNEL_ACCESS_TOKEN — dán Webhook URL tay trên LINE Developers"}
        code, body = self._channel("PUT", "webhook/endpoint", {"endpoint": url})
        if code != 200:
            return {"ok": False, "set": False, "test": None,
                    "error": f"LINE từ chối đặt Webhook URL (HTTP {code}): {str(body.get('message') or body)[:200]}"}
        code, body = self._channel("POST", "webhook/test", {"endpoint": url})
        test = {"success": bool(body.get("success")), "status": body.get("statusCode"), "reason": body.get("reason"),
                "detail": str(body.get("detail") or body.get("message") or "")[:200]}
        return {"ok": code == 200 and test["success"], "set": True, "test": test,
                "error": None if code == 200 and test["success"] else
                f"Đã đặt Webhook URL nhưng LINE gọi thử không được: {test['reason'] or code} {test['detail']}".strip()}
