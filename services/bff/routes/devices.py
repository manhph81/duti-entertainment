"""Phones paired with the studio (PLAN U4): pairing by QR / code, device token, Expo push registration.

  POST   /api/devices/pair        owner (guard, not a phone) → a single-use code + deep link + QR (10 min)
  POST   /api/devices/claim       the phone, no session yet: code → device token (shown ONCE); throttled
  GET    /api/devices             owner: paired phones (never a token)
  DELETE /api/devices/{id}        owner: unpair (the token stops working at once, notify stops pushing there)
  PUT    /api/device/push     the phone: its Expo push token → notify
  DELETE /api/device             the phone unpairs itself
  POST   /api/devices/test-push   owner: one test notification to every phone
  POST   /api/device/web-session  the phone (Bearer): a 60 s single-use ticket → GET /remote/device sets the
                                  studio_device cookie in its WebView (ADR-0045: game, episode preview)

The phone then calls every /api endpoint with `Authorization: Bearer <token>` (api.make_guard). The deep link
`duti://pair?u=<gateway>&c=<code>` opens the app from the phone's own camera, so the app needs no camera library.
"""

from __future__ import annotations

import time
from collections import deque
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from libs.common import ports
from services.bff import repo
from services.bff.api import bearer, web_next_ok
from services.bff.routes import Ctx

CLAIM_FAILS = 10                 # wrong codes allowed per window, all callers together, before claims are refused
CLAIM_WINDOW_S = 600


class PairBody(BaseModel):
    gateway: str | None = Field(default=None, max_length=300)


class ClaimBody(BaseModel):
    code: str = Field(min_length=4, max_length=40)
    name: str = Field(default="", max_length=60)
    platform: str = Field(default="other", max_length=20)


class PushBody(BaseModel):
    token: str = Field(min_length=10, max_length=250)


class WebSessionBody(BaseModel):
    next: str = Field(min_length=1, max_length=300)


def _qr_svg(text: str) -> str | None:
    """SVG of a QR code, or None when segno is not installed (the screen then shows the code to type)."""
    try:
        import segno
    except ImportError:
        return None
    return segno.make(text, error="m").svg_inline(scale=6, border=2, dark="#0f172a", light="#ffffff")


def register(r: APIRouter, c: Ctx) -> None:
    g = c.g
    fails: deque[float] = deque()

    def owner_only(request: Request) -> None:
        if getattr(request.state, "device", None):
            raise HTTPException(status_code=403, detail="Thao tác này làm trên máy studio / trang web, không làm từ điện thoại đã ghép")

    def device_of(request: Request) -> dict:
        dev = getattr(request.state, "device", None)
        if not dev:
            raise HTTPException(status_code=400, detail="Chỉ app trên điện thoại đã ghép gọi được")
        return dev

    @r.post("/devices/pair", dependencies=g)
    def pair(body: PairBody, request: Request) -> dict:
        owner_only(request)
        from services.bff import remote
        if not remote.enabled():                         # ADR-0010: pairing only once remote login is set up
            raise HTTPException(status_code=409, detail=f"Ghép điện thoại cần đăng nhập từ xa: đặt STUDIO_REMOTE_PASSWORD "
                                                        f"(≥ {remote.MIN_LEN} ký tự) trong .env rồi khởi động lại")
        base = (body.gateway or str(request.base_url)).strip().rstrip("/")
        if not base.startswith(("http://", "https://")):
            raise HTTPException(status_code=400, detail="Địa chỉ studio phải bắt đầu bằng http:// hoặc https://")
        p = repo.start_pairing(by="owner")
        link = f"duti://pair?u={quote(base, safe='')}&c={p['code']}"
        return {**p, "gateway": base, "link": link, "qr_svg": _qr_svg(link)}

    @r.post("/devices/claim")
    def claim(body: ClaimBody) -> dict:
        now = time.time()
        while fails and now - fails[0] > CLAIM_WINDOW_S:
            fails.popleft()
        if len(fails) >= CLAIM_FAILS:
            raise HTTPException(status_code=429, detail="Nhập sai mã quá nhiều lần — đợi 10 phút rồi tạo mã mới")
        got = repo.claim(body.code, body.name, body.platform.lower())
        if got is None:
            fails.append(now)
            raise HTTPException(status_code=400, detail="Mã ghép sai, đã dùng hoặc đã hết hạn (10 phút) — tạo mã mới trên máy studio")
        device, token = got
        return {"device": device, "token": token}

    @r.get("/devices", dependencies=g)
    def list_devices() -> dict:
        return {"devices": repo.devices()}

    @r.delete("/device", dependencies=g)
    def unpair_me(request: Request) -> dict:
        dev = device_of(request)
        repo.revoke(dev["id"])
        ports.notify().app_forget(dev["id"])
        return {"ok": True}

    @r.put("/device/push", dependencies=g)
    def push_token(body: PushBody, request: Request) -> dict:
        dev = device_of(request)
        if not ports.notify().app_register(dev["id"], body.token.strip(), dev.get("platform") or "other"):
            raise HTTPException(status_code=400, detail="Push token không hợp lệ (cần ExponentPushToken[…])")
        repo.set_push(dev["id"], True)
        return {"ok": True}

    @r.post("/device/web-session", dependencies=g)
    def web_session(body: WebSessionBody, request: Request) -> dict:
        """A 60 s single-use ticket for the phone's WebView (ADR-0045): the WebView opens `url`, gets the studio_device
        cookie and lands on `next` (game page / an episode's page). Only with the Bearer token, never from a cookie."""
        dev = device_of(request)
        if bearer(request) is None:
            raise HTTPException(status_code=403, detail="Chỉ app trên điện thoại (token thiết bị) xin được vé WebView")
        if not web_next_ok(body.next):
            raise HTTPException(status_code=400, detail="Trang không được mở trong WebView")
        ticket = repo.start_ticket(dev["id"], body.next)
        return {"url": f"/remote/device?t={ticket}", "expires_in": repo.TICKET_TTL_S}

    @r.post("/devices/test-push", dependencies=g)
    def test_push(request: Request) -> dict:
        owner_only(request)
        sent = ports.notify().app_push("Duti Studio", "Thông báo thử — điện thoại đã nhận được push.", {"url": "/system"})
        return {"sent": sent}

    @r.delete("/devices/{device_id}", dependencies=g)
    def unpair(device_id: str, request: Request) -> dict:
        owner_only(request)
        if not repo.revoke(device_id):
            raise HTTPException(status_code=404, detail="Không thấy thiết bị")
        ports.notify().app_forget(device_id)
        return {"ok": True}
