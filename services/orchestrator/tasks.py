"""Background tasks started from the web UI (docs/UI-PLAN.md, giai đoạn 2): long scripts with a live log.

The browser never sends a command line. It sends {kind, params}; each kind is registered below with a
builder that validates params and returns the exact argv. Rules:
  * GPU kinds (images, render, TTS, LoRA, local model…) run ONE at a time; the rest queue behind it.
  * Every task runs in its own process group (cancel = TERM the whole group, like Ctrl+C), with
    STUDIO_INTERACTIVE=0 / STUDIO_NO_PLAY=1 / STUDIO_NO_OPEN=1 so scripts never wait for a key or open Explorer.
  * Output → projects/_tasks/<id>.log; state in the `tasks` table of projects/studio.db.
  * Tasks die with the gateway (shutdown cancels them; a restart marks leftovers "interrupted").
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from libs.platform import PROJECT_ROOT, capabilities, container
from services.orchestrator import gpu, orphans
from libs.platform.platform import data_dir

from services.orchestrator.repo import TASKS_SCHEMA as SCHEMA, TaskRepo  # noqa: E402 (ADR-0021)
STATES = ("queued", "running", "done", "failed", "cancelled", "interrupted")
ACTIVE = ("queued", "running")
LOG_CHUNK = 64 * 1024


def _same_process(pid: int, argv: list[str]) -> bool:
    """Does `pid` still run this task's command? (`ps -o command=` works on macOS and Linux.)"""
    try:
        out = subprocess.run(["ps", "-ww", "-p", str(int(pid)), "-o", "command="], capture_output=True, text=True, timeout=5)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False
    cmd = out.stdout.strip()
    return bool(cmd) and Path(argv[0]).name in cmd and (len(argv) < 2 or argv[-1] in cmd)


from libs.contracts.tasks import CHAR_ID_RE, IMAGE_EXT, KOKORO_VOICES, TTS_PROVIDERS, TaskError, VOICE_RE, tts_dir  # noqa: F401 (moved, ADR-0018)


@dataclass
class Spec:
    argv: list[str]
    title: str
    job_id: str | None = None
    gpu: bool = False
    resource: str | None = None          # what it works on: "job:0002" (default from job_id), "char:an-kinh-den"…

    def key(self) -> str | None:
        return self.resource or (f"job:{self.job_id}" if self.job_id else None)


@dataclass
class Kind:
    name: str
    label: str
    build: Callable[[dict], Spec]


KINDS: dict[str, Kind] = {}


def _after_stop(t: dict) -> None:
    """A task killed before it could tidy up (cancelled, gateway stopped): put back what it left half-way.
    series_plan: the series stays "planning" forever otherwise (the planner's own except never runs on SIGTERM)."""
    if t.get("kind") != "series_plan":
        return
    from libs.common import ports
    from libs.contracts import series                      # read side (ADR-0018); writes through the creative port
    sid = str((t.get("params") or {}).get("series") or "")
    try:
        data = series.load(sid)
    except (FileNotFoundError, ValueError):
        return
    if data.get("state") == "planning":
        if data.get("episodes"):
            ports.creative().series_set_state(sid, "review", plan_warnings=["Lần lập lại kế hoạch đã bị huỷ — đây vẫn là kế hoạch trước", *(data.get("plan_warnings") or [])])
        else:
            ports.creative().series_set_state(sid, "plan_failed", plan_issues=["Đã huỷ lần lập kế hoạch — đổi model nếu cần rồi bấm Lập kế hoạch"])


def kind(name: str, label: str):
    def deco(fn: Callable[[dict], Spec]):
        KINDS[name] = Kind(name, label, fn)
        return fn
    return deco


def job_param(params: dict) -> str:
    job = str(params.get("job", ""))
    if not re.fullmatch(r"\d{4}", job) or not (data_dir() / job).is_dir():
        raise TaskError(f"Không thấy job {job!r}")
    return job


# ---------------------------------------------------------------- kinds (step 1: system checks)
@kind("check", "Chạy test + kiểm tra schema (make check)")
def _check(_p: dict) -> Spec:
    if container.in_container():           # ADR-0044: the image has the Python suite, not node / the app toolchain
        return Spec(["uv", "run", "pytest", "-q", "-p", "no:cacheprovider"], "pytest (trong Docker)")
    if shutil.which("make"):
        return Spec(["make", "check"], "make check")
    return Spec(["uv", "run", "pytest", "-q"], "pytest")


@kind("doctor", "Kiểm tra môi trường (make doctor)")
def _doctor(_p: dict) -> Spec:
    return Spec(["uv", "run", "python", "-m", "libs.platform.platform"],
                "make doctor (trong Docker: báo container)" if container.in_container() else "make doctor")


@kind("wsl_check", "Kiểm tra máy (wsl_check.sh, có smoke render)")
def _wsl_check(_p: dict) -> Spec:
    if container.in_container():
        raise TaskError("wsl_check kiểm tra máy WSL — không áp dụng trong Docker. Chạy ./scripts/wsl_check.sh trên máy, "
                        "hoặc dùng Kiểm tra môi trường (doctor) để xem container.")
    return Spec(["./scripts/wsl_check.sh"], "wsl_check.sh", gpu=True)


# ---------------------------------------------------------------- kinds (step 2: a job's long steps)
CREATIVE = ("intake", "research", "proposal", "script", "scene_plan", "package", "animation_plan")   # = libs/contracts/pipeline
SCENES_RE = re.compile(r"^s\d{2}(,s\d{2}){0,49}$")


def _flag(p: dict, key: str) -> bool:
    return p.get(key) in (True, 1, "1", "true", "on", "yes")


@kind("assets", "Tạo giọng · ảnh · nhạc (assets.sh)")
def _assets(p: dict) -> Spec:
    job = job_param(p)
    argv = ["./scripts/assets.sh", job]
    only = str(p.get("only") or "")
    if only:
        if only not in ("tts", "images", "stock", "music"):
            raise TaskError("only phải là tts | images | stock | music")
        argv += ["--only", only]
    # ảnh: scenes = chỉ những cảnh này (vẫn bỏ qua cảnh đã khớp prompt), redo = vẽ lại cả khi đã khớp,
    # no_images = phần "tất cả" nhưng không tick ảnh nào → làm giọng + nhạc, chưa vẽ ảnh
    picks = {}
    for key, flag in (("scenes", "--scenes"), ("redo", "--redo")):
        val = str(p.get(key) or "").replace(" ", "")
        if val:
            if not SCENES_RE.match(val):
                raise TaskError("Danh sách cảnh dạng s01,s03")
            if only and only != "images":
                raise TaskError("Chọn cảnh chỉ dùng khi làm ảnh")
            picks[flag] = val
    if p.get("no_images") and not picks:
        if only == "images":
            raise TaskError("Chưa chọn ảnh nào")
        if only == "":
            argv += ["--skip", "images"]
    for flag, val in picks.items():
        argv += [flag, val]
    voice = " ".join(str(p.get("voice") or "").split())
    if voice:                                                    # services/media/voice_choice.py: the job's own voice
        if only and only != "tts":
            raise TaskError("Chọn giọng chỉ dùng khi làm giọng đọc")
        if voice != "@default" and not VOICE_RE.match(voice):
            raise TaskError("Tên giọng không hợp lệ (chữ, số, khoảng trắng, tối đa 40 ký tự)")
        argv += ["--voice", voice]
    music = str(p.get("music") or "")
    if only and only != "music":
        music = ""                                               # the music choice only matters when music is made
    elif only == "music" and music == "skip":
        raise TaskError("Đã chọn chỉ làm nhạc mà lại bỏ qua nhạc")
    if music == "ai":
        argv += ["--music", "ai"]
    elif music == "skip":
        argv += ["--skip", "music"]
    elif music:
        raise TaskError("music phải là ai | skip | (trống = theo config)")
    if _flag(p, "force"):
        argv.append("--force")
    imgs = ",".join(v for v in picks.values())
    what = (f"ảnh {imgs}" if only == "images" else f"{only or 'giọng · ảnh · nhạc'} · ảnh {imgs}") if imgs else (only or "giọng · ảnh · nhạc")
    return Spec(argv, f"Asset #{job} · {what}", job_id=job, gpu=True)


@kind("render", "Dựng + render video (render.sh)")
def _render(p: dict) -> Spec:
    job = job_param(p)
    if not (data_dir() / job / "asset_manifest.json").is_file():
        raise TaskError(f"Job #{job} chưa có asset — chạy Tạo giọng · ảnh · nhạc trước")
    from libs.common import ports                          # media builds its own argv from RenderJob (ADR-0020)
    from services.orchestrator.outgoing import render_job
    preview = p.get("preview")
    if preview not in (None, "", 0, "0"):
        try:
            sec = int(preview)
        except (TypeError, ValueError) as exc:
            raise TaskError("preview là số giây") from exc
        if not 5 <= sec <= 60:
            raise TaskError("preview 5–60 giây")
        return Spec(ports.media().render_argv(render_job(job, sec)), f"Render thử {sec}s #{job}", job_id=job, gpu=True)
    return Spec(ports.media().render_argv(render_job(job)), f"Render #{job}", job_id=job, gpu=True)


@kind("publish", "Đăng video lên YouTube / Facebook / TikTok (publish.sh)")
def _publish(p: dict) -> Spec:
    """The person confirmed in the dialog (checklist ticked + "Đăng"): the task posts with --yes. The CLI checks
    everything again (services/publish/preflight.py) and refuses when something blocks."""
    from libs.common import ports                          # the publish service (ADR-0018)
    from libs.contracts.drafts import DraftError
    from libs.contracts.publishing import LABEL, TIKTOK_PRIVACY, YOUTUBE_PRIVACY
    job = job_param(p)
    if not _flag(p, "confirmed"):
        raise TaskError("Chưa xác nhận checklist trước khi đăng")
    try:
        plats = ports.publish().parse_platforms(p.get("to"))
    except ValueError as exc:
        raise TaskError(str(exc)) from exc
    argv = ["./scripts/publish.sh", "post", job, "--to", ",".join(plats), "--confirm-checklist", "--yes"]
    if p.get("caption") not in (None, ""):
        try:
            n = int(p["caption"])
        except (TypeError, ValueError) as exc:
            raise TaskError("caption là số 1–5") from exc
        if not 1 <= n <= 5:
            raise TaskError("caption là số 1–5")
        argv += ["--caption", str(n)]
    allowed = {"youtube": YOUTUBE_PRIVACY, "tiktok": TIKTOK_PRIVACY}
    for key in ("privacy", "edits"):                          # a list / text from the browser: a refusal, not a 500
        if not isinstance(p.get(key) or {}, dict):
            raise TaskError(f"{key} phải là object theo nền tảng (vd. {{\"youtube\": …}})")
    for plat, val in (p.get("privacy") or {}).items():
        if plat not in plats or not val:
            continue
        if val not in allowed.get(plat, ()):
            raise TaskError(f"Quyền xem {plat} không hợp lệ: {val!r}")
        argv += ["--privacy", f"{plat}={val}"]
    if p.get("at"):
        try:
            argv += ["--at", ports.publish().parse_at(str(p["at"])).isoformat()]
        except DraftError as exc:
            raise TaskError(str(exc)) from exc
    from libs.contracts.publishing import EDIT_FIELDS
    edits = {k: {f: str(v)[:5000] for f, v in (e or {}).items()
                 if v is not None and (f in ("title", "text") or (k == "youtube" and f in EDIT_FIELDS))}
             for k, e in (p.get("edits") or {}).items() if k in plats and isinstance(e, dict)}
    edits = {k: v for k, v in edits.items() if v}
    if edits:                                                 # text goes in a file, never on the command line
        argv += ["--edit", str(ports.publish().edit_file(job, edits))]
    if _flag(p, "again"):
        argv.append("--again")
    return Spec(argv, f"Đăng #{job} · {', '.join(LABEL[x] for x in plats)}", job_id=job)


@kind("publish_due", "Đăng bài TikTok đã hẹn giờ (publish.sh post-due)")
def _publish_due(p: dict) -> Spec:
    """Started by the gateway's scheduler at the post's time (services/publish/schedule.py) — the person confirmed when
    scheduling. Only a post still waiting is accepted."""
    from libs.common import ports                          # the publish service (ADR-0018)
    job = job_param(p)
    pid = str(p.get("post", ""))
    if not re.fullmatch(r"p[0-9a-f]{8}", pid):
        raise TaskError("post là mã bài pXXXXXXXX")
    rec = next((x for x in ports.publish().record_load(job)["posts"] if x["id"] == pid), None)
    if not rec or rec["platform"] != "tiktok" or rec["state"] not in ("scheduled", "uploading"):
        raise TaskError(f"Bài {pid} không còn chờ giờ đăng")
    return Spec(["./scripts/publish.sh", "post-due", job, pid], f"Đăng TikTok đã hẹn #{job}", job_id=job)


@kind("series_publish", "Series tự đăng: lên lịch 1 tập (publish.sh series-post)")
def _series_publish(p: dict) -> Spec:
    """Started by the gateway (services/orchestrator/series_publish.py) for a series a person switched on; only an episode that has
    its slot is accepted."""
    from libs.common import ports                          # the publish service (ADR-0018)
    from libs.contracts import series                      # read side
    sid = str(p.get("sid", ""))
    if not series.ID_RE.match(sid):
        raise TaskError("sid dạng S01")
    try:
        n = int(p.get("n"))
        data = series.load(sid)
    except (TypeError, ValueError, FileNotFoundError) as exc:
        raise TaskError(f"Không có series / tập: {exc}") from exc
    slot = ports.publish().series_state(sid)["slots"].get(str(n))
    if not ports.publish().series_on(data) or not slot or not slot.get("job"):
        raise TaskError(f"Series {sid} tập {n} chưa được xếp lịch tự đăng")
    return Spec(["./scripts/publish.sh", "series-post", sid, str(n)], f"Series {sid} · lên lịch tập {n}",
                job_id=slot["job"])


@kind("stage_run", "Chạy bước sáng tạo bằng model local (stage.sh run)")
def _stage_run(p: dict) -> Spec:
    job = job_param(p)
    argv = ["./scripts/stage.sh", "run", job]
    stage = str(p.get("stage") or "")
    if stage:
        if stage not in CREATIVE:
            raise TaskError(f"Bước phải là một trong: {', '.join(CREATIVE)}")
        argv.append(stage)
    feedback = str(p.get("feedback") or "").strip()
    if feedback:
        if len(feedback) > 2000:
            raise TaskError("Góp ý tối đa 2000 ký tự")
        argv.append(f"--feedback={feedback}")                  # one argv item, "=" form: a note "-ngắn" is not an option
    if _flag(p, "auto"):
        argv.append("--auto")
    model = str(p.get("model") or "").strip()
    if model:
        from libs.contracts import engines              # MODEL_RE (ADR-0018)
        if not engines.MODEL_RE.match(model):
            raise TaskError("Model không hợp lệ")
        argv += ["--model", model]
    # API model = no local GPU; Ollama (or auto) = GPU queue
    return Spec(argv, f"Model local #{job} · {stage or 'bước tiếp theo'}" + (f" · {model}" if model else ""), job_id=job,
                gpu=not model.startswith("api:"))


# ---------------------------------------------------------------- kinds: series (docs/SERIES-PLAN.md S1)
SERIES_RE = re.compile(r"^S[0-9]{2,3}$")


@kind("series_plan", "Lập kế hoạch series (research chung + danh sách tập)")
def _series_plan(p: dict) -> Spec:
    from libs.common import ports
    from libs.contracts import series               # read side (ADR-0018)
    sid = str(p.get("series") or "")
    if not SERIES_RE.match(sid):
        raise TaskError("Mã series dạng S01")
    try:
        data = series.load(sid)
    except FileNotFoundError as exc:
        raise TaskError(str(exc)) from exc
    blocker = ports.creative().series_replan_blocker(data)
    if blocker:
        raise TaskError(blocker)
    argv = ["uv", "run", "python", "-m", "services.creative.series_plan", sid]
    feedback = str(p.get("feedback") or "").strip()
    if feedback:
        if len(feedback) > 2000:
            raise TaskError("Góp ý tối đa 2000 ký tự")
        argv.append(f"--feedback={feedback}")                  # "=" form: text starting with "-" stays a value
    fix = p.get("fix")                                         # advice ids the person agreed to ([] = all of them)
    if fix is not None:
        if not isinstance(fix, list) or len(fix) > 30 or not all(isinstance(x, str) and re.fullmatch(r"a[0-9]{1,2}", x) for x in fix):
            raise TaskError("Đề xuất dạng a1, a2…")
        known = {a["id"] for a in data.get("plan_advice") or []}
        if not known or any(x not in known for x in fix):
            raise TaskError("Đề xuất không còn trong kế hoạch (kế hoạch đã đổi?) — tải lại trang Series")
        argv.append(f"--fix={','.join(fix) or 'all'}")
    st = data["settings"]
    from services.orchestrator.runner import config
    eng = ports.creative().series_plan_engine(st, config())
    if eng["engine"] == "chat":                                # fail now, not as a plan_failed a minute later
        raise TaskError(series.CHAT_BLOCK)
    # Claude / API model = no local GPU; Ollama = GPU queue
    gpu = eng["engine"] == "local" and not (eng["model"] or "").startswith("api:")
    what = f"Sửa kế hoạch series {sid} theo đề xuất" if fix is not None else f"Kế hoạch series {sid} · {st['episodes']} tập"
    return Spec(argv, what, gpu=gpu)


# ---------------------------------------------------------------- kinds (step 3: music library → a job)
# Fixed script, values only as positional args ("$1"…): nothing from the browser is ever parsed by the shell.
MUSIC_USE_SH = (
    'set -e; uv run python -m services.media.music_cut "$1" --src "$2" --from "$3" ${4:+--length "$4"}; '
    'if [ -n "$5" ]; then echo "▶ Cập nhật asset_manifest + contact sheet"; ./scripts/assets.sh "$1" --only music --music file; fi'
)


@kind("music_use", "Dùng bài nhạc trong thư viện cho job (cắt nhạc)")
def _music_use(p: dict) -> Spec:
    from libs.common.timecode import parse_time                 # shared kernel (ADR-0018)
    from libs.contracts.music_library import AUDIO_EXT, library_dir   # read side (ADR-0018)
    job = job_param(p)
    name = str(p.get("name") or "")
    src = library_dir() / name
    if "/" in name or name.startswith(".") or src.suffix.lower() not in AUDIO_EXT or not src.is_file():
        raise TaskError(f"Không thấy bài {name!r} trong thư viện nhạc")
    vals = []
    for key in ("start", "length"):
        v = str(p.get(key) or "").strip()
        if v:
            try:
                sec = parse_time(v)
            except ValueError as exc:
                raise TaskError(f"{key}: {exc}") from exc
            if not 0 <= sec <= 3600:
                raise TaskError(f"{key} ngoài khoảng 0–60 phút")
            v = f"{sec:g}"
        vals.append(v)
    start, length = vals
    refresh = "1" if (data_dir() / job / "asset_manifest.json").is_file() else ""   # assets made already → new contact sheet
    return Spec(["bash", "-c", MUSIC_USE_SH, "music_use", job, str(src.resolve()), start or "0", length, refresh],
                f"Nhạc #{job} · {name}", job_id=job)


# ---------------------------------------------------------------- kinds (step 4: Kho giọng)
TTS_TEXT_MAX = 600


def _provider(p: dict) -> str:
    provider = str(p.get("provider") or "vieneu")
    if provider not in TTS_PROVIDERS:
        raise TaskError("Engine phải là vieneu | zerotts")
    return provider


@kind("tts_voices", "Liệt kê giọng đọc (tts_test.sh --list-voices)")
def _tts_voices(p: dict) -> Spec:
    provider = _provider(p)
    return Spec(["./scripts/tts_test.sh", provider, "--list-voices"], f"Danh sách giọng {provider}", gpu=True)


@kind("tts_try", "Đọc thử một giọng (tts_test.sh)")       # label = golden P-2; provider kokoro → tts_en.sh try
def _tts_try(p: dict) -> Spec:
    import hashlib
    if p.get("provider") == "kokoro":                     # English voice (ADR-0049): a fixed list, read by tts_en.sh
        voice = str(p.get("voice") or "").strip()
        if voice not in KOKORO_VOICES:
            raise TaskError(f"Giọng Kokoro: {', '.join(KOKORO_VOICES)}")
        provider = "kokoro"
        argv = ["./scripts/tts_en.sh", "try", "--voices", voice]
    else:
        provider = _provider(p)
        voice = str(p.get("voice") or "").strip()
        if not VOICE_RE.match(voice):
            raise TaskError("Tên giọng không hợp lệ (chữ, số, khoảng trắng, tối đa 40 ký tự)")
        argv = ["./scripts/tts_test.sh", provider, "--voice", voice]
    text = " ".join(str(p.get("text") or "").split())
    if text:
        if len(text) > TTS_TEXT_MAX:
            raise TaskError(f"Câu đọc thử tối đa {TTS_TEXT_MAX} ký tự")
        f = tts_dir() / "texts" / f"{hashlib.sha1(text.encode()).hexdigest()[:12]}.txt"   # per text: queued tries never clash
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text + "\n", encoding="utf-8")
        argv += ["--text-file", str(f)]
    return Spec(argv, f"Đọc thử {provider} · {voice}", gpu=True)


@kind("game_voice", "Giọng đọc AI cho game Duti Paint (game_voice.sh)")
def _game_voice(p: dict) -> Spec:
    """Every phrase of apps/game/duti_pain.html read by VieNeu → apps/game/games/duti_pain/voice/ (services/media/game_voice.py)."""
    argv = ["./scripts/game_voice.sh"]
    voice = str(p.get("voice") or "").strip()
    if voice:
        if not VOICE_RE.match(voice):
            raise TaskError("Tên giọng không hợp lệ (chữ, số, khoảng trắng, tối đa 40 ký tự)")
        argv += ["--voice", voice]
    if p.get("force") in (True, "1", 1, "true"):
        argv.append("--force")
    return Spec(argv, "Giọng đọc game Duti Paint" + (f" · {voice}" if voice else ""), gpu=True, resource="game:duti_pain")


# ---------------------------------------------------------------- kinds (Tách beat, docs/BEAT-PLAN.md)
def beat_param(p: dict) -> tuple[str, dict]:
    from libs.contracts import beats as beat                 # read side (ADR-0018)
    bid = str(p.get("id") or "")
    try:
        return bid, beat.read(bid)
    except (beat.BeatError, OSError, ValueError) as exc:
        raise TaskError(f"Không thấy bài {bid!r} ở tab Tách beat") from exc


def _beat_options(p: dict) -> list[str]:
    """--model <key> (one of beat.SEPARATORS, default Demucs) + --crowd / --denoise."""
    from libs.contracts import beats as beat                 # read side (ADR-0018)
    sep = str(p.get("model") or beat.DEFAULT_SEP)
    if sep not in beat.SEPARATORS:
        raise TaskError(f"Model tách không hợp lệ: {sep!r}")
    return (["--model", sep] if sep != beat.DEFAULT_SEP else []) + (["--crowd"] if _flag(p, "crowd") else []) \
        + (["--denoise"] if _flag(p, "denoise") else [])


def _beat_label(p: dict) -> str:
    from libs.contracts import beats as beat                 # read side (ADR-0018)
    sep = str(p.get("model") or beat.DEFAULT_SEP)
    return f" · {beat.SEPARATORS[sep]['label']}" if sep in beat.SEPARATORS and sep != beat.DEFAULT_SEP else ""


@kind("beat_install", "Cài công cụ tách beat (beat.sh install)")
def _beat_install(p: dict) -> Spec:
    return Spec(["./scripts/beat.sh", "install"], "Cài công cụ tách beat", resource="beat:install")


@kind("beat_fetch", "Lấy nhạc từ link YouTube (beat.sh fetch)")
def _beat_fetch(p: dict) -> Spec:
    bid, data = beat_param(p)
    if data["source"]["kind"] != "youtube":
        raise TaskError("Bài này là file tải lên, không phải link YouTube")
    then, video = _flag(p, "split"), _flag(p, "video")
    argv = ["./scripts/beat.sh", "fetch", bid] + (["--video"] if video else []) + (["--split", *_beat_options(p)] if then else [])
    return Spec(argv, f"Lấy {'video' if video else 'nhạc'}{' + tách beat' if then else ''} · {data['title'][:60]}",
                gpu=then, resource=f"beat:{bid}")


@kind("beat_lyrics", "Lấy lời karaoke từ phụ đề YouTube (beat.sh lyrics)")
def _beat_lyrics(p: dict) -> Spec:
    bid, data = beat_param(p)
    if data["source"]["kind"] != "youtube":
        raise TaskError("Bài tải file lên: dán lời có thời gian (LRC) hoặc canh lời bằng tay")
    return Spec(["./scripts/beat.sh", "lyrics", bid], f"Lời karaoke · {data['title'][:60]}", resource=f"beat:{bid}#lyrics")


@kind("beat_score", "Chấm điểm 1 lần hát karaoke (beat.sh score)")
def _beat_score(p: dict) -> Spec:
    """CPU only (librosa pitch); its own resource per take: several takes of a song can be scored one after the other
    while you keep singing."""
    from libs.contracts import beats as beat                 # read side (ADR-0018)
    bid, data = beat_param(p)
    n = str(p.get("take") or "")
    if not re.fullmatch(r"[1-9]\d{0,4}", n) or not (beat.folder(bid) / "takes" / f"{n}.json").is_file():
        raise TaskError(f"Không thấy lần hát #{n}")
    return Spec(["./scripts/beat.sh", "score", bid, n], f"Chấm điểm lần hát #{n} · {data['title'][:60]}",
                resource=f"beat:{bid}#take{n}")


@kind("beat_split", "Tách beat (beat.sh split)")
def _beat_split(p: dict) -> Spec:
    from libs.contracts import beats as beat                 # read side (ADR-0018)
    bid, data = beat_param(p)
    if not beat.source_file(beat.folder(bid), data):
        raise TaskError("Chưa có nhạc — bấm Lấy nhạc trước")
    return Spec(["./scripts/beat.sh", "split", bid, *_beat_options(p)], f"Tách beat{_beat_label(p)} · {data['title'][:60]}",
                gpu=True, resource=f"beat:{bid}")


# ---------------------------------------------------------------- kinds: hoạt hình rối 2D (docs/ANIMATION-PLAN.md)
SHEET_NAME_RE = re.compile(r"^[\w .()-]{1,120}\.(jpg|jpeg|png|webp)$", re.I)


@kind("anim_character", "Vẽ nhân vật rối từ bảng thiết kế (anim.sh character)")
def _anim_character(p: dict) -> Spec:
    """Only a file NAME inside the configured PROMPT folder (anim.prompt_dir) — never a path from the browser."""
    from libs.contracts import animation as puppet_make          # prompt_dir / engines: read side (ADR-0018)
    folder = puppet_make.prompt_dir()
    name = str(p.get("sheet") or "")
    if not folder or not SHEET_NAME_RE.match(name) or not (folder / name).is_file():
        raise TaskError(f"Không thấy bảng {name!r} trong thư mục PROMPT")
    engine = str(p.get("engine") or puppet_make.default_engine())
    if engine not in puppet_make.ENGINES:
        raise TaskError(f"Engine {engine!r}: chỉ có {', '.join(puppet_make.ENGINES)}")
    if engine == "claude" and not capabilities.enabled(puppet_make.CLAUDE_CAP):     # ADR-0011: claude -p is local only
        raise TaskError(f"[feature_disabled] {capabilities.reason(puppet_make.CLAUDE_CAP)}")
    note = re.sub(r"\s+", " ", str(p.get("note") or "")).strip()[:300]
    argv = ["./scripts/anim.sh", "character", str(folder / name), "--engine", engine] + (["--note", note] if note else [])
    if _flag(p, "force"):
        argv.append("--force")
    return Spec(argv, f"Vẽ nhân vật · {name}" + (f" · {note[:40]}" if note else ""), resource=f"anim:sheet:{name}")


def anim_job_param(p: dict) -> str:
    job = job_param(p)
    from libs.contracts import pipeline as jobcli
    if jobcli.pipeline_name(job) != "animation":
        raise TaskError(f"Job {job} không phải job hoạt hình")
    return job


@kind("anim_voices", "Giọng từng nhân vật cho tập hoạt hình (anim.sh voices)")
def _anim_voices(p: dict) -> Spec:
    job = anim_job_param(p)
    return Spec(["./scripts/anim.sh", "voices", job] + (["--force"] if _flag(p, "force") else []),
                f"Giọng đọc hoạt hình #{job}", job_id=job, gpu=True)


@kind("anim_render", "Dựng + render tập hoạt hình (anim.sh job-render)")
def _anim_render(p: dict) -> Spec:
    """Chrome + FFmpeg on the CPU; the job's own lock keeps a second render of it out."""
    job = anim_job_param(p)
    music = str(p.get("music") or "")
    if music and not re.fullmatch(r"[\w .()-]{1,120}\.(wav|mp3|m4a|flac|ogg)", music, re.I):
        raise TaskError("Tên file nhạc không hợp lệ")
    return Spec(["./scripts/anim.sh", "job-render", job] + (["--music", music] if music else []), f"Render hoạt hình #{job}", job_id=job)


# ---------------------------------------------------------------- kinds: lồng tiếng truyện (ADR-0059)
def dub_job_param(p: dict) -> str:
    job = job_param(p)
    from libs.contracts import dub, pipeline as jobcli
    if jobcli.pipeline_name(job) != dub.PIPELINE:
        raise TaskError(f"Job {job} không phải job lồng tiếng truyện")
    return job


@kind("dub_source", "Lồng tiếng truyện: tải video + tách lời (dub.sh source)")
def _dub_source(p: dict) -> Spec:
    """The job's video from the Tách beat tab, separated with `model` (one of beats.SEPARATORS) — Demucs on the GPU."""
    from libs.contracts import beats
    job = dub_job_param(p)
    model = str(p.get("model") or "")
    if model and model not in beats.SEPARATORS:
        raise TaskError(f"Model tách {model!r} không có — chọn: {', '.join(beats.SEPARATORS)}")
    return Spec(["./scripts/dub.sh", "source", job] + (["--model", model] if model else []),
                f"Tách lời video #{job}" + (f" · {beats.SEPARATORS[model]['label']}" if model else ""), job_id=job, gpu=True)


@kind("dub_voices", "Lồng tiếng truyện: giọng đọc từng câu (dub.sh voices)")
def _dub_voices(p: dict) -> Spec:
    job = dub_job_param(p)
    return Spec(["./scripts/dub.sh", "voices", job] + (["--force"] if _flag(p, "force") else []), f"Giọng đọc truyện #{job}",
                job_id=job, gpu=True)


@kind("dub_render", "Lồng tiếng truyện: render video (dub.sh render)")
def _dub_render(p: dict) -> Spec:
    """FFmpeg on the CPU: loop / cut, frame, karaoke, mix (the words of the align step as they are)."""
    job = dub_job_param(p)
    return Spec(["./scripts/dub.sh", "render", job], f"Render lồng tiếng #{job}", job_id=job)
# ---------------------------------------------------------------- kinds (step 5: Nhân vật)


def characters_root() -> Path:
    return PROJECT_ROOT / "library" / "characters"


def char_param(p: dict) -> tuple[str, Path]:
    cid = str(p.get("character") or "")
    d = characters_root() / cid
    if not CHAR_ID_RE.match(cid) or not (d / "character.json").is_file():
        raise TaskError(f"Không thấy nhân vật {cid!r}")
    return cid, d


def _num(p: dict, key: str, lo: float, hi: float, default=None, cast=float):
    v = p.get(key)
    if v in (None, ""):
        return default
    try:
        n = cast(v)
    except (TypeError, ValueError) as exc:
        raise TaskError(f"{key} phải là số") from exc
    if not lo <= n <= hi:
        raise TaskError(f"{key} trong khoảng {lo:g}–{hi:g}")
    return n


@kind("char_preview", "Ảnh mẫu nhân vật (character_preview.sh)")
def _char_preview(p: dict) -> Spec:
    cid, d = char_param(p)
    seed = _num(p, "seed", 0, 2**31 - 1, 7, int)
    argv = ["./scripts/character_preview.sh", str(d), str(seed)]
    ref = str(p.get("ref") or "")
    what = f"seed {seed}"
    if ref:
        f = d / ref
        if "/" in ref or ref.startswith(".") or not ref.lower().endswith(IMAGE_EXT) or not f.is_file():
            raise TaskError(f"Không thấy ảnh tham chiếu {ref!r} trong thư mục nhân vật")
        strength = _num(p, "strength", 0.1, 0.9, 0.5)
        argv += ["--ref", str(f), "--strength", f"{strength:g}"]
        what += f" · ref {ref} ({strength:g})"
    return Spec(argv, f"Ảnh mẫu {cid} · {what}", gpu=True, resource=f"char:{cid}")


@kind("char_dataset", "Tạo dataset nhân vật (character_lora.sh dataset)")
def _char_dataset(p: dict) -> Spec:
    cid, d = char_param(p)
    argv = ["./scripts/character_lora.sh", str(d), "dataset"]
    n = _num(p, "n", 1, 20, None, int)
    if n:
        argv += ["--n", str(n)]
    only = str(p.get("only") or "").replace(" ", "")
    if only:
        if not re.fullmatch(r"\d{1,2}(,\d{1,2}){0,19}", only) or not all(1 <= int(x) <= 20 for x in only.split(",")):
            raise TaskError("Ảnh cần làm dạng 1,4,13 (số 1–20)")
        argv += ["--only", only]
    if str(p.get("quantize") or "4") not in ("4", "8"):
        raise TaskError("quantize 4 | 8")
    if str(p.get("quantize") or "4") == "8":
        argv += ["--quantize", "8"]
    if _flag(p, "force"):
        argv.append("--force")
    return Spec(argv, f"Dataset {cid}" + (f" · ảnh {only}" if only else ""), gpu=True, resource=f"char:{cid}")


@kind("char_prepare", "Chuẩn bị train LoRA (character_lora.sh prepare)")
def _char_prepare(p: dict) -> Spec:
    cid, d = char_param(p)
    argv = ["./scripts/character_lora.sh", str(d), "prepare"]
    steps = _num(p, "steps", 50, 5000, None, int)
    if steps:
        argv += ["--steps", str(steps)]
    res = str(p.get("res") or "")
    if res:
        if res not in ("256", "384", "512"):
            raise TaskError("Độ phân giải 256 | 384 | 512")
        argv += ["--res", res]
    return Spec(argv, f"Chuẩn bị LoRA {cid}", resource=f"char:{cid}")


@kind("char_check", "Kiểm tra cấu hình train (character_lora.sh check)")
def _char_check(p: dict) -> Spec:
    cid, d = char_param(p)
    return Spec(["./scripts/character_lora.sh", str(d), "check"], f"Kiểm tra LoRA {cid}", resource=f"char:{cid}")


@kind("char_train", "Train LoRA nhân vật (character_lora.sh train)")
def _char_train(p: dict) -> Spec:
    cid, d = char_param(p)
    if not (d / "lora" / "train.json").is_file():
        raise TaskError("Chưa chuẩn bị (prepare) — bấm Chuẩn bị trước")
    argv = ["./scripts/character_lora.sh", str(d), "train"]
    if _flag(p, "fresh"):
        argv.append("--fresh")
    return Spec(argv, f"Train LoRA {cid}" + (" (từ đầu)" if _flag(p, "fresh") else ""), gpu=True, resource=f"char:{cid}")


@kind("char_export", "Lấy LoRA từ checkpoint (character_lora.sh export)")
def _char_export(p: dict) -> Spec:
    cid, d = char_param(p)
    argv = ["./scripts/character_lora.sh", str(d), "export"]
    scale = _num(p, "scale", 0.1, 1.5, None)
    if scale is not None:
        argv += ["--scale", f"{scale:g}"]
    return Spec(argv, f"Export LoRA {cid}", resource=f"char:{cid}")


# ---------------------------------------------------------------- manager
class TaskManager:
    def __init__(self, db: Path | None = None, log_dir: Path | None = None, poll_s: float = 0.5):
        self.repo = TaskRepo(db)                 # the tasks table (services/orchestrator/repo.py)
        self.db = self.repo.db
        self.log_dir = Path(log_dir or data_dir() / "_tasks")
        self.poll_s = poll_s
        self.procs: dict[int, subprocess.Popen] = {}
        self.lock = threading.RLock()           # submit / cancel / tick: one at a time (submit calls tick)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.engine = None                       # Temporal (G4.3b): each task is an OpsTaskWorkflow instead of tick()

    # -- storage
    def _conn(self):
        return self.repo.conn()

    def _update(self, tid: int, **f) -> None:
        self.repo.update(tid, **f)

    def get(self, tid: int) -> dict | None:
        r = self.repo.row(tid)
        return self._waiting(self._public(r)) if r else None

    def _waiting(self, t: dict) -> dict:
        if t["state"] == "queued" and t["gpu"]:
            t["waiting"] = self.gpu_wait(t["id"])
        return t

    def list(self, limit: int = 50, job_id: str | None = None) -> list[dict]:
        return [self._waiting(self._public(r)) for r in self.repo.rows(limit, job_id)]

    def active(self) -> list[dict]:
        return [self._public(r) for r in self.repo.active_rows()]

    def gpu_wait(self, tid: int | None = None) -> dict | None:
        """What a queued GPU task waits for, in words (the UI used to say only "another GPU task"):
        {text, job} — the runner's step (a model on this machine writing a script holds the GPU for minutes), another
        task, the Lab, a model call of a paused job still answering, or a process left by an earlier gateway."""
        h = gpu.holder()
        if h is None or h == f"task:{tid}":
            o = next((o for o in orphans.cached() if o["gpu"]), None)
            return {"text": f"tiến trình còn chạy ngoài gateway: {o['what']} (pid {o['pid']}) — dừng ở Trạng thái",
                    "job": o.get("job")} if o else None
        kind, _, who = h.partition(":")
        if kind == "task" and who.isdigit():
            r = self.repo.row(int(who))
            return {"text": f"tác vụ #{who}{' · ' + r['title'] if r else ''}", "job": r["job_id"] if r else None}
        if kind == "runner":
            from services.orchestrator import job as jobcli
            try:
                row = next((x for x in jobcli.rows(who) if x["status"] != "completed"), None)
            except (OSError, ValueError, KeyError):
                row = None
            stage = row["stage"] if row else None
            how = {"voices": "đọc giọng", "assets": "tạo giọng · ảnh · nhạc", "compose": "render", "edit": "Whisper"}.get(
                stage or "", "model chạy trên máy (Ollama)")
            return {"text": f"job #{who} đang chạy bước {stage or '…'} — {how}; xong bước này hoặc Tạm dừng job thì tới lượt",
                    "job": who}
        if kind == "dropped-model":
            return {"text": f"job #{who} đã dừng nhưng model trên máy chưa trả lời xong (VRAM còn bận)", "job": who}
        if kind == "lab":
            return {"text": "Lab đang chạy model", "job": None}
        return {"text": h, "job": None}

    @staticmethod
    def _public(r: dict) -> dict:
        r["params"] = json.loads(r["params"])
        r["argv"] = json.loads(r["argv"])
        r["gpu"] = bool(r["gpu"])
        return r

    def log_path(self, tid: int) -> Path:
        return self.log_dir / f"{tid}.log"

    def result_path(self, tid: int) -> Path:
        """JSON lines the task's studio tools write (libs/platform/result.py): which step failed and why."""
        return self.log_dir / f"{tid}.result.jsonl"

    def read_log(self, tid: int, since: int = 0) -> tuple[str, int]:
        f = self.log_path(tid)
        if not f.is_file():
            return "", since
        with open(f, "rb") as fh:
            fh.seek(max(0, since))
            data = fh.read(LOG_CHUNK)
        return data.decode("utf-8", errors="replace"), max(0, since) + len(data)

    # -- lifecycle
    def submit(self, kind_name: str, params: dict | None = None, *, busy_jobs: Callable[[], set[str]] = set) -> dict:
        k = KINDS.get(kind_name)
        if not k:
            raise TaskError(f"Không có loại tác vụ {kind_name!r}")
        cap = capabilities.task_capability(kind_name)
        if not capabilities.enabled(cap):
            raise TaskError(f"[feature_disabled] {capabilities.reason(cap)}")
        params = params or {}
        spec = k.build(params)
        key = spec.key()
        with self.lock:                          # check + insert together: a double click cannot make two tasks
            if spec.job_id and spec.job_id in busy_jobs():
                raise TaskError(f"Runner đang chạy (hoặc sắp chạy) job #{spec.job_id} — đợi xong hoặc huỷ job trước")
            if key and any((t.get("resource") or (f"job:{t['job_id']}" if t["job_id"] else None)) == key for t in self.active()):
                what = f"Job #{spec.job_id}" if spec.job_id else f"Nhân vật {key.split(':', 1)[1]}" if key.startswith("char:") else key
                raise TaskError(f"{what} đang có tác vụ khác chạy/chờ — đợi xong hoặc huỷ nó trước")
            tid = self.repo.insert(k.name, spec.title, json.dumps(params, ensure_ascii=False), json.dumps(spec.argv),
                                   spec.job_id, int(spec.gpu), "queued", time.time(), key)
            if self.engine is not None:
                self.engine.start_task(tid)          # its workflow starts it (or waits for the GPU) — ADR-0023
            else:
                self.tick()
            return self.get(tid)

    def cancel(self, tid: int) -> dict:
        with self.lock:                          # not between tick's "queued?" and "_start": it would keep running
            t = self.get(tid)
            if not t:
                raise TaskError(f"Không có tác vụ {tid}")
            if t["state"] == "queued":
                self._update(tid, state="cancelled", ended=time.time(), note="huỷ khi đang chờ")
            elif t["state"] == "running":
                self._kill(tid)
                self._update(tid, state="cancelled", ended=time.time(), note="đã huỷ")
                gpu.release(f"task:{tid}")
                _after_stop(t)
            return self.get(tid)

    def _kill(self, tid: int, grace_s: float = 8.0) -> None:
        p = self.procs.get(tid)
        if not p or p.poll() is not None:
            return
        try:
            os.killpg(p.pid, signal.SIGTERM)                     # whole group: uv → python → mflux…
        except ProcessLookupError:
            return
        try:
            p.wait(grace_s)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def _start(self, t: dict) -> None:
        self.log_dir.mkdir(parents=True, exist_ok=True)
        env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
        env.update(STUDIO_INTERACTIVE="0", STUDIO_NO_PLAY="1", STUDIO_NO_OPEN="1", PYTHONUNBUFFERED="1",
                   STUDIO_RESULT=str(self.result_path(t["id"])))      # tools report what happened (libs/platform/result.py)
        self.result_path(t["id"]).unlink(missing_ok=True)
        log = open(self.log_path(t["id"]), "ab")
        log.write(f"$ {' '.join(t['argv'])}\n".encode())
        log.flush()
        try:
            p = subprocess.Popen(t["argv"], cwd=PROJECT_ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                 env=env, start_new_session=True)
        except OSError as exc:
            log.write(f"✘ không chạy được: {exc}\n".encode())
            log.close()
            self._update(t["id"], state="failed", started=time.time(), ended=time.time(), note=str(exc)[:300])
            gpu.release(f"task:{t['id']}")
            return
        finally:
            if not log.closed:
                log.close()                                      # the child keeps its own handle
        self.procs[t["id"]] = p
        self._update(t["id"], state="running", started=time.time(), pid=p.pid)   # pid = process group (new session)

    def tick(self) -> None:
        """Reap finished processes, then start what may start (one GPU task at a time)."""
        with self.lock:
            for tid, p in list(self.procs.items()):
                self.reap(tid, p)
            for t in self.active():
                self.try_start(t)

    def reap(self, tid: int, p: subprocess.Popen) -> bool:
        """The task's process ended → done / failed (+ why, from the tool's result), GPU back. False = still runs."""
        rc = p.poll()
        if rc is None:
            return False
        del self.procs[tid]
        gpu.release(f"task:{tid}")
        t = self.get(tid)
        if t and t["state"] == "running":
            from libs.platform import result as studio_result   # the failed tool + why, shown on the task (UI)
            why = studio_result.explain(studio_result.read(self.result_path(tid))) if rc else None
            self._update(tid, state="done" if rc == 0 else "failed", rc=rc, ended=time.time(),
                         **({"note": why[:300]} if why else {}))
        return True

    def try_start(self, t: dict) -> bool:
        """Start a queued task if it may start now. False = not queued, or it waits for the GPU."""
        if t["state"] != "queued":
            return False
        # one GPU job in the whole gateway (services/orchestrator/gpu.py): also waits for the runner's assets / render / Ollama
        if t["gpu"] and (orphans.gpu_busy() or not gpu.claim(f"task:{t['id']}")):
            return False                             # (a process left by a previous gateway holds the GPU too)
        self._start(t)
        return True

    def recover(self) -> int:
        """Gateway (re)start: tasks left running/queued by a previous life are gone with it.

        A gateway killed hard (kill -9, crash) left its task processes running in their own session — still holding
        the GPU. Their groups are stopped here, but only when the pid still runs the same command (pids are reused).
        """
        for r in self.repo.running_with_pid():
            if _same_process(r["pid"], json.loads(r["argv"])):
                try:
                    os.killpg(r["pid"], signal.SIGTERM)
                except (ProcessLookupError, PermissionError):
                    pass
        return self.repo.interrupt_all(time.time())

    def start(self) -> None:
        self.recover()
        self._stop.clear()

        def loop():
            while not self._stop.is_set():
                try:
                    self.tick()
                except Exception as exc:                         # never let the worker die silently
                    print(f"[tasks] lỗi: {exc}", flush=True)
                self._stop.wait(self.poll_s)

        self._thread = threading.Thread(target=loop, name="tasks", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        for tid in list(self.procs):
            self._kill(tid, grace_s=3)
            self._update(tid, state="interrupted", ended=time.time(), note="gateway tắt")
            gpu.release(f"task:{tid}")
            _after_stop(self.get(tid) or {})
        self.procs.clear()

    def summary(self) -> dict:
        a = self.active()
        return {"running": [{"id": t["id"], "title": t["title"], "job_id": t["job_id"]} for t in a if t["state"] == "running"],
                "queued": sum(t["state"] == "queued" for t in a)}
