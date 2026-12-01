"""Output language of a job's video (ADR-0049): `brief.language` — "vi" (default) or "en".

The app, LINE and each step's summary stay Vietnamese; only what the viewer sees / hears is written in the job's
language. `prompt_lines(job, stage)` is the "NGÔN NGỮ ĐẦU RA" block series.prompt_block adds to every creative prompt.
"""
from __future__ import annotations

LANGS = ("vi", "en")


def _brief(job: str) -> dict:
    from libs.platform import artifacts
    try:
        return artifacts.store().read_json(job, "brief.json", default=None) or {}
    except ValueError:
        return {}


def of(job: str) -> str:
    """The job's language: brief.language, "vi" when missing / unknown."""
    lang = str(_brief(job).get("language") or "vi")
    return lang if lang in LANGS else "vi"


STAGES = ("intake", "research", "proposal", "script", "scene_plan", "animation_plan", "package")   # animation_plan: ADR-0062
EN_FICTION_LINE = "Fictional story. Characters are not real."   # = "Truyện hư cấu, nhân vật không có thật." (qa/captions.py)

_STAGE_LINES = {
    "intake": ["- brief.json: `topic`, `goal`, `tone`, `constraints` viết bằng tiếng Anh; GIỮ `language: \"en\"`."],
    "research": ["- Ý truyện, góc kể, câu hook trong research_brief viết bằng tiếng Anh (khán giả nói tiếng Anh)."],
    "proposal": ["- `title`, `hook`, `logline` của mọi concept_options viết bằng tiếng Anh."],
    "script": ["- narration, subtitle_text, on_screen_text, hook_options: tiếng Anh tự nhiên, câu ngắn, nói như kể chuyện "
               "(contractions như \"didn't\", \"I'm\" được dùng). KHÔNG một chữ tiếng Việt nào (QA chặn) — trừ tên nhân vật.",
               "- Độ dài tính bằng TỪ tiếng Anh (xem NGÂN SÁCH TỪ), không phải âm tiết.",
               "- Số trong narration viết bằng chữ tiếng Anh (\"twenty\"), trong subtitle_text bằng chữ số (\"20\")."],
    "scene_plan": ["- Chữ trên cảnh (text_card, on_screen_text) viết bằng tiếng Anh; image_prompt vẫn viết tiếng Anh như thường."],
    # an English cartoon (ADR-0062): the lines are English, so is every word drawn on a card / sign of a scene
    "animation_plan": ["- Chữ khán giả thấy trong animation.json (thẻ chữ, nhãn, bảng, `text` của câu thoại) viết bằng tiếng Anh; "
                       "`text` của mỗi câu giữ đúng subtitle_text tiếng Anh của script.json. Tên id (pose, expression, "
                       "background, puppet) giữ nguyên."],
    "package": ["- captions.md: giữ nguyên các dòng tiêu đề mục (## …) bằng tiếng Việt, nhưng tiêu đề, caption, CTA, mô tả viết bằng "
                "tiếng Anh; hashtag tiếng Anh viết liền, chữ thường (vd #shortstory #plottwist).",
                f"- Mô tả YouTube có câu “{EN_FICTION_LINE}” (KHÔNG dùng câu tiếng Việt “Truyện hư cấu, nhân vật không có thật.”)."],
}


def prompt_lines(job: str, stage: str) -> list[str]:
    """The "NGÔN NGỮ ĐẦU RA: ENGLISH" block of an English job's creative prompt; [] for a Vietnamese job (the prompts
    are unchanged) and for steps where nobody writes words the viewer sees."""
    if stage not in STAGES or of(job) != "en":
        return []
    return ["# NGÔN NGỮ ĐẦU RA: ENGLISH", *_lesson_lines(_brief(job), stage),
            "- Video này dành cho khán giả nói tiếng Anh: MỌI chữ khán giả nghe / thấy (narration, subtitle_text, title, hook, "
            "chữ trên text_card, caption, hashtag) viết bằng tiếng Anh tự nhiên — viết như người bản xứ kể, KHÔNG dịch từng chữ "
            "từ tiếng Việt.",
            "- Hướng dẫn, ý tưởng hoặc sườn có thể bằng tiếng Việt: hiểu ý rồi viết bằng tiếng Anh.",
            "- Tên nhân vật giữ đúng như tác giả đặt (không dịch, không đổi).",
            "- Tóm tắt gửi chủ studio (line/<stage>.txt) vẫn viết bằng tiếng Việt.",
            *_STAGE_LINES[stage]]


_LESSON_EN = {   # ✏️ a lesson cartoon in English (ADR-0062 Q1): English letters / counting, not the Vietnamese ones
    "letters": "- Bài dạy CHỮ CÁI TIẾNG ANH: chữ A–Z (không có Ă Â Đ Ê Ô Ơ Ư), đọc tên chữ và âm theo tiếng Anh "
               "(\"A is for apple\"), từ ví dụ là từ tiếng Anh bắt đầu bằng chữ đó.",
    "numbers": "- Bài dạy SỐ / ĐẾM bằng tiếng Anh: đếm \"one, two, three…\", chữ số viết bằng số (1, 2, 3) trên thẻ.",
    "math": "- Bài cộng trừ nhân chia nói bằng tiếng Anh (\"two plus three makes five\").",
    "recognize": "- Bài nhận biết: tên con vật / đồ vật / màu / hình bằng tiếng Anh (\"This is a cat\").",
}


def _lesson_lines(brief: dict, stage: str) -> list[str]:
    if brief.get("mode") != "lesson" or stage not in ("research", "script", "animation_plan"):
        return []
    line = _LESSON_EN.get(str(brief.get("lesson_kind") or ""))
    return [line] if line else []
