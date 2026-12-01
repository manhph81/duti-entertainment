"""ADR-0064: "Chấp nhận rủi ro QA" — a creative step given up on its QA, written by a model of this machine (Ollama) and
valid, can be let go on by a PERSON (job 0064, 2026-12-10: qwen3:8b, the script rewritten ~145 times, a new blocking
issue each run). Posting then warns and never happens by itself; a dead source link is never printed."""
import json
from pathlib import Path

import pytest

from libs.contracts import accepted_risks
from services.notify import line_api
from services.notify.commands import Command
from services.orchestrator import checkpoint, fixes
from services.orchestrator import job as jobcli
from services.orchestrator import runner as runner_mod
from services.orchestrator.runner import ClaudeResult, Runner
from services.orchestrator.store import Store

SCRIPT = {"title": "Thấu chi hay thẻ tín dụng?", "duration_s": 50.8,
          "sections": [{"id": "hook", "kind": "hook", "start_s": 0, "end_s": 4, "narration": "Cần gấp 3 triệu?"}]}
BLOCKS = [{"level": "BLOCK", "rule": "duration", "message": "Thời lượng ước tính 50.8s lệch 15% so với 60s"},
          {"level": "BLOCK", "rule": "structure", "message": "Cấu trúc … — kết bằng cta"},
          {"level": "WARN", "rule": "hook", "message": "Hook chỉ 47/100"}]


@pytest.fixture
def job(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    jobcli.main(["new", "Thấu chi hay thẻ tín dụng?", "--audience", "Gen Z", "--id", "0064"])
    d = tmp_path / "0064"
    (d / "script.json").write_text(json.dumps(SCRIPT, ensure_ascii=False), encoding="utf-8")
    (d / "qa").mkdir(exist_ok=True)
    (d / "qa" / "script_review.json").write_text(json.dumps({"score": 50, "passed": False, "issues": BLOCKS}), encoding="utf-8")
    store = Store(tmp_path / "studio.db")
    store.add("0064", "U1")
    store.update("0064", state="failed", stage="script", reason="qa_failed")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)
    return d, store, r


def _ids(stage: str = "script") -> list[str]:
    return [o["id"] for o in fixes.options("0064", stage, "qa_failed")]


def test_the_button_is_offered_only_for_a_valid_output_of_a_model_of_this_machine(job, monkeypatch):
    d, _, r = job
    assert _ids() == ["retry_script"]                                          # no record of who wrote it: as before
    r._note_qa_failed("0064", "script", "local", "qwen3:8b", ["[BLOCK] x", "Điểm 50/100, cần ≥ 85"])
    rec = json.loads((d / "qa" / "qa_failed.json").read_text(encoding="utf-8"))
    assert rec["valid"] and rec["model"] == "qwen3:8b" and rec["issues"] == [b["message"] for b in BLOCKS[:2]]
    opts = fixes.options("0064", "script", "qa_failed")
    assert [o["id"] for o in opts] == ["retry_script", "accept_qa"]
    acc = opts[1]
    assert not acc["recommended"] and opts[0]["recommended"] and "qwen3:8b" in acc["effect"] and "2 lỗi chặn" in acc["effect"]
    r._note_qa_failed("0064", "script", "local", None, ["[BLOCK] x"])           # Ollama chosen by the machine: local too
    assert "accept_qa" in _ids()
    for engine, model in (("local", "api:21de53b9:gemini-3.7-flash"), ("claude", "sonnet")):
        r._note_qa_failed("0064", "script", engine, model, ["[BLOCK] x"])
        assert _ids() == ["retry_script"]                                      # an API model / Claude: rewrite or change model
    (d / "script.json").write_text('{"sections": [', encoding="utf-8")         # broken JSON: the next steps would break
    r._note_qa_failed("0064", "script", "local", "qwen3:8b", ["[BLOCK] x"])
    assert _ids() == ["retry_script"]
    assert "accept_qa" not in _ids("research") and fixes.options("0064", "script", "tool_error") == []
    (d / "research_brief.json").write_text("{}", encoding="utf-8")             # reads, but not the research schema
    r._note_qa_failed("0064", "research", "local", "qwen3:8b", ["research: fact f01 có link nguồn không mở được"])
    assert _ids("research") == []
    monkeypatch.setattr(runner_mod, "validate", lambda name, data: None)       # a research the schema takes
    for stage in ("research", "proposal"):
        (d / "proposal.json").write_text("{}", encoding="utf-8")
        r._note_qa_failed("0064", stage, "local", "qwen3:8b", ["research: fact f01 có link nguồn không mở được"])
        assert _ids(stage) == (["accept_qa"] if stage == "research" else [])   # never the angle gate


def test_a_person_accepts_once_more_on_line_then_the_job_goes_on(job):
    d, store, r = job
    r._note_qa_failed("0064", "script", "local", "qwen3:8b", ["[BLOCK] x"])
    reply = r.handle(Command("fix", job="0064", args={"fix": "accept_qa"}), "U1")
    assert "Tôi chấp nhận" in reply and store.get("0064")["state"] == "failed"
    assert "fix=accept_qa&confirm=1" in json.dumps(r.line.sent[-1], ensure_ascii=False)
    reply = r.handle(Command("fix", job="0064", args={"fix": "accept_qa", "confirm": "1"}), "U1")
    assert "chấp nhận rủi ro QA" in reply and "không tự đăng" in reply
    cp = checkpoint.read("0064", "script")
    assert cp["status"] == "completed" and cp["human_approved"] is True and cp["approved_by"] == "human"
    assert "chấp nhận rủi ro QA (2 lỗi chặn, model qwen3:8b)" in cp["feedback"]
    assert store.get("0064")["state"] == "queued"
    acc = accepted_risks.active("0064")["script"]
    assert acc["by"] == "human" and acc["model"] == "qwen3:8b" and len(acc["issues"]) == 2 and acc["score"] == 50
    assert accepted_risks.summary("0064") == "Kịch bản (2 lỗi chặn)"
    (d / "script.json").write_text(json.dumps({**SCRIPT, "title": "sửa tay"}, ensure_ascii=False), encoding="utf-8")
    assert accepted_risks.active("0064") == {} and accepted_risks.summary("0064") == ""   # another script: not accepted


def test_a_changed_output_since_the_failure_is_not_accepted(job):
    d, store, r = job
    r._note_qa_failed("0064", "script", "local", "qwen3:8b", ["[BLOCK] x"])
    (d / "script.json").write_text("{", encoding="utf-8")
    reply = r.handle(Command("fix", job="0064", args={"fix": "accept_qa", "confirm": "1"}), "U1")
    assert "không còn dùng được" in reply and store.get("0064")["state"] == "failed"
    assert not (d / accepted_risks.FILE).is_file()


def test_auto_publish_never_posts_a_job_with_an_accepted_risk(job, monkeypatch):
    from libs.contracts import publish_auto
    from services.orchestrator import auto_publish
    d, _, r = job
    r._note_qa_failed("0064", "script", "local", "qwen3:8b", ["[BLOCK] x"])
    r.handle(Command("fix", job="0064", args={"fix": "accept_qa", "confirm": "1"}), "U1")
    publish_auto.enable("0064", ["youtube"])
    monkeypatch.setattr(auto_publish.releases, "all_done", lambda job: True)
    monkeypatch.setattr(auto_publish.auto, "final_by_human", lambda job, data=None: True)
    told = []

    class NoTasks:
        def submit(self, *a, **k):
            pytest.fail("a job with an accepted QA risk must not be posted by itself")
    out = auto_publish.tick(NoTasks(), jobs=lambda: ["0064"], notify=lambda job, text: told.append(text))
    assert out["blocked"] == ["0064"] and "chấp nhận rủi ro QA" in told[0]
    assert publish_auto.load("0064")["state"] == "blocked" and "bấm Đăng" in publish_auto.load("0064")["note"]


def test_a_dead_source_link_is_never_printed_for_the_viewers(job):
    from services.qa import captions, link_check
    d, _, _ = job
    url = "https://nhnn.gov.vn/bao-cao-lai-suat-2023"
    (d / "research_brief.json").write_text(json.dumps({"facts": [
        {"id": "f01", "claim_vi": "Lãi thấu chi 12–15%/năm", "source": {"citation": "NHNN", "url": url}},
        {"id": "f02", "claim_vi": "Phí rút tiền 3–4%", "source": {"citation": "Bank", "url": "https://bank.vn/phi"}}]}), encoding="utf-8")
    (d / "script.json").write_text(json.dumps({"sections": [{"id": "v1", "sources": ["f01", "f02"]}]}), encoding="utf-8")
    (d / link_check.REPORT).write_text(json.dumps({"results": [{"fact": "f01", "url": url, "state": "dead"}]}), encoding="utf-8")
    block = captions.sources_block("0064")
    assert url not in block and "Lãi thấu chi 12–15%/năm — NHNN: (chưa kiểm chứng được nguồn)" in block
    assert "https://bank.vn/phi" in block
    assert "f01 — link " + url + " không mở được" in captions.checklist_block("0064")
