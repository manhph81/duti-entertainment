"""ADR-0031 (G6.1): a job's spans across processes in one trace, attributes from an allow-list only, JSON logs with the
trace ids, the viewer (services/orchestrator/trace.py), and nothing at all when DUTI_TRACE=0 (the default of tests)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from libs.platform import trace


@pytest.fixture
def on(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DUTI_TRACE", "1")
    trace._reset_for_tests()
    trace.setup("test")
    yield tmp_path
    trace._reset_for_tests()


def _spans(tmp_path: Path) -> list[dict]:
    out = []
    for f in sorted((tmp_path / "_traces").glob("*.jsonl")):
        out += [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]
    return out


def test_a_job_is_one_trace_whatever_the_process_or_the_day():
    assert trace.job_trace_id("0005") == trace.job_trace_id("0005") != trace.job_trace_id("0006")
    assert trace.job_trace_id("0005").bit_length() <= 128


def test_spans_of_a_job_share_its_trace_and_nest(on):
    with trace.job_span("0005", "stage script", stage="script"):
        with trace.span("rpc qa.script_review", kind="client", service="qa"):
            pass
    with trace.job_span("0005", "stage scene_plan", stage="scene_plan"):           # later, another piece of the job
        pass
    rows = {r["name"]: r for r in _spans(on)}
    want = f"{trace.job_trace_id('0005'):032x}"
    assert {r["trace_id"] for r in rows.values()} == {want}
    assert rows["rpc qa.script_review"]["parent_id"] == rows["stage script"]["span_id"]
    assert rows["stage script"]["attrs"] == {"job": "0005", "stage": "script"} and rows["stage script"]["service"] == "test"


def test_only_allowed_attributes_are_kept(on):
    with trace.job_span("0005", "model call", model="qwen3:8b", prompt="BÍ MẬT: viết kịch bản…", api_key="sk-123",
                        url="https://x.test/?token=abc", tokens=1200, error="x" * 999):
        pass
    a = _spans(on)[0]["attrs"]
    assert set(a) == {"job", "model", "tokens", "error"} and len(a["error"]) == trace.MAX_TEXT
    assert "BÍ MẬT" not in json.dumps(_spans(on)) and "sk-123" not in json.dumps(_spans(on))


def test_an_error_keeps_its_class_never_its_text(on):
    with pytest.raises(ValueError):
        with trace.job_span("0005", "stage script"):
            raise ValueError("prompt: dòng bí mật")
    s = _spans(on)[0]
    assert s["status"] == "ERROR" and s["attrs"]["error"] == "ValueError" and "bí mật" not in json.dumps(s)


def test_a_tool_continues_the_trace_of_its_starter(on, monkeypatch):
    from libs.platform import result
    with trace.job_span("0005", "run assets.sh"):
        tp = trace.traceparent()
    assert tp.startswith("00-") and f"{trace.job_trace_id('0005'):032x}" in tp
    monkeypatch.setenv("TRACEPARENT", tp)                                       # what run_script hands the tool
    assert result.run("voice", lambda argv: 0, ["0005"]) == 0
    rows = {r["name"]: r for r in _spans(on)}
    assert rows["tool voice"]["parent_id"] == rows["run assets.sh"]["span_id"]


def test_rpc_carries_the_trace_to_the_service(on, monkeypatch):
    from fastapi.testclient import TestClient

    from libs.common import rpc
    from libs.contracts.ports.qa import QaPort

    class Qa:
        def hook_score(self, hook, spoken=None, story=False):
            with trace.span("inside the service"):
                return {"score": 1}
    monkeypatch.setenv(rpc.TOKEN_ENV, "t")
    monkeypatch.setenv(rpc.url_env("qa"), "http://testserver")
    remote = rpc.remote_adapter("qa", QaPort)
    remote._client = TestClient(rpc.make_app("qa", Qa(), QaPort))
    with trace.job_span("0005", "stage script"):
        assert remote.hook_score("x") == {"score": 1}
    rows = {r["name"]: r for r in _spans(on)}
    client, server = rows["rpc qa.hook_score"], [r for r in _spans(on) if r["name"] == "rpc qa.hook_score"]
    kinds = {r["parent_id"] for r in server}
    assert len(server) == 2 and rows["stage script"]["span_id"] in kinds                # client under the stage
    srv = next(r for r in server if r["parent_id"] != rows["stage script"]["span_id"])
    assert srv["parent_id"] in {r["span_id"] for r in server}                         # server under the client
    assert rows["inside the service"]["parent_id"] == srv["span_id"] and client["trace_id"] == srv["trace_id"]


def test_json_log_beside_the_text_line(on, capsys):
    from services.orchestrator.runner import say
    say("0005", "↳ chỉnh độ dài 3 section")
    assert "[0005] ↳ chỉnh độ dài 3 section" in capsys.readouterr().out                # the text line, unchanged
    row = json.loads(next((on / "_logs").glob("*.jsonl")).read_text(encoding="utf-8").splitlines()[-1])
    assert row["job"] == "0005" and row["msg"] == "↳ chỉnh độ dài 3 section" and row["service"] == "test"
    assert row["trace_id"] == f"{trace.job_trace_id('0005'):032x}"


def test_model_calls_are_spans_with_tokens_and_cost(on):
    from services.creative import usage
    (on / "0005").mkdir()
    with trace.job_span("0005", "stage script", stage="script"):
        usage.record("0005", "script", "local", "qwen3:8b", {"input_tokens": 900, "output_tokens": 300}, 12.5, True, 0.002)
    from services.orchestrator import trace as viewer
    s = viewer.summary(viewer.spans_of("0005"))
    assert s["total"]["model_calls"] == 1 and s["total"]["tokens"] == 1200 and s["total"]["cost_usd"] == 0.002
    assert (on / "0005" / "usage.jsonl").is_file()                                   # usage.jsonl kept (parity, UI)


def test_the_viewer_prints_the_tree(on, capsys):
    from services.orchestrator import trace as viewer
    with trace.job_span("0005", "activity step_creative", lane="runner"):
        with trace.job_span("0005", "stage script", stage="script"):
            with trace.span("rpc creative.local_complete", kind="client"):
                pass
    assert viewer.main(["0005"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("Trace job 0005 · 3 span")
    assert "activity step_creative  [test]" in out[1] and "lane=runner" in out[1]
    assert out[2].index("stage script") > out[1].index("activity") and out[3].index("rpc creative") > out[2].index("stage")
    assert viewer.main(["9999"]) == 1


def test_off_means_nothing_is_written(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    trace._reset_for_tests()
    trace.setup("test")                                                              # DUTI_TRACE=0 (tests/conftest.py)
    with trace.job_span("0005", "stage script"):
        trace.log(None, "x", job="0005")
    assert trace.inject() == {} and not (tmp_path / "_traces").exists() and not (tmp_path / "_logs").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX processes")
def test_a_service_process_writes_its_spans_into_the_jobs_trace(on, monkeypatch):
    """The real `python -m services.qa.serve`: its server span is a child of this process's client span."""
    from libs.common import rpc
    from libs.contracts.ports.qa import QaPort
    from services.edge.supervisor import Supervisor
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})
    sup = Supervisor(["qa"], log=lambda job, msg: None)
    assert sup.start() == []
    try:
        with trace.job_span("0005", "stage script"):
            rpc.remote_adapter("qa", QaPort).hook_score("Bạn có biết?")
    finally:
        sup.stop()
    rows = [r for r in _spans(on) if r["name"] == "rpc qa.hook_score"]
    by_service = {r["service"]: r for r in rows}
    assert set(by_service) == {"test", "qa"} and by_service["qa"]["parent_id"] == by_service["test"]["span_id"]
    assert by_service["qa"]["pid"] != os.getpid()


def test_a_librarys_own_spans_are_never_recorded(on):
    """FastAPI traces each request by itself (url.query: an OAuth callback's ?code=&state=): with the studio's provider
    its tracer is a no-op — nothing of it in the files, and the RPC tree has no HTTP spans."""
    from opentelemetry import trace as ot
    with trace.job_span("0005", "stage script"):
        with ot.get_tracer("fastapi").start_as_current_span("GET /api/publish/oauth/tiktok/callback",
                                                            attributes={"url.query": "code=SECRET&state=s"}):
            pass
    dump = json.dumps(_spans(on))
    assert "SECRET" not in dump and "url.query" not in dump and [r["name"] for r in _spans(on)] == ["stage script"]


def test_the_viewer_hides_http_spans_of_old_files(on, capsys):
    from services.orchestrator import trace as viewer
    want = f"{trace.job_trace_id('0005'):032x}"
    rows = [{"trace_id": want, "span_id": "a" * 16, "parent_id": None, "name": "stage intake", "service": "gateway",
             "start": 1.0, "end": 2.0, "status": "UNSET", "attrs": {"stage": "intake"}},
            {"trace_id": want, "span_id": "b" * 16, "parent_id": "a" * 16, "name": "POST /rpc/{method}", "service": "qa",
             "start": 1.1, "end": 1.2, "status": "UNSET", "attrs": {}},
            {"trace_id": want, "span_id": "c" * 16, "parent_id": "b" * 16, "name": "fastapi.endpoint", "service": "qa",
             "start": 1.1, "end": 1.2, "status": "UNSET", "attrs": {}}]
    (on / "_traces").mkdir(exist_ok=True)
    (on / "_traces" / "2026-12-02.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    assert [s["name"] for s in viewer.spans_of("0005")] == ["stage intake"]
    assert len(viewer.spans_of("0005", everything=True)) == 3
