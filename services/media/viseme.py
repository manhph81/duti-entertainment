"""Mouth shapes from Vietnamese syllables (docs/ANIMATION-PLAN.md A8): the mouth follows WHAT is said, not only how loud.

Vietnamese is written one syllable per word, so the line's text says exactly which syllables the voice reads and in
which order. Each syllable becomes 1–4 mouth shapes (viseme):

    onset   m b p → closed (lips meet) · ph v → fv (lower lip under the teeth) · qu → u (rounded)
    vowel   a ă â → open · e ê i y → ee (spread) · o ô → o (round) · u → u (pucker) · ơ ư → mid
            oa / uy / uê … : the glide first, then the main vowel · ai / ao / iêu … : the main vowel, then the glide
    coda    m p → closed · n t → mid · ng nh c ch → (the vowel holds)

WHEN each syllable is said:
  1. Whisper word times of the line (services/media/align.py, assets/voice/words.json) when they are fresh, else
  2. an estimate from the voice itself: voiced stretches (pauses ≥ GAP split them), the syllables shared out by length
     (or one stretch per comma / sentence when they line up), each cut at the quietest point near its even share.
A quiet syllable opens less (open → mid). The track is (seconds, shape) like puppet.mouth_track: a shape lasts
≥ `hold` frames, "closed" between words when the voice stops, closed at the end.
"""

from __future__ import annotations

import re
import unicodedata

RATE = 100                         # loudness frames per second for the estimate (10 ms)
GAP = 0.12                         # a silence this long inside a line splits it (seconds)
QUIET = 0.3                        # a syllable whose peak is under 30 % of the voice's loud level opens less
SHAPES = ("closed", "mid", "open", "o", "ee", "u", "fv")

_TONES = {"̀", "́", "̃", "̉", "̣"}     # huyền sắc ngã hỏi nặng (keep ˆ ˘ and the horn)
_ONSETS = ("ngh", "ng", "nh", "ch", "gh", "gi", "kh", "ph", "th", "tr", "qu",
           "b", "c", "d", "đ", "g", "h", "k", "l", "m", "n", "p", "r", "s", "t", "v", "x")
_CODAS = ("ng", "nh", "ch", "c", "m", "n", "p", "t")
_VOWEL = {"a": "open", "ă": "open", "â": "open", "e": "ee", "ê": "ee", "i": "ee", "y": "ee",
          "o": "o", "ô": "o", "u": "u", "ơ": "mid", "ư": "mid"}
_ONSET_SHAPE = {"m": "closed", "b": "closed", "p": "closed", "ph": "fv", "v": "fv"}
_CODA_SHAPE = {"m": "closed", "p": "closed", "n": "mid", "t": "mid"}

_DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


# ---------------------------------------------------------------- text → syllables as they are read aloud
def _hundreds(n: int, full: bool) -> list[str]:
    """0..999 → words (`full`: a group after a bigger one says its zero hundreds / "linh")."""
    h, t, u = n // 100, n // 10 % 10, n % 10
    out: list[str] = []
    if h or full:
        out += [_DIGITS[h], "trăm"]
    if t == 0:
        if u and (h or full):
            out.append("linh")
    elif t == 1:
        out.append("mười")
    else:
        out += [_DIGITS[t], "mươi"]
    if u:
        out.append("mốt" if u == 1 and t > 1 else "lăm" if u == 5 and t >= 1 else _DIGITS[u])
    return out


def spell_number(n: int) -> list[str]:
    """A whole number read in Vietnamese, one syllable per item (2026 → hai nghìn không trăm hai mươi sáu)."""
    if n == 0:
        return ["không"]
    out: list[str] = []
    for unit, size in (("tỷ", 10 ** 9), ("triệu", 10 ** 6), ("nghìn", 1000), ("", 1)):
        g = n // size % 1000 if size < 10 ** 9 else n // size
        if g:
            words = spell_number(g) if g >= 1000 else _hundreds(g, full=bool(out))
            out += words + ([unit] if unit else [])
    return out


def spoken(text: str) -> list[str]:
    """The syllables the voice reads: lower case, VieNeu tags like [cười] and punctuation gone, numbers spelled out."""
    t = unicodedata.normalize("NFC", re.sub(r"\[[^\]]*\]", " ", text)).lower()
    out: list[str] = []
    for tok in re.findall(r"\d+(?:[.,]\d+)*%?|[^\W\d_]+", t):
        if not tok[0].isdigit():
            out.append(tok)
            continue
        pct = tok.endswith("%")
        num = tok.rstrip("%")
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", num):     # 1.500 → một nghìn năm trăm
            num = num.replace(".", "")
        whole, _, frac = num.replace(".", ",").partition(",")
        out += spell_number(int(whole)) if len(whole) <= 12 else [_DIGITS[int(d)] for d in whole]
        if frac:
            out += ["phẩy"] + [_DIGITS[int(d)] for d in frac[:3]]
        if pct:
            out += ["phần", "trăm"]
    return out


def groups(text: str) -> list[int]:
    """Syllables in each piece between commas / sentence ends — the places a voice usually pauses."""
    counts = [len(spoken(p)) for p in re.split(r"[.!?…,;:—–]+", text)]
    return [c for c in counts if c]


# ---------------------------------------------------------------- syllable → shapes
def _base(syl: str) -> str:
    """The syllable without its tone mark (â ă ê ô ơ ư đ kept)."""
    d = unicodedata.normalize("NFD", syl.lower())
    return unicodedata.normalize("NFC", "".join(c for c in d if c not in _TONES))


def shapes(syl: str) -> list[tuple[str, float]]:
    """One syllable → [(shape, share of its time)], shares adding up to 1."""
    s = _base(syl)
    if not s or not any(c in _VOWEL for c in s):
        return [("mid", 1.0)]
    onset = next((o for o in _ONSETS if s.startswith(o) and len(s) > len(o)), "")
    if onset == "gi" and not any(c in _VOWEL for c in s[2:]):
        onset = "g"                                       # "gì", "gìn": the i is the vowel
    rest = s[len(onset):]
    coda = next((c for c in _CODAS if rest.endswith(c) and len(rest) > len(c)), "")
    nucleus = rest[: len(rest) - len(coda)] if coda else rest
    vs = [_VOWEL[c] for c in nucleus if c in _VOWEL] or ["mid"]
    if len(vs) == 1:
        w = [1.0]
    elif len(vs) == 2:
        rising = (nucleus[0] == "o" and nucleus[1] in "aăe") or (nucleus[0] == "u" and nucleus[1] in "yâêơ")
        w = [0.3, 0.7] if rising else [0.65, 0.35]
    else:
        vs, w = vs[:3], [0.2, 0.5, 0.3]
    out: list[tuple[str, float]] = []
    if onset == "qu":
        out.append(("u", 0.2))
    elif onset in _ONSET_SHAPE:
        out.append((_ONSET_SHAPE[onset], 0.22))
    for v, x in zip(vs, w):
        if out and out[-1][0] == v:                       # "uô" after "qu", "ia" → one held shape
            out[-1] = (v, out[-1][1] + x)
        else:
            out.append((v, x))
    if coda in _CODA_SHAPE and _CODA_SHAPE[coda] != out[-1][0]:
        out.append((_CODA_SHAPE[coda], 0.2))
    total = sum(x for _, x in out)
    return [(v, x / total) for v, x in out]


# ---------------------------------------------------------------- when: Whisper times, or an estimate from the voice
def _ref(env: list[float]) -> float:
    return (sorted(env)[int(len(env) * 0.9)] if env else 0.0) or (max(env) if env else 0.0) or 1.0


def _runs(env: list[float], rate: int) -> list[tuple[int, int]]:
    """Voiced stretches [start, end) in frames: silences shorter than GAP do not split, clicks < 40 ms dropped."""
    thr = 0.12 * _ref(env)
    runs: list[list[int]] = []
    for i, e in enumerate(env):
        if e <= thr:
            continue
        if runs and i - runs[-1][1] < GAP * rate:
            runs[-1][1] = i + 1
        else:
            runs.append([i, i + 1])
    long = [r for r in runs if r[1] - r[0] >= 0.04 * rate]
    return [tuple(r) for r in (long or runs)]


def _share(n: int, sizes: list[int]) -> list[int]:
    """n syllables over stretches by length, each stretch ≥ 1 (largest remainder)."""
    k = len(sizes)
    total = sum(sizes) or 1
    base = [1] * k
    left = n - k
    raw = [left * s / total for s in sizes]
    for i, r in enumerate(raw):
        base[i] += int(r)
    for i in sorted(range(k), key=lambda i: raw[i] - int(raw[i]), reverse=True)[: n - sum(base)]:
        base[i] += 1
    return base


def _cut(env: list[float], a: int, b: int, k: int) -> list[tuple[int, int]]:
    """Stretch [a, b) → k syllables, each boundary at the quietest frame near its even share."""
    if k <= 1:
        return [(a, b)]
    L = (b - a) / k
    sm = [sum(env[max(a, i - 1): i + 2]) for i in range(len(env))]
    cuts, prev = [], a
    for j in range(1, k):
        ideal = a + L * j
        lo = max(prev + 3, int(ideal - 0.35 * L))
        hi = min(b - 3 * (k - j), int(ideal + 0.35 * L) + 1)
        c = min(range(lo, hi), key=lambda i: sm[i]) if lo < hi else int(round(ideal))
        c = max(prev + 1, min(c, b - (k - j)))
        cuts.append(c)
        prev = c
    edges = [a, *cuts, b]
    return [(edges[i], edges[i + 1]) for i in range(k)]


def estimate(env: list[float], n: int, parts: list[int] | None = None, rate: int = RATE) -> list[tuple[float, float]]:
    """n syllables' (start, end) in seconds from the voice's loudness alone."""
    if n <= 0:
        return []
    runs = _runs(env, rate)
    if not runs:
        dur = len(env) / rate
        return [(dur * i / n, dur * (i + 1) / n) for i in range(n)]
    while len(runs) > n:                                  # fewer syllables than stretches: join across the shortest gap
        g = min(range(len(runs) - 1), key=lambda i: runs[i + 1][0] - runs[i][1])
        runs[g: g + 2] = [(runs[g][0], runs[g + 1][1])]
    counts = parts if parts and len(parts) == len(runs) and sum(parts) == n else _share(n, [b - a for a, b in runs])
    out: list[tuple[float, float]] = []
    for (a, b), k in zip(runs, counts):
        out += [(x / rate, y / rate) for x, y in _cut(env, a, b, k)]
    return out


def from_words(words: list[dict]) -> tuple[list[str], list[tuple[float, float]]]:
    """align.narration_times rows [{w, start, end}] → spoken syllables + times (a number's time is shared by its words)."""
    syls: list[str] = []
    times: list[tuple[float, float]] = []
    for w in words:
        parts = spoken(w["w"]) or [w["w"]]
        step = (float(w["end"]) - float(w["start"])) / len(parts)
        for i, p in enumerate(parts):
            syls.append(p)
            times.append((float(w["start"]) + i * step, float(w["start"]) + (i + 1) * step))
    return syls, times


# ---------------------------------------------------------------- the track
def track(text: str, env: list[float], fps: int = 30, words: list[dict] | None = None, rate: int = RATE,
          hold: int = 2) -> list[tuple[float, str]]:
    """Mouth changes [(seconds, shape)] for one voice line. `env`: its loudness at `rate` frames / s;
    `words`: Whisper times of the line's syllables (align), else the times are estimated from `env`."""
    if words:
        syls, times = from_words(words)
    else:
        syls = spoken(text)
        times = estimate(env, len(syls), groups(text), rate)
    if not syls:
        return [(0.0, "closed")]
    ref = _ref(env)
    events: list[tuple[float, str]] = [(0.0, "closed")]
    for k, (syl, (s, e)) in enumerate(zip(syls, times)):
        seg = env[int(s * rate): max(int(s * rate) + 1, int(e * rate))]
        quiet = bool(env) and max(seg or [0.0]) < QUIET * ref
        t = s
        for shape, share in shapes(syl):
            events.append((t, "mid" if quiet and shape == "open" else shape))
            t += share * (e - s)
        nxt = times[k + 1][0] if k + 1 < len(times) else None
        if nxt is None or nxt - e > 0.06:                 # the voice stops between words: lips close
            events.append((e, "closed"))
    # to frames: a shape lasts ≥ hold frames (a shorter one gives way to the next), no repeats
    out: list[tuple[int, str]] = []
    for t, shape in events:
        f = max(0, round(t * fps))
        if out and out[-1][1] == shape:
            continue
        if out and f - out[-1][0] < hold:
            if len(out) > 1 and out[-2][1] == shape:      # A B A with a too-short B → A
                out.pop()
                continue
            if f <= out[-1][0]:
                out[-1] = (out[-1][0], shape)
                continue
            f = out[-1][0] + hold
        out.append((f, shape))
    if out[-1][1] != "closed":
        end = max(round(times[-1][1] * fps), out[-1][0] + hold)
        out.append((end, "closed"))
    return [(round(f / fps, 3), s) for f, s in out]
