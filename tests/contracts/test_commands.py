"""Contract of the commands between services (ADR-0020), both sides.

| command      | producer                                                  | consumer                                   |
|--------------|-----------------------------------------------------------|--------------------------------------------|
| Command      | edge: LINE parse_text / parse_postback · bff: the UI acts | orchestrator: Runner.handle()              |
| RenderJob    | orchestrator: outgoing.render_job (runner, task render)   | media: incoming.render_argv                |
| ApproveStage | bff: api.approve_stage (local job, UI button)             | creative: stage_cli.approve_message        |
| PublishPost  | web UI: PublishDialog.js body() (old ui/, not changed)    | orchestrator: task "publish" (tasks.py)    |
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from libs.contracts import commands, messages
from services.bff import api
from services.creative import stage_cli
from services.media import incoming
from services.orchestrator import outgoing
from services.orchestrator import tasks as T

ROOT = Path(__file__).resolve().parents[2]

LINE_TEXTS = ["video 5 mẹo ngủ ngon | Gen Z | 60", "video", "video x | y | 5", "status", "status #2", "resume #0002",
              "tạm dừng #3", "cancel #0002", "cancel #0002 ok", "quota", "help", "?", "duyệt #0004",
              "sửa #0002 s03,s07", "nhạc #0002", "nhạc #0002 ai", "nhạc #0002 1 0:45 65", "nhạc #0002 x y z w",
              "giữ nhạc cũ #0002", "nhạc #0002 hủy", "cách sửa #0017", "cách sửa", "series", "series Tiền Gen Z | 5",
              "series Tiền | 2", "series Tiền | 5 | sinh viên | 60", "xin chào"]
POSTBACKS = ["action=pick&job=0002&angle=a1", "action=approve&job=0002", "action=revise&job=0002&scenes=s03,s07",
             "action=redo&job=0002", "action=cancel&job=0002&confirm=1", "action=music&job=0002&pick=ai",
             "action=series&series=S01&do=approve", "action=fix&job=0017&fix=voice_faster", "action=evil&job=1"]


# ---------------------------------------------------------------- Command
@pytest.mark.parametrize("text", LINE_TEXTS)
def test_line_text_gives_a_valid_command(text):
    messages.validate_as("Command", 1, commands.to_message(commands.parse_text(text)))


@pytest.mark.parametrize("data", POSTBACKS)
def test_line_button_gives_a_valid_command(data):
    messages.validate_as("Command", 1, commands.to_message(commands.parse_postback(data)))


def test_the_commands_bff_and_edge_build_are_valid():
    for cmd in (commands.Command("video", args={"topic": "x", "audience": "y", "duration": 60}),
                commands.Command("music", job="0002", args={"pick": "ai"}), commands.Command("upload")):
        messages.validate_as("Command", 1, commands.to_message(cmd))
    names = set(re.findall(r'Command\("([a-z_]+)"', "".join(p.read_text(encoding="utf-8")
                                                            for p in (ROOT / "services").rglob("*.py"))))
    enum = set(messages._validator("Command", 1).schema["properties"]["name"]["enum"])
    assert names <= enum, names - enum


def test_runner_reads_the_command_example(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    from services.notify import line_api
    from services.orchestrator.runner import Runner
    from services.orchestrator.store import Store
    ex = messages.example("Command", 1)
    assert commands.from_message(ex) == commands.Command("video", args=ex["args"])
    r = Runner(Store(tmp_path / "studio.db"), line_api.LineClient(None), "https://x", "k", script=lambda a, l: 0)
    reply = r.handle(commands.from_message({"version": 1, "name": "help", "job": None, "args": {}}), "U1")
    assert "AI Film Studio" in reply
    with pytest.raises(ValueError):
        commands.from_message({**ex, "version": 2})


# ---------------------------------------------------------------- RenderJob
def test_render_job_is_valid_and_gives_the_argv_of_before():
    for cmd in (outgoing.render_job("0001"), outgoing.render_job("0001", 15)):
        messages.validate_as("RenderJob", 1, cmd)
    assert incoming.render_argv(outgoing.render_job("0001")) == ["./scripts/render.sh", "0001"]
    assert incoming.render_argv(messages.example("RenderJob", 1)) == ["./scripts/render.sh", "0001", "--preview", "15"]
    with pytest.raises(ValueError):
        incoming.render_argv({"version": 2, "job_id": "0001"})


# ---------------------------------------------------------------- ApproveStage
def test_approve_stage_from_the_ui_is_valid_and_creative_reads_it(monkeypatch):
    for cmd in (api.approve_stage("0001", None), api.approve_stage("0001", "a2")):
        messages.validate_as("ApproveStage", 1, cmd)
    seen = []
    monkeypatch.setattr(stage_cli, "approve", lambda *a, **k: seen.append((a, k)) or 0)
    assert stage_cli.approve_message(messages.example("ApproveStage", 1)) == 0
    assert seen == [(("0001", None, "a2"), {"via": "UI"})]


# ---------------------------------------------------------------- PublishPost
def test_the_ui_sends_only_fields_of_publish_post():
    js = (ROOT / "ui/js/components/publish/PublishDialog.js").read_text(encoding="utf-8")
    body = re.search(r"const body = \(\) => \(\{(.*?)\}\);", js, re.S).group(1)
    keys = set(re.findall(r"(\w+):", body)) | {"job", "to"}                 # params = { job: id, ...body(), to: … }
    props = set(messages._validator("PublishPost", 1).schema["properties"])
    assert keys <= props, keys - props
    messages.validate_as("PublishPost", 1, {"job": "0042", "to": "youtube", "caption": 2, "privacy": {"youtube": "public"},
                                            "edits": {}, "at": None, "again": False, "confirmed": True})


def test_the_publish_task_reads_the_publish_post_example(tmp_path, monkeypatch):
    from services.publish import tokens
    envf = tmp_path / ".env"
    envf.write_text("", encoding="utf-8")
    monkeypatch.setattr(tokens, "env_file", lambda: envf)
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path / "data"))
    (tmp_path / "data" / "0001").mkdir(parents=True)
    s = T.KINDS["publish"].build(messages.example("PublishPost", 1))
    assert s.argv[:5] == ["./scripts/publish.sh", "post", "0001", "--to", "youtube,tiktok"]
    assert ["--caption", "2"] == s.argv[s.argv.index("--caption"):][:2] and "--yes" in s.argv and "--edit" in s.argv


def test_every_command_has_a_valid_example():
    assert sorted(messages.COMMANDS) == sorted(n for n, _ in messages.available() if n in messages.COMMANDS)
    for name in messages.COMMANDS:
        messages.validate_as(name, 1, messages.example(name, 1))
