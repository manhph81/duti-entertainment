"""Voice of the Duti Paint game (ui/duti_pain.html) read by the studio's TTS (VieNeu, config tts.voice) instead of the
browser's speechSynthesis — which on Windows / WSL often has no Vietnamese voice and reads the phrases wrong.

  ./scripts/game_voice.sh [--voice "Trúc Ly"] [--force] [--list]

Phrases = what the game speaks: every level's voiceText1 / voiceText2 and "Bé hãy nối theo nét đứt để viết <shortName>!"
(the game's 3 speakVietnamese calls). Writes ui/games/<game>/voice/<hash>.mp3 + manifest.js
(window.DUTI_VOICE = {voice, files: {text: file}}): a classic <script>, since the game runs sandboxed (opaque origin, so
fetch() of a JSON would need CORS). The game plays the file for a phrase, and falls back to speechSynthesis when a
phrase has none (game edited, voice not made yet).

ui/games/<game>/voice/say.json (optional, yours): {"Chữ B! Bé hãy đọc theo cô: B!": "Chữ bê! Bé hãy đọc theo cô: bê!"}
— what the TTS reads for a phrase it says wrong; the game still looks the phrase up by its own text.
A file is made again only when its (engine, voice, spoken text) changes; --force: every phrase again.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from libs.platform import PROJECT_ROOT

GAME = PROJECT_ROOT / "ui" / "duti_pain.html"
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
    od = out_dir(game)
    od.mkdir(parents=True, exist_ok=True)
    say_f = od / "say.json"
    say = json.loads(say_f.read_text(encoding="utf-8")) if say_f.is_file() else {}
    files, todo = {}, []
    for t in texts:
        spoken = " ".join(str(say.get(t) or t).split())
        name = file_for(spoken, provider, voice)
        files[t] = name
        if a.force or not (od / name).is_file():
            todo.append((t, spoken, name))
    print(f"▶ Giọng game {game.name}: {provider} · {voice} · {len(texts)} câu · cần đọc {len(todo)}"
          + (f" · {len(say)} câu đọc theo say.json" if say else ""), flush=True)
    speak = _engine(provider) if todo else None
    with tempfile.TemporaryDirectory() as tmp:
        for i, (t, spoken, name) in enumerate(todo, 1):
            wav = Path(tmp) / "x.wav"
            speak(spoken, voice, wav)
            _to_mp3(wav, od / name)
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
