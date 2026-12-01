"""Characters (Nhân vật): list, new / edit, pictures.

Endpoints moved word for word from services/bff/api.py router() (PLAN G3.3); api.router() registers them in this order."""

from __future__ import annotations

import re
import shutil
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from libs.contracts.tasks import IMAGE_EXT, VOICE_RE
from services.bff import api
from services.bff.api import _content_length, _free, _load, char_dir, CHAR_LOCKS, CharacterEdit, characters, check_character, FILE_HEADERS, MAX_IMAGE_MB, NewCharacter, safe_file, save_picture
from services.bff.routes import Ctx


def register(r: APIRouter, c: Ctx) -> None:
    g, tasks = c.g, c.tasks

    @r.get("/characters", dependencies=g)
    def get_characters() -> list[dict]:
        out = characters()
        active = [t for t in (tasks.active() if tasks else []) if t["kind"].startswith("char_")]
        for c in out:                                              # what runs for it now (UI shows it + locks buttons)
            c["tasks"] = [{"id": t["id"], "kind": t["kind"], "title": t["title"], "state": t["state"]}
                          for t in active if t["params"].get("character") == c["id"]]
        return out

    def char_busy(cid: str, what: str) -> None:
        for t in (tasks.active() if tasks else []):
            if t["kind"] in CHAR_LOCKS[what] and t["params"].get("character") == cid:
                raise HTTPException(status_code=409, detail=f"Đang chạy “{t['title']}” cho nhân vật này — đợi xong hoặc huỷ trước")

    @r.post("/characters", dependencies=g)
    def post_character(body: NewCharacter) -> dict:
        """New folder library/characters/<id>/ with character.json + prompt.txt (the preview prompt)."""
        d = api.PROJECT_ROOT / "library" / "characters" / body.id
        if d.exists():
            raise HTTPException(status_code=409, detail=f"Đã có nhân vật {body.id}")
        ch = {"name": body.name.strip(), "description": " ".join(body.description.split()), "seed": body.seed, "strength": 0}
        if body.identity.strip():
            ch["identity"] = " ".join(body.identity.split())
        check_character(ch)
        from libs.platform.env import save_json
        save_json(d / "character.json", ch)
        prompt = body.prompt.strip() or f"Portrait photo, vertical 9:16, soft natural light. {ch['description']}"
        (d / "prompt.txt").write_text(prompt + "\n", encoding="utf-8")
        return next(c for c in characters() if c["id"] == body.id)

    @r.put("/characters/{cid}", dependencies=g)
    def put_character_preset(cid: str, body: CharacterEdit) -> dict:
        d = char_dir(cid)
        char_busy(cid, "json")
        ch = _load(d / "character.json") or {}
        for k in ("name", "description", "identity"):
            v = getattr(body, k)
            if v is not None:
                v = " ".join(v.split())
                if v:
                    ch[k] = v
                else:
                    ch.pop(k, None)
        for k in ("seed", "strength", "lora_scale"):
            if getattr(body, k) is not None:
                ch[k] = getattr(body, k)
        if body.voice is not None:                                  # default voice of every job with this character
            v = " ".join(body.voice.split())
            if v and not VOICE_RE.match(v):
                raise HTTPException(status_code=400, detail="Tên giọng không hợp lệ")
            if v:
                ch["voice"] = v
            else:
                ch.pop("voice", None)
        if body.ref is not None:
            if body.ref == "":
                ch.pop("ref", None)
            elif "/" in body.ref or body.ref.startswith(".") or Path(body.ref).suffix.lower() not in IMAGE_EXT or not (d / body.ref).is_file():
                raise HTTPException(status_code=400, detail=f"Không thấy ảnh {body.ref} trong thư mục nhân vật")
            else:
                ch["ref"] = body.ref
        check_character(ch)
        from libs.platform.env import save_json
        save_json(d / "character.json", ch)
        if body.prompt is not None and body.prompt.strip():
            (d / "prompt.txt").write_text(body.prompt.strip() + "\n", encoding="utf-8")
        return next(c for c in characters() if c["id"] == cid)

    @r.put("/characters/{cid}/upload", dependencies=g)
    async def upload_character_picture(cid: str, request: Request, name: str = "image.png", to: str = "folder") -> dict:
        """Raw body image → the character folder (ref / sample candidates) or its dataset/."""
        d = char_dir(cid)
        if to not in ("folder", "dataset"):
            raise HTTPException(status_code=400, detail="to = folder | dataset")
        if to == "dataset":
            char_busy(cid, "dataset")
        limit = MAX_IMAGE_MB * 1024 * 1024
        if _content_length(request) > limit:
            raise HTTPException(status_code=413, detail=f"Ảnh lớn hơn {MAX_IMAGE_MB} MB")
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > limit:
                raise HTTPException(status_code=413, detail=f"Ảnh lớn hơn {MAX_IMAGE_MB} MB")
        f = save_picture(d / "dataset" if to == "dataset" else d, name, bytes(data))
        return {"name": f.name, "to": to}

    @r.delete("/characters/{cid}/file/{path:path}", dependencies=g)
    def delete_character_picture(cid: str, path: str) -> dict:
        """Not a hard delete: picture (+ its dataset caption) → <character>/.trash/."""
        d = char_dir(cid)
        parts = path.split("/")
        if len(parts) > 2 or (len(parts) == 2 and parts[0] != "dataset") or parts[-1].startswith(".") \
                or Path(parts[-1]).suffix.lower() not in IMAGE_EXT:
            raise HTTPException(status_code=400, detail="Chỉ xoá được ảnh trong thư mục nhân vật hoặc dataset/")
        f = safe_file(d, path)
        ch = _load(d / "character.json") or {}
        if len(parts) == 1 and ch.get("ref") == f.name:
            raise HTTPException(status_code=409, detail="Đây là ảnh ref đang dùng — chọn ref khác trước")
        if len(parts) == 2:
            char_busy(cid, "dataset")
        trash = d / ".trash"
        trash.mkdir(exist_ok=True)
        dst = _free(trash / f"{time.strftime('%Y%m%d-%H%M%S')}-{'dataset-' if len(parts) == 2 else ''}{f.name}")
        shutil.move(str(f), str(dst))
        if len(parts) == 2 and f.with_suffix(".txt").is_file():
            shutil.move(str(f.with_suffix(".txt")), str(dst.with_suffix(".txt")))
        return {"trashed": f".trash/{dst.name}"}

    @r.get("/characters/{cid}/file/{path:path}", dependencies=g)
    def get_character_file(cid: str, path: str):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", cid):
            raise HTTPException(status_code=404)
        return FileResponse(safe_file(api.PROJECT_ROOT / "library" / "characters" / cid, path), headers=FILE_HEADERS)
