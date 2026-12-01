"""P-2 (HTTP contract) + LINE replies + task argv: this repo answers the G0.3 scenario exactly like the source did.

The golden (tests/golden/api/source.json) is recorded from AI-film-studio at the baseline by `make golden`; it is not
in git (job 0001 content), so these tests skip where it was never recorded (CI, Docker).
"""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from parity import golden_api  # noqa: E402
from services.orchestrator import temporal_dev  # noqa: E402

needs_golden = pytest.mark.skipif(not golden_api.GOLDEN.is_file() or not (golden_api.JOB0001 / "render_report.json").is_file(),
                                  reason="golden not recorded here (make golden)")
INVENTORY = (ROOT / "docs/port/BASELINE-INVENTORY.md").read_text(encoding="utf-8")


def golden() -> dict:
    return json.loads(golden_api.GOLDEN.read_text(encoding="utf-8"))


@needs_golden
def test_golden_covers_every_endpoint_line_command_and_task_kind():
    g = golden()
    eps = set(re.findall(r"^\| EP-\d+ \| `([A-Z]+ [^`]+)`", INVENTORY, re.M))
    assert len(eps) == 106 and eps <= {r["ep"] for r in g["http"]}
    lns = set(re.findall(r"^\| (LN-\d+) ", INVENTORY, re.M))
    assert len(lns) == 16 and lns == {e["ln"] for e in g["line"]}
    kinds = set(re.findall(r"^\| TK-\d+ \| `([a-z_]+)`", INVENTORY, re.M))
    assert len(kinds) == 25 and kinds == {re.search(r"\[(\w+)\]$", r["req"]).group(1) for r in g["http"] if r["req"].endswith("]")}
    assert all(r["status"] < 500 for r in g["http"]) and all(e["status"] == 200 and e["sent"] for e in g["line"])


def test_diff_sees_a_changed_answer():
    g = {"http": [{"req": "GET /api/x", "status": 200, "body": {"a": [1, "2026-12-01T10:00:00"]}}]}
    same = golden_api.normalize(copy.deepcopy(g), {})
    changed = copy.deepcopy(same)
    changed["http"][0]["body"]["a"][0] = 2
    assert golden_api.diff(same, same) == []
    assert golden_api.diff(same, changed) == [".http[GET /api/x].body.a[0]: 1 ≠ 2"]
    assert same["http"][0]["body"]["a"][1] == "<TIME>"


@needs_golden
def test_this_repo_replays_the_golden_exactly():
    d = golden_api.diff(golden_api.expected_on_target(golden()), golden_api.run("target"))
    assert not d, "\n".join(d[:40])


@needs_golden
def test_the_golden_replays_with_services_as_their_own_processes(tmp_path: Path):
    """ADR-0024 §7 / ADR-0025 (G5.1–5.2): P-2 + LINE replies with every service as a real child process (edge + orchestrator served by the golden's own process, as the gateway) —
    identical (every LINE message included), and the calls really went to them (tools/parity/golden_service.py)."""
    log = tmp_path / "rpc.log"
    got = golden_api.run("target", env_extra={"DUTI_SERVICES_REMOTE": "catalog,notify,qa,publish,creative,beat,media,edge,orchestrator", "DUTI_TRACE": "1", "DUTI_GOLDEN_RPC_LOG": str(log)})
    d = golden_api.diff(golden_api.expected_on_target(golden()), got)
    assert not d, "\n".join(d[:40])
    calls = set(log.read_text(encoding="utf-8").split())
    assert {"catalog.channel_block_for", "catalog.channel_set_default", "catalog.learnings_entries",
            "notify.reply", "notify.sent", "qa.script_review",
            "publish.connect_overview", "publish.disconnect", "publish.youtube_playlists", "publish.refresh_all",
            "creative.lab_try_stage", "creative.engine_check_plan", "beat.beat_items", "beat.beat_add_file",
            "media.asset_status_status"} <= calls, calls


# ---- B + C: the 9 flows of SPEC P-4 (fake LLM = job 0001's artifacts; the prompts are part of the golden) -----------
FLOWS = golden_api.KINDS["flow"][1]
needs_flows = pytest.mark.skipif(not FLOWS.is_file() or not (golden_api.JOB0001 / "render_report.json").is_file(),
                                 reason="flow golden not recorded here (make golden)")
P4 = {"success": "done", "revise": "waiting_user", "cancel": "cancelled", "quota": "waiting_user",
      "daily_limit": "waiting_user", "qa_failed": "waiting_user", "restart": "waiting_user", "music_swap": "done",
      "series_run": "done"}


@needs_flows
def test_flow_golden_has_the_nine_p4_flows_run_to_their_end():
    flows = {f["scenario"]: f for f in json.loads(FLOWS.read_text(encoding="utf-8"))["flows"]}
    assert set(flows) == set(P4) and not [n for n, f in flows.items() if "error" in f]
    for name, state in P4.items():
        last = flows[name]["steps"][-1]["jobs"]
        assert last and all(j["row"]["state"] == state for j in last.values() if j["row"]["job_id"] == "0001"), name
    reasons = {s["jobs"]["0001"]["row"]["reason"] for f in flows.values() for s in f["steps"] if "0001" in s["jobs"]}
    assert {"claude_quota", "qa_failed", "machine_restart", "music_redo", "music_choice"} <= reasons
    assert any(j["row"]["reason"] == "daily_limit" for s in flows["daily_limit"]["steps"] for j in s["jobs"].values())
    prompts = [c for f in flows.values() for s in f["steps"] for c in s["llm"]]
    assert {c["stage"] for c in prompts} == {"intake", "research", "proposal", "script", "scene_plan", "package"}
    assert len(prompts) >= 50 and all(len(c["prompt"]) > 400 for c in prompts)   # the shortest (research) ≈ 580 chars


@needs_flows
@pytest.mark.skipif(not temporal_dev.BIN.is_file(), reason="Temporal CLI missing: ./scripts/temporal.sh install")
def test_the_nine_flows_replay_on_temporal():
    """ADR-0022 (G4.2a-2): the same 9 flows with DUTI_GOLDEN_ENGINE=temporal — one dev server per flow; each tick of the
    threads' golden is one Engine.settle(runs=1): the runner lane's housekeeping, then one job run (the oldest
    runnable), one after the other, like runner.tick(). Identical step by step (only the tick label differs:
    "tick → True" / "tick → settled"), and so the whole sequence of LINE messages, events, commands and prompts."""
    expected = golden_api.expected_on_target(json.loads(FLOWS.read_text(encoding="utf-8")))
    got = golden_api.run("target", kind="flow", env_extra={"DUTI_GOLDEN_ENGINE": "temporal",
                                                           "DUTI_TEMPORAL_BIN": str(temporal_dev.BIN)})
    d = golden_api.diff(golden_api.flatten_flows(expected), golden_api.flatten_flows(got))
    assert not d, "the sequence differs:\n" + "\n".join(d[:40])

    def unlabel(flows):
        return [{**f, "steps": [{**s, "step": "tick" if s["step"].startswith("tick → ") else s["step"]} for s in f["steps"]]}
                for f in flows["flows"]]
    d = golden_api.diff(unlabel(expected), unlabel(got))
    assert not d, "a step differs:\n" + "\n".join(d[:40])


@needs_flows
def test_the_nine_flows_replay_with_services_as_their_own_processes(tmp_path: Path):
    """ADR-0024 §7 / ADR-0025 (G5.1–5.2): P-4 with every service as a real child process (edge + orchestrator served by the golden's own process, as the gateway) (one set per flow:
    each flow has its own data dir and its own LINE record)."""
    log = tmp_path / "rpc.log"
    expected = golden_api.expected_on_target(json.loads(FLOWS.read_text(encoding="utf-8")))
    got = golden_api.run("target", kind="flow", env_extra={"DUTI_SERVICES_REMOTE": "catalog,notify,qa,publish,creative,beat,media,edge,orchestrator", "DUTI_TRACE": "1",
                                                           "DUTI_GOLDEN_RPC_LOG": str(log)})
    d = golden_api.diff(expected, got)
    assert not d, "\n".join(d[:40])
    calls = set(log.read_text(encoding="utf-8").split())
    assert {"catalog.channel_prompt_block", "catalog.learnings_prompt_block", "catalog.channel_caption_issues",
            "notify.push", "notify.sent", "qa.script_review", "qa.captions_review",
            "creative.engine_resolve", "creative.engine_record", "media.render_argv"} <= calls, calls


@needs_flows
def test_this_repo_replays_the_nine_flows_exactly():
    expected = golden_api.expected_on_target(json.loads(FLOWS.read_text(encoding="utf-8")))
    d = golden_api.diff(expected, golden_api.run("target", kind="flow"))
    assert not d, "\n".join(d[:40])
