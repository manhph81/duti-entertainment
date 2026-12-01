"""Music library (thư viện nhạc).

Endpoints moved word for word from services/bff/api.py router() (PLAN G3.3); api.router() registers them in this order."""

from __future__ import annotations

import re
import shutil
import subprocess
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from libs.common import ports
from libs.platform.platform import data_dir
from services.bff.api import _content_length, _free, FILE_HEADERS, JOB_RE, MEDIA_TYPES, music, music_file, MusicNote, safe_file
from services.bff.routes import Ctx


def register(r: APIRouter, c: Ctx) -> None:
    g, runner = c.g, c.runner

    @r.get("/music", dependencies=g)
    def get_music() -> list[dict]:
        return music()

    @r.put("/music/upload", dependencies=g)
    async def upload_music(request: Request, name: str, note: str = "") -> dict:
        """Raw body upload (no python-multipart): ?name=<file.mp3>. Same path as a file sent on LINE."""
        limit = runner.MAX_MUSIC_MB * 1024 * 1024
        if _content_length(request) > limit:
            raise HTTPException(status_code=413, detail=f"File lớn hơn {runner.MAX_MUSIC_MB} MB")
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > limit:
                raise HTTPException(status_code=413, detail=f"File lớn hơn {runner.MAX_MUSIC_MB} MB")
        reply = runner.receive_music("file", Path(name).name, bytes(data))
        m = re.search(r'Đã lưu "([^"]+)"', reply)
        if not m:
            raise HTTPException(status_code=400, detail=reply)
        from libs.contracts.music_library import library_dir
        if note.strip():
            (library_dir() / m.group(1)).with_suffix(".txt").write_text(note.strip()[:2000], encoding="utf-8")
        return {"name": m.group(1), "reply": reply}

    @r.put("/music/{name}/note", dependencies=g)
    def put_music_note(name: str, body: MusicNote) -> dict:
        f = music_file(name).with_suffix(".txt")
        if body.note.strip():
            f.write_text(body.note.strip(), encoding="utf-8")
        else:
            f.unlink(missing_ok=True)
        return {"name": name, "note": body.note.strip()}

    @r.delete("/music/{name}", dependencies=g)
    def delete_music(name: str) -> dict:
        """Not a hard delete: the track (+ its note) moves to <library>/.trash/ — hidden from the list, recoverable."""
        f = music_file(name)
        trash = f.parent / ".trash"
        trash.mkdir(exist_ok=True)
        dst = _free(trash / f"{time.strftime('%Y%m%d-%H%M%S')}-{f.name}")
        shutil.move(str(f), str(dst))
        if f.with_suffix(".txt").is_file():
            shutil.move(str(f.with_suffix(".txt")), str(dst.with_suffix(".txt")))
        return {"trashed": f"{trash.name}/{dst.name}"}

    @r.get("/music/suggest", dependencies=g)
    def get_music_suggest(job: str, name: str) -> dict:
        """Best window of a track for a job's video length (same as music_suggest.sh / LINE)."""
        if not JOB_RE.match(job) or not (data_dir() / job).is_dir():
            raise HTTPException(status_code=404, detail=f"Không thấy job {job}")
        f = music_file(name)
        try:
            sg = ports.catalog().music_suggest(job, f)
        except (OSError, ValueError, SystemExit, subprocess.SubprocessError) as exc:
            raise HTTPException(status_code=409, detail=f"Không phân tích được bài này: {exc}") from exc
        return {"name": name, "job": job, "total_s": sg.total_s, "from_s": sg.from_s, "length_s": sg.length_s,
                "reason": sg.reason, "label": sg.label(), "needed_s": ports.catalog().music_needed_length(job)}

    @r.get("/music/file/{name}", dependencies=g)
    def get_music_file(name: str):
        from libs.contracts.music_library import library_dir
        f = safe_file(library_dir(), name)
        return FileResponse(f, media_type=MEDIA_TYPES.get(f.suffix.lower()), headers=FILE_HEADERS)
