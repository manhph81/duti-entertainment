"""Đăng bài (docs/PUBLISH-PLAN.md): accounts, guide site, connect, playlists, check, schedule, refresh, music licence.

Endpoints moved word for word from services/bff/api.py router() (PLAN G3.3); api.router() registers them in this order."""

from __future__ import annotations

import io
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse

from libs.common import ports
from libs.contracts import routes
from services.bff import api
from services.bff.api import FILE_HEADERS, MusicLicence, PostCheck, PublishConnect, REFRESH_BUDGET_S, Reschedule, safe_file
from services.bff.routes import Ctx


def register(r: APIRouter, c: Ctx) -> None:
    g, job_or_404 = c.g, c.job_or_404

    # ---- đăng bài (docs/PUBLISH-PLAN.md §6). Posting itself is the background task "publish" (POST /api/tasks).
    @r.get("/publish/accounts", dependencies=g)
    def get_publish_accounts(channel: str = "") -> dict:
        """The studio's accounts, or (channel=<id>) that channel's own — a platform it has not connected falls back to the
        studio's account when posting (services/publish/connect.account_for)."""
        cid = publish_channel(channel)
        out = {"platforms": ports.publish().connect_overview(cid), "tiktok_mode": ports.publish().config()["tiktok"]["mode"], "channel": cid or None}
        if cid:
            out["studio"] = {p: {"connected": x["connected"], "account": x["account"]} for p, x in ports.publish().connect_overview().items()}
        return out

    def publish_channel(cid: str | None) -> str:
        """'' = the studio's accounts; else a channel that has a profile (drafts too: connect before the first video)."""
        from libs.contracts import channels
        if not cid:
            return ""
        try:
            if channels.path(cid).is_file():
                return cid
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        raise HTTPException(status_code=404, detail=f"Không có kênh {cid}")

    # Hướng dẫn tạo app đăng bài (docs/PUBLISH-SETUP.md) on the UI: the doc + what this machine still lacks. Names and
    # states only — no key / token from .env. The public address (VS Code → Ports, services/edge/public_url.py) is no secret: it is
    # shown on Trạng thái too, and TikTok's Redirect URI must be re-added each time it changes → give the real one.
    @r.get("/publish/guide", dependencies=g)
    def get_publish_guide() -> dict:
        doc = api.PROJECT_ROOT / "docs" / "PUBLISH-SETUP.md"
        base = ports.edge().public_url_get()
        return {"markdown": doc.read_text(encoding="utf-8") if doc.is_file() else "",
                "status": ports.publish().connect_overview(), "tiktok_mode": ports.publish().config()["tiktok"]["mode"],
                "public_url": base or None, "public_port": ports.edge().public_url_port(),
                "redirects": {"youtube": "http://127.0.0.1:<cổng trống> — studio tự mở, không cần khai",
                              "facebook": ports.publish().connect_redirect_uri("facebook"),
                              "tiktok": f"{base or 'https://<địa chỉ public>'}{routes.TIKTOK_PATH}"},
                "site_files": sorted(f.name for f in (api.PROJECT_ROOT / "site").glob("*") if f.is_file())}

    @r.get("/publish/guide/site.zip", dependencies=g)
    def get_publish_site_zip():
        """site/ (trang chủ, chính sách, điều khoản, xoá dữ liệu, icon) in one zip, to upload to GitHub Pages."""
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted((api.PROJECT_ROOT / "site").glob("*")):
                if f.is_file() and not f.name.startswith("."):
                    z.write(f, f.name)                       # at the root of the zip = the root of the repo
        return Response(buf.getvalue(), media_type="application/zip",
                        headers={"Content-Disposition": 'attachment; filename="ai-film-studio-site.zip"'})

    @r.get("/publish/guide/file/{name}", dependencies=g)
    def get_publish_site_file(name: str):
        f = safe_file(api.PROJECT_ROOT / "site", name)
        return FileResponse(f, headers={"Content-Disposition": f'attachment; filename="{f.name}"', **FILE_HEADERS})

    @r.post("/publish/connect/{platform}", dependencies=g)
    def post_publish_connect(platform: str, body: PublishConnect | None = None) -> dict:
        from libs.contracts import publishing
        from libs.contracts.publishing import PLATFORMS
        if platform not in PLATFORMS:
            raise HTTPException(status_code=404, detail=f"Không có nền tảng {platform}")
        body = body or PublishConnect()
        cid = publish_channel(body.channel)
        if body.page_id and (platform != "facebook" or not cid):
            raise HTTPException(status_code=400, detail="page_id chỉ dùng khi kết nối Facebook cho một kênh")
        try:
            return {**ports.publish().connect_start(platform, cid, body.page_id), "channel": cid or None}
        except publishing.OAuthError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @r.post("/publish/disconnect/{platform}", dependencies=g)
    def post_publish_disconnect(platform: str, channel: str = "") -> dict:
        from libs.contracts.publishing import PLATFORMS
        if platform not in PLATFORMS:
            raise HTTPException(status_code=404, detail=f"Không có nền tảng {platform}")
        cid = publish_channel(channel)
        revoked = ports.publish().disconnect(platform, cid)    # publish: one try, short timeouts (ADR-0026)
        return {"ok": True, "revoked": revoked, "channel": cid or None}

    @r.get("/publish/youtube/playlists", dependencies=g)
    def get_youtube_playlists(job: str = "") -> dict:
        """The YouTube channel's playlists, to pick one in the Đăng bài dialog (or create a new one when posting). job=<id>:
        of the account that job posts with (its channel's own YouTube account, else the studio's)."""
        from libs.contracts import publishing
        slot = ports.publish().connect_account_for(job_or_404(job), "youtube") if job else ""
        try:
            return ports.publish().youtube_playlists(slot)       # publish: the account of `slot`, short timeouts (ADR-0026)
        except publishing.PublishError as exc:
            raise HTTPException(status_code=502, detail=f"Không đọc được danh sách phát YouTube: {exc}") from exc

    def _post_view(job_id: str, body: PostCheck) -> dict:
        from libs.contracts import publishing
        from libs.contracts.drafts import DraftError
        try:
            plats = ports.publish().parse_platforms(body.to)
            res = ports.publish().preflight_check(job_id, plats, caption=body.caption, privacy=body.privacy, edits=body.edits,
                                  at=body.at or None, again=body.again, confirmed=body.confirmed)
        except (ValueError, DraftError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        for r_ in res["posts"].values():                     # the browser needs no absolute path of this machine
            if r_["post"]:
                r_["post"]["video"] = "final.mp4"
                if r_["post"].get("thumbnail_file"):
                    r_["post"]["thumbnail_file"] = Path(r_["post"]["thumbnail_file"]).name
            for step in r_["requests"]:
                if isinstance(step.get("body"), str) and step["body"].endswith("byte)"):
                    step["body"] = f"final.mp4 ({step['body'].rsplit('(', 1)[-1]}"
                elif isinstance(step.get("body"), str) and step["body"].endswith("(JPEG ≤ 2 MB)"):
                    step["body"] = f"{Path(step['body'].rsplit(' (', 1)[0]).name} (JPEG ≤ 2 MB)"
        cfg = ports.publish().config()
        accounts = {}                                         # the account each platform posts with (CHANNEL-PLAN P3)
        for p in publishing.LABEL:
            slot = ports.publish().connect_account_for(job_id, p)
            accounts[p] = {**ports.publish().connect_overview(slot)[p], "channel": slot or None}
        return {**res, "history": ports.publish().record_load(job_id)["posts"], "accounts": accounts,
                "defaults": {"platforms": cfg["platforms"], "caption": cfg["caption"], "privacy": cfg["privacy"],
                             "tiktok_mode": cfg["tiktok"]["mode"]}}

    @r.put("/jobs/{job_id}/music-licence", dependencies=g)
    def put_music_licence(job_id: str, body: MusicLicence) -> dict:
        """Nguồn nhạc nền (file có sẵn): AI tạo / tác giả + giấy phép → checklist của captions.md hết ô trống."""
        from libs.contracts import music_licence as licence
        from libs.contracts.drafts import DraftError
        job_or_404(job_id)
        try:
            return ports.media().music_licence_save(job_id, body.model_dump())
        except (licence.LicenceError, DraftError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @r.post("/jobs/{job_id}/post/check", dependencies=g)
    def post_check(job_id: str, body: PostCheck) -> dict:
        return _post_view(job_or_404(job_id), body)

    def _schedule_act(job_id: str, post_id: str, fn) -> dict:
        from libs.contracts import publishing
        from libs.contracts.drafts import DraftError
        job_or_404(job_id)
        if not re.fullmatch(r"p[0-9a-f]{8}", post_id):
            raise HTTPException(status_code=404, detail=f"Không có bài {post_id}")
        try:
            post = fn(ports.publish())                          # cancel / move: one call, the person waits (ADR-0026)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (publishing.ScheduleError, DraftError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except publishing.PublishError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {"post": post, "history": ports.publish().record_load(job_id)["posts"]}

    @r.post("/jobs/{job_id}/post/{post_id}/cancel", dependencies=g)
    def post_cancel(job_id: str, post_id: str) -> dict:
        return _schedule_act(job_id, post_id, lambda pub: pub.cancel_now(job_id, post_id))

    @r.post("/jobs/{job_id}/post/{post_id}/reschedule", dependencies=g)
    def post_reschedule(job_id: str, post_id: str, body: Reschedule) -> dict:
        return _schedule_act(job_id, post_id, lambda pub: pub.reschedule_now(job_id, post_id, body.at))

    @r.post("/jobs/{job_id}/post/refresh", dependencies=g)
    def post_refresh(job_id: str) -> dict:
        job_or_404(job_id)
        problems = ports.publish().refresh_all(job_id, REFRESH_BUDGET_S)   # the person waits: ≤ budget in all (ADR-0026)
        return {"history": ports.publish().record_load(job_id)["posts"], "problems": problems}
