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
from port import layout  # noqa: E402
from services.orchestrator import temporal_dev  # noqa: E402

needs_golden = pytest.mark.skipif(not golden_api.GOLDEN.is_file() or not (golden_api.JOB0001 / "render_report.json").is_file(),
                                  reason="golden not recorded here (make golden)")
INVENTORY = (ROOT / "docs/port/BASELINE-INVENTORY.md").read_text(encoding="utf-8")


def golden() -> dict:
    return json.loads(golden_api.GOLDEN.read_text(encoding="utf-8"))


def flow_errors(got: dict, expected: dict | None = None) -> str:
    """What broke in a scenario of this run (the run's temp dir is gone afterwards): its error + last trace lines.
    A scenario whose error the golden has too (a breaking scenario is part of the golden) is not listed."""
    known = {f.get("scenario"): f.get("error") for f in (expected or {}).get("flows") or [] if isinstance(f, dict)}
    out = [f"flow {f.get('scenario')}: {f['error']}\n    " + "\n    ".join(map(str, f.get("trace") or []))
           for f in got.get("flows") or [] if isinstance(f, dict) and f.get("error")
           and known.get(f.get("scenario")) != f["error"]]
    return ("\n--- errors of this run ---\n" + "\n".join(out)) if out else ""


@needs_golden
def test_golden_covers_every_endpoint_line_command_and_task_kind():
    g = golden()
    pending = layout.DELTA_PENDING_ROWS                     # delta rows not ported yet (none since Δ1.5)
    eps = {ep for rid, ep in re.findall(r"^\| (EP-\d+) \| `([A-Z]+ [^`]+)`", INVENTORY, re.M) if rid not in pending}
    assert len(eps) == 117 and eps <= {r["ep"] for r in g["http"]}       # 106 at aa7dd88 + EP-107 (Δ1.6a) + EP-108…117 (Δ1.6b)
    lns = set(re.findall(r"^\| (LN-\d+) ", INVENTORY, re.M))
    assert len(lns) == 16 and lns == {e["ln"] for e in g["line"]}
    kinds = {k for rid, k in re.findall(r"^\| (TK-\d+) \| `([a-z_]+)`", INVENTORY, re.M) if rid not in pending}
    assert len(kinds) == 28 and kinds == {re.search(r"\[(\w+)\]$", r["req"]).group(1) for r in g["http"] if r["req"].endswith("]")}
    assert all(r["status"] < 500 for r in g["http"]) and all(e["status"] == 200 and e["sent"] for e in g["line"])


def test_pending_diffs_set_aside_only_what_they_name(monkeypatch):
    monkeypatch.setattr(golden_api, "PENDING_DIFFS", [r"\.body\.kinds\.anim_(character|voices|render): only in golden$"])   # the last one (Δ1.6a → Δ1.5)
    d = [".http[GET /api/tasks].body.kinds.anim_voices: only in golden", ".http[GET /api/tasks].body.kinds.beat_split: only in golden",
         ".http[GET /api/tasks].body.kinds.anim_render: only in golden"]
    left, pending, unused = golden_api.split_pending(d)
    assert left == [d[1]] and pending == [d[0], d[2]] and unused == []
    assert golden_api.split_pending([d[1]]) == ([d[1]], [], golden_api.PENDING_DIFFS)      # a pattern nothing matches is reported


def test_flow_errors_names_only_the_scenarios_that_broke_unexpectedly():
    got = {"flows": [{"scenario": "music_swap", "error": "ServiceUnavailable: x", "trace": ["a", "b"]},
                     {"scenario": "quota", "error": "RuntimeError: y"},
                     {"scenario": "success", "steps": []},
                     {"scenario": "restart", "error": "KeyError: 'z'"}]}
    expected = {"flows": [{"scenario": "restart", "error": "KeyError: 'z'"}]}    # this one breaks in the golden too
    text = flow_errors(got, expected)
    assert text == ("\n--- errors of this run ---\nflow music_swap: ServiceUnavailable: x\n    a\n    b"
                    "\nflow quota: RuntimeError: y\n    ")
    assert "restart" not in text and "success" not in text
    assert flow_errors({"flows": [{"scenario": "success", "steps": []}]}) == "" and flow_errors({}) == ""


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
    d, _, unused = golden_api.split_pending(golden_api.diff(golden_api.expected_on_target(golden()), golden_api.run("target")))
    assert not d, "\n".join(d[:40])
    assert not unused, f"ported: drop {unused} from golden_api.PENDING_DIFFS"


@needs_golden
def test_the_golden_replays_with_services_as_their_own_processes(tmp_path: Path):
    """ADR-0024 §7 / ADR-0025 (G5.1–5.2): P-2 + LINE replies with every service as a real child process (edge + orchestrator served by the golden's own process, as the gateway) —
    identical (every LINE message included), and the calls really went to them (tools/parity/golden_service.py)."""
    log = tmp_path / "rpc.log"
    got = golden_api.run("target", env_extra={"DUTI_SERVICES_REMOTE": "catalog,notify,qa,publish,creative,beat,media,edge,orchestrator", "DUTI_TRACE": "1", "DUTI_GOLDEN_RPC_LOG": str(log)})
    d, _, unused = golden_api.split_pending(golden_api.diff(golden_api.expected_on_target(golden()), got))
    assert not d, "\n".join(d[:40])
    assert not unused, f"ported: drop {unused} from golden_api.PENDING_DIFFS"
    calls = set(log.read_text(encoding="utf-8").split())
    assert {"catalog.channel_block_for", "catalog.channel_set_default", "catalog.learnings_entries",
            "notify.reply", "notify.sent", "qa.script_review",
            "publish.connect_overview", "publish.disconnect", "publish.youtube_playlists", "publish.refresh_all",
            "creative.lab_try_stage", "creative.engine_check_plan", "beat.beat_items", "beat.beat_add_file",
            "media.asset_status_status"} <= calls, calls


# ---- B + C: the 10 flows of SPEC P-4 (fake LLM = job 0001's artifacts; the prompts are part of the golden) -----------
FLOWS = golden_api.KINDS["flow"][1]
needs_flows = pytest.mark.skipif(not FLOWS.is_file() or not (golden_api.JOB0001 / "render_report.json").is_file(),
                                 reason="flow golden not recorded here (make golden)")
P4 = {"success": "done", "revise": "waiting_user", "cancel": "cancelled", "quota": "waiting_user",
      "daily_limit": "waiting_user", "qa_failed": "waiting_user", "restart": "waiting_user", "music_swap": "done",
      "series_run": "done", "animation": "done"}                 # animation: SPEC P-4 #10 (Δ1.6b)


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
    assert {c["stage"] for c in prompts} == {"intake", "research", "proposal", "script", "scene_plan", "package", "animation_plan"}
    assert len(prompts) >= 50 and all(len(c["prompt"]) > 400 for c in prompts)   # the shortest (research) ≈ 580 chars


@needs_flows
@pytest.mark.skipif(not temporal_dev.BIN.is_file(), reason="Temporal CLI missing: ./scripts/temporal.sh install")
def test_the_nine_flows_replay_on_temporal():
    """ADR-0022 (G4.2a-2): the same 10 flows with DUTI_GOLDEN_ENGINE=temporal — one dev server per flow; each tick of the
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
    assert not d, "\n".join(d[:40]) + flow_errors(got, expected)
    calls = set(log.read_text(encoding="utf-8").split())
    assert {"catalog.channel_prompt_block", "catalog.learnings_prompt_block", "catalog.channel_caption_issues",
            "notify.push", "notify.sent", "qa.script_review", "qa.captions_review",
            "creative.engine_resolve", "creative.engine_record", "media.render_argv"} <= calls, calls


@needs_flows
def test_this_repo_replays_the_nine_flows_exactly():
    expected = golden_api.expected_on_target(json.loads(FLOWS.read_text(encoding="utf-8")))
    got = golden_api.run("target", kind="flow")
    d = golden_api.diff(expected, got)
    assert not d, "\n".join(d[:40]) + flow_errors(got, expected)


def test_no_repeat_line_is_the_one_the_writer_sends():
    """The golden gets the intentional prompt line (owner 2026-12-06) — the copy in tools/ must be the writer's own."""
    from services.creative.local_agent import NO_REPEAT_LINE, script_budget
    assert golden_api.NO_REPEAT_LINE == NO_REPEAT_LINE
    assert NO_REPEAT_LINE in script_budget({"duration_s": 60, "topic": "x"})


def test_baseline_library_comes_from_the_snapshot_in_this_repo(monkeypatch):
    """2026-12-08: the source folder was removed (ai-workspace cd5e26b, ADR-0052). Without the baseline's library/ list
    the sandbox copied the migrated datasets too (ADR-0042) and GET /api/characters no longer matched the golden."""
    monkeypatch.delenv("PORT_SOURCE", raising=False)
    lib = golden_api._baseline_library(None)
    assert lib and all(n.startswith("library/") for n in lib)
    assert "library/characters/manh/character.json" in lib
    assert any(n.endswith((".png", ".jpg")) and "/characters/" in n for n in lib)   # listed, though not in the tarball
    assert not any("/dataset/" in n for n in lib)                              # the migrated datasets are not baseline
