"""QA of a 2D puppet animation episode (pipelines/animation.yaml, docs/ANIMATION-PLAN.md A3).

  dialogue   script.json with `cast` + `who` on every section — checked inside services/qa/qa_script.py (it adds
             these issues to the usual hook / beats / duration / sources checks)
  plan       animation.json (skills/directors/animation_plan.md) against the script, the puppets and the backgrounds

  uv run python -m services.qa.qa_animation <job>        # plan QA (script QA: services.qa.qa_script)

Only real things pass: approved puppets of the cast, their poses / expressions, the actions the composer knows,
backgrounds that exist, every line of the script said once and in order by the right puppet, picture cards with an
http(s) source. BLOCK = the stage cannot pass; WARN = the writer should look again.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from libs.common import ports                       # media owns the puppets (ADR-0018)
from libs.contracts.animation import BACKGROUNDS, AnimError
from libs.platform import artifacts

MIN_CAST, MAX_CAST = 2, 4
MAX_RUN = 3                                   # the same speaker more than this many lines in a row → not a dialogue
MIN_GAP = {"9:16": 0.24, "16:9": 0.16}        # x distance between two characters' centres
# a cartoon is a scene: the characters talk to EACH OTHER — a line that speaks to the viewer breaks it (job 0032:
# "Cùng tớ giải mã nha!", "Bình luận cho tớ biết ngay dưới video nhé! Theo dõi ngay để xem tiếp tập sau nha!")
TO_VIEWER = re.compile(r"(các bạn|cả nhà|mọi người ơi|bình luận|comment|còm men|follow|theo dõi|đăng ký|đăng kí|subscribe|"
                       r"tập sau|tập tới|tập trước|phần sau|phần tiếp|dưới video|video này|xem tiếp|giải mã|like và share|bấm like)", re.I)
MAX_SENTENCES = 2


def to_viewer(text: str) -> list[str]:
    """The words of a line that talk to the audience instead of the other character."""
    return sorted({m.group(1).lower() for m in TO_VIEWER.finditer(text or "")})


def _puppet(pid: str, cache: dict) -> dict | None:
    if pid not in cache:
        try:
            cache[pid] = ports.media().puppet_load(pid)[0]
        except AnimError:
            cache[pid] = None
    return cache[pid]


def dialogue_issues(script: dict, brief: dict | None = None) -> list[dict]:
    """Issues ({level, rule, message}) of a dialogue script; [] when the script has no cast (a narrated short)."""
    cast = [c["puppet"] for c in script.get("cast") or []]
    if not cast:
        return []
    issues: list[dict] = []
    add = lambda level, rule, msg: issues.append({"level": level, "rule": rule, "message": msg})  # noqa: E731
    cache: dict = {}
    if not MIN_CAST <= len(cast) <= MAX_CAST:
        add("BLOCK", "cast", f"Dàn nhân vật có {len(cast)} người — một tập cần {MIN_CAST}–{MAX_CAST} nhân vật nói qua lại")
    if len(set(cast)) != len(cast):
        add("BLOCK", "cast", "Một nhân vật có mặt 2 lần trong cast")
    wanted = set((brief or {}).get("cast") or [])
    if wanted and not set(cast) <= wanted:
        add("BLOCK", "cast", f"Cast có {', '.join(sorted(set(cast) - wanted))} — ngoài dàn nhân vật của brief ({', '.join(sorted(wanted))})")
    for pid in cast:
        meta = _puppet(pid, cache)
        if meta is None:
            add("BLOCK", "cast", f"Không có nhân vật rối {pid!r} (library/puppets/{pid}/)")
        elif meta.get("status") == "draft":
            add("BLOCK", "cast", f"{meta['name']} còn là nháp — duyệt trước (./scripts/anim.sh character-approve {pid} --voice …)")
        elif not meta.get("voice"):
            add("BLOCK", "cast", f"{meta['name']} chưa có giọng (voice trong puppet.json)")
    said = {pid: 0 for pid in cast}
    run, last = 0, None
    for s in script["sections"]:
        who = s.get("who")
        if not who:
            add("BLOCK", "who", f"{s['id']}: thiếu `who` (ai nói câu này)")
            continue
        if who not in said:
            add("BLOCK", "who", f"{s['id']}: {who!r} không có trong cast")
            continue
        said[who] += 1
        run = run + 1 if who == last else 1
        last = who
        if run == MAX_RUN + 1:
            add("WARN", "turns", f"{s['id']}: {who} nói {run} câu liền — hội thoại cần qua lại (người kia hỏi / phản ứng)")
        hits = to_viewer(f"{s.get('narration', '')} {s.get('subtitle_text', '')}")
        if hits:
            add("BLOCK", "to_viewer", f"{s['id']}: nhân vật đang nói với người xem ({', '.join(hits)}) — trong phim nhân vật chỉ nói với nhau; "
                                      "lời mời comment / follow để ở caption")
        n_sent = len([x for x in re.split(r"[.!?…]+", s.get("narration") or "") if x.strip()])
        if n_sent > MAX_SENTENCES:
            add("WARN", "line_length", f"{s['id']}: {n_sent} câu con trong một lượt thoại — thoại thật ngắn hơn (1–2 câu), để bạn kia đáp")
        meta = _puppet(who, cache)
        if not meta:
            continue
        if s.get("emotion") and s["emotion"] not in meta["expressions"]:
            add("BLOCK", "emotion", f"{s['id']}: biểu cảm {s['emotion']!r} không có (có: {', '.join(meta['expressions'])})")
        if s.get("pose") and s["pose"] not in meta["poses"]:
            add("BLOCK", "pose", f"{s['id']}: tư thế {s['pose']!r} không có (có: {', '.join(meta['poses'])})")
        if not s.get("emotion"):
            add("WARN", "emotion", f"{s['id']}: chưa ghi `emotion` — nhân vật sẽ giữ mặt cũ")
    for pid, n in said.items():
        if n == 0 and _puppet(pid, cache):
            add("BLOCK", "cast", f"{_puppet(pid, cache)['name']} có trong cast nhưng không nói câu nào")
    return issues


def plan_review(anim: dict, script: dict, brief: dict | None = None, job: Path | None = None) -> dict:
    """animation.json of an episode → {passed, blocking, issues, metrics}."""
    from libs.contracts import schemas
    issues: list[dict] = []
    add = lambda level, rule, msg: issues.append({"level": level, "rule": rule, "message": msg})  # noqa: E731
    try:
        schemas.validate("animation", anim)
    except schemas.ArtifactInvalid as exc:
        add("BLOCK", "schema", f"animation.json sai schema: {str(exc)[:300]}")
        return _result(issues, anim)
    brief = brief or {}
    aspect = brief.get("aspect") or "9:16"
    W, H = int(anim.get("width", 1080)), int(anim.get("height", 1920))
    if (aspect == "9:16") != (H > W):
        add("BLOCK", "format", f"Khổ {W}×{H} khác khổ của brief ({aspect})")
    cast = {c["puppet"] for c in script.get("cast") or []}
    secs = {s["id"]: s for s in script["sections"]}
    order = [s["id"] for s in script["sections"]]
    cache: dict = {}
    told: list[str] = []
    for si, sc in enumerate(anim["scenes"], 1):
        where = f"cảnh {si}"
        bg = sc.get("background", "room")
        if not (BACKGROUNDS / f"{bg}.svg").is_file():
            have = sorted(p.stem for p in BACKGROUNDS.glob("*.svg"))
            add("BLOCK", "background", f"{where}: không có phông {bg!r} (có: {', '.join(have)})")
        chars = sc["characters"]
        if len(chars) > MAX_CAST:
            add("BLOCK", "characters", f"{where}: {len(chars)} nhân vật — tối đa {MAX_CAST}")
        pids = [c["puppet"] for c in chars]
        for pid in pids:
            if cast and pid not in cast:
                add("BLOCK", "characters", f"{where}: {pid} không có trong cast của kịch bản")
            meta = _puppet(pid, cache)
            if meta is None:
                add("BLOCK", "characters", f"{where}: không có nhân vật rối {pid!r}")
            elif meta.get("status") == "draft":
                add("BLOCK", "characters", f"{where}: {meta['name']} còn là nháp, chưa duyệt")
        xs = sorted(float(c.get("x", 0.5)) for c in chars)
        if any(b - a < MIN_GAP[aspect] for a, b in zip(xs, xs[1:])):
            add("WARN", "layout", f"{where}: 2 nhân vật đứng quá gần (x {xs}) — cách nhau ≥ {MIN_GAP[aspect]}")
        if any(not 0.12 <= x <= 0.88 for x in xs):
            add("WARN", "layout", f"{where}: nhân vật sát mép khung (x {xs})")
        for li, ln in enumerate(sc["lines"], 1):
            sid = ln.get("section")
            lw = f"{where}, câu {li}"
            if not sid or sid not in secs:
                add("BLOCK", "lines", f"{lw}: `section` {sid!r} không có trong script")
                continue
            told.append(sid)
            sec = secs[sid]
            who = int(ln.get("who", 0))
            if who >= len(chars):
                add("BLOCK", "lines", f"{lw}: who = {who} nhưng cảnh chỉ có {len(chars)} nhân vật")
                continue
            if sec.get("who") and pids[who] != sec["who"]:
                expected = sec["who"]
                expected_index = next((i for i, pid in enumerate(pids) if pid == expected), None)
                correction = (f"đặt animation.json `who` = {expected_index} (chỉ số 0-based của {expected} trong characters)"
                              if expected_index is not None else f"thêm {expected} vào characters rồi đặt `who` theo vị trí của nhân vật đó")
                add("BLOCK", "lines", f"{lw} ({sid}): kịch bản cho {expected} nói, cảnh lại cho {pids[who]}; "
                                      f"{correction}, không sửa script.json")
            if ln["audio"] != f"assets/voice/{sid}.wav":
                add("BLOCK", "audio", f"{lw}: audio phải là assets/voice/{sid}.wav (bước giọng đọc ghi vào đó)")
            if ln.get("text") and ln["text"] != (sec.get("subtitle_text") or sec["narration"]):
                add("WARN", "lines", f"{lw} ({sid}): phụ đề khác lời của kịch bản — bước dựng dùng lời kịch bản (giọng đọc câu đó)")
            meta = _puppet(pids[who], cache)
            for key, have, label in (("pose", "poses", "tư thế"), ("expression", "expressions", "biểu cảm")):
                if meta and ln.get(key) and ln[key] not in meta[have]:
                    add("BLOCK", key, f"{lw}: {label} {ln[key]!r} — {meta['name']} không có")
            for r in ln.get("reactions", []):
                if int(r["who"]) >= len(chars):
                    add("BLOCK", "reactions", f"{lw}: phản ứng của nhân vật số {r['who']} — cảnh chỉ có {len(chars)}")
                    continue
                rm = _puppet(pids[int(r["who"])], cache)
                for key, have, label in (("pose", "poses", "tư thế"), ("expression", "expressions", "biểu cảm")):
                    if rm and r.get(key) and r[key] not in rm[have]:
                        add("BLOCK", key, f"{lw}: phản ứng {label} {r[key]!r} — {rm['name']} không có")
        for c in chars:
            if "enter_line" in c and int(c["enter_line"]) >= len(sc["lines"]):
                add("BLOCK", "enter", f"{where}: enter_line {c['enter_line']} — cảnh chỉ có {len(sc['lines'])} câu")
        for k, cd in enumerate(sc.get("cards", []), 1):
            if not cd.get("source_url"):
                add("BLOCK", "cards", f"{where}: thẻ ảnh {k} chưa có source_url (http/https) — ảnh thật phải ghi nguồn")
            img = Path(cd["image"])
            if img.is_absolute() or ".." in img.parts:
                add("BLOCK", "cards", f"{where}: thẻ ảnh {k}: đường dẫn ảnh phải nằm trong thư mục job ({cd['image']})")
            elif job is not None and not (job / img).is_file():
                add("WARN", "cards", f"{where}: thẻ ảnh {k}: chưa có file {cd['image']} (tải trước bước dựng)")
    missing = [s for s in order if s not in told]
    if missing:
        add("BLOCK", "coverage", f"Chưa có trong cảnh nào: {', '.join(missing)}")
    dup = sorted({s for s in told if told.count(s) > 1})
    if dup:
        add("BLOCK", "coverage", f"Câu bị nói 2 lần: {', '.join(dup)}")
    if not missing and not dup and told != order:
        add("BLOCK", "order", "Thứ tự câu trong các cảnh khác thứ tự kịch bản")
    return _result(issues, anim)


def _result(issues: list[dict], anim: dict) -> dict:
    blocks = [i for i in issues if i["level"] == "BLOCK"]
    scenes = anim.get("scenes") or []
    return {"passed": not blocks, "blocking": len(blocks), "issues": issues,
            "metrics": {"scenes": len(scenes), "lines": sum(len(s.get("lines", [])) for s in scenes),
                        "backgrounds": sorted({s.get("background", "room") for s in scenes}),
                        "characters": sorted({c["puppet"] for s in scenes for c in s.get("characters", [])})}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="QA phân cảnh hoạt hình (animation.json)")
    ap.add_argument("job_id")
    a = ap.parse_args(argv)
    st = artifacts.store()                               # the job's files through the store (ADR-0021)
    job = st.local_path(a.job_id)                        # picture cards are checked as real files
    try:
        anim = st.read_json(a.job_id, "animation.json")
        script = st.read_json(a.job_id, "script.json")
    except (OSError, ValueError) as exc:
        raise SystemExit(f"✘ Cần script.json và animation.json hợp lệ trong {job}: {exc}") from exc
    brief = st.read_json(a.job_id, "brief.json", default={})
    res = plan_review(anim, script, brief, job)
    from libs.platform import result
    result.data(**res)
    m = res["metrics"]
    print(f"{'✅' if res['passed'] else '✘'} Phân cảnh {a.job_id}: {m['scenes']} cảnh · {m['lines']} câu · phông "
          f"{', '.join(m['backgrounds'])} · {', '.join(m['characters'])} · {res['blocking']} lỗi chặn")
    for i in res["issues"]:
        print(f"  {'✘' if i['level'] == 'BLOCK' else '⚠'} [{i['rule']}] {i['message']}")
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    from libs.platform import result
    raise SystemExit(result.run("qa_animation", main))
