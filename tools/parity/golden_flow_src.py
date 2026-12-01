"""G0.3 golden B+C: the 10 production flows of SPEC P-4, run to the end with a fake LLM and fake media, INSIDE a sandbox.

Fake LLM (C): every creative stage gets the artifact job 0001 has for it (its latest release), like the source's
test_runner_end_to_end; the exact prompt each stage receives is recorded. Fake media: assets / edit / render copy 0001's
files. After every step the golden keeps: job rows, every checkpoint, new LINE messages, new events, commands run,
prompts sent, the job's files. Written with the SOURCE module names; golden_api.py rewrites them for this repo.

Usage (golden_api.py does this): python golden_flow_src.py <sandbox> <data root> <job 0001 dir> <out.json>
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

SANDBOX, ROOT_DATA, JOB0001, OUT = (Path(a) for a in sys.argv[1:5])
sys.path.insert(0, str(SANDBOX))

from golden_guard import SPAWNED  # noqa: E402,F401  (guards first: tools/parity/golden_guard.py)

from gateway import line_api  # noqa: E402
from gateway.commands import parse_postback, parse_text  # noqa: E402
from gateway.runner import ClaudeResult, Runner, recover_interrupted  # noqa: E402
from gateway.store import Store  # noqa: E402
from studio import channel, checkpoint  # noqa: E402
from studio.tools import job as jobcli  # noqa: E402

# Like the source's tests/conftest.py: no channel profile of this machine (config/studio.yaml says channel.default:
# tre-em, whose hashtags the fake caption does not carry) — every flow starts from the shipped default "main".
try:                                                    # this repo since ADR-0018: DIR / CONFIG live in libs
    from libs.contracts import channels as _channel_store  # noqa: E402
except ImportError:                                     # the source: they live in studio/channel.py only
    _channel_store = None
(ROOT_DATA / "_channels").mkdir(parents=True)
(ROOT_DATA / "_channel_cfg.yaml").write_text("channel:\n  default: main\n", encoding="utf-8")
for _m in (channel, _channel_store):
    if _m is not None:
        _m.DIR = ROOT_DATA / "_channels"
        _m.CONFIG = ROOT_DATA / "_channel_cfg.yaml"

# This repo only (ADR-0022, G4.2a-2): DUTI_GOLDEN_ENGINE=temporal runs the same flows on the Temporal engine — one dev
# server per scenario (in memory), the runner + agent lanes as workers; a tick waits until the engine is idle.
TEMPORAL = os.environ.get("DUTI_GOLDEN_ENGINE") == "temporal"
# ADR-0054: no `model` lane in the golden — a tick is one run of the oldest job on the runner lane, as the source's
# runner.tick(); the model lane has its own tests (tests/orchestrator/test_model_lane.py)
os.environ["STUDIO_MODEL_LANE_SLOTS"] = "0"
_WORLDS: list = []

STAGE_FILES = {"intake": ["brief.json"], "research": ["research_brief.json"], "proposal": ["proposal.json"],
               "script": ["script.json"], "scene_plan": ["scene_plan.json"], "package": ["captions.md"],
               "animation_plan": ["animation.json"]}
GATED = ("proposal", "script", "scene_plan", "assets", "compose")
# A caption that passes caption QA (0001's own does not): same text as the source's tests/test_captions.GOOD
GOOD_CAPTION = """## Tiêu đề
Thức trắng 1 đêm: não bạn mất gì?

## TikTok
1. 24h không ngủ → não mất 10% ghi nhớ 🧠
2. Tập trung giảm xuống còn 30% sau 24h 😵
3. Quên luôn chìa khoá để đâu? 🔑
4. 1 đêm thức tăng 20% nguy cơ mắc lỗi 📉
5. WHO khuyến nghị ngủ 7-9 tiếng 🌙
Hashtags: #thuctrang #giacngu #thieungu #trinho #taptrung #suckhoe #naobo #lamviec #genz #kienthuc

## Facebook Reels
1. Thức trắng 24 giờ, não mất 10% khả năng ghi nhớ. Tag đứa bạn hay cày đêm nhé!
2. Sau 24 giờ thức, tập trung chỉ còn 30%. Tag người cần đọc cái này!
3. Một đêm thức tăng 20% nguy cơ mắc lỗi công việc. Tag đồng nghiệp đi!
4. Sáng tạo giảm 50% sau 24 giờ thiếu ngủ. Tag bạn làm content!
5. WHO khuyến nghị ngủ 7-9 tiếng. Tag người hay thức khuya!
Hashtags: #thucdem #giacngu #ngudu #trinho #sangtao #congviec #suckhoe #meo #genz #kienthuc

## YouTube Shorts
1. Thức trắng 24h: não mất 10% ghi nhớ #Shorts
2. Tập trung chỉ còn 30% sau 1 đêm #Shorts
3. 1 đêm thức: tăng 20% nguy cơ lỗi #Shorts
4. Sáng tạo giảm 50% khi thiếu ngủ #Shorts
5. Ngủ 7-9 tiếng để não khoẻ #Shorts

## Mô tả YouTube
Một đêm thức trắng làm não mất gì? Video tóm tắt 5 số liệu từ WHO (2023) và Sleep Journal (2019). Video có dùng giọng đọc / hình ảnh do AI tạo.
Hashtags: #shorts #giacngu #thieungu #trinho #taptrung #sangtao #suckhoe #naobo #genz #kienthuc

## 5 CTA kéo comment
1. Comment “cứu” để xem phần tiếp!
2. Bạn từng thức trắng mấy đêm? Kể nghe!
3. Tag người hay cày đêm nhất!
4. Follow để không lỡ phần sau!
5. Ngủ bù có cứu được não không? Comment “cứu” để xem phần 2!
"""


# ---- a cartoon episode (SPEC P-4 #10, Δ1.6b): the fake LLM's files, from the source's tests/test_anim_runner.py
ANIM_BRIEF = {"topic": "Vì sao hamster phồng má", "audience": "Gen Z thích động vật", "duration_s": 15, "language": "vi",
              "platforms": ["tiktok", "reels", "shorts"], "goal": "Comment con vật muốn giải mã", "pipeline": "animation",
              "cast": ["niblet", "biscuit"], "aspect": "9:16"}
ANIM_RESEARCH = {"topic": "hamster", "researched_at": "2026-12-02", "avoid": [{"claim": "túi má dài tới hông", "reason": "không có nguồn"}],
                 "facts": [{"id": f"f0{i}", "claim_vi": f"Điều thứ {i} về túi má", "evidence": "guideline", "caveats": "đúng phạm vi",
                            "source": {"citation": "MSD", "url": f"https://www.msdvetmanual.com/{i}"}} for i in range(1, 6)],
                 "angles": [{"id": f"a{i}", "title": "t", "hook": "h", "fact_ids": ["f01", "f02", "f03"]} for i in (1, 2, 3)]}
ANIM_PROPOSAL = {"concept_options": [{"id": f"a{i}", "title": f"Góc {i}", "hook": "Ê Niblet, sao má bạn to vậy?", "fact_ids": ["f01"]}
                                     for i in (1, 2, 3)],
                 "selected_concept": "a1", "production_plan": {k: "x" for k in ("voice", "visuals", "music", "subtitles", "compose")},
                 "cost_estimate": {"line_items": [], "total_usd": 0}, "approval": {"status": "pending"}}


def _line(i, who, kind, a, b, text, beat=False, **kw):
    return {"id": f"l{i:02d}", "kind": kind, "start_s": a, "end_s": b, "who": who, "narration": text, "subtitle_text": text,
            "emotion": kw.get("emotion", "happy"), "pose": kw.get("pose", "point"), "curiosity_beat": beat,
            **({"sources": kw["sources"]} if "sources" in kw else {})}


ANIM_SCRIPT = {"title": "Ba lô trong má", "duration_s": 15.0, "cast": [{"puppet": "niblet"}, {"puppet": "biscuit"}], "sections": [
    _line(1, "biscuit", "hook", 0, 3.6, "Ê Niblet, sao má bạn phồng to vậy?", True, emotion="surprised"),
    _line(2, "niblet", "value", 3.8, 8.0, "Đây là hai cái túi, kéo dài tới gần vai đó!", True, emotion="proud", sources=["f01"]),
    _line(3, "biscuit", "open_loop", 8.2, 11.6, "Túi má còn làm được gì nữa vậy?", True, emotion="doubt", pose="think"),
    _line(4, "niblet", "cta", 11.8, 15.0, "Thôi về hang ăn hạt hướng dương đã!", emotion="happy", pose="wave")]}
ANIM_PLAN = {"width": 1080, "height": 1920, "scenes": [{"background": "burrow", "characters": [
    {"puppet": "niblet", "x": 0.3, "expression": "stuffed"}, {"puppet": "biscuit", "x": 0.72, "facing": "left"}],
    "lines": [{"section": s["id"], "who": 0 if s["who"] == "niblet" else 1, "audio": f"assets/voice/{s['id']}.wav",
               "text": s["subtitle_text"], "pose": s["pose"], "expression": s["emotion"]} for s in ANIM_SCRIPT["sections"]]}]}
ANIM_FILES = {"brief.json": ANIM_BRIEF, "research_brief.json": ANIM_RESEARCH, "proposal.json": ANIM_PROPOSAL,
              "script.json": ANIM_SCRIPT, "animation.json": ANIM_PLAN}
ANIM_CAPTION = """## Tiêu đề
Ba lô trong má của hamster

## TikTok
1. Hamster giấu cả kho hạt trong má 🐹
2. Túi má kéo dài tới gần vai đó 😮
3. Niblet hỏi, Biscuit trả lời 🎒
4. Túi má còn làm được gì nữa? 🤔
5. Xem tới cuối để biết bí mật 🌻
Hashtags: #hamster #tuima #dongvat #hoathinh #thuvi #kienthuc #thucung #genz #giaitri #khampha

## Facebook Reels
1. Vì sao má hamster phồng to vậy? Tag đứa bạn nuôi hamster nhé!
2. Túi má kéo dài tới gần vai. Tag người thích thú cưng!
3. Niblet và Biscuit giải mã túi má. Tag bạn thích hoạt hình!
4. Hamster mang hạt về hang bằng má. Tag người hay ăn vặt!
5. Túi má còn làm gì nữa? Tag người tò mò nhất!
Hashtags: #hamster #tuima #dongvat #hoathinh #thuvi #kienthuc #thucung #genz #giaitri #khampha

## YouTube Shorts
1. Ba lô trong má hamster #Shorts
2. Túi má dài tới gần vai #Shorts
3. Niblet giải mã túi má #Shorts
4. Hamster chở hạt về hang #Shorts
5. Bí mật túi má hamster #Shorts

## Mô tả YouTube
Vì sao má hamster phồng to? Niblet và Biscuit giải mã chiếc ba lô trong má. Video có dùng giọng đọc / hình ảnh do AI tạo.
Hashtags: #shorts #hamster #tuima #dongvat #hoathinh #thuvi #kienthuc #thucung #genz #khampha

## 5 CTA kéo comment
1. Comment con vật bạn muốn giải mã tiếp!
2. Bạn từng nuôi hamster chưa? Kể nghe!
3. Tag người mê hamster nhất!
4. Follow để xem tập sau!
5. Túi má còn làm gì nữa? Comment đoán thử!
"""


def from0001(name: str) -> Path:
    """A file of job 0001 as released (its latest releases/v<n>/), else the working folder."""
    rels = sorted((JOB0001 / "releases").glob("v*"), key=lambda d: int(d.name[1:] or 0), reverse=True)
    for base in [*rels, JOB0001]:
        if (base / name).exists():
            return base / name
    return JOB0001 / name


def copy0001(dst: Path) -> None:
    rels = sorted((JOB0001 / "releases").glob("v*"), key=lambda d: int(d.name[1:] or 0), reverse=True)
    shutil.copytree(rels[0] if rels else JOB0001, dst, ignore=shutil.ignore_patterns(
        "history", "images", "build", "releases", "versions", "release.json", "*.mp4", "*.wav"))


class World:
    """One scenario: its own data dir, store, fake LINE, fake LLM, fake media, and the recorded steps."""

    def __init__(self, name: str, *, claude=None, env: dict | None = None):
        self.name, self.data = name, ROOT_DATA / name
        self.data.mkdir(parents=True)
        os.environ["STUDIO_DATA_DIR"] = str(self.data)
        os.environ["STUDIO_MUSIC_DIR"] = str(self.data / "music")
        for k in ("STUDIO_MAX_VIDEOS_PER_DAY",):
            os.environ.pop(k, None)
        os.environ.update(env or {})
        import golden_guard                               # this repo, DUTI_SERVICES_REMOTE=…: those ports as processes
        golden_guard.start_services()                     # of THIS scenario's env (ADR-0024); the source: nothing
        self.calls: list[dict] = []
        self.ran: list[list[str]] = []
        self.steps: list[dict] = []
        self.qa_bad = 0                                   # script stages still to write a failing script
        self.store = Store(self.data / "studio.db")
        self.line = line_api.LineClient(None)
        if "notify" in os.environ.get("DUTI_SERVICES_REMOTE", "").split(","):   # this repo, ADR-0025: LINE via notify
            from libs.contracts.notify import PortLine
            self.line = PortLine()
        self._server = self._engine = None
        _WORLDS.append(self)
        self.runner = self.new_runner(claude)
        self._sent = self._events = 0

    @property
    def runner(self):
        return self._runner

    @runner.setter
    def runner(self, r) -> None:                          # a scenario that makes a new runner (restart) rebinds the engine
        self._runner = r
        if TEMPORAL:
            self._engine_for(r)

    def _engine_for(self, r) -> None:
        import signal
        import socket
        import time
        import golden_guard
        from services.orchestrator.temporal_worker import Engine
        if self._server is None:
            for attempt in range(3):                      # a port another process took meanwhile: new ports, again
                if self._start_server():
                    break
            else:
                raise RuntimeError(f"{self.name}: the Temporal dev server did not start (3 tries) — {self._server_log()}")
        if self._engine is not None:
            self._engine.stop()
        # heartbeat_s: a task the previous engine took and lost (a rebind on the same server) is retried in ~8 s
        self._engine = Engine(r, address=f"127.0.0.1:{self._port}", tick_s=0.2, hold=True,
                              heartbeat_s=2.0).start(start_server=False)

    def _start_server(self) -> bool:
        """One Temporal dev server on two free ports — both sockets open while choosing (closed one by one, the OS may
        give the same port twice: the server then never starts). False = it exited / did not listen within 30 s."""
        import signal
        import socket
        import tempfile
        import time
        import golden_guard
        socks = [socket.socket() for _ in range(2)]
        try:
            for s in socks:
                s.bind(("127.0.0.1", 0))
            ports = [s.getsockname()[1] for s in socks]
        finally:
            for s in socks:
                s.close()
        self._port = ports[0]
        golden_guard.ALLOWED_PORTS.update(ports)          # the golden's own server: reachable, nothing else local is
        self._log = tempfile.TemporaryFile()
        self._server = golden_guard.REAL_POPEN(
            [os.environ["DUTI_TEMPORAL_BIN"], "server", "start-dev", "--ip", "127.0.0.1", "--port", str(ports[0]),
             "--ui-port", str(ports[1]), "--headless", "--log-level", "error"],
            stdin=subprocess.DEVNULL, stdout=self._log, stderr=subprocess.STDOUT, start_new_session=True)
        self._kill = lambda: golden_guard.REAL_KILL(self._server.pid, signal.SIGTERM)
        end = time.monotonic() + 30
        while time.monotonic() < end:
            if self._server.poll() is not None:           # exited (a port in use…)
                return False
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", ports[0])) == 0:
                    return True
            time.sleep(0.2)
        try:
            self._kill()
        except OSError:
            pass
        self._server.wait(15)
        return False

    def _server_log(self) -> str:
        try:
            self._log.seek(0)
            return self._log.read().decode("utf-8", "replace")[-800:]
        except (OSError, AttributeError):
            return ""

    def settle(self) -> None:
        self._engine.settle(runs=1)                       # = one runner.tick(): gate open → 1 job → idle → gate closed

    def close(self) -> None:
        if self._engine is not None:
            self._engine.stop()
        if self._server is not None:
            try:
                self._kill()
            except OSError:
                pass
            self._server.wait(15)

    def new_runner(self, claude=None) -> Runner:
        r = Runner(self.store, self.line, "https://golden.example.test", "k", claude=claude or self.fake_claude,
                   script=self.fake_script)
        r.owner = "Uowner"
        return r

    # ---- fakes ----
    def fake_claude(self, prompt: str, _timeout: int) -> ClaudeResult:
        stage = prompt.split("stage `")[1].split("`")[0]
        jid = prompt.split("Job ")[1][:4]
        self.calls.append({"job": jid, "stage": stage, "prompt": prompt})
        job = self.data / jid
        episode = job / "series_episode.json"
        brief = job / "brief.json"
        if brief.is_file() and json.loads(brief.read_text(encoding="utf-8")).get("pipeline") == "animation":
            for f in STAGE_FILES[stage]:                   # a cartoon episode: its own files (P-4 #10)
                data = ANIM_CAPTION if f == "captions.md" else json.dumps(ANIM_FILES[f], ensure_ascii=False)
                (job / f).write_text(data, encoding="utf-8")
            (job / "line").mkdir(exist_ok=True)
            (job / "line" / f"{stage}.txt").write_text(f"tóm tắt {stage}", encoding="utf-8")
            return ClaudeResult(True, "done")
        for f in STAGE_FILES[stage]:
            data = from0001(f).read_text(encoding="utf-8")
            if f == "captions.md":
                if episode.is_file():
                    ep = json.loads(episode.read_text(encoding="utf-8"))
                    data = series_caption(ep["n"], ep["total"], ep["hashtag"])
                else:
                    data = GOOD_CAPTION
            if f == "proposal.json":
                d = json.loads(data)
                d["approval"] = {"status": "pending"}
                if episode.is_file():
                    d["selected_concept"] = "a2"
                data = json.dumps(d, ensure_ascii=False)
            if f == "script.json":
                d = json.loads(data)
                if episode.is_file():                      # the episode's script cites the episode's facts
                    mine = [x["id"] for x in json.loads((job / "research_brief.json").read_text(encoding="utf-8"))["facts"]]
                    for sec in d["sections"]:
                        sec["sources"] = mine[:1] if sec.get("sources") else []
                if self.qa_bad > 0:                        # QA must fail: a hook far longer than 5 s
                    self.qa_bad -= 1
                    d["sections"][0]["text"] = " ".join(["Bạn có biết rằng não bộ của chúng ta"] * 12)
                data = json.dumps(d, ensure_ascii=False)
            (job / f).write_text(data, encoding="utf-8")
        (job / "line").mkdir(exist_ok=True)
        (job / "line" / f"{stage}.txt").write_text(f"tóm tắt {stage}", encoding="utf-8")
        return ClaudeResult(True, "done")

    def fake_script(self, args, _log) -> int:
        self.ran.append([str(a) for a in args])
        jid = next(str(a) for a in args if re.fullmatch(r"\d{4}", str(a)))
        job = self.data / jid
        if str(args[0]).endswith("assets.sh"):
            shutil.copytree(from0001("assets"), job / "assets", dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("*.wav", "*.mp4"))
            shutil.copy(from0001("asset_manifest.json"), job / "asset_manifest.json")
        elif "studio.tools.edit" in args:
            shutil.copy(from0001("edit_decisions.json"), job / "edit_decisions.json")
        elif str(args[0]).endswith("anim.sh") and "voices" in args:      # a cartoon's voices / page / video (P-4 #10)
            (job / "assets" / "voice").mkdir(parents=True, exist_ok=True)
            (job / "assets" / "voice" / "timings.json").write_text(json.dumps({"lines": []}), encoding="utf-8")
        elif "studio.tools.anim_job" in args:
            (job / "build" / "anim").mkdir(parents=True, exist_ok=True)
            (job / "build" / "anim" / "index.html").write_text("<!doctype html><title>golden</title>", encoding="utf-8")
        elif str(args[0]).endswith("anim.sh") and "job-render" in args:
            (job / "final.mp4").write_bytes(b"golden mp4")
            (job / "qa").mkdir(exist_ok=True)
            (job / "qa" / "hook.jpg").write_bytes(b"golden jpg")
            (job / "render_report.json").write_text(json.dumps({"file": "final.mp4", "paths": [], "duration_s": 15.1, "checks": [],
                                                                "passed": True, "frames": [], "integrated_lufs": -14.0}), encoding="utf-8")
        elif str(args[0]).endswith("render.sh"):
            (job / "final.mp4").write_bytes(b"golden mp4")
            shutil.copy(from0001("render_report.json"), job / "render_report.json")
            shutil.copytree(from0001("qa"), job / "qa", dirs_exist_ok=True)
        return 0

    # ---- recording ----
    def snap(self, label: str, reply: str | None = None) -> None:
        jobs = {}
        for row in self.store.all():
            jid = row["job_id"]
            cps = {st: checkpoint.read(jid, st) for st in jobcli.stage_names(jid)}      # the job's own pipeline
            files = sorted(p.relative_to(self.data / jid).as_posix() for p in (self.data / jid).rglob("*")
                           if p.is_file() and not p.relative_to(self.data / jid).as_posix().startswith(("assets/", "qa/")))
            jobs[jid] = {"row": row, "checkpoints": {k: v for k, v in cps.items() if v}, "files": files}
        events = list(reversed(self.store.events(500)))
        step = {"step": label, "reply": reply, "jobs": jobs, "line": self.line.sent[self._sent:],
                "events": [{k: e[k] for k in ("job_id", "kind", "detail")} for e in events[self._events:]],
                "llm": [{"job": c["job"], "stage": c["stage"], "prompt": c["prompt"]} for c in self.calls],
                "ran": list(self.ran)}
        self.calls.clear()
        self.ran.clear()
        self._sent, self._events = len(self.line.sent), len(events)
        self.steps.append(step)

    def say(self, text: str) -> str:
        reply = self.runner.handle(parse_text(text), "Uowner")
        self.snap(f"LINE: {text}", reply)
        return reply

    def tap(self, data: str) -> str:
        reply = self.runner.handle(parse_postback(data), "Uowner")
        self.snap(f"postback: {data}", reply)
        return reply

    def tick(self, n: int = 1) -> None:
        for i in range(n):
            if TEMPORAL:                                  # the engine runs by itself: wait until it is idle
                self.settle()
                self.snap("tick → settled")
                continue
            ran = self.runner.tick()
            self.snap(f"tick → {ran}")


def series_caption(k: int, n: int, tag: str) -> str:
    tags = f"#giacngu #thieungu #trinho #taptrung #suckhoe #naobo #genz #kienthuc #sangtao {tag}"
    lst = lambda w: "\n".join(f"{i}. {w} câu thứ {['một', 'hai', 'ba', 'bốn', 'năm'][i - 1]}" for i in range(1, 6))  # noqa: E731
    return (f"## Tiêu đề\nPhần {k}/{n}: Giấc ngủ và não\n\n## TikTok\n{lst('Caption')}\nHashtags: {tags}\n\n"
            f"## Facebook Reels\n{lst('Caption dài')}\nHashtags: {tags}\n\n## YouTube Shorts\n"
            + "\n".join(f"{i}. Ngủ và não câu {i} #Shorts" for i in range(1, 6))
            + "\n\n## Mô tả YouTube\nVideo có dùng giọng đọc / hình ảnh do AI tạo.\nPhần trước / phần tiếp: (dán link khi đăng)\n"
            f"Hashtags: #shorts #giacngu #thieungu #trinho #taptrung #sangtao #suckhoe #naobo #genz {tag}\n\n"
            f"## 5 CTA kéo comment\n{lst('Comment cứu')}\n")


def to_music_choice(w: World) -> None:
    w.say("video Đêm nay khi bạn ngủ, não bạn làm gì?")
    w.tick()                                              # intake → research → proposal → wait for the angle
    w.tap("action=pick&job=0001&angle=a1")
    w.tick()                                              # script (auto QA) → scene_plan → ask for music


# ---- the 9 scenarios of SPEC P-4 -------------------------------------------------------------------------------------
def success() -> World:
    w = World("success")
    to_music_choice(w)
    w.tap("action=music&job=0001&pick=ai")
    w.tick()                                              # assets → wait for the contact sheet
    w.say("sửa #0001 ảnh tối quá, làm sáng hơn")         # free text at the contact sheet: refused, buttons offered
    w.tap("action=approve&job=0001")
    w.tick()                                              # edit → compose (auto) → package → done
    w.say("status #0001")
    return w


def revise() -> World:
    w = World("revise")
    w.say("video Mẹo ngủ ngon cho dân văn phòng")
    w.tick()
    w.say("sửa #0001 góc nhìn hài hước hơn, hook ngắn")  # feedback at the proposal gate
    w.tick()                                              # proposal again, with the note in the prompt
    w.tap("action=pick&job=0001&angle=a2")
    w.tick()
    return w


def cancel() -> World:
    w = World("cancel")
    w.say("video Vì sao mèo thích hộp giấy")
    w.tick()
    w.say("hủy #0001")                                    # asks to confirm
    w.say("hủy #0001 ok")
    w.tick()                                              # nothing runs any more
    w.say("resume #0001")                                 # cancelled stays cancelled
    return w


def quota() -> World:
    state = {"quota": True}
    w = World("quota")

    def claude(prompt, timeout):
        if state["quota"]:
            return ClaudeResult(False, "usage limit reached, resets 3pm", quota=True)
        return w.fake_claude(prompt, timeout)

    w.runner = w.new_runner(claude)
    w.say("video Ngủ trưa bao lâu là đủ")
    w.tick()                                              # → paused claude_quota with a resume time
    w.tick()                                              # not runnable before resume_at
    state["quota"] = False
    w.store.update("0001", resume_at=0)                   # the reset time came
    w.tick()                                              # resumes by itself up to the proposal
    return w


def daily_limit() -> World:
    w = World("daily_limit", env={"STUDIO_MAX_VIDEOS_PER_DAY": "1"})
    w.runner = w.new_runner()
    w.say("video Một: vì sao trời xanh")
    w.say("video Hai: vì sao biển mặn")                  # second video → tomorrow
    w.tick()                                              # 0001 runs to the proposal
    w.store.update("0002", state="queued", resume_at=None)   # a held-over job whose time came: still capped today
    w.tick()
    w.say("quota")
    w.say("resume #0002")                                 # the person insists → runs now
    w.tick()
    return w


def qa_failed() -> World:
    w = World("qa_failed")
    w.say("video Cà phê buổi chiều phá giấc ngủ ra sao")
    w.tick()
    w.qa_bad = 99                                         # every script attempt fails QA
    w.tap("action=pick&job=0001&angle=a1")
    w.tick()                                              # script retried, then failed: qa_failed + fixes on LINE
    w.say("cách sửa #0001")
    w.qa_bad = 0
    w.say("resume #0001")
    w.tick()                                              # passes now, goes on to the music question
    return w


def restart() -> World:
    w = World("restart")
    to_music_choice(w)
    w.tap("action=music&job=0001&pick=ai")
    w.store.update("0001", state="running", stage="assets")   # the machine stopped while assets.sh ran
    w.snap("machine stops during assets")
    requeued = recover_interrupted(w.store)
    w.runner = w.new_runner()                             # a new gateway process
    w.snap(f"recover_interrupted → {requeued}")
    w.tick()                                              # assets again (not from intake) → contact sheet
    return w


def music_swap() -> World:
    w = World("music_swap")
    copy0001(w.data / "0001")
    for st in jobcli.stage_names():                       # a finished job
        checkpoint.write("0001", st, "completed", gated=st in GATED, human_approved=True)
    (w.data / "0001" / "final.mp4").write_bytes(b"golden mp4")
    music = w.data / "music"
    music.mkdir()
    (music / "new.mp3").write_bytes(b"ID3golden")
    w.store.add("0001", "Uowner")
    w.store.update("0001", state="done")
    w.snap("finished job")
    w.say("nhạc #0001")                                   # the library list
    w.say("nhạc #0001 1 0:05")                            # reopen: cut the new track, assets --only music, contact sheet
    w.tick()
    w.say("duyệt #0001")
    w.tick()                                              # edit + render again, package
    w.say("giữ nhạc cũ #0001")                            # nothing to undo any more once released again
    return w


def series_run() -> World:
    from studio import series
    w = World("series")
    w.runner.cfg = {**w.runner.cfg, "music": {**w.runner.cfg.get("music", {}), "default_source": "ai"}}
    s = series.create("Giấc ngủ và bộ não", series.check_settings({"episodes": 3, "voice": "Mai Anh"}))
    plan = good_plan(3)
    claims = " · ".join(f["claim_vi"] for f in json.loads(from0001("research_brief.json").read_text(encoding="utf-8"))["facts"])
    for f in plan["research"]["facts"]:                   # job 0001's script says these numbers: every fact carries them
        f["claim_vi"] = f"{f['claim_vi']}: {claims}"
    series.apply(s["id"], plan, approve=True, by="golden")
    w.snap(f"series {s['id']} planned + approved")
    w.tick(4)
    w.say("series")
    return w


def animation() -> World:
    """SPEC P-4 #10 (Δ1.6b): one cartoon episode — script → animation_plan (a gate, opened by its QA: not in line.gates)
    → voices → compose → render → package, the tools faked like the media of the other flows."""
    w = World("animation")
    w.say("video Vì sao hamster phồng má")
    bf = w.data / "0001" / "brief.json"                   # what Tạo video → Hoạt hình does (POST /api/jobs pipeline=animation)
    bf.write_text(json.dumps({**json.loads(bf.read_text(encoding="utf-8")), "pipeline": "animation", "cast": ["niblet", "biscuit"],
                              "aspect": "9:16"}, ensure_ascii=False), encoding="utf-8")
    w.snap("brief → animation · niblet, biscuit · 9:16")
    w.tick()                                              # intake → research → proposal → wait for the angle
    w.tap("action=pick&job=0001&angle=a1")
    w.tick()                                              # script → animation_plan → voices → compose → render → package
    w.say("status #0001")
    return w


def good_plan(n=3):
    """Same plan as the source's tests/test_series.good_plan."""
    fact = lambda i: {"id": f"f{i:02d}", "claim_vi": f"Fact số {i} về giấc ngủ",                     # noqa: E731
                      "source": {"citation": "WHO (2023)", "url": f"https://who.int/x{i}"}, "evidence": "review",
                      "caveats": "chưa mở lại nguồn"}
    qs = ["Thức trắng 1 đêm não mất gì?", "Ngủ bù cuối tuần có cứu được não?", "Ngủ trưa bao lâu là vừa đủ?",
          "Cà phê buổi chiều phá giấc ngủ ra sao?", "Điện thoại trước khi ngủ hại não thế nào?"]
    nxt = ["ngủ bù cuối tuần có cứu được não", "ngủ trưa bao lâu là vừa đủ", "cà phê buổi chiều phá giấc ngủ",
           "điện thoại trước khi ngủ hại não"]
    eps = [{"n": i + 1, "title": f"Tập {i + 1}: {qs[i][:-1]}", "question": qs[i], "angle": "bóc mẽ huyền thoại",
            "fact_ids": [f"f{3 * i + 1:02d}", f"f{3 * i + 2:02d}", f"f{3 * i + 3:02d}"],
            "recap": "" if i == 0 else "Tập trước: thiếu ngủ làm não chậm.", "open_loop": "" if i == n - 1 else f"Vậy {nxt[i]}?"}
           for i in range(n)]
    return {"title": "Giấc ngủ và não", "hashtag": "#giacngucungnao",
            "research": {"topic": "Giấc ngủ", "researched_at": "2026-11-23", "facts": [fact(i) for i in range(1, 3 * n + 1)],
                         "avoid": [{"claim": "Ngủ 4 tiếng là đủ", "reason": "sai"}]},
            "episodes": eps}


SCENARIOS = [success, revise, cancel, quota, daily_limit, qa_failed, restart, music_swap, series_run, animation]
results = []
for fn in SCENARIOS:
    try:
        w = fn()
        results.append({"scenario": fn.__name__, "steps": w.steps})
    except Exception as e:                                 # a scenario that breaks is part of the golden too
        import traceback
        results.append({"scenario": fn.__name__, "error": f"{type(e).__name__}: {e}",
                        "trace": traceback.format_exc().splitlines()[-6:]})
    finally:
        while _WORLDS:
            _WORLDS.pop().close() if TEMPORAL else _WORLDS.pop()
OUT.write_text(json.dumps({"flows": results}, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
