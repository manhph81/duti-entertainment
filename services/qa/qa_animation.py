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
# ADR-0053 K4: asking for comments / follows is never said to a child — a lesson may talk to the child, never this
SOLICIT = re.compile(r"(bình luận|comment|còm men|follow|theo dõi|đăng ký|đăng kí|subscribe|dưới video|like và share|bấm like)", re.I)
# what a children's cartoon never shows (story / lesson / values: "không doạ, không bạo lực, không cảnh đáng sợ")
SCARY = re.compile(r"\b(máu|chết|giết|tai nạn|bị thương|đâm xe|xe đâm|con ma|ma quỷ|quái vật|đánh nhau|bắt cóc)\b", re.I)
from libs.contracts.kids import wrong_sums  # noqa: E402  (shared with the series plan QA, ADR-0053 K6)


def to_viewer(text: str) -> list[str]:
    """The words of a line that talk to the audience instead of the other character."""
    return sorted({m.group(1).lower() for m in TO_VIEWER.finditer(text or "")})


def kind_issues(script: dict, brief: dict | None, research: dict | None = None) -> list[dict]:
    """The rules of a children's cartoon kind (ADR-0053 K4, libs/contracts/kids.py): [] for Giải mã and other videos."""
    from libs.contracts import kids
    kind = kids.variant_of(brief)
    if not kind or not (script.get("cast") or []):
        return []
    issues: list[dict] = []
    add = lambda level, rule, msg: issues.append({"level": level, "rule": rule, "message": msg})  # noqa: E731
    secs = script["sections"]
    said = lambda s: f"{s.get('narration', '')} {s.get('subtitle_text', '')} {s.get('on_screen_text') or ''}"  # noqa: E731
    for s in secs:
        hits = sorted({m.group(1).lower() for m in SCARY.finditer(said(s))})
        if hits:
            add("WARN", "kids_safe", f"{s['id']}: “{', '.join(hits)}” — video cho bé không doạ, không bạo lực, không cảnh đáng sợ")
    if kind == "lesson":
        for s in secs:
            for bad in wrong_sums(said(s)):
                add("BLOCK", "math", f"{s['id']}: phép tính sai “{bad}” — bé sẽ học sai")
        if not any("?" in (s.get("narration") or "") for s in secs):
            add("WARN", "lesson_ask", "Bài học chưa hỏi bé câu nào — hỏi rồi chờ bé trả lời (“Bé thử đoán xem…?”)")
        items = ((research or {}).get("lesson") or {}).get("items") or []
        text = " ".join(said(s) for s in secs).casefold()
        for it in items:
            n = text.count(it.casefold())
            if n < 2:
                add("WARN", "lesson_repeat", f"“{it}” chỉ xuất hiện {n} lần — mỗi thứ được dạy nói ≥ 2 lần (lặp là cách học)")
        if (brief or {}).get("lesson_kind") in ("letters", "numbers", "math") and not any(s.get("on_screen_text") for s in secs):
            add("WARN", "lesson_card", "Chưa câu nào có on_screen_text — chữ / số / phép tính cần hiện to trên màn")
    if kind == "values" and secs and secs[-1].get("kind") != "cta":
        add("WARN", "values_end", "Câu cuối (kind cta) cần nhắc lại quy tắc cho bé nhớ")
    return issues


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
    from libs.contracts import kids
    kind = kids.variant_of(brief)                        # story / lesson / values (ADR-0053 K4), None = Giải mã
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
        line_text = f"{s.get('narration', '')} {s.get('subtitle_text', '')}"
        hits = to_viewer(line_text)
        # ADR-0053 K4: a lesson talks to the child, and a values cartoon says its rule to the child in its last line —
        # never asking for comments / follows (a video for children)
        if kind == "lesson" or (kind == "values" and s is script["sections"][-1]):
            hits = sorted({m.group(1).lower() for m in SOLICIT.finditer(line_text)})
            if hits:
                add("BLOCK", "to_viewer", f"{s['id']}: video cho trẻ em không kêu gọi {', '.join(hits)} — lời mời theo dõi để ở caption")
        elif hits:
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
    # ADR-0053 K2: what the child should see (an animal, a thing, a place) is marked `show` → a real picture on a card
    shows = [s for s in script["sections"] if s.get("show")]
    # a Giải mã cartoon must show what it names — the brief says so explicitly from K4 (the type picked when created); a
    # brief without `mode` (made before ADR-0053, the golden flows) is not held to it
    if not shows and (brief or {}).get("mode") == "facts":
        add("BLOCK", "show", "Giải mã chưa có section nào có `show` — con vật / đồ vật / địa danh được nhắc tới sẽ không có ảnh thật "
                             "cho bé xem (ghi `show: {subject, query}` ở câu nhắc tới lần đầu)")
    for s in shows:
        said_text = f"{s.get('narration', '')} {s.get('subtitle_text', '')}".casefold()
        if s["show"]["subject"].casefold() not in said_text:
            add("WARN", "show", f"{s['id']}: `show` “{s['show']['subject']}” không có trong lời câu này — đặt ở câu nhắc tới nó")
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
    scene_of: dict = {}                                 # section → its scene (1-based)
    shown: dict = {}                                    # scene → {image: card} of its picture cards
    clips: list[str] = []                               # K2b: the scenes with a clip card, one entry per clip
    for si, sc in enumerate(anim["scenes"], 1):
        where = f"cảnh {si}"
        bg = sc.get("background", "room")
        if (bg == "map") != ("map" in sc):
            add("BLOCK", "map", f"{where}: phông \"map\" đi cùng khối \"map\" (nơi được nhắc tới) — thiếu một trong hai")
        elif bg == "map":                               # ADR-0053 K3: places on the map, pins in the right country
            for level, msg in ports.media().map_check(sc["map"]):
                add(level, "map", f"{where}: {msg}")
        elif not (BACKGROUNDS / f"{bg}.svg").is_file():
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
            if cd.get("kind") == "note":                    # a line of text (ADR-0053): nothing to source
                continue
            shown.setdefault(si, {})[cd["image"]] = cd
            if not cd.get("source_url"):
                add("BLOCK", "cards", f"{where}: thẻ ảnh {k} chưa có source_url (http/https) — ảnh thật phải ghi nguồn")
            img = Path(cd["image"])
            if img.is_absolute() or ".." in img.parts:
                add("BLOCK", "cards", f"{where}: thẻ ảnh {k}: đường dẫn ảnh phải nằm trong thư mục job ({cd['image']})")
            elif job is not None and not (job / img).is_file():
                add("WARN", "cards", f"{where}: thẻ ảnh {k}: chưa có file {cd['image']} (tải trước bước dựng)")
            if cd.get("video"):                             # K2b: a clip on the card
                vid = Path(cd["video"])
                clips.append(where)
                if vid.is_absolute() or ".." in vid.parts:
                    add("BLOCK", "cards", f"{where}: thẻ {k}: đường dẫn phim phải nằm trong thư mục job ({cd['video']})")
                elif job is not None and not (job / vid).is_file():
                    add("BLOCK", "cards", f"{where}: thẻ {k}: chưa có file phim {cd['video']}")
        for ln in sc["lines"]:
            scene_of.setdefault(ln.get("section"), si)
    if len(clips) > 2:                                  # K2b: a clip is a treat, not the video
        add("WARN", "cards", f"{len(clips)} thẻ phim — nên tối đa 2 đoạn phim một video")
    if job is not None:
        _illustration_issues(script, job, scene_of, shown, add)
    from libs.contracts import kids
    if kids.variant_of(brief) == "lesson":              # ADR-0053 K4: what is taught shows big — a note card in its scene
        notes = {si: " ".join(c.get("text", "") for c in sc.get("cards", []) if c.get("kind") == "note").casefold()
                 for si, sc in enumerate(anim["scenes"], 1)}
        for s in script["sections"]:
            big = (s.get("on_screen_text") or "").strip()
            if big and s["id"] in scene_of and big.casefold() not in notes.get(scene_of[s["id"]], ""):
                add("WARN", "lesson_card", f"{s['id']}: “{big}” chưa có thẻ chữ ở cảnh {scene_of[s['id']]} — {{\"kind\": \"note\", \"text\": \"{big}\"}}")
    missing = [s for s in order if s not in told]
    if missing:
        add("BLOCK", "coverage", f"Chưa có trong cảnh nào: {', '.join(missing)}")
    dup = sorted({s for s in told if told.count(s) > 1})
    if dup:
        add("BLOCK", "coverage", f"Câu bị nói 2 lần: {', '.join(dup)}")
    if not missing and not dup and told != order:
        add("BLOCK", "order", "Thứ tự câu trong các cảnh khác thứ tự kịch bản")
    return _result(issues, anim)


def _illustration_issues(script: dict, job: Path, scene_of: dict, shown: dict, add) -> None:
    """ADR-0053 K2: every picture fetched for a `show` of the script (illustrations.json, services/media/commons.py) is a
    card of the scene saying that line, credited as fetched; a subject without a free picture → a note card instead."""
    wanted = [s for s in script.get("sections") or [] if s.get("show")]
    f = job / "illustrations.json"
    if not f.is_file():
        if wanted:
            add("BLOCK", "illustrations", f"Kịch bản có {len(wanted)} thứ cần minh hoạ (`show`) nhưng chưa tải ảnh — chạy "
                                          f"`uv run python -m services.media.commons {job.name}` rồi thêm thẻ")
        return
    data = json.loads(f.read_text(encoding="utf-8"))
    for it in data.get("items", []):
        si = scene_of.get(it["section"])
        if si is None:
            continue                                    # the line itself is missing: "coverage" says so
        card = (shown.get(si) or {}).get(it["file"])
        if card is None:
            add("BLOCK", "illustrations", f"cảnh {si}: thiếu thẻ ảnh “{it['subject']}” ({it['section']}) — thêm vào `cards`: "
                                          f"image {it['file']}, caption, credit, source_url như illustrations.json")
        elif it.get("video") and card.get("video") != it["video"]:           # K2b: the clip, not only its last frame
            add("BLOCK", "illustrations", f"cảnh {si}: thẻ “{it['subject']}” là đoạn phim — thêm \"video\": \"{it['video']}\" vào thẻ")
        elif card.get("credit") != it["credit"] or card.get("source_url") != it["source_url"]:
            add("BLOCK", "illustrations", f"cảnh {si}: thẻ “{it['subject']}” phải ghi đúng credit + source_url của illustrations.json "
                                          f"(tác giả và giấy phép: {it['credit']})")
    for m in data.get("missing", []):
        add("WARN", "illustrations", f"Chưa có ảnh tự do cho “{m['subject']}” ({m['section']}): {m['reason']} — dùng thẻ chữ "
                                     "(`kind: note`) hoặc bỏ")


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
