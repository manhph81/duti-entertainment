"""Read side of the beat tab (ADR-0018): <data_dir>/_beat/<id>/beat.json and its source file.

Moved word for word from services/beat/beat.py (AI-film-studio studio/tools/beat.py), which re-exports these names;
importing / separating / karaoke stay there.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from libs.platform.platform import data_dir

ID_RE = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{4}\Z")
# models that take the voice out — you pick one per separation; each result is kept as a version (versions/<key>/) to
# compare by ear, the one in use is copied to beat.* (karaoke, library, scoring use it)
SEPARATORS = {
    "demucs": {"model": "htdemucs.yaml", "label": "Demucs", "note": "mặc định · nhanh (~15 giây / bài 4 phút) · nghe B0: sạch lời nhất"},
    "demucs_ft": {"model": "htdemucs_ft.yaml", "label": "Demucs FT", "note": "Demucs tinh chỉnh · kỹ hơn, chậm ~4 lần · lần đầu tải model ~300 MB"},
    "mdx": {"model": "UVR-MDX-NET-Inst_HQ_3.onnx", "label": "MDX-Net Inst HQ3", "note": "nhạc đệm dày, giữ nhiều nhạc cụ · ~25 giây"},
    "roformer": {"model": "model_bs_roformer_ep_317_sdr_12.9755.ckpt", "label": "BS-RoFormer", "note": "tách mịn, ít vết · chậm (~2 phút)"},
}
DEFAULT_SEP = "demucs"
VERSIONS = "versions"


class BeatError(ValueError):
    """Bad input / state — shown to the user as-is."""


def root() -> Path:
    return data_dir() / "_beat"


def folder(bid: str) -> Path:
    d = root() / str(bid)
    if not ID_RE.match(str(bid)) or not (d / "beat.json").is_file():
        raise BeatError(f"Không thấy bài {bid!r}")
    return d


def read(bid: str) -> dict:
    return json.loads((folder(bid) / "beat.json").read_text(encoding="utf-8"))


def source_file(d: Path, data: dict) -> Path | None:
    f = d / str(data["source"].get("file") or "")
    return f if data["source"].get("file") and f.is_file() else None


# moved from services.beat.beat (ADR-0018)
MAX_MB = 50


def slug(text: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", text.replace("đ", "d").replace("Đ", "D"))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()[:60] or "beat"


MAX_TAKE_MB = 30
