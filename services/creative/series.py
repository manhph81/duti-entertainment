"""Series of videos (docs/SERIES-PLAN.md S1): the plan — one shared research pool + N episodes — and its QA.

  projects/_series/<id>/series.json         schemas/series.schema.json (settings, state, episodes)
  projects/_series/<id>/research_pool.json  facts for the whole series (fact items of schemas/research_brief.schema.json)
  projects/_series/<id>/usage.jsonl         model calls of the planning (services/creative/usage.py)
  projects/_series/<id>/story_bible.json    settings.mode story (S5, services/creative/story.py): truyện hư cấu — replaces the pool

States: draft → planning (task series_plan running) → review (plan passed QA, waiting for the person) | approved
(review_plan off, or approved) → running … (S2). plan_failed: QA still failing after the retries. cancelled.
The `_series` folder never looks like a job: job ids are 4 digits.

Model calls live in services/creative/series_plan.py; this module is pure: prompt, parse, QA, apply, list.
"""

from __future__ import annotations

import datetime as dt
import functools
import hashlib
import json
import os
import re
import threading
import unicodedata
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from libs.platform import PROJECT_ROOT
from libs.common import ports                      # qa: research links (ADR-0018)
from services.creative import story
from libs.platform.platform import data_dir
from libs.contracts.schemas import validate

# Read side (series.json, episode file) lives in libs (ADR-0018); creating / planning / approving stays here.
from libs.contracts.series import DIR, EPISODE_FILE, ID_RE, episode_of, load, root, sdir  # noqa: E402,F401
from libs.platform import artifacts
from services.creative import repo

POOL = "research_pool.json"
TITLE_MAX = 60
FACTS_MIN = 3                     # per episode (blocking): a job research_brief needs ≥ 3 facts
FACTS_GOOD = 3                    # per episode (the pool needs N × 3)
EDITABLE = ("review", "approved", "plan_failed")
RUN_EDITABLE = ("running", "paused")      # S4: only the episodes not made yet
SKILL = "skills/directors/series_plan.md"
# words that say nothing about the topic (open loop ↔ next question check)
_STOP = set("""bạn có không là của và thì mà này đó những một các được cho với khi để như sẽ đã đang rất nhiều hơn
nhất lại ra vào trong ngoài trên dưới sau trước nữa thế nào gì sao tại vì nên nhé nha ạ ơi cùng cũng chỉ vẫn hay hoặc
phần tập video tiếp theo xem câu hỏi trả lời liệu thật sự điều""".split())


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


# Every read-modify-write of a series.json in this process holds LOCK (runner tick, web UI, LINE): before, the tick
# saved a copy loaded at the start of its loop over a pause / budget change made meanwhile. Re-entrant: helpers nest.
from libs.contracts.series import CHAT_BLOCK, LOCK, MUSIC_LIBRARY, locked  # noqa: E402,F401  (one lock for every service, ADR-0018)


def save(data: dict) -> dict:
    data["updated"] = _now()
    validate("series", data)
    return repo.write(data)


def pool(sid: str) -> dict | None:
    f = sdir(sid) / POOL
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None


def plan_engine(settings: dict, cfg: dict) -> dict:
    """Engine / model the planning will use (services/creative/series_plan.py): the series' settings > config creative · research >
    what run.sh found. API / LINE check it when the series is made: engine chat can't plan (CHAT_BLOCK)."""
    from services.creative import engine
    over = {k: settings.get(k) or "" for k in ("engine", "model", "claude_model")}
    if settings.get(engine.FALLBACK_FIELD):
        over[engine.FALLBACK_FIELD] = list(settings[engine.FALLBACK_FIELD])
    return engine.resolve(None, "research", cfg, override=over)


def advice_rev(data: dict) -> str:
    """Short fingerprint of the plan's advice (ids a1…aN are renumbered by every review): a "Đồng ý sửa" sent with the
    fingerprint the person SAW is refused when the advice changed meanwhile (another tab, a plan edit)."""
    raw = json.dumps(data.get("plan_advice") or [], ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


def mode_of(data: dict) -> str:
    """facts (kiến thức có nguồn — series made before S5 have no mode) | story (truyện hư cấu, services/creative/story.py)."""
    return (data.get("settings") or {}).get("mode") or "facts"


def plan_of(data: dict, episodes: list[dict], title: str | None = None, hashtag: str | None = None) -> dict:
    """The plan as QA reads it: title, hashtag, episodes + the series' research pool (facts) or story bible (story)."""
    p = {"title": data.get("title", "") if title is None else title, "hashtag": data.get("hashtag", "") if hashtag is None else hashtag,
         "episodes": episodes}
    if story.is_story(data):
        p["story"] = story.bible(data["id"])
    else:
        p["research"] = pool(data["id"])
    return p


def list_all() -> list[dict]:
    out = repo.read_all()
    return sorted(out, key=lambda s: (s.get("created", ""), s.get("id", "")), reverse=True)


def next_id() -> str:
    nums = [int(p.name[1:]) for p in root().glob("S*") if ID_RE.match(p.name)] if root().is_dir() else []
    return f"S{(max(nums) + 1) if nums else 1:02d}"


from libs.contracts.series import MODE_LABEL, OUTLINE_MAX  # noqa: F401 (moved, ADR-0018)


def clean_outline(text: str | None) -> str | None:
    """Nhân vật & phác thảo as the person wrote it: line breaks kept, trailing spaces / runs of blank lines dropped."""
    lines = [ln.rstrip() for ln in str(text or "").replace("\r\n", "\n").split("\n")]
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    if len(out) > OUTLINE_MAX:
        raise ValueError(f"Nhân vật & phác thảo tối đa {OUTLINE_MAX} ký tự (đang có {len(out)})")
    return out or None


@locked
def create(theme: str, settings: dict, outline: str | None = None) -> dict:
    """New series in state draft (the planning task is started by the caller). outline: the person's characters +
    plot (story) / notes (facts) — the plan follows it."""
    data = {"id": next_id(), "theme": " ".join(theme.split()), "state": "draft", "created": _now(), "settings": settings,
            "outline": clean_outline(outline),
            "episodes": [], "plan_issues": [], "plan_warnings": [], "approved_by": None, "feedback": None}
    return save(data)


@locked
def set_state(sid: str, state: str, **extra) -> dict:
    data = load(sid)
    data["state"] = state
    data.update(extra)
    return save(data)


# ---------------------------------------------------------------- research pool: fact items of research_brief
def _pool_validator() -> Draft202012Validator:
    rb = json.loads((PROJECT_ROOT / "schemas" / "research_brief.schema.json").read_text(encoding="utf-8"))
    schema = {"type": "object", "required": ["topic", "researched_at", "facts", "avoid"], "additionalProperties": False,
              "properties": {k: rb["properties"][k] for k in ("topic", "researched_at", "facts", "avoid", "gaps") if k in rb["properties"]}}
    return Draft202012Validator(schema, format_checker=FormatChecker())


def pool_issues(research: dict | None) -> list[str]:
    if not isinstance(research, dict):
        return ["Thiếu “research” (research chung của series)"]
    return [f"research: {'/'.join(str(x) for x in e.path) or '(gốc)'}: {e.message}"[:300]
            for e in sorted(_pool_validator().iter_errors(research), key=lambda e: list(e.path))][:12]


# ---------------------------------------------------------------- QA of a plan
def _words(text: str) -> set[str]:
    t = unicodedata.normalize("NFC", (text or "").lower())
    return {w for w in re.findall(r"\w+", t) if len(w) > 1 and w not in _STOP and not w.isdigit()}


def _norm(text: str) -> str:
    return " ".join(sorted(_words(text)))


def review(plan: dict, n: int, mode: str = "facts", outline: str | None = None) -> dict:
    """{passed, issues, warnings} of a plan = {title, hashtag, research | story, episodes}. Issues block (the model writes
    again). mode story (services/creative/story.py): a story bible + beats per episode instead of the research pool + fact ids."""
    issues: list[str] = []
    warns: list[str] = []
    advice: list[dict] = []                    # warnings with a recommended fix (UI: “Đồng ý sửa theo đề xuất”)

    def advise(a: dict, episode: int) -> None:
        warns.append(a["text"])
        advice.append({"episode": episode, **a})

    is_story = mode == story.MODE
    eps = plan.get("episodes") if isinstance(plan.get("episodes"), list) else []
    research = plan.get("research")
    facts = {} if is_story else {f.get("id"): f for f in (research or {}).get("facts", []) if isinstance(f, dict)}
    issues += story.bible_issues(plan.get("story")) if is_story else pool_issues(research)
    if not (plan.get("title") or "").strip():
        issues.append("Thiếu “title” (tên series)")
    if not re.fullmatch(r"#[a-z0-9]{3,40}", plan.get("hashtag") or ""):
        issues.append(f"“hashtag” phải là 1 hashtag không dấu, chữ thường (vd #giacngucungnao), đang là {plan.get('hashtag')!r}")
    if len(eps) != n:
        issues.append(f"Cần đúng {n} tập, đang có {len(eps)}")
    if not is_story and len(facts) < FACTS_MIN * n:
        issues.append(f"Research chung cần ≥ {FACTS_MIN * n} fact ({FACTS_MIN} / tập, nên {FACTS_GOOD} / tập), đang có {len(facts)}")
    elif not is_story and len(facts) < FACTS_GOOD * n:
        warns.append(f"Research chung có {len(facts)} fact — nên ≥ {FACTS_GOOD * n} ({FACTS_GOOD} / tập)")
    used: dict[str, int] = {}
    seen_q: dict[str, int] = {}
    seen_t: dict[str, int] = {}
    for i, ep in enumerate(eps, 1):
        if not isinstance(ep, dict):
            issues.append(f"Tập {i}: không phải object")
            continue
        tag = f"Tập {i}"
        if ep.get("n") != i:
            issues.append(f"{tag}: “n” phải là {i} (đánh số 1…{n} theo thứ tự)")
        for key, label in (("title", "tiêu đề"), ("question", "câu hỏi chính"), ("angle", "góc")):
            if key == "question" and is_story:                       # truyện: "điều người xem muốn biết" is optional
                continue
            if len((ep.get(key) or "").strip()) < 3:
                issues.append(f"{tag}: thiếu {label} (“{key}”)")
        if len(ep.get("title") or "") > TITLE_MAX:
            issues.append(f"{tag}: tiêu đề dài {len(ep['title'])} ký tự (tối đa {TITLE_MAX})")
        for store, key, label in ((seen_q, "question", "câu hỏi"), (seen_t, "title", "tiêu đề")):
            k = _norm(ep.get(key) or "")
            if k and k in store:
                issues.append(f"{tag}: {label} trùng tập {store[k]}")
            elif k:
                store[k] = i
        if is_story:
            more, adv = story.episode_issues(ep, tag, plan.get("story"))
            issues += more
            for a in adv:
                advise(a, i)
        ids = ep.get("fact_ids") if isinstance(ep.get("fact_ids"), list) and not is_story else []
        if len(ids) < FACTS_MIN and not is_story:
            issues.append(f"{tag}: cần ≥ {FACTS_MIN} fact (“fact_ids”), đang có {len(ids)}")
        for fid in ids:
            if fid not in facts:
                issues.append(f"{tag}: fact {fid} không có trong research chung")
            elif fid in used:
                issues.append(f"{tag}: fact {fid} đã dùng ở tập {used[fid]} — mỗi fact chỉ 1 tập")
            else:
                used[fid] = i
        loop = (ep.get("open_loop") or "").strip()
        if i < len(eps):
            nxt = eps[i] if isinstance(eps[i], dict) else {}
            common = _words(loop) & (_words(nxt.get("question") or "") | _words(nxt.get("title") or ""))
            if not loop:
                issues.append(f"{tag}: thiếu “open_loop” ({'cliffhanger' if is_story else 'câu hỏi'} dẫn sang tập {i + 1})")
            elif is_story:                                           # a reveal / a hanging line is fine: only a note
                if not story.follows(loop, nxt):
                    advise(story.cliffhanger_advice(i, loop, nxt), i + 1)
            elif len(common) < 2:
                issues.append(f"{tag}: open loop “{loop[:80]}” chưa nhắc câu hỏi của tập {i + 1} (“{(nxt.get('question') or '')[:80]}”)")
        elif loop:
            issues.append(f"Tập {i} là tập cuối: để “open_loop” trống (chốt series + CTA follow)")
        if i > 1 and not is_story and not (ep.get("recap") or "").strip():       # truyện: optional (written from the cliffhanger)
            prev = eps[i - 2] if isinstance(eps[i - 2], dict) else {}
            advise({"text": f"{tag}: chưa có câu nhắc tập trước — người xem vào thẳng tập {i} khó bắt kịp.",
                    "fix": f"Viết 1 câu ≤ 15 âm tiết nhắc ý chính tập {i - 1} (“{(prev.get('title') or '')[:60]}”), đặt ngay sau câu mở đầu.",
                    "instruction": f"{tag}: viết “recap” — 1 câu ≤ 15 âm tiết nhắc ý chính tập {i - 1} (“{prev.get('title') or ''}”)."}, i)
    unused = [fid for fid in facts if fid not in used]
    if unused:
        warns.append(f"Fact chưa dùng ở tập nào: {', '.join(unused[:10])}")
    if is_story and outline:                                   # the person's own characters must be in the story
        for a in story.outline_advice(outline, plan.get("story")):
            advise(a, 1)
    advice = [{"id": f"a{k}", **a} for k, a in enumerate(advice, 1)]
    return {"passed": not issues, "issues": list(dict.fromkeys(issues)), "warnings": list(dict.fromkeys(warns)), "advice": advice}


def checked_review(plan: dict, n: int, mode: str = "facts", outline: str | None = None,
                   budget_s: float | None = None) -> dict:
    """review() + do the research's source links open (services/qa/link_check.py, network)? A dead link (404 / no such host)
    blocks like any QA issue — the model rewrites that fact with a real source; a link that cannot be told (403, timeout)
    is a warning (`source_warnings`, kept in plan_warnings after apply). Story series: no sources to check."""
    qa = review(plan, n, mode, outline)
    li, lw = ([], []) if mode == story.MODE else ports.qa().links_research_issues(plan.get("research"), budget_s=budget_s)
    return {**qa, "passed": qa["passed"] and not li, "issues": list(dict.fromkeys(qa["issues"] + li)),
            "warnings": qa["warnings"] + lw, "source_warnings": lw}


def replan_blocker(data: dict) -> str | None:
    """Why a NEW plan (model re-planning, apply) must not replace this one — None = allowed.

    Once an episode has a job, a new plan would keep that job under episode n but give it another title, question and
    fact ids (and renumber the research pool): edit the episodes not made yet instead (edit_plan → edit_running).
    """
    if data["state"] in ("running", "done", "cancelled", *RUN_EDITABLE):
        return f"Series {data['id']} đang “{data['state']}” — không lập lại kế hoạch (sửa các tập chưa làm bằng Sửa kế hoạch)"
    made = [e["n"] for e in data.get("episodes", []) if e.get("job")]
    if made:
        return (f"Series {data['id']} đã có tập {', '.join(map(str, made))} được làm — không lập lại kế hoạch "
                "(sửa các tập chưa làm bằng Sửa kế hoạch)")
    return None


@locked
def apply(sid: str, plan: dict, *, approve: bool | None = None, by: str = "") -> dict:
    """Write a plan that passed QA: research_pool.json + episodes in series.json. approve None → settings.review_plan."""
    data = load(sid)
    made = [e["n"] for e in data.get("episodes", []) if e.get("job")]
    if made:                                                     # see replan_blocker: never re-map episodes with a job
        raise ValueError(f"Series {sid}: tập {', '.join(map(str, made))} đã có job — không thay kế hoạch")
    is_story = story.is_story(data)
    keep = {e["n"]: e for e in data.get("episodes", [])}
    data["title"] = " ".join(plan["title"].split())[:120]
    data["hashtag"] = plan["hashtag"]
    # cut to series.schema.json (title 120 · question 300 · angle 500): QA does not check lengths, save() validates them
    data["episodes"] = [{"n": e["n"], "title": e["title"].strip()[:120], "question": (e.get("question") or "").strip()[:300],
                         "angle": e["angle"].strip()[:500],
                         "fact_ids": [] if is_story else list(e["fact_ids"]),
                         **({"beats": story.clean_beats(e.get("beats"))} if is_story else {}),
                         "recap": (e.get("recap") or "").strip()[:300], "open_loop": (e.get("open_loop") or "").strip()[:300],
                         "job": (keep.get(e["n"]) or {}).get("job"), "status": (keep.get(e["n"]) or {}).get("status", "planned")}
                        for e in plan["episodes"]]
    qa = review(plan, data["settings"]["episodes"], mode_of(data), data.get("outline"))
    data["plan_issues"], data["plan_warnings"], data["plan_advice"] = qa["issues"], qa["warnings"], qa["advice"]
    auto = (not data["settings"]["review_plan"]) if approve is None else approve
    data["state"] = "approved" if auto and qa["passed"] else "review"
    data["approved_by"] = (by or "tự duyệt (không duyệt kế hoạch)") if data["state"] == "approved" else None
    validate("series", {**data, "updated": _now()})              # refused → nothing written: pool / bible stay with the old plan
    if is_story:
        story.write_bible(sid, plan["story"])
    else:
        (sdir(sid) / POOL).write_text(json.dumps(plan["research"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return save(data)


@locked
def edit_running(sid: str, title: str | None, hashtag: str | None, episodes: list[dict]) -> dict:
    """S4: series running / paused — the episodes already made stay as they are (first, in order); `episodes` = the
    ones NOT made yet (edit, reorder, add, remove). Open-loop mismatches of made episodes are warnings (video exists)."""
    data = load(sid)
    is_story = story.is_story(data)
    made = [e for e in data["episodes"] if e.get("status", "planned") != "planned"]
    eps = [*made, *[{**{k: e.get(k, "") for k in ("title", "question", "angle", "recap", "open_loop")},
                     "fact_ids": [] if is_story else list(e.get("fact_ids") or []),
                     **({"beats": story.clean_beats(e.get("beats"))} if is_story else {}),
                     "job": None, "status": "planned"} for e in episodes]]
    eps = [{**e, "n": i} for i, e in enumerate(eps, 1)]
    if not 3 <= len(eps) <= 10:
        raise ValueError(f"Series cần 3–10 tập, đang có {len(eps)} ({len(made)} tập đã làm)")
    plan = plan_of(data, eps, title, hashtag)
    qa = review(plan, len(eps), mode_of(data), data.get("outline"))
    locked = [f"Tập {e['n']}:" for e in made]
    keep = [i for i in qa["issues"] if not any(i.startswith(t) and "open loop" in i for t in locked)]
    warns = qa["warnings"] + [f"{i} — tập này đã làm xong, video giữ nguyên" for i in qa["issues"] if i not in keep]
    if keep:
        raise ValueError("Kế hoạch chưa đạt: " + "; ".join(keep[:4]))
    data.update(title=plan["title"], hashtag=plan["hashtag"], episodes=eps, plan_warnings=warns,
                plan_advice=[a for a in qa["advice"] if a["episode"] > len(made)])   # made episodes: video exists
    data["settings"]["episodes"] = len(eps)
    return save(data)


@locked
def edit_plan(sid: str, title: str | None, hashtag: str | None, episodes: list[dict]) -> dict:
    """The person edits the plan (titles, questions, order, add / remove): renumbered, re-checked, back to review."""
    data = load(sid)
    if data["state"] in RUN_EDITABLE:
        return edit_running(sid, title, hashtag, episodes)
    if data["state"] not in EDITABLE:
        raise ValueError(f"Series {sid} đang ở trạng thái “{data['state']}” — chỉ sửa được kế hoạch khi chưa chạy")
    eps = [{**e, "n": i} for i, e in enumerate(episodes, 1)]
    plan = plan_of(data, eps, title, hashtag)
    n = len(eps)
    data["settings"]["episodes"] = max(3, min(10, n)) if n else data["settings"]["episodes"]
    save(data)
    out = apply(sid, plan, approve=False) if plan.get("story" if story.is_story(data) else "research") else data
    if n != out["settings"]["episodes"]:
        out["plan_issues"] = [f"Series cần 3–10 tập, đang có {n}", *out["plan_issues"]]
        save(out)
    return out


@locked
def set_outline(sid: str, outline: str | None) -> dict:
    """Nhân vật & phác thảo changed: used by the next planning (Lập lại kế hoạch); the current plan stays as it is."""
    data = load(sid)
    if data["state"] in ("done", "cancelled"):
        raise ValueError(f"Series {sid} đang “{data['state']}” — không sửa phác thảo")
    data["outline"] = clean_outline(outline)
    return save(data)


@locked
def set_mode(sid: str, mode: str, by: str = "chủ studio (UI)") -> dict:
    """Change the kind of a series that has no episode made yet (S5): facts ⇄ story. The two plans share nothing
    (research pool + fact ids ⇄ story bible + beats), so the old plan is kept in versions/plan/<id>/ and cleared:
    the series is back to draft, to be planned again (the caller starts the series_plan task). Settings stay."""
    data = load(sid)
    if mode not in MODE_LABEL:
        raise ValueError("Loại series: facts (kiến thức có nguồn) | story (truyện nhiều tập)")
    if mode == mode_of(data):
        raise ValueError(f"Series {sid} đã là series {MODE_LABEL[mode]}")
    blocker = replan_blocker(data)
    if blocker:
        raise ValueError(blocker.replace("không lập lại kế hoạch", "không đổi loại series"))
    if data["state"] == "planning":
        raise ValueError(f"Series {sid} đang lập kế hoạch — chờ xong rồi đổi loại")
    old = mode_of(data)
    ports.orchestrator().versions_save(f"{DIR}/{sid}", "plan", by=by, note=f"trước khi đổi loại series: {MODE_LABEL[old]} → {MODE_LABEL[mode]}",
                  files=[repo.FILE, POOL, story.BIBLE, "plan_answer.log"])
    for name in (POOL, story.BIBLE):                          # the old kind's plan must not be read by the new one
        (sdir(sid) / name).unlink(missing_ok=True)
    data["settings"]["mode"] = mode
    for k in ("title", "hashtag"):
        data.pop(k, None)
    data.update(state="draft", episodes=[], plan_issues=[], plan_warnings=[], plan_advice=[], approved_by=None, feedback=None)
    return save(data)


def approve(sid: str, by: str = "chủ studio (UI)") -> dict:
    data = load(sid)
    if data["state"] not in ("review", "approved"):
        raise ValueError(f"Series {sid} đang “{data['state']}” — chưa có kế hoạch để duyệt")
    qa = review(plan_of(data, data["episodes"]), data["settings"]["episodes"], mode_of(data), data.get("outline"))
    if not qa["passed"]:
        data["plan_issues"], data["plan_warnings"], data["plan_advice"] = qa["issues"], qa["warnings"], qa["advice"]
        save(data)
        raise ValueError("Kế hoạch chưa đạt: " + "; ".join(qa["issues"][:3]))
    data.update(state="approved", approved_by=by, plan_issues=[], plan_warnings=qa["warnings"], plan_advice=qa["advice"])
    return save(data)


# ---------------------------------------------------------------- the planning prompt
def outline_block(outline: str, is_story: bool) -> list[str]:
    """The person's own outline: the main source of the plan (above the skill's defaults), not a suggestion."""
    if is_story:
        rules = ["- Đây là NGUỒN CHÍNH của kế hoạch, ưu tiên hơn ý tưởng một dòng và các gợi ý của skill.",
                 "- Giữ ĐÚNG tên, vai, tính cách, mục tiêu của các nhân vật tác giả mô tả; ngoại hình: dịch sát sang tiếng Anh cho “look” "
                 "(không đổi tuổi, tóc, trang phục đã tả).",
                 "- Giữ thứ tự diễn biến, các twist và kết truyện tác giả viết. Tác giả đã chia “Tập 1, Tập 2…” thì giữ đúng cách chia đó.",
                 "- CHỈ tự nghĩ phần tác giả để trống (chi tiết cảnh, thoại, cliffhanger, nhân vật phụ cần thêm) — và phải hợp với phác thảo."]
    else:
        rules = ["- Đây là dàn ý / ghi chú của tác giả: bám theo các ý, thứ tự và cách chia tập trong đó; research cho đúng các ý đó.",
                 "- CHỈ tự thêm phần tác giả để trống."]
    return ["# PHÁC THẢO CỦA TÁC GIẢ — BÁM SÁT", *rules, "<<<PHÁC THẢO>>>", outline, "<<<HẾT PHÁC THẢO>>>"]


def prompt(sid: str, issues: list[str] | None = None, previous: str | None = None) -> str:
    data = load(sid)
    st = data["settings"]
    n = st["episodes"]
    is_story = story.is_story(data)
    skill_path = story.SKILL if is_story else SKILL
    skill = (PROJECT_ROOT / skill_path).read_text(encoding="utf-8")
    example = story.example(data["theme"]) if is_story else {"title": "Tên series", "hashtag": "#tenseries",
               "research": {"topic": data["theme"], "researched_at": dt.date.today().isoformat(),
                            "facts": [{"id": "f01", "claim_vi": "…", "source": {"citation": "Tổ chức (năm)", "url": "https://…"},
                                       "evidence": "review", "caveats": "…"}],
                            "avoid": [{"claim": "…", "reason": "…"}]},
               "episodes": [{"n": 1, "title": "…", "question": "…", "angle": "…", "fact_ids": ["f01", "f02", "f03"],
                             "recap": "", "open_loop": "câu hỏi dẫn sang tập 2"}]}
    parts = [
        f"Bạn lập KẾ HOẠCH SERIES {'TRUYỆN' if is_story else 'video'} Shorts/Reels/TikTok tiếng Việt. Không có người dùng trong phiên này — "
        "KHÔNG hỏi lại, tự quyết định hợp lý. Không có công cụ: không đọc / ghi file, không chạy lệnh, không lên web — chỉ trả lời bằng khối bên dưới.",
        f"# SERIES {sid}" + (" — TRUYỆN HƯ CẤU NHIỀU TẬP" if is_story else ""),
        f"- {'Ý tưởng truyện' if is_story else 'Chủ đề lớn'}: {data['theme']}",
        f"- Số tập: {n} · mỗi tập ~{st['duration_s']} giây · người xem: {st['audience']}",
        *( [f"- Nhân vật cố định xuất hiện trong video: {st['character']}"
            + (" (đóng vai nhân vật chính của truyện)" if is_story else "")] if st.get("character") else []),
        *( [f"- Góp ý của người dùng cho lần lập này: {data['feedback']}"] if data.get("feedback") else []),
        *(outline_block(data["outline"], is_story) if data.get("outline") else []),
        f"# SKILL ({skill_path})", skill,
        "# TRẢ LỜI ĐÚNG 1 KHỐI (JSON hợp lệ, không bọc ```):",
        "<<<FILE series_plan.json>>>", json.dumps(example, ensure_ascii=False), "<<<END>>>",
        story.plan_rules(n) if is_story else f"Viết đủ {n} tập trong “episodes” và ≥ {FACTS_GOOD * n} fact trong “research.facts” (id f01, f02, …).",
    ]
    if previous:
        parts += ["# BẢN TRƯỚC (sửa lại theo lỗi bên dưới, giữ phần đúng)", previous[:24000]]     # 10-episode story plan ≈ 10k
    if issues:
        parts += ["# LỖI CẦN SỬA (bản trước chưa đạt QA)", "\n".join(f"- {i}" for i in issues[:20])]
    return "\n".join(parts)


_BLOCK = re.compile(r"<<<FILE\s+([^\s>]+)\s*>>>[ \t]*\n(.*?)\n?[ \t]*<<<END>>>", re.S)


def parse(answer: str) -> tuple[dict | None, list[str]]:
    """The model's answer → (plan, problems). Takes the series_plan.json block, or a lone JSON object."""
    text = re.sub(r"<think>.*?</think>", "", answer or "", flags=re.S | re.I)
    blocks = {name.strip().split("/")[-1]: body for name, body in _BLOCK.findall(text)}
    body = blocks.get("series_plan.json")
    if body is None:
        body = text[text.find("{"): text.rfind("}") + 1] if "{" in text and "}" in text else ""
    body = re.sub(r"^\s*```[a-z]*\s*|\s*```\s*$", "", body.strip())
    if not body:
        return None, ["Thiếu khối <<<FILE series_plan.json>>> … <<<END>>>"]
    try:
        plan = json.loads(body)
    except json.JSONDecodeError as exc:
        return None, [f"series_plan.json không phải JSON hợp lệ: {exc}"]
    if not isinstance(plan, dict):
        return None, ["series_plan.json phải là 1 object {title, hashtag, research, episodes}"]
    return plan, []


# ---------------------------------------------------------------- settings of a new series (API / CLI)


def check_music(value: str | None) -> str | None:
    """settings.music: None = config music.default_source · "ai" · "library" · the name of one library track."""
    v = (value or "").strip()
    if not v:
        return None
    if v in ("ai", MUSIC_LIBRARY):
        return v
    from libs.contracts import music_library as music_suggest   # library_dir / AUDIO_EXT: read side (ADR-0018)
    f = music_suggest.library_dir() / v
    if "/" in v or "\\" in v or v.startswith(".") or f.suffix.lower() not in music_suggest.AUDIO_EXT or not f.is_file():
        raise ValueError(f"Không có bài {v!r} trong thư viện nhạc")
    return v


def music_label(settings: dict, default_source: str = "ai") -> str:
    """What the episodes will get, in words (series page): never empty — "theo config" says which config."""
    m = settings.get("music")
    if m == "ai":
        return "AI tạo (ACE-Step)"
    if m == MUSIC_LIBRARY:
        return "Thư viện — mỗi tập tự chọn bài và đoạn cắt"
    if m:
        return f"Thư viện: {m}"
    return "Theo config: " + ("thư viện (bài đứng đầu)" if default_source == "file" else "AI tạo (ACE-Step)")


def _fallbacks(value) -> list[str] | None:
    from services.creative import engine
    return engine.check_fallbacks(value) or None


def check_settings(s: dict) -> dict:
    out = {"episodes": int(s.get("episodes") or 5), "mode": s.get("mode") or "facts", "duration_s": int(s.get("duration_s") or 60),
           "audience": " ".join(str(s.get("audience") or "").split()) or "Gen Z Việt Nam 18–25",
           "character": s.get("character") or None, "voice": s.get("voice") or None, "music": s.get("music") or None,
           "channel": s.get("channel") or None,
           "engine": s.get("engine") or None, "model": s.get("model") or None, "claude_model": s.get("claude_model") or None,
           "fallback_models": _fallbacks(s.get("fallback_models")),
           "auto_approve": bool(s.get("auto_approve", True)), "review_plan": bool(s.get("review_plan", True)),
           "max_tokens": int(s["max_tokens"]) if s.get("max_tokens") else None,
           "auto_retry": int(s.get("auto_retry", 2) if s.get("auto_retry") is not None else 2),
           "on_fail": s.get("on_fail") or "pause"}
    if out["mode"] not in ("facts", story.MODE):
        raise ValueError("Loại series: facts (kiến thức có nguồn) | story (truyện nhiều tập)")
    if not 0 <= out["auto_retry"] <= 3:
        raise ValueError("Tự chạy lại tập lỗi: 0–3 lần")
    if out["on_fail"] not in ("pause", "skip"):
        raise ValueError("Khi vẫn lỗi: pause | skip")
    if out["max_tokens"] is not None and out["max_tokens"] < 1000:
        raise ValueError("Giới hạn token tối thiểu 1000 (trống = không giới hạn)")
    if not 3 <= out["episodes"] <= 10:
        raise ValueError("Số tập 3–10")
    if not 15 <= out["duration_s"] <= 180:
        raise ValueError("Độ dài mỗi tập 15–180 giây")
    return out


# ---------------------------------------------------------------- S2: an episode = a job (projects/<job>/series_episode.json)
# EPISODE_FILE, episode_of: libs/contracts/series.py (imported at the top)


def episode_research(data: dict, ep: dict) -> dict:
    """The job's research_brief.json: the episode's facts from the pool + 3 angles (a1 = the plan's angle).
    Story series: the story bible + this episode's beats, no facts (services/creative/story.py)."""
    if story.is_story(data):
        return story.episode_research(data, ep)
    p = pool(data["id"]) or {}
    facts = [f for f in p.get("facts", []) if f.get("id") in ep["fact_ids"]]
    ids = [f["id"] for f in facts]
    angles = [{"id": "a1", "title": ep["title"], "hook": ep["question"], "fact_ids": ids, "why": f"Góc của kế hoạch series: {ep['angle']}"},
              {"id": "a2", "title": f"{ep['title']} — kể bằng tình huống đời thường", "hook": ep["question"], "fact_ids": ids},
              {"id": "a3", "title": f"{ep['title']} — mẹo áp dụng ngay", "hook": ep["question"], "fact_ids": ids}]
    out = {"topic": ep["title"], "researched_at": p.get("researched_at") or dt.date.today().isoformat(), "facts": facts,
           "angles": angles, "avoid": p.get("avoid") or []}
    if p.get("gaps"):
        out["gaps"] = p["gaps"]
    validate("research_brief", out)
    return out


def _script(job: str | None) -> dict:
    f = data_dir() / job / "script.json" if job else None
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f and f.is_file() else {}
    except ValueError:
        return {}


def _open_loop_section(script: dict) -> dict | None:
    return next((x for x in script.get("sections", []) if x.get("kind") == "open_loop" or x.get("id") == "open_loop"), None)


def prev_info(data: dict, n: int) -> dict | None:
    """The episode before n as it was REALLY made (its job's script title + open loop), else the plan's words."""
    prev = next((e for e in data["episodes"] if e["n"] == n - 1), None)
    if not prev:
        return None
    sc = _script(prev.get("job"))
    loop = _open_loop_section(sc)
    return {"job": prev.get("job"), "title": sc.get("title") or prev["title"],
            "open_loop": (loop or {}).get("narration") or prev.get("open_loop") or ""}


def restore_episode_research(job: str) -> bool:
    """Research of a series episode comes from the series pool (S2), never from a new model run. When an earlier step
    changed and the job's Research was reset (invalidate.after_change), write it again from the pool. False = not an
    episode (or its series / episode is gone): a normal job researches again as usual."""
    from libs.platform.env import save_json
    info = episode_of(job)
    if not info:
        return False
    try:
        data = load(info["series"])
    except (FileNotFoundError, ValueError):
        return False
    ep = next((e for e in data.get("episodes", []) if e["n"] == info["n"] and e.get("job") in (None, job)), None)
    if not ep:
        return False
    ports.orchestrator().versions_save(job, "research", by=f"series {data['id']}", note="trước khi viết lại từ research chung của series")
    artifacts.store().write_json(job, "research_brief.json", episode_research(data, ep))
    ports.orchestrator().checkpoint_write(job, "research", "completed", artifacts={"research_brief": "research_brief.json"},
                     notes=f"từ research chung của series {data['id']} (tập {ep['n']}/{len(data['episodes'])}) — viết lại sau khi bước trước đổi")
    return True


def write_episode(job: str, data: dict, ep: dict) -> dict:
    nxt = next((e for e in data["episodes"] if e["n"] == ep["n"] + 1), None)
    keys = ("title", "question", "angle", "recap", "open_loop", *(("beats",) if story.is_story(data) else ()))
    info = {"series": data["id"], "n": ep["n"], "total": len(data["episodes"]), "title": data.get("title") or data["theme"],
            "mode": mode_of(data), "hashtag": data.get("hashtag"), "episode": {k: ep.get(k) for k in keys},
            "prev": prev_info(data, ep["n"]),
            "next": {"title": nxt["title"], "question": nxt["question"], **({"beats": nxt.get("beats") or []} if "beats" in keys else {})}
            if nxt else None}
    (data_dir() / job / EPISODE_FILE).write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return info


def first_style(info: dict) -> dict | None:
    """style_bible (look, palette) of the series' episode 1 — later episodes keep the same look."""
    if info["n"] == 1:
        return None
    try:
        data = load(info["series"])
    except (FileNotFoundError, ValueError):
        return None
    ep1 = next((e for e in data["episodes"] if e["n"] == 1), None)
    f = data_dir() / (ep1 or {}).get("job", "") / "scene_plan.json" if ep1 and ep1.get("job") else None
    try:
        sb = json.loads(f.read_text(encoding="utf-8")).get("style_bible") if f and f.is_file() else None
    except ValueError:
        return None
    return {k: sb[k] for k in ("look", "palette") if sb and sb.get(k)} or None


def prompt_block(job: str, stage: str) -> str:
    """# SERIES block for the creative prompts of an episode (local-ai and Claude). '' for a normal job / other steps."""
    info = episode_of(job)
    if not info or stage not in ("intake", "proposal", "script", "scene_plan", "package"):
        return ""
    k, n, ep = info["n"], info["total"], info["episode"]
    last = info["next"] is None
    is_story = info.get("mode") == story.MODE
    lines = [f"# SERIES — đây là PHẦN {k}/{n} của series “{info['title']}”"]
    if is_story:                                                # truyện: beats, nhân vật, cliffhanger (services/creative/story.py)
        lines += story.prompt_lines(job, info, stage)
    else:
        lines.append(f"- Tập này trả lời đúng 1 câu hỏi: “{ep['question']}” · góc: {ep['angle']}")
    if stage == "intake":
        goal = "Follow để xem trọn bộ series" if last else f"Comment và follow để xem phần {k + 1}"
        lines.append(f"- Giữ nguyên `topic` (“{ep['title']}”) và `goal` (“{goal}”) của brief — đã được series đặt.")
    if stage == "proposal":
        lines.append("- Góc `a1` trong research_brief.angles là góc của kế hoạch series: đưa a1 vào concept_options và ĐỀ XUẤT a1 "
                     "(selected_concept = \"a1\").")
    if stage == "script" and not is_story:
        if info["prev"]:
            lines.append(f"- Tập trước: “{info['prev']['title']}” — tập đó kết bằng: “{info['prev']['open_loop']}”.")
            lines.append(f"- Ngay SAU hook (không phải câu mở đầu, không nói “ở phần trước”): 1 câu ≤ 2 giây nhắc tập trước"
                         + (f", gợi ý: “{ep['recap']}”" if ep.get("recap") else "") + ".")
        if last:
            lines.append(f"- Đây là TẬP CUỐI: đoạn open_loop KHÔNG hứa phần sau — chốt series “{info['title']}” bằng 1 câu tổng kết, "
                         "đoạn cta kêu gọi follow / xem trọn bộ series.")
        else:
            lines.append(f"- Đoạn open_loop PHẢI hỏi đúng câu hỏi của tập sau: “{info['next']['question']}” (dùng lại từ khoá của câu đó).")
    if stage == "scene_plan":
        style = first_style(info)
        if style:
            lines.append("- Giữ đúng style của tập 1 trong style_bible: " + json.dumps(style, ensure_ascii=False))
    if stage == "package":
        lines.append(f"- Mục “## Tiêu đề” bắt đầu bằng “Phần {k}/{n}: ”.")
        if info.get("hashtag"):
            lines.append(f"- Mọi dòng “Hashtags:” (TikTok, Facebook Reels, Mô tả YouTube) có hashtag series {info['hashtag']} (tính trong 10 hashtag).")
        lines.append("- Mô tả YouTube có 1 dòng: “Phần trước / phần tiếp: (dán link khi đăng)”.")
    return "\n".join(lines)


def script_issues(job: str, script: dict | None = None) -> list[str]:
    """Episode script: the open loop asks the next episode's question; the last episode has none to promise."""
    info = episode_of(job)
    if not info:
        return []
    sc = script if script is not None else _script(job)
    loop = _open_loop_section(sc)
    if info["next"] is None:
        return []
    if not loop or not (loop.get("narration") or "").strip():
        return [f"Series: thiếu đoạn open_loop dẫn sang phần {info['n'] + 1}"]
    if info.get("mode") == story.MODE:                         # truyện: cliffhanger free in form (series.review warns)
        return []
    common = _words(loop["narration"]) & (_words(info["next"]["question"]) | _words(info["next"]["title"]))
    if len(common) < 2:
        return [f"Series: open loop “{loop['narration'][:90]}” phải hỏi câu hỏi của phần {info['n'] + 1}: “{info['next']['question']}”"]
    return []


def caption_issues(job: str, title_line: str, tagsets: dict[str, set[str]]) -> list[str]:
    info = episode_of(job)
    if not info:
        return []
    out = []
    want = f"phần {info['n']}/{info['total']}"
    if not (title_line or "").strip().lower().startswith(want):
        out.append(f"Series: “## Tiêu đề” phải bắt đầu bằng “Phần {info['n']}/{info['total']}: ”")
    tag = (info.get("hashtag") or "").lstrip("#")
    for key, tags in tagsets.items():
        if tag and tags and tag not in tags:
            out.append(f"Series: dòng Hashtags của {key} thiếu hashtag series #{tag}")
    return out


# ---------------------------------------------------------------- S4: made episodes edited later (bản nháp)
def link_warnings(sid: str) -> list[dict]:
    """A finished episode changed after its neighbour was made → [{job, text}]: its open loop no longer asks the next
    question, or the next episode's recap was written for the OLD version. Read live from the jobs' files."""
    data = load(sid)
    eps = {e["n"]: e for e in data["episodes"]}
    out = []
    for n, e in sorted(eps.items()):
        nxt = eps.get(n + 1)
        if not e.get("job") or not nxt or e.get("status") not in ("done", "created", "running"):
            continue
        sc = _script(e["job"])
        loop = (_open_loop_section(sc) or {}).get("narration") or ""
        if story.is_story(data):
            if sc and loop and not story.follows(loop, nxt):
                out.append({"job": e["job"], "text": f"Tập {n} (#{e['job']}): cliffhanger “{loop[:70]}” không còn dẫn vào tập {n + 1} "
                                                      f"(“{nxt['title'][:70]}”)"})
        elif sc and loop and len(_words(loop) & (_words(nxt["question"]) | _words(nxt["title"]))) < 2:
            out.append({"job": e["job"], "text": f"Tập {n} (#{e['job']}): open loop “{loop[:70]}” không còn hỏi câu hỏi tập {n + 1} "
                                                  f"(“{nxt['question'][:70]}”)"})
        info = episode_of(nxt["job"]) if nxt.get("job") else None
        prev = (info or {}).get("prev") or {}
        now_title = sc.get("title") or e["title"]
        if info and prev and (prev.get("title") != now_title or (prev.get("open_loop") or "") != loop):
            out.append({"job": nxt["job"], "text": f"Tập {n} (#{e['job']}) đã đổi sau khi tập {n + 1} (#{nxt['job']}) được làm — câu nhắc "
                                                   f"tập trước của tập {n + 1} có thể lệch (nhắc “{(prev.get('title') or '')[:50]}”, "
                                                   f"giờ là “{now_title[:50]}”)"})
    return out


UNCOUNTED_CALL_TOKENS = 8000      # a model call whose provider gave no token count, when no call of the series has one


def tokens_used(sid: str, job_usage: dict[str, dict | None]) -> int:
    """Planning + episodes (job_usage: {job: usage.summary(...)}, from services/bff/api.job_usage).

    Calls without a token count ("no_count": some local / API providers) are not free: each is counted as the average
    counted call of the series (UNCOUNTED_CALL_TOKENS if none has a count) — before they added 0, so a budget made of
    such calls never stopped the series."""
    from services.creative import usage
    sums = [usage.summary(f"{DIR}/{sid}") or {}, *(u or {} for u in job_usage.values())]
    tokens = sum(int(u.get("tokens") or 0) for u in sums)
    uncounted = sum(int(u.get("no_count") or 0) for u in sums)
    counted = sum(int(u.get("calls") or 0) for u in sums) - uncounted
    per_call = tokens / counted if counted > 0 else UNCOUNTED_CALL_TOKENS
    return int(tokens + uncounted * per_call)

