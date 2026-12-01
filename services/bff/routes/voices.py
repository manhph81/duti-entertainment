"""Kho giọng (TTS voices).

Endpoints moved word for word from services/bff/api.py router() (PLAN G3.3); api.router() registers them in this order."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from libs.contracts.tasks import KOKORO_VOICES, tts_dir, VOICE_RE
from services.bff import api
from services.bff.api import FILE_HEADERS, SAMPLE_RE, set_tts, TtsVoice, voices
from services.bff.routes import Ctx


def register(r: APIRouter, c: Ctx) -> None:
    g, runner = c.g, c.runner

    @r.get("/voices", dependencies=g)
    def get_voices() -> dict:
        return voices(runner.cfg)

    @r.get("/voices/sample/{name}", dependencies=g)
    def get_voice_sample(name: str):
        if not SAMPLE_RE.match(name):
            raise HTTPException(status_code=400, detail="Tên file không hợp lệ")
        f = tts_dir() / name                                       # no "/" possible: SAMPLE_RE (Vietnamese names ≠ PATH_RE)
        if not f.is_file():
            raise HTTPException(status_code=404)
        return FileResponse(f, media_type="audio/wav", headers=FILE_HEADERS)

    @r.put("/config/tts", dependencies=g)
    def put_tts(body: TtsVoice) -> dict:
        """Dùng giọng này: config/studio.yaml tts.voice (+ provider). Applies to the next TTS run (new jobs, or
        làm lại giọng); voices already made stay as they are."""
        voice = body.voice.strip()
        if not VOICE_RE.match(voice):
            raise HTTPException(status_code=400, detail="Tên giọng không hợp lệ")
        if body.provider == "kokoro":                                # the English voice (ADR-0049): tts.en.voice only
            if voice not in KOKORO_VOICES:
                raise HTTPException(status_code=400, detail=f"Giọng Kokoro: {', '.join(KOKORO_VOICES)}")
            tts = set_tts(api.CONFIG_FILE, None, voice, section="en")
            cur = runner.cfg.setdefault("tts", {})
            cur["en"] = {**(cur.get("en") or {}), "voice": tts["en"]["voice"]}
            return {"tts": cur}
        tts = set_tts(api.CONFIG_FILE, body.provider, voice)
        runner.cfg.setdefault("tts", {}).update({k: tts[k] for k in ("provider", "voice") if k in tts})
        return {"tts": runner.cfg["tts"]}
