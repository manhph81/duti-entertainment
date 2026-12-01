"""Job CLI — the executive producer's entry point.

  uv run python -m services.orchestrator.job new "<chủ đề>" --audience "<đối tượng>" [--duration 60]
  uv run python -m services.orchestrator.job status [<job>]     # bảng tiến độ (mọi job nếu bỏ trống)
  uv run python -m services.orchestrator.job next <job>         # stage tiếp theo + skill + lệnh
  uv run python -m services.orchestrator.job fill <job>         # tính start/end cho script + scene_plan
"""

from __future__ import annotations

import argparse
import copy
import re
import shutil
import sys
from pathlib import Path

import yaml

from libs.platform import PROJECT_ROOT
from services.orchestrator import checkpoint
from libs.platform.env import load_json, save_json
from libs.platform.platform import data_dir
from libs.contracts.schemas import validate
from libs.common.script_timing import assign_timings, brief_language, cartoon_overhead, is_dialogue
from libs.contracts.studio_config import speaking_rate

# Read side (manifest + a job's progress) lives in libs (ADR-0018): other services read it there.
from libs.contracts.pipeline import (PIPELINE, PIPELINES, STATUS_VI, pipeline, pipeline_name, rows,  # noqa: E402,F401
                                     stage_names, summary, load, own_gates, stage_tool, tool, video_stage)
from libs.platform import artifacts
from libs.contracts import dub

ICON = {"completed": "✅", "awaiting_human": "⏸️", "in_progress": "🔄", "paused": "⏯️", "failed": "❌", None: "⬜"}


def next_job_id(root: Path | None = None) -> str:
    """Next free id. Jobs moved to _trash/ (web UI delete, "<id>-<time>") still count: an id is never reused,
    so the runner's SQLite row, LINE history and old links can't point at a different video."""
    root = root or data_dir()
    nums = [int(p.name) for p in root.iterdir() if p.is_dir() and re.fullmatch(r"\d{4}", p.name)] if root.is_dir() else []
    trash = root / "_trash"
    nums += [int(p.name[:4]) for p in trash.iterdir() if re.match(r"\d{4}-", p.name)] if trash.is_dir() else []
    return f"{(max(nums) + 1) if nums else 1:04d}"


def cmd_new(args) -> int:
    job_id = args.id or next_job_id()
    job = data_dir() / job_id
    if job.exists():
        raise SystemExit(f"Job {job_id} đã tồn tại")
    job.mkdir(parents=True)
    brief = {"topic": args.topic, "audience": args.audience, "duration_s": args.duration, "language": "vi",
             "platforms": ["tiktok", "reels", "shorts"], "goal": args.goal or "Comment và follow để xem phần tiếp",
             "tone": "Nhanh, gần gũi, hơi bất ngờ; không giảng giải; không hù dọa",
             "constraints": ["Mọi số liệu phải có nguồn trong research_brief",
                             "Không đưa lời khuyên y tế/tài chính cá nhân"]}
    pipe, cast, aspect = (getattr(args, k, None) for k in ("pipeline", "cast", "aspect"))   # callers may pass their own args
    if pipe and pipe != "shorts-viral":
        brief["pipeline"] = pipe
    if cast:
        brief["cast"] = [c.strip() for c in cast.split(",") if c.strip()]
    if aspect:
        brief["aspect"] = aspect
    if getattr(args, "mode", None) == "story":                    # a single 📖 story — may run up to 720 s (ADR-0050)
        brief["mode"] = "story"
    if getattr(args, "language", None) == "en":                   # English video (ADR-0049 story, ADR-0062 cartoon + story-dub)
        brief["language"] = "en"
    story = None
    if pipe == dub.PIPELINE:                                      # lồng tiếng truyện (ADR-0059): story.md + brief.dub
        try:
            story = _dub_brief(args, brief)
        except SystemExit:
            shutil.rmtree(job, ignore_errors=True)                # no half-made job left behind
            raise
    from libs.contracts import channels as channel               # a new job belongs to the default channel (if it has a profile)
    cid = getattr(args, "channel", None) or channel.default_for_new_job()
    if getattr(args, "channel", None) and not channel.load(cid):
        raise SystemExit(f"Không có kênh {cid!r} (library/channels/<id>/channel.json — uv run python -m services.catalog.channel list)")
    if cid:
        brief["channel"] = cid
    try:
        artifacts.store().write_json(job_id, "brief.json", brief, schema="brief")
    except ValueError:
        shutil.rmtree(job, ignore_errors=True)                    # no half-made job left behind
        raise
    print(f"✅ Tạo job {job_id} → {job / 'brief.json'}")
    if story is not None:
        artifacts.store().write_text(job_id, dub.STORY_FILE, story + "\n")
        print(f"   📖 {dub.STORY_FILE}: {len(story)} ký tự · ≈ {brief['duration_s'] // 60} phút {brief['duration_s'] % 60} giây giọng đọc")
        print(f"   Tiếp: job next {job_id} (bước source: tải video + tách lời)")
        return 0
    print(f"   Tiếp: hoàn thiện brief theo skills/directors/intake.md, rồi: job next {job_id}")
    return 0


def _dub_brief(args, brief: dict) -> str:
    """story-dub (ADR-0059): read + clean the story file, put brief.dub / duration_s / aspect in → the story text.
    SystemExit (exit 1, nothing made) on a bad story / link / option."""
    path = getattr(args, "story", None)
    if not path:
        raise SystemExit("story-dub cần --story <file .md | .txt>")
    try:
        story = dub.clean_story(Path(path).read_text(encoding="utf-8"))
        brief["dub"] = dub.dub_block(getattr(args, "link", None), getattr(args, "beat", None), getattr(args, "licence", None) or "",
                                     start_s=getattr(args, "start", None), end_s=getattr(args, "end", None),
                                     fit_mode=getattr(args, "fit", None), music=getattr(args, "music_kind", None),
                                     music_track=getattr(args, "music_track", None))
    except (OSError, UnicodeDecodeError) as exc:
        raise SystemExit(f"Không đọc được truyện {path}: {exc}") from exc
    except dub.StoryError as exc:
        raise SystemExit(f"✘ {exc}") from exc
    lang = brief.get("language", "vi")
    brief.update(dub.brief_fields(story, brief.pop("dub"), brief.get("aspect"), speaking_rate(language=lang),
                                  getattr(args, "goal", None), language=lang))
    return story


def _cut(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 1] + "…"


def cmd_status(args) -> int:
    jobs = [args.job] if args.job else sorted(p.name for p in data_dir().iterdir()
                                              if p.is_dir() and re.fullmatch(r"\d{4}", p.name))
    if not jobs:
        print("Chưa có job nào. Tạo job: ./scripts/new_job.sh \"chủ đề\"")
        return 0
    if not args.job:
        print(f"{'JOB':<5}  {'TIẾN ĐỘ':<15}  {'BƯỚC HIỆN TẠI':<26}  {'AI LÀM':<9}  CHỦ ĐỀ")
        print("-" * 100)
        for j in jobs:
            s = summary(j)
            bar = "#" * s["done"] + "-" * (s["total"] - s["done"])
            print(f"{j:<5}  {bar} {s['done']}/{s['total']:<3}  {_cut(s['now'], 26):<26}  {s['who']:<9}  {_cut(s['topic'], 48)}")
        print("\nChi tiết 1 job: ./scripts/job.sh <job>")
        return 0
    s = summary(args.job)
    print(f"Job {args.job}: {s['topic']}")
    print(f"  Đối tượng: {s['audience']} · {s['duration_s']}s · tiến độ {s['done']}/{s['total']}"
          + (f" · video: {data_dir() / args.job / 'final.mp4'}" if s["final"] else ""))
    print()
    for n, r in enumerate(rows(args.job), 1):
        mark = {"completed": "[x]", "awaiting_human": "[?]", None: "[ ]"}.get(r["status"], "[~]")
        who = "bạn chạy" if r["by"] == "user" else "agent"
        gate = (("tự duyệt" if r["approved_by"] == "auto" else "đã duyệt") if r["approved"] else "cần duyệt") if r["gate"] else ""
        print(f"  {mark} {n}. {r['stage']:<11} {STATUS_VI[r['status']]:<10} {who:<9} {gate:<10} {r['updated']}")
    return 0


def _line_job(job_id: str) -> dict | None:
    """Runner's view of a job (projects/studio.db) if the job came from LINE."""
    from services.orchestrator.repo import Store, db_path
    db = db_path()
    if not db.is_file():
        return None
    return Store(db).get(job_id)


def cmd_next(args) -> int:
    for r in rows(args.job):
        if r["status"] == "completed":
            continue
        st = r["spec"]
        line_job = _line_job(args.job)
        if line_job:
            print(f"📱 Job giao qua LINE · runner: {line_job['state']}"
                  + (" → runner đang CHỜ AGENT làm stage này (chế độ chat)" if line_job["state"] == "waiting_agent" else ""))
            if line_job.get("feedback"):
                print(f"  ✍️ Góp ý từ LINE (phải làm theo): {line_job['feedback']}")
        print(f"▶ Stage: {st['name']}  ({'NGƯỜI DÙNG chạy' if r['by'] == 'user' else 'agent làm'})")
        print(f"  Trạng thái: {r['status'] or 'chưa làm'}")
        if r["status"] == "awaiting_human":
            print("  → Đang chờ NGƯỜI DÙNG duyệt artifact của stage này.")
            angle = " --angle a1|a2|a3" if st["name"] == "proposal" else ""
            print(f"  👉 Duyệt: ./scripts/stage.sh approve {args.job}{angle}"
                  + ("  ·  job LINE: duyệt trên LINE" if line_job else ""))
            nxt = {"assets": f"./scripts/render.sh {args.job}", "compose": f"./scripts/stage.sh run {args.job}  (caption)"}.get(st["name"])
            if nxt:
                print(f"     rồi: {nxt}")
        elif r["by"] != "user" and st["name"] != "edit":                     # edit runs inside render.sh
            print(f"  👉 Model local làm: ./scripts/stage.sh run {args.job}   (hoặc trong chat: \"làm tiếp job {args.job}\")")
        print(f"  Skill: {st.get('skill')}")
        if st.get("inputs"):
            print(f"  Đầu vào: {', '.join(st['inputs'])}")
        print(f"  Đầu ra: {', '.join(st.get('outputs', []))}{'  · có cổng duyệt' if st.get('gate') else ''}")
        if st.get("command"):
            print(f"  Lệnh: {st['command'].format(job=args.job)}")
        for item in st.get("review", []):
            print(f"  ☐ {item}")
        return 0
    print(f"✅ Job {args.job} đã xong mọi stage. Video: {data_dir() / args.job / 'final.mp4'}")
    return 0


PLAN_MODES = ("require", "if_matches")


def compute_fill(script: dict, plan: dict | None, plan_mode: str = "require",
                 language: str = "vi", tempo: float = 1.0) -> tuple[dict, dict | None, dict]:
    """Pure part of `fill` (writes nothing): → (script, plan or None, result), both validated.

    plan_mode "require": every scene must point at a section of the script (SystemExit otherwise) — for a scene plan
    that was just written. "if_matches": a script whose sections changed (redo / edit of the script step) leaves an
    old scene plan untouched (plan → None, result["plan_skipped"] = orphan scenes); that plan is reset as a later step.
    language "en" (brief.language, ADR-0049): words at tts.en.words_per_s instead of syllables. tempo (ADR-0053,
    libs/contracts/kids.tempo): a video for children is read slower, so the same words take longer.
    """
    if plan_mode not in PLAN_MODES:
        raise ValueError(f"plan_mode must be one of {PLAN_MODES}")
    script = copy.deepcopy(script)
    total = assign_timings(script["sections"], speaking_rate(language=language) * tempo, language=language)
    if is_dialogue(script):                              # a cartoon: + each scene's lead-in / tail + 0.3 s a line (real length)
        total = round(total + cartoon_overhead(len(script["sections"])), 2)
    script["duration_s"] = total
    validate("script", script)
    result: dict = {"script_duration_s": total, "scenes": 0}
    if plan is None:
        return script, None, result
    plan = copy.deepcopy(plan)
    spans = {s["id"]: (s["start_s"], s["end_s"]) for s in script["sections"]}
    orphans = [sc["id"] for sc in plan["scenes"] if sc["section_id"] not in spans]
    if orphans:
        if plan_mode == "if_matches":
            result["plan_skipped"] = orphans
            return script, None, result
        raise SystemExit(f"Cảnh trỏ tới section không tồn tại: {', '.join(orphans)}")
    for sid, (a, b) in spans.items():
        scenes = [sc for sc in plan["scenes"] if sc["section_id"] == sid]
        step = (b - a) / max(1, len(scenes))
        for k, sc in enumerate(scenes):
            sc["start_s"], sc["end_s"] = round(a + k * step, 2), round(a + (k + 1) * step, 2)
    validate("scene_plan", plan)
    result["scenes"] = len(plan["scenes"])
    result["short_scenes"] = [sc["id"] for sc in plan["scenes"] if sc["end_s"] - sc["start_s"] < 2.5]
    result["long_scenes"] = [sc["id"] for sc in plan["scenes"] if sc["end_s"] - sc["start_s"] > 7.0]
    return script, plan, result


def job_language(job_id: str) -> str:
    """brief.language of the job ("vi" when there is no readable brief) — ADR-0049."""
    try:
        brief = artifacts.store().read_json(job_id, "brief.json", default=None)
    except ValueError:
        brief = None
    return brief_language(brief)


def job_tempo(job_id: str) -> float:
    """How fast the voices of the job are read: 1.0, a video for children slower (ADR-0053, kids.tempo)."""
    from libs.contracts import kids
    try:
        return kids.tempo(artifacts.store().read_json(job_id, "brief.json", default=None))
    except ValueError:
        return 1.0


def fill(job_id: str, plan_mode: str = "require") -> dict:
    """Fill script section times from syllable estimates; split each section among its scenes.

    Everything is checked before anything is written: an orphan scene no longer leaves a half-updated script.
    """
    st = artifacts.store()
    script, plan, result = compute_fill(st.read_json(job_id, "script.json"),
                                        st.read_json(job_id, "scene_plan.json", default=None), plan_mode, job_language(job_id),
                                        job_tempo(job_id))
    st.write_json(job_id, "script.json", script)
    if plan is not None:
        st.write_json(job_id, "scene_plan.json", plan)
    return result


def cmd_fill(args) -> int:
    r = fill(args.job)
    print(f"✅ script: {r['script_duration_s']:.1f}s · scene_plan: {r['scenes']} cảnh")
    for key, msg in (("short_scenes", "< 2.5s"), ("long_scenes", "> 7s")):
        if r.get(key):
            print(f"  ⚠ Cảnh {msg}: {', '.join(r[key])}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="job")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new")
    p.add_argument("topic")
    p.add_argument("--audience", required=True)
    p.add_argument("--duration", type=int, default=60)
    p.add_argument("--goal")
    p.add_argument("--id")
    p.add_argument("--pipeline", choices=PIPELINES, default="shorts-viral", help="animation = hoạt hình rối 2D")
    p.add_argument("--cast", help="hoạt hình: id nhân vật rối, cách nhau dấu phẩy (niblet,biscuit)")
    p.add_argument("--aspect", choices=("9:16", "16:9"), help="hoạt hình: khổ video (mặc định 9:16)")
    p.add_argument("--channel", help="kênh của job (library/channels/<id>); mặc định: kênh mặc định")
    # story-dub (ADR-0059): the story read word for word over a YouTube video with its voice taken out
    p.add_argument("--story", help="story-dub: file truyện (.md / .txt), đọc nguyên văn")
    p.add_argument("--link", help="story-dub: link YouTube của video nền")
    p.add_argument("--beat", help="story-dub: hoặc id một bài Tách beat đã có video")
    p.add_argument("--licence", choices=dub.LICENCES, help="story-dub: video là của tôi / có giấy phép / chỉ dùng riêng")
    p.add_argument("--start", type=float, help="story-dub: bỏ N giây đầu video")
    p.add_argument("--end", type=float, help="story-dub: chỉ dùng video tới giây này")
    p.add_argument("--music-kind", choices=dub.MUSIC_KINDS, help="story-dub: nhạc nền = video (tiếng của video, mặc định) | library (ADR-0061)")
    p.add_argument("--music-track", help="story-dub: bài trong library/music/ (nhạc thư viện; trống = bài ít job dùng nhất)")
    p.add_argument("--language", choices=("vi", "en"),
                   help="tiếng Anh: truyện lẻ (ADR-0049), hoạt hình + lồng tiếng truyện (ADR-0062) — mặc định vi")
    p.add_argument("--fit", choices=dub.FIT_MODES, help="story-dub: khung khác video gốc → blur (phông mờ) | crop (cắt giữa)")
    p.set_defaults(fn=cmd_new)
    p = sub.add_parser("status")
    p.add_argument("job", nargs="?")
    p.set_defaults(fn=cmd_status)
    for name, fn in (("next", cmd_next), ("fill", cmd_fill)):
        p = sub.add_parser(name)
        p.add_argument("job")
        p.set_defaults(fn=fn)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("job", main, rc_kinds={2: "user_input"}))
