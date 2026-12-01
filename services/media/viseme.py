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

English (ADR-0062, language="en"): the unit is the WORD (Whisper hears words, English is not written by sound), numbers
spelled in English (2026 → two thousand twenty six), and a word's shapes come from its letters: vowel groups (a → open,
e i y → ee, o → o, u oo → u, ai ay → open+ee, oi oy → o+ee) and lip consonants (m b p → closed, f v ph → fv, w qu → u);
a silent final e is dropped. Rougher than Vietnamese, enough for 2D.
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


def spoken(text: str, language: str = "vi") -> list[str]:
    """The syllables the voice reads: lower case, VieNeu tags like [cười] and punctuation gone, numbers spelled out.
    language "en" (ADR-0062): the words, numbers in English."""
    if language == "en":
        return _spoken_en(text)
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


def groups(text: str, language: str = "vi") -> list[int]:
    """Syllables (English: words) in each piece between commas / sentence ends — the places a voice usually pauses."""
    cut = r"(?<!\d)[.!?…,;:—–]+|[.!?…,;:—–]+(?!\d)" if language == "en" else r"[.!?…,;:—–]+"   # en: 3.5 stays one
    counts = [len(spoken(p, language)) for p in re.split(cut, text)]
    return [c for c in counts if c]


# ---------------------------------------------------------------- English (ADR-0062): words, numbers in English
_EN_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
            "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_EN_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def _en_hundreds(n: int) -> list[str]:
    h, rest = n // 100, n % 100
    out = [_EN_ONES[h], "hundred"] if h else []
    if rest >= 20:
        out += [_EN_TENS[rest // 10]] + ([_EN_ONES[rest % 10]] if rest % 10 else [])
    elif rest:
        out.append(_EN_ONES[rest])
    return out


def spell_number_en(n: int) -> list[str]:
    """A whole number read in English, one word per item (2026 → two thousand twenty six; "twenty-six" is two words
    for the mouth and the karaoke, like Whisper's own split)."""
    if n == 0:
        return ["zero"]
    out: list[str] = []
    for unit, size in (("billion", 10 ** 9), ("million", 10 ** 6), ("thousand", 1000), ("", 1)):
        g = n // size % 1000 if size < 10 ** 9 else n // size
        if g:
            out += (spell_number_en(g) if g >= 1000 else _en_hundreds(g)) + ([unit] if unit else [])
    return out


def spell_en(text: str) -> str:
    """Numbers of an English line written out for the voice: "In 2026, 3.5% of 1,500" → "In two thousand twenty-six,
    three point five percent of one thousand five hundred" (tens joined with "-" as English writes them)."""
    def one(m: re.Match) -> str:
        words = _en_number(m.group(0))
        out: list[str] = []
        for w in words:                                   # twenty six → twenty-six
            if out and out[-1] in _EN_TENS[2:] and w in _EN_ONES[1:10]:
                out[-1] += "-" + w
            else:
                out.append(w)
        return " ".join(out)
    return _NUM_EN.sub(one, text)


_NUM_EN = re.compile(r"\d+(?:[.,]\d+)*%?")


def _en_number(tok: str) -> list[str]:
    pct = tok.endswith("%")
    num = tok.rstrip("%")
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", num):        # 1,500 → one thousand five hundred
        num = num.replace(",", "")
    whole, _, frac = num.replace(",", ".").partition(".")
    out = spell_number_en(int(whole)) if len(whole) <= 12 else [_EN_ONES[int(d)] for d in whole]
    if frac:
        out += ["point"] + [_EN_ONES[int(d)] for d in frac[:3] if d.isdigit()]
    return out + (["percent"] if pct else [])


def _spoken_en(text: str) -> list[str]:
    t = re.sub(r"\[[^\]]*\]", " ", text).lower().replace("’", "'")
    out: list[str] = []
    for tok in re.findall(r"\d+(?:[.,]\d+)*%?|[^\W\d_]+(?:'[^\W\d_]+)*", t):
        out += _en_number(tok) if tok[0].isdigit() else [tok]
    return out


_EN_VOWELS = "aeiouy"
_EN_RUN = {"oo": ["u"], "ou": ["open", "u"], "ow": ["open", "u"], "ai": ["open", "ee"], "ay": ["open", "ee"],
           "oi": ["o", "ee"], "oy": ["o", "ee"], "au": ["o"], "aw": ["o"], "oa": ["o"], "ea": ["ee"], "ee": ["ee"],
           "ie": ["ee"], "ei": ["ee"], "ey": ["ee"], "ue": ["u"], "ui": ["u"], "eau": ["o"]}
_EN_ONE = {"a": "open", "e": "ee", "i": "ee", "y": "ee", "o": "o", "u": "u"}
_EN_LONG = {"a": ["open", "ee"], "i": ["open", "ee"], "y": ["open", "ee"], "o": ["o"], "u": ["u"], "e": ["ee"]}
_EN_WORDS = {"you": ["u"], "your": ["u"], "to": ["u"], "too": ["u"], "two": ["u"], "do": ["u"], "who": ["u"],
             "i": ["open", "ee"], "eye": ["open", "ee"], "the": ["mid"], "a": ["mid"], "of": ["mid", "fv"]}


def _shapes_en(word: str) -> list[tuple[str, float]]:
    """One English word → [(shape, share)] from its letters."""
    w = re.sub(r"[^a-z]", "", word.lower())
    if w in _EN_WORDS:
        vs = _EN_WORDS[w]
        return [(v, 1.0 / len(vs)) for v in vs]
    long_at = -1                                          # the vowel a silent e makes long: make, time, note
    if len(w) > 2 and w.endswith("e") and w[-2] not in _EN_VOWELS and any(c in _EN_VOWELS for c in w[:-2]):
        w = w[:-1]
        if len(w) >= 2 and w[-2] in _EN_VOWELS and (len(w) < 3 or w[-3] not in _EN_VOWELS):
            long_at = len(w) - 2
    m = re.search(r"i(?=gh)", w) or re.fullmatch(r"[^aeiou]+(y)", w)     # night, my, fly
    if m:
        long_at = m.start(1) if m.lastindex else m.start()
    w = re.sub(r"^y(?=[aeiou])", "j", w)                 # yes, you: y is a consonant
    w = w.replace("qu", "w").replace("ph", "f").replace("wh", "w")
    out: list[tuple[str, float]] = []
    for m in re.finditer(r"[aeiouy]+|[^aeiouy]+", w):
        run = m.group(0)
        if run[0] in _EN_VOWELS:
            vs = (_EN_LONG[run] if m.start() == long_at and run in _EN_LONG else
                  _EN_RUN.get(run) or _EN_RUN.get(run[:2]) or [_EN_ONE[run[0]]])
            out += [(v, 1.0 / len(vs)) for v in vs]
            continue
        for c in run:                                     # the lips' consonants; the others ride on the vowel
            shape = "closed" if c in "mbp" else "fv" if c in "fv" else "u" if c == "w" else None
            if shape and not (out and out[-1][0] == shape):
                out.append((shape, 0.35))
    merged: list[tuple[str, float]] = []
    for v, x in out:
        if merged and merged[-1][0] == v:
            merged[-1] = (v, merged[-1][1] + x)
        else:
            merged.append((v, x))
    if not any(v not in ("closed", "fv") for v, _ in merged):
        merged.append(("mid", 1.0))
    total = sum(x for _, x in merged)
    return [(v, x / total) for v, x in merged]


# ---------------------------------------------------------------- syllable → shapes
def _base(syl: str) -> str:
    """The syllable without its tone mark (â ă ê ô ơ ư đ kept)."""
    d = unicodedata.normalize("NFD", syl.lower())
    return unicodedata.normalize("NFC", "".join(c for c in d if c not in _TONES))


def shapes(syl: str, language: str = "vi") -> list[tuple[str, float]]:
    """One syllable (English: word) → [(shape, share of its time)], shares adding up to 1."""
    if language == "en":
        return _shapes_en(syl)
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


def from_words(words: list[dict], language: str = "vi") -> tuple[list[str], list[tuple[float, float]]]:
    """align.narration_times rows [{w, start, end}] → spoken syllables + times (a number's time is shared by its words)."""
    syls: list[str] = []
    times: list[tuple[float, float]] = []
    for w in words:
        parts = spoken(w["w"], language) or [w["w"]]
        step = (float(w["end"]) - float(w["start"])) / len(parts)
        for i, p in enumerate(parts):
            syls.append(p)
            times.append((float(w["start"]) + i * step, float(w["start"]) + (i + 1) * step))
    return syls, times


# ---------------------------------------------------------------- the track
def track(text: str, env: list[float], fps: int = 30, words: list[dict] | None = None, rate: int = RATE,
          hold: int = 2, language: str = "vi") -> list[tuple[float, str]]:
    """Mouth changes [(seconds, shape)] for one voice line. `env`: its loudness at `rate` frames / s;
    `words`: Whisper times of the line's syllables (align), else the times are estimated from `env`.
    language "en": words instead of syllables (ADR-0062)."""
    if words:
        syls, times = from_words(words, language)
    else:
        syls = spoken(text, language)
        times = estimate(env, len(syls), groups(text, language), rate)
    if not syls:
        return [(0.0, "closed")]
    ref = _ref(env)
    events: list[tuple[float, str]] = [(0.0, "closed")]
    for k, (syl, (s, e)) in enumerate(zip(syls, times)):
        seg = env[int(s * rate): max(int(s * rate) + 1, int(e * rate))]
        quiet = bool(env) and max(seg or [0.0]) < QUIET * ref
        t = s
        for shape, share in shapes(syl, language):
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
