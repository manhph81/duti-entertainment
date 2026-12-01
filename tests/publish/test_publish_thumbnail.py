"""Hình thu nhỏ YouTube: lỗi tạm thời (429 / 5xx) → ghi chú dễ đọc + gateway tự thử lại sau 1 · 3 · 6 · 12 · 24 giờ;
403 (kênh chưa xác minh) → không thử lại. YouTube giả (MockTransport)."""

import datetime as dt
import json

import httpx
import pytest
from PIL import Image

from services.publish import http, record, schedule, tokens, youtube
from tests.publish.test_publish import ALL_KEYS, _write_release

RATE = {"error": {"code": 429, "message": "The user has uploaded too many thumbnails recently. Please try the request again later.",
                  "errors": [{"reason": "uploadRateLimitExceeded", "domain": "youtube.thumbnail"}]}}


@pytest.fixture
def job(tmp_path, monkeypatch):
    for k in ALL_KEYS:
        monkeypatch.delenv(k, raising=False)
    envf = tmp_path / ".env"
    envf.write_text("YOUTUBE_CLIENT_ID=c\nYOUTUBE_CLIENT_SECRET=s\nYOUTUBE_REFRESH_TOKEN=1//rt\n", encoding="utf-8")
    monkeypatch.setattr(tokens, "env_file", lambda: envf)
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(http, "_sleep", lambda s: None)
    j = tmp_path / "0042"
    _write_release(j)
    (j / "assets" / "images").mkdir(parents=True)
    Image.new("RGB", (108, 192), "orange").save(j / "assets" / "images" / "s01.png")
    (j / "asset_manifest.json").write_text(json.dumps({"scenes": [{"scene_id": "s01", "file": "assets/images/s01.png"}]}))
    return record.add("0042", "youtube", None, state="scheduled", remote_id="vid1", thumbnail="s01", title="T",
                      text="x", note="Đã vào danh sách phát")


def _google(status_seq):
    seq = list(status_seq)

    def handle(req):
        if str(req.url).startswith(youtube.TOKEN_URL):
            return httpx.Response(200, json={"access_token": "ya29.t"})
        assert str(req.url).startswith(youtube.THUMB_URL) and req.headers["Content-Type"] == "image/jpeg"
        code = seq.pop(0)
        return httpx.Response(code, json=RATE if code == 429 else ({"error": {"code": 403, "message": "forbidden"}} if code == 403 else {}))
    return handle


def test_rate_limit_is_readable_and_tried_again_later(job):
    with http.client(httpx.MockTransport(_google([429] * 4))) as c:
        rec = youtube.retry_thumbnail("0042", job, c)
    assert not rec.get("thumbnail_set") and rec["thumbnail_tries"] == 1
    assert "giới hạn số lần tải hình thu nhỏ" in rec["note"] and "{" not in rec["note"] and "tự thử lại lúc" in rec["note"]
    assert rec["note"].startswith("Đã vào danh sách phát · ")                              # other notes kept
    at = dt.datetime.fromisoformat(rec["thumbnail_retry_at"])
    assert dt.timedelta(minutes=55) < at - dt.datetime.now().astimezone() <= dt.timedelta(hours=1)
    assert schedule.thumbnails_due() == []
    later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=2)
    [(j, due)] = schedule.thumbnails_due(later)
    with http.client(httpx.MockTransport(_google([200]))) as c:
        done = youtube.retry_thumbnail(j, due, c)
    assert done["thumbnail_set"] and done["thumbnail_retry_at"] is None and done["note"] == "Đã vào danh sách phát"
    assert schedule.thumbnails_due(later) == []


def test_unverified_channel_is_not_retried(job):
    with http.client(httpx.MockTransport(_google([403]))) as c:
        rec = youtube.retry_thumbnail("0042", job, c)
    assert "youtube.com/verify" in rec["note"] and "đặt tay trong YouTube Studio" in rec["note"]
    assert rec["thumbnail_retry_at"] is None
    assert schedule.thumbnails_due(dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=3)) == []


def test_gives_up_after_the_last_wait(job):
    rec = record.update("0042", job["id"], thumbnail_tries=len(youtube.THUMB_RETRY_H))
    with http.client(httpx.MockTransport(_google([429] * 4))) as c:
        rec = youtube.retry_thumbnail("0042", rec, c)
    assert rec["thumbnail_retry_at"] is None and "đặt tay" in rec["note"]


def test_old_post_with_only_the_raw_note_is_tried_once(job):
    raw = "Chưa đặt được hình thu nhỏ: POST https://www.googleapis.com/upload/youtube/v3/thumbnails/set: HTTP 429 — {"
    record.update("0042", job["id"], note=raw)
    [(j, due)] = schedule.thumbnails_due()
    with http.client(httpx.MockTransport(_google([200]))) as c:
        assert youtube.retry_thumbnail(j, due, c)["note"] is None


def test_api_message_not_the_whole_body():
    exc = http.PublishHTTPError("POST x: HTTP 500 — {...}", 500, json.dumps({"error": {"message": "Backend Error"}}))
    assert youtube.thumb_reason(exc) == "Chưa đặt được hình thu nhỏ: Backend Error" and youtube.thumb_retryable(exc)


def test_gateway_tick_runs_the_retry(job, monkeypatch):
    """The gateway loop calls it through publish_tick.tick (a NameError there stopped series scheduling once)."""
    from services.orchestrator import publish_tick
    raw = "Chưa đặt được hình thu nhỏ: HTTP 429"
    record.update("0042", job["id"], note=raw)
    monkeypatch.setattr(http, "client", lambda transport=None: httpx.Client(transport=httpx.MockTransport(_google([200]))))
    from services.publish import schedule                 # publish_tick reaches it through ports.publish() (ADR-0018)
    monkeypatch.setattr(schedule, "to_refresh", lambda now=None: [])

    class NoTasks:
        def submit(self, *a, **k):
            raise AssertionError("no task expected")

    out = publish_tick.tick(NoTasks())
    assert out["thumbnails"] == [(job["id"], True)] and record.load("0042")["posts"][0]["thumbnail_set"]
