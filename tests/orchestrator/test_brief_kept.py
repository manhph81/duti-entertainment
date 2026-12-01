"""2026-12-10: "Tôi nhập 1 chủ đề, sau khi chạy job thì chủ đề đã bị thay đổi" — with a channel picked, the # KÊNH block
(the channel's audience) led the model to rewrite the topic at intake. The skill says keep the topic the person entered,
but only the studio's own keys (BRIEF_FIXED) were put back. The topic entered stays; an empty one the model writes."""
import json
from pathlib import Path

from services.notify import line_api
from services.orchestrator.runner import ClaudeResult, Runner
from services.orchestrator.store import Store
from services.orchestrator import job as jobcli


def _intake(tmp_path: Path, jid: str, rewrite: dict) -> dict:
    store = Store(tmp_path / "studio.db")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=None, script=lambda a, l: 0)

    def model(prompt, _t):
        b = json.loads((tmp_path / jid / "brief.json").read_text(encoding="utf-8"))
        (tmp_path / jid / "brief.json").write_text(json.dumps({**b, **rewrite}, ensure_ascii=False), encoding="utf-8")
        return ClaudeResult(True, "ok")
    r.claude = model
    with __import__("libs.contracts.engines", fromlist=["using"]).using("claude", "", jid, "intake") as call:
        r._creative_run({"job_id": jid}, "intake", None, {"engine": "claude", "model": ""}, call)
    return json.loads((tmp_path / jid / "brief.json").read_text(encoding="utf-8"))


def _new(tmp_path: Path, **brief) -> str:
    jid = f"{int(jobcli.next_job_id()):04d}"
    (tmp_path / jid).mkdir()
    (tmp_path / jid / "brief.json").write_text(json.dumps(brief, ensure_ascii=False), encoding="utf-8")
    return jid


def test_the_topic_the_person_entered_survives_intake(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    jid = _new(tmp_path, topic="Con ăn vạ", audience="Một bà mẹ 29 tuổi ở thành phố", duration_s=60, channel="tre-em")
    got = _intake(tmp_path, jid, {"topic": "Con ăn vạ, chống đối – nguyên nhân và cách xử lý khoa học",
                                  "duration_s": 45, "goal": "hiểu con", "tone": "ấm", "platforms": ["tiktok"]})
    assert got["topic"] == "Con ăn vạ" and got["channel"] == "tre-em"
    assert got["goal"] == "hiểu con" and got["tone"] == "ấm" and got["duration_s"] == 45   # what intake is for: as before


def test_an_empty_topic_is_written_by_the_model(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    jid = _new(tmp_path, topic="", audience="Gen Z", duration_s=60)
    got = _intake(tmp_path, jid, {"topic": "5 sự thật về giấc ngủ", "goal": "ngủ sớm", "platforms": ["tiktok"]})
    assert got["topic"] == "5 sự thật về giấc ngủ"


def test_the_studio_keys_are_put_back_before_the_schema_check(tmp_path: Path, monkeypatch):
    """Job 0064 (qwen3:8b): the intake wrote channel "sống-khéo" (the channel's name, not its id doi-song) and a cast
    ["nữ-chính"] on a facts video; the schema refused it 4 times — the studio's keys were only put back after a step
    that passed. Now: put back before the check; a studio key the job did not have is dropped."""
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    jid = _new(tmp_path, topic="Thấu chi hay thẻ tín dụng?", audience="Bạn 23 tuổi", duration_s=60, language="vi",
               channel="doi-song")
    got = _intake(tmp_path, jid, {"channel": "sống-khéo", "cast": ["nữ-chính"], "pipeline": "shorts-viral", "aspect": "9:16",
                                  "mode": "facts", "goal": "hiểu thấu chi", "platforms": ["tiktok"]})
    assert got["channel"] == "doi-song" and got["goal"] == "hiểu thấu chi"
    assert not {"cast", "pipeline", "aspect", "mode"} & got.keys()
    from services.orchestrator import checkpoint
    assert checkpoint.read(jid, "intake")["status"] == "completed"
