"""Series truyện (docs/SERIES-PLAN.md S5): truyện hư cấu nhiều tập — story bible + diễn biến từng tập thay cho research chung.

  projects/_series/<id>/story_bible.json   schemas/story_bible.schema.json (nhân vật, bối cảnh, kết truyện)
  series.json episodes[].beats             diễn biến của tập, theo thứ tự (fact_ids = [])

An episode is still a normal job. What changes for a story episode:
  research_brief.json   `story` (bible + this episode's beats + earlier episodes), no facts — Research done by the studio
  script step           the `story:` variant of the stage in pipelines/shorts-viral.yaml (skill + rules), see stage_spec
  QA script             no fact / number checks (services/qa/qa_script.py: fiction has no sources)
  prompts               story lines in the SERIES block (prompt_lines, called by series.prompt_block)
  pictures              a character = a FACE kept in every picture (`look`: face + hair, no clothes) + clothes that fit
                        the scene (`outfit` = everyday default). face_of / outfit_of split an older `look` that has both;
                        enforce_faces + scene_image put the face verbatim in every prompt and give each character one
                        seed for the whole series (services/media/images.py). The SAME face across settings needs a LoRA
                        (services/media/character.py) — face text + seed only make it closer.

Pure module, no model calls. series.py calls in here when settings.mode == "story".
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import unicodedata

from libs.common import sensitive
from libs.platform.platform import data_dir
from libs.contracts.schemas import ArtifactInvalid, validate

# Read side (mode check, story bible) lives in libs (ADR-0018).
from libs.contracts.series import BIBLE, MODE, bible, episode_of, is_single_story, is_story, is_story_job  # noqa: E402,F401

SKILL = "skills/directors/series_story.md"
BEATS_MIN, BEATS_MAX = 3, 6
LOOK_WORDS_MIN = 8                       # English look of a character: enough words for the image model to keep the face

# parts of an English `look` that are NOT the face: clothes (change with the scene) and expressions (change with the moment).
# S06 (2026-11-25): "…, faded blue polo shirt, warm clumsy smile" copied into every picture → the street-food seller wore the
# same blue polo at a gala dinner, and smiled while panicking.
CLOTHES = re.compile(r"\b(wear(s|ing)?|dressed|outfit|shirt|t-shirt|tee|polo|blouse|dress|gown|skirt|suit|tuxedo|blazer|jacket|"
                     r"coat|hoodie|sweater|cardigan|vest|tie|jeans|pants|trousers|shorts|uniform|apron|robe|kimono|ao dai|"
                     r"scarf|hat|cap|shoes|sneakers|heels|boots|sandals|necklace|earrings|bracelet|watch)\b", re.I)
EXPRESSION = re.compile(r"\b(smile|smiling|grin|grinning|frown|frowning|expression|laugh(ing)?|smirk(ing)?)\b", re.I)


def _parts(look: str) -> list[str]:
    return [x.strip() for x in (look or "").split(",") if x.strip()]


def face_of(c: dict) -> str:
    """What never changes in a picture of the character: age, face, hair (its `look` without clothes / expression)."""
    keep = [x for x in _parts(c.get("look", "")) if not CLOTHES.search(x) and not EXPRESSION.search(x)]
    return ", ".join(keep) or c.get("look", "")


def outfit_of(c: dict) -> str:
    """Everyday clothes (used when the scene asks for nothing special): `outfit`, else the clothes of an older `look`."""
    return (c.get("outfit") or "").strip() or ", ".join(x for x in _parts(c.get("look", "")) if CLOTHES.search(x))



def write_bible(sid: str, b: dict) -> None:
    from services.creative import series
    (series.sdir(sid) / BIBLE).write_text(json.dumps(b, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- QA of a story plan
def bible_issues(b: dict | None) -> list[str]:
    if not isinstance(b, dict):
        return ["Thiếu “story” (bối cảnh truyện: logline, nhân vật, kết truyện)"]
    try:
        validate("story_bible", b)
    except ArtifactInvalid as exc:
        return [f"story: {ln.strip(' -')}"[:300] for ln in str(exc).splitlines()[1:]][:12]
    out = []
    for c in b["characters"]:
        if len(c["look"].split()) < LOOK_WORDS_MIN or re.search(r"[À-ỹĐđ]", c["look"]):
            out.append(f"story: nhân vật {c['name']}: “look” phải là mô tả ngoại hình TIẾNG ANH ≥ {LOOK_WORDS_MIN} từ "
                       "(tuổi, khuôn mặt, tóc — KHÔNG trang phục) — dùng nguyên văn trong mọi ảnh")
    names = [_fold(c["name"]) for c in b["characters"]]
    if len(set(names)) != len(names):
        out.append("story: hai nhân vật trùng tên")
    return out


def _fold(s: str) -> str:
    return unicodedata.normalize("NFC", (s or "").strip().lower())


def episode_issues(ep: dict, tag: str, b: dict | None) -> tuple[list[str], list[dict]]:
    """(issues, advice) of one episode of a story plan: its beats, and that someone of the story is in them.
    advice = warnings with a recommended fix (series.review: text → plan_warnings, all → plan_advice)."""
    issues, advice = [], []
    beats = [x for x in (ep.get("beats") or []) if isinstance(x, str) and x.strip()]
    if not BEATS_MIN <= len(beats) <= BEATS_MAX:
        issues.append(f"{tag}: cần {BEATS_MIN}–{BEATS_MAX} diễn biến (“beats”), đang có {len(beats)}")
    if ep.get("fact_ids"):
        issues.append(f"{tag}: truyện không có fact — để “fact_ids” trống")
    names = [c["name"] for c in (b or {}).get("characters", []) if isinstance(c, dict) and c.get("name")]
    text = _fold(" ".join(beats))
    if names and beats and not any(_fold(n) in text for n in names):
        who = ", ".join(names[:4])
        advice.append({
            "text": f"{tag}: diễn biến không có tên nhân vật nào của truyện ({who}) — khi viết kịch bản, model dễ kể lạc sang người khác.",
            "fix": f"Viết lại diễn biến {tag.lower()} cho rõ ai làm gì (dùng tên {who}), giữ nguyên ý và thứ tự.",
            "instruction": f"{tag}: viết lại “beats” — mỗi beat nói rõ nhân vật nào ({who}) làm gì; giữ nguyên ý, thứ tự và số beat."})
    found = sensitive.hits(" ".join([str(ep.get(k) or "") for k in ("title", "question", "open_loop", "recap")] + beats))
    if found:
        advice.append({
            "text": f"{tag}: kế hoạch nói thẳng chuyện tự tử / tự hại ({', '.join(found[:3])}) — TikTok / YouTube giới hạn hoặc gỡ video "
                    "nói / chiếu thẳng; kịch bản sẽ kể ẩn ý.",
            "fix": f"Viết lại tiêu đề / diễn biến / cliffhanger {tag.lower()} cho ẩn ý: giữ sự việc, kể bằng điều còn lại (căn phòng trống, "
                   "lá thư, tin “đã ra đi”) và người ở lại.",
            "instruction": f"{tag}: viết lại title, beats, open_loop, recap theo quy tắc: {sensitive.IMPLY_RULE} Giữ nguyên ý, thứ tự và số beat."})
    return issues, advice


# labels of an outline line that look like a name (every word capitalized) but are not one
_LABELS = {"logline", "tone", "genre", "setting", "ending", "outline", "note", "ghi chú", "thể loại", "giọng kể", "bối cảnh"}
_NAME_LINE = re.compile(r"^(?:tên\s*[:：]\s*)?([^\W\d_]+(?:\s+[^\W\d_]+){0,2})\s*(?:\(|[:：–—,]|\s-\s)", re.I)


_HONORIFIC = {"bà", "ông", "cô", "chú", "anh", "chị", "bác", "cậu", "mợ", "dì", "thím", "em", "lão", "cụ", "ngài"}


def _core(name: str) -> str:
    """“Bà Phạm” ~ “Phạm phu nhân”: compared without a leading honorific."""
    w = _fold(name).split()
    return " ".join(w[1:] if len(w) > 1 and w[0] in _HONORIFIC else w)


def outline_names(outline: str | None) -> list[str]:
    """Names of the characters the person described, as a list at line starts: “Tùng: …”, “- Vy (22 tuổi) – …”,
    “1. Bà Phạm: …”, “Tên: Khôi”. Every word capitalized (Vietnamese labels like “Bối cảnh:”, “Mở đầu:” are not)."""
    out: list[str] = []
    for ln in (outline or "").splitlines():
        s = re.sub(r"^\s*(?:[-•*+]|\d+[.)])\s*", "", ln)
        m = _NAME_LINE.match(s)
        if not m:
            continue
        name = " ".join(m.group(1).split())
        words = name.split()
        if not all(w[0].isupper() for w in words) or _fold(name) in _LABELS or _fold(words[0]) in ("tập", "phần", "kết"):
            continue
        if name not in out:
            out.append(name)
    return out


# a story pasted as prose, no “Tên: …” list (owner 2026-12-09): names are the capitalized words inside sentences —
# Vietnamese capitalizes nothing else there. Words that are capitalized but no one's name break a run of capitals.
_CAP_WORD = re.compile(r"[^\W\d_]+")
_NOT_NAME = {"tổng", "giám", "đốc", "chủ", "tịch", "phó", "trưởng", "giáo", "sư", "bác", "sĩ", "thạc", "tiến", "group", "corp",
             "company", "công", "ty", "tập", "đoàn", "phần", "chương", "kết", "tết", "facebook", "tiktok", "youtube", "zalo",
             "google", "ok", "tv"}
_PLACES = {"việt nam", "hà nội", "sài gòn", "đà nẵng", "đà lạt", "hải phòng", "cần thơ", "huế", "hồ chí minh", "thành phố",
           "nha trang", "vũng tàu", "hội an", "phú quốc", "hạ long", "sa pa"}   # “Nam”, “Hà” alone are first names
_SENTENCE = set('.!?…:;"“”([\n–—-')
CHARACTERS_MAX = 6                       # schemas/story_bible.schema.json characters.maxItems


def _runs(text: str) -> list[tuple[list[str], bool]]:
    """Runs of capitalized words joined by single spaces, and whether each run opens a sentence / a line / a quote."""
    out: list[tuple[list[str], bool]] = []
    cur: list[str] = []
    start, end = False, 0
    for m in _CAP_WORD.finditer(text):
        w = m.group(0)
        cap = w[0].isupper() and (len(w) == 1 or not w.isupper())       # NOT an ALL-CAPS title
        name = cap and _fold(w) not in _NOT_NAME
        if cur and (text[end:m.start()] != " " or not name):
            out.append((cur, start))
            cur = []
        if name:
            if not cur:
                before = text[:m.start()].rstrip(" \t")
                start = not before or before[-1] in _SENTENCE
            cur.append(w)
        end = m.end()
    if cur:
        out.append((cur, start))
    return out


def prose_names(outline: str | None) -> list[str]:
    """Names of a story told as prose, most mentioned first: 2–4 capitalized words seen ≥ 2 times (once inside a
    sentence at least — “Tim Lâm Duệ đập loạn” opens a sentence, its “Lâm Duệ” counts), one word ≥ 3 times (twice
    inside a sentence: “Anh”, “Cô” open sentences). A short form of a longer name (“Duệ” of “Lâm Duệ”, “Mộng Dao” of “Thẩm Mộng Dao”) is the same person."""
    total: dict[str, int] = {}
    inside: dict[str, int] = {}
    for words, start in _runs(outline or ""):
        while len(words) > 1 and _fold(words[0]) in _HONORIFIC:            # “Anh Duệ” → “Duệ”
            words = words[1:]
        forms = [(words, start)] + ([(words[1:], False)] if start and len(words) >= 3 else [])
        for ws, at_start in forms:
            if len(ws) > 4 or _fold(ws[0]) in _LABELS or _fold(" ".join(ws)) in _PLACES:
                continue
            key = " ".join(ws)
            total[key] = total.get(key, 0) + 1
            if not at_start:
                inside[key] = inside.get(key, 0) + 1
    names = [k for k, n in total.items()
             if (len(k.split()) > 1 and n >= 2 and inside.get(k)) or (len(k.split()) == 1 and n >= 3 and inside.get(k, 0) >= 2)]
    names.sort(key=lambda k: -total[k])                                     # stable: first seen first on a tie
    return [k for k in names if not any(o != k and _within(k, o) for o in names)]


def _within(short: str, long: str) -> bool:
    """“Duệ” / “Lâm Duệ” is a part of “Lâm Duệ” / “Thẩm Lâm Duệ” (whole words, in order)."""
    s, w = _fold(short).split(), _fold(long).split()
    return len(s) < len(w) and any(w[i:i + len(s)] == s for i in range(len(w) - len(s) + 1))


def story_names(outline: str | None) -> list[str]:
    """Every character name of an outline: the “Tên: …” lines first, then the names of its prose (not the same person
    twice: a short form of a listed name is that name)."""
    prose = prose_names(outline)
    # a paragraph opening “Còn An Nhiên, cô …” reads like a list line: once in the text around a prose name = not a name
    out = [n for n in outline_names(outline)
           if not ((outline or "").count(n) == 1 and any(_within(p, n) for p in prose))]
    for n in prose:
        if not any(_fold(n) == _fold(o) or _within(n, o) or _within(o, n) or _core(n) == _core(o) for o in out):
            out.append(n)
    return out


def cast_lines(outline: str | None) -> list[str]:
    """Lines of the outline block of a story (series plan, single story): the names the studio read, so a model that
    gets a story as prose keeps every character, by the right name, and does not mix them up."""
    names = story_names(outline)
    lines = ["- Phác thảo có thể là văn xuôi: đọc HẾT trước khi viết. Tự lập danh sách nhân vật (tên, vai, quan hệ với nhân vật "
             "chính — ghi vào “role”, vd “chồng cũ của …”) và các mốc thời gian, rồi chia cốt truyện theo đúng thứ tự đó.",
             "- Mỗi diễn biến nêu TÊN người làm (không mở bằng “anh ấy / cô ta / hắn”), không gán việc / câu thoại của người này "
             "cho người khác. Tên gọi tắt / biệt danh là CÙNG một người (vd “Duệ” = “Lâm Duệ”) — không tách thành 2 nhân vật. "
             "Người chỉ có vai (trợ lý, bác sĩ, hàng xóm…) giữ là vai đó, không đặt tên trùng nhân vật khác."]
    if names:
        lines.append(f"- Nhân vật có tên trong phác thảo (studio đọc được, nhắc nhiều nhất trước): {', '.join(names)}. "
                     f"“characters” có ĐỦ những người này, ĐÚNG tên như trên (tối đa {CHARACTERS_MAX} — thừa thì bỏ người ít "
                     "quan trọng nhất và nhắc họ bằng tên trong diễn biến).")
    return lines


def outline_advice(outline: str | None, b: dict | None) -> list[dict]:
    """A character the person named in the outline (listed, or in its prose) is not in the story bible (the model
    renamed / dropped them). The first CHARACTERS_MAX names only: the bible holds no more."""
    have = [_core(c.get("name") or "") for c in (b or {}).get("characters", []) if isinstance(c, dict)]
    out = []
    for name in story_names(outline)[:CHARACTERS_MAX]:
        f = _core(name)
        if any(f == h or (h and (h in f or f in h)) for h in have):
            continue
        out.append({"text": f"Phác thảo của bạn có nhân vật “{name}” nhưng bối cảnh truyện không có ai tên như vậy — model đã đổi tên hoặc bỏ nhân vật này.",
                    "fix": f"Thêm “{name}” vào bối cảnh truyện đúng như phác thảo (tên, vai, tính cách, ngoại hình) và dùng đúng tên đó trong diễn biến.",
                    "instruction": (f"story.characters phải có nhân vật “{name}” ĐÚNG như phác thảo của tác giả (tên, vai, tính cách; look = "
                                    "ngoại hình trong phác thảo, dịch sang tiếng Anh). Đã có nhân vật cùng vai nhưng khác tên → đổi lại thành "
                                    f"“{name}” ở story.characters và ở mọi beats / title / question / open_loop.")})
    return out


def link(loop: str, nxt: dict) -> set[str]:
    """Words the cliffhanger shares with the next episode's title, question and beats."""
    from services.creative import series
    target = (series._words(nxt.get("title") or "") | series._words(nxt.get("question") or "")
              | series._words(" ".join(nxt.get("beats") or [])))
    return series._words(loop or "") & target


def follows(loop: str, nxt: dict) -> bool:
    """The cliffhanger leads into the next episode: ≥ 2 words of its title, question or beats. It may be a reveal or a
    line left hanging — not necessarily a question repeating the next episode's keywords (that is the facts rule)."""
    return len(link(loop, nxt)) >= 2


def cliffhanger_advice(i: int, loop: str, nxt: dict) -> dict:
    """Tập i hứa một điều (cliffhanger) mà tập i+1 không nhắc tới. Recommended: keep the hook (it is what makes people
    open the next episode) and open episode i+1 with what happens right after it — not rewrite the hook into something
    flatter. A person / thing it brings in must exist in the story bible."""
    common = sorted(link(loop, nxt))
    beats = [x for x in (nxt.get("beats") or []) if str(x).strip()]
    first = f" rồi mới tới “{beats[0][:70].rstrip('.!?… ')}”" if beats else ""
    full = len(beats) >= BEATS_MAX
    return {
        "text": (f"Tập {i} kết bằng “{loop[:100]}”, nhưng tập {i + 1} (“{(nxt.get('title') or '')[:60]}”) không có gì nối tiếp điều đó"
                 + (f" — chỉ trùng chữ “{', '.join(common)}”" if common else "")
                 + f". Người xem mở tập {i + 1} để biết chuyện gì xảy ra tiếp sẽ thấy hụt."),
        "fix": (f"Giữ nguyên cliffhanger tập {i}; thêm vào ĐẦU tập {i + 1} một diễn biến trả lời nó (chuyện gì xảy ra ngay sau đó){first}"
                + (" — gộp bớt 1 diễn biến để vẫn ≤ 6" if full else "")
                + ". Nếu cliffhanger đưa ra nhân vật mới, thêm người đó vào bối cảnh truyện."),
        "instruction": (f"Tập {i + 1}: thêm 1 beat ĐẦU TIÊN trả lời trực tiếp cliffhanger của tập {i} (“{loop}”) và nối sang các beat "
                        f"đang có (tối đa {BEATS_MAX} beats — gộp hoặc bỏ beat ít quan trọng nhất nếu cần). Không sửa cliffhanger tập {i}. "
                        "Nhân vật mới mà cliffhanger nhắc tới (nếu có) phải có trong story.characters (đủ name, role, look tiếng Anh, traits); "
                        f"nếu hợp lý, cho người đó xuất hiện tiếp trong diễn biến tập {i + 1}.")}


def clean_beats(beats) -> list[str]:
    return [" ".join(str(x).split())[:300] for x in (beats or []) if str(x).strip()][:8]


# ---------------------------------------------------------------- the planning prompt (series.prompt)
def example(theme: str) -> dict:
    return {"title": "Tên series", "hashtag": "#tenseries",
            "story": {"logline": "…", "genre": "…", "tone": "…", "setting": "…",
                      "characters": [{"name": "…", "role": "nhân vật chính",
                                      "look": "a 24-year-old Vietnamese man, round face, thick straight eyebrows, …(mặt + tóc, KHÔNG quần áo)",
                                      "outfit": "faded blue polo shirt, khaki shorts (trang phục thường ngày)", "traits": "…", "want": "…"},
                                     {"name": "…", "role": "…", "look": "…", "traits": "…"}],
                      "ending": "…", "rules": ["Truyện hư cấu, không nhắc người thật"]},
            "episodes": [{"n": 1, "title": "…", "question": "điều người xem muốn biết (tuỳ chọn, có thể để \"\")",
                          "angle": "cách kể + cảm xúc chủ đạo", "beats": ["…", "…", "…"], "fact_ids": [], "recap": "",
                          "open_loop": "cliffhanger dẫn vào tập 2: tiết lộ, tình huống treo hoặc câu thoại bỏ lửng"}]}


def plan_rules(n: int) -> str:
    return (f"Viết đủ {n} tập trong “episodes”, mỗi tập {BEATS_MIN}–{BEATS_MAX} “beats” và “fact_ids”: []. "
            "Đây là TRUYỆN HƯ CẤU: không research, không số liệu, không nguồn. “open_loop” không cần là câu hỏi. "
            + sensitive.IMPLY_RULE)


# ---------------------------------------------------------------- an episode job (series.episode_research / write_episode)
def episode_research(data: dict, ep: dict) -> dict:
    """research_brief.json of a story episode: no facts — the story bible, this episode's beats, earlier episodes.
    3 angles = 3 ways to tell the same beats (a1 = the plan's)."""
    b = bible(data["id"]) or {}
    eps = data["episodes"]
    last = ep["n"] == len(eps)
    chars = [{**{k: c[k] for k in ("name", "role", "traits", "want") if c.get(k)}, "look": face_of(c),
              **({"outfit": outfit_of(c)} if outfit_of(c) else {})} for c in b.get("characters", [])]
    story = {"series": data.get("title") or data["theme"], "logline": b.get("logline", data["theme"]),
             **{k: b[k] for k in ("genre", "tone", "setting") if b.get(k)},
             "characters": chars or [{"name": "Nhân vật chính", "role": "nhân vật chính", "look": "a young Vietnamese person"}],
             "beats": clean_beats(ep.get("beats")) or [ep.get("question") or ep["title"]],
             "previously": [f"Tập {e['n']} — {e['title']}: " + " ".join(clean_beats(e.get("beats")))[:400]
                            for e in eps if e["n"] < ep["n"]]}
    if last and b.get("ending"):
        story["ending"] = b["ending"]
    for k in ("question", "recap"):                                        # qa_script: the hook must not be one of these
        if (ep.get(k) or "").strip():
            story[k] = ep[k].strip()
    if b.get("rules"):
        story["rules"] = list(b["rules"])
    other = chars[1]["name"] if len(chars) > 1 else "nhân vật thứ hai"
    # The hook is a MOMENT of the episode, never its `question`: given a question as the hook, the model read it out
    # word for word ("Nam có bị lộ tẩy trước mặt cha của Vy?") and kept asking all video long (S06, 2026-11-25).
    hook, peak = story["beats"][0], story["beats"][-1]
    angles = [{"id": "a1", "title": ep["title"], "hook": hook, "fact_ids": [], "why": f"Cách kể của kế hoạch series: {ep['angle']}"},
              {"id": "a2", "title": f"{ep['title']} — kể qua mắt {other}", "hook": hook, "fact_ids": []},
              {"id": "a3", "title": f"{ep['title']} — mở bằng khoảnh khắc gay cấn nhất rồi kể lại", "hook": peak, "fact_ids": []}]
    out = {"topic": ep["title"], "researched_at": dt.date.today().isoformat(), "facts": [], "angles": angles, "avoid": [],
           "story": story}
    validate("research_brief", out)
    return out


def brief_patch(data: dict, brief: dict) -> dict:
    """The episode's brief: tone of the story, fiction constraints instead of 'every number has a source'."""
    b = bible(data["id"]) or {}
    brief["tone"] = (f"Kể chuyện {b.get('genre') or 'hư cấu'}: {b.get('tone') or 'cuốn, nhiều twist'}")[:200]
    brief["constraints"] = ["Truyện hư cấu, nhân vật không có thật — không trình bày như chuyện có thật hay kiến thức",
                            "Không số liệu, không nghiên cứu, không lời khuyên",
                            "Giữ đúng tên, tính cách nhân vật và diễn biến của kế hoạch series"]
    return brief


# ---------------------------------------------------------------- the SERIES block of the creative prompts (series.prompt_block)
def prompt_lines(job: str, info: dict, stage: str) -> list[str]:
    ep = info["episode"]
    last = info["next"] is None
    want = (f"Điều người xem muốn biết ở tập này: “{ep['question']}” (để định hướng — KHÔNG đọc nguyên văn, KHÔNG hỏi lại "
            f"trong video: người xem thấy câu trả lời qua diễn biến)" if (ep.get("question") or "").strip()
            else "Điều người xem muốn biết: tự rút ra từ diễn biến của tập")
    lines = [f"- Đây là TRUYỆN HƯ CẤU dài tập (không phải video kiến thức): kể chuyện, có nhân vật, xung đột, twist. "
             f"{want} · cách kể: {ep['angle']}"]
    if stage == "intake":
        lines.append("- Giữ nguyên `tone` và `constraints` của brief (truyện hư cấu, không số liệu) — đã được series đặt.")
    if stage == "proposal":
        lines.append("- 3 concept_options là 3 CÁCH KỂ cùng diễn biến (research_brief.story.beats), fact_ids = []. "
                     "Không có fact nào: đừng nhắc nghiên cứu / số liệu.")
    if stage == "script":
        lines.append("- Kể ĐÚNG research_brief.story.beats theo thứ tự (diễn biến của tập), đúng tên + tính cách trong "
                     "research_brief.story.characters. Các tập trước: research_brief.story.previously (không kể lại dài).")
        lines.append("- Không “Sự thật thứ…”, không số liệu / nghiên cứu, `sources` để trống. Thoại nhân vật ngắn, đặt trong ngoặc kép.")
        lines.append("- Mỗi câu thoại ghi rõ AI nói (“Vy thì thầm: …”); “anh / cô / hắn” chỉ khi ngay trước đó đã nêu tên người đó. "
                     "Không đổi người làm / người nói so với beats.")
        lines.append(f"- {sensitive.IMPLY_RULE}")
        lines.append("- KỂ, ĐỪNG HỎI: mỗi section value kể 1 việc xảy ra (ai làm gì, ai nói gì, kết quả ra sao). Không kết section bằng "
                     "câu hỏi tu từ (“Liệu … không?”); cả curiosity + value tối đa 1 câu hỏi. hook mở bằng 1 khoảnh khắc của tập, "
                     "không phải câu hỏi chép từ kế hoạch.")
        if info.get("prev"):
            lines.append(f"- Tập trước kết bằng cliffhanger: “{info['prev']['open_loop']}” — ngay SAU hook, 1 câu ≤ 2 giây nối vào đó"
                         + (f" (gợi ý: “{ep['recap']}”)" if ep.get("recap") else "") + ", không nói “ở phần trước”, không dùng câu này làm hook.")
        if last:
            lines.append("- TẬP CUỐI: kể tới kết truyện (research_brief.story.ending) — open_loop là 1 câu dư âm, KHÔNG hứa phần sau; "
                         "cta kêu gọi follow / xem trọn bộ.")
        else:
            nxt = info["next"]
            into = "; ".join(x for x in [f"tiêu đề “{nxt['title']}”", (f"điều người xem muốn biết “{nxt['question']}”" if nxt.get("question") else "")] if x)
            planned = (ep.get("open_loop") or "").strip()
            lines.append("- open_loop là CLIFFHANGER dẫn vào tập sau (" + into + "): "
                         + (f"kể đúng cliffhanger của kế hoạch: “{planned}” — " if planned else "")
                         + "dừng ngay trước lúc mọi chuyện ngã ngũ — một tiết lộ, một tình huống treo hoặc một câu thoại bỏ lửng, "
                         "KHÔNG bắt buộc là câu hỏi. Không lộ kết truyện, không nói “đón xem phần sau”.")
            if nxt.get("beats"):
                lines.append(f"- KHÔNG kể diễn biến của tập sau (vd “{nxt['beats'][0]}”): tập sau kể việc đó — kể trước thì tập sau "
                             "phải kể lại, còn tập này bỏ sót beats của chính nó.")
    if stage == "scene_plan":
        lines.append(sensitive.IMAGE_RULE)
        try:
            rb = json.loads((data_dir() / job / "research_brief.json").read_text(encoding="utf-8"))
            chars = (rb.get("story") or {}).get("characters") or []
        except (OSError, ValueError):
            chars = []
        if chars:
            lines.append("- style_bible.characters = các nhân vật của truyện, `description` = MẶT + TÓC (không trang phục), chép NGUYÊN VĂN: "
                         + json.dumps([{"name": c["name"], "description": face_of(c)} for c in chars], ensure_ascii=False))
            lines.append("- Cảnh có nhân vật: prompt chứa “<Tên>, <description nguyên văn>, wearing <trang phục hợp cảnh>”. Mặt, tóc, tuổi "
                         "KHÔNG BAO GIỜ đổi. Trang phục chọn theo nơi chốn, dịp và diễn biến của cảnh (tiệc / ra mắt nhà giàu → vest, "
                         "đầm dạ hội; bán hàng → áo thun, tạp dề; trời mưa → áo mưa…); các cảnh cùng một buổi / một nơi giữ CÙNG "
                         "trang phục. Biểu cảm theo cảnh. Không có dịp gì đặc biệt thì mặc đồ thường ngày: "
                         + json.dumps({c["name"]: outfit_of(c) for c in chars if outfit_of(c)}, ensure_ascii=False))
            lines.append("- Ảnh minh hoạ cảnh truyện (hành động, biểu cảm, bối cảnh), không vẽ biểu đồ / con số. text_card chỉ cho "
                         "câu thoại then chốt.")
        fixed = job_fixed_character(job) if chars else None
        lead = lead_for(chars, fixed)
        if fixed and lead:                               # the lead of its gender, not simply the first (owner 2026-12-09)
            lines.append(f"- Nhân vật cố định của studio {fixed['name']} (khối nhân vật ở trên) đóng vai {lead['name']}: cảnh có "
                         f"{lead['name']} thì prompt BẮT ĐẦU bằng “{fixed['name']}, …” (mô tả nguyên văn của {fixed['name']}), "
                         f"KHÔNG dùng description của {lead['name']} ở trên. Các nhân vật khác giữ mặt của họ.")
    if stage == "package":
        lines.append("- Truyện hư cấu: caption kể như phim ngắn nhiều tập (nhân vật, tình huống, cliffhanger), không viết như "
                     "kiến thức / “nghiên cứu cho thấy”. Mô tả YouTube có câu “Truyện hư cấu, nhân vật không có thật.”")
        lines.append("- Caption không nói thẳng chuyện tự tử / tự hại (nền tảng giới hạn / gỡ video): viết ẩn ý hoặc bỏ.")
    return lines


def _cartoon_variant(job: str) -> str | None:
    from libs.contracts import kids
    from libs.platform import artifacts
    try:                                                # a series episode too: its brief.mode is the series' kind (K6)
        return kids.variant_of(artifacts.store().read_json(job, "brief.json", default=None))
    except (OSError, ValueError):
        return None


def stage_spec(job: str, spec: dict) -> dict:
    """The stage as a story job runs it: its `story:` variant in the pipeline manifest (skill, rules, review) over the
    normal one. Other jobs / stages without a variant: unchanged. The research variant (story_single.md: write the story)
    is only for a single story video — a series episode's research is written by the studio from the series plan."""
    kind = _cartoon_variant(job)
    if kind:                                            # a cartoon for children (ADR-0053 K4): story / lesson / values
        from libs.contracts import kids
        base = {k: v for k, v in spec.items() if k not in kids.VARIANTS}
        own = spec.get(kind)
        return {**base, **own} if isinstance(own, dict) else base
    variant = spec.get("story")
    if not isinstance(variant, dict) or not is_story_job(job):
        return spec
    if spec.get("name") == "research" and not is_single_story(job):
        return spec
    return {**{k: v for k, v in spec.items() if k != "story"}, **variant}


def single_prompt_lines(job: str, stage: str) -> list[str]:
    """# TRUYỆN NGẮN block of a single story video (brief.mode story, ADR-0043): like a story episode, but the whole story
    in one video — no earlier episodes, no cliffhanger, it ends on research_brief.story.ending. [] for any other job."""
    if stage not in ("intake", "research", "proposal", "script", "scene_plan", "package") or not is_single_story(job):
        return []
    lines = ["# TRUYỆN NGẮN — video lẻ, TRUYỆN HƯ CẤU (không phải video kiến thức): kể trọn 1 truyện ngắn trong video này, "
             "có nhân vật, xung đột, twist và kết."]
    if stage == "intake":
        lines.append("- Giữ nguyên `topic` (ý tưởng truyện người dùng nhập) và `mode` của brief. `tone`: giọng kể truyện; "
                     "`constraints`: truyện hư cấu, nhân vật không có thật, không số liệu / nghiên cứu / lời khuyên.")
    if stage == "research":
        lines.append("- KHÔNG tìm nguồn, KHÔNG fact: viết bối cảnh truyện vào research_brief.story theo skill (nhân vật, beats, ending).")
        lines += fixed_plan_lines(job_fixed_character(job))
        lines.append(f"- {sensitive.IMPLY_RULE}")
    if stage in ("proposal", "script", "scene_plan"):
        lines += [x for x in prompt_lines(job, {"episode": {"angle": "theo góc đã chọn", "question": ""}, "next": None, "prev": None}, stage)
                  if not x.startswith("- Đây là TRUYỆN HƯ CẤU dài tập")]
    if stage == "script":
        lines = [x.replace("- TẬP CUỐI: kể tới kết truyện", "- Video lẻ: kể tới kết truyện")
                  .replace("cta kêu gọi follow / xem trọn bộ.", "cta kêu gọi follow kênh để xem truyện khác.")
                  .replace(" Các tập trước: research_brief.story.previously (không kể lại dài).", "") for x in lines]
        lines.append("- KHÔNG cliffhanger, KHÔNG “phần sau / tập sau”: open_loop là 1 câu dư âm sau kết truyện.")
    if stage == "package":
        lines.append("- Truyện hư cấu: caption kể như phim ngắn (nhân vật, tình huống, twist), không viết như kiến thức / "
                     "“nghiên cứu cho thấy”. Mô tả YouTube có câu “Truyện hư cấu, nhân vật không có thật.”")
        lines.append("- Caption không nói thẳng chuyện tự tử / tự hại (nền tảng giới hạn / gỡ video): viết ẩn ý hoặc bỏ.")
    from services.creative import chapters                     # a long story (> 180 s, ADR-0050): its chapters
    return lines + chapters.prompt_lines(job, stage)


# ---------------------------------------------------------------- long single story (ADR-0050 §6): a cap on AI pictures
LONG_IMAGE_EVERY_S = 18                  # one new AI picture per ~18 s of video …
LONG_IMAGE_MAX = 40                      # … and never more than 40 (≈ 3.5–4.5 h of GPU at 5–7 min per picture)
SHORT_MAX_S = 180                        # longer than this = a long story


def long_image_cap(duration_s: float) -> int:
    """Most new AI pictures a long story of `duration_s` seconds may use: min(40, ceil(duration_s / 18))."""
    return min(LONG_IMAGE_MAX, max(1, -(-int(round(float(duration_s))) // LONG_IMAGE_EVERY_S)))


def brief_duration(job: str) -> float:
    from libs.platform import artifacts
    try:
        brief = artifacts.store().read_json(job, "brief.json", default=None) or {}
        return float(brief.get("duration_s") or 0)
    except (TypeError, ValueError):
        return 0.0


def is_long_story(job: str) -> bool:
    """A single story video (brief.mode story, not a series episode) longer than 180 s (ADR-0050)."""
    return is_single_story(job) and brief_duration(job) > SHORT_MAX_S


def long_scene_lines(job: str) -> list[str]:
    """scene_plan prompt lines of a long single story: few new AI pictures, each kept 15–20 s over 2–3 scenes
    (same_image_as + another motion). The chapter-title text card line is in chapters.prompt_lines. [] for other jobs."""
    if not is_long_story(job):
        return []
    cap = long_image_cap(brief_duration(job))
    return [f"- TRUYỆN DÀI: tối đa {cap} ảnh AI MỚI (cảnh ai_image không có same_image_as) cho cả video.",
            "- Mỗi ảnh AI giữ ~15–20 s qua 2–3 cảnh liên tiếp: cảnh sau là ai_image có "
            "\"same_image_as\": \"<id cảnh trước có ảnh riêng>\" (không cần prompt) và motion KHÁC cảnh trước "
            "(zoom_in → pan_left → zoom_out…).",
            "- same_image_as chỉ trỏ tới cảnh ai_image ĐỨNG TRƯỚC có ảnh riêng (không trỏ tới cảnh cũng đang dùng lại ảnh)."]


# ---------------------------------------------------------------- the studio's fixed character plays a lead (owner 2026-12-09)
# A story with a fixed character (library/characters/<id>): that face is the lead of ITS gender — An (a woman) plays
# the heroine An Nhiên, Mạnh (a man) the hero Lâm Duệ — never simply the first character of the story.
_WOMAN = re.compile(r"\b(woman|girl|female|lady)\b|\bnữ\b|cô gái|thiếu nữ", re.I)
_MAN = re.compile(r"\b(man|boy|male|guy)\b|\bnam\b|chàng trai|đàn ông", re.I)


def gender_of(c: dict | None) -> str:
    """"nữ" | "nam" | "": character.json `gender` first (as services/media/character.noun), else its words — an English
    look / identity / description, or a Vietnamese role (“nữ chính”)."""
    c = c or {}
    g = _fold(str(c.get("gender") or ""))
    if g in ("female", "woman", "nữ", "nu"):
        return "nữ"
    if g in ("male", "man", "nam"):
        return "nam"
    for text in (c.get("identity"), c.get("look"), c.get("description"), c.get("role")):
        t = str(text or "")
        w, m = _WOMAN.search(t), _MAN.search(t)
        if w or m:
            return "nữ" if w and (not m or w.start() < m.start()) else "nam"
    return ""


def fixed_character(ref: str | None) -> dict | None:
    """A fixed character of the library by its folder (series settings.character, `an-kinh-den`), or None."""
    if not ref or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", str(ref)):
        return None
    from libs.platform import PROJECT_ROOT
    try:
        return json.loads((PROJECT_ROOT / "library" / "characters" / ref / "character.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def job_fixed_character(job: str) -> dict | None:
    """The fixed character attached to a job (projects/<job>/character.json), or None."""
    try:
        return json.loads((data_dir() / job / "character.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def lead_for(chars: list[dict], ch: dict | None) -> dict | None:
    """The story character the fixed character plays: one with its name (“An” → “An Nhiên”) and gender, else the lead
    (role “chính”) of its gender, else the first of its gender, else the first character."""
    if not ch or not chars:
        return None
    g = gender_of(ch)
    same = [c for c in chars if not g or gender_of(c) in (g, "")] or chars
    name = _fold(ch.get("name") or "")
    named = [c for c in same if name and (_fold(c.get("name") or "") == name or _fold(c.get("name") or "").split()[:1] == [name])]
    lead = [c for c in same if "chính" in _fold(c.get("role") or "")]
    return (named or lead or same)[0]


def fixed_plan_lines(ch: dict | None) -> list[str]:
    """The lines of a story plan / a single story's research when a fixed character is chosen: it plays the lead of
    its gender, under the story's name, with its face as `look`."""
    if not ch or not ch.get("name"):
        return []
    g = gender_of(ch)
    lead = {"nữ": "NỮ CHÍNH", "nam": "NAM CHÍNH"}.get(g, "NHÂN VẬT CHÍNH")
    face = ch.get("identity") or ch.get("description") or ""
    return [f"- Nhân vật cố định của studio: {ch['name']}" + (f" ({g})" if g else "") + f" — đóng vai {lead} của truyện"
            + (f" (nhân vật chính là {'phụ nữ' if g == 'nữ' else 'đàn ông'}; không đóng vai người khác giới)" if g else "")
            + ". Giữ TÊN của truyện cho vai đó (không đổi thành “" + ch["name"] + "”), ghi người đó ĐẦU TIÊN trong “characters”, “role” có chữ “"
            + lead.lower() + "”" + (f"; “look” = đúng gương mặt của {ch['name']}: “{face[:400]}”" if face else "") + "."]


def cast_fixed(plan: dict, lead: dict, ch: dict) -> int:
    """scene_plan.json: the scenes of the lead show the fixed character — “An Nhiên, <her face>, wearing …” becomes
    “An, wearing …”, which services/media/character.enforce_plan fills with An's description (and her LoRA / ref)."""
    face, n = face_of(lead), 0
    for sc in plan.get("scenes", []):
        p = sc.get("prompt")
        if sc.get("visual_type") != "ai_image" or not p or not (_named(p, lead["name"]) or (face and face in p)):
            continue
        q = p.replace(face, "") if face else p
        q = re.sub(rf"(^|[\s(\"']){re.escape(lead['name'])}\s*,", lambda m: m.group(1) + ch["name"] + ",", q)
        if not re.search(rf"(^|[\s(\"']){re.escape(ch['name'])},", q):      # only the face was there
            q = f"{ch['name']}, {q.lstrip(' ,')}"
        q = re.sub(r",(\s*,)+", ",", q)
        sc["prompt"], n = q, n + (q != p)
    return n


# ---------------------------------------------------------------- pictures: the same face, clothes that fit the scene
def characters_of(job: str) -> list[dict]:
    """The story characters of an episode job (research_brief.story.characters); [] for any other job."""
    try:
        rb = json.loads((data_dir() / job / "research_brief.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [c for c in ((rb.get("story") or {}).get("characters") or []) if isinstance(c, dict) and c.get("name") and c.get("look")]


def _named(prompt: str, name: str) -> re.Match | None:
    return re.search(rf"(^|[\s(\"']){re.escape(name)}(?=,)", prompt)


def face_prompt(prompt: str, c: dict) -> str:
    """One scene prompt naming the character: its face verbatim (an older look with clothes in it → the face only),
    and its everyday clothes only when the prompt says nothing about clothes."""
    face, full, outfit = face_of(c), c.get("look", ""), outfit_of(c)
    p = prompt
    if full and full != face and full in p:                 # an older look (face + clothes + smile) → the face only
        p = p.replace(full, face)
    if face not in p:
        m = _named(p, c["name"])
        if not m:
            return prompt
        p = p[:m.end()] + ", " + face + p[m.end():]
    i = p.index(face) + len(face)
    if outfit and not CLOTHES.search(p[i:i + 60]):           # no clothes said right after the face → everyday clothes
        p = p[:i] + f", wearing {outfit}" + p[i:]
    return p


def enforce_faces(plan: dict, chars: list[dict]) -> int:
    """scene_plan.json of a story episode: style_bible.characters = faces, every prompt naming a character carries it."""
    if not chars:
        return 0
    sb = plan.setdefault("style_bible", {})
    names = {c["name"] for c in chars}
    sb["characters"] = [{"name": c["name"], "description": face_of(c)} for c in chars] + \
                       [x for x in sb.get("characters", []) if isinstance(x, dict) and x.get("name") not in names]
    n = 0
    for sc in plan.get("scenes", []):
        if sc.get("visual_type") != "ai_image" or not sc.get("prompt"):
            continue                                         # same_image_as reuse: no prompt, and none is added
        before = sc["prompt"]
        for c in chars:
            sc["prompt"] = face_prompt(sc["prompt"], c)
        n += sc["prompt"] != before
    return n


def character_seed(job: str, name: str) -> int:
    """One seed per character for the whole series (every episode draws that face from the same noise)."""
    from services.creative import series
    sid = (series.episode_of(job) or {}).get("series") or job
    return int(hashlib.sha256(f"{sid}:{_fold(name)}".encode()).hexdigest()[:8], 16)


def scene_image(job: str, prompt: str) -> tuple[str, int | None]:
    """(prompt, seed) for a picture of a story episode: faces enforced; the seed of the character named first."""
    chars = characters_of(job)
    for c in chars:
        prompt = face_prompt(prompt, c)
    at = {}
    for c in chars:
        m = _named(prompt, c["name"])
        pos = [x for x in ((m.start() if m else -1), prompt.find(face_of(c))) if x >= 0]
        if pos:
            at[c["name"]] = min(pos)
    return prompt, (character_seed(job, min(at, key=at.get)) if at else None)
