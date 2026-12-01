"""Creative as its own process (ADR-0027, PLAN G5.5): the same answers in-process and over RPC, and the stage's call
context travelling with the call both ways — the model / job / stage the runner set reach creative, a switch to a
model dự phòng comes back in the caller's dict (fallback_from / fallback_note), and a long model call waits as long
as it says. No model is really asked."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from libs.common import rpc
from libs.contracts import channels as chan_contract
from libs.contracts import engines
from libs.contracts.ports.creative import CreativePort
from services.creative import local_agent
from services.creative.port import CreativeAdapter
from services.edge.supervisor import Supervisor
from creative_child import fake_complete_one  # noqa: E402  (tests/creative/creative_child.py)

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX processes (macOS / WSL2)")
CHILD = Path(__file__).with_name("creative_child.py")


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    j = tmp_path / "0007"
    j.mkdir()
    (j / "brief.json").write_text(json.dumps({"topic": "Giấc ngủ", "audience": "Gen Z", "duration_s": 60,
                                              "platforms": ["tiktok"], "goal": "follow"}, ensure_ascii=False))
    monkeypatch.setattr(local_agent, "_complete_one", fake_complete_one)
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})
    sup = Supervisor(["creative"], log=lambda job, msg: None,
                     command=lambda name, port: [sys.executable, str(CHILD), "--port", str(port),
                                                 "--channels", str(chan_contract.DIR), "--config", str(chan_contract.CONFIG)])
    assert sup.start() == []
    yield rpc.remote_adapter("creative", CreativePort)
    sup.stop()


def _outcome(fn, *a, **kw):
    try:
        return "ok", fn(*a, **kw)
    except Exception as exc:
        return type(exc).__name__, str(exc)


def test_creative_contract_in_process_and_over_rpc_are_the_same(world):
    remote, local = world, CreativeAdapter()
    plan = {"stages": {"script": {"engine": "local", "model": "qwen3:8b"}}}
    calls = [
        ("engine_read", ("0007",), {}), ("engine_job_plan", ("0007",), {}),
        ("engine_check_plan", (plan,), {}), ("engine_check_plan", ({"stages": {"script": {"engine": "x"}}},), {}),
        ("engine_default_engine", ({},), {}),
        ("engine_resolve", ("0007", "script", {}), {}),
        ("local_build_prompt", ("0007", {"name": "intake", "outputs": ["brief.json"]}), {}),
        ("local_qa_hints", ("0007",), {}),
        ("series_list_all", (), {}),
        ("series_check_music", ("ai",), {}),
        ("model_fit_classify", ("qwen3:8b",), {}),
        ("usage_summary", ("0007",), {}),
        ("usage_from_agent_log", (["tokens in=10 out=5"],), {}),
        ("engine_read", ("9999",), {}),
    ]
    for name, a, kw in calls:
        want = _outcome(getattr(local, name), *a, **kw)
        assert _outcome(getattr(remote, name), *a, **kw) == want, name


def test_the_call_context_reaches_creative_and_comes_back(world):
    remote = world
    with engines.using("local", "qwen3:8b", "0007", "script") as call:
        r = remote.local_complete("viết kịch bản", 30)
    assert r["ok"] and r["text"] == "qwen3:8b · 0007/script · 13 · 30"          # model, job, stage over there
    assert call["used_model"] == "qwen3:8b" and "fallback_note" not in call       # written there, seen here
    with engines.using("local", "overloaded", "0007", "script", fallbacks=["gemma3:4b"]) as call:
        r = remote.local_complete("viết kịch bản", 30)
    assert r["ok"] and r["model"] == "gemma3:4b" and r["fallback_from"] == "overloaded"
    assert call["fallback_from"] == "overloaded" and call["fallback_note"].startswith("model chính overloaded lỗi")
    with engines.using("local", "overloaded", "0007", "script", fallbacks=["gemma3:4b"]) as here:
        want = CreativeAdapter().local_complete("viết kịch bản", 30)
    assert r == want and call == here                                             # identical to in-process


def test_no_context_is_sent_outside_a_stage_and_the_default_is_never_written(world):
    remote = world
    assert rpc.context_out() == {}
    remote.local_complete("x", 30)                                                # outside engines.using
    assert engines.current() == {}                                                # the shared default stays empty


def test_a_call_waits_as_long_as_it_says():
    assert rpc.timeout_s("creative", "local_complete", {"prompt": "x", "timeout_s": 1800}) == 1860
    assert rpc.timeout_s("creative", "lab_try_stage", {"timeout_s": None}) == 30
    assert rpc.timeout_s("creative", "series_plan", {"budget_s": 10}) == 1800                 # config wins when longer
    assert rpc.timeout_s("qa", "links_research_issues", {"budget_s": 900}) == 960


def test_the_port_no_longer_has_the_context_methods():
    names = set(rpc.public_methods(CreativePort))
    assert not names & {"engine_using", "engine_current"}
    from services.creative import engine
    assert engine.using is engines.using and engine._CALL is engines._CALL                    # one variable, re-exported


def test_what_the_service_prints_reaches_the_callers_stdout(world):
    """The bff captures stdout around stage_cli_approve_message (its 409 detail): over RPC the same text (golden P-2)."""
    import contextlib
    import io
    msg = {"version": 1, "job_id": "0007", "stage": None, "angle": None, "by": "UI"}
    outs = []
    for adapter in (CreativeAdapter(), world):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = adapter.stage_cli_approve_message(msg)
        outs.append((rc, buf.getvalue()))
    assert outs[0] == outs[1] and outs[0][0] != 0 and "0007" in outs[0][1]


def test_fitting_a_script_over_rpc_is_fit_script(world, tmp_path):
    """ADR-0029 (job 0005): the runner drives fit_start / fit_next / fit_take over the port with its own model call —
    the same prompts, the same log lines, the same script.json as local_agent.fit_script in-process."""
    import re
    import shutil
    remote = world
    w = lambda n: " ".join(["từ"] * n)      # noqa: E731
    secs = [{"id": "hook", "kind": "hook", "narration": w(16)}] +            [{"id": f"v{i}", "kind": "value", "narration": w(14), "sources": ["f01"]} for i in range(1, 7)] +            [{"id": "ol", "kind": "open_loop", "narration": w(6)}, {"id": "cta", "kind": "cta", "narration": w(8)}]
    for jid in ("0008", "0009"):
        j = tmp_path / jid
        j.mkdir()
        (j / "brief.json").write_text(json.dumps({"topic": "Thức trắng", "audience": "Gen Z", "duration_s": 60}), encoding="utf-8")
        (j / "research_brief.json").write_text(json.dumps({"facts": [{"id": "f01", "claim_vi": "giảm 40%", "caveats": "c"}]}), encoding="utf-8")
        (j / "script.json").write_text(json.dumps({"title": "t", "duration_s": 1, "sections": secs}), encoding="utf-8")

    def model(prompts):
        def call(prompt: str, _t: int):
            prompts.append(prompt)
            m = re.search(r"TỔNG (\d+)–(\d+) từ", prompt)
            k = (int(m.group(1)) + int(m.group(2))) // 2
            return True, f"NARRATION: {w(k + (9 if len(prompts) == 1 else 0))}\nSUBTITLE: {w(k)}"   # 1st: too long → asked again
        return call

    p_local, log_local = [], []
    local_agent.fit_script("0008", model(p_local), 60, say=log_local.append)
    p_remote, log_remote = [], []
    call = model(p_remote)
    st = remote.local_fit_start("0009", 2)                                       # what Runner._fit_script does
    while True:
        st = remote.local_fit_next("0009", st)
        log_remote += st.pop("say", [])
        if st.get("prompt") is None:
            break
        ok, text = call(st["prompt"], 60)
        st = remote.local_fit_take("0009", st, ok, text)
        log_remote += st.pop("say", [])
    assert p_remote == p_local and log_remote == log_local and len(p_local) > 3
    assert (tmp_path / "0009" / "script.json").read_text(encoding="utf-8") == (tmp_path / "0008" / "script.json").read_text(encoding="utf-8")
