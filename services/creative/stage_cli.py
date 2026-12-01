"""Chạy từng stage sáng tạo bằng model local (local-ai-agent/chat.sh) — KHÔNG qua LINE, không cần gateway.

  uv run python -m services.creative.stage_cli run <job> [stage] [--feedback "…"] [--auto] [--retries N] [--reuse-log]
  uv run python -m services.creative.stage_cli approve <job> [stage] [--angle a2]

`run`: stage sáng tạo kế tiếp chưa xong (hoặc stage chỉ định): gọi chat.sh → ghi artifact → validate schema →
(script: job fill + QA ≥ 85; scene_plan: job fill) → ghi checkpoint. Stage có cổng duyệt dừng ở `awaiting_human`
(trừ khi --auto); sai thì tự gọi lại kèm danh sách lỗi như runner. Stage assets/edit/compose là script: dùng
./scripts/assets.sh, ./scripts/render.sh. `approve`: duyệt stage đang `awaiting_human` (proposal có thể chọn --angle).
Dùng chung code với runner (services/creative/local_agent.py) nên lỗi/QA y hệt chế độ local qua LINE.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from typing import Callable

from services.creative import local_agent
from libs.contracts.pipeline import CREATIVE
from libs.contracts.studio_config import config
from libs.contracts import checkpoints as checkpoint   # reads; writes via ports (ADR-0018)
from services.creative import engine
from libs.platform.env import load_json, save_json
from libs.platform.platform import data_dir
from libs.contracts.schemas import has_schema, validate
from libs.contracts import pipeline as jobcli          # rows / stage_artifact (ADR-0018)
from libs.common import ports                      # qa (ADR-0018)
from libs.platform import artifacts

Call = Callable[[str, int], tuple[bool, str]]


def _artifacts(job: str, spec: dict) -> dict[str, str]:
    out = {}
    for name in spec.get("outputs", []):
        rel = "captions.md" if name == "captions" else f"{name}.json"
        if (data_dir() / job / rel).is_file():
            out[name] = rel
    return out


def _check(job: str, spec: dict) -> tuple[list[str], str]:
    """Schema + missing outputs + QA of the artifacts just written. Returns (issues, extra info line)."""
    stage, info = spec["name"], ""
    arts = _artifacts(job, spec)
    issues: list[str] = []
    for name, rel in arts.items():
        if rel.endswith(".json") and has_schema(name):
            try:
                validate(name, load_json(data_dir() / job / rel))
            except ValueError as exc:
                issues.append(f"Schema: {exc}")
    missing = [o for o in spec["outputs"] if o not in arts]
    if missing:
        issues.append(f"Chưa ghi {', '.join(missing)}")
    if not issues and stage == "package":                     # studio writes the facts, then QA (services/qa/captions.py)
        ports.qa().captions_finalize(job)
        cq = ports.qa().captions_review(job)
        ports.qa().captions_save_review(job, cq)
        issues = list(cq["issues"])
        info = f"QA caption: {'đạt' if cq['passed'] else 'chưa đạt'}" + (f" · {len(cq['warnings'])} lưu ý" if cq["warnings"] else "")
    if not issues and stage == "scene_plan":
        issues = local_agent.scene_plan_issues(job)
    if not issues and stage == "script":
        ports.qa().hook_annotate_file(data_dir() / job / "script.json")   # the studio scores hook_options (no shell here)
        from libs.contracts.proposal import brief_for_qa              # + the chosen angle (job 0064)
        from libs.platform import artifacts                          # the job's files through the store (ADR-0021)
        qa = ports.qa().script_review(load_json(data_dir() / job / "script.json"),
                       brief_for_qa(load_json(data_dir() / job / "brief.json"),
                                    artifacts.store().read_json(job, "proposal.json", default=None)),
                       load_json(data_dir() / job / "research_brief.json"))
        save_json(data_dir() / job / "qa" / "script_review.json", qa)
        info = f"QA script {qa['score']}/100 (cần ≥ {qa['min_score']})"
        if not qa["passed"]:
            issues = [f"[{i['level']}] {i['message']}" for i in qa["issues"]] + [f"Điểm {qa['score']}/100, cần ≥ {qa['min_score']}"]
        else:
            from services.creative import series
            issues = series.script_issues(job)                 # series episode: open loop → the next episode
    return issues, info


def run_stage(job: str, stage: str | None = None, feedback: str | None = None, auto: bool = False,
              retries: int | None = None, call: Call = local_agent.run_local_agent, reuse_log: bool = False,
              model: str | None = None) -> int:
    """model: local-ai model for THIS run (Ollama tag or api:<account>:<model>); empty = job plan > config > machine."""
    if not (data_dir() / job / "brief.json").is_file():
        print(f"✘ Không thấy job {job}. Tạo: uv run python -m services.orchestrator.job new \"<chủ đề>\" --audience \"…\" --id {job}")
        return 1
    rows = jobcli.rows(job)
    row = next((r for r in rows if r["stage"] == stage), None) if stage else next((r for r in rows if r["status"] != "completed"), None)
    if row is None:
        print(f"✅ Job {job} đã xong mọi stage." if not stage else f"✘ Không có stage {stage}")
        return 0 if not stage else 1
    spec = row["spec"]
    name = spec["name"]
    if name not in CREATIVE:
        print(f"ℹ Stage {name} là việc chạy bằng script (không phải bước sáng tạo). Lệnh: {spec.get('command', '').format(job=job)}")
        return 2
    if row["status"] == "awaiting_human" and not feedback and not stage:
        print(f"⏸ {name} đang chờ duyệt. Duyệt: ./scripts/stage.sh approve {job}   ·   làm lại: ./scripts/stage.sh run {job} {name} --feedback \"…\"")
        return 0

    eng = engine.resolve(job, name, config(), override={"engine": "local", "model": model or ""})
    if model and not engine.MODEL_RE.match(model):
        print(f"✘ Model không hợp lệ: {model!r}")
        return 1
    print(f"▶ {name}: model {eng['model'] or 'tự chọn theo máy'}" + (f" (theo {eng['model_source']})" if eng["model_source"] else ""), flush=True)
    # redoing a step that exists already (or whose later steps exist): keep the old files, open a draft on a released
    # job — after success the later steps become "chưa làm" (services/orchestrator/invalidate.py)
    redo = row["status"] is not None or any(checkpoint.read(job, st) for st in ports.orchestrator().invalidate_downstream(name, job=job))
    with engine.using("local", eng["model"], job, name, fallbacks=eng.get("fallbacks")) as ctx:
        if redo:
            ctx["change"] = ports.orchestrator().invalidate_before_change(job, name, by=f"model {eng['model'] or 'local'}", note="làm lại bằng model")
        return _run_loop(job, name, spec, feedback, auto, retries, call, reuse_log, ctx)


def _run_loop(job: str, name: str, spec: dict, feedback: str | None, auto: bool, retries: int | None, call: Call,
              reuse_log: bool, ctx: dict) -> int:
    lcfg = config().get("line", {})
    retries = int(lcfg.get("local_max_retries", 3)) if retries is None else retries
    timeout = int(lcfg.get("local_timeout_s", 1800))
    issues: list[str] | None = None
    info = ""
    for attempt in range(retries + 1):
        raw = data_dir() / job / "line" / f"local_{name}.log"
        raw.parent.mkdir(parents=True, exist_ok=True)
        if reuse_log and attempt == 0 and raw.is_file():          # re-parse the saved answer, no model call (saves minutes)
            print(f"▶ {name}: đọc lại câu trả lời đã lưu {raw} (không gọi model)", flush=True)
            ok, text = True, local_agent.clean_output(local_agent.unwrap_ollama(local_agent.clean_output(raw.read_text(encoding="utf-8"))))
        else:
            print(f"▶ {name} (lần {attempt + 1}/{retries + 1}): gọi {local_agent.agent_dir()}/chat.sh — model local, có thể vài phút…", flush=True)
            ok, text = call(local_agent.build_prompt(job, spec, feedback, issues), timeout)
        raw.write_text(text, encoding="utf-8")
        if not ok:
            print(f"✘ chat.sh lỗi: {text[-600:]}\n  (Ollama chạy chưa? cd ~/local-ai-agent && bash run.sh)")
            return 1
        issues = local_agent.write_outputs(job, spec, text)
        if not issues and name in ("script", "scene_plan"):
            try:
                if name == "scene_plan":
                    local_agent.apply_character(job)
                if name == "script":
                    local_agent.fill_subtitles(job)
                    local_agent.fit_script(job, call, min(timeout, 600), say=lambda m: print("  " + m, flush=True))
                # a redone script may have other sections: the old scene plan is reset afterwards, not an error
                ports.orchestrator().job_fill(job, plan_mode="if_matches" if name == "script" else "require")
            except (SystemExit, ValueError, KeyError, TypeError) as exc:
                issues = [f"job fill lỗi: {exc}"]
        if not issues:
            issues, info = _check(job, spec)
            if issues and name == "script":
                issues += local_agent.qa_hints(job)               # QA speaks seconds; the model needs syllable counts
        if not issues:
            break
        shown = [ln.strip()[:220] for i in issues for ln in i.splitlines() if ln.strip()][:12]
        print("  ✘ chưa đạt:\n    - " + "\n    - ".join(shown), flush=True)
    else:
        ports.orchestrator().checkpoint_write(job, name, "failed", reason="qa_failed", notes="; ".join(issues or [])[:500])
        print(f"✘ {name}: chưa đạt sau {retries + 1} lần. Câu trả lời gốc: {raw}\n"
              f"  Thử lại: ./scripts/stage.sh run {job} {name}   (thêm --feedback \"…\" để gợi ý)")
        return 1

    arts = _artifacts(job, spec)
    engine.record(job, name, "local", ctx.get("used_model") or ctx.get("model") or None)
    if ctx.get("change"):
        change = ports.orchestrator().invalidate_classify(job, name, ctx["change"]["old"], jobcli.stage_artifact(job, name))
        rep = ports.orchestrator().invalidate_after_change(job, name, change, by=f"model {ctx.get('used_model') or ctx.get('model') or 'local'}",
                                      old=ctx["change"]["old"])
        if rep["reset"]:
            print(f"↺ {name} đổi → các bước sau thành chưa làm: {', '.join(x['label'] for x in rep['reset'])}"
                  + (f" · làm lại: {', '.join(rep['media'])}" if rep["media"] else ""), flush=True)
    for rel in arts.values():
        print(f"  ✔ {data_dir() / job / rel}")
    summary = data_dir() / job / "line" / f"{name}.txt"
    if summary.is_file():
        print("  " + summary.read_text(encoding="utf-8").strip().replace("\n", "\n  "))
    if info:
        print(f"  {info}")
    if spec.get("gate") and not auto:
        ports.orchestrator().checkpoint_write(job, name, "awaiting_human", artifacts=arts, gated=True)
        hint = f" --angle a1|a2|a3" if name == "proposal" else ""
        print(f"⏸ {name} xong — xem file trên rồi duyệt: ./scripts/stage.sh approve {job}{hint}")
    else:
        ports.orchestrator().checkpoint_write(job, name, "completed", artifacts=arts, gated=bool(spec.get("gate")),
                         approved_by="auto" if spec.get("gate") else None,
                         feedback="auto: duyệt tự động (--auto)" if spec.get("gate") else None)
        print(f"✔ {name} hoàn thành. Tiếp: ./scripts/job.sh next {job}")
    return 0


def approve_message(cmd: dict) -> int:
    """ApproveStage v1 (ADR-0020, libs/contracts/messages/ApproveStage.v1.schema.json) → approve()."""
    if cmd.get("version") != 1:
        raise ValueError(f"ApproveStage version {cmd.get('version')!r} is not read here (reads 1)")
    return approve(cmd["job_id"], cmd.get("stage"), cmd.get("angle"), via=cmd["by"])


def approve(job: str, stage: str | None = None, angle: str | None = None, via: str = "CLI") -> int:
    """via: where the approval came from — "CLI" (stage.sh approve) or "UI" (web UI button); written in the checkpoint."""
    rows = jobcli.rows(job)
    row = next((r for r in rows if r["stage"] == stage), None) if stage else next((r for r in rows if r["status"] == "awaiting_human"), None)
    if row is None or row["status"] != "awaiting_human":
        print(f"✘ Job {job} không có stage nào đang chờ duyệt.")
        return 1
    name = row["stage"]
    arts = (checkpoint.read(job, name) or {}).get("artifacts") or _artifacts(job, row["spec"])
    note = f"duyệt qua {via}"
    if name == "proposal":
        prop = artifacts.store().read_json(job, "proposal.json")
        ids = [o["id"] for o in prop["concept_options"]]
        angle = angle or prop.get("selected_concept")
        if angle not in ids:
            print(f"✘ Góc {angle!r} không có. Chọn một trong: {', '.join(ids)}  (vd: approve {job} --angle a2)")
            return 1
        prop["selected_concept"] = angle
        prop["approval"] = {"status": "approved", "by": f"chủ studio ({via})", "at": dt.date.today().isoformat(), "notes": f"Chọn góc {angle} qua {via}"}
        artifacts.store().write_json(job, "proposal.json", prop, schema="proposal")
        note = f"chọn góc {angle} qua {via}"
    ports.orchestrator().checkpoint_write(job, name, "completed", artifacts=arts, gated=True, human_approved=True, feedback=note)
    print(f"👍 Đã duyệt {name}. Tiếp: ./scripts/job.sh next {job}")
    return 0


def set_character(job: str, preset: str) -> int:
    if not (data_dir() / job / "brief.json").is_file():
        print(f"✘ Không thấy job {job}")
        return 1
    try:
        ch = ports.media().character_attach(job, preset)
    except (OSError, ValueError) as exc:
        print(f"✘ {exc}")
        return 1
    print(f"👤 Job {job} dùng nhân vật {ch['name']} · seed {ch['seed']} · "
          + (f"ảnh tham chiếu {ch['ref']} (strength {ch['strength']})" if ch.get("ref") else "không có ảnh tham chiếu (chỉ mô tả + seed)"))
    print(f"   Áp dụng khi: ./scripts/stage.sh run {job} scene_plan  →  ./scripts/assets.sh {job} --only images")
    if checkpoint.read(job, "scene_plan"):
        print(f"   ⚠ Job đã có scene plan: làm lại để đưa {ch['name']} vào: ./scripts/stage.sh run {job} scene_plan, "
              f"rồi ./scripts/assets.sh {job} --only images --force")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="stage", description="Stage sáng tạo bằng model local, không qua LINE")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    p.add_argument("job")
    p.add_argument("stage", nargs="?")
    p.add_argument("--feedback")
    p.add_argument("--auto", action="store_true", help="stage có cổng duyệt: tự duyệt khi QA đạt")
    p.add_argument("--retries", type=int)
    p.add_argument("--reuse-log", action="store_true", help="dùng lại câu trả lời đã lưu ở line/local_<stage>.log, không gọi model")
    p.add_argument("--model", help='model local-ai cho lần này: tên Ollama hoặc "api:<account_id>:<model_id>"')
    p = sub.add_parser("approve")
    p.add_argument("job")
    p.add_argument("stage", nargs="?")
    p.add_argument("--angle")
    p = sub.add_parser("character", help="gắn nhân vật cố định (library/characters/<tên>) cho job")
    p.add_argument("job")
    p.add_argument("preset")
    a = ap.parse_args(argv)
    if a.cmd == "character":
        return set_character(a.job, a.preset)
    if a.cmd == "run":
        return run_stage(a.job, a.stage, a.feedback, a.auto, a.retries, reuse_log=a.reuse_log, model=a.model)
    return approve(a.job, a.stage, a.angle)


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("stage", main, rc_kinds={2: "user_input"}))
