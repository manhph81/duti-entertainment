"""Push to the paired phones through the Expo push service (PLAN U4), stdlib only like line_api.py.

Docs: https://docs.expo.dev/push-notifications/sending-notifications/ — POST a list of messages (≤ 100) to SEND_URL;
each ticket says ok or error; `DeviceNotRegistered` = the token is dead (app removed), drop it. EXPO_ACCESS_TOKEN is
optional (only when "enhanced push security" is on for the EAS project); read through get_secret, never logged.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable

SEND_URL = "https://exp.host/--/api/v2/push/send"
BATCH = 100
TOKEN_RE = re.compile(r"^Expo(nent)?PushToken\[[A-Za-z0-9_\-]{10,200}\]$")


def valid_token(token: str) -> bool:
    return bool(TOKEN_RE.match(token or ""))


def _http(messages: list[dict], access_token: str) -> dict:
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"
    req = urllib.request.Request(SEND_URL, data=json.dumps(messages).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read() or b"{}")


def send(tokens: list[str], title: str, body: str, data: dict, access_token: str = "",
         post: Callable[[list[dict], str], dict] | None = None) -> tuple[int, set[str]]:
    """→ (sent ok, dead tokens). Network / HTTP errors are printed (no token in the text) and count as not sent."""
    post = post or _http
    ok, dead = 0, set()
    for i in range(0, len(tokens), BATCH):
        chunk = tokens[i:i + BATCH]
        msgs = [{"to": t, "title": title[:120], "body": body[:500], "data": data, "sound": "default"} for t in chunk]
        try:
            tickets = (post(msgs, access_token) or {}).get("data") or []
        except urllib.error.HTTPError as exc:
            print(f"Expo push lỗi {exc.code}")
            continue
        except (OSError, ValueError) as exc:
            print(f"Expo push lỗi mạng: {type(exc).__name__}")
            continue
        for tok, ticket in zip(chunk, tickets):
            if ticket.get("status") == "ok":
                ok += 1
            elif (ticket.get("details") or {}).get("error") == "DeviceNotRegistered":
                dead.add(tok)
    return ok, dead
