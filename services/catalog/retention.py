"""Read where viewers left a posted video, say WHICH section lost them, and write the lesson to learnings.md.

  uv run python -m services.catalog.retention 0002 retention.csv            # YouTube Studio export
  uv run python -m services.catalog.retention 0002 --points "0:100,3:68,10:52,30:40,58:31"   # read off any chart (TikTok…)
  uv run python -m services.catalog.retention 0002 retention.csv --note "comment hỏi phần 3 nhiều" --no-learn

YouTube Studio: video → Analytics → Engagement → "Audience retention" → download (CSV). The parser takes the
position column (seconds, or % of the video) and the retention column (% or 0–1); any two numeric columns work.
"Relative audience retention" (vs. other videos) is never used: "Audience retention" is preferred, a file with only
the relative column is refused, and the headers used are printed and kept in qa/retention.json ("columns").

Output: projects/<job>/qa/retention.json + one entry on top of the learnings file (services/catalog/learnings.py): the job's channel
(library/channels/<id>/learnings.md) when it was made for one, else library/learnings.md:
  rời sau 3 giây   swipe-away of the hook (the number that matters most on a Short)
  hết hook         lost by the end of the hook section (real voice timings)
  vực              the steepest 2-second drops, each with the section and what was being said
  xem tới cuối     retention 1 s before the end
The thresholds are the studio's rules of thumb (config `learnings.*`), not platform facts.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

import yaml

from libs.platform import PROJECT_ROOT
from services.catalog import learnings
from libs.platform.env import job_path, load_json, save_json
from libs.common import ports                      # qa: hook score (ADR-0018)

HOOK_SWIPE_WARN = 35.0      # % lost in the first 3 s above this → the hook is the fix
CLIFF_MIN = 6.0             # a 2 s drop of at least this many points is a cliff
GAP_S = 0.25                # pause between voice sections (services/media/edit.py GAP_S)


def _cfg() -> dict:
    try:
        return (yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}).get("learnings") or {}
    except OSError:
        return {}


def _num(x: str) -> float | None:
    x = (x or "").strip().replace("%", "").replace(",", ".")
    try:
        return float(x)
    except ValueError:
        return None


def parse_points(spec: str) -> list[tuple[float, float]]:
    """'0:100,3:68,0:45=…' → [(seconds, %)]; a time may be m:ss ('1:05:40' = 1:05 → 40 %)."""
    out = []
    for item in [p.strip() for p in spec.split(",") if p.strip()]:
        *t, v = item.split(":")
        secs = 0.0
        for part in t:
            secs = secs * 60 + float(part)
        out.append((secs, float(v)))
    return sorted(out)


RET_WORDS = ("retention", "giữ chân", "audience", "người xem")
RET_EXACT = ("audience retention", "giữ chân người xem", "giữ chân")
RELATIVE_WORDS = ("relative", "tương đối", "so với")   # vs. other videos of the same length — not who stayed
POS_WORDS = ("position", "vị trí", "time", "thời")


def parse_csv(path: Path, duration: float) -> list[tuple[float, float]]:
    return read_csv(path, duration)[0]


def read_csv(path: Path, duration: float) -> tuple[list[tuple[float, float]], dict]:
    """(points, {"position": header, "retention": header}) — the headers used, so a wrong pick is visible."""
    rows = list(csv.reader(path.read_text(encoding="utf-8-sig").splitlines()))
    if not rows:
        raise SystemExit("File retention trống")
    head = [h.strip().lower() for h in rows[0]]
    has_head = any(_num(h) is None for h in rows[0] if h.strip())
    body = rows[1:] if has_head else rows
    numeric = [i for i in range(len(body[0]) if body else 0) if all(_num(r[i]) is not None for r in body if len(r) > i)]

    ret_i = None
    if has_head:
        named = [i for i, h in enumerate(head) if any(w in h for w in RET_WORDS)]
        absolute = [i for i in named if not any(w in head[i] for w in RELATIVE_WORDS)]
        if named and not absolute:
            raise SystemExit(f"File chỉ có cột giữ chân TƯƠNG ĐỐI ({', '.join(rows[0][i] for i in named)}) — "
                             "cần cột “Audience retention” (% người xem còn ở lại)")
        exact = [i for i in absolute if re.sub(r"\s*\(.*\)\s*$", "", head[i]) in RET_EXACT]
        ret_i = (exact or absolute or [None])[0]
    skip = {i for i, h in enumerate(head) if has_head and any(w in h for w in RELATIVE_WORDS)} | {ret_i}
    pos_i = next((i for i, h in enumerate(head) if has_head and i not in skip and any(w in h for w in POS_WORDS)), None)
    pos_i = pos_i if pos_i is not None else next((i for i in numeric if i not in skip), None)
    ret_i = ret_i if ret_i is not None else next((i for i in numeric if i != pos_i and i not in skip), None)
    if pos_i is None or ret_i is None:
        raise SystemExit("Không tìm thấy 2 cột số (vị trí, % giữ chân) trong file")
    cols = {"position": rows[0][pos_i] if has_head else f"cột {pos_i + 1}",
            "retention": rows[0][ret_i] if has_head else f"cột {ret_i + 1}"}
    pts = [(_num(r[pos_i]), _num(r[ret_i])) for r in body if len(r) > max(pos_i, ret_i)]
    pts = [(p, v) for p, v in pts if p is not None and v is not None]
    if not pts:
        raise SystemExit("File không có dòng số liệu")
    pmax, vmax = max(p for p, _ in pts), max(v for _, v in pts)
    percent_pos = "%" in head[pos_i] if has_head else False
    if percent_pos or pmax > duration + 1 or (pmax <= 1.0 and duration > 2):
        scale = duration / (100.0 if pmax > 1.0 else 1.0)
        pts = [(p * scale, v) for p, v in pts]
    if vmax <= 1.5:                                      # 0–1 ratios → %
        pts = [(p, v * 100) for p, v in pts]
    return sorted(pts), cols


def at(pts: list[tuple[float, float]], t: float) -> float:
    if t <= pts[0][0]:
        return pts[0][1]
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if a <= t <= b:
            return va + (vb - va) * ((t - a) / (b - a) if b > a else 0)
    return pts[-1][1]


def section_spans(job: Path) -> list[dict]:
    """Real section times: voice durations (assets/voice/timings.json) + the gap between sections; else script.json."""
    script = load_json(job / "script.json")
    narr = {s["id"]: s for s in script["sections"]}
    t_f = job / "assets" / "voice" / "timings.json"
    if t_f.is_file():
        spans, t = [], 0.0
        for s in load_json(t_f)["sections"]:
            sec = narr.get(s["section_id"], {})
            spans.append({"id": s["section_id"], "start_s": t, "end_s": t + float(s["duration_s"]),
                          "kind": sec.get("kind", ""), "narration": sec.get("narration", ""),
                          "subtitle_text": sec.get("subtitle_text", "")})
            t += float(s["duration_s"]) + GAP_S
        return spans
    return [{"id": s["id"], "start_s": s["start_s"], "end_s": s["end_s"], "kind": s["kind"], "narration": s["narration"],
             "subtitle_text": s.get("subtitle_text", "")} for s in script["sections"]]


def analyse(job_id: str, pts: list[tuple[float, float]], duration: float) -> dict:
    job = job_path(job_id)
    cfg = _cfg()
    swipe_warn = float(cfg.get("hook_swipe_warn", HOOK_SWIPE_WARN))
    cliff_min = float(cfg.get("cliff_min", CLIFF_MIN))
    spans = section_spans(job)
    hook = next((s for s in spans if s["kind"] == "hook"), spans[0] if spans else None)
    start = at(pts, 0)
    lost3 = start - at(pts, 3)
    hook_end = hook["end_s"] if hook else 5.0
    lost_hook = start - at(pts, hook_end)
    end_ret = at(pts, max(0.0, duration - 1))

    def where(t: float) -> dict | None:
        return next((s for s in spans if s["start_s"] <= t < s["end_s"] + GAP_S), spans[-1] if spans else None)

    drops = []
    t = 0.0
    while t + 2 <= duration:
        drops.append((at(pts, t) - at(pts, t + 2), t))
        t += 1.0
    cliffs, used = [], set()
    for d, t0 in sorted(drops, reverse=True):
        sec = where(t0 + 1)
        key = sec["id"] if sec else round(t0)
        if d < cliff_min or key in used or t0 < 3:          # the first 3 s are the hook swipe, counted above
            continue
        used.add(key)
        cliffs.append({"at_s": t0, "drop": round(d, 1), "section": sec["id"] if sec else None,
                       "said": (sec or {}).get("narration", "")[:160]})
        if len(cliffs) == 3:
            break

    from libs.contracts import series as story              # is_story_job: read side (ADR-0018)
    hs = (ports.qa().hook_section_score(hook, story=story.is_story_job(job_id))   # same score as the script QA
          if hook and hook.get("narration") else None)
    if lost3 > swipe_warn:
        verdict = (f"Hook là chỗ cần sửa: mất {lost3:.0f}% trong 3 giây đầu. Lần sau thử kiểu hook khác "
                   f"(lần này: {hs['formula_label'] if hs else '?'}), đưa con số / “bạn” vào 6 chữ đầu.")
    elif cliffs:
        c = cliffs[0]
        verdict = (f"Đoạn {c['section']} (giây {c['at_s']:.0f}) làm rơi {c['drop']:.0f}%: “{c['said'][:90]}” — "
                   "chuyển ý không báo trước hoặc câu dài; lần sau cắt ngắn / thêm câu treo trước đoạn này.")
    else:
        verdict = "Giữ chân đều, không có vực — nếu ít lượt xem thì vấn đề ở tiêu đề / thumbnail / giờ đăng, không ở kịch bản."
    return {"job": job_id, "duration_s": duration, "start": round(start, 1), "lost_3s": round(lost3, 1),
            "hook_end_s": round(hook_end, 2), "lost_by_hook_end": round(lost_hook, 1), "end_retention": round(end_ret, 1),
            "cliffs": cliffs, "hook": hs, "verdict": verdict, "points": pts}


def lesson_lines(r: dict, note: str | None) -> list[str]:
    h = r["hook"] or {}
    lines = [f"Hook ({h.get('formula_label', '?')}, điểm {h.get('score', '?')}): “{h.get('text', '')[:120]}” → "
             f"rời sau 3 giây {r['lost_3s']:.0f}% · hết hook ({r['hook_end_s']:.1f}s) {r['lost_by_hook_end']:.0f}%",
             f"Xem tới cuối: {r['end_retention']:.0f}% của người bắt đầu xem (video {r['duration_s']:.0f}s)"]
    for c in r["cliffs"]:
        lines.append(f"Vực giây {c['at_s']:.0f} ({c['section']}): −{c['drop']:.0f}% khi nói “{c['said'][:90]}”")
    lines.append(f"Rút ra: {r['verdict']}")
    if note:
        lines.append(f"Ghi chú: {note}")
    return lines


def main(argv: list[str] | None = None) -> int:
    from libs.platform.env import ffprobe
    ap = argparse.ArgumentParser(description="Đọc retention của video đã đăng → bài học cho video sau")
    ap.add_argument("job_id")
    ap.add_argument("csv", nargs="?", type=Path)
    ap.add_argument("--points", help='đọc từ biểu đồ: "0:100,3:68,10:52,…" (giây:%)')
    ap.add_argument("--duration", type=float, help="độ dài video (mặc định đo final.mp4)")
    ap.add_argument("--note", help="ghi chú thêm vào bài học")
    ap.add_argument("--no-learn", action="store_true", help="không ghi vào learnings.md")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    job = job_path(args.job_id)
    if not args.csv and not args.points and args.note:          # a note alone: a hand-written lesson
        title = (load_json(job / "script.json").get("title") if (job / "script.json").is_file() else "") or ""
        f = learnings.add(args.job_id, title, [f"Ghi chú: {args.note}"])
        print(f"✍️ Đã ghi bài học vào {f}")
        return 0
    if not args.csv and not args.points:
        ap.error("cần file CSV retention, --points, hoặc --note")
    dur = args.duration or float(ffprobe(job / "final.mp4").get("duration") or 0)
    pts, cols = (parse_points(args.points), None) if args.points else read_csv(args.csv, dur)
    r = analyse(args.job_id, pts, dur)
    if cols:
        r["columns"] = cols
    (job / "qa").mkdir(exist_ok=True)
    save_json(job / "qa" / "retention.json", r)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        if cols:
            print(f"Đọc cột: vị trí = “{cols['position']}” · giữ chân = “{cols['retention']}”")
        print(f"Rời sau 3 giây: {r['lost_3s']:.0f}% · hết hook ({r['hook_end_s']:.1f}s): {r['lost_by_hook_end']:.0f}% · "
              f"xem tới cuối: {r['end_retention']:.0f}%")
        for c in r["cliffs"]:
            print(f"  ↘ giây {c['at_s']:.0f} ({c['section']}): −{c['drop']:.0f}% · “{c['said'][:80]}”")
        print(f"→ {r['verdict']}")
    if not args.no_learn:
        title = load_json(job / "script.json").get("title", "")
        f = learnings.add(args.job_id, title, lesson_lines(r, args.note))
        print(f"📚 Đã ghi bài học vào {f} — bước Góc / Kịch bản / Caption của video sau sẽ đọc.")
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("retention", main, own_json=True))
