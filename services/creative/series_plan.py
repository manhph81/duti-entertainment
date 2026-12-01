"""Lập kế hoạch series bằng model (docs/SERIES-PLAN.md S1): research chung + N tập, QA, gọi lại khi chưa đạt.

  uv run python -m services.creative.series_plan S01 [--feedback "…"]      (web UI: tác vụ nền series_plan)

Engine "Agent chat" (no model to call): the agent in the chat window plans — chat_prompt / submit, from the web UI
(prompt to copy, answer to paste) or the CLI:
  uv run python -m services.creative.series_plan S01 --print-prompt                 # the task for the agent
  uv run python -m services.creative.series_plan S01 --answer plan.md               # its answer (<<<FILE series_plan.json>>>), "-" = stdin

Engine / model: settings of the series (engine, model, claude_model) > config creative · stage research > machine —
the same rule as the creative steps (services/creative/engine.py). local-ai (Ollama / API models via local-ai-agent) or Claude
(`claude -p`, answer as text: nothing is written by the agent). Calls are counted in projects/_series/<id>/usage.jsonl.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Callable

from services.creative import local_agent
from libs.common import ports                      # the Claude CLI call lives in the orchestrator (ADR-0018)
from libs.contracts.studio_config import config
from services.creative import engine, series

Call = Callable[[str, int], tuple[bool, str]]
# provider hiccups worth waiting for (S06: 503 "provider đang lỗi", engine.is_transient — not a timeout) — called again
# after each wait, then plan_failed
TRANSIENT_WAITS = (30, 90)


def _local(prompt: str, timeout: int) -> tuple[bool, str]:
    r = local_agent.complete(prompt, timeout)
    return (True, r["text"]) if r.get("ok") else (False, f"[{r.get('error_kind') or 'error'}] {r.get('error') or 'lỗi'}")


def _claude(prompt: str, timeout: int) -> tuple[bool, str]:
    r = ports.orchestrator().run_claude(prompt, timeout)
    return r.ok, r.text


def _current_plan(data: dict) -> str:
    """The plan as the model wrote it (no job / status): what a fix starts from."""
    keys = ("n", "title", "question", "angle", "fact_ids", "beats", "recap", "open_loop")
    eps = [{k: e[k] for k in keys if k in e} for e in data["episodes"]]
    return json.dumps(series.plan_of(data, eps), ensure_ascii=False, separators=(",", ":"))


def stick_to(eng: dict, used: str) -> dict:
    """The engine for the next tries of this run: the model that answered first, then the others (main one last)."""
    rest = [m for m in [eng.get("model"), *(eng.get("fallbacks") or [])] if m and m != used]
    return {**eng, "model": used, "fallbacks": rest}


def _keep(sid: str, before: dict, why: str) -> int:
    """A fix that did not work leaves the plan as it was (still approvable), with a note why."""
    series.set_state(sid, before["state"], plan_issues=[], plan_advice=before["advice"],
                     plan_warnings=[f"Chưa sửa được theo đề xuất — kế hoạch giữ nguyên: {why[:300]}", *before["warnings"]])
    print(f"✘ chưa sửa được theo đề xuất: {why[:300]} — kế hoạch giữ nguyên")
    return 1


def plan(sid: str, feedback: str | None = None, call: Call | None = None, retries: int | None = None,
         sleep: Callable[[float], None] = time.sleep, fix: list[str] | None = None) -> int:
    """0 = plan written (state review / approved), 1 = failed (state plan_failed, issues kept in series.json).

    fix = ids of plan_advice the person agreed to ([] = all): the model edits the CURRENT plan only where the advice says
    (the rest stays), QA as usual, back to review. A fix that fails keeps the plan as it was."""
    data = series.load(sid)
    blocker = series.replan_blocker(data)
    if blocker:
        print(f"✘ {blocker}")
        return 1
    before, base, previous = None, [], None
    if fix is not None:
        chosen = [a for a in data.get("plan_advice") or [] if not fix or a["id"] in fix]
        if not chosen:
            print("✘ Không còn đề xuất nào để sửa (kế hoạch đã đổi?) — tải lại trang Series")
            return 1
        before = {"state": data["state"], "warnings": data.get("plan_warnings") or [], "advice": data.get("plan_advice") or []}
        base = ["SỬA THEO ĐỀ XUẤT người dùng đã đồng ý — CHỈ sửa đúng các chỗ sau, giữ nguyên MỌI phần khác (tên series, hashtag, "
                "nhân vật, các tập và câu chữ không được nhắc tới):", *[a["instruction"] for a in chosen]]
        previous = _current_plan(data)
    if feedback is not None:
        data = series.set_state(sid, data["state"], feedback=feedback.strip() or None)
    st = data["settings"]
    cfg = config()
    eng = series.plan_engine(st, cfg)
    if eng["engine"] == "chat":
        if before:
            return _keep(sid, before, series.CHAT_BLOCK)
        series.set_state(sid, "plan_failed", plan_issues=[series.CHAT_BLOCK])
        print("✘ engine chat: chọn Claude hoặc Local-AI")
        return 1
    call = call or (_claude if eng["engine"] == "claude" else _local)
    lcfg = cfg.get("line") or {}
    retries = int(lcfg.get("local_max_retries", 3) if eng["engine"] == "local" else lcfg.get("claude_max_retries", 2)) if retries is None else retries
    timeout = int(lcfg.get("local_timeout_s", 1800) if eng["engine"] == "local" else lcfg.get("claude_timeout_s", 1200))
    series.set_state(sid, "planning", plan_issues=[], plan_warnings=[], plan_advice=[])
    try:                                   # from here the series is “planning”: whatever goes wrong must not leave it there
        print(f"▶ Series {sid}: {'sửa kế hoạch theo ' + str(len(base) - 1) + ' đề xuất' if before else 'lập kế hoạch'} {st['episodes']} tập — "
              f"{eng['engine']}" + (f" · {eng['model']}" if eng["model"] else ""), flush=True)
        issues: list[str] | None = base or None
        note_kept = None
        for attempt in range(retries + 1):
            print(f"▶ lần {attempt + 1}/{retries + 1}: gọi model…", flush=True)
            for wait in (*TRANSIENT_WAITS, None):
                with engine.using(eng["engine"], eng["model"], f"{series.DIR}/{sid}", "series_plan", fallbacks=eng.get("fallbacks")) as ctx:
                    ok, text = call(series.prompt(sid, issues, previous), timeout)
                note = ctx.get("fallback_note") or note_kept
                if ok and ctx.get("fallback_from") and ctx.get("used_model"):   # owner 2026-12-07 (S11): the main model
                    eng = stick_to(eng, ctx["used_model"])                   # timed out → the next tries start with the
                    note_kept = ctx.get("fallback_note")                      # one that answered, not 5 more minutes
                if ok or wait is None or not engine.is_transient(text):
                    break
                print(f"  ⚠ provider lỗi tạm thời: {(text or '')[:160]} — chờ {wait}s rồi gọi lại", flush=True)
                sleep(wait)
            (series.sdir(sid) / "plan_answer.log").write_text(text or "", encoding="utf-8")
            if not ok and before:
                return _keep(sid, before, f"model lỗi: {text or ''}")
            if not ok:
                hint = " — đổi model: trang Series → dòng “Engine & model” → đổi" if engine.should_switch(text) else ""
                series.set_state(sid, "plan_failed", plan_issues=[f"Model lỗi: {(text or '')[:400]}{hint}"])
                print(f"✘ model lỗi: {(text or '')[:400]}")
                return 1
            found, problems = series.parse(text)
            if found is not None:
                qa = series.checked_review(found, st["episodes"], series.mode_of(data), data.get("outline"))
                problems = qa["issues"]
                previous = text
            if not problems:
                out = series.apply(sid, found, approve=False if before else None)     # a fix: the person looks again
                if qa["source_warnings"]:                                             # links nobody could open: a person checks
                    out = series.set_state(sid, out["state"], plan_warnings=[*out["plan_warnings"], *qa["source_warnings"]])
                if note:                                                            # model dự phòng wrote this plan
                    out = series.set_state(sid, out["state"], plan_warnings=[f"Lập bằng model dự phòng — {note}", *out["plan_warnings"]])
                    print(f"  ⚠ {note}")
                what = (f"{len(found['story']['characters'])} nhân vật" if series.mode_of(data) == "story"
                        else "giáo trình" if series.mode_of(data) == series.LESSON      # a lesson course (ADR-0053 K6)
                        else f"{len(found['research']['facts'])} fact")
                print(f"✔ Kế hoạch “{out['title']}” {len(out['episodes'])} tập · {what} · "
                      + ("đã tự duyệt (không duyệt kế hoạch)" if out["state"] == "approved" else "chờ duyệt kế hoạch trên UI"))
                for w in qa["warnings"]:
                    print(f"  ⚠ {w}")
                return 0
            issues = base + problems
            print("  ✘ chưa đạt:\n    - " + "\n    - ".join(problems[:12]), flush=True)
        if before:
            return _keep(sid, before, "bản sửa chưa đạt QA: " + "; ".join((issues or [])[len(base):][:3]))
        series.set_state(sid, "plan_failed", plan_issues=issues or [])
        print(f"✘ Kế hoạch chưa đạt sau {retries + 1} lần — xem lỗi ở trang Series, sửa góp ý rồi lập lại")
        return 1
    except (KeyboardInterrupt, SystemExit):    # Ctrl+C / stopped: never left “planning” (owner 2026-12-07, S11)
        if before:
            _keep(sid, before, "đã dừng giữa chừng")
        else:
            series.set_state(sid, "plan_failed", plan_issues=["Lập kế hoạch bị dừng giữa chừng — bấm Lập lại"])
        raise
    except Exception as exc:               # a bug, or a plan QA let through that series.json refuses (ArtifactInvalid)
        why = f"Lỗi khi lưu / lập kế hoạch: {type(exc).__name__}: {' '.join(str(exc).split())}"[:400]
        if before:
            return _keep(sid, before, why)
        series.set_state(sid, "plan_failed", plan_issues=[why])
        print(f"✘ {why}")
        return 1


NO_TOOLS = "Không có công cụ: không đọc / ghi file, không chạy lệnh, không lên web — chỉ trả lời bằng khối bên dưới."
from libs.contracts.series import AGENT_ANSWER  # noqa: F401 (moved, ADR-0018)


def chat_prompt(sid: str) -> str:
    """Engine chat: the same task the model gets (series.prompt) — after a failed answer, with that answer + its QA errors."""
    data = series.load(sid)
    blocker = series.replan_blocker(data)
    if blocker:
        raise ValueError(blocker)
    failed = data["state"] == "plan_failed"
    log = series.sdir(sid) / "plan_answer.log"
    previous = log.read_text(encoding="utf-8") if failed and log.is_file() and log.stat().st_size else None
    issues = [i for i in data.get("plan_issues") or [] if i != series.CHAT_BLOCK] if failed else None
    text = series.prompt(sid, issues or None, previous)
    return text.replace(NO_TOOLS, "Bạn là agent trong cửa sổ chat: được tra web để fact có nguồn thật; trả lời bằng đúng khối bên "
                                  "dưới (ghi vào file rồi nộp bằng --answer).")


def agent_prompt(sid: str) -> str:
    """What the person pastes into the agent chat (Claude Code / Codex… in this repo): get the task, answer, submit, repeat."""
    ans = f"projects/{series.DIR}/{sid}/{AGENT_ANSWER}"
    return (f"Lập kế hoạch series {sid} của AI Film Studio (engine Agent chat).\n"
            f"1. Chạy: uv run python -m services.creative.series_plan {sid} --print-prompt — đó là đề bài, làm đúng theo đó "
            "(được tra web để fact có nguồn thật).\n"
            f"2. Ghi câu trả lời (đúng 1 khối <<<FILE series_plan.json>>> … <<<END>>>) vào {ans}\n"
            f"3. Chạy: uv run python -m services.creative.series_plan {sid} --answer {ans}\n"
            "4. Báo ✘ (chưa đạt QA) → sửa đúng các lỗi được liệt kê, ghi lại file, chạy lại bước 3 tới khi báo ✔. "
            "Không sửa series.json bằng tay.")


def submit(sid: str, text: str, by: str = "agent chat", budget_s: float | None = None) -> dict:
    """An answer written outside (agent chat, pasted on the UI): parse → QA → apply, like one round of plan().
    → {ok, issues, warnings, state}. Failing QA: state plan_failed + issues (the next chat_prompt asks to fix them)."""
    data = series.load(sid)
    blocker = series.replan_blocker(data)
    if blocker:
        raise ValueError(blocker)
    if data["state"] == "planning":
        raise ValueError(f"Series {sid} đang lập kế hoạch bằng model — chờ xong")
    (series.sdir(sid) / "plan_answer.log").write_text(text or "", encoding="utf-8")
    found, problems = series.parse(text)
    qa = {"warnings": []}
    if found is not None:
        qa = series.checked_review(found, data["settings"]["episodes"], series.mode_of(data), data.get("outline"),
                                   budget_s=budget_s)
        problems = qa["issues"]
    if problems:
        series.set_state(sid, "plan_failed", plan_issues=problems, plan_warnings=[], plan_advice=[])
        return {"ok": False, "issues": problems, "warnings": [], "state": "plan_failed"}
    try:
        out = series.apply(sid, found, by=by)
        if qa.get("source_warnings"):                     # links nobody could open (403, timeout): a person checks them
            out = series.set_state(sid, out["state"], plan_warnings=[*out["plan_warnings"], *qa["source_warnings"]])
    except Exception as exc:               # a plan QA let through that series.json refuses (ArtifactInvalid)
        why = f"Lỗi khi lưu kế hoạch: {type(exc).__name__}: {' '.join(str(exc).split())}"[:400]
        series.set_state(sid, "plan_failed", plan_issues=[why])
        return {"ok": False, "issues": [why], "warnings": [], "state": "plan_failed"}
    return {"ok": True, "issues": [], "warnings": qa["warnings"], "state": out["state"], "title": out.get("title"),
            "episodes": len(out["episodes"])}


def _read_answer(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    from pathlib import Path
    return Path(path).expanduser().read_text(encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="services.creative.series_plan")
    ap.add_argument("series")
    ap.add_argument("--feedback")
    ap.add_argument("--fix", help="sửa theo đề xuất: a1,a2 | all")
    ap.add_argument("--print-prompt", action="store_true", help="engine Agent chat: in đề bài lập kế hoạch")
    ap.add_argument("--answer", metavar="FILE", help="engine Agent chat: nộp câu trả lời (file, - = stdin) → QA → lưu kế hoạch")
    a = ap.parse_args(argv)
    fix = None if a.fix is None else [] if a.fix == "all" else [x for x in a.fix.split(",") if x]
    try:
        if a.print_prompt:
            print(chat_prompt(a.series))
            return 0
        if a.answer:
            r = submit(a.series, _read_answer(a.answer))
            if not r["ok"]:
                print("✘ Kế hoạch chưa đạt QA — sửa rồi nộp lại:\n  - " + "\n  - ".join(r["issues"][:20]))
                return 1
            print(f"✔ Kế hoạch “{r['title']}” {r['episodes']} tập — "
                  + ("đã duyệt (không duyệt kế hoạch)" if r["state"] == "approved" else "chờ duyệt kế hoạch trên UI"))
            for w in r["warnings"]:
                print(f"  ⚠ {w}")
            return 0
        return plan(a.series, a.feedback, fix=fix)   # plan() itself never leaves the series "planning" (see its except)
    except (FileNotFoundError, ValueError, OSError) as exc:   # before planning starts: unknown series, bad id, no file…
        print(f"✘ {exc}")
        return 1


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("series_plan", main))
