"""Which models suit which creative step of the video flow (the model pickers on the web UI group by this).

The flow needs models that WRITE TEXT (Vietnamese, long, valid JSON): TTS / embedding / image / music / speech / live /
robotics models are dropped from the pickers entirely; translation-only, vision-only or other-language models stay but
are marked "không nên". The rest get a tier from their name (size, family):

  strong  pro / opus / sonnet / large families, ≥ 27B parameters → long Vietnamese script, strict JSON (scene plan)
  medium  flash / lite / mini / haiku / turbo, 10–26B                 → fast and fine for short outputs
  small   ≤ 9B, tiny / micro / nano                                    → often breaks JSON or the script QA

Each step needs either "strong" (research, góc video, kịch bản, cảnh) or "fast" (brief, caption):
  fit(tier, need) → "recommended" | "ok" | "avoid", with a reason in Vietnamese.
Names only (providers rarely give metadata); unknown names → medium + "chưa phân loại". Keep it conservative.
"""

from __future__ import annotations

import re

# not a text writer at all → not offered
_DROP = [
    (r"(^|[-_/.:])tts|text-to-speech|orpheus|lyria|music|audio|native-audio|speech|transcribe|whisper", "giọng nói / âm thanh / nhạc"),
    (r"embed|rerank|retriev", "embedding / xếp hạng"),
    (r"(^|[-_/])image|imagen|nano-banana|banana|flux|stable-diffusion|sdxl|dall-?e|veo|video|genie", "tạo ảnh / video"),
    (r"(^|[-_/])live([-_]|$)|realtime|live-translate", "hội thoại thời gian thực"),
    (r"robotics|computer-use|ui-tars|aqa|guard|safeguard|moderation|(^|[-_/])parse|deep-research|antigravity|decision", "agent / công cụ chuyên dụng"),
    (r":batch$", "chỉ chạy dạng batch (không trả lời ngay)"),
]
# writes text, but not what this flow needs
_AVOID = [
    (r"translate", "chuyên dịch, không viết kịch bản"),
    (r"arabic|allam|english-only|-en-|japanese|korean|chinese-only", "tối ưu cho ngôn ngữ khác"),
    (r"(^|[-_/])vl([-_]|$)|vision", "model thị giác — viết chữ kém hơn bản thường"),
    (r"omni", "đa phương tiện (ảnh / âm thanh) — không cần cho viết kịch bản"),
    (r"coder|code-|north-mini-code", "chuyên viết code"),
    (r"(^|[-_/])rp([-_]|$)|roleplay|mythomax|stheno|lunaris|remm|magnum|dolphin", "model nhập vai / sáng tác tự do, dễ lệch schema"),
]
_STRONG = r"(^|[-_/])(pro|opus|sonnet|ultra|large|max|premier|plus|maverick)([-_.:]|$)|gpt-oss-120b|deepseek-(v3|v4|r1|chat)|command-a(?!-vision|-translate)|gemini-(pro|[4-9])|minimax-m|hermes-4|mimo-.*pro|qwen3(\.\d+)?-.*(235b|397b|480b|122b|2\.4t)"
_FAST = r"(^|[-_/.])(flash|lite|mini|haiku|turbo|fast|air|light|swift)([-_.:]|$)|gpt-oss-20b"   # whole words: not "ge·mini"
_SMALL = r"(^|[-_/.])(tiny|micro|nano|small|edge)([-_.:]|$)|-e[24]b"
_SIZE = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*b(?![a-z])", re.I)       # 14b, 3.5b — not "2.4t"

from libs.contracts.engines import STAGE_NEED  # noqa: F401 (moved, ADR-0018)
NEED_LABEL = {"strong": "viết dài, đúng JSON", "fast": "ngắn, nhanh"}


def _name(model_id: str) -> str:
    """'api:<acc>:google/gemini-3.5-flash:free' → 'google/gemini-3.5-flash:free'; Ollama tag unchanged."""
    return model_id.split(":", 2)[2] if model_id.startswith("api:") and model_id.count(":") >= 2 else model_id


def classify(model_id: str, coding_fit: str | None = None, label: str = "") -> dict:
    """{use: bool, tier, flags, reason} for one model (by name; label = the provider's label, may say deprecated)."""
    name = _name(model_id).lower()
    if coding_fit == "no":
        return {"use": False, "tier": None, "flags": [], "reason": "không sinh chữ (theo local-ai-agent)"}
    for pat, why in _DROP:
        if re.search(pat, name):
            return {"use": False, "tier": None, "flags": [], "reason": why}
    flags = []
    if re.search(r"preview|exp(erimental)?([-_.:]|$)|-latest", name):
        flags.append("thử nghiệm")
    if name.endswith(":free"):
        flags.append("free")
    if re.search(r"deprecated|access limited", label or "", re.I):
        flags.append("cũ / bị giới hạn")
    avoid = next((why for pat, why in _AVOID if re.search(pat, name)), None)
    sizes = [float(x) for x in _SIZE.findall(name.replace("a3b", "").replace("a22b", "").replace("a10b", "").replace("a17b", "").replace("a35b", "").replace("a4b", "").replace("a2b", "").replace("a95b", ""))]
    size = max(sizes) if sizes else None
    explicit_strong = re.search(r"(^|[-_/])(pro|opus|sonnet|ultra|large|max|premier|plus)([-_.:]|$)", name)
    if re.search(_SMALL, name) or (size is not None and size <= 9):
        tier = "small"
    elif re.search(_FAST, name) and not explicit_strong:        # deepseek-v4-flash, claude-haiku: the fast member of a family
        tier = "medium"
    elif re.search(_STRONG, name) or (size is not None and size >= 27):
        tier = "strong"
    elif size is not None and size >= 10:
        tier = "medium"
    else:
        tier, flags = "medium", [*flags, "chưa phân loại"]
    return {"use": True, "tier": tier, "flags": flags, "reason": avoid}


def fit(info: dict, need: str = "strong") -> tuple[str, str]:
    """('recommended' | 'ok' | 'avoid', reason) of a classified model for a step that needs `need`."""
    if not info.get("use"):
        return "avoid", info.get("reason") or "không dùng được"
    if info.get("reason"):
        return "avoid", info["reason"]
    tier = info.get("tier")
    if need == "strong":
        return {"strong": ("recommended", "model mạnh: viết dài, giữ đúng JSON"),
                "medium": ("ok", "nhanh; có thể cần sửa / thử lại nhiều hơn"),
                "small": ("avoid", "model nhỏ hay sai JSON / QA kịch bản")}[tier]
    return {"strong": ("ok", "chất lượng cao nhưng chậm / tốn hạn mức hơn"),
            "medium": ("recommended", "nhanh, đủ cho nội dung ngắn"),
            "small": ("ok", "nhỏ, nhanh — kiểm tra lại kết quả")}[tier]
