"""NotifyPort adapter, in-process (ADR-0025): one LineClient for the process, made on first use with the token of this
process (LINE_CHANNEL_ACCESS_TOKEN; none = dry run). Run as its own process (services/notify/serve.py), the token is
read only there."""

from __future__ import annotations

import threading

from libs.platform.env import get_secret
from services.notify import line_api


class NotifyAdapter:
    def __init__(self, client: line_api.LineClient | None = None, expo_post=None):
        self._client = client
        self._expo_post = expo_post                     # tests: a fake Expo push service
        self._lock = threading.Lock()

    @property
    def client(self) -> line_api.LineClient:
        with self._lock:
            if self._client is None:
                self._client = line_api.LineClient(get_secret("LINE_CHANNEL_ACCESS_TOKEN"))
            return self._client

    def reply(self, reply_token: str, messages: list[dict]) -> bool:
        return self.client.reply(reply_token, messages)

    def push(self, to: str, messages: list[dict]) -> bool:
        return self.client.push(to, messages)

    def content(self, message_id: str, max_bytes: int) -> bytes | None:
        return self.client.content(message_id, max_bytes)

    def webhook_info(self) -> dict | None:
        return self.client.webhook_info()

    def set_webhook(self, url: str) -> dict:
        return self.client.set_webhook(url)

    def sent(self) -> list[dict]:
        return list(self.client.sent)

    # ---- the app on phones (PLAN U4): Expo push, tokens in services/notify/repo.py
    def app_register(self, device_id: str, token: str, platform: str) -> bool:
        from services.notify import expo_push, repo
        if not expo_push.valid_token(token):
            return False
        repo.put(device_id, token, platform)
        return True

    def app_forget(self, device_id: str) -> None:
        from services.notify import repo
        repo.drop(device_id)

    def app_push(self, title: str, body: str, data: dict) -> int:
        from services.notify import expo_push, repo
        tokens = sorted({v["token"] for v in repo.read().values() if v.get("token")})
        if not tokens:
            return 0
        ok, dead = expo_push.send(tokens, title, body, data, get_secret("EXPO_ACCESS_TOKEN") or "",
                                  post=self._expo_post)
        if dead:
            repo.drop_tokens(dead)
        return ok
