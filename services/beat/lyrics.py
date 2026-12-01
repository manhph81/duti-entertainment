"""Karaoke lyrics (docs/KARAOKE-PLAN.md K6): lines of the song with the second each word is sung — pure Python.

Text and timing often come from different places, so they are joined here:

  text    the lyrics: subtitles the uploader made (on YouTube often the whole lyrics pasted in ONE cue, untimed),
          or lyrics you paste on the sing page
  timing  words with times: YouTube's automatic captions (`<00:00:46.320><c> đã</c>` per word, but heard by a machine:
          "uông" for "uống") or Whisper on the separated voice

  align(lines, heard)   each syllable of the lyrics matched on the heard words (compared without accents / case: "uông"
                        = "uống"); syllables not heard get times between their matched neighbours

  lines = [{"start": s, "end": s, "text": "…", "words": [{"w": "…", "start": s, "end": s}]}]
"""

from __future__ import annotations

import difflib
import re
import unicodedata

TS = r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})"
CUE_RE = re.compile(rf"^{TS}\s*-->\s*{TS}")
TAG_RE = re.compile(r"<[^>]*>")
WORD_TAG_RE = re.compile(rf"<{TS}>")
LRC_RE = re.compile(r"^\s*\[(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?\]\s?(.*)$")
NOISE_RE = re.compile(r"^\[[^\]]*\]$")                 # [âm nhạc] · [Music] · [vỗ tay]
LABEL_RE = re.compile(r"^\s*(\[[^\]]*\]|\(?(chorus|verse|rap|hook|bridge|intro|outro|pre-?chorus|điệp khúc|đk|"
                      r"lời \d+|đoạn \d+)\b[^:]*\)?\s*:?)\s*$", re.I)
GAP_S = 0.6                  # a pause this long between heard words is a sure line break (no lyrics text)
MAX_WORDS = 14
SYLLABLE_S = 0.35            # syllables not heard, between two far anchors: this long each, right after the first


def _sec(h, m, s, frac) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(frac.ljust(3, "0")[:3]) / 1000


def syllables(text: str) -> list[str]:
    return [w for w in re.findall(r"[\w']+", unicodedata.normalize("NFC", text)) if w]


def key(w: str) -> str:
    """Compare words without accents / case: what a machine hears often has the right letters, not the right tone."""
    t = unicodedata.normalize("NFD", w.lower().replace("đ", "d"))
    return "".join(c for c in t if not unicodedata.combining(c))


# ---------------------------------------------------------------- VTT (YouTube subtitles)
def parse_vtt(text: str) -> list[dict]:
    """→ [{start, end, lines: [raw text lines]}] (tags kept: the automatic captions carry word times in them)."""
    cues: list[dict] = []
    cur = None
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        m = CUE_RE.match(line)
        if m:
            g = m.groups()
            cur = {"start": _sec(*g[:4]), "end": _sec(*g[4:]), "lines": []}
            cues.append(cur)
        elif raw == "":                                   # only an EMPTY line ends a cue: YouTube puts " " lines inside
            cur = None
        elif cur is not None:
            cur["lines"].append(line)
    return cues


def auto_words(vtt: str) -> list[dict]:
    """Words with times from YouTube's automatic captions: the cues with <time><c> tags (the others repeat them)."""
    out: list[dict] = []
    for cue in parse_vtt(vtt):
        for line in cue["lines"]:
            if "<c>" not in line:
                continue
            parts = re.split(rf"(<{TS}>)", line)
            # parts: text, tag, h, m, s, ms, text, tag, …  → (start, text) pairs
            items = [(cue["start"], parts[0])]
            i = 1
            while i + 5 < len(parts) + 1 and i < len(parts):
                h, m, s, ms = parts[i + 1:i + 5]
                items.append((_sec(h, m, s, ms), parts[i + 5] if i + 5 < len(parts) else ""))
                i += 6
            for k, (t0, txt) in enumerate(items):
                w = TAG_RE.sub("", txt).strip()
                if not w or NOISE_RE.match(w):
                    continue
                t1 = items[k + 1][0] if k + 1 < len(items) else cue["end"]
                for j, syl in enumerate(ws := syllables(w)):
                    step = max(0.05, t1 - t0) / len(ws)
                    out.append({"w": syl, "start": round(t0 + j * step, 3), "end": round(t0 + (j + 1) * step, 3)})
    out.sort(key=lambda x: x["start"])
    return out


def clean_lines(text: str) -> list[str]:
    """Lyrics text → its sung lines (no blanks, section labels "Chorus:", "[Rap]", trailing "\\")."""
    out = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = TAG_RE.sub("", raw).strip().rstrip("\\").strip()
        if not line or LABEL_RE.match(line) or NOISE_RE.match(line) or not syllables(line):
            continue
        out.append(line)
    return out


def subtitle_lyrics(vtt: str) -> tuple[list[str], list[dict] | None]:
    """Uploader-made subtitles → (lyrics lines, timed lines or None). Timed = one cue per line or two, as real subtitles
    (a cue holding a whole pasted lyrics — seen on "Mưa Đá 2.0": cue 1 = 73 lines — keeps only its first line);
    untimed = the lyrics pasted in a few big cues."""
    cues = []
    for c in parse_vtt(vtt):
        ls = clean_lines("\n".join(c["lines"]))
        if ls:
            cues.append((c, ls))
    small = [x for x in cues if len(x[1]) <= 3]
    if len(small) >= 8 and len(cues) - len(small) <= 2:
        out = [_even_words({"start": round(c["start"], 3), "end": round(c["end"], 3), "text": " ".join(ls if len(ls) <= 3 else ls[:1])})
               for c, ls in cues]
        return [ln["text"] for ln in out], out
    return [ln for _, ls in cues for ln in ls], None


def refine(timed: list[dict], heard: list[dict], pad: float = 0.4) -> tuple[list[dict], float]:
    """Line-timed lyrics + heard words → the same lines with word times (karaoke colouring) where the words are heard
    inside the line's own window; else evenly spread. → (lines, share of lines refined)."""
    out, good = [], 0
    for ln in timed:
        win = [h for h in heard if h["end"] > ln["start"] - pad and h["start"] < ln["end"] + pad]
        got, m = align([ln["text"]], win) if win else ([], 0.0)
        if got and m >= 0.4:
            ws = [{**w, "start": round(min(max(w["start"], ln["start"]), ln["end"]), 3),
                   "end": round(min(max(w["end"], ln["start"]), ln["end"]), 3)} for w in got[0]["words"]]
            out.append({**ln, "words": ws})
            good += 1
        else:
            out.append(_even_words(dict(ln)))
    return out, round(good / len(timed), 3) if timed else 0.0


def _even_words(line: dict) -> dict:
    ws = syllables(line["text"])
    step = max(0.05, line["end"] - line["start"]) / max(1, len(ws))
    line["words"] = [{"w": w, "start": round(line["start"] + i * step, 3), "end": round(line["start"] + (i + 1) * step, 3)}
                     for i, w in enumerate(ws)]
    return line


# ---------------------------------------------------------------- join text + timing
def _align(lines: list[str], heard: list[dict]) -> tuple[list[dict], float, set[int]]:
    """align() + which heard words were matched + each line's own matched share (in line["m"])."""
    sy: list[tuple[int, str]] = [(li, w) for li, line in enumerate(lines) for w in syllables(line)]
    if not sy or not heard:
        return [], 0.0, set()
    times: list[list[float] | None] = [None] * len(sy)
    hit = [False] * len(sy)
    used: set[int] = set()
    sm = difflib.SequenceMatcher(a=[key(w) for _, w in sy], b=[key(h["w"]) for h in heard], autojunk=False)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            h = heard[blk.b + k]
            times[blk.a + k] = [h["start"], h["end"]]
            hit[blk.a + k] = True
            used.add(blk.b + k)
    matched = sum(hit) / len(sy)
    i = 0
    while i < len(sy):                                  # syllables not heard: between their neighbours
        if times[i]:
            i += 1
            continue
        j = i
        while j < len(sy) and not times[j]:
            j += 1
        a = times[i - 1][1] if i > 0 else max(0.0, (times[j][0] if j < len(sy) else heard[0]["start"]) - SYLLABLE_S * (j - i))
        b = times[j][0] if j < len(sy) else a + SYLLABLE_S * (j - i)
        step = min(SYLLABLE_S, max(0.0, b - a) / (j - i))
        for k in range(i, j):
            times[k] = [a + (k - i) * step, a + (k - i + 1) * step]
        i = j
    out: list[dict] = []
    for li, text in enumerate(lines):
        ks = [k for k, (l2, _) in enumerate(sy) if l2 == li]
        if ks:
            ws = [{"w": sy[k][1], "start": round(times[k][0], 3), "end": round(times[k][1], 3)} for k in ks]
            out.append({"start": ws[0]["start"], "end": ws[-1]["end"], "text": text, "words": ws,
                        "m": sum(hit[k] for k in ks) / len(ks)})
    return out, round(matched, 3), used


def _tidy(lines: list[dict]) -> list[dict]:
    """In time order, no line starting before the previous one, no overlap (the better matched one wins)."""
    keep: list[dict] = []
    for ln in sorted(lines, key=lambda x: x["start"]):
        if keep and ln["start"] < keep[-1]["end"] - 0.25:
            if ln.get("m", 1) > keep[-1].get("m", 1):
                keep[-1] = ln
            continue
        keep.append(ln)
    for a, b in zip(keep, keep[1:]):
        a["end"] = min(a["end"], b["start"])
    return [{k: v for k, v in ln.items() if k not in ("m", "rep")} for ln in keep]


def align(lines: list[str], heard: list[dict]) -> tuple[list[dict], float]:
    """Lyrics lines + heard words → (timed lines, share of syllables matched)."""
    out, m, _ = _align(lines, heard)
    return _tidy(out), m


WEAK = 0.25                  # a line with less of its syllables heard is placed by its neighbours only if they are close
REPEAT_MIN = 8               # heard syllables left without lyrics, in a row, worth looking for a repeated part
REPEAT_MATCH = 0.35
REPEAT_LINE = 0.5            # a line placed by the second look must have half of its syllables heard (else: a stray
                             # "Chẳng muốn xa anh dẫu" on "đồ dây xa rồi" — only "xa" in common)


def align_repeats(lines: list[str], heard: list[dict]) -> tuple[list[dict], float]:
    """Like align(), for lyrics written ONCE while the song sings a part again (a description listing the chorus once,
    the song singing it 3 times): the heard words left without lyrics are matched again on the part of the lyrics they
    resemble most. Lines heard too little and far from their neighbours are dropped (they would show at a wrong time).
    → (timed lines, share of the heard syllables that got lyrics)."""
    first, _, used = _align(lines, heard)
    found = list(first)
    sy_lines = [(li, w) for li, line in enumerate(lines) for w in syllables(line)]
    keys = [key(w) for _, w in sy_lines]
    for _ in range(6):
        free, run = [], []
        for i in range(len(heard)):
            if i in used:
                if len(run) >= REPEAT_MIN:
                    free.append(run)
                run = []
            else:
                run.append(i)
        if len(run) >= REPEAT_MIN:
            free.append(run)
        added = False
        for run in free:
            seg = [heard[i] for i in run]
            sm = difflib.SequenceMatcher(a=keys, b=[key(h["w"]) for h in seg], autojunk=False)
            blocks = [b for b in sm.get_matching_blocks() if b.size]
            if not blocks or sum(b.size for b in blocks) / len(seg) < REPEAT_MATCH:
                continue
            lo, hi = sy_lines[blocks[0].a][0], sy_lines[blocks[-1].a + blocks[-1].size - 1][0]
            got, _, u2 = _align(lines[lo:hi + 1], seg)
            got = [ln for ln in got if ln["m"] >= REPEAT_LINE]
            if not got:
                continue
            found += [{**ln, "rep": True} for ln in got]
            used |= {run[i] for i in u2}
            added = True
        if not added:
            break
    strong = sorted((ln for ln in found if ln["m"] >= WEAK), key=lambda x: x["start"])
    keep = list(strong)
    for ln in found:
        if ln["m"] >= WEAK or ln.get("rep"):
            continue
        before = [s for s in strong if s["end"] <= ln["start"] + 0.05]
        after = [s for s in strong if s["start"] >= ln["end"] - 0.05]
        n = len(syllables(ln["text"]))
        if before and after and after[0]["start"] - before[-1]["end"] <= 1.2 * n + 2:
            keep.append(ln)
    return _tidy(keep), round(len(used) / len(heard), 3) if heard else 0.0


def fill_gaps(lines: list[dict], heard: list[dict], pause=None, pad: float = 0.4, min_words: int = 6) -> tuple[list[dict], int]:
    """Parts the singer sings but the lyrics text does not have (an outro left out of the description): the heard words
    themselves, cut into lines, marked "heard" (shown in italics: machine-heard, may be wrong). → (lines, added)."""
    spans = [(ln["start"] - pad, ln["end"] + pad) for ln in lines]
    free = [h for h in heard if not any(a <= h["start"] <= b for a, b in spans)]
    runs_, cur = [], []
    for h in free:
        if cur and h["start"] - cur[-1]["end"] > 2.0:
            runs_.append(cur)
            cur = []
        cur.append(h)
    if cur:
        runs_.append(cur)
    extra = [{**ln, "heard": True} for r in runs_ if len(r) >= min_words for ln in group(r, pause)]
    return sorted(lines + extra, key=lambda x: x["start"]), len(extra)


IDEAL_WORDS, MIN_WORDS, MAX_LINE_S = 8, 3, 7.0


def group(heard: list[dict], pause=None) -> list[dict]:
    """No lyrics text: the heard words themselves, cut into lines where the singer pauses. `pause(t)` = how much of a
    breath there is at second t (0…1, from the loudness of the separated voice); without it only real gaps between
    words count. Lines of ~8 words are preferred, 3…14, ≤ 7 s (a song line, not a caption box)."""
    n = len(heard)
    if not n:
        return []

    def strength(i: int) -> float:                     # a break after word i-1 (before word i)
        if i >= n:
            return 1.0
        gap = heard[i]["start"] - heard[i - 1]["end"]
        g = 1.0 if gap >= GAP_S else max(0.0, gap / GAP_S)
        return max(g, pause(heard[i]["start"]) if pause else 0.0)

    br = [0.0] + [strength(i) for i in range(1, n + 1)]
    pre = [0.0]
    for i in range(1, n + 1):
        pre.append(pre[-1] + br[i])                      # pre[i] = br[1] + … + br[i]
    INF = float("inf")
    cost = [0.0] + [INF] * n
    back = [0] * (n + 1)
    for i in range(1, n + 1):
        for j in range(max(0, i - MAX_WORDS - 2), i):
            L = i - j
            dur = heard[i - 1]["end"] - heard[j]["start"]
            inside = pre[i - 1] - pre[j]                 # breaths sung through inside the line
            c = (((L - IDEAL_WORDS) / 4) ** 2 + 3 * (1 - br[i]) + 2.5 * inside
                 + (4 if L < MIN_WORDS and i < n else 0) + (5 if dur > MAX_LINE_S else 0))
            if cost[j] + c < cost[i]:
                cost[i], back[i] = cost[j] + c, j
    cuts, i = [], n
    while i > 0:
        cuts.append((back[i], i))
        i = back[i]
    out = []
    for a, b in reversed(cuts):
        ws = heard[a:b]
        out.append({"start": ws[0]["start"], "end": ws[-1]["end"], "text": " ".join(w["w"] for w in ws),
                    "words": [{"w": w["w"], "start": w["start"], "end": w["end"]} for w in ws]})
    return out


def pause_from(rms: list[float], hop: float):
    """pause(t) from the loudness of the separated voice: 1 = silent just before t (0.3 s before … 0.05 s after: the
    breath comes before the next word), 0 = singing. Measured on "Cách Em 1 Milimet" against its real lyric lines:
    line breaks found F1 0.51 (window ± 0.12 s: 0.42, no voice at all: 0.19)."""
    act = sorted(r for r in rms if r > 0)
    level = act[int(len(act) * 0.75)] if act else 0.0
    wb, wa = max(1, int(round(0.3 / hop))), max(0, int(round(0.05 / hop)))

    def pause(t: float) -> float:
        if not level:
            return 0.0
        i = int(round(t / hop))
        seg = rms[max(0, i - wb):i + wa + 1]
        return max(0.0, 1.0 - min(1.0, (min(seg) if seg else level) / (0.25 * level)))
    return pause


# ---------------------------------------------------------------- lyrics in the video description
START_RE = re.compile(r"^\s*(lời bài hát|lời bài|lyrics?|lời)\s*[:：]?\s*$|^\s*(lời bài hát|lyrics?)\s*[:：]", re.I)
STOP_RE = re.compile(r"^\s*(►|☞|©|➤|▶|→|•|#|follow|email|e-mail|liên hệ|subscribe|đăng ký|spotify|apple music|"
                     r"https?://|www\.|-{3,}|={3,}|_{3,}|\*{3,})", re.I)


def description_lyrics(desc: str) -> list[str]:
    """Lyrics written in a YouTube description ("Lời bài hát:" / "Lyrics:" then the lines, until links / credits)."""
    lines = (desc or "").replace("\r\n", "\n").split("\n")
    start = next((i for i, ln in enumerate(lines) if START_RE.match(ln)), None)
    if start is None:                                   # no title: from the first [Verse] / [Chorus] label
        start = next((i - 1 for i, ln in enumerate(lines) if re.match(r"^\s*\[(verse|chorus|intro|đk|điệp khúc)", ln, re.I)), None)
    if start is None:
        return []
    body = []
    for ln in lines[start + 1:]:
        if STOP_RE.match(ln):
            break
        body.append(re.sub(r"^\s*(lời bài hát|lyrics?)\s*[:：]\s*", "", ln, flags=re.I))
    out = clean_lines("\n".join(body))
    return out if len(out) >= 4 else []


# ---------------------------------------------------------------- LRC (edit by hand, download)
def _fmt(t: float) -> str:
    t = max(0.0, t)
    return f"{int(t // 60):02d}:{t % 60:05.2f}"


def to_lrc(lines: list[dict], title: str = "") -> str:
    head = [f"[ti:{title}]"] if title else []
    return "\n".join(head + [f"[{_fmt(ln['start'])}]{ln['text']}" for ln in lines]) + "\n"


def parse_lrc(text: str, old: list[dict] | None = None) -> list[dict]:
    """[mm:ss.xx]line → timed lines; each line ends where the next starts (max 8 s). A line whose text did not change
    keeps its word times (shifted with it); an edited line gets evenly spread words."""
    rows = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        m = LRC_RE.match(raw)
        if m and m.group(4).strip() and syllables(m.group(4)):
            rows.append((int(m.group(1)) * 60 + int(m.group(2)) + int((m.group(3) or "0").ljust(3, "0")[:3]) / 1000,
                         m.group(4).strip()))
    rows.sort(key=lambda r: r[0])
    prev = {ln["text"]: ln for ln in (old or [])}
    out = []
    for i, (t, txt) in enumerate(rows):
        end = min(rows[i + 1][0], t + 8.0) if i + 1 < len(rows) else t + 5.0
        was = prev.get(txt)
        if was and was.get("words"):
            d = t - was["start"]
            out.append({"start": round(t, 3), "end": round(min(end, was["end"] + d), 3), "text": txt,
                        "words": [{"w": w["w"], "start": round(w["start"] + d, 3), "end": round(w["end"] + d, 3)} for w in was["words"]]})
        else:
            out.append(_even_words({"start": round(t, 3), "end": round(end, 3), "text": txt}))
    return out


def has_timestamps(text: str) -> bool:
    return sum(1 for ln in text.splitlines() if LRC_RE.match(ln)) >= 2
