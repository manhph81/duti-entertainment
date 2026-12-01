"""A fixed character (library/characters/<name>/) attached to one job, so every scene shows the same person.

  preset: library/characters/<name>/character.json  {name, description, ref?, seed?, strength?}
  job:    projects/<job>/character.json              (copy with absolute ref path; written by `stage.sh character`;
          for_job() re-reads the preset — the source of truth — and images.py writes the fresh copy back)

Consistency comes from, applied when images are generated (services/media/images.py):
  1. the description written verbatim into every prompt that features the character — AFTER the scene
     (action, place, camera, light come first: the model follows the start of a prompt most),
  2. the same seed for all of that character's scenes,
  3. a character LoRA (`lora`, `lora_scale`, `trigger`; services/media/character_lora.py) when trained — the only way
     to get the SAME face in different settings,
  4. optional image-to-image from `ref` when `strength` > 0. Default 0 for scenes: with one selfie as reference
     every scene became a copy of that selfie (job 0001: 9 near-identical fitting-room shots at strength 0.35).
     `ref` is still used by scripts/character_preview.sh for portraits.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from libs.platform import PROJECT_ROOT
from libs.platform.env import save_json
from libs.platform.platform import data_dir

DEFAULT_SEED, DEFAULT_STRENGTH = 4, 0.0
PRONOUN = {"man": {"he": "he", "his": "his", "him": "him"}, "woman": {"he": "she", "his": "her", "him": "her"},
           "person": {"he": "they", "his": "their", "him": "them"}}


def noun(ch: dict) -> str:
    """"man" | "woman" | "person": the word of LoRA captions ("photo of <trigger> <noun>") and dataset edit prompts.
    character.json `gender` (male / female) wins; else read from the identity / description. (Every caption said
    "woman" — Mạnh's dataset, 2026-11-25, got a skirt and the LoRA would have learnt him as a woman.)"""
    g = str(ch.get("gender") or "").strip().lower()
    if g in ("male", "man", "nam"):
        return "man"
    if g in ("female", "woman", "nữ", "nu"):
        return "woman"
    text = f"{ch.get('identity', '')} {ch.get('description', '')}".lower()
    if re.search(r"\b(woman|girl|female|lady)\b", text):
        return "woman"
    if re.search(r"\b(man|boy|male|guy)\b", text):
        return "man"
    return "person"
FILE = "character.json"


def load_preset(preset: Path | str) -> dict:
    d = Path(preset)
    d = d if d.is_absolute() else PROJECT_ROOT / d
    f = d / FILE if d.is_dir() else d
    data = json.loads(f.read_text(encoding="utf-8"))
    if not data.get("name") or not data.get("description"):
        raise ValueError(f"{f}: cần có name và description")
    if not data["description"].startswith(data["name"] + ","):
        raise ValueError(f"{f}: description phải bắt đầu bằng \"{data['name']}, …\" để nhận ra cảnh có nhân vật")
    ref = data.get("ref")
    if ref:
        rp = Path(ref) if Path(ref).is_absolute() else f.parent / ref
        if not rp.is_file():
            raise ValueError(f"Không thấy ảnh tham chiếu {rp}")
        data["ref"] = str(rp.resolve())
    if data.get("lora"):
        lp = Path(data["lora"]) if Path(data["lora"]).is_absolute() else f.parent / data["lora"]
        if not lp.is_file():
            raise ValueError(f"Không thấy LoRA {lp} — chạy ./scripts/character_lora.sh <thư mục> export")
        data["lora"] = str(lp.resolve())
    data.setdefault("seed", DEFAULT_SEED)
    data.setdefault("strength", DEFAULT_STRENGTH)
    data["preset"] = str(f.parent.resolve())
    return data


def attach(job_id: str, preset: Path | str) -> dict:
    data = load_preset(preset)
    save_json(data_dir() / job_id / FILE, data)
    return data


def for_job(job_id: str, *, fresh: bool = True) -> dict | None:
    """The job's character. The job keeps a copy (written by attach), but the preset in library/characters/ is the
    source of truth: a copy made before the preset changed (strength 0.35 → 0 made every scene a copy of the
    selfie in job 0001) or before its LoRA was exported must not win. So, while the preset exists and still has the
    same name, it is read again (`refreshed` lists what differs from the copy). Otherwise: the job's copy."""
    f = data_dir() / job_id / FILE
    if not f.is_file():
        return None
    saved = json.loads(f.read_text(encoding="utf-8"))
    preset = saved.get("preset")
    if not fresh or not preset or not (Path(preset) / FILE).is_file():
        return saved
    try:
        cur = load_preset(preset)
    except (OSError, ValueError) as exc:
        print(f"⚠ Không đọc được nhân vật trong thư viện ({exc}) — dùng bản đã lưu trong job {job_id}")
        return saved
    if cur["name"] != saved.get("name"):                          # renamed: the scene prompts still say the old name
        return saved
    if saved.get("description") and saved["description"] != cur["description"]:
        cur["previous_descriptions"] = [saved["description"], *saved.get("previous_descriptions", [])]
    cur["refreshed"] = [k for k in ("description", "seed", "strength", "ref", "lora", "lora_scale", "trigger", "voice")
                        if cur.get(k) != saved.get(k)]
    return cur


def refresh(job_id: str) -> dict | None:
    """for_job + write it into the job when the library changed, so the job records what its images used."""
    ch = for_job(job_id)
    if ch and ch.get("refreshed"):
        save_json(data_dir() / job_id / FILE, {k: v for k, v in ch.items() if k != "refreshed"})
    return ch


def uses(prompt: str, ch: dict) -> bool:
    """A scene features the character when its prompt names them as the subject: "An, …" or the full description."""
    p = prompt or ""
    return any(d in p for d in (ch["description"], *ch.get("previous_descriptions", []))) or bool(re.search(rf"(^|[\s(\"'])({re.escape(ch['name'])}),", p))


def apply(prompt: str, ch: dict) -> str:
    """Put the full description verbatim where the prompt names the character (small models shorten it)."""
    if not uses(prompt, ch) or ch["description"] in prompt:
        return prompt
    return re.sub(rf"(^|[\s(\"']){re.escape(ch['name'])},", lambda m: m.group(1) + ch["description"] + ",", prompt, count=1)


def enforce_plan(plan: dict, ch: dict) -> int:
    """style_bible.characters = this character; full description in every prompt naming it. Returns scenes with it."""
    sb = plan.setdefault("style_bible", {})
    others = [c for c in sb.get("characters", []) if isinstance(c, dict) and c.get("name") != ch["name"]]
    sb["characters"] = [{"name": ch["name"], "description": ch["description"]}] + others
    n = 0
    for sc in plan.get("scenes", []):
        if sc.get("visual_type") == "ai_image" and uses(sc.get("prompt", ""), ch):
            sc["prompt"] = apply(sc["prompt"], ch)
            n += 1
    return n


def scene_prompt(prompt: str, ch: dict) -> str:
    """Generation prompt for a scene featuring the character: the scene first, the character after.
    "An, <description>, staring at a laptop in a dorm…" → "Scene: staring at a laptop in a dorm…. Subject: An, <description>"."""
    if not uses(prompt, ch):
        return prompt
    known = [d for d in (ch["description"], *ch.get("previous_descriptions", [])) if d and d in prompt]   # an older
    p = prompt.replace(known[0], "", 1) if known else \
        re.sub(rf"(^|[\s(\"']){re.escape(ch['name'])},", lambda m: m.group(1), prompt, count=1)   # copy is in old plans
    rest = re.sub(r"^[\s,;.]+", "", p).strip()
    subject = f"{ch['trigger']} {noun(ch)}, {ch['description']}" if ch.get("lora") and ch.get("trigger") else ch["description"]
    return f"Scene: {rest.rstrip('.')}. Subject: {subject}" if rest else subject
