"""Voice of the Duti Paint game (apps/game/duti_pain.html) read by the studio's TTS (VieNeu, config tts.voice) instead of the
browser's speechSynthesis — which on Windows / WSL often has no Vietnamese voice and reads the phrases wrong.

  ./scripts/game_voice.sh [--voice "Trúc Ly"] [--force] [--list]

Phrases = what the game speaks: every level's voiceText1 / voiceText2 and "Bé hãy nối theo nét đứt để viết <shortName>!"
(the game's 3 speakVietnamese calls). Writes apps/game/games/<game>/voice/<hash>.mp3 + manifest.js
(window.DUTI_VOICE = {voice, files: {text: file}}): a classic <script>, since the game runs sandboxed (opaque origin, so
fetch() of a JSON would need CORS). The game plays the file for a phrase, and falls back to speechSynthesis when a
phrase has none (game edited, voice not made yet).

What the TTS reads (spoken_parts): a letter standing alone ("Chữ B! … cô: B!") is read by its sound the way a first-grade
teacher reads it — "bờ", not the letter name "bê" (LETTER_SOUND); English words ("Tiếng Anh là Apple!", "Two ducks!") are
read by the studio's English engine (config tts.en: Kokoro, ADR-0049) and joined to the Vietnamese parts in one mp3 —
VieNeu reads English with Vietnamese sounds. Without tts.en everything goes to VieNeu (letters still read by sound).

apps/game/games/<game>/voice/say.json (optional, yours): {"Chữ B! Bé hãy đọc theo cô: B!": "Chữ bờ! Bé hãy đọc theo cô: bờ!"}
— what the TTS reads for a phrase it still says wrong, word for word by VieNeu (no letter / English handling); the game
still looks the phrase up by its own text.
A file is made again only when its (engines, voices, spoken parts) change; --force: every phrase again.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from libs.platform import PROJECT_ROOT

GAME = PROJECT_ROOT / "apps" / "game" / "duti_pain.html"   # ADR-0007 (was ui/)
TEMPLATE = "Bé hãy nối theo nét đứt để viết {}!"            # the game: `Bé hãy nối theo nét đứt để viết ${level.shortName}!`
_Q = r"""(?P<q>['"`])(?P<v>(?:\\.|(?!(?P=q)).)*)(?P=q)"""


def out_dir(game: Path = GAME) -> Path:
    return game.parent / "games" / game.stem / "voice"


def _values(html: str, key: str) -> list[str]:
    return [re.sub(r"\\(.)", r"\1", m.group("v")) for m in re.finditer(rf"\b{key}\s*:\s*{_Q}", html)]


def phrases(html: str) -> list[str]:
    """Every phrase the game speaks, in order, without duplicates."""
    out: list[str] = []
    for t in [*_values(html, "voiceText1"), *_values(html, "voiceText2"), *(TEMPLATE.format(n) for n in _values(html, "shortName"))]:
        t = " ".join(t.split())
        if t and "${" not in t and t not in out:
            out.append(t)
    return out


# A letter read by its sound (âm), as first grade teaches it — not its name: "B" → "bờ", not "bê"; "K" → "ca", "Y" → "i dài".
# F, J, W, Z are not Vietnamese letters: the nearest Vietnamese sound.
LETTER_SOUND = {
    "a": "a", "ă": "á", "â": "ớ", "b": "bờ", "c": "cờ", "d": "dờ", "đ": "đờ", "e": "e", "ê": "ê", "g": "gờ", "h": "hờ",
    "i": "i", "k": "ca", "l": "lờ", "m": "mờ", "n": "nờ", "o": "o", "ô": "ô", "ơ": "ơ", "p": "pờ", "q": "quờ", "r": "rờ",
    "s": "sờ", "t": "tờ", "u": "u", "ư": "ư", "v": "vờ", "x": "xờ", "y": "i dài",
    "f": "phờ", "j": "giờ", "w": "quờ", "z": "dờ",
}
# An upper-case letter standing alone (the game writes letters upper-case; lower-case "y", "ô" are words: "y tá", "cái ô").
_LETTER = re.compile(r"(?<!\w)([A-ZĂÂĐÊÔƠƯ])(?!\w)")
# Toneless syllable that could be Vietnamese (onset + vowels + final): "kem", "que", "ba" — but not "elephant", "ducks", "two".
_VI_SYLLABLE = re.compile(r"(ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnprstvx])?[aeiouy]+(ng|nh|ch|[cmnpt])?", re.I)
_EN_WORD = re.compile(r"[A-Za-z]+(?:['’-][A-Za-z]+)*")
_EN_INTRO = re.compile(r"Tiếng Anh là\s+([^!?.,:;]+)", re.I)
_EDGE = "!?.,:;…\"'()“”‘’«»—–-"
GAP_S = 0.18                                                   # pause between a Vietnamese and an English part


def letter_sounds(text: str) -> str:
    """'Chữ B! Bé hãy đọc theo cô: B!' → 'Chữ bờ! Bé hãy đọc theo cô: bờ!'."""
    return _LETTER.sub(lambda m: LETTER_SOUND[m.group(1).lower()], text)


def english_words(texts: list[str]) -> set[str]:
    """English words the game names after 'Tiếng Anh là …' ('Ten', 'Cat', 'Tree' look like Vietnamese syllables)."""
    return {w.lower() for t in texts for m in _EN_INTRO.finditer(t) for w in _EN_WORD.findall(m.group(1))}


def is_english(word: str, english: set[str] = frozenset()) -> bool:
    core = word.strip(_EDGE)
    if not _EN_WORD.fullmatch(core) or len(core) == 1:          # not plain Latin letters, or a letter (read by its sound)
        return False
    return core.lower() in english or not _VI_SYLLABLE.fullmatch(core)


def segments(text: str, english: set[str] = frozenset()) -> list[tuple[str, str]]:
    """Runs of [("vi" | "en", text)] in order: 'Quả táo! Tiếng Anh là Apple!' → [("vi", "Quả táo! Tiếng Anh là"), ("en", "Apple!")]."""
    out: list[tuple[str, list[str]]] = []
    for tok in text.split():
        lang = "en" if is_english(tok, english) else "vi"
        if out and (out[-1][0] == lang or not tok.strip(_EDGE)):   # punctuation alone stays with what it follows
            out[-1][1].append(tok)
        else:
            out.append((lang, [tok]))
    return [(lang, " ".join(toks)) for lang, toks in out]


def spoken_parts(text: str, english: set[str] | None = None, split_english: bool = True) -> list[tuple[str, str]]:
    """What the TTS reads for a phrase: Vietnamese parts with letters by sound, English parts as they are."""
    english = english_words([text]) if english is None else english
    parts = segments(text, english) if split_english else [("vi", text)]
    return [(lang, letter_sounds(t) if lang == "vi" else t) for lang, t in parts]


def file_for(text: str, provider: str, voice: str) -> str:
    return hashlib.sha1(f"{provider}|{voice}|{text}".encode("utf-8")).hexdigest()[:16] + ".mp3"


def manifest_js(voice: str, files: dict[str, str]) -> str:
    data = json.dumps({"voice": voice, "files": files}, ensure_ascii=False, indent=1)
    return f"// made by services/media/game_voice.py — do not edit (./scripts/game_voice.sh makes it again)\nwindow.DUTI_VOICE = {data};\n"


def _to_mp3(wav: Path, mp3: Path) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("ffmpeg not found")
    subprocess.run([ffmpeg, "-y", "-v", "error", "-i", str(wav), "-ac", "1", "-ar", "44100", "-b:a", "96k", str(mp3)], check=True)


def _join_mp3(wavs: list[Path], mp3: Path, gap_s: float = GAP_S) -> None:
    """Parts read by different engines (different sample rates) → one mp3, a short pause between parts."""
    if len(wavs) == 1:
        return _to_mp3(wavs[0], mp3)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("ffmpeg not found")
    inputs = [arg for w in wavs for arg in ("-i", str(w))]
    chains = [f"[{i}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=mono"
              + (f",apad=pad_dur={gap_s}" if i < len(wavs) - 1 else "") + f"[a{i}]" for i in range(len(wavs))]
    graph = ";".join(chains) + ";" + "".join(f"[a{i}]" for i in range(len(wavs))) + f"concat=n={len(wavs)}:v=0:a=1[out]"
    subprocess.run([ffmpeg, "-y", "-v", "error", *inputs, "-filter_complex", graph, "-map", "[out]",
                    "-ac", "1", "-ar", "44100", "-b:a", "96k", str(mp3)], check=True)


def plan_file(parts: list[tuple[str, str]], vi: tuple[str, str], en: tuple[str, str] | None) -> str:
    """mp3 name of a phrase: a Vietnamese-only phrase keeps the old key (provider, voice, text)."""
    if len(parts) == 1 and parts[0][0] == "vi":
        return file_for(parts[0][1], *vi)
    en = en or vi
    return file_for(" | ".join(f"{lang}:{t}" for lang, t in parts), f"{vi[0]}+{en[0]}", f"{vi[1]}+{en[1]}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Giọng đọc cho game Duti Paint bằng TTS của studio")
    ap.add_argument("--game", type=Path, default=GAME)
    ap.add_argument("--voice", help="giọng VieNeu (mặc định: tts.voice trong config/studio.yaml)")
    ap.add_argument("--force", action="store_true", help="đọc lại mọi câu")
    ap.add_argument("--list", action="store_true", help="chỉ in các câu game đọc, không tạo giọng")
    a = ap.parse_args(argv)
    game = a.game.resolve()
    texts = phrases(game.read_text(encoding="utf-8"))
    if a.list:
        for t in texts:
            print(t)
        print(f"— {len(texts)} câu")
        return 0
    if not texts:
        raise SystemExit(f"Không thấy câu nào để đọc trong {game}")

    from services.media.tts import _engine, _tts_config           # imports set up the HF cache (libs.platform.env)
    cfg = _tts_config()
    provider, voice = cfg.get("provider", "vieneu"), a.voice or cfg["voice"]
    en_cfg = cfg.get("en") or {}
    en = (en_cfg.get("provider", "kokoro"), en_cfg["voice"]) if en_cfg.get("voice") else None
    english = english_words(texts)
    od = out_dir(game)
    od.mkdir(parents=True, exist_ok=True)
    if not os.access(od, os.W_OK):                               # before loading any model (read-only image, 2026-12-08)
        raise SystemExit(f"Không ghi được vào {od} — trong Docker: compose.yaml phải gắn ./apps/game/games "
                         "(chạy lại docker compose up -d), hoặc chạy ./scripts/game_voice.sh trên máy")
    say_f = od / "say.json"
    say = json.loads(say_f.read_text(encoding="utf-8")) if say_f.is_file() else {}
    files, todo = {}, []
    for t in texts:
        parts = ([("vi", " ".join(str(say[t]).split()))] if say.get(t)
                 else spoken_parts(t, english, split_english=en is not None))
        name = plan_file(parts, (provider, voice), en)
        files[t] = name
        if a.force or not (od / name).is_file():
            todo.append((t, parts, name))
    n_en = sum(any(lang == "en" for lang, _ in parts) for _, parts, _ in todo)
    print(f"▶ Giọng game {game.name}: {provider} · {voice}" + (f" · tiếng Anh {en[0]} · {en[1]}" if en else "")
          + f" · {len(texts)} câu · cần đọc {len(todo)}"
          + (f" · {len(say)} câu đọc theo say.json" if say else ""), flush=True)
    engines = {"vi": (_engine(provider), voice)} if todo else {}
    if n_en:
        engines["en"] = (_engine(en[0]), en[1])
    with tempfile.TemporaryDirectory() as tmp:
        for i, (t, parts, name) in enumerate(todo, 1):
            wavs = []
            for k, (lang, text) in enumerate(parts):
                speak, v = engines[lang]
                wavs.append(Path(tmp) / f"x{k}.wav")
                speak(text, v, wavs[-1])
            _join_mp3(wavs, od / name)
            print(f"  ✔ {i}/{len(todo)} {t[:70]}", flush=True)
    (od / "manifest.js").write_text(manifest_js(voice, files), encoding="utf-8")
    keep = set(files.values())
    stale = [p for p in od.glob("*.mp3") if p.name not in keep]
    for p in stale:                                              # phrase changed / other voice: the old file is not used
        p.unlink()
    from libs.platform import result
    result.data(phrases=len(files), made=len(todo), removed=len(stale), voice=voice)
    print(f"✅ {len(files)} câu có giọng ({len(todo)} mới{f', xoá {len(stale)} file cũ' if stale else ''}) → "
          f"{od.relative_to(PROJECT_ROOT) if od.is_relative_to(PROJECT_ROOT) else od}/manifest.js — tải lại trang game là nghe giọng mới")
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("game_voice", main))
