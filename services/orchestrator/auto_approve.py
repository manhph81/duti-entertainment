"""Chế độ tự duyệt của một job (Tạo video → "Tự duyệt — ra video luôn"): the runner opens every approval gate itself
instead of waiting for a person, following the recommendation and the automatic QA:

  Góc video        the model's recommended angle (proposal.selected_concept)
  Kịch bản, Cảnh   opened when the script QA / scene checks pass (they are re-done by the model until they do)
  Nhạc nền         the track chosen when the job was made; none → config music.default_source
                   (file → the library track the suggester ranks first, cut where it suggests; ai → ACE-Step)
  Giọng · ảnh · nhạc  opened when every asset exists (contact sheet not waited for)
  Render           opened when the video QA passes (length, 1080×1920, loudness, true peak)

Every gate it opens is written as `approved_by: auto`, `human_approved: false` (AGENTS.md rule 4) with a note "tự duyệt:
…", so the job history tells it apart from a person's approval. The file is projects/<job>/auto_approve.json.
"""

from __future__ import annotations

import datetime as dt
import json

from libs.platform.platform import data_dir

FILE = "auto_approve.json"


def enabled(job: str) -> bool:
    f = data_dir() / job / FILE
    try:
        return bool(json.loads(f.read_text(encoding="utf-8")).get("on")) if f.is_file() else False
    except ValueError:
        return False


def set_mode(job: str, on: bool, by: str = "") -> dict:
    jdir = data_dir() / job
    if not jdir.is_dir():
        raise ValueError(f"Không có job {job}")
    data = {"on": bool(on), "at": dt.datetime.now().isoformat(timespec="seconds"), "by": by}
    (jdir / FILE).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return data
