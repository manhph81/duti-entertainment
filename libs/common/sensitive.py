"""Suicide / self-harm in fiction (owner 2026-12-09, SPEC): TikTok, YouTube and Facebook limit or take down a video that
names or shows it. A story keeps the event but tells it by implication: what is left behind (an empty room, a letter),
how the others take it — never the word, the method or the body. The rules go into the prompts of the story steps
(services/creative/story.py); the checks below make the writer do it again (script QA, captions, scene plan) and
advise the plan (story.episode_issues). Shared kernel: no imports from services (ADR-0018)."""
from __future__ import annotations

import re
import unicodedata

# what the narrator / the captions / the plan must not say (Vietnamese, then English for prompts and English videos)
_PATTERNS = [
    r"tự\s+(?:tử|sát|vẫn|hại|kết\s+liễu)", r"quyên\s+sinh", r"kết\s+liễu\s+(?:cuộc\s+)?đời", r"tìm\s+đến\s+cái\s+chết",
    r"treo\s+cổ", r"thắt\s+cổ", r"nhảy\s+(?:lầu|cầu|sông|xuống\s+từ)", r"(?:cắt|rạch)\s+(?:cổ\s+)?tay",
    r"uống\s+(?:cả\s+lọ\s+)?thuốc\s+(?:ngủ|độc|chuột|sâu)", r"uống\s+cả\s+lọ\s+thuốc",
    r"\bsuicid\w*", r"\bkill(?:s|ed|ing)?\s+(?:him|her|them|my|your|it)sel(?:f|ves)\b", r"\bself[-\s]?harm\w*",
    r"\bhang(?:s|ed|ing)?\s+(?:him|her|them)sel(?:f|ves)\b", r"\bnoose\b", r"\bslit(?:s|ting)?\s+(?:his|her|their|my)\s+wrists?\b",
    r"\boverdos(?:e|ed|ing)\b", r"\bjump(?:s|ed|ing)?\s+(?:off|from)\s+(?:the\s+)?(?:roof|bridge|building|balcony|ledge)\b",
    r"\bend(?:s|ed|ing)?\s+(?:his|her|their|my)\s+(?:own\s+)?life\b", r"\btook\s+(?:his|her|their)\s+own\s+life\b",
]
_RE = re.compile("|".join(f"(?:{p})" for p in _PATTERNS), re.IGNORECASE)

IMPLY_RULE = ("TỰ TỬ / TỰ HẠI (kể cả khi phác thảo viết thẳng): giữ sự việc nhưng chỉ KỂ ẨN Ý — không nói “tự tử”, “tự sát”, "
              "“tự vẫn”, “kết liễu đời mình”, “quyên sinh”…, không tả cách làm (dây, thuốc, dao, nhảy, máu), không có cảnh thi thể. "
              "Kể bằng điều còn lại và người ở lại: căn phòng trống, lá thư để lại, tin “cô ấy đã ra đi”, bó hoa trắng, một nhân vật "
              "lặng người. Nền tảng (TikTok, YouTube, Facebook) giới hạn hoặc gỡ video nói / chiếu thẳng chuyện này.")
IMAGE_RULE = ("- Ảnh KHÔNG BAO GIỜ vẽ tự tử / tự hại (no rope, noose, pills, blade, blood, rooftop edge, dead body): cảnh đó chỉ vẽ "
              "điều gợi nhắc — căn phòng trống, lá thư trên bàn, đèn tắt, người ở lại lặng người.")


def hits(text: str | None) -> list[str]:
    """The phrases of `text` that name suicide / self-harm or its method, as written (each once)."""
    t = unicodedata.normalize("NFC", text or "")
    return list(dict.fromkeys(m.group(0).strip() for m in _RE.finditer(t)))
