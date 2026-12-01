"""Làm hoạt hình 2D (docs/ANIMATION-PLAN.md A6 · A7): characters from design sheets, a cartoon episode's lines, its page.

Endpoints of AI-film-studio gateway/api.py (038b4f4, EP-108…117); api.router() registers them. The puppets, sheets and
episode edits are media's (ports.media(), ADR-0018); the PROMPT folder and the backgrounds: libs/contracts/animation.py.
"""

from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from libs.common import ports
from libs.contracts import animation as A
from libs.contracts import pipeline as jobcli
from libs.contracts.tasks import VOICE_RE
from pydantic import BaseModel, Field

from libs.platform import artifacts, capabilities, local_config
from libs.platform.platform import browse_roots, local_path
from services.bff.api import (ANIM_PAGE_CSP, AnimCard, AnimLines, FILE_HEADERS, JOB_RE, MEDIA_TYPES, PUPPET_RE, PuppetAnswer, PuppetEdit,
                              anim_overview, anim_sheet, require_capability, safe_file)
from services.bff.routes import Ctx

SHEET_EXT = {".jpg", ".jpeg", ".png", ".webp"}            # what the PROMPT folder lists (api.SHEET_RE)
DIRS_MAX = 500


class PromptDirBody(BaseModel):
    path: str = Field(min_length=1, max_length=1000)


def _folder(raw: str):
    """A folder typed / picked in the app → this machine's path; absolute, existing, a folder — else 400."""
    s = raw.strip()
    if "\x00" in s:
        raise HTTPException(status_code=400, detail="Đường dẫn không hợp lệ")
    p = local_path(s)
    if not p.is_absolute():
        raise HTTPException(status_code=400, detail="Cần đường dẫn đầy đủ (bắt đầu bằng / hoặc C:\\)")
    try:
        p = p.resolve()
        ok = p.is_dir()
    except (OSError, RuntimeError):
        ok = False
    if not ok:
        raise HTTPException(status_code=400, detail="Không có thư mục này trên máy")
    return p


def register(r: APIRouter, c: Ctx) -> None:
    g, store, runner, tasks, not_busy, runner_waits = c.g, c.store, c.runner, c.tasks, c.not_busy, c.runner_waits

    @r.get("/anim", dependencies=g)
    def get_anim() -> dict:
        return anim_overview(tasks, store, runner.cfg)

    # ---- thư mục PROMPT chọn trên app (ADR-0035): only on this machine (ops.machine), never a file name or content
    def _prompt_dir_view() -> dict:
        source, raw = A.prompt_dir_setting()
        folder = A.prompt_dir()
        return {"path": str(folder) if folder else None, "source": source,
                "editable": capabilities.enabled("ops.machine") and source != "env"}

    @r.get("/anim/prompt-dir", dependencies=g)
    def get_anim_prompt_dir() -> dict:
        return _prompt_dir_view()

    @r.put("/anim/prompt-dir", dependencies=g)
    def put_anim_prompt_dir(body: PromptDirBody) -> dict:
        require_capability("ops.machine")
        if A.prompt_dir_setting()[0] == "env":
            raise HTTPException(status_code=409, detail="Đang dùng STUDIO_PROMPT_DIR trong .env — xoá dòng đó để chọn trên app")
        folder = _folder(body.path)
        local_config.set_value("anim", "prompt_dir", str(folder))
        return _prompt_dir_view()

    @r.delete("/anim/prompt-dir", dependencies=g)
    def delete_anim_prompt_dir() -> dict:
        require_capability("ops.machine")
        local_config.set_value("anim", "prompt_dir", None)
        return _prompt_dir_view()

    @r.get("/fs/dirs", dependencies=g)
    def get_fs_dirs(path: str = "") -> dict:
        """The app's folder picker: the sub-folder NAMES of one folder + how many images it holds (no file names)."""
        require_capability("ops.machine")
        if not path.strip():
            return {"path": None, "parent": None, "dirs": browse_roots(), "images": 0}
        folder = _folder(path)
        try:
            entries = list(folder.iterdir())
        except OSError as exc:
            raise HTTPException(status_code=403, detail="Không mở được thư mục này") from exc
        dirs, images = [], 0
        for p in entries:
            try:
                if p.name.startswith("."):
                    continue
                if p.is_dir():
                    dirs.append({"name": p.name, "path": str(p)})
                elif p.suffix.lower() in SHEET_EXT:
                    images += 1
            except OSError:
                continue
        dirs.sort(key=lambda d: d["name"].lower())
        return {"path": str(folder), "parent": str(folder.parent) if folder.parent != folder else None,
                "dirs": dirs[:DIRS_MAX], "more": max(0, len(dirs) - DIRS_MAX), "images": images}

    @r.get("/anim/sheet/{name}", dependencies=g)
    def get_anim_sheet(name: str):
        f = anim_sheet(name)
        return FileResponse(f, headers={"Cache-Control": "max-age=3600", **FILE_HEADERS})

    @r.get("/anim/sheet/{name}/prompt", dependencies=g)
    def get_anim_sheet_prompt(name: str, note: str = "") -> dict:
        """Engine Agent chat: the task to paste into the agent's chat (the agent reads the sheet itself)."""
        f = anim_sheet(name)
        return {"sheet": name, "prompt": ports.media().puppet_make_prompt(f, " ".join(note.split())[:300])}

    @r.post("/anim/sheet/{name}/answer", dependencies=g)
    def post_anim_sheet_answer(name: str, body: PuppetAnswer) -> dict:
        """The agent's answer (2 FILE blocks) pasted back → a draft puppet, cleaned + checked + previews."""
        f = anim_sheet(name)
        try:
            return ports.media().puppet_make_apply(body.text, f, force=body.force)
        except (A.MakeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @r.get("/anim/puppet/{pid}/image/{which}", dependencies=g)
    def get_anim_puppet_image(pid: str, which: str):
        if not re.fullmatch(PUPPET_RE, pid) or which not in ("preview", "compare", "avatar"):
            raise HTTPException(status_code=404)
        f = ports.media().puppet_dir(pid) / f"{which}.png"
        if not f.is_file():
            raise HTTPException(status_code=404, detail="Chưa có ảnh này")
        return FileResponse(f, media_type="image/png", headers={"Cache-Control": "no-cache", **FILE_HEADERS})

    @r.put("/anim/puppet/{pid}", dependencies=g)
    def put_anim_puppet(pid: str, body: PuppetEdit) -> dict:
        """Giọng + duyệt một nhân vật rối (a draft only plays in a film once approved)."""
        media = ports.media()
        if not re.fullmatch(PUPPET_RE, pid) or not (media.puppet_dir(pid) / "puppet.json").is_file():
            raise HTTPException(status_code=404, detail=f"Không có nhân vật {pid}")
        voice = " ".join((body.voice or "").split()) or None
        if voice and not VOICE_RE.match(voice):
            raise HTTPException(status_code=400, detail="Tên giọng không hợp lệ")
        try:
            if body.voice_en is not None:                          # giọng tiếng Anh (Kokoro, ADR-0062)
                media.puppet_set_voice(pid, None, body.voice_en)
            if body.approve:
                return {**media.puppet_make_approve(pid, voice), "voice_en": media.puppet_load(pid)[0].get("voice_en")}
            return media.puppet_set_voice(pid, voice)
        except (A.MakeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @r.get("/anim/background/{bg}", dependencies=g)
    def get_anim_background(bg: str):
        f = A.BACKGROUNDS / f"{bg}.svg"
        if not re.fullmatch(PUPPET_RE, bg) or not f.is_file():
            raise HTTPException(status_code=404)
        return FileResponse(f, media_type="image/svg+xml", headers={"Cache-Control": "max-age=3600", **FILE_HEADERS})

    def anim_job(job_id: str) -> str:
        if not JOB_RE.match(job_id) or not artifacts.store().exists(job_id, "brief.json"):
            raise HTTPException(status_code=404, detail=f"Không thấy job {job_id}")
        if jobcli.pipeline_name(job_id) != "animation":
            raise HTTPException(status_code=400, detail=f"Job #{job_id} không phải job hoạt hình")
        return job_id

    @r.get("/anim/jobs/{job_id}", dependencies=g)
    def get_anim_job(job_id: str) -> dict:
        try:
            ep = ports.media().anim_episode(anim_job(job_id))
        except A.EditError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        row = store.get(job_id)
        ep["state"] = (row or {}).get("state")
        ep["tasks"] = [{"id": t["id"], "kind": t["kind"], "title": t["title"], "state": t["state"]}
                       for t in (tasks.active() if tasks else []) if t.get("job_id") == job_id]
        return ep

    @r.put("/anim/jobs/{job_id}/lines", dependencies=g)
    def put_anim_lines(job_id: str, body: AnimLines) -> dict:
        """A7: change lines (speaker, words, face, arms, move) → both files, the next steps "chưa làm", page rebuilt
        at once when every voice is still there."""
        anim_job(job_id)
        edits = [x.model_dump(exclude_none=True) for x in body.lines]   # a field not sent stays; action "" = no move
        with runner.exclusive():
            not_busy(job_id)
            try:
                rep = ports.media().anim_save_lines(job_id, edits, by="UI")
            except (A.EditError, ValueError) as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        if rep["changed"]:
            runner_waits(job_id)
        return rep

    @r.put("/anim/jobs/{job_id}/card", dependencies=g)
    def put_anim_card(job_id: str, body: AnimCard) -> dict:
        """ADR-0053 K2: đổi / bỏ ảnh of one card at the scene plan — another free Commons picture, no card, or a line of
        text; like a line edit: the steps after it "chưa làm", the page rebuilt at once when every voice is there."""
        anim_job(job_id)
        with runner.exclusive():
            not_busy(job_id)
            try:
                rep = ports.media().anim_edit_card(job_id, body.model_dump(exclude_none=True), by="UI")
            except (A.EditError, ValueError) as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        runner_waits(job_id)
        return rep

    @r.get("/anim/jobs/{job_id}/page/{path:path}", dependencies=g)
    def get_anim_page(job_id: str, path: str):
        """build/anim/ of a cartoon job: the page (its own scripts may run, nothing else) + its media / fonts / GSAP."""
        f = safe_file(artifacts.store().local_path(anim_job(job_id), "build/anim"), path)    # a real file to serve (ADR-0021)
        if f.suffix.lower() == ".html":
            return FileResponse(f, media_type="text/html", headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff",
                                                                    "Content-Security-Policy": ANIM_PAGE_CSP})
        if f.suffix.lower() not in (".js", ".wav", ".mp3", ".woff2", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".mp4"):
            raise HTTPException(status_code=404)
        return FileResponse(f, media_type=MEDIA_TYPES.get(f.suffix.lower()), headers={"Cache-Control": "no-cache", **FILE_HEADERS})
