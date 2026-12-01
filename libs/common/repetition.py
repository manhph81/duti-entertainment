"""Words said again and again across a script (job 0007: "con ba tuổi dậm chân" in 4 of 9 sections, "khiến bạn bất ngờ"
in 4) — shared by the writer's prompts (services/creative/local_agent.py) and the script QA (services/qa/qa_script.py).
Owner request 2026-12-06 (docs/port/BASELINE.md "Khác biệt có chủ ý")."""

from __future__ import annotations

import re
from collections import Counter

_WORD = re.compile(r"[0-9A-Za-zÀ-ỹĐđ%]+")

# Teaser phrases a small model puts at the end of every section when told "câu cuối phải gây tò mò / bất ngờ".
TEASER_CLICHES = ("bất ngờ", "không ngờ", "khiến bạn", "sốc", "ngược đời", "đỉnh")
CLICHE_MAX = 2          # sections that may use one of them (the hook + one more)
PHRASE_N = 3            # a phrase = 3 words in a row
PHRASE_MAX = 2          # sections that may say the same phrase


# a number read out ("hai mươi tư", "không phẩy năm") is a fact said again on purpose, not a repeated phrase
NUMBER_WORDS = frozenset("không một mốt hai ba bốn tư năm lăm sáu bảy tám chín mười mươi trăm nghìn ngàn triệu tỷ tỉ "
                         "linh lẻ phẩy phần rưỡi nửa giờ tiếng phút giây ngày tuần tháng tuổi lần".split())


def words(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text or "")]


def repeated_phrases(texts: list[str], n: int = PHRASE_N, most: int = PHRASE_MAX, limit: int = 6) -> list[tuple[str, int]]:
    """3-word phrases found in more than `most` of the texts → [(phrase, how many texts)], most repeated first; a phrase
    overlapping one already kept (2 shared words in a row) is left out, so "con ba tuổi" / "ba tuổi dậm" count once."""
    seen: Counter = Counter()
    for t in texts:
        w = words(t)
        seen.update({tuple(w[i:i + n]) for i in range(len(w) - n + 1)})
    out: list[tuple[tuple[str, ...], int]] = []
    for gram, c in sorted(seen.items(), key=lambda kv: (-kv[1], kv[0])):
        if c <= most:
            break
        if all(w in NUMBER_WORDS or w.isdigit() for w in gram):
            continue
        if any(gram[:2] == k[1:] or gram[1:] == k[:2] for k, _ in out):
            continue
        out.append((gram, c))
        if len(out) >= limit:
            break
    return [(" ".join(g), c) for g, c in out]


def cliche_hits(text: str) -> list[str]:
    low = " ".join(words(text))
    return [c for c in TEASER_CLICHES if re.search(rf"(?<!\w){re.escape(c)}(?!\w)", low)]


def cliche_sections(texts: list[str]) -> int:
    return sum(1 for t in texts if cliche_hits(t))
