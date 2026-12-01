"""Jobs: list / detail / files, create, act, settings, delete; steps (edit / versions / restore) and releases.

Endpoints moved word for word from services/bff/api.py router() (PLAN G3.3); api.router() registers them in this order."""

from __future__ import annotations

import re
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from libs.common import ports
from libs.contracts.commands import Command
from libs.contracts.tasks import KOKORO_VOICE_RE, VOICE_RE
from libs.platform.platform import data_dir
from services.bff import agent_policy, api
from services.bff.api import _load, act, AutoMode, channel_id, CHANNEL_RE, delete_job, DubMusic, FILE_HEADERS, job_card, job_detail, JOB_RE, JobAction, JobChannel, JobCharacter, list_jobs, MEDIA_TYPES, music_file, MusicLyricStyleEdit, MusicLyricWordsEdit, NewJob, safe_file, StepEdit, TABS
from services.bff.routes import Ctx
from libs.platform import artifacts
from libs.contracts import dub, kids, publish_auto, releases
from libs.contracts import series as series_c


def _check_publish_auto(pa) -> None:
    """Tự đăng (ADR-0036): known platforms, the privacy values the platforms have, a time the Đăng bài dialog accepts."""
    from libs.contracts.drafts import DraftError
    from libs.contracts.publishing import TIKTOK_PRIVACY, YOUTUBE_PRIVACY
    bad = set(pa.platforms) - set(publish_auto.PLATFORMS)
    if bad:
        raise HTTPException(status_code=400, detail=f"Nền tảng không hợp lệ: {', '.join(sorted(bad))}")
    allowed = {"youtube": YOUTUBE_PRIVACY, "tiktok": TIKTOK_PRIVACY}
    for plat, val in pa.privacy.items():
        if plat not in allowed or (val and val not in allowed[plat]):
            raise HTTPException(status_code=400, detail=f"Quyền xem {plat} không hợp lệ: {val!r}")
    if pa.at:
        try:
            ports.publish().parse_at(pa.at)
        except (DraftError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


def register(r: APIRouter, c: Ctx) -> None:
    g, job_or_404, not_busy, owner, runner, runner_waits, store, tasks = c.g, c.job_or_404, c.not_busy, c.owner, c.runner, c.runner_waits, c.store, c.tasks

    @r.get("/jobs", dependencies=g)
    def get_jobs(view: str = "", q: str = "", page: int = 1, size: int = 50, series: str = "", channel: str = "") -> dict:
        if view and view not in (*TABS, "all"):
            raise HTTPException(status_code=400, detail=f"view phải là một trong: all, {', '.join(TABS)}")
        if series and not re.fullmatch(r"S[0-9]{2,3}", series):
            raise HTTPException(status_code=400, detail="series dạng S01")
        if channel and not re.fullmatch(CHANNEL_RE, channel):
            raise HTTPException(status_code=400, detail="Mã kênh không hợp lệ")
        return list_jobs(store, view, q, page, size, series, channel)

    @r.get("/jobs/{job_id}", dependencies=g)
    def get_job(job_id: str) -> dict:
        if not JOB_RE.match(job_id) or not (data_dir() / job_id).is_dir():
            raise HTTPException(status_code=404, detail=f"Không thấy job {job_id}")
        d = job_detail(store, job_id, plan=lambda st: runner.engine_for(job_id, st))
        # background tasks of this job (assets / render…): the drawer keeps reloading until they end, even for a done job
        d["tasks"] = [{"id": t["id"], "kind": t["kind"], "title": t["title"], "state": t["state"]}
                      for t in (tasks.active() if tasks else []) if t.get("job_id") == job_id]
        d["queue"] = runner.queue_info(job_id) if hasattr(runner, "queue_info") else None   # queued: next step + what it waits for
        return d

    @r.get("/jobs/{job_id}/file/{path:path}", dependencies=g)
    def get_job_file(job_id: str, path: str):
        if not JOB_RE.match(job_id):
            raise HTTPException(status_code=404)
        f = safe_file(data_dir() / job_id, path)
        # no-cache: the browser asks again each time (304 when unchanged) — pictures / voices / video are redone in place
        return FileResponse(f, media_type=MEDIA_TYPES.get(f.suffix.lower()), headers={"Cache-Control": "no-cache", **FILE_HEADERS})

    @r.get("/jobs/{job_id}/trace", dependencies=g)
    def get_job_trace(job_id: str, days: int | None = None) -> dict:
        """Time / model calls / tokens / cost per stage from the job's trace (ADR-0031) — read by the MCP server (ADR-0051)."""
        return ports.orchestrator().trace_summary(job_or_404(job_id), max(1, min(days, 90)) if days else None)

    def _dub_check(body: NewJob) -> dict | None:
        """story-dub: {story, brief} checked before a job exists (400 on a bad story / link / song / option); else None.
        The other pipelines: no story / dub sent."""
        if body.pipeline != dub.PIPELINE:
            if body.story or body.dub:
                raise HTTPException(status_code=400, detail="Truyện + video nền chỉ dùng cho Lồng tiếng truyện (pipeline story-dub)")
            return None
        if body.dub is None:
            raise HTTPException(status_code=400, detail="Lồng tiếng truyện cần video nền: link YouTube hoặc một bài Tách beat")
        other = [n for n, v in (("kiểu video", body.mode), ("sườn kịch bản", body.outline), ("nhân vật", body.character or body.cast),
                                ("nhạc", body.music or body.music_track)) if v]
        if other:
            raise HTTPException(status_code=400, detail=f"Lồng tiếng truyện không dùng: {', '.join(other)} (nhạc nền là tiếng của video)")
        d = body.dub
        try:
            story = dub.clean_story(body.story)
            block = dub.dub_block(d.link, d.beat_id, d.licence, start_s=d.start_s, end_s=d.end_s, fit_mode=d.fit_mode,
                                  music_db=d.music_db, subtitles=d.subtitles, music=d.music, music_track=d.music_track)
        except dub.StoryError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if d.beat_id:
            from libs.contracts import beats                      # read side (ADR-0018)
            try:
                data = beats.read(d.beat_id)
            except (beats.BeatError, OSError, ValueError) as exc:
                raise HTTPException(status_code=400, detail=f"Không thấy bài {d.beat_id} ở tab Tách beat") from exc
            if not (beats.folder(d.beat_id) / "video.mp4").is_file() and (data.get("source") or {}).get("kind") != "youtube":
                raise HTTPException(status_code=400, detail="Bài Tách beat này không có video (tải lên từ file) — chọn bài YouTube")
        if block.get("music_track"):
            music_file(block["music_track"])                      # 400 / 404: a track of the library
        if body.publish_auto and not dub.may_post({"pipeline": dub.PIPELINE, "dub": block}):
            raise HTTPException(status_code=400, detail="Video nguồn “chỉ dùng riêng” không được đăng — bỏ ô Tự đăng hoặc chọn nguồn quyền dùng khác")
        from libs.contracts.studio_config import speaking_rate
        lang = "en" if body.language == "en" else "vi"          # an English story, read word for word (ADR-0062)
        return {"story": story, "brief": dub.brief_fields(story, block, body.aspect, speaking_rate(language=lang), language=lang)}

    def _music_lyric_check(body: NewJob) -> dict | None:
        from libs.contracts import music_lyric as ml
        if body.pipeline != ml.PIPELINE:
            if body.lyrics or body.music_lyric:
                raise HTTPException(status_code=400, detail="Lời bài hát / cấu hình lyric chỉ dùng cho pipeline music-lyric")
            return None
        if body.music_lyric is None:
            raise HTTPException(status_code=400, detail="Lồng nhạc + lyric cần cấu hình nền & nhạc (music_lyric)")
        m = body.music_lyric
        try:
            lyrics_txt = ml.clean_lyrics(body.lyrics)
            block = ml.music_lyric_block(
                bg_kind=m.bg_kind, licence=m.licence, link=m.link, beat_id=m.beat_id, bg_file=m.bg_file,
                audio_kind=m.audio_kind, music_track=m.music_track, audio_file=m.audio_file,
                lyric_style=m.lyric_style, lyric_pos=m.lyric_pos, strip_accents=m.strip_accents, overlay_dim=m.overlay_dim,
                ken_burns=m.ken_burns, fit_mode=m.fit_mode, music_db=m.music_db, start_s=m.start_s, end_s=m.end_s,
            )
        except ml.MusicLyricError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if block.get("music_track"):
            music_file(block["music_track"])
        stage_dir = data_dir() / "_staging" / "music-lyric"
        staged_files: list[str] = []
        for k in ("bg_file", "audio_file"):
            fn = block.get(k)
            if fn:
                if not (stage_dir / fn).is_file():
                    raise HTTPException(status_code=400, detail=f"Chưa thấy file đã tải lên: {fn}")
                staged_files.append(fn)
        if body.publish_auto and not ml.may_post({"pipeline": ml.PIPELINE, "music_lyric": block}):
            raise HTTPException(status_code=400, detail="Nguồn “chỉ dùng riêng” không được đăng — bỏ ô Tự đăng hoặc chọn nguồn quyền dùng khác")
        lang = "en" if body.language == "en" else "vi"
        return {"lyrics": lyrics_txt, "staged": staged_files, "brief": ml.brief_fields(block, body.aspect, language=lang)}

    @r.put("/music-lyric/upload", dependencies=g)
    async def put_music_lyric_upload(request: Request, kind: str, name: str) -> dict:
        """Raw body upload (no python-multipart): ?kind=bg|audio|lyrics&name=<filename>."""
        from libs.contracts import music_lyric as ml
        raw_name = Path(name).name
        safe_name = re.sub(r"[^\w .()-]+", "_", raw_name).strip() or "upload.bin"
        if kind == "lyrics":
            data = bytearray()
            async for chunk in request.stream():
                data.extend(chunk)
                if len(data) > 1024 * 1024:
                    raise HTTPException(status_code=413, detail="File lời quá lớn (> 1 MB)")
            return {"kind": "lyrics", "name": raw_name, "text": bytes(data).decode("utf-8", errors="replace")}
        if kind == "bg":
            if not (ml.IMAGE_EXT_RE.match(safe_name) or ml.VIDEO_EXT_RE.match(safe_name)):
                raise HTTPException(status_code=400, detail="Nền chỉ nhận ảnh (.jpg/.png/.webp) hoặc video (.mp4/.mov/.webm/.mkv)")
        elif kind == "audio":
            if not ml.AUDIO_UPLOAD_EXT_RE.match(safe_name):
                raise HTTPException(status_code=400, detail="Nhạc chỉ nhận .wav, .mp3, .m4a, .flac, .ogg hoặc .mp4")
        else:
            raise HTTPException(status_code=400, detail="kind phải là bg, audio hoặc lyrics")
        stage_dir = data_dir() / "_staging" / "music-lyric"
        stage_dir.mkdir(parents=True, exist_ok=True)
        unique = f"{uuid.uuid4().hex[:8]}_{safe_name}"[:120]
        dst = stage_dir / unique
        size = 0
        max_bytes = 250 * 1024 * 1024
        try:
            with dst.open("wb") as fp:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > max_bytes:
                        raise HTTPException(status_code=413, detail="File vượt quá giới hạn 250 MB")
                    fp.write(chunk)
        except HTTPException:
            dst.unlink(missing_ok=True)
            raise
        return {"kind": kind, "file": unique, "name": raw_name, "size": size}

    @r.post("/jobs", dependencies=g)
    def post_job(body: NewJob, request: Request) -> dict:
        agent_policy.check_new_job(request, body)                 # an agent: no auto-approve / auto-publish (ADR-0051)
        voice = " ".join((body.voice or "").split())
        if voice and not VOICE_RE.match(voice):
            raise HTTPException(status_code=400, detail="Tên giọng không hợp lệ")
        if body.music_track:
            if body.music == "ai":
                raise HTTPException(status_code=400, detail="Chọn AI tạo nhạc hoặc một bài trong thư viện, không phải cả hai")
            music_file(body.music_track)                           # 400/404 before a job exists
        channel_id(body.channel)
        if body.publish_auto:                                      # 400 before a job exists (ADR-0036)
            _check_publish_auto(body.publish_auto)
        try:
            job_engine = ports.creative().engine_check_plan({"engine": body.engine, "model": body.model, "claude_model": body.claude_model})
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        dubbing = _dub_check(body)                                 # lồng tiếng truyện (ADR-0059): 400 before a job exists
        mlyric = _music_lyric_check(body)                          # lồng nhạc + lyric (ADR-0065)
        args = {"topic": body.topic.strip()}
        if body.audience and body.audience.strip():
            args["audience"] = body.audience.strip()
        if body.duration and not dubbing and not mlyric:
            args["duration"] = body.duration
        cartoon = body.pipeline == "animation"
        bad = kids.check(body.mode, body.lesson_kind, cartoon)     # ADR-0053 K4: a cartoon is one of 4 kinds
        if bad:
            raise HTTPException(status_code=400, detail=bad)
        story = body.mode == "story" and not cartoon              # 📖 truyện ngắn hư cấu (ADR-0043); a cartoon story: K4
        children = cartoon and body.mode in kids.VARIANTS         # story / lesson / values: made for young children
        if children and not (body.audience and body.audience.strip()):
            args["audience"] = kids.DEFAULT_AUDIENCE
        if (body.duration or 0) > api.SHORT_MAX_S and not story:      # ADR-0050: only a single story runs long
            raise HTTPException(status_code=400, detail=f"Chỉ 📖 Truyện ngắn được dài hơn {api.SHORT_MAX_S} giây")
        english = body.language == "en"                           # video tiếng Anh: truyện lẻ (ADR-0049), hoạt hình + lồng tiếng (ADR-0062)
        if english and not (story or cartoon or dubbing or mlyric):
            raise HTTPException(status_code=400, detail="Video tiếng Anh làm được: 📖 Truyện ngắn hư cấu, 🎭 Hoạt hình 2D, 🎙 Lồng tiếng truyện, 🎵 Lồng nhạc & Lyric")
        if english and voice and not KOKORO_VOICE_RE.match(voice):
            raise HTTPException(status_code=400, detail="Video tiếng Anh đọc bằng giọng Kokoro (vd af_heart, am_michael, bf_emma)")
        if story:
            args["mode"] = "story"                                    # the brief is born a story (duration > 180 s valid)
        if english:
            args["language"] = "en"
        try:
            outline = series_c.clean_outline(body.outline)      # sườn kịch bản & nhân vật (ADR-0048); 400 before a job exists
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if cartoon and outline:
            raise HTTPException(status_code=400, detail="Hoạt hình 2D chưa nhận sườn kịch bản — bỏ trống ô sườn hoặc chọn loại khác")
        if cartoon:
            try:
                cast = ports.creative().series_cast_check(list(body.cast or []), "en" if english else "vi")   # 2–4 approved puppets with a voice
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        with runner.exclusive():                                   # a cartoon / a story is one before any step can start
            reply = runner.handle(Command("video", args=args), owner or "ui")
            m = re.search(r"#(\d{4})", reply)
            if not m:
                raise HTTPException(status_code=409, detail=reply)
            jid = m.group(1)
            if dubbing:                                            # before the first step reads it: story.md + brief.dub
                st = artifacts.store()
                brief = st.read_json(jid, "brief.json", default=None) or {}
                st.write_json(jid, "brief.json", {**brief, **dubbing["brief"]}, schema="brief")
                st.write_text(jid, dub.STORY_FILE, dubbing["story"] + "\n")
            if mlyric:                                             # ADR-0065: move staged files + write lyrics.txt + brief.music_lyric
                from libs.contracts import music_lyric as ml
                st = artifacts.store()
                brief = st.read_json(jid, "brief.json", default=None) or {}
                st.write_json(jid, "brief.json", {**brief, **mlyric["brief"]}, schema="brief")
                if mlyric["lyrics"]:
                    st.write_text(jid, ml.LYRICS_FILE, mlyric["lyrics"] + "\n")
                src_dir = st.local_path(jid, "assets/source")
                src_dir.mkdir(parents=True, exist_ok=True)
                stage_dir = data_dir() / "_staging" / "music-lyric"
                for fn in mlyric["staged"]:
                    shutil.move(str(stage_dir / fn), str(src_dir / fn))
            if cartoon or story:
                st = artifacts.store()
                try:
                    brief = st.read_json(jid, "brief.json", default=None) or {}
                except ValueError:                                   # _load(): unreadable = none
                    brief = {}
                extra = {"pipeline": "animation", "cast": cast, "aspect": body.aspect or "9:16"} if cartoon else {"mode": "story"}
                if cartoon and body.mode:                        # the kind picked on the app (ADR-0053 K4)
                    extra["mode"] = body.mode
                    if body.lesson_kind:
                        extra["lesson_kind"] = body.lesson_kind
                if english:                                          # before the first step reads it (ADR-0049)
                    extra["language"] = "en"
                st.write_json(jid, "brief.json", {**brief, **extra}, schema="brief")
            if outline:                                            # before the first step reads it
                artifacts.store().write_text(jid, series_c.JOB_OUTLINE, outline + "\n")
        notes = [f"🎭 hoạt hình · {', '.join(cast)} · {body.aspect or '9:16'}"] if cartoon else []
        if dubbing:
            sec = dubbing["brief"]["duration_s"]
            notes.append(f"🎙 lồng tiếng truyện · {len(dubbing['story'])} ký tự · ≈ {sec // 60} phút {sec % 60} giây giọng"
                         f" · {dubbing['brief']['aspect']} · {dub.LICENCE_LABELS[dubbing['brief']['dub']['licence']]}"
                         f" · nhạc nền: {dub.MUSIC_LABELS[dub.music_kind(dubbing['brief'])]}"
                         + (f" ({dubbing['brief']['dub']['music_track']})" if dubbing['brief']['dub'].get('music_track') else ""))
        if children:
            notes.append(kids.LABELS[body.mode] + (f" — {kids.LESSON_LABELS[body.lesson_kind]}" if body.lesson_kind else ""))
        if story:
            notes.append("📖 truyện ngắn hư cấu")
        if english:
            notes.append("🇬🇧 video tiếng Anh (lời đọc, phụ đề, caption)")
        if outline:
            notes.append(f"📝 sườn kịch bản ({len(outline)} ký tự)")
        if body.channel:
            st = artifacts.store()
            try:
                brief = st.read_json(jid, "brief.json", default=None) or {}
            except ValueError:                                   # _load(): unreadable = none
                brief = {}
            brief["channel"] = body.channel
            if not (body.audience and body.audience.strip()) and not children:   # none typed: the channel's audience
                from libs.contracts import channels
                brief["audience"] = channels.audience_of(body.channel) or brief.get("audience")
            st.write_json(jid, "brief.json", brief, schema="brief")
            notes.append(f"📺 kênh {body.channel}")
        if body.character:
            try:
                ports.media().character_attach(jid, api.PROJECT_ROOT / "library" / "characters" / body.character)
                notes.append(f"👤 nhân vật {body.character}")
            except (OSError, ValueError) as exc:
                notes.append(f"⚠ không gắn được nhân vật: {exc}")
        if body.music == "ai":
            notes.append(runner.handle(Command("music", job=jid, args={"pick": "ai"}), owner or "ui").splitlines()[0])
        elif body.music_track:
            try:
                notes.append(runner.preselect_music(jid, body.music_track))
            except ValueError as exc:
                notes.append(f"⚠ {exc} — sẽ hỏi nhạc khi tới bước nhạc")
        if voice:
            ports.media().voice_choose(jid, voice, by="UI (Tạo video)")
            notes.append(f"🎙 giọng {voice}")
        if body.auto_approve:
            ports.orchestrator().auto_approve_set_mode(jid, True, "UI (Tạo video)")
            notes.append("🤖 tự duyệt: tự chọn góc đề xuất, tự duyệt kịch bản / cảnh / ảnh / video khi QA đạt")
        if job_engine:
            ports.creative().engine_save_job_plan(jid, job_engine)
            notes.append(f"🧠 {job_engine.get('engine') or 'mặc định'}" + (f" · {job_engine.get('model') or job_engine.get('claude_model')}"
                                                                         if job_engine.get("model") or job_engine.get("claude_model") else ""))
        if body.publish_auto:
            pa = publish_auto.enable(jid, body.publish_auto.platforms, body.publish_auto.privacy, body.publish_auto.at)
            notes.append(f"📤 tự đăng: {', '.join(pa['platforms'])} — sau khi bạn bấm “Duyệt & đăng” bản cuối")
        if agent_policy.is_agent(request):
            store.log(jid, "agent", "create")
        return {"job": jid, "reply": reply, "notes": notes}

    # ---- tự đăng chọn lúc tạo (ADR-0036): only from the app (this guard), never from LINE / an agent
    def _job_dir_or_404(job_id: str) -> str:
        if not JOB_RE.match(job_id) or not artifacts.store().exists(job_id, "brief.json"):
            raise HTTPException(status_code=404, detail=f"Không thấy job {job_id}")
        return job_id

    def _auto_view(job_id: str) -> dict:
        data = publish_auto.load(job_id)
        if not data:
            return {"job": job_id, "enabled": False, "state": None}
        return {"job": job_id, **{k: data.get(k) for k in ("enabled", "platforms", "privacy", "at", "state", "approved_by", "note")},
                "done": releases.all_done(job_id), "final_by_human": publish_auto.final_by_human(job_id, data)}

    @r.get("/jobs/{job_id}/publish-auto", dependencies=g)
    def get_publish_auto(job_id: str) -> dict:
        return _auto_view(_job_dir_or_404(job_id))

    @r.put("/jobs/{job_id}/publish-auto", dependencies=g)
    def put_publish_auto(job_id: str, body: api.PublishAuto) -> dict:
        _job_dir_or_404(job_id)
        _check_publish_auto(body)
        try:
            brief = artifacts.store().read_json(job_id, "brief.json", default=None)
        except ValueError:
            brief = None
        if not dub.may_post(brief):                                # ADR-0059: a private source is never posted
            raise HTTPException(status_code=400, detail="Video nguồn “chỉ dùng riêng” không được đăng")
        if (publish_auto.load(job_id) or {}).get("state") == "started":
            raise HTTPException(status_code=409, detail="Đã giao đăng rồi — đổi trong Đăng bài")
        publish_auto.enable(job_id, body.platforms, body.privacy, body.at)
        return _auto_view(job_id)

    @r.put("/jobs/{job_id}/dub/music", dependencies=g)
    def put_dub_music(job_id: str, body: DubMusic) -> dict:
        """ADR-0061: nhạc nền of a story-dub job after it was made. Only the video is made again (render → "chưa làm",
        the voices stay); back to the video's own sound when the source has no separated sound → the source step too
        (it separates, then waits for the person to listen again)."""
        job_or_404(job_id)
        st = artifacts.store()
        brief = st.read_json(job_id, "brief.json", default=None) or {}
        if not dub.is_dub(brief):
            raise HTTPException(status_code=400, detail=f"Job #{job_id} không phải lồng tiếng truyện")
        try:
            block = dub.music_block(body.music, body.music_track)
        except dub.StoryError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if block.get("music_track"):
            music_file(block["music_track"])                      # 400 / 404: a track of the library
        orch = ports.orchestrator()
        with runner.exclusive():
            not_busy(job_id)
            src = st.read_json(job_id, "source.json", default=None)
            stage = "source" if body.music == "video" and src and src.get("music") == "library" else "render"
            orch.invalidate_before_change(job_id, stage, by="UI", note="đổi nhạc nền",
                                          files=None if stage == "source" else ["final.mp4", "render_report.json"])
            d = {k: v for k, v in brief["dub"].items() if k not in ("music", "music_track")}
            d.update(block or {"music": "video"})
            if body.music_db is not None:
                d["music_db"] = body.music_db
            st.write_json(job_id, "brief.json", {**brief, "dub": d}, schema="brief")
            orch.checkpoint_reset(job_id, stage, reason="đổi nhạc nền (UI)")
            report = orch.invalidate_after_change(job_id, stage, by="UI")
        runner_waits(job_id)
        label = dub.MUSIC_LABELS[body.music] + (f" ({block['music_track']})" if block.get("music_track") else "")
        return {"job": job_id, "dub": d, "redo": stage, "reset": [s["stage"] for s in report["reset"]],
                "reply": f"🎵 Job #{job_id}: nhạc nền = {label} — "
                         + ("tách lại tiếng video, nghe duyệt rồi render lại" if stage == "source" else "render lại, giọng giữ nguyên")}

    @r.post("/jobs/{job_id}/music-lyric/redo", dependencies=g)
    def post_music_lyric_redo(job_id: str, stage: str = "align") -> dict:
        """Reset a music-lyric stage (source | align | render) and wake the runner to re-run it."""
        from libs.contracts import music_lyric as ml
        if stage not in ("source", "align", "render"):
            raise HTTPException(status_code=400, detail="stage phải là source, align hoặc render")
        job_or_404(job_id)
        st = artifacts.store()
        brief = st.read_json(job_id, "brief.json", default=None) or {}
        if not ml.is_music_lyric(brief):
            raise HTTPException(status_code=400, detail=f"Job #{job_id} không phải lồng nhạc & lyric")
        orch = ports.orchestrator()
        with runner.exclusive():
            not_busy(job_id)
            orch.invalidate_before_change(job_id, stage, by="UI", note=f"chạy lại {stage}")
            orch.checkpoint_reset(job_id, stage, reason=f"chạy lại {stage} (UI)")
            report = orch.invalidate_after_change(job_id, stage, by="UI")
        runner_waits(job_id)
        return {"job": job_id, "redo": stage, "reset": [s["stage"] for s in report["reset"]],
                "reply": f"🔄 Job #{job_id}: đã đặt lại bước {stage} — runner đang chạy lại."}

    @r.put("/jobs/{job_id}/music-lyric/words", dependencies=g)
    def put_music_lyric_words(job_id: str, body: MusicLyricWordsEdit) -> dict:
        """Save hand-edited lyrics (keeping word-level timing where word count matches) and re-render."""
        from libs.contracts import music_lyric as ml
        job_or_404(job_id)
        st = artifacts.store()
        brief = st.read_json(job_id, "brief.json", default=None) or {}
        if not ml.is_music_lyric(brief):
            raise HTTPException(status_code=400, detail=f"Job #{job_id} không phải lồng nhạc & lyric")
        old_doc = st.read_json(job_id, "assets/voice/words.json", default=None) or {}
        old_lines = old_doc.get("lines") or []
        new_lines: list[dict] = []
        for idx, item in enumerate(body.lines):
            txt = " ".join(item.text.split())
            if not txt:
                continue
            toks = txt.split()
            old_words = (old_lines[idx].get("words") if idx < len(old_lines) else None) or []
            if len(old_words) == len(toks):
                words = [{"w": w, "start": float(ow["start"]), "end": float(ow["end"])} for w, ow in zip(toks, old_words)]
            else:
                dur = max(0.2, float(item.end) - float(item.start))
                step = dur / len(toks)
                words = [{"w": w, "start": round(float(item.start) + j * step, 3), "end": round(float(item.start) + (j + 1) * step, 3)}
                         for j, w in enumerate(toks)]
            new_lines.append({"start": round(float(item.start), 3), "end": round(float(item.end), 3), "text": txt, "words": words})
        if not new_lines:
            raise HTTPException(status_code=400, detail="Lời bài hát không được để trống")
        orch = ports.orchestrator()
        with runner.exclusive():
            not_busy(job_id)
            orch.invalidate_before_change(job_id, "render", by="UI", note="sửa tay lời bài hát",
                                          files=["build/lyric", "final.mp4", "render_report.json"])
            st.write_json(job_id, "assets/voice/words.json", {"lines": new_lines, "source": "human"})
            orch.checkpoint_reset(job_id, "render", reason="sửa tay lời bài hát (UI)")
            report = orch.invalidate_after_change(job_id, "render", by="UI")
        runner_waits(job_id)
        return {"job": job_id, "lines": len(new_lines), "reset": [s["stage"] for s in report["reset"]],
                "reply": f"💾 Job #{job_id}: đã lưu {len(new_lines)} dòng lời và đặt lại bước render."}

    @r.put("/jobs/{job_id}/music-lyric/style", dependencies=g)
    def put_music_lyric_style(job_id: str, body: MusicLyricStyleEdit) -> dict:
        """Update lyric_style / lyric_pos / strip_accents on an existing music-lyric job and re-render."""
        from libs.contracts import music_lyric as ml
        job_or_404(job_id)
        st = artifacts.store()
        brief = st.read_json(job_id, "brief.json", default=None) or {}
        if not ml.is_music_lyric(brief):
            raise HTTPException(status_code=400, detail=f"Job #{job_id} không phải lồng nhạc & lyric")
        cur = dict(brief.get("music_lyric") or {})
        if body.lyric_style is not None:
            cur["lyric_style"] = body.lyric_style
        if body.lyric_pos is not None:
            cur["lyric_pos"] = body.lyric_pos
        if body.strip_accents is not None:
            cur["strip_accents"] = body.strip_accents
        orch = ports.orchestrator()
        with runner.exclusive():
            not_busy(job_id)
            orch.invalidate_before_change(job_id, "render", by="UI", note="đổi vị trí/mẫu lyric",
                                          files=["build/lyric", "final.mp4", "render_report.json"])
            st.write_json(job_id, "brief.json", {**brief, "music_lyric": cur}, schema="brief")
            orch.checkpoint_reset(job_id, "render", reason="đổi vị trí/mẫu lyric (UI)")
            report = orch.invalidate_after_change(job_id, "render", by="UI")
        runner_waits(job_id)
        return {"job": job_id, "music_lyric": cur, "reset": [s["stage"] for s in report["reset"]],
                "reply": f"🎨 Job #{job_id}: đã cập nhật kiểu/vị trí lyric và đặt lại bước render."}

    @r.delete("/jobs/{job_id}/publish-auto", dependencies=g)
    def delete_publish_auto(job_id: str) -> dict:
        publish_auto.disable(_job_dir_or_404(job_id))
        return _auto_view(job_id)

    @r.post("/jobs/{job_id}/publish-auto/approve", dependencies=g)
    def post_publish_auto_approve(job_id: str) -> dict:
        """"Duyệt & đăng": the person watched the finished video — the gateway posts it on its next tick (≤ 30 s)."""
        _job_dir_or_404(job_id)
        if not releases.all_done(job_id):
            raise HTTPException(status_code=409, detail=f"Job chưa xong (còn: {', '.join(releases.left(job_id))})")
        try:
            publish_auto.approve(job_id)
        except publish_auto.AutoPublishError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return _auto_view(job_id)

    @r.put("/jobs/{job_id}/auto", dependencies=g)
    def put_job_auto(job_id: str, body: AutoMode) -> dict:
        """Chế độ tự duyệt của job: bật khi đang chờ duyệt → chạy tiếp ngay (services/orchestrator/runner.py set_auto)."""
        if not JOB_RE.match(job_id) or not (data_dir() / job_id).is_dir():
            raise HTTPException(status_code=404, detail=f"Không thấy job {job_id}")
        reply = runner.set_auto(job_id, body.on)
        return {"job": job_id, "auto_approve": body.on, "reply": reply}

    @r.post("/jobs/{job_id}/action", dependencies=g)
    def post_action(job_id: str, body: JobAction, request: Request) -> dict:
        agent_policy.check_action(request, body.action)          # an agent never approves / picks (ADR-0051)
        if not JOB_RE.match(job_id) or not (data_dir() / job_id).is_dir():
            raise HTTPException(status_code=404, detail=f"Không thấy job {job_id}")
        reply = act(store, runner, owner or "ui", job_id, body)
        if agent_policy.is_agent(request):
            store.log(job_id, "agent", body.action)
        return {"reply": reply, "card": job_card(job_id, store.get(job_id), store)}

    @r.put("/jobs/{job_id}/character", dependencies=g)
    def put_character(job_id: str, body: JobCharacter) -> dict:
        if not JOB_RE.match(job_id) or not (data_dir() / job_id).is_dir():
            raise HTTPException(status_code=404, detail=f"Không thấy job {job_id}")
        row = store.get(job_id)
        if row and row["state"] == "running":
            raise HTTPException(status_code=409, detail=f"Job #{job_id} đang chạy — đổi nhân vật sau")
        f = data_dir() / job_id / "character.json"
        if not body.preset:
            f.unlink(missing_ok=True)
            return {"character": None}
        try:
            ch = ports.media().character_attach(job_id, api.PROJECT_ROOT / "library" / "characters" / body.preset)
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"character": ch}

    @r.put("/jobs/{job_id}/channel", dependencies=g)
    def put_job_channel(job_id: str, body: JobChannel) -> dict:
        """Kênh của job (docs/CHANNEL-PLAN.md P1). Brief chưa xong: chỉ ghi brief.channel. Brief đã xong: cần redo=true —
        lưu Brief như sửa tay (services/orchestrator/steps.py) → Research … Caption về "chưa làm", job chờ "Chạy tiếp"."""
        from libs.contracts import versions as versions_c
        from libs.contracts import channels
        from libs.contracts import checkpoints as checkpoint
        from libs.platform.env import save_json
        from libs.contracts.schemas import validate
        job_or_404(job_id)
        cid = channel_id(body.channel)
        bf = data_dir() / job_id / "brief.json"
        brief = _load(bf)
        if not brief:
            raise HTTPException(status_code=409, detail=f"Job #{job_id} chưa có brief.json")
        new = {**brief, "channel": cid} if cid else {k: v for k, v in brief.items() if k != "channel"}
        label = (channels.load(cid) or {}).get("name", cid) if cid else "kênh mặc định"
        with runner.exclusive():                                   # no runner step starts in between
            row = store.get(job_id)
            if row and row["state"] in ("running", "waiting_agent"):
                raise HTTPException(status_code=409, detail=f"Runner đang chạy job #{job_id} — đổi kênh sau khi bước này xong")
            if tasks and any(t["job_id"] == job_id for t in tasks.active()):
                raise HTTPException(status_code=409, detail=f"Job #{job_id} đang có tác vụ chạy — đợi xong hoặc huỷ trước")
            if new == brief:
                return {"job": job_id, "channel": cid, "redo": False, "reply": f"📺 Job #{job_id} đã thuộc {label}"}
            if (checkpoint.read(job_id, "intake") or {}).get("status") != "completed":
                validate("brief", new)
                save_json(bf, new)
                return {"job": job_id, "channel": cid, "redo": False, "reply": f"📺 Job #{job_id}: kênh {label}"}
            if not body.redo:
                raise HTTPException(status_code=409, detail="Job đã qua bước Brief — đổi kênh thì Research → Caption làm lại "
                                                            "theo kênh mới. Xác nhận để đổi.")
            if row and row["state"] == "queued":
                raise HTTPException(status_code=409, detail=f"Job #{job_id} sắp chạy — tạm dừng rồi đổi kênh")
            try:
                ports.orchestrator().steps_save(job_id, "intake", new, by="UI (đổi kênh)")
            except versions_c.StepError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        runner_waits(job_id)
        return {"job": job_id, "channel": cid, "redo": True,
                "reply": f"📺 Job #{job_id}: kênh {label} — Research → Caption làm lại, bấm Chạy tiếp"}

    @r.delete("/jobs/{job_id}", dependencies=g)
    def del_job(job_id: str) -> dict:
        if not JOB_RE.match(job_id) or not (data_dir() / job_id).is_dir():
            raise HTTPException(status_code=404, detail=f"Không thấy job {job_id}")
        with runner.exclusive():                             # no LINE command / runner housekeeping in between
            not_busy(job_id)                                 # runner queued/running/agent, or a UI task on it
            return {"trashed": delete_job(store, job_id)}

    def step_name(stage: str) -> str:
        from libs.contracts import checkpoints
        if stage not in checkpoints.ORDER:
            raise HTTPException(status_code=404, detail=f"Không có bước {stage}")
        return stage

    @r.get("/jobs/{job_id}/steps/{stage}/impact", dependencies=g)
    def get_step_impact(job_id: str, stage: str, change: str = "structure") -> dict:
        return ports.orchestrator().invalidate_impact(job_or_404(job_id), step_name(stage), "text" if change == "text" else "structure")

    @r.put("/jobs/{job_id}/steps/{stage}", dependencies=g)
    def put_step(job_id: str, stage: str, body: StepEdit) -> dict:
        from libs.contracts import versions as versions_c
        job_or_404(job_id)
        try:
            if body.dry_run:
                return ports.orchestrator().steps_preview(job_id, step_name(stage), body.data)
            not_busy(job_id)
            out = ports.orchestrator().steps_save(job_id, stage, body.data)
        except versions_c.StepError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        runner_waits(job_id)
        return out

    @r.get("/jobs/{job_id}/steps/{stage}/versions", dependencies=g)
    def get_step_versions(job_id: str, stage: str) -> list[dict]:
        from libs.contracts import versions
        return versions.list_versions(job_or_404(job_id), step_name(stage))

    @r.post("/jobs/{job_id}/steps/{stage}/versions/{vid}/restore", dependencies=g)
    def post_restore_version(job_id: str, stage: str, vid: str) -> dict:
        job_or_404(job_id)
        not_busy(job_id)
        try:
            out = ports.orchestrator().steps_restore(job_id, step_name(stage), vid)
        except (ValueError, OSError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        runner_waits(job_id)
        return out

    @r.post("/jobs/{job_id}/draft", dependencies=g)
    def post_open_draft(job_id: str) -> dict:
        job_or_404(job_id)
        not_busy(job_id)                                     # a snapshot in the middle of a render would be half-written
        data = ports.orchestrator().releases_open_draft(job_id, by="UI")
        if not data["current"]:
            raise HTTPException(status_code=409, detail="Job chưa xong lần nào — chưa có bản phát hành để mở nháp")
        return data

    @r.post("/jobs/{job_id}/publish", dependencies=g)
    def post_publish(job_id: str) -> dict:
        from libs.contracts import releases as releases_c
        job_or_404(job_id)
        not_busy(job_id)
        try:
            data = ports.orchestrator().releases_publish(job_id, by="UI")
        except releases_c.ReleaseError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if store.get(job_id):
            store.log(job_id, "release", f"phát hành v{data['current']}")
        return data

    @r.post("/jobs/{job_id}/discard", dependencies=g)
    def post_discard(job_id: str) -> dict:
        from libs.contracts import releases as releases_c
        job_or_404(job_id)
        not_busy(job_id)
        try:
            data = ports.orchestrator().releases_discard(job_id)
        except releases_c.ReleaseError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        runner_waits(job_id)
        return data
