"""The publish service process for tests/publish/test_publish_process.py: services.publish.serve with the test's own
token file and channel folder, and an HTTP client that never leaves the machine (fake_client: Google's token / revoke /
playlists answered here). A marker file makes the playlists call fail like YouTube would (PublishHTTPError 500).

  python tests/publish/publish_child.py --port <p> --env-file <.env> --channels <dir> --config <studio.yaml> --fail <marker>
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

PLAYLISTS = {"items": [{"id": "PL1", "snippet": {"title": "Ngủ ngon"}, "status": {"privacyStatus": "public"},
                        "contentDetails": {"itemCount": 3}}]}


def _handler(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    if "oauth2" in url and "token" in url and "revoke" not in url:
        return httpx.Response(200, json={"access_token": "fake-access", "expires_in": 3600, "token_type": "Bearer"})
    if "revoke" in url:
        return httpx.Response(200, json={})
    if "/playlists" in url:
        return httpx.Response(200, json=PLAYLISTS)
    return httpx.Response(404, json={"error": {"message": f"no fake for {request.method} {url}"}})


def fake_client(transport=None):
    """services.publish.http.client, offline (the test patches the same in its own process)."""
    from services.publish import http
    return httpx.Client(timeout=http.TIMEOUT_INTERACTIVE, transport=httpx.MockTransport(_handler), follow_redirects=False)


if __name__ == "__main__":
    import argparse

    from libs.contracts import channels
    from services.publish import http, serve, tokens, youtube

    ap = argparse.ArgumentParser()
    for a in ("--port", "--env-file", "--channels", "--config", "--fail"):
        ap.add_argument(a, required=True)
    a = ap.parse_args()
    channels.DIR, channels.CONFIG = Path(a.channels), Path(a.config)
    tokens.env_file = lambda: Path(a.env_file)
    http.client = fake_client
    real = youtube.playlists

    def playlists(c):
        if Path(a.fail).exists():
            raise http.PublishHTTPError("YouTube 500: backendError", 500, "boom")
        return real(c)
    youtube.playlists = playlists
    serve.main(["--port", a.port])
