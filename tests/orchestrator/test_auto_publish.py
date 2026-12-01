"""Tự đăng chọn lúc tạo video (ADR-0036): the gateway tick posts only a job a person turned on in the app, only after a
person approved the final cut ("Duyệt & đăng"), only once, and only when the checks before posting pass."""

import json

import pytest

from libs.common import ports
from libs.contracts import pipeline
from libs.contracts import publish_auto as auto
from services.orchestrator import auto_publish
from services.orchestrator.tasks import TaskError

JOB = "0042"


class Tasks:
    def __init__(self, busy=False):
        self.sent, self.busy = [], busy

    def submit(self, kind, params, busy_jobs=set):
        if self.busy:
            raise TaskError("busy")
        self.sent.append((kind, params))
        return {"id": len(self.sent)}


class Pub:
    def __init__(self, ok=True):
        self.ok, self.asked = ok, []

    def preflight_check(self, job, platforms, **kw):
        self.asked.append((job, platforms, kw))
        return {"ok": self.ok, "blocks": [] if self.ok else ["QA caption chưa đạt"], "posts": {}}


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    d = tmp_path / JOB
    d.mkdir()
    (d / "brief.json").write_text(json.dumps({"topic": "x"}), encoding="utf-8")
    pub = Pub()
    monkeypatch.setattr(ports, "publish", lambda: pub)
    return d, pub


def _finish(d, approved_by="auto"):
    for st in pipeline.stage_names(JOB):
        (d / f"checkpoint_{st}.json").write_text(json.dumps(
            {"stage": st, "status": "completed", "human_approved": approved_by == "human" and st in ("compose",),
             "approved_by": approved_by if st == "compose" else "auto"}), encoding="utf-8")


def _tick(tasks, notes=None):
    return auto_publish.tick(tasks, jobs=lambda: [JOB, "0001"], notify=lambda j, t: (notes if notes is not None else []).append(t))


def test_waits_for_the_job_then_for_duyet_va_dang_then_posts_once(job):
    d, pub = job
    auto.enable(JOB, ["tiktok", "youtube"], {"youtube": "public"}, None)
    tasks, notes = Tasks(), []
    assert _tick(tasks, notes) == {"started": [], "waiting_approval": [], "blocked": []}        # not finished
    _finish(d)                                                                               # compose approved_by auto
    assert _tick(tasks, notes)["waiting_approval"] == [JOB]
    assert _tick(tasks, notes)["waiting_approval"] == [] and len(notes) == 1                 # told once
    assert "Duyệt & đăng" in notes[0] and tasks.sent == [] and pub.asked == []
    auto.approve(JOB)
    assert _tick(tasks, notes)["started"] == [JOB]
    assert tasks.sent == [("publish", {"job": JOB, "to": "youtube,tiktok", "confirmed": "1", "privacy": {"youtube": "public"}})]
    assert pub.asked[0][2]["confirmed"] is True
    assert auto.load(JOB)["state"] == "started" and auto.load(JOB)["task"] == 1
    _tick(tasks, notes)
    assert len(tasks.sent) == 1                                                              # never twice


def test_final_stage_approved_by_a_person_posts_without_the_button(job):
    d, _ = job
    auto.enable(JOB, ["facebook"], {}, "2026-12-07T20:00")
    _finish(d, approved_by="human")
    tasks = Tasks()
    assert _tick(tasks)["started"] == [JOB] and tasks.sent[0][1]["at"] == "2026-12-07T20:00"


def test_blocked_checks_stop_and_tell(job):
    d, pub = job
    pub.ok = False
    auto.enable(JOB, ["youtube"])
    _finish(d)
    auto.approve(JOB)
    tasks, notes = Tasks(), []
    assert _tick(tasks, notes)["blocked"] == [JOB] and tasks.sent == []
    assert auto.load(JOB)["state"] == "blocked" and "QA caption chưa đạt" in auto.load(JOB)["note"] and "tự đăng dừng" in notes[0]


def test_busy_job_is_tried_next_tick(job):
    d, _ = job
    auto.enable(JOB, ["youtube"])
    _finish(d)
    auto.approve(JOB)
    assert _tick(Tasks(busy=True))["started"] == [] and auto.load(JOB)["state"] == "awaiting_approval"
    assert _tick(Tasks())["started"] == [JOB]


def test_not_turned_on_by_a_person_in_the_app_never_posts(job):
    d, pub = job
    _finish(d)
    for who in ({"enabled_by": "agent"}, {"source": "line"}, {"enabled": False}):
        data = {"enabled": True, "enabled_by": "human", "source": "app", "enabled_at": "2026-12-06T00:00:00+00:00",
                "platforms": ["youtube"], "privacy": {}, "at": None, "state": "awaiting_approval", "approved_by": "human"}
        (d / auto.FILE).write_text(json.dumps({**data, **who}), encoding="utf-8")
        tasks = Tasks()
        _tick(tasks)
        assert tasks.sent == [] and pub.asked == [], who
    with pytest.raises(auto.AutoPublishError):
        auto.approve(JOB)


def test_off_and_bad_settings(job):
    auto.enable(JOB, ["youtube"])
    assert auto.disable(JOB)["state"] == "off"
    with pytest.raises(auto.AutoPublishError):
        auto.enable(JOB, [])
    with pytest.raises(auto.AutoPublishError):
        auto.enable(JOB, ["youtube", "myspace"])
    with pytest.raises(auto.AutoPublishError):
        auto.enable(JOB, ["youtube"], {"youtube": "everyone"})
