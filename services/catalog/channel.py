"""Channel profile: the audience, voice, banned words, claims we never make, image look and brand hashtags that EVERY
video of a channel shares (the series keeps its own episode-1 look on top: services/creative/series.first_style).

  library/channels/<id>/channel.json      schemas/channel.schema.json
  which channel a job belongs to:          brief.channel > its series' settings.channel > default_id()
  default_id():                            config `channel.default` when it has a usable profile, else the ONLY usable
                                           profile (one channel made in the UI under another id still is the default)
  defaults:                                pre-fill of the create forms (docs/CHANNEL-PLAN.md P1)
  no profile file = nothing changes        (the studio works as before)

  uv run python -m services.catalog.channel init [--id main]     # write a filled-in template to edit
  uv run python -m services.catalog.channel show [--id main | --job 0002]   # the profile + what each prompt receives
  uv run python -m services.catalog.channel list

Used by: the creative prompts (prompt_block: Brief · Góc · Kịch bản · Cảnh · Caption, Claude and local-ai), QA script
(words_never → warning), QA caption (brand hashtags required, words_never → warning), the TTS voice (voice_choice:
job > character > channel > config).
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path

import yaml

from libs.contracts.schemas import validate
from libs.contracts import channels as _store
# Read side lives in libs (ADR-0018): other services read profiles there. Writing + prompt / QA rules stay here.
from libs.contracts.channels import (FILE, ID_RE, _cfg, _json, configured_default, default_for_new_job,  # noqa: F401
                                     default_id, explicit_id, for_job, id_for_job, list_all, load, path, usable)


def __getattr__(name: str):
    """DIR / CONFIG exist once, in libs/contracts/channels.py (tests point them at a temp folder there): read live."""
    if name in ("DIR", "CONFIG"):
        return getattr(_store, name)
    raise AttributeError(name)


from libs.contracts.channels import STAGES, TEMPLATE  # noqa: F401 (moved, ADR-0018)


def set_default(cid: str) -> None:
    """Write channel.default in config/studio.yaml, line by line (comments and order stay). The profile must be usable."""
    prof = load(cid)
    if not usable(prof):
        raise ValueError(f"Kênh {cid} chưa có hồ sơ hoặc còn là nháp")
    f = _store.CONFIG
    lines = f.read_text(encoding="utf-8").splitlines(keepends=True)
    inside, done = False, False
    for i, line in enumerate(lines):
        if re.match(r"^\S", line):
            inside = line.startswith("channel:")
            continue
        m = re.match(r"^(\s+)default:(\s*)([^#\n]*?)(\s*#.*)?(\r?\n?)$", line) if inside else None
        if m:
            lines[i] = f"{m.group(1)}default:{m.group(2) or ' '}{cid}{m.group(4) or ''}{m.group(5)}"
            done = True
    if not done:
        raise ValueError("Không thấy channel.default trong config/studio.yaml — sửa tay")
    text = "".join(lines)
    if str(((yaml.safe_load(text) or {}).get("channel") or {}).get("default")) != cid:
        raise ValueError("Không ghi được config an toàn — sửa tay config/studio.yaml")
    tmp = f.with_suffix(".yaml.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(f)


# Profile rules (words_never, brand hashtags): shared kernel in libs since ADR-0018 — qa applies them too.
from libs.common.channel_rules import _norm, banned_hits, brand_tags  # noqa: E402,F401


def caption_issues(job: str, tagsets: dict[str, set[str]], profile: dict | None = None) -> list[str]:
    """Every Hashtags: line carries the channel's brand hashtags."""
    p = profile if profile is not None else for_job(job)
    tags = brand_tags(p)
    out = []
    for label, got in tagsets.items():
        miss = [t for t in tags if got and t not in got]
        if miss:
            out.append(f"{label}: thiếu hashtag kênh {' '.join('#' + t for t in miss)} (tính trong 10 hashtag)")
    return out


def prompt_block(job: str, stage: str) -> str:
    """# KÊNH block for a creative prompt; '' when the job's channel has no profile or the stage does not need it."""
    if stage not in STAGES:
        return ""
    p = for_job(job)
    return block_for(p, stage) if p else ""


def block_for(p: dict, stage: str) -> str:
    """The # KÊNH block of one profile for one step (web UI "xem prompt" shows the same text)."""
    if stage not in STAGES:
        return ""
    v, vis = p.get("voice", {}), p.get("visual") or {}
    lines = [f"# KÊNH “{p['name']}”{' ' + p['handle'] if p.get('handle') else ''} — mọi video của kênh giữ đúng hồ sơ này",
             f"- Nói với đúng 1 người: {p['audience']}"]
    if stage in ("intake", "proposal", "script", "package"):
        lines.append(f"- Giọng điệu: {v.get('tone', '')}")
        if v.get("words_use"):
            lines.append(f"- Cụm quen của kênh (dùng tự nhiên, không nhồi): {', '.join(v['words_use'])}")
        if v.get("words_never"):
            lines.append(f"- KHÔNG BAO GIỜ dùng: {', '.join(v['words_never'])}")
        if v.get("never_claim"):
            lines.append(f"- Không bao giờ khẳng định / hứa: {'; '.join(v['never_claim'])}")
    if stage in ("script", "package") and v.get("cta"):
        lines.append(f"- Kiểu kêu gọi (CTA) của kênh: {v['cta']}")
    if stage == "intake":
        # owner 2026-12-10: the channel's audience led the model to rewrite the topic the person entered (runner keeps it too)
        lines.append("- brief.tone viết theo hồ sơ kênh (cụ thể hơn nếu chủ đề cần). brief.audience giữ nguyên như brief đã có (người dùng nhập, hoặc lấy từ hồ sơ kênh lúc tạo job)."
                     " brief.topic giữ nguyên đúng chủ đề người dùng nhập — hồ sơ kênh chỉ quyết giọng điệu và người xem, không đổi chủ đề.")
    if stage == "scene_plan" and (vis.get("look") or vis.get("palette")):
        if vis.get("look"):
            lines.append(f"- style_bible.look = đúng chuỗi này (trừ khi khối SERIES bảo giữ style tập 1): {vis['look']}")
        if vis.get("palette"):
            lines.append(f"- style_bible.palette: {vis['palette']}")
    if stage == "package" and p.get("hashtags"):
        lines.append(f"- Mọi dòng “Hashtags:” có hashtag kênh {' '.join(p['hashtags'])} (tính trong 10 hashtag).")
    if p.get("notes") and stage in ("proposal", "script"):
        lines.append(f"- Ghi chú kênh: {p['notes'][:500]}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Hồ sơ kênh (library/channels/<id>/channel.json)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init")
    p.add_argument("--id", default=None)
    p = sub.add_parser("show")
    p.add_argument("--id", default=None)
    p.add_argument("--job")
    sub.add_parser("list")
    p = sub.add_parser("default", help="đặt kênh mặc định (config channel.default)")
    p.add_argument("id")
    p = sub.add_parser("ready", help="đã sửa xong hồ sơ mẫu → áp dụng cho các job (bỏ draft)")
    p.add_argument("--id", default=None)
    args = ap.parse_args(argv)
    if args.cmd == "default":
        try:
            set_default(args.id)
        except ValueError as exc:
            print(f"✘ {exc}")
            return 1
        print(f"✅ Kênh mặc định: {args.id} (config/studio.yaml channel.default)")
        return 0
    if args.cmd == "ready":
        cid = args.id or default_id()
        prof = load(cid)
        if not prof:
            print(f"✘ Kênh “{cid}” chưa có hồ sơ ({path(cid)})")
            return 1
        prof.pop("draft", None)
        validate("channel", prof)
        path(cid).write_text(json.dumps(prof, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"✅ Kênh “{cid}” đang áp dụng cho các job (bước tiếp theo của mỗi job đọc hồ sơ này).")
        return 0
    if args.cmd == "list":
        rows = list_all()
        for r in rows:
            print(f"{r['id']:<12} {r.get('name', '')}  {'⚠ ' + r['error'] if r.get('error') else ''}{'  (nháp — chưa áp dụng)' if r.get('draft') else ''}"
                  + ("  (mặc định)" if r["id"] == default_id() else ""))
        if not rows:
            print("Chưa có kênh nào. Tạo: uv run python -m services.catalog.channel init")
        return 0
    if args.cmd == "init":
        cid = args.id or default_id()
        f = path(cid)
        if f.exists():
            print(f"Đã có {f} — sửa trực tiếp file đó.")
            return 1
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(TEMPLATE, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"✅ Đã tạo {f} (NHÁP — chưa áp dụng cho job nào).\n"
              f"   Sửa tên, khán giả, giọng điệu, từ cấm, look, hashtag cho đúng kênh, rồi: uv run python -m services.catalog.channel ready --id {cid}")
        return 0
    cid = id_for_job(args.job) if args.job else (args.id or default_id())
    prof = load(cid)
    if not prof:
        print(f"Kênh “{cid}” chưa có hồ sơ ({path(cid)}). Tạo: uv run python -m services.catalog.channel init --id {cid}")
        return 1
    print(json.dumps(prof, ensure_ascii=False, indent=2))
    if args.job:
        for st in STAGES:
            print(f"\n--- prompt {st} ---\n{prompt_block(args.job, st)}")
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("channel", main))
