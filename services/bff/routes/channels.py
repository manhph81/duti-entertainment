"""Channel profiles (hồ sơ kênh).

Endpoints moved word for word from services/bff/api.py router() (PLAN G3.3); api.router() registers them in this order."""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException

from libs.common import ports
from services.bff.api import _own_write, ChannelEdit, NewChannel, save_channel
from services.bff.routes import Ctx


def register(r: APIRouter, c: Ctx) -> None:
    g = c.g

    # ---- kênh (library/channels/<id>/channel.json, services/catalog/channel.py) ----
    @r.get("/channels", dependencies=g)
    def get_channels() -> dict:
        from libs.contracts import channels
        return {"default": channels.default_id(), "configured_default": channels.configured_default(), "dir": "library/channels",
                "template": channels.TEMPLATE, "channels": channels.list_all()}

    @r.post("/channels", dependencies=g)
    def post_channel(body: NewChannel) -> dict:
        from libs.contracts import channels
        f = channels.path(body.id)
        if f.exists():
            raise HTTPException(status_code=409, detail=f"Đã có kênh {body.id}")
        prof = {**json.loads(json.dumps(channels.TEMPLATE)), "name": body.name.strip()}   # sample content, draft:
        save_channel(body.id, prof)                             # applies to no job until the person saves it once
        return {"id": body.id, **channels.load(body.id)}

    @r.put("/channels/{cid}", dependencies=g)
    def put_channel(cid: str, body: ChannelEdit) -> dict:
        from libs.contracts import channels
        try:
            f = channels.path(cid)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not f.is_file():
            raise HTTPException(status_code=404, detail=f"Không có kênh {cid}")
        save_channel(cid, {**body.profile, "draft": False})     # saved from the form = reviewed → applies to jobs
        return {"id": cid, **channels.load(cid)}

    @r.put("/channels/{cid}/default", dependencies=g)
    def put_channel_default(cid: str) -> dict:
        """config channel.default = cid (a usable profile). Jobs without a channel of their own use it from their next step."""
        from libs.contracts import channels
        try:
            channels.path(cid)
            ports.catalog().channel_set_default(cid)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        _own_write(channels.CONFIG)
        return {"default": channels.default_id()}

    @r.get("/channels/{cid}/learnings", dependencies=g)
    def channel_learnings(cid: str) -> dict:
        """What this channel's posted videos taught (library/channels/<id>/learnings.md, newest first) — read by its prompts."""
        from libs.contracts import channels
        try:
            f = ports.catalog().learnings_path(cid)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not channels.path(cid).is_file():
            raise HTTPException(status_code=404, detail=f"Không có kênh {cid}")
        return {"file": f"library/channels/{cid}/learnings.md", "entries": ports.catalog().learnings_entries(cid=cid)[:20],
                "shared": len(ports.catalog().learnings_entries())}

    @r.get("/channels/{cid}/preview", dependencies=g)
    def channel_preview(cid: str) -> dict:
        """What each creative step's prompt receives from this channel (the same block Claude / local-ai get)."""
        from libs.contracts import channels
        try:
            prof = channels.load(cid)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not prof:
            raise HTTPException(status_code=404, detail=f"Không có kênh {cid}")
        return {st: ports.catalog().channel_block_for(prof, st) for st in channels.STAGES}
