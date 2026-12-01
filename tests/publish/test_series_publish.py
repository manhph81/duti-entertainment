"""PB8 — series tự đăng: lịch cách nhau N giờ, đúng thứ tự, YouTube 1 danh sách phát + link phần trước / tiếp,
dừng khi một tập lỗi. Nền tảng giả (MockTransport), không gọi mạng thật."""

import datetime as dt
import json

import httpx
import pytest

import services.orchestrator.tasks as T
from services.orchestrator import series_publish as gsp
from services.creative import series
from services.publish import series_publish as sp
from services.publish import http, record, run, tokens
from tests.publish.test_publish import ALL_KEYS, CAPTIONS, _write_release
from tests.publish.test_publish_platforms import FakeMeta
from tests.creative.test_series import good_plan

UTC = dt.timezone.utc
DESC = CAPTIONS.replace("Một đêm thức trắng làm não mất gì? Video có dùng giọng đọc / hình ảnh do AI tạo.",
                        "Một đêm thức trắng làm não mất gì? Video có dùng giọng đọc / hình ảnh do AI tạo.\n"
                        "Phần trước / phần tiếp: (dán link khi đăng)")


class FakeYT:
    def __init__(self):
        self.videos, self.meta, self.playlists, self.items, self.updates = 0, [], 0, [], []
        self.stored = {}

    def __call__(self, req):
        url = str(req.url)
        if url.startswith("https://oauth2.googleapis.com/token"):
            return httpx.Response(200, json={"access_token": "ya29.t"})
        if url.startswith("https://www.googleapis.com/upload/youtube/v3/videos"):
            self.meta.append(json.loads(req.content))
            self.videos += 1
            return httpx.Response(200, headers={"Location": f"https://upload.test/v{self.videos}"})
        if url.startswith("https://upload.test/"):
            return httpx.Response(201, json={"id": f"vid{url.rsplit('v', 1)[-1]}"})
        if req.url.path == "/youtube/v3/playlists" and req.method == "POST":
            self.playlists += 1
            return httpx.Response(200, json={"id": "PLseries0001"})
        if req.url.path == "/youtube/v3/playlistItems":
            self.items.append(json.loads(req.content)["snippet"]["resourceId"]["videoId"])
            return httpx.Response(200, json={"id": "item"})
        if req.url.path == "/youtube/v3/videos" and req.method == "PUT":
            self.updates.append(json.loads(req.content))
            return httpx.Response(200, json={"id": "x"})
        if req.url.path == "/youtube/v3/videos":
            at = self.meta[-1]["status"].get("publishAt")
            return httpx.Response(200, json={"items": [{"status": {"uploadStatus": "processed", "privacyStatus": "private",
                                                                   **({"publishAt": at} if at else {})},
                                                        "processingDetails": {"processingStatus": "succeeded"}}]})
        raise AssertionError(f"unexpected {req.method} {url}")


def _router(yt, meta):
    def handle(req):
        host = req.url.host
        if "google" in host or host == "upload.test":
            return yt(req)
        if "facebook" in host:
            return meta(req)
        raise AssertionError(f"no request expected to {host}")
    return handle


@pytest.fixture
def S(tmp_path, monkeypatch):
    for k in ALL_KEYS:
        monkeypatch.delenv(k, raising=False)
    envf = tmp_path / ".env"
    envf.write_text("YOUTUBE_CLIENT_ID=c\nYOUTUBE_CLIENT_SECRET=s\nYOUTUBE_REFRESH_TOKEN=1//rt\n"
                    "FACEBOOK_APP_ID=1\nFACEBOOK_APP_SECRET=s\nFACEBOOK_PAGE_ID=555\nFACEBOOK_PAGE_TOKEN=EAApage777\n"
                    "TIKTOK_CLIENT_KEY=k\nTIKTOK_CLIENT_SECRET=s\nTIKTOK_REFRESH_TOKEN=rft.1\n", encoding="utf-8")
    monkeypatch.setattr(tokens, "env_file", lambda: envf)
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(http, "_sleep", lambda s: None)
    monkeypatch.setattr("tests.publish.test_publish_platforms.SIZE", 1234)             # FakeMeta checks the size of final.mp4
    s = series.create("Giấc ngủ và bộ não Gen Z", series.check_settings({"episodes": 3}))
    data = series.apply(s["id"], good_plan(), approve=True)
    for k, ep in enumerate(data["episodes"]):
        jid = f"{101 + k:04d}"
        _write_release(tmp_path / jid, DESC)
        (tmp_path / jid / "release.json").write_text(json.dumps({"current": 1, "draft": None,
                                                                 "releases": [{"v": 1, "at": "x", "by": "", "note": ""}]}))
        d = series.load(s["id"])
        d["episodes"][k].update(job=jid, status="done")
        series.save(d)
    return s["id"]


def _on(sid, **kw):
    start = (dt.datetime.now(UTC) + dt.timedelta(hours=2)).replace(minute=0, second=0, microsecond=0)
    return sp.enable(sid, {"platforms": ["youtube", "facebook", "tiktok"], "interval_h": 3, "start": start.isoformat(),
                           **kw}), start


class FakeTasks:
    def __init__(self):
        self.submitted, self.busy = [], False

    def submit(self, kind, params, busy_jobs=set):
        if self.busy:
            raise T.TaskError("busy")
        self.submitted.append((kind, params))
        return {"id": 1}

    def active(self):
        return []


def test_only_a_person_switches_it_on(S):
    data = series.load(S)
    assert not sp.on(data) and sp.next_episode(data, sp.state(S)) is None
    with pytest.raises(sp.SeriesPublishError):
        sp.enable(S, {"platforms": []})
    data["settings"]["publish"] = {**sp.DEFAULTS, "auto": True, "enabled_by": None}       # e.g. written by a model
    series.save(data)
    assert not sp.on(series.load(S))


def test_plan_spaces_episodes_and_shifts_late_ones(S):
    data, start = _on(S)
    rows = sp.plan(data, sp.state(S))
    got = [dt.datetime.fromisoformat(r["at"]) for r in rows]
    assert got == [start, start + dt.timedelta(hours=3), start + dt.timedelta(hours=6)]       # 3 h apart, night too
    assert all(r["ready"] for r in rows) and not any(r["shifted_from"] for r in rows)
    late = sp.plan(data, sp.state(S), now=start + dt.timedelta(hours=4))                     # nothing scheduled yet
    first = dt.datetime.fromisoformat(late[0]["at"])
    assert first >= start + dt.timedelta(hours=4, minutes=15) and late[0]["shifted_from"]
    assert dt.datetime.fromisoformat(late[1]["at"]) - first == dt.timedelta(hours=3)          # the rest keep the gap


def test_all_done_waits_for_every_episode(S):
    d = series.load(S)
    d["episodes"][2]["status"] = "running"
    series.save(d)
    data, _ = _on(S)
    assert sp.next_episode(data, sp.state(S)) is None
    data["settings"]["publish"]["when"] = "rolling"
    series.save(data)
    assert sp.next_episode(series.load(S), sp.state(S))["n"] == 1


def test_episodes_scheduled_in_order_with_playlist_and_links(S):
    data, start = _on(S)
    yt, meta = FakeYT(), FakeMeta()
    tasks = FakeTasks()
    assert gsp.tick(tasks)["scheduled"] == [f"{S}:1"]
    assert gsp.tick(tasks)["scheduled"] == []                       # ep 1 has its slot, no post yet → not ep 2 …
    st = sp.state(S)
    assert st["paused"] and "dừng giữa chừng" in st["paused"]       # … and with no task running, the series pauses
    sp.act(S, "resume")
    assert gsp.tick(tasks)["retried"] == [f"{S}:1"]
    with http.client(httpx.MockTransport(_router(yt, meta))) as c:
        out = sp.post_episode(S, 1, client=c)
    assert out["posted"] == ["youtube", "facebook", "tiktok"]
    m1 = yt.meta[0]
    assert m1["status"]["privacyStatus"] == "private" and m1["status"]["publishAt"] == start.isoformat()
    assert "dán link khi đăng" not in m1["snippet"]["description"] and yt.playlists == 1 and yt.items == ["vid1"]
    assert meta.finished["video_state"] == "SCHEDULED"
    tt = sp.episode_posts("0101")["tiktok"]
    assert tt["state"] == "scheduled" and tt["by"] == f"series:{S}"   # TikTok: waits for its time (gateway sends it)
    assert sp.state(S)["playlist"]["id"] == "PLseries0001"
    assert gsp.tick(tasks)["scheduled"] == [f"{S}:2"]
    with http.client(httpx.MockTransport(_router(yt, FakeMeta()))) as c:
        sp.post_episode(S, 2, client=c)
    d2 = yt.meta[1]["snippet"]["description"]
    assert "Phần trước: https://www.youtube.com/shorts/vid1" in d2 and "list=PLseries0001" in d2
    assert yt.playlists == 1 and yt.items == ["vid1", "vid2"]       # same playlist, in order
    upd = yt.updates[-1]
    assert upd["id"] == "vid1" and "Phần tiếp: https://www.youtube.com/shorts/vid2" in upd["snippet"]["description"]
    assert upd["snippet"]["title"] and upd["snippet"]["categoryId"]
    assert "Phần tiếp" in sp.episode_posts("0101")["youtube"]["text"]
    at2 = dt.datetime.fromisoformat(sp.state(S)["slots"]["2"]["at"])
    assert at2 == start + dt.timedelta(hours=3)


def test_a_blocked_episode_pauses_and_nothing_goes_out(S, tmp_path):
    _on(S)
    tasks = FakeTasks()
    gsp.tick(tasks)
    tokens.save_token("facebook", None)                            # Facebook not connected any more
    with http.client(httpx.MockTransport(_router(FakeYT(), FakeMeta()))) as c, pytest.raises(sp.SeriesPublishError):
        sp.post_episode(S, 1, client=c)
    assert "Facebook" in sp.state(S)["paused"] and record.load("0101")["posts"] == []
    assert gsp.tick(tasks)["scheduled"] == []                        # paused → nothing more


def test_failed_post_pauses_then_skip_moves_on(S):
    _on(S, platforms=["tiktok"])
    tasks = FakeTasks()
    gsp.tick(tasks)
    sp.post_episode(S, 1)                                             # TikTok: queued only, no network
    p = sp.episode_posts("0101")["tiktok"]
    record.update("0101", p["id"], state="failed", error="Lỡ giờ hẹn")
    out = gsp.tick(tasks)
    assert out["paused"] == [S] and "Lỡ giờ hẹn" in sp.state(S)["paused"]
    sp.act(S, "skip", 1)
    assert gsp.tick(tasks)["scheduled"] == [f"{S}:2"]


def test_cancel_unschedules_and_switches_off(S):
    _on(S, platforms=["tiktok"])
    gsp.tick(FakeTasks())
    sp.post_episode(S, 1)
    out = sp.act(S, "cancel")
    assert out["cancelled"] == 1 and sp.episode_posts("0101")["tiktok"]["state"] == "cancelled"
    assert not sp.on(series.load(S))


def test_links_line():
    t = "Mô tả.\nPhần trước / phần tiếp: (dán link khi đăng)\n#a"
    assert sp.links(t, "https://y/1", None, "https://l") == "Mô tả.\nPhần trước: https://y/1 · Cả series: https://l\n#a"
    again = sp.links(sp.links(t, "https://y/1"), None, "https://y/3")
    assert "Phần trước: https://y/1 · Phần tiếp: https://y/3" in again and again.count("Phần") == 2
    assert sp.links("Không có chỗ.", None, None, None) == "Không có chỗ."


def test_series_publish_task_needs_a_slot(S):
    _on(S)
    with pytest.raises(T.TaskError):
        T.KINDS["series_publish"].build({"sid": S, "n": 1})
    gsp.tick(FakeTasks())
    spec = T.KINDS["series_publish"].build({"sid": S, "n": 1})
    assert spec.argv == ["./scripts/publish.sh", "series-post", S, "1"] and spec.job_id == "0101"
    with pytest.raises(T.TaskError):
        T.KINDS["series_publish"].build({"sid": "../x", "n": 1})


def test_published_episode_is_not_posted_again(S):
    _on(S, platforms=["tiktok"])
    gsp.tick(FakeTasks())
    assert sp.post_episode(S, 1)["posted"] == ["tiktok"]
    assert sp.post_episode(S, 1)["posted"] == []                     # a re-run of the task does nothing twice
    assert len(record.load("0101")["posts"]) == 1
    assert run.LIVE                                                   # (import used)


# ── a cut upload (the series-post task stopped half-way) and the YouTube quota ─────────────────────────────────────
def _cut(job, platform="youtube", publish_at=None):
    return record.add(job, platform, 1, by="series:S01", publish_at=publish_at,
                      upload={"session": "https://upload.test/v9", "offset": 100, "size": 1234})


def test_cut_upload_is_sent_again_then_pauses(S):
    """0021-like: the gateway restarted while episode 1 was uploading. The tick sends the episode again (the task
    continues the upload); still cut after RESUME_TRIES → the series' publishing pauses and the owner is told."""
    _on(S, platforms=["youtube"])
    tasks, told = FakeTasks(), []
    gsp.tick(tasks)
    _cut("0101")
    for _ in range(gsp.RESUME_TRIES):
        assert gsp.tick(tasks, notify=lambda j, t: told.append(t))["retried"] == [f"{S}:1"]
    out = gsp.tick(tasks, notify=lambda j, t: told.append(t))
    assert out["paused"] == [S] and "bị ngắt" in sp.state(S)["paused"] and told and "dừng tự đăng" in told[-1]
    assert len(tasks.submitted) == 1 + gsp.RESUME_TRIES                       # never more than that
    sp.act(S, "retry", 1)                                                    # the person: Thử lại → sent again
    assert gsp.tick(tasks)["retried"] == [f"{S}:1"] and not sp.state(S)["paused"]


def test_retry_continues_a_cut_upload_with_its_own_time(S):
    data, start = _on(S, platforms=["youtube"])
    gsp.tick(FakeTasks())
    slot_at = sp.state(S)["slots"]["1"]["at"]
    cut = _cut("0101", publish_at=slot_at)
    yt = FakeYT()
    yt.meta.append({"status": {"privacyStatus": "private", "publishAt": slot_at}})   # what the cut session was opened with
    with http.client(httpx.MockTransport(_router(yt, FakeMeta()))) as c:
        out = sp.post_episode(S, 1, client=c)
    assert out["posted"] == ["youtube"] and yt.videos == 0                      # continued: no new upload session
    [p] = record.load("0101")["posts"]
    assert p["id"] == cut["id"] and p["state"] == "scheduled" and p["publish_at"] == slot_at


def test_cut_upload_whose_time_passed_is_posted_again_for_the_new_slot(S):
    _on(S, platforms=["youtube"])
    gsp.tick(FakeTasks())
    past = (dt.datetime.now(UTC) - dt.timedelta(minutes=5)).replace(microsecond=0).isoformat()
    st = sp.state(S)
    st["slots"]["1"]["at"] = past
    sp.save_state(S, st)
    _cut("0101", publish_at=past)
    yt = FakeYT()
    with http.client(httpx.MockTransport(_router(yt, FakeMeta()))) as c:
        out = sp.post_episode(S, 1, client=c)
    old, new = record.load("0101")["posts"]
    assert old["state"] == "failed" and "giờ hẹn đã qua" in old["error"]
    assert out["posted"] == ["youtube"] and yt.videos == 1 and new["state"] == "scheduled"
    assert dt.datetime.fromisoformat(new["publish_at"]) > dt.datetime.now(UTC)      # the shifted slot, not the past one


def test_cut_tiktok_is_sent_now(S, monkeypatch):
    _on(S, platforms=["tiktok"])
    gsp.tick(FakeTasks())
    cut = _cut("0101", "tiktok", publish_at=(dt.datetime.now(UTC) - dt.timedelta(minutes=1)).isoformat())
    sent = []
    monkeypatch.setattr(run, "post_due", lambda job, pid, client=None: sent.append(pid) or record.update(job, pid, state="inbox"))
    assert sp.post_episode(S, 1)["posted"] == ["tiktok"] and sent == [cut["id"]]


def test_youtube_quota_waits_for_the_reset_instead_of_pausing(S, monkeypatch):
    """A 10-episode series uses ~1 700 units an episode: the quota of the day ends around episode 6 — a normal limit:
    the episode waits for 0h Pacific (no pause, no message), then goes on by itself."""
    from services.publish import state as pstate
    _on(S, platforms=["youtube"])
    tasks = FakeTasks()
    gsp.tick(tasks)
    pstate.add_quota(9990)
    with http.client(httpx.MockTransport(_router(FakeYT(), FakeMeta()))) as c:
        out = sp.post_episode(S, 1, client=c)
    st = sp.state(S)
    assert out["waiting"] == "quota" and not st["paused"] and st["wait_quota"]["n"] == 1
    assert gsp.tick(tasks) == {"scheduled": [], "paused": [], "retried": []}          # same day: waits quietly
    tomorrow = dt.datetime.now(UTC) + dt.timedelta(days=1)
    assert gsp.tick(tasks, now=tomorrow)["retried"] == [f"{S}:1"] and sp.state(S)["wait_quota"] is None


def test_mark_never_rounds_down():
    """12:10:30 + nothing → 12:15 (not 12:10): a shifted slot must keep its 15 minutes lead, else preflight refuses it
    and the series pauses (this failed ~1 time in 5, depending on the clock's seconds)."""
    t = dt.datetime(2026, 11, 25, 12, 10, 30, tzinfo=UTC)
    assert sp._mark(t) == dt.datetime(2026, 11, 25, 12, 15, tzinfo=UTC)
    assert sp._mark(t.replace(second=0)) == t.replace(second=0)
    assert sp._mark(t.replace(minute=11, second=0)) == dt.datetime(2026, 11, 25, 12, 15, tzinfo=UTC)
    for s in range(0, 60, 7):
        x = dt.datetime(2026, 11, 25, 12, 7, s, tzinfo=UTC)
        assert sp._mark(x) >= x


class LimitYT(FakeYT):
    """YouTube answering "uploadLimitExceeded" (the channel's own daily limit) until `ok` is set."""
    ok = False

    def __call__(self, req):
        if str(req.url).startswith("https://www.googleapis.com/upload/youtube/v3/videos") and not self.ok:
            return httpx.Response(400, json={"error": {"code": 400, "message": "The user has exceeded the number of videos they may upload.",
                                                       "errors": [{"reason": "uploadLimitExceeded", "domain": "youtube.video"}]}})
        return super().__call__(req)


def test_channel_upload_limit_waits_and_tries_again(S):
    _on(S, platforms=["youtube"])
    tasks = FakeTasks()
    gsp.tick(tasks)
    yt = LimitYT()
    with http.client(httpx.MockTransport(_router(yt, FakeMeta()))) as c:
        out = sp.post_episode(S, 1, client=c)
    st = sp.state(S)
    assert out["waiting"] == "upload_limit" and st["paused"] is None and st["wait_limit"]["n"] == 1
    until = dt.datetime.fromisoformat(st["wait_limit"]["until"])
    assert dt.timedelta(hours=2, minutes=59) < until - dt.datetime.now(UTC) <= dt.timedelta(hours=3)
    tasks.submitted.clear()
    assert gsp.tick(tasks) == {"scheduled": [], "paused": [], "retried": []}           # waiting: not paused, nothing else
    assert gsp.tick(tasks, now=until + dt.timedelta(minutes=1))["retried"] == [f"{S}:1"]
    yt.ok = True
    with http.client(httpx.MockTransport(_router(yt, FakeMeta()))) as c:
        assert sp.post_episode(S, 1, client=c)["posted"] == ["youtube"]
    assert sp.state(S)["wait_limit"] is None and sp.complete("0101", ["youtube"])


def test_upload_limit_for_a_day_then_pauses_readably(S):
    _on(S, platforms=["youtube"])
    gsp.tick(FakeTasks())
    st = sp.state(S)
    st["wait_limit"] = {"n": 1, "until": None, "tries": sp.LIMIT_TRIES}
    sp.save_state(S, st)
    with http.client(httpx.MockTransport(_router(LimitYT(), FakeMeta()))) as c, pytest.raises(http.PublishHTTPError):
        sp.post_episode(S, 1, client=c)
    paused = sp.state(S)["paused"]
    assert "giới hạn số video tải lên" in paused and "{" not in paused
