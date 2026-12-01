"""PB7 — hẹn giờ đăng: TikTok chờ trong publish.json rồi gateway đăng đúng giờ, lỡ giờ > 1h thì không đăng; huỷ / đổi giờ
YouTube · Facebook · TikTok. Nền tảng giả (MockTransport), đồng hồ giả."""

import datetime as dt
import json

import httpx
import pytest

import services.orchestrator.tasks as T
from services.orchestrator import publish_tick
from services.publish import record, run, schedule, tokens
from tests.orchestrator.test_gateway import needs_0001
from tests.publish.test_publish_platforms import FakeMeta, FakeTikTok, _c, pub  # noqa: F401 (pub = fixture)

UTC = dt.timezone.utc


def _soon(hours=3):
    return (dt.datetime.now(UTC) + dt.timedelta(hours=hours)).replace(microsecond=0).isoformat()


def _never(req):
    raise AssertionError(f"no request expected, got {req.method} {req.url}")


class FakeTasks:
    def __init__(self, busy=False):
        self.busy, self.submitted = busy, []

    def submit(self, kind, params, busy_jobs=set):
        if self.busy:
            raise T.TaskError("busy")
        self.submitted.append((kind, params))
        return {"id": 1}


def test_tiktok_with_a_time_waits_without_sending_anything(pub):
    tokens.save_token("tiktok", "rft.1")
    with _c(_never) as c:
        post = run.post("0042", "tiktok", at=_soon(), client=c)
    assert post["state"] == "scheduled" and post["publish_at"] and "máy và gateway" in post["note"]
    assert post["upload"]["offset"] == 0


def test_due_post_is_started_late_one_is_missed(pub):
    tokens.save_token("tiktok", "rft.1")
    with _c(_never) as c:
        a = run.post("0042", "tiktok", at=_soon(1), client=c)
    when = dt.datetime.fromisoformat(a["publish_at"])
    assert schedule.due(when - dt.timedelta(seconds=1)) == []
    tasks, told = FakeTasks(), []
    out = publish_tick.tick(tasks, notify=lambda j, t: told.append(t), now=when + dt.timedelta(minutes=20))
    assert out["started"] == [a["id"]] and tasks.submitted == [("publish_due", {"job": "0042", "post": a["id"]})]
    assert "tới giờ hẹn" in told[0]
    busy = FakeTasks(busy=True)                                                  # job busy → tried again next tick
    assert publish_tick.tick(busy, now=when + dt.timedelta(minutes=21))["started"] == []
    out = publish_tick.tick(FakeTasks(), notify=lambda j, t: told.append(t), now=when + dt.timedelta(hours=2))
    assert out["missed"] == [a["id"]] and "lỡ giờ hẹn" in told[-1]
    p = record.load("0042")["posts"][0]
    assert p["state"] == "failed" and "Lỡ giờ hẹn (2 giờ 0 phút" in p["error"]


def test_post_due_sends_the_recorded_text(pub):
    tokens.save_token("tiktok", "rft.1")
    with _c(_never) as c:
        a = run.post("0042", "tiktok", caption=3, at=_soon(), client=c)
    fake = FakeTikTok()
    with _c(fake) as c:
        done = run.post_due("0042", a["id"], client=c)
    assert done["state"] == "inbox" and done["text"].startswith("TikTok ba") and fake.inits == 1
    with pytest.raises(run.ScheduleError):
        run.post_due("0042", a["id"])                                            # not waiting any more


def test_post_due_refuses_when_the_release_changed(pub, tmp_path):
    tokens.save_token("tiktok", "rft.1")
    with _c(_never) as c:
        a = run.post("0042", "tiktok", at=_soon(), client=c)
    rel = tmp_path / "data" / "0042" / "release.json"
    rel.write_text(json.dumps({"current": 2, "releases": [{"v": 1, "at": "x", "by": "", "note": ""},
                                                          {"v": 2, "at": "y", "by": "", "note": ""}], "draft": None}))
    with _c(_never) as c, pytest.raises(Exception, match="Bản phát hành đã đổi"):
        run.post_due("0042", a["id"], client=c)
    assert record.load("0042")["posts"][0]["state"] == "failed"


def test_cancel_and_reschedule_tiktok(pub):
    tokens.save_token("tiktok", "rft.1")
    with _c(_never) as c:
        a = run.post("0042", "tiktok", at=_soon(), client=c)
    later = _soon(5)
    assert run.reschedule("0042", a["id"], later)["publish_at"] == later
    with pytest.raises(run.ScheduleError, match="15 phút"):
        run.reschedule("0042", a["id"], _soon(0.1))
    assert run.cancel("0042", a["id"])["state"] == "cancelled"
    with pytest.raises(run.ScheduleError):
        run.cancel("0042", a["id"])


def test_youtube_reschedule_and_cancel_update_status(pub):
    tokens.save_token("youtube", "1//rt")
    rec = record.add("0042", "youtube", 1, state="scheduled", remote_id="vid1", publish_at=_soon(), ai_label=True)
    sent = []

    def google(req):
        if str(req.url).startswith("https://oauth2.googleapis.com/token"):
            return httpx.Response(200, json={"access_token": "ya29.x"})
        assert req.method == "PUT" and req.url.params["part"] == "status"
        sent.append(json.loads(req.content))
        return httpx.Response(200, json={"id": "vid1"})

    later = _soon(6)
    with _c(google) as c:
        run.reschedule("0042", rec["id"], later, client=c)
        done = run.cancel("0042", rec["id"], client=c)
    assert sent[0]["status"] == {"privacyStatus": "private", "publishAt": later, "selfDeclaredMadeForKids": False,
                                 "containsSyntheticMedia": True}
    assert "publishAt" not in sent[1]["status"] and done["state"] == "cancelled" and "riêng tư" in done["note"]


def test_facebook_cancel_deletes_and_cannot_move(pub):
    tokens.save_token("facebook", "EAApage777")
    rec = record.add("0042", "facebook", 1, state="scheduled", remote_id="v900", publish_at=_soon())
    with pytest.raises(run.ScheduleError, match="Huỷ hẹn rồi hẹn lại"):
        run.reschedule("0042", rec["id"], _soon(5))
    calls = []

    def meta(req):
        calls.append((req.method, req.url.path))
        return httpx.Response(200, json={"success": True})

    with _c(meta) as c:
        done = run.cancel("0042", rec["id"], client=c)
    assert calls == [("DELETE", "/v26.0/v900")] and done["state"] == "cancelled"


def test_past_youtube_schedule_is_asked_again(pub, monkeypatch):
    rec = record.add("0042", "youtube", 1, state="scheduled", remote_id="vid1",
                     publish_at=(dt.datetime.now(UTC) - dt.timedelta(minutes=5)).isoformat())
    asked = []
    monkeypatch.setattr(run, "refresh", lambda job, pid, client=None: asked.append(pid))
    monkeypatch.setattr(publish_tick, "_asked", {})
    assert publish_tick.tick(FakeTasks())["refreshed"] == [rec["id"]]
    assert publish_tick.tick(FakeTasks())["refreshed"] == []                     # not again within 10 minutes
    assert asked == [rec["id"]]


def test_publish_due_task_accepts_only_a_waiting_post(pub):
    tokens.save_token("tiktok", "rft.1")
    with _c(_never) as c:
        a = run.post("0042", "tiktok", at=_soon(), client=c)
    spec = T.KINDS["publish_due"].build({"job": "0042", "post": a["id"]})
    assert spec.argv == ["./scripts/publish.sh", "post-due", "0042", a["id"]] and spec.job_id == "0042"
    for bad in ({"post": "p00000000"}, {"post": "../x"}):
        with pytest.raises(T.TaskError):
            T.KINDS["publish_due"].build({"job": "0042", **bad})


def test_api_cancel_and_reschedule(client):  # noqa: F811
    tokens.save_token("tiktok", "rft.1")
    with _c(_never) as c:
        a = run.post("0042", "tiktok", at=_soon(), client=c)
    from zoneinfo import ZoneInfo                                               # naive = publish.timezone, any machine
    later = (dt.datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")) + dt.timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M")
    r = client.post(f"/api/jobs/0042/post/{a['id']}/reschedule", json={"at": later})
    assert r.status_code == 200 and r.json()["post"]["publish_at"].endswith("+07:00")
    assert client.post(f"/api/jobs/0042/post/{a['id']}/reschedule", json={"at": "2020-01-01T00:00"}).status_code == 409
    assert client.post("/api/jobs/0042/post/pdeadbeef/cancel").status_code == 404
    assert client.post("/api/jobs/0042/post/x/cancel").status_code == 404
    assert client.post(f"/api/jobs/0042/post/{a['id']}/cancel").json()["post"]["state"] == "cancelled"


from tests.publish.test_publish_platforms import client  # noqa: E402,F401  (fixture)


# ── acceptance 9.3: nothing is posted without a person (docs/PUBLISH-PLAN.md §1) ─────────────────────────────────────
POSTING_CALLERS = {"services/publish/publish.py",          # the CLI: run only by a person, or by the task a person confirmed
                   "services/publish/series_publish.py"}         # series tự đăng: only when a person switched it on (sp.on, PB8)


def test_only_the_cli_posts_and_only_a_person_starts_it():
    """Static: run.post / run.post_due are called from the CLI only; the task "publish" is never submitted by code
    (only POST /api/tasks from the dialog); "publish_due" only by the scheduler, for a post a person scheduled."""
    import re
    from pathlib import Path

    from libs.platform import PROJECT_ROOT
    callers, submits = set(), set()
    for f in [*PROJECT_ROOT.glob("services/**/*.py"), *PROJECT_ROOT.glob("libs/**/*.py")]:
        rel = f.relative_to(PROJECT_ROOT).as_posix()
        src = Path(f).read_text(encoding="utf-8")
        if re.search(r"\brun\.post(_due)?\(", src):
            callers.add(rel)
        for m in re.finditer(r"submit\(\s*[\"']((?:series_)?publish\w*)[\"']", src):
            submits.add((rel, m.group(1)))
    assert callers == POSTING_CALLERS
    # ADR-0036: + "publish" from the tự đăng tick, for a job a person turned it on for and approved the final cut of
    assert submits == {("services/orchestrator/publish_tick.py", "publish_due"), ("services/orchestrator/series_publish.py", "series_publish"),
                       ("services/orchestrator/auto_publish.py", "publish")}
    sp_src = (PROJECT_ROOT / "services" / "publish" / "series_publish.py").read_text(encoding="utf-8")
    body = sp_src[sp_src.index("def post_episode("):]
    assert body.index("if not on(data)") < body.index("run.post(")      # never posts for a series nobody switched on
    ap_src = (PROJECT_ROOT / "services" / "orchestrator" / "auto_publish.py").read_text(encoding="utf-8")
    sub = ap_src.index('tasks.submit("publish"')                       # only after: on by a person, final cut by a person
    assert ap_src.index("auto.active(data)") < ap_src.index("auto.final_by_human(job, data)") < sub


@needs_0001
def test_auto_approved_job_runs_to_done_and_never_posts(tmp_path, monkeypatch):
    """Acceptance 9.3 for real: a job in tự duyệt runs its whole pipeline (fake Claude / tools) to done, the scheduler
    ticks after it — with every platform connected — and nothing goes out: no request, no post, no publish task."""
    from tests.orchestrator.test_gateway import _auto_runner
    from tests.publish.test_publish import ALL_KEYS
    from services.notify.commands import parse_text
    from services.orchestrator import auto_approve

    for k in ALL_KEYS:
        monkeypatch.delenv(k, raising=False)
    envf = tmp_path / ".env"
    envf.write_text("".join(f"{k}=val-{k.lower()}-123456\n" for k in ALL_KEYS), encoding="utf-8")   # all connected
    monkeypatch.setattr(tokens, "env_file", lambda: envf)
    sent = []
    monkeypatch.setattr(httpx.Client, "send", lambda self, req, **kw: sent.append(req) or _never(req))
    r, store, _calls = _auto_runner(tmp_path, monkeypatch)
    assert "#0002" in r.handle(parse_text("video Đêm nay khi bạn ngủ, não bạn làm gì?"), "Uowner")
    auto_approve.set_mode("0002", True, "test")
    for _ in range(5):
        r.tick()
    assert store.get("0002")["state"] == "done", store.get("0002")
    tasks = FakeTasks()
    out = publish_tick.tick(tasks)
    assert sent == [] and tasks.submitted == [] and out == {"started": [], "missed": [], "refreshed": []}
    assert record.load("0002")["posts"] == []


def test_processing_and_inbox_posts_are_asked_again_by_age(pub, monkeypatch):
    """A post left "processing" after the upload (job 0013: YouTube said processed minutes later, the dialog still showed
    "Đang xử lý") is asked again by the gateway: every minute the first hour, then slower; an inbox draft every 30 min."""
    now = dt.datetime.now(UTC)
    for platform, st, age in (("youtube", "processing", dt.timedelta(minutes=5)), ("facebook", "processing", dt.timedelta(hours=5)),
                              ("tiktok", "inbox", dt.timedelta(days=2)), ("youtube", "processing", dt.timedelta(days=5))):
        r = record.add("0042", platform, 1, remote_id="x")
        record.update("0042", r["id"], state=st)
        f = record.path("0042")
        d = json.loads(f.read_text())
        d["posts"][-1]["updated"] = (now - age).isoformat(timespec="seconds")
        f.write_text(json.dumps(d))
    got = {(p["platform"], e) for _j, p, e in schedule.to_refresh(now)}
    assert got == {("youtube", 60), ("facebook", 600), ("tiktok", schedule.INBOX_EVERY)}   # 5 days old: button only
    asked = []
    monkeypatch.setattr(run, "refresh", lambda job, pid, client=None: asked.append(pid))
    publish_tick._asked.clear()
    out = publish_tick.tick(FakeTasks(), now=now)
    assert len(out["refreshed"]) == 3
    assert publish_tick.tick(FakeTasks(), now=now)["refreshed"] == []                       # not again within the interval


def test_tiktok_cut_while_sent_at_its_time_is_sent_again(pub):
    """The gateway restarted while a due TikTok post was being sent: the tick sends it again (RESEND_TRIES), then marks
    it failed and tells the owner. The dialog may also continue it ("now" is its time already)."""
    now = dt.datetime.now(UTC)
    r = record.add("0042", "tiktok", 1, publish_at=(now - dt.timedelta(minutes=20)).isoformat(),
                   upload={"session": "https://up.tt/1", "offset": 5, "size": 10})
    f = record.path("0042")
    d = json.loads(f.read_text())
    d["posts"][0]["updated"] = (now - dt.timedelta(minutes=10)).isoformat(timespec="seconds")
    f.write_text(json.dumps(d))
    from services.publish import preflight
    assert preflight.resume_time_ok(record.load("0042")["posts"][0], None)            # due already: "now" continues it
    publish_tick._resent.clear()
    tasks, told = FakeTasks(), []
    for _ in range(publish_tick.RESEND_TRIES):
        assert publish_tick.tick(tasks, now=now)["started"] == [r["id"]]
    publish_tick.tick(tasks, now=now, notify=lambda j, t: told.append(t))
    p = record.load("0042")["posts"][0]
    assert p["state"] == "failed" and told and len(tasks.submitted) == publish_tick.RESEND_TRIES


def test_a_cut_series_tiktok_post_is_left_to_the_series(pub):
    """A series episode's TikTok post cut half-way is the series' job (services/orchestrator/series_publish.py: resend, then pause +
    one message) — the single-post scheduler does not send it too, nor tell the owner a second time."""
    now = dt.datetime.now(UTC)
    record.add("0042", "tiktok", 1, by="series:S01", publish_at=(now - dt.timedelta(minutes=20)).isoformat(),
               upload={"session": "https://up.tt/1", "offset": 5, "size": 10})
    f = record.path("0042")
    d = json.loads(f.read_text())
    d["posts"][0]["updated"] = (now - dt.timedelta(minutes=10)).isoformat(timespec="seconds")
    f.write_text(json.dumps(d))
    assert schedule.cut(now) == []
