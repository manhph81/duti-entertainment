"""Shared kernel (ADR-0018 §3): LINE message builders + webhook signature check — pure functions, no IO.

Docs: https://developers.line.biz/en/reference/messaging-api/
- Webhook signature: base64(HMAC-SHA256(channel_secret, raw_body)) == X-Line-Signature

Owner: notify (services/notify/line_api.py re-exports these and keeps the client that sends). Moved word for word from
AI-film-studio gateway/line_api.py.
"""

from __future__ import annotations

import base64
import hashlib
import hmac

MAX_TEXT = 4900                      # LINE limit is 5000 chars per text message


def verify_signature(channel_secret: str, body: bytes, signature: str) -> bool:
    if not channel_secret or not signature:
        return False
    digest = hmac.new(channel_secret.encode(), body, hashlib.sha256).digest()
    return hmac.compare_digest(base64.b64encode(digest).decode(), signature)


def text(msg: str) -> dict:
    return {"type": "text", "text": msg[:MAX_TEXT]}


def image(url: str, preview_url: str | None = None) -> dict:
    return {"type": "image", "originalContentUrl": url, "previewImageUrl": preview_url or url}


def video(url: str, preview_url: str) -> dict:
    return {"type": "video", "originalContentUrl": url, "previewImageUrl": preview_url}


def audio(url: str, duration_s: float) -> dict:
    """LINE plays m4a/mp3; duration is required (ms)."""
    return {"type": "audio", "originalContentUrl": url, "duration": max(1000, int(duration_s * 1000))}


def quick(msg: dict, items: list[tuple[str, str]]) -> dict:
    """Attach LINE quick-reply chips (shown above the keyboard) to a message.

    items: [(label, value)] — value "action=…" → postback, anything else → sends that text as the user.
    """
    acts = []
    for label, value in items[:13]:                       # LINE: max 13 items, label ≤ 20 chars
        if value.startswith("action="):
            act = {"type": "postback", "label": label[:20], "data": value[:300], "displayText": label[:300]}
        else:
            act = {"type": "message", "label": label[:20], "text": value[:300]}
        acts.append({"type": "action", "action": act})
    return {**msg, "quickReply": {"items": acts}} if acts else msg


def buttons(alt: str, title: str, body: str, actions: list[tuple[str, str]]) -> dict:
    """Flex bubble with a title, body text and up to ~6 postback buttons [(label, data)]."""
    return {
        "type": "flex", "altText": alt[:400],
        "contents": {
            "type": "bubble",
            "body": {"type": "box", "layout": "vertical", "spacing": "md", "contents": [
                {"type": "text", "text": title[:120], "weight": "bold", "wrap": True, "size": "md"},
                {"type": "text", "text": body[:1800], "wrap": True, "size": "sm", "color": "#555555"},
            ]},
            "footer": {"type": "box", "layout": "vertical", "spacing": "sm", "contents": [
                {"type": "button", "style": "primary" if i == 0 else "secondary", "height": "sm",
                 "action": {"type": "postback", "label": label[:20], "data": data[:300], "displayText": label[:300]}}
                for i, (label, data) in enumerate(actions)
            ]},
        },
    }
