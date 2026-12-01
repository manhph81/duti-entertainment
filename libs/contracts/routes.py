"""Routes of the public port that other services build links to (ADR-0018). Moved from services/edge/public_url.py
(AI-film-studio studio/public_url.py), which re-exports them."""

from __future__ import annotations

WEBHOOK_PATH = "/line/webhook"
TIKTOK_PATH = "/publish/oauth/tiktok/callback"
