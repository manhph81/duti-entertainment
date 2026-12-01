"""A long single story (ADR-0050): a 📖 story video longer than 180 s (up to 720) told in 3–6 chapters.

- research writes `research_brief.story.chapters` ({title, beats, question}); `research_issues` checks it and keeps
  `story.beats` = the chapters' beats in order.
- script: with a model the studio calls itself (local / Claude API) the script is written ONE CHAPTER AT A TIME
  (`prompt` per chapter, `parse` its answer, `answer` = the merged script.json in the usual `<<<FILE>>>` form, so the
  runner writes / fits / checks it like any script); Claude CLI and chat write it whole, guided by `prompt_lines`.
- `script_issues`: every section names its chapter, chapters in order, hook only in chapter 1, open_loop + cta last,
  each chapter but the last ends on its small question.
"""
from __future__ import annotations

import json
import re

from libs.platform import artifacts

SHORT_MAX_S = 180
SCRIPT_FILE = "script.json"


# ---------------------------------------------------------------- which job, how many chapters
def _brief(job: str) -> dict:
    try:
        return artifacts.store().read_json(job, "brief.json", default=None) or {}
    except ValueError:
        return {}


def duration_of(job: str) -> int:
    try:
        return int(_brief(job).get("duration_s") or 0)
    except (TypeError, ValueError):
        return 0


def is_long(job: str) -> bool:
    """A single 📖 story longer than a Short (series episodes and knowledge videos never are)."""
    from libs.contracts.series import is_single_story
    return is_single_story(job) and duration_of(job) > SHORT_MAX_S


def plan_size(duration_s: float) -> tuple[int, int, int]:
    """(chapters, fewest beats, most beats) for a long story of this length."""
    if duration_s <= 300:
        return 3, 9, 12
    if duration_s <= 480:
        return 4, 12, 16
    if duration_s <= 600:
        return 5, 15, 20
    return 6, 18, 24


def _research(job: str) -> dict:
    try:
        return artifacts.store().read_json(job, "research_brief.json", default=None) or {}
    except ValueError:
        return {}


def chapters_of(job: str) -> list[dict]:
    """The chapters research wrote — [] for a short / non-story job or before research."""
    if not is_long(job):
        return []
    ch = ((_research(job).get("story") or {}).get("chapters")) or []
    return [c for c in ch if isinstance(c, dict) and c.get("beats")]


def count(job: str) -> int:
    """How many chapters the script is written in (0 = one go, as before)."""
    return len(chapters_of(job))


def seconds(job: str) -> list[float]:
    """Each chapter's share of the video, by its number of beats."""
    ch = chapters_of(job)
    total = sum(len(c["beats"]) for c in ch) or 1
    dur = duration_of(job)
    return [round(dur * len(c["beats"]) / total, 1) for c in ch]


# ---------------------------------------------------------------- research
def research_issues(job: str) -> list[str]:
    """After research of a long story: what the model must redo ([] = fine). Fixes in place what needs no model:
    story.beats rebuilt from the chapters, the last chapter's question emptied."""
    if not is_long(job):
        return []
    rb = _research(job)
    s = rb.get("story") if isinstance(rb, dict) else None
    if not isinstance(s, dict):
        return []
    dur = duration_of(job)
    n, lo, hi = plan_size(dur)
    ch = [c for c in (s.get("chapters") or []) if isinstance(c, dict)]
    if not ch:
        return [f"Truyện dài {dur}s: research_brief.story.chapters bắt buộc — {n} chương, tổng {lo}–{hi} beat "
                "(mỗi chương: title, beats, question)."]
    out = []
    if not 3 <= len(ch) <= 6 or abs(len(ch) - n) > 1:
        out.append(f"Truyện dài {dur}s cần {n} chương (đang có {len(ch)}).")
    beats = [b for c in ch for b in (c.get("beats") or [])]
    if len(beats) < lo:
        out.append(f"Truyện dài {dur}s cần {lo}–{hi} beat qua các chương (đang có {len(beats)}) — kể thêm sự việc, không kéo dài câu.")
    missing = [str(i) for i, c in enumerate(ch[:-1], 1) if not str(c.get("question") or "").strip()]
    if missing:
        out.append(f"Chương {', '.join(missing)} thiếu question: câu hỏi nhỏ người xem mang sang chương sau (không lộ twist).")
    if not str(s.get("ending") or "").strip():
        out.append("Truyện dài: thiếu story.ending — chương cuối kể twist và kết.")
    changed = False
    if s.get("beats") != beats and beats:
        s["beats"], changed = beats, True
    if str(ch[-1].get("question") or ""):
        ch[-1]["question"], changed = "", True
    if changed:
        artifacts.store().write_json(job, "research_brief.json", rb, schema="research_brief")
    return out


# ---------------------------------------------------------------- prompt lines (every engine)
def prompt_lines(job: str, stage: str) -> list[str]:
    if not is_long(job):
        return []
    dur = duration_of(job)
    n, lo, hi = plan_size(dur)
    head = f"- TRUYỆN DÀI {dur}s (~{round(dur / 60)} phút, ADR-0050) — vẫn kể trọn và có kết, chia {n} chương."
    if stage == "research":
        return [head,
                f"- Ghi research_brief.story.chapters: đúng {n} chương, tổng {lo}–{hi} beat (bỏ qua giới hạn 4–7 beat của tiêu chí "
                "chấm — đó là cho video ngắn). Mỗi chương {\"title\", \"beats\": [...], \"question\"}: question = câu hỏi nhỏ "
                "người xem mang sang chương sau (không lộ twist), chương cuối question = \"\" và chứa twist + kết.",
                "- story.beats = mọi beat của các chương nối lại theo đúng thứ tự. Manh mối của twist cài ở chương 1 hoặc 2.",
                "- Mỗi chương có một bước leo thang mới (một phát hiện / đối đầu / lựa chọn), không chương nào chỉ là đi lại."]
    if stage == "proposal":
        return [head, "- Hook của 3 góc là khoảnh khắc mở đầu của chương 1."]
    if stage == "script":
        return [head,
                f"- Mỗi section ghi \"chapter\" (1…{n}) theo research_brief.story.chapters, kể lần lượt từng chương.",
                "- Chỉ chương 1 có section hook (+ hook_options); chỉ chương cuối có open_loop (1 câu dư âm) và cta.",
                "- Section cuối của mỗi chương (trừ chương cuối) đặt curiosity_beat=true và để lại câu hỏi nhỏ của chương "
                "đó (bằng một sự việc / câu thoại, không đọc nguyên câu hỏi).",
                "- Nếu prompt có mục “VIẾT CHƯƠNG”, chỉ viết đúng chương đó."]
    if stage == "scene_plan":
        from services.creative import story
        extra = getattr(story, "long_scene_lines", None)
        return [head, "- Đầu mỗi chương 1 cảnh text_card ngắn (2–3 s) ghi tên chương.", *(extra(job) if extra else [])]
    return []


# ---------------------------------------------------------------- script, one chapter at a time
_BUDGET_HEAD = "NGÂN SÁCH ÂM TIẾT"
_CURRENT_RE = re.compile(r"# BẢN HIỆN CÓ của script\.json[^\n]*\n\n[^\n]*(\n\n|$)")


def _done_lines(parts: list[dict], ch: list[dict]) -> list[str]:
    if not parts:
        return []
    out = ["Đã kể (KHÔNG kể lại, nối tiếp tự nhiên):"]
    for i, c in enumerate(ch[:len(parts)], 1):
        out.append(f"  - Chương {i} “{c.get('title', '')}”: " + "; ".join(c["beats"])
                   + (f" → câu hỏi để lại: {c['question']}" if c.get("question") else ""))
    tail = [s.get("narration", "") for s in (parts[-1].get("sections") or [])][-2:]
    if tail:
        out.append("Hai section cuối của chương trước (giọng kể / nhịp để nối tiếp): " + " / ".join(tail))
    return out


def prompt(job: str, spec: dict, i: int, parts: list[dict], feedback: str | None = None,
           issues: list[str] | None = None, engine: str = "local") -> str:
    """The script prompt for chapter i (0-based): the usual script prompt with the chapter's own syllable budget, the
    chapters already written as context, and only this chapter to write."""
    from services.creative import local_agent
    ch = chapters_of(job)
    n = len(ch)
    c = ch[i]
    secs = seconds(job)[i]
    brief = _brief(job)
    base = local_agent.build_prompt(job, spec, feedback, issues, engine=engine)
    base = _CURRENT_RE.sub("", base)                    # the whole old script would only be copied — each chapter is new
    whole = local_agent.script_budget(brief, story=True)
    mine = local_agent.script_budget({**brief, "duration_s": secs}, story=True)
    base = base.replace(whole, mine) if whole in base else f"{base}\n\n{mine}"
    if i == 0:
        kinds = ("Chương 1: section đầu là hook (đọc ≤ 3 s, khoảnh khắc mở vẽ được) + hook_options 5 câu; các section sau "
                 "kind curiosity / value. KHÔNG open_loop, KHÔNG cta.")
    elif i == n - 1:
        kinds = ("Chương cuối: kind curiosity / value, rồi đúng 1 section open_loop (1 câu dư âm sau kết truyện) và 1 section "
                 "cta. KHÔNG hook, KHÔNG hook_options.")
    else:
        kinds = "Chương giữa: chỉ kind curiosity / value. KHÔNG hook, KHÔNG hook_options, KHÔNG open_loop, KHÔNG cta."
    block = [f"# VIẾT CHƯƠNG {i + 1}/{n} — CHỈ CHƯƠNG NÀY (truyện dài {duration_of(job)}s, studio ghép các chương)",
             f"Chương {i + 1}: “{c.get('title', '')}” · dài ~{secs:g}s (ngân sách âm tiết ở trên là của RIÊNG chương này).",
             "Beat phải kể, theo thứ tự: " + "; ".join(c["beats"]),
             (f"Kết chương bằng câu hỏi nhỏ: {c['question']} — section cuối curiosity_beat=true, gợi bằng sự việc / câu thoại."
              if i < n - 1 else f"Kết truyện: {(_research(job).get('story') or {}).get('ending', '')}"),
             kinds,
             f"Mọi section ghi \"chapter\": {i + 1}; id dạng \"c{i + 1}-01\", \"c{i + 1}-02\"…",
             "script.json của câu trả lời CHỈ chứa section của chương này (title, duration_s = độ dài chương, sections).",
             *_done_lines(parts, ch)]
    return f"{base}\n\n" + "\n".join(block)


def parse(job: str, spec: dict, text: str) -> tuple[dict | None, list[str]]:
    """One chapter's answer → (its script part, problems)."""
    from services.creative import local_agent
    parsed, problems = local_agent.extract_outputs(job, spec, text)
    part = parsed.get(SCRIPT_FILE)
    if not isinstance(part, dict) or not isinstance(part.get("sections"), list) or not part["sections"]:
        return None, problems or ["script.json của chương không có section nào"]
    return part, problems


def merge(job: str, parts: list[dict]) -> dict:
    """The chapters' parts → one script.json (ids unique, `chapter` set, hook_options from chapter 1)."""
    first = parts[0]
    out: dict = {"title": first.get("title") or (_research(job).get("story") or {}).get("series") or "",
                 "duration_s": float(duration_of(job))}
    for k in ("voice_direction", "hook_options"):
        if first.get(k):
            out[k] = first[k]
    sections, seen = [], set()
    for i, part in enumerate(parts, 1):
        for j, s in enumerate(part.get("sections") or [], 1):
            s = dict(s)
            s["chapter"] = i
            sid = str(s.get("id") or f"{j:02d}")
            if not sid.startswith(f"c{i}-"):
                sid = f"c{i}-{sid}"
            while sid in seen:
                sid += "b"
            seen.add(sid)
            s["id"] = re.sub(r"[^a-z0-9_-]", "-", sid.lower())
            s.setdefault("start_s", 0)
            s.setdefault("end_s", 1)
            sections.append(s)
    out["sections"] = sections
    return out


def answer(job: str, parts: list[dict]) -> str:
    """The merged script in the answer format the runner already writes (`<<<FILE …>>>` blocks)."""
    ch = chapters_of(job)
    summary = (f"Truyện dài {duration_of(job)}s, {len(parts)} chương: "
               + " · ".join(f"{i}. {c.get('title', '')}" for i, c in enumerate(ch[:len(parts)], 1)))[:700]
    return (f"<<<FILE {SCRIPT_FILE}>>>\n{json.dumps(merge(job, parts), ensure_ascii=False)}\n<<<END>>>\n"
            f"<<<FILE line/script.txt>>>\n{summary}\n<<<END>>>")


# ---------------------------------------------------------------- script check
def script_issues(job: str, script: dict | None = None) -> list[str]:
    if not is_long(job):
        return []
    n = len(chapters_of(job))
    if not n:
        return []
    if script is None:
        try:
            script = artifacts.store().read_json(job, SCRIPT_FILE, default=None) or {}
        except ValueError:
            return []
    secs = script.get("sections") or []
    out = []
    marks = [s.get("chapter") for s in secs]
    if any(not isinstance(m, int) for m in marks):
        out.append("Truyện dài: mọi section phải ghi \"chapter\".")
        return out
    if sorted(set(marks)) != list(range(1, n + 1)) or marks != sorted(marks):
        out.append(f"Truyện dài: section phải kể lần lượt đủ {n} chương (đang có chương {sorted(set(marks))}).")
    hooks = [s["id"] for s in secs if s.get("kind") == "hook"]
    if len(hooks) != 1 or (secs and secs[0].get("kind") != "hook"):
        out.append("Truyện dài: đúng 1 section hook, ở đầu chương 1.")
    if secs and secs[-1].get("kind") != "cta":
        out.append("Truyện dài: section cuối (chương cuối) phải là cta.")
    for k in range(1, n):
        last = [s for s in secs if s.get("chapter") == k][-1:]
        if last and not last[0].get("curiosity_beat"):
            out.append(f"Truyện dài: section cuối của chương {k} ({last[0]['id']}) phải curiosity_beat=true — câu hỏi nhỏ của chương.")
    return out
