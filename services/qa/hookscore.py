"""Score a Vietnamese Short hook (the first ~5 s) before it is voiced — so the writer compares 5, not trusts 1.

  uv run python -m services.qa.hookscore --hook "Thức 24 tiếng, não bạn mất 10% khả năng ghi nhớ."
  uv run python -m services.qa.hookscore hooks.txt          # one hook per line, ranked
  uv run python -m services.qa.hookscore --job 0003         # the hook + hook_options of projects/0003/script.json

Five properties, 0–100 each (heuristics on the words, no model):
  cụ thể      numbers, units, named things — not "cực kỳ / siêu / bí mật"
  nói với bạn the viewer is in the sentence ("bạn"), early
  tò mò       an open question / a turn ("nhưng", "hóa ra", "vì sao") that the hook does not close itself
  hệ quả      something to lose or gain ("mất", "hại", "đừng", "sai")
  gọn         short enough for ~5 s (≤ 22 syllables is full marks); greetings / channel intro = 0

score = 0.6 × mean + 0.4 × weakest — a hook leaks at its weakest property, an average hides that.
story=True (an episode of a story series): a hook is a MOMENT, not a pitch to the viewer — "nói với bạn" is not scored,
"tò mò" counts a moment in motion (a line of dialogue, "vừa", "bỗng", "suýt") as much as a question, "cụ thể" counts the
characters' names and a line of dialogue (no numbers in a story), "hệ quả" counts what goes wrong in a scene ("đổ", "lộ").
A LOW score is a reason to look again; a high one is no promise (real retention: services/catalog/retention.py).
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path

from services.qa.script_timing import count_syllables

WARN_BELOW = 50

VAGUE = ("cực kỳ", "siêu", "kinh khủng", "khủng khiếp", "bí mật", "đỉnh", "tuyệt vời", "không thể tin", "điên rồ",
         "vô cùng", "thần kỳ", "chấn động", "sốc", "khó tin")
INTRO = ("xin chào", "chào các bạn", "chào mừng", "hôm nay mình", "hôm nay chúng ta", "video này", "đăng ký kênh",
         "các bạn ơi", "trước khi bắt đầu", "nhớ like")
CURIOUS = ("vì sao", "tại sao", "điều gì", "cái gì", "thế nào", "ra sao", "hóa ra", "thật ra", "thực ra", "nhưng",
           "không ai", "chưa ai", "ít ai", "ít người", "sự thật", "lý do", "bí ẩn", "chuyện gì", "đó mới là", "liệu",
           "vẫn", "thì ra", "không phải", "ngược lại", "bất ngờ")
CLOSED = ("bởi vì", "vì vậy", "do đó", "nên là", "tức là")
STORY_STAKES = ("đổ", "vỡ", "lộ", "ngã", "đuổi", "phát hiện", "nợ", "thua", "hủy", "bỏ rơi", "tát", "khóc")
MOMENT = ("vừa", "bỗng", "đột nhiên", "đột ngột", "bất ngờ", "suýt", "ngay lúc", "lập tức", "thì thầm", "hét")
STAKES = ("mất", "hại", "nguy", "chết", "sai", "đừng", "ngừng", "tốn", "hỏng", "già", "bệnh", "giảm", "tăng gấp",
          "lãng phí", "rủi ro", "trả giá", "cứu", "thoát", "hối hận")
UNITS = r"(giây|phút|giờ|tiếng|ngày|tuần|tháng|năm|lần|%|phần trăm|kg|km|người|triệu|nghìn|ngàn|tỷ)"
SPOKEN_NUM = r"\b(một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười|mươi|trăm|nghìn|ngàn|triệu|tỷ)\b"

FORMULAS = [   # (id, label, pattern) — first match names the hook's shape (a label, not a judgement)
    ("so-lieu", "Con số gây bất ngờ", r"\d|" + SPOKEN_NUM + r"\s*" + UNITS),
    ("canh-bao", "Cảnh báo / đừng làm", r"^(đừng|ngừng|dừng|cẩn thận|nếu bạn còn)"),
    ("dao-chieu", "Bạn nghĩ… nhưng", r"(bạn nghĩ|ai cũng nghĩ|tưởng).{0,40}(nhưng|thật ra|thực ra|hóa ra)"),
    ("cau-hoi", "Câu hỏi bỏ ngỏ", r"\?$|^(vì sao|tại sao|điều gì|chuyện gì|liệu)"),
    ("hau-truong", "Điều ít ai biết", r"(không ai|ít ai|ít người|chưa ai|sự thật)"),
    ("ket-qua", "Kết quả / lời hứa", r"(chỉ (cần|với)|trong \d+|sau \d+).{0,30}(bạn|sẽ)"),
    ("canh", "Đặt cảnh: ngay lúc này", r"^(lúc|khi|ngay|đêm nay|sáng nay|mỗi (đêm|sáng|ngày))"),
]


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).lower().strip()


def _count(text: str, words: tuple[str, ...]) -> int:
    return sum(len(re.findall(r"(?<!\w)" + re.escape(w) + r"(?!\w)", text)) for w in words)


def _clip(x: float) -> int:
    return int(max(0, min(100, round(x))))


def properties(hook: str, spoken: str | None = None, story: bool = False) -> dict[str, int]:
    """hook = the text as written / shown (digits: "24 tiếng"); spoken = what the voice says ("hai mươi bốn tiếng") —
    the words decide cụ thể / bạn / tò mò / hệ quả, the SPOKEN length decides gọn (a number read out is 3 syllables).
    Scoring the spoken form for words would push "bạn" out of the first 6 words of every hook with a number."""
    t = _norm(hook)
    nums = len(re.findall(r"\d+(?:[.,]\d+)?\s*" + UNITS + r"?", t)) + len(re.findall(SPOKEN_NUM + r"\s*" + UNITS, t))
    concrete = _clip(35 + 25 * min(nums, 2) + 8 * min(2, sum(1 for w in hook.split()[1:] if w[:1].isupper()))
                     - 18 * _count(t, VAGUE))
    first = " ".join(t.split()[:6])
    address = _clip(35 + 20 * min(_count(t, ("bạn", "của bạn")), 2) + (25 if re.search(r"(?<!\w)bạn(?!\w)", first) else 0))
    curious = _clip(35 + 20 * min(_count(t, CURIOUS), 2) + (15 if t.endswith("?") else 0) - 20 * _count(t, CLOSED))
    if story:                     # a scene caught mid-action pulls like a question does
        said = bool(re.search(r"[\"“”]", hook))
        moment = _count(t, MOMENT) + (1 if said else 0)
        curious = _clip(35 + 20 * min(_count(t, CURIOUS) + moment, 2) - 20 * _count(t, CLOSED))
        names = sum(1 for w in re.findall(r"[^\W\d_]+", hook) if w[:1].isupper())
        concrete = _clip(35 + 15 * min(names, 2) + (20 if said else 0) + 25 * min(nums, 2) - 18 * _count(t, VAGUE))
    stakes = _clip(35 + 22 * min(_count(t, STAKES) + (_count(t, STORY_STAKES) if story else 0), 2) + (12 if nums else 0))
    syl = count_syllables(spoken or hook)
    brevity = 100 if syl <= 22 else _clip(100 - (syl - 22) * 5)
    if _count(t, INTRO) or (spoken and _count(_norm(spoken), INTRO)):
        brevity = 0
    out = {"cụ thể": concrete, "nói với bạn": address, "tò mò": curious, "hệ quả": stakes, "gọn": brevity}
    if story:
        del out["nói với bạn"]
    return out


def formula(hook: str) -> tuple[str, str]:
    t = _norm(hook)
    return next(((i, label) for i, label, pat in FORMULAS if re.search(pat, t)), ("khac", "Khác"))


def score(hook: str, spoken: str | None = None, story: bool = False) -> dict:
    p = properties(hook, spoken, story)
    vals = list(p.values())
    total = _clip(0.6 * sum(vals) / len(vals) + 0.4 * min(vals))
    weakest = min(p, key=p.get)
    fid, flabel = formula(hook)
    return {"text": hook.strip(), "score": total, "properties": p, "weakest": weakest, "formula": fid,
            "formula_label": flabel, "syllables": count_syllables(spoken or hook)}


def section_score(sec: dict, story: bool = False) -> dict:
    """The hook section of a script: its shown text (subtitle_text, digits) for the words, its narration for length."""
    return score(sec.get("subtitle_text") or sec.get("narration") or "", spoken=sec.get("narration") or None, story=story)


def annotate(script: dict, story: bool = False) -> bool:
    """Fill score + formula of every hook_options item (the studio scores them — a model without a shell, Local-AI,
    cannot run this tool). → True when something changed. The writer still chooses the hook; QA compares."""
    changed = False
    for o in script.get("hook_options") or []:
        if not isinstance(o, dict) or not str(o.get("text") or "").strip():
            continue
        r = score(o["text"], story=story)
        if o.get("score") != r["score"] or o.get("formula") != r["formula_label"]:
            o["score"], o["formula"] = r["score"], r["formula_label"]
            changed = True
    return changed


TIPS = {"cụ thể": "thêm 1 con số / đơn vị / tên cụ thể (đã có trong research), bỏ từ “cực kỳ, siêu, bí mật”",
        "nói với bạn": "đưa “bạn” vào 6 chữ đầu",
        "tò mò": "mở 1 câu hỏi chưa trả lời (“nhưng…”, “hóa ra…”), đừng tự giải thích bằng “bởi vì”",
        "hệ quả": "nói người xem được / mất gì",
        "gọn": "cắt còn ≤ 22 âm tiết (~5 giây), không chào hỏi / giới thiệu kênh"}
STORY_TIPS = {**TIPS, "cụ thể": "gọi tên nhân vật + 1 chi tiết nhìn thấy được (đồ vật, nơi chốn)",
              "tò mò": "mở giữa 1 khoảnh khắc đang xảy ra (“vừa…”, “bỗng…”, 1 câu thoại), không chép câu hỏi của kế hoạch",
              "hệ quả": "cho thấy nhân vật sắp mất / được gì ngay lúc này"}


def annotate_file(path: Path) -> bool:
    """annotate() on a script.json (runner / stage.sh before the script QA). A broken file is left for the QA to say."""
    from libs.platform.env import save_json
    try:
        script = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    try:                                                     # a story episode is scored as one (research_brief.story)
        story = bool(json.loads((Path(path).parent / "research_brief.json").read_text(encoding="utf-8")).get("story"))
    except (OSError, ValueError, AttributeError):
        story = False
    if isinstance(script, dict) and annotate(script, story):
        save_json(Path(path), script)
        return True
    return False


def rank(hooks: list[str]) -> list[dict]:
    return sorted((score(h) for h in hooks if h.strip()), key=lambda r: -r["score"])


def _print(r: dict) -> None:
    props = " · ".join(f"{k} {v}" for k, v in r["properties"].items())
    print(f"{r['score']:>3}  {r['text']}")
    print(f"     {props} · {r['syllables']} âm tiết · kiểu: {r['formula_label']}")
    if r["score"] < WARN_BELOW or r["properties"][r["weakest"]] < 40:
        print(f"     ↳ yếu nhất: {r['weakest']} — {TIPS[r['weakest']]}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Chấm hook tiếng Việt (0–100)")
    ap.add_argument("file", nargs="?", type=Path, help="mỗi dòng một hook")
    ap.add_argument("--hook")
    ap.add_argument("--job")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if args.hook:
        hooks = [args.hook]
    elif args.job:
        from libs.platform.env import job_path, load_json
        s = load_json(job_path(args.job) / "script.json")
        main_hook = next((x.get("narration", "") for x in s["sections"] if x["kind"] == "hook"), "")
        hooks = list(dict.fromkeys([main_hook] + [o.get("text", "") for o in s.get("hook_options", [])]))
    elif args.file:
        hooks = args.file.read_text(encoding="utf-8").splitlines()
    else:
        ap.error("cần --hook, --job hoặc file")
    res = rank(hooks)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        for r in res:
            _print(r)
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("hookscore", main, own_json=True))
