"""Kinds of a cartoon for children (ADR-0053 K4): what brief.mode means when brief.pipeline is "animation".

  facts    🔍 Giải mã — the characters work out a question; sourced facts, real pictures (K2), maps (K3)
  story    📖 Kể chuyện — a gentle story with the cast; no sources; ends on a light meaning
  lesson   ✏️ Dạy học — letters · numbers / counting · + − × ÷ · recognizing things; the characters talk to the child,
           pause for answers, repeat on purpose
  values   🌱 Đạo đức & an toàn — situation → mild consequence → the right way; the rule from an official source,
           said again at the end

Read by the bff (POST /api/jobs), the orchestrator / creative (the stage variant of pipelines/animation.yaml) and qa.
A cartoon's `story` is NOT the 📖 short story of shorts-viral (ADR-0043: AI pictures, English looks): see
libs/contracts/series.is_single_story.
"""
from __future__ import annotations

import re

KINDS = ("facts", "story", "lesson", "values")
VARIANTS = ("story", "lesson", "values")              # the kinds that have their own stage variants in the manifest
LESSON_KINDS = ("letters", "numbers", "math", "recognize")
LABELS = {"facts": "🔍 Giải mã", "story": "📖 Kể chuyện", "lesson": "✏️ Dạy học", "values": "🌱 Đạo đức & an toàn"}
LESSON_LABELS = {"letters": "chữ cái", "numbers": "chữ số / đếm", "math": "cộng trừ nhân chia",
                 "recognize": "nhận biết (con vật, xe cộ, đồ vật, màu, hình)"}
TOPIC_LABELS = {"facts": "Câu hỏi nhân vật sẽ giải mã", "story": "Ý tưởng truyện", "lesson": "Bài học",
                "values": "Bài học sống"}
DEFAULT_AUDIENCE = "trẻ 3–8 tuổi và bố mẹ"           # a kind for children, no audience typed, none from the channel


def is_cartoon(brief: dict | None) -> bool:
    return (brief or {}).get("pipeline") == "animation"


def kind_of(brief: dict | None) -> str | None:
    """facts / story / lesson / values of a cartoon (facts when not said); None for a video that is not a cartoon."""
    if not is_cartoon(brief):
        return None
    mode = (brief or {}).get("mode") or "facts"
    return mode if mode in KINDS else "facts"


def variant_of(brief: dict | None) -> str | None:
    """The manifest variant a cartoon's stages take ("story" / "lesson" / "values"), None for Giải mã and others."""
    k = kind_of(brief)
    return k if k in VARIANTS else None


def for_children(brief: dict | None) -> bool:
    """story / lesson / values: made for young children (the channel's made_for_kids flag decides publishing — K5)."""
    return variant_of(brief) is not None


TEMPO = 0.9          # ADR-0053 K4 "nói chậm hơn (TTS giảm tốc nhẹ)": the voice of a video for children, ffmpeg atempo


def tempo(brief: dict | None) -> float:
    """How fast the voices are read: TEMPO for story / lesson / values, 1.0 for every other job (unchanged). The length
    estimates (syllables / s) use the same factor, so a slower voice does not make the video longer than its brief."""
    return TEMPO if for_children(brief) else 1.0


def unsourced(brief: dict | None) -> bool:
    """The script needs no sourced facts: a story, or a lesson of letters / numbers / sums (recognizing animals and
    things shows real pictures, K2, but needs no facts either)."""
    return kind_of(brief) in ("story", "lesson")


MATH = re.compile(r"(\d+)\s*([+\-−×x*:÷/])\s*(\d+)\s*=\s*(\d+)")
_OPS = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "−": lambda a, b: a - b, "×": lambda a, b: a * b,
        "x": lambda a, b: a * b, "*": lambda a, b: a * b, ":": lambda a, b: a / b if b else None,
        "÷": lambda a, b: a / b if b else None, "/": lambda a, b: a / b if b else None}


def wrong_sums(text: str) -> list[str]:
    """"3 + 2 = 6" in a lesson's text → ["3 + 2 = 6"]: a sum a child would learn wrong (script QA, series plan QA)."""
    out = []
    for m in MATH.finditer(text or ""):
        a, op, b, c = int(m.group(1)), m.group(2), int(m.group(3)), int(m.group(4))
        got = _OPS[op](a, b)
        if got is None or abs(got - c) > 1e-9:
            out.append(m.group(0))
    return out


def check(mode: str | None, lesson_kind: str | None, cartoon: bool) -> str | None:
    """Why a new job's kind is refused (Vietnamese, shown as is), None when it is fine."""
    mode = mode or "facts"
    if mode not in KINDS:
        return f"Loại {mode!r} không có (có: {', '.join(KINDS)})"
    if mode in ("lesson", "values") and not cartoon:
        return f"Loại {LABELS[mode]} chỉ làm được bằng Hoạt hình 2D"
    if mode == "lesson" and lesson_kind not in LESSON_KINDS:
        return "Dạy học: chọn nhóm bài — " + " · ".join(LESSON_LABELS.values())
    if mode != "lesson" and lesson_kind:
        return "Chỉ loại Dạy học mới chọn nhóm bài"
    return None
