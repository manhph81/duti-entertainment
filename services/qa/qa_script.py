"""Automatic script rubric (skills/meta/reviewer.md) — 100 points, BLOCK/WARN issues.

  uv run python -m services.qa.qa_script <job>      # exit 0 = pass, 1 = fail

Writes projects/<job>/qa/script_review.json.
"""

from __future__ import annotations

import argparse
import re
import sys

import yaml

from services.qa.hookscore import STORY_TIPS as HOOK_STORY_TIPS, TIPS as HOOK_TIPS, WARN_BELOW as HOOK_WARN_BELOW, score as hook_score
from services.qa.hookscore import section_score as hook_section_score
from libs.platform import PROJECT_ROOT
from libs.platform.env import job_path, load_json, save_json
from services.qa.script_timing import brief_language, count_units, curiosity_gaps, is_dialogue

NUM = re.compile(r"\d+(?:[.,]\d+)?%?")
SPOKEN_NUM = re.compile(r"\b(mười|mươi|trăm|nghìn|ngàn|triệu|phẩy|phần trăm|hai lăm|bảy|tám|chín|sáu)\b", re.I)


STAT_KINDS = ("hook", "value")      # sections that state facts (curiosity/open_loop/cta use "số 5", "phần 2")
# words that say nothing on their own: an avoid-list match made only of these (+ the video's topic words) is not the claim
# (job 0023: avoid “Trẻ 3 tuổi có thể tự lập hoàn toàn…” blocked every script saying “Trẻ 3 tuổi có thể giải quyết…”)
AVOID_STOP = set("""bạn có không là của và thì mà này đó những một các được cho với khi để như sẽ đã đang rất nhiều hơn nhất
lại ra vào trong ngoài trên dưới sau trước nữa thế nào gì sao tại vì nên nhé nha ạ ơi cùng cũng chỉ vẫn hay hoặc thể bị
từ đến tới theo về còn đều mọi mỗi ai con bé mình ta chúng người""".split())
AVOID_MIN_DISTINCT = 2              # a 5-word match must share ≥ 2 words that carry the claim
STORY_QUESTIONS_WARN = 1            # story scenes (curiosity + value) asking the viewer: more than this → warning
STORY_QUESTIONS_BLOCK = 2           # … more than this → rewrite (S06: 6–7 of 9 sections were "Liệu … không?", no story)
COPY_RATIO = 0.8                    # hook words shared with the plan's question / recap → copied, not written
QUOTED = re.compile(r"[“\"][^”\"]*[”\"]")
SENTENCE_MAX = {"vi": 25, "en": 20}  # a sentence longer than this (syllables / English words) → warning
# ADR-0056: a long story (100–300 sentences) loses 3 points per long sentence counted against a 20-sentence video, not
# 3 per sentence (job 0061: 6 of 220 sentences long = all 10 points gone). Shorts / series / cartoons: as before.
SENTENCE_PER = 20
LONG_STORY_S = 180                  # ADR-0050: a single 📖 story longer than a Short is told in chapters
# letters only Vietnamese writes (breve, circumflex, horn, đ, hook above, dot below…): in an English script the model
# slipped into Vietnamese (ADR-0049 §5). à á è é ì í ò ó ù ú ý ã õ are left out: café, déjà vu are English.
VI_LETTERS = re.compile("[ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịĩọỏốồổỗộớờởỡợụủũứừửữựỳỵỷỹ]", re.I)


def vietnamese_words(text: str) -> list[str]:
    """Lower-case words with a Vietnamese-only letter (an English video must not have any). A capitalised word is a
    name the author gave a character ("Đức", "Hằng") and is kept as written; a Vietnamese sentence still has many
    lower-case words with such letters."""
    return [w for w in re.findall(r"[^\W\d_]+", text or "") if VI_LETTERS.search(w) and not w[:1].isupper()]


def asks_viewer(narration: str) -> bool:
    """The narrator asks a question (a character's line in quotes may ask: that is the story)."""
    t = QUOTED.sub(" ", narration or "").lower()
    return "?" in t or bool(re.search(r"(?<!\w)liệu(?!\w)", t))


def _copied(text: str, plan: str) -> bool:
    a, b = set(_words(text)), set(_words(plan))
    return bool(a and b) and len(a & b) >= COPY_RATIO * min(len(a), len(b))


def _num_core(token: str) -> str:
    """'0,05%' and '0.05' compare equal; '10%' matches a fact number '10%' or '10'."""
    return token.rstrip("%").replace(",", ".")


def _is_stat(token: str) -> bool:
    """Single-digit integers are mostly ordinals/counts ("thứ 3", "1 đêm") — not checked against facts."""
    return "%" in token or bool(re.search(r"[.,]", token)) or len(token) >= 2


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?:;])\s+", text.strip()) if s]


def _ngrams(words: list[str], n: int) -> set[tuple[str, ...]]:
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def _words(text: str) -> list[str]:
    return re.findall(r"[0-9A-Za-zÀ-ỹĐđ%,]+", text.lower())


def is_long_story(brief: dict) -> bool:
    """A single 📖 story over 180 s (ADR-0050; a series episode or a cartoon never is that long / that kind)."""
    from libs.contracts.series import MODE
    try:
        dur = float(brief.get("duration_s") or 0)
    except (TypeError, ValueError):
        return False
    return brief.get("mode") == MODE and brief.get("pipeline") != "animation" and dur > LONG_STORY_S


def pipeline_min_score() -> int:
    """defaults.qa_script_min_score of the pipeline manifest — the one threshold for CLI, runner and stage.sh."""
    manifest = yaml.safe_load((PROJECT_ROOT / "pipelines" / "shorts-viral.yaml").read_text(encoding="utf-8"))
    return int(manifest["defaults"]["qa_script_min_score"])


def review(script: dict, brief: dict, research: dict | None, min_score: int | None = None) -> dict:
    if min_score is None:
        min_score = pipeline_min_score()
    secs = script["sections"]
    issues: list[dict] = []
    score = 0

    def add(level: str, rule: str, msg: str) -> None:
        issues.append({"level": level, "rule": rule, "message": msg})

    # A cartoon (pipelines/animation.yaml, decision 2026-12-03): characters talk to each other, never to the viewer —
    # the Shorts scaffolding (hook → value → cta, a curiosity beat every 8 s, the hook scored for the viewer, 5 hooks)
    # does not apply. Its points (beats 15) are left out and the rest scaled back to 100. Shorts: unchanged.
    cartoon = is_dialogue(script, brief)
    lang = brief_language(brief)                         # "en": an English video (ADR-0049) — words, not syllables
    unit = "từ" if lang == "en" else "âm tiết"

    # 1. structure (10)
    kinds = [s["kind"] for s in secs]
    if cartoon:
        if kinds and kinds[-1] == "cta":
            score += 10
        else:
            add("WARN", "structure", "Câu cuối nên là câu kết của cảnh giữa các nhân vật (kind cta: câu đùa, lời hẹn nhau, phản ứng cuối)")
            score += 5
    elif kinds and kinds[0] == "hook" and kinds[-1] == "cta" and "value" in kinds:
        score += 10
    else:
        add("BLOCK" if "hook" not in kinds or "cta" not in kinds else "WARN", "structure",
            f"Cấu trúc {kinds} — cần mở bằng hook, có value, kết bằng cta")
        score += 0 if ("hook" not in kinds or "cta" not in kinds) else 5

    # 2. hook length (15) — a cartoon: its first line, a warning only
    hook = next((s for s in secs if s["kind"] == "hook"), None) or (secs[0] if cartoon and secs else None)
    if hook:
        d = hook["end_s"] - hook["start_s"]
        score += 15 if d <= 5 else (8 if d <= 6 else 0)
        if d > 5:
            add("WARN" if cartoon or d <= 6 else "BLOCK", "hook",
                f"{'Câu đầu' if cartoon else 'Hook'} dài {d:.1f}s (nên ≤ 5s)")

    # 3. curiosity beat gaps (15) — not for a cartoon (a dialogue keeps people by its back-and-forth)
    gaps = [] if cartoon else curiosity_gaps(secs)
    worst = max(gaps) if gaps else 0
    if not cartoon:
        score += 15 if worst <= 8 else (8 if worst <= 10 else 0)
    if worst > 8:
        add("BLOCK" if worst > 10 else "WARN", "beats", f"Khoảng cách curiosity beat lớn nhất {worst:.1f}s (nên ≤ 8s)")

    # 4. duration vs brief (15)
    target = brief.get("duration_s", 60)
    dev = abs(script["duration_s"] - target) / target
    score += 15 if dev <= 0.10 else (8 if dev <= 0.15 else 0)
    if dev > 0.10:
        add("BLOCK" if dev > 0.15 else "WARN", "duration",
            f"Thời lượng ước tính {script['duration_s']:.1f}s lệch {dev:.0%} so với {target}s")

    # 5. short sentences (10)
    most = SENTENCE_MAX[lang]
    sizes = [(s["id"], count_units(x, lang)) for s in secs for x in _sentences(s["narration"])]
    long = [(sid, n) for sid, n in sizes if n > most]
    if is_long_story(brief) and sizes:                    # ADR-0056: by share, as if the story had SENTENCE_PER sentences
        score += max(0, int(10 - 3 * len(long) * SENTENCE_PER / len(sizes) + 0.5))   # .5 up (round() goes to even)
    else:
        score += max(0, 10 - 3 * len(long))
    for sid, n in long:
        add("WARN", "sentence", f"{sid}: câu {n} {unit} (nên ≤ {most})")

    # 5b. English video: what the viewer hears / reads is English — Vietnamese words = the model mixed the languages
    if lang == "en":
        for s in secs:
            vi = vietnamese_words(f"{s['narration']} {s.get('subtitle_text') or ''} {s.get('on_screen_text') or ''}")
            if vi:
                add("BLOCK", "language", f"{s['id']}: video tiếng Anh nhưng có chữ tiếng Việt ({', '.join(dict.fromkeys(vi[:5]))}) — "
                    "viết lại bằng tiếng Anh tự nhiên (tên nhân vật giữ nguyên)")

    # 6. sources (15) — pipeline rule "mọi con số phải nằm trong research_brief"
    # Story-series episode (research_brief.story, services/creative/story.py): fiction — no facts to check, numbers belong to the story
    fiction = bool((research or {}).get("story"))
    # a cartoon story / lesson for children (ADR-0053 K4): no sourced facts either — "3 + 2 = 5" is not a statistic
    from libs.contracts import kids
    unsourced = fiction or kids.unsourced(brief)
    facts = (research or {}).get("facts", [])
    fact_ids = {f["id"] for f in facts}
    known = {_num_core(n) for f in facts for n in NUM.findall(f.get("claim_vi", "") + " " + " ".join(f.get("numbers", [])))}
    src_pts = 15
    if research is None:
        add("BLOCK", "sources", "Không có research_brief.json để đối chiếu nguồn")
        src_pts = 0
    elif fiction:
        srcs = [s["id"] for s in secs if s.get("sources")]
        if srcs:
            add("WARN", "sources", f"Truyện hư cấu không dẫn nguồn — bỏ `sources` ở {', '.join(srcs)}")
    elif not facts and any(s.get("sources") for s in secs):
        add("BLOCK", "sources", "research_brief không có fact nào, nhưng script có ghi sources")
        src_pts = 0
    for s in secs if not unsourced else []:
        shown = s.get("subtitle_text") or s["narration"]
        nums = NUM.findall(shown)
        srcs = s.get("sources", [])
        bad = [x for x in srcs if fact_ids and x not in fact_ids]
        if bad:
            add("BLOCK", "sources", f"{s['id']}: nguồn {bad} không có trong research_brief")
            src_pts = 0
        elif s["kind"] in STAT_KINDS and nums and not srcs:
            add("WARN", "sources", f"{s['id']}: có con số nhưng chưa ghi sources")
            src_pts = max(0, src_pts - 5)
        if research is None or s["kind"] not in STAT_KINDS:
            continue
        for n in dict.fromkeys(nums):                       # each number shown once per section
            if not _is_stat(n) or _num_core(n) in known:
                continue
            if "%" in n or re.search(r"[.,]", n):              # percentages / decimals are statistics → must be sourced
                add("BLOCK", "numbers", f"{s['id']}: con số {n} không có trong research_brief.facts")
                src_pts = 0
            else:                                           # plain integer ≥ 10: may be a count ("10 sự thật")
                add("WARN", "numbers", f"{s['id']}: con số {n} không có trong research_brief.facts — kiểm lại")
    score += src_pts

    # 7. avoid list (10)
    hit_avoid = False
    if research:
        text_words = _words(" ".join((s.get("subtitle_text") or "") + " " + s["narration"] for s in secs))
        grams = _ngrams(text_words, 5)
        # numbers that also appear in a sourced fact are legitimate (e.g. "90 phút" in f07)
        fact_nums = {n.lower() for f in research.get("facts", [])
                     for n in NUM.findall(f.get("claim_vi", "") + " " + " ".join(f.get("numbers", [])))}
        # + the angle the person chose (libs/contracts/proposal.py, job 0064): naming the video's subject is not copying a myth
        topic = set(_words(f"{brief.get('topic', '')} {research.get('topic', '')} {brief.get('angle', '')}"))

        def carries(gram: tuple[str, ...]) -> bool:      # the shared words say the claim, not only the topic
            return sum(1 for w in gram if w not in AVOID_STOP and w not in topic and not NUM.fullmatch(w)) >= AVOID_MIN_DISTINCT

        for a in research.get("avoid", []):
            cw = _words(a["claim"])
            nums = [n for n in NUM.findall(a["claim"]) if len(n) > 1 and n.lower() not in fact_nums]
            num_hit = [n for n in nums if n.lower() in text_words]
            hits = sorted(g for g in (_ngrams(cw, 5) & grams if len(cw) >= 5 else set()) if carries(g))
            if hits or num_hit:
                hit_avoid = True
                what = f"cụm “{' '.join(hits[0])}”" if hits else f"số {', '.join(num_hit)}"
                add("BLOCK", "avoid", f"Giống câu cần tránh: “{a['claim']}” ({a['reason']}) — kịch bản có {what}: bỏ / đổi ý đó")
    score += 0 if hit_avoid else 10

    # 8. subtitle_text with digits (10)
    sub_pts = 10
    for s in secs:
        if not s.get("subtitle_text"):
            add("WARN", "subtitle", f"{s['id']}: thiếu subtitle_text")
            sub_pts = max(0, sub_pts - 2)
        elif SPOKEN_NUM.search(s["narration"]) and not NUM.search(s["subtitle_text"]):
            add("WARN", "subtitle", f"{s['id']}: narration có số đọc bằng chữ nhưng subtitle_text chưa ghi chữ số")
            sub_pts = max(0, sub_pts - 2)
    score += sub_pts

    # 9. hook quality (warning only — a heuristic: services/qa/hookscore.py; real numbers: services/catalog/retention.py)
    hs = hook_section_score(hook, story=fiction) if hook and not cartoon else None   # shown words + spoken length (hookscore.section_score)
    if hs and hs["score"] < HOOK_WARN_BELOW:
        add("WARN", "hook_score", f"Hook chỉ {hs['score']}/100 (yếu nhất: {hs['weakest']} — {(HOOK_STORY_TIPS if fiction else HOOK_TIPS)[hs['weakest']]})"
            + (" — công thức chấm hook là của tiếng Việt: video tiếng Anh chỉ tham khảo" if lang == "en" else ""))
    opts = [o for o in script.get("hook_options", []) if o.get("text")]
    if cartoon:
        pass                                                     # a cartoon opens between characters: no hook for the viewer
    elif hook and len(opts) < 3 and not fiction:                # a story episode opens on a moment of its beats
        add("WARN", "hook_options", "Chỉ có 1 hook — viết 5 hook, chấm bằng `uv run python -m services.qa.hookscore`, "
                                     "giữ hook điểm cao nhất, ghi cả 5 vào hook_options")
    elif hs and opts and max(hook_score(o["text"], story=fiction)["score"] for o in opts) > hs["score"] + 10:
        best = max(opts, key=lambda o: hook_score(o["text"], story=fiction)["score"])
        add("WARN", "hook_options", f"hook_options có hook điểm cao hơn hẳn ({hook_score(best['text'], story=fiction)['score']}): “{best['text'][:80]}”")

    # 9b. story episode: tell it, don't ask it (warning / block — the writer is called again with these)
    if fiction and not cartoon:                                  # characters of a cartoon story ask each other things
        asking = [s["id"] for s in secs if s["kind"] in ("curiosity", "value") and asks_viewer(s["narration"])]
        if len(asking) > STORY_QUESTIONS_WARN:
            add("BLOCK" if len(asking) > STORY_QUESTIONS_BLOCK else "WARN", "story_questions",
                f"{len(asking)} đoạn hỏi người xem ({', '.join(asking)}) — kể việc xảy ra (hành động, thoại), đừng kết đoạn bằng "
                f"“Liệu … không?”; curiosity + value tối đa {STORY_QUESTIONS_WARN} câu hỏi")
        st = (research or {}).get("story") or {}
        plan = [(st.get("question") or "", "câu hỏi của kế hoạch"), (st.get("recap") or "", "câu recap")]
        plan += [(a.get("hook") or "", "câu hỏi của kế hoạch") for a in (research or {}).get("angles", [])
                 if (a.get("hook") or "").strip().endswith("?")]           # briefs made before story.question existed
        said = (hook or {}).get("narration") or ""
        what = next((label for text, label in plan if text.strip() and _copied(said, text)), None)
        if hook and what:
            add("WARN", "story_hook", f"Hook chép {what} (“{said[:80]}”) — mở bằng 1 khoảnh khắc của tập (beats)")

    # 9c. fiction (a story, a cartoon): suicide / self-harm only by implication (owner 2026-12-09) — platforms limit or
    # take down a video that names or shows it; the writer is called again with this
    if fiction or cartoon:
        from libs.common import sensitive
        for s in [{"id": "title", "narration": script.get("title") or ""}, *secs]:
            found = sensitive.hits(f"{s['narration']} {s.get('subtitle_text') or ''} {s.get('on_screen_text') or ''}")
            if found:
                add("BLOCK", "sensitive", f"{s['id']}: nói thẳng chuyện tự tử / tự hại ({', '.join(found[:3])}) — kể ẩn ý: "
                    "điều còn lại (căn phòng trống, lá thư, tin “đã ra đi”) và người ở lại; không nói từ đó, không tả cách làm")

    # 10. channel profile: words the channel never says (services/catalog/channel.py; warning — the writer fixes it)
    from libs.common.channel_rules import banned_hits     # profile rule: shared kernel (ADR-0018)
    from libs.contracts import channels as channel          # the profile: read side
    try:
        prof = channel.usable(channel.load(brief.get("channel") or channel.default_id()))
    except ValueError:
        prof = None
    for s in secs:
        hits = banned_hits(f"{s['narration']} {s.get('subtitle_text') or ''} {s.get('on_screen_text') or ''}", prof)
        if hits:
            add("WARN", "channel", f"{s['id']}: dùng từ kênh không bao giờ nói: {', '.join(hits)}")

    # 10b. repetition (owner 2026-12-06, job 0007): the same phrase / the same teaser in section after section (warning)
    if not cartoon:
        from libs.common import repetition as rep
        texts = [s["narration"] for s in secs]
        for phrase, c in rep.repeated_phrases(texts)[:3]:
            add("WARN", "repetition", f"“{phrase}” lặp ở {c}/{len(texts)} section — mỗi section nói ý mới, không nhắc lại chủ đề")
        teasers = rep.cliche_sections(texts)
        if teasers > rep.CLICHE_MAX:
            add("WARN", "repetition", f"{teasers} section dùng câu dẫn sáo ({', '.join(rep.TEASER_CLICHES[:4])}…) — "
                "curiosity beat là chi tiết mới / đảo chiều / câu hỏi cụ thể")

    # 11. animation dialogue (pipelines/animation.yaml): who says each line, with which face — real puppets only
    from services.qa.qa_animation import dialogue_issues, kind_issues
    issues += dialogue_issues(script, brief)
    issues += kind_issues(script, brief, research)           # story / lesson / values for children (ADR-0053 K4)

    if cartoon:
        score = round(score * 100 / 85)                         # the 15 points of curiosity beats are not counted
    blocks = [i for i in issues if i["level"] == "BLOCK"]
    return {"score": score, "min_score": min_score, "passed": score >= min_score and not blocks,
            "blocking": len(blocks), "issues": issues,
            "metrics": {"duration_s": script["duration_s"], "hook_s": round(hook["end_s"] - hook["start_s"], 2) if hook else None,
                        "max_beat_gap_s": None if cartoon else worst, "cartoon": cartoon,
                        "hook_score": hs["score"] if hs else None, "hook_formula": hs["formula_label"] if hs else None, "syllables": sum(count_units(s["narration"], lang) for s in secs),
                        **({"language": "en", "unit": "words"} if lang == "en" else {})}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("job_id")
    args = ap.parse_args(argv)
    job = job_path(args.job_id)
    research_file = job / "research_brief.json"
    min_score = pipeline_min_score()
    from libs.contracts.proposal import brief_for_qa
    r = review(load_json(job / "script.json"),
               brief_for_qa(load_json(job / "brief.json"), load_json(job / "proposal.json") if (job / "proposal.json").is_file() else None),
               load_json(research_file) if research_file.is_file() else None, min_score)
    save_json(job / "qa" / "script_review.json", r)
    m = r["metrics"]
    print(f"{'✅' if r['passed'] else '✘'} QA script {args.job_id}: {r['score']}/100 (cần ≥ {min_score}, 0 lỗi chặn) · "
          f"{m['duration_s']:.1f}s · hook {m['hook_s']}s ({m.get('hook_score')}/100) · beat tối đa {m['max_beat_gap_s']}s · {m['syllables']} {'từ' if m.get('unit') == 'words' else 'âm tiết'}")
    for i in r["issues"]:
        print(f"  {'⛔' if i['level'] == 'BLOCK' else '⚠'} [{i['rule']}] {i['message']}")
    return 0 if r["passed"] else 1


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("qa_script", main))
