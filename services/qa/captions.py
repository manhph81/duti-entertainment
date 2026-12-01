"""captions.md (bước Caption / package): the model writes only the creative parts, the studio writes the facts and checks.

  parse(md)            → {section key: body} — headings "## TikTok" / "**TikTok**" / "### 5 CTA kéo comment"…
  finalize(job)        → rewrite captions.md: the model's creative sections + the studio's own sections (C1)
  review(job, md=None) → {passed, issues, warnings} — issues go back to the model, which writes again (C3)

Sections (order of the file):
  model   Tiêu đề · TikTok · Facebook Reels · YouTube Shorts · Mô tả YouTube · 5 CTA kéo comment
  studio  Thông số (render_report.json) · Checklist trước khi đăng (what AI made: voice / pictures / music / character,
          music licence, sources to check) · Nguồn nghiên cứu (script.sections[].sources → research_brief.json)
A model never has to copy numbers it cannot know (duration, LUFS), never leaves the skill's instructions in the file
("lấy từ assets/music/music.json…"), and every source line is exactly the research brief's.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from libs.platform import PROJECT_ROOT
from libs.platform.platform import data_dir

# The file format (sections, checklist items, parser) lives in libs since ADR-0018: publish reads it too.
from libs.contracts.captions import (AI_LABEL_ITEM, LABEL, MODEL_SECTIONS, PIN_ITEM, STUDIO_SECTIONS, _HEAD,  # noqa: F401
                                     _key, parse)

ORDER = ["title", "stats", "checklist", "tiktok", "reels", "shorts", "description", "cta", "sources"]
COUNTS = {"tiktok": 5, "reels": 5, "shorts": 5, "cta": 5}
HASHTAGS = 10
TITLE_MAX = 60                                  # YouTube Shorts title (with #Shorts)
GENERIC_TAGS = {"genz", "kienthuc", "shorts", "fyp", "foryou", "xuhuong", "viral", "reels", "tiktok", "learnontiktok",
                "edutok", "trending", "hoccungtiktok"}
_ITEM = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s+(?!\[)(.+)$")
_TAG = re.compile(r"#([^\s#.,;:!?()\[\]{}\"'“”]+)")
# a Vietnamese syllable written without diacritics: onset + vowels + coda ("thuc", "trang", "ngu", "khoe")
_SYL = re.compile(r"(?:ngh|ng|nh|ch|tr|th|ph|kh|gh|gi|qu|[bcdghklmnpqrstvx])?[aeiouy]+(?:ng|nh|ch|[cmnpt])?")


def _load(f: Path):
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
    except ValueError:
        return None


def _facts(job: str) -> tuple[list[dict], dict]:
    """(facts used by the script in order of first use, all facts by id) — fact = {id, claim_vi, citation, url}."""
    jdir = data_dir() / job
    rb = _load(jdir / "research_brief.json") or {}
    by = {}
    for f in rb.get("facts", []):
        src = f.get("source") if isinstance(f.get("source"), dict) else {}
        by[f.get("id")] = {"id": f.get("id"), "claim_vi": (f.get("claim_vi") or f.get("claim") or "").strip(),
                           "citation": src.get("citation") or f.get("citation") or "", "url": src.get("url") or f.get("url") or ""}
    used = []
    for sec in (_load(jdir / "script.json") or {}).get("sections", []):
        for fid in sec.get("sources") or []:
            if fid in by and by[fid] not in used:
                used.append(by[fid])
    return used, by


def stats_block(job: str) -> str:
    r = _load(data_dir() / job / "render_report.json")
    if not r:
        return "- Chưa render (thông số sẽ có sau bước Render)."
    lufs = r.get("integrated_lufs")
    return "\n".join([f"- Độ dài: {r.get('duration_s')}s · {r.get('width')}×{r.get('height')}"
                      + (f" · {lufs} LUFS" if lufs is not None else ""),
                      f"- QA render: {'đạt' if r.get('passed') else 'CHƯA ĐẠT — xem render_report.json'}"])


def ai_parts(job: str) -> tuple[list[str], dict]:
    """(what AI made, music info) for the AI label: voice, AI pictures, AI music, the AI-made character."""
    jdir = data_dir() / job
    parts = []
    t = _load(jdir / "assets" / "voice" / "timings.json") or {}
    if t.get("voices"):                                            # a cartoon: one voice per character (anim_job)
        names = {}
        for pid in t["voices"]:
            ch = _load(PROJECT_ROOT / "library" / "puppets" / pid / "puppet.json") or {}
            names[pid] = ch.get("name") or pid
        parts.append(f"giọng đọc ({t.get('provider') or 'TTS'} · "
                     + ", ".join(f"{names[p]}: {v}" for p, v in t["voices"].items()) + ")")
    elif t:
        parts.append(f"giọng đọc ({t.get('provider') or 'TTS'} · {t.get('voice') or '?'})")
    if (jdir / "animation.json").is_file():
        parts.append("hình hoạt hình 2D (nhân vật rối và phông do AI vẽ)")
    plan = _load(jdir / "scene_plan.json") or {}
    n_ai = sum(1 for s in plan.get("scenes", []) if s.get("visual_type") == "ai_image")
    if n_ai:
        parts.append(f"{n_ai} ảnh minh hoạ (Z-Image)")
    ch = _load(jdir / "character.json") or {}
    if ch.get("name"):
        parts.append(f"nhân vật {ch['name']} (người do AI tạo, không phải người thật)")
    meta = _load(jdir / "assets" / "music" / "music.json") or {}
    choice = _load(jdir / "assets" / "music" / "choice.json") or {}
    src = choice.get("source") or ("ai" if "ace" in str(meta.get("tool", "")).lower() else ("file" if meta else None))
    music = {"source": src, "tool": meta.get("tool"), "name": choice.get("name") or Path(str(choice.get("src") or "")).name or None}
    if src == "ai":
        parts.append(f"nhạc nền ({meta.get('tool') or 'AI'})")
    elif src == "file":
        from libs.contracts import music_licence             # read side (ADR-0018)
        lic = music_licence.get(jdir, music["name"])
        music["licence"] = lic
        if lic and lic["kind"] == "ai":
            parts.append(f"nhạc nền ({lic['tool']})")
    return parts, music


# AI_LABEL_ITEM, PIN_ITEM (checklist items done on / after the post): libs/contracts/captions.py, imported at the top


def checklist_block(job: str) -> str:
    parts, music = ai_parts(job)
    lines = [f"- [ ] {AI_LABEL_ITEM} trên TikTok, Facebook, YouTube. Do AI tạo: {', '.join(parts) or '(không có)'}."]
    if music["source"] == "ai":
        lines.append(f"- [ ] Nhạc nền: AI tạo bằng {music['tool'] or 'ACE-Step'} — không cần giấy phép, đã gồm trong nhãn AI.")
    elif music["source"] == "file" and music.get("licence"):
        from libs.contracts import music_licence             # read side (ADR-0018)
        lines.append(music_licence.line(music["licence"], music["name"]))
    elif music["source"] == "file":
        lines.append(f"- [ ] Nhạc nền: nhạc có sẵn “{music['name'] or '?'}” — điền tác giả: ______ · giấy phép: ______ "
                     "(chỉ đăng khi được phép dùng).")
    else:
        lines.append("- [ ] Nhạc nền: video không có nhạc nền.")
    used, _ = _facts(job)
    lines.append(f"- [ ] {PIN_ITEM} (mục cuối).")
    urls: dict[str, list[str]] = {}
    for f in used:
        if f["url"]:
            urls.setdefault(f["url"], []).append(f["id"])
    for url, ids in urls.items():
        if len(ids) > 1:
            lines.append(f"- [ ] Kiểm chứng nguồn: {', '.join(sorted(ids))} dùng chung một link ({url}) — mở link xem đủ cả "
                         f"{len(ids)} số liệu chưa, thiếu thì sửa research trước khi đăng.")
    lines.append("- [ ] Không có lời khuyên y tế / tài chính cá nhân trong caption và comment ghim.")
    return "\n".join(lines)


def sources_block(job: str) -> str:
    used, _ = _facts(job)
    if not used and (_load(data_dir() / job / "research_brief.json") or {}).get("story"):      # story series (services/creative/story.py)
        return "- Truyện hư cấu — không dẫn số liệu / nghiên cứu."
    if not used:
        return "- (Kịch bản không dẫn số liệu nào từ research.)"
    return "\n".join(f"- {f['claim_vi']} — {f['citation'] or 'nguồn'}: {f['url'] or '(chưa có link)'}" for f in used)


def render(job: str, model_parts: dict[str, str]) -> str:
    own = {"stats": stats_block(job), "checklist": checklist_block(job), "sources": sources_block(job)}
    blocks = []
    for key in ORDER:
        body = own[key] if key in own else (model_parts.get(key) or "").strip()
        if body:
            blocks.append(f"## {LABEL[key]}\n{body}")
    return "\n\n".join(blocks) + "\n"


def finalize(job: str) -> str | None:
    """Rewrite projects/<job>/captions.md = the model's creative sections + the studio's facts. None: no captions.md."""
    f = data_dir() / job / "captions.md"
    if not f.is_file():
        return None
    md = render(job, parse(f.read_text(encoding="utf-8")))
    f.write_text(md, encoding="utf-8")
    return md


# ---------------------------------------------------------------- QA (C3)
def _ascii(s: str) -> str:
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def _readable(tag: str) -> bool:
    """#thuctrang = thuc·trang: the hashtag splits into Vietnamese syllables (no diacritics), or is a known generic tag."""
    t = tag.lower()
    if t in GENERIC_TAGS:
        return True
    words = re.findall(r"[a-z]+", t)                 # numbers are fine: #giaimatuoilen3 = giải mã tuổi lên 3 (job 0011)
    if not words:
        return False
    for w in words:
        i = 0
        while i < len(w):
            m = _SYL.match(w, i)
            if not m or m.end() == i:
                return False
            i = m.end()
    return True


def _edit1(a: str, b: str) -> bool:
    """a and b differ by exactly one letter (changed, added or removed): #tructrang / thuctrang, #trinhoc / trinho."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i + (len(a) == len(b)):] == b[i + 1:]


def _phrases(job: str) -> set[str]:
    """Words of the video written as hashtags: 1–3 syllables of topic + narration + facts, no diacritics ("thuctrang")."""
    jdir = data_dir() / job
    script = _load(jdir / "script.json") or {}
    _, by = _facts(job)
    text = " ".join([str((_load(jdir / "brief.json") or {}).get("topic", "")), *(s.get("narration") or "" for s in script.get("sections", [])),
                     *(f["claim_vi"] for f in by.values())])
    out = set()
    for chunk in re.split(r"[^\w]+(?:\s|$)|[.,;:!?()]", _ascii(text)):
        w = re.findall(r"[a-z0-9]+", chunk)
        for n in (1, 2, 3):
            out |= {"".join(w[i:i + n]) for i in range(len(w) - n + 1)}
    return out


EN_FICTION_LINE = "Fictional story. Characters are not real."      # = "Truyện hư cấu, nhân vật không có thật." (ADR-0049)


def _job_json(job: str, name: str) -> dict:
    """A JSON file of the job through the store (ADR-0021); {} when missing / unreadable."""
    from libs.platform import artifacts
    try:
        return artifacts.store().read_json(job, name, default=None) or {}
    except ValueError:
        return {}


def _english(job: str) -> bool:
    """The job's video is in English (brief.language, ADR-0049): captions + hashtags in English."""
    from libs.common.script_timing import brief_language
    return brief_language(_job_json(job, "brief.json")) == "en"


def _is_story(job: str) -> bool:
    """A fiction: a single 📖 story (brief.mode, ADR-0043) or a story-series episode (research_brief.story)."""
    return _job_json(job, "brief.json").get("mode") == "story" or bool(_job_json(job, "research_brief.json").get("story"))


def _items(body: str) -> list[str]:
    return [m.group(1).strip() for ln in body.splitlines() if (m := _ITEM.match(ln))]


def _numbers(text: str) -> set[str]:
    return {n.replace(",", ".") for n in re.findall(r"(?<![\w#])\d+(?:[.,]\d+)?", text)}


def review(job: str, md: str | None = None) -> dict:
    """{passed, issues, warnings} of a captions.md (default: the job's file). Issues = the model must write again."""
    jdir = data_dir() / job
    if md is None:
        f = jdir / "captions.md"
        md = f.read_text(encoding="utf-8") if f.is_file() else ""
    p = parse(md)
    issues: list[str] = []
    warns: list[str] = []
    for key, label in MODEL_SECTIONS.items():
        if not p.get(key):
            issues.append(f"Thiếu mục “{label}” (tiêu đề dòng: ## {label})")
    for key, n in COUNTS.items():
        if p.get(key) and len(_items(p[key])) != n:
            issues.append(f"{LABEL[key]}: cần đúng {n} dòng đánh số 1.–{n}., đang có {len(_items(p[key]))}")
    if p.get("title") and len(p["title"].splitlines()[0]) > 100:
        warns.append("Tiêu đề dài hơn 100 ký tự")
    for t in _items(p.get("shorts", "")):
        if "#shorts" not in t.lower():
            issues.append(f"Tiêu đề YouTube thiếu #Shorts: “{t}”")
        if len(t) > TITLE_MAX:
            issues.append(f"Tiêu đề YouTube dài {len(t)} ký tự (tối đa {TITLE_MAX}, gồm cả #Shorts): “{t}”")
    tagsets = {}
    phrases = _phrases(job)
    english = _english(job)
    if english and _is_story(job) and p.get("description") and EN_FICTION_LINE.lower() not in p["description"].lower():
        issues.append(f"Mô tả YouTube của truyện tiếng Anh thiếu câu “{EN_FICTION_LINE}”")
    from libs.common import ports
    from libs.contracts import series               # episode_of: read side (ADR-0018)
    ep = series.episode_of(job)
    # the series hashtag is required on every line (series.caption_issues): never a "typo" of the video's words — job 0029
    # said “năm Chặng Lớn Lên”, so #5changlonlen looked one letter off “changlonlen”
    series_tag = str((ep or {}).get("hashtag") or "").lstrip("#").lower()
    from libs.common.channel_rules import brand_tags          # profile rule: shared kernel (ADR-0018)
    from libs.contracts import channels as _channel            # the job's profile: read side
    brand = set(brand_tags(_channel.for_job(job)))            # a brand hashtag is never a "typo" of the video's words
    for key in ("tiktok", "reels", "shorts"):
        body = p.get(key, "") + ("\n" + p.get("description", "") if key == "shorts" else "")
        # hashtags of the platform's "Hashtags:" line (YouTube: titles' #Shorts + description's line)
        tag_lines = [ln for ln in body.splitlines() if ln.lower().lstrip("-* ").startswith("hashtag")]
        tags = [t for ln in tag_lines for t in _TAG.findall(ln)]
        uniq = list(dict.fromkeys(t.lower() for t in tags))
        tagsets[key] = set(uniq)
        if not tag_lines:
            issues.append(f"{LABEL[key]}: thiếu dòng “Hashtags: #… (10 hashtag)”" + (" trong Mô tả YouTube" if key == "shorts" else ""))
            continue
        if len(uniq) != HASHTAGS:
            issues.append(f"{LABEL[key]}: cần {HASHTAGS} hashtag khác nhau, đang có {len(uniq)}" + (" (trùng lặp)" if len(tags) != len(uniq) else ""))
        for t in uniq:
            if _ascii(t) != t:
                issues.append(f"Hashtag #{t} có dấu — viết không dấu: #{_ascii(t)}")
            elif not re.fullmatch(r"[a-z0-9]+", t):
                issues.append(f"Hashtag #{t} có ký tự lạ — chỉ chữ thường không dấu và số")
            elif english:                                   # English hashtags: not Vietnamese syllables (ADR-0049)
                continue
            elif t not in brand and t != series_tag and t not in phrases and not _readable(t):
                issues.append(f"Hashtag #{t} không đọc được thành tiếng Việt không dấu (gõ lỗi?) — sửa hoặc thay hashtag khác")
            elif t not in GENERIC_TAGS and t != series_tag and t not in brand and t not in phrases and (near := next((g for g in sorted(phrases)
                                                                              if len(g) >= 6 and _edit1(t, g)), None)):
                issues.append(f"Hashtag #{t} gần giống “{near}” trong video — gõ nhầm? Viết #{near} hoặc hashtag khác")
    # series episode: "Phần k/N:" + the series hashtag
    issues += ports.creative().series_caption_issues(job, (p.get("title") or "").splitlines()[0] if p.get("title") else "",
                                    {LABEL[k]: v for k, v in tagsets.items()})
    from libs.common import ports                                     # brand hashtags of the channel profile (library/channels)
    from libs.common.channel_rules import banned_hits
    prof = _channel.for_job(job)
    issues += ports.catalog().channel_caption_issues(job, {LABEL[k]: v for k, v in tagsets.items()}, prof)
    hits = banned_hits(md, prof)
    if hits:
        warns.append(f"Caption dùng từ kênh không bao giờ nói: {', '.join(hits)}")
    if len(tagsets) == 3 and tagsets["tiktok"] and tagsets["tiktok"] == tagsets["reels"]:
        warns.append("TikTok và Facebook Reels dùng y hệt một bộ hashtag")
    # numbers: only those of the video / research, with the same meaning ("xuống 30%" = còn 30% ≠ "giảm 30%")
    used, by = _facts(job)
    script = _load(jdir / "script.json") or {}
    brief = _load(jdir / "brief.json") or {}
    allowed = {"1", "2", "3", "4", "5"} | _numbers(   # small counts: "5 số liệu", "phần 2", "tag 1 người"
        " ".join(f["claim_vi"] for f in by.values()))
    allowed |= _numbers(" ".join(f"{s.get('on_screen_text') or ''} {s.get('subtitle_text') or ''}" for s in script.get("sections", [])))
    allowed |= _numbers(str(brief.get("topic", "")))
    if ep:                                                      # "Phần 6/8:" is required in a series title (series.py)
        allowed |= {str(ep.get("n")), str(ep.get("total"))}
    allowed |= _numbers(" ".join(f["citation"] for f in by.values()))        # "WHO (2023)" in the description
    creative = "\n".join(p.get(k, "") for k in MODEL_SECTIONS)
    text_no_tags = _TAG.sub(" ", "\n".join(re.sub(r"^\s*\d+[.)]\s+", "", ln) for ln in creative.splitlines()))
    extra = sorted(_numbers(text_no_tags) - allowed, key=lambda x: float(x))
    if extra:
        issues.append(f"Số không có trong video / research: {', '.join(extra)} — chỉ dùng số của các fact đã dẫn")
    lines = [ln for ln in text_no_tags.splitlines() if ln.strip()]
    for f in used:
        claim = f["claim_vi"].lower()
        for n in re.findall(r"xuống\s*(?:còn\s*)?(\d+(?:[.,]\d+)?)\s*%", claim):
            bad = [ln for ln in lines if re.search(rf"(?<![\d.]){re.escape(n)}\s*%", ln)
                   and not re.search(r"xuống|còn|chỉ\s+(?:có|đạt)", ln.lower())]
            if bad:
                issues.append(f"Video nói “{f['claim_vi']}” (giảm XUỐNG còn {n}%), caption viết “{bad[0].strip()[:90]}” — "
                              f"nghĩa khác (giảm {n}% = mất {n}%); viết “giảm xuống còn {n}%” / “chỉ còn {n}%”")
        if "nguy cơ" in claim:
            for n in re.findall(r"(\d+(?:[.,]\d+)?)\s*%", claim):
                bad = [ln for ln in lines if re.search(rf"(?<![\d.]){re.escape(n)}\s*%", ln) and "nguy cơ" not in ln.lower()]
                if bad:
                    issues.append(f"Video nói “{f['claim_vi']}” (NGUY CƠ tăng {n}%), caption viết “{bad[0].strip()[:90]}” — "
                                  "nói quá; giữ chữ “nguy cơ”")
    if re.search(r"\b(?:WHO|Bộ Y tế|bác sĩ)\b[^.\n]{0,15}\b(?:yêu cầu|bắt buộc)\b", creative, re.I):
        issues.append("“WHO / Bộ Y tế yêu cầu” — họ khuyến nghị; viết “khuyến nghị”")
    # the open-loop CTA should name what the next part is about (the script's open_loop words)
    ol = next((s for s in script.get("sections", []) if s.get("kind") == "open_loop" or s.get("id") == "open_loop"), None)
    last = bool(ep) and ep.get("next") is None                  # last episode: its open loop sums up, no next part to name
    if ol and p.get("cta") and not last:
        words = [w for w in re.findall(r"\w+", (ol.get("narration") or "").lower()) if len(w) > 1]
        rest = " ".join((s.get("narration") or "").lower() for s in script.get("sections", []) if s is not ol)
        grams = {f"{a} {b}" for a, b in zip(words, words[1:]) if f"{a} {b}" not in rest}
        if grams and not any(g in p["cta"].lower() for g in grams):
            warns.append(f"CTA chưa nhắc chủ đề phần sau (open loop: “{(ol.get('narration') or '')[:90]}”)")
    for f_ in used:
        if not f_["url"]:
            warns.append(f"Fact {f_['id']} chưa có link nguồn")
    issues, warns = list(dict.fromkeys(issues)), list(dict.fromkeys(warns))
    return {"passed": not issues, "issues": issues, "warnings": warns}


def save_review(job: str, qa: dict) -> None:
    d = data_dir() / job / "qa"
    d.mkdir(parents=True, exist_ok=True)
    (d / "captions_review.json").write_text(json.dumps(qa, ensure_ascii=False, indent=2), encoding="utf-8")


def caption_brief(job: str) -> str:
    """Prompt block for the model: what the video says (numbers word for word), the open loop, what NOT to write."""
    jdir = data_dir() / job
    used, _ = _facts(job)
    script = _load(jdir / "script.json") or {}
    lines = ["# CAPTION — VIẾT GÌ", "Chỉ viết 6 mục, mỗi mục bắt đầu bằng dòng tiêu đề đúng như sau:",
             *[f"  ## {v}" for v in MODEL_SECTIONS.values()],
             "KHÔNG viết Thông số / Checklist / Nguồn nghiên cứu — studio tự điền từ render_report, asset và research.",
             "Mỗi nền tảng: 5 dòng đánh số 1.–5. rồi 1 dòng “Hashtags: …” đúng 10 hashtag không dấu, không trùng "
             "(YouTube: 5 tiêu đề ≤ 60 ký tự có #Shorts; dòng Hashtags đặt trong Mô tả YouTube). 5 CTA đánh số 1.–5.",
             "Hashtag tiếng Việt phải viết đúng chính tả rồi bỏ dấu, không tự rút gọn hay bỏ chữ: đúng #bimatthegioidongvat "
             "(bí mật thế giới động vật), sai #bimatthgioidongvat (thiếu e). Có thể dùng tên riêng/tên loài như #alpaca "
             "nếu tên đó xuất hiện nguyên dạng trong chủ đề, lời thoại hoặc fact của video; không tự đoán tên ngoại ngữ.",
             "Dùng chi tiết CỤ THỂ của video bên dưới (tình huống, câu nói), không viết chung chung.",
             "# SỐ LIỆU — CHÉP ĐÚNG NGHĨA (không thêm số khác)"]
    if _english(job):                                          # English video (ADR-0049): headings stay, the words are English
        lines[1:1] = ["VIDEO TIẾNG ANH: giữ nguyên các dòng tiêu đề mục (## …) như trên, nhưng NỘI DUNG mọi mục (tiêu đề, caption, "
                      "CTA, mô tả) viết bằng tiếng Anh tự nhiên; hashtag tiếng Anh viết liền, chữ thường không dấu (vd #shortstory)."
                      + (f" Mô tả YouTube có câu “{EN_FICTION_LINE}”." if _is_story(job) else "")]
    lines += [f"- {f['claim_vi']}" for f in used] or ["- (video không dẫn số liệu)"]
    lines.append("Giữ đúng chữ đi kèm số: “xuống 30%” là CÒN 30% (khác “giảm 30%”); có “nguy cơ” thì giữ “nguy cơ”; "
                 "tổ chức “khuyến nghị”, không “yêu cầu”.")
    lines.append("# LỜI THOẠI VIDEO (theo đoạn)")
    for s in script.get("sections", []):
        lines.append(f"- [{s.get('id')}] {s.get('narration', '')}")
    ol = next((s for s in script.get("sections", []) if s.get("kind") == "open_loop" or s.get("id") == "open_loop"), None)
    if ol:
        lines.append(f"# PHẦN SAU (open loop) — 1 CTA phải nhắc đúng chủ đề này: “{ol.get('narration', '')}”")
    return "\n".join(lines)
