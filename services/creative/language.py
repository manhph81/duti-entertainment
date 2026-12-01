"""Output language of a job's video (ADR-0049): `brief.language` — "vi" (default) or "en".

The app, LINE and each step's summary stay Vietnamese; only what the viewer sees / hears is written in the job's
language. `prompt_lines(job, stage)` is the "NGÔN NGỮ ĐẦU RA" block series.prompt_block adds to every creative prompt.
"""
from __future__ import annotations

LANGS = ("vi", "en")


def of(job: str) -> str:
    """The job's language: brief.language, "vi" when missing / unknown."""
    from libs.platform import artifacts
    try:
        brief = artifacts.store().read_json(job, "brief.json", default=None) or {}
    except ValueError:
        return "vi"
    lang = str(brief.get("language") or "vi")
    return lang if lang in LANGS else "vi"


STAGES = ("intake", "research", "proposal", "script", "scene_plan", "package")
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
    "package": ["- captions.md: giữ nguyên các dòng tiêu đề mục (## …) bằng tiếng Việt, nhưng tiêu đề, caption, CTA, mô tả viết bằng "
                "tiếng Anh; hashtag tiếng Anh viết liền, chữ thường (vd #shortstory #plottwist).",
                f"- Mô tả YouTube có câu “{EN_FICTION_LINE}” (KHÔNG dùng câu tiếng Việt “Truyện hư cấu, nhân vật không có thật.”)."],
}


def prompt_lines(job: str, stage: str) -> list[str]:
    """The "NGÔN NGỮ ĐẦU RA: ENGLISH" block of an English job's creative prompt; [] for a Vietnamese job (the prompts
    are unchanged) and for steps where nobody writes words the viewer sees."""
    if stage not in STAGES or of(job) != "en":
        return []
    return ["# NGÔN NGỮ ĐẦU RA: ENGLISH",
            "- Video này dành cho khán giả nói tiếng Anh: MỌI chữ khán giả nghe / thấy (narration, subtitle_text, title, hook, "
            "chữ trên text_card, caption, hashtag) viết bằng tiếng Anh tự nhiên — viết như người bản xứ kể, KHÔNG dịch từng chữ "
            "từ tiếng Việt.",
            "- Hướng dẫn, ý tưởng hoặc sườn có thể bằng tiếng Việt: hiểu ý rồi viết bằng tiếng Anh.",
            "- Tên nhân vật giữ đúng như tác giả đặt (không dịch, không đổi).",
            "- Tóm tắt gửi chủ studio (line/<stage>.txt) vẫn viết bằng tiếng Việt.",
            *_STAGE_LINES[stage]]
