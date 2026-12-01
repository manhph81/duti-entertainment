"""Tách beat + karaoke (docs/BEAT-PLAN.md, KARAOKE-PLAN.md).

Endpoints moved word for word from services/bff/api.py router() (PLAN G3.3); api.router() registers them in this order."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse

from libs.common import ports
from services.bff.api import _content_length, BEAT_FILES, BeatLibrary, BeatLink, BeatVersion, FILE_HEADERS, KaraokeSettings, LyricsBody, MEDIA_TYPES, TakeSinger
from services.bff.routes import Ctx


def register(r: APIRouter, c: Ctx) -> None:
    g, tasks = c.g, c.tasks

    # ---- Tách beat (docs/BEAT-PLAN.md · services/beat/beat.py). Downloading / separating = background tasks
    # beat_fetch / beat_split / beat_install (POST /api/tasks); these endpoints only add, list, serve, copy, delete.
    def beat_resources() -> list[str]:
        return [str(t.get("resource"))[5:] for t in (tasks.active() if tasks else []) if str(t.get("resource") or "").startswith("beat:")]

    def beat_busy() -> set[str]:
        """Songs being fetched / separated (scoring a take — "<id>#take<n>" — does not lock the song)."""
        return {r for r in beat_resources() if "#" not in r}

    def beat_scoring(bid: str) -> set[int]:
        return {int(r.split("#take", 1)[1]) for r in beat_resources() if r.startswith(f"{bid}#take") and r.split("#take", 1)[1].isdigit()}

    def beat_folder(bid: str) -> Path:
        from libs.contracts import beats
        try:
            return beats.folder(bid)
        except beats.BeatError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    def beat_idle(bid: str) -> None:
        if bid in beat_busy():
            raise HTTPException(status_code=409, detail="Bài này đang được tải / tách — chờ tác vụ xong")

    @r.get("/beat", dependencies=g)
    def get_beats() -> dict:
        busy = beat_busy()
        return {"status": ports.beat().beat_status(), "installing": "install" in busy,
                "items": [{**it, "busy": it["id"] in busy} for it in ports.beat().beat_items()]}

    @r.put("/beat/upload", dependencies=g)
    async def upload_beat(request: Request, name: str) -> dict:
        """Raw body like /music/upload: ?name=<file.mp3> → a new song of the tab (not separated yet)."""
        from libs.contracts import beats
        limit = beats.MAX_MB * 1024 * 1024
        if _content_length(request) > limit:
            raise HTTPException(status_code=413, detail=f"File lớn hơn {beats.MAX_MB} MB")
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > limit:
                raise HTTPException(status_code=413, detail=f"File lớn hơn {beats.MAX_MB} MB")
        try:
            return {**ports.beat().beat_add_file(Path(name).name, bytes(data)), "busy": False}
        except beats.BeatError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @r.post("/beat/youtube", dependencies=g)
    def post_beat_link(body: BeatLink) -> dict:
        """Only the video id of the link is kept (services/beat/beat_fetch.video_id); the mp3 comes with task beat_fetch."""
        from libs.contracts import beats
        try:
            it = ports.beat().beat_add_link(body.link)
        except beats.BeatError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {**it, "busy": it["id"] in beat_busy()}

    @r.get("/beat/{bid}/file/{which}", dependencies=g)
    def get_beat_file(bid: str, which: str, dl: int = 0, version: str = ""):
        from libs.contracts import beats
        d = beat_folder(bid)
        data = beats.read(bid)
        if version:                                        # one of the versions (each model separated with)
            f = (d / beats.VERSIONS / version / BEAT_FILES[which]
                 if version in (data.get("versions") or {}) and which in ("beat", "removed") else None)
        elif which == "source":
            f = beats.source_file(d, data)
        else:
            f = d / BEAT_FILES[which] if which in BEAT_FILES else None
        if not f or not f.is_file():
            raise HTTPException(status_code=404, detail="Chưa có file này")
        headers = {"Cache-Control": "no-cache", **FILE_HEADERS}
        if dl:
            tag = {"source": "goc", "beat": "beat", "beat_wav": "beat", "removed": "da-bo", "video": "video-goc",
                   "karaoke": "karaoke", "karaoke_audio": "karaoke"}[which]
            headers["Content-Disposition"] = f'attachment; filename="{beats.slug(data["title"])}-{tag}{f.suffix}"'
        return FileResponse(f, media_type=MEDIA_TYPES.get(f.suffix.lower()), headers=headers)

    @r.post("/beat/{bid}/version", dependencies=g)
    def post_beat_version(bid: str, body: BeatVersion) -> dict:
        """Use another version (already separated with that model) as the beat: beat files + karaoke video rebuilt
        (seconds, no separation)."""
        from libs.contracts import beats
        beat_folder(bid)
        beat_idle(bid)
        try:
            return {**ports.beat().beat_choose_version(bid, body.model), "busy": False}
        except beats.BeatError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @r.post("/beat/{bid}/library", dependencies=g)
    def post_beat_library(bid: str, body: BeatLibrary) -> dict:
        from libs.contracts import beats
        beat_folder(bid)
        beat_idle(bid)
        try:
            return {"name": ports.beat().beat_to_library(bid, body.note)}
        except beats.BeatError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @r.delete("/beat/{bid}", dependencies=g)
    def delete_beat(bid: str) -> dict:
        beat_folder(bid)
        beat_idle(bid)
        if beat_scoring(bid):
            raise HTTPException(status_code=409, detail="Đang chấm điểm một lần hát của bài này — chờ xong rồi xoá")
        return {"trashed": ports.beat().beat_delete(bid)}

    # ---- karaoke (docs/KARAOKE-PLAN.md): recordings of a song + their score. Scoring = task beat_score.
    @r.get("/beat-history", dependencies=g)
    def get_beat_history(day_from: str = "", day_to: str = "", singer: str = "") -> dict:
        """Every take of every song between two days (YYYY-MM-DD) / by one singer, + average score per singer."""
        from libs.contracts import beats
        try:
            return ports.beat().beat_history(day_from, day_to, singer[:80])
        except beats.BeatError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @r.put("/beat/{bid}/takes/{n}/singer", dependencies=g)
    def put_take_singer(bid: str, n: int, body: TakeSinger) -> dict:
        from libs.contracts import beats
        beat_folder(bid)
        try:
            return ports.beat().beat_set_singer(bid, n, body.singer)
        except beats.BeatError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @r.get("/beat/{bid}/takes", dependencies=g)
    def get_takes(bid: str) -> dict:
        d = beat_folder(bid)
        scoring = beat_scoring(bid)
        return {"item": {**ports.beat().beat_item(d), "busy": bid in beat_busy()},
                "takes": [{**t, "scoring": t["n"] in scoring} for t in reversed(ports.beat().beat_takes(d))]}

    @r.put("/beat/{bid}/takes", dependencies=g)
    async def put_take(bid: str, request: Request, name: str = "take.webm", start: float = 0.0, singer: str = "") -> dict:
        """Raw body (the browser's MediaRecorder blob, or a file): ?name=take.webm&start=<second of the song>&singer=<who>."""
        from libs.contracts import beats
        beat_folder(bid)
        limit = beats.MAX_TAKE_MB * 1024 * 1024
        if _content_length(request) > limit:
            raise HTTPException(status_code=413, detail=f"Bản thu lớn hơn {beats.MAX_TAKE_MB} MB")
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > limit:
                raise HTTPException(status_code=413, detail=f"Bản thu lớn hơn {beats.MAX_TAKE_MB} MB")
        try:
            return ports.beat().beat_add_take(bid, Path(name).name, bytes(data), start, singer=singer[:80])
        except beats.BeatError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @r.put("/beat/{bid}/karaoke", dependencies=g)
    def put_karaoke(bid: str, body: KaraokeSettings) -> dict:
        """Score the pitch of this song or not (rap / spoken: rhythm + completeness only). Applies to the next scoring."""
        beat_folder(bid)
        return ports.beat().beat_set_pitch_scored(bid, body.pitch)

    @r.get("/beat/{bid}/lyrics", dependencies=g)
    def get_lyrics(bid: str) -> dict:
        d = beat_folder(bid)
        ly = ports.beat().beat_lyrics(d)
        lines, frm = ports.beat().beat_lyrics_text(d)                       # yours, else the lyrics in the YouTube description
        return {"lyrics": ly, "text": "\n".join(lines) if lines else "", "text_from": frm,
                "lrc": ports.beat().lyrics_to_lrc(ly["lines"]) if ly else "", "making": any(r == f"{bid}#lyrics" for r in beat_resources())}

    @r.put("/beat/{bid}/lyrics", dependencies=g)
    def put_lyrics(bid: str, body: LyricsBody) -> dict:
        from libs.contracts import beats
        beat_folder(bid)
        try:
            return ports.beat().beat_save_lyrics(bid, lrc=body.lrc, text=body.text, offset_s=body.offset_s)
        except beats.BeatError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @r.get("/beat/{bid}/lyrics.lrc", dependencies=g)
    def get_lyrics_lrc(bid: str):
        from libs.contracts import beats
        d = beat_folder(bid)
        ly = ports.beat().beat_lyrics(d)
        if not ly:
            raise HTTPException(status_code=404, detail="Chưa có lời")
        title = beats.read(bid)["title"]
        return PlainTextResponse(ports.beat().lyrics_to_lrc(ly["lines"], title), headers={
            "Content-Disposition": f'attachment; filename="{beats.slug(title)}.lrc"', "Cache-Control": "no-cache", **FILE_HEADERS})

    @r.get("/beat/{bid}/takes/{n}/{which}", dependencies=g)
    def get_take_file(bid: str, n: int, which: str, dl: int = 0):
        from libs.contracts import beats
        d = beat_folder(bid)
        t = next((x for x in ports.beat().beat_takes(d) if x["n"] == n), None)
        if not t or which not in ("take", "mix"):
            raise HTTPException(status_code=404, detail="Không có file này")
        f = d / "takes" / (t["file"] if which == "take" else f"{n}.mix.mp3")
        if not f.is_file():
            raise HTTPException(status_code=404, detail="Chưa có file này")
        headers = {"Cache-Control": "no-cache", **FILE_HEADERS}
        if dl:
            headers["Content-Disposition"] = f'attachment; filename="{beats.slug(beats.read(bid)["title"])}-lan-{n}{f.suffix}"'
        return FileResponse(f, media_type=MEDIA_TYPES.get(f.suffix.lower()), headers=headers)

    @r.delete("/beat/{bid}/takes/{n}", dependencies=g)
    def delete_take(bid: str, n: int) -> dict:
        from libs.contracts import beats
        beat_folder(bid)
        if n in beat_scoring(bid):
            raise HTTPException(status_code=409, detail="Lần hát này đang được chấm — chờ xong rồi xoá")
        try:
            return {"trashed": ports.beat().beat_delete_take(bid, n)}
        except beats.BeatError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
