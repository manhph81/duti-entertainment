"""G0.3 goldens: record on AI-film-studio at the baseline, replay on this repo (SPEC P-2, P-4).

  kind api   tools/parity/golden_runner_src.py → tests/golden/api/source.json: 117 endpoints, 28 task kinds, 16 LINE commands
  kind flow  tools/parity/golden_flow_src.py   → tests/golden/api/flows.json: the 10 flows of P-4 to their end, fake LLM
             (job 0001's artifacts) + fake media; each step keeps job rows, checkpoints, LINE, events, commands, prompts

  python tools/parity/golden_api.py record [api|flow] [<source>]   run on the SOURCE → the golden file(s)
  python tools/parity/golden_api.py stable [api|flow] [<source>]   run twice on the source, list what differs (normalizer)
  python tools/parity/golden_api.py replay [api|flow]              run on THIS repo, compare with the golden (exit 1 on a diff)

Each run happens in a throw-away sandbox (a copy of the app without .env) with its own data dir: nothing of either
repo is written. The scenario is tools/parity/golden_runner_src.py, rewritten by the ADR-0016 table for this repo.
The golden is derived from the baseline commit + tests/golden/0001, both fixed: it is regenerated, not committed
(it holds job 0001 content, which stays out of git — owner decision 2026-12-01).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from port import layout  # noqa: E402

HERE = Path(__file__).parent
GUARD = HERE / "golden_guard.py"
# kind → (scenario written with the source names, golden file)
KINDS = {"api": (HERE / "golden_runner_src.py", ROOT / "tests/golden/api/source.json"),      # P-2 + LINE + tasks
         "flow": (HERE / "golden_flow_src.py", ROOT / "tests/golden/api/flows.json")}       # P-4: 10 flows, fake LLM
RUNNER, GOLDEN = KINDS["api"]
JOB0001 = ROOT / "tests/golden/0001"
# a runnable git checkout of the source, only to record a golden; gone since 2026-12-08 (ADR-0052) → golden frozen
DEFAULT_SOURCE = Path(os.environ["PORT_SOURCE"]) if os.environ.get("PORT_SOURCE") else None
TARGET_DIRS = ("services", "libs", "studio", "gateway", "config", "pipelines", "schemas", "skills", "library", "site", "ui",
               "scripts", "context", ".claude", "docs")

BEAT_ID = re.compile(r"(?<!\d)\d{8}-\d{6}-[0-9a-f]{4}(?![0-9a-f])")          # services/beat: <day>-<time>-<random>
COMPACT_TIME = re.compile(r"(?<!\d)\d{8}-\d{6}(?!\d)")                         # trash / file names: <day>-<hhmmss>
BASIC_ISO = re.compile(r"(?<!\d)\d{8}T\d{6}\d*Z?(?![\dA-Za-z])")                # history/<stage>-20261201T055222172323Z.json
ISO_TIME = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?")
DAY = re.compile(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)")
CLOCK = re.compile(r"(?<![\d:])\d{2}:\d{2}:\d{2}(?![\d:])")
# "tự chạy tiếp lúc 15:05 01/12": the day of a quota reset is today or tomorrow depending on when the run happens
# (resets 3pm, run at 15:02 → tomorrow); the hour stays. Also applied to the stored golden (expected_on_target).
RESUME_DAY = re.compile(r"(?<!\d)(\d{2}:\d{2}) \d{2}/\d{2}(?![\d/])")
HEX = re.compile(r"(?<![0-9a-f])[0-9a-f]{16,}(?![0-9a-f])")
# epoch s / ms / µs / ns as text — not digits inside a hex run (an HMAC sig "d1765432100…" is <HEX>, not d<EPOCH>…)
STAMP = re.compile(r"(?<![\da-f])(?:1[6-9]|20)\d{8}(?:\d{3}|\d{6}|\d{9})?(?![\da-f])")


def _epoch(x: float) -> bool:
    return any(lo <= abs(x) < lo * 10 for lo in (1e9, 1e12, 1e15, 1e18))


def normalize(obj, paths: dict[str, str], key: str = ""):
    """Remove what differs between two correct runs: sandbox paths, clock time, epochs, random hex."""
    if isinstance(obj, dict):
        if key == "timing":                        # wall-clock seconds of a job (total / work / wait…)
            return {k: "<SECONDS>" if isinstance(v, (int, float)) and not isinstance(v, bool) else normalize(v, paths, k)
                    for k, v in obj.items()}
        return {k: normalize(v, paths, k) for k, v in obj.items()}
    if isinstance(obj, list):
        return [normalize(v, paths, key) for v in obj]
    if isinstance(obj, bool) or obj is None:
        return obj
    if isinstance(obj, (int, float)):
        return "<EPOCH>" if _epoch(obj) else obj
    if isinstance(obj, str):
        if key == "sha256":
            return obj
        for real, mark in sorted(paths.items(), key=lambda kv: -len(kv[0])):
            obj = obj.replace(real, mark)
        obj = BEAT_ID.sub("<BEAT_ID>", obj)
        obj = COMPACT_TIME.sub("<STAMP>", obj)
        obj = BASIC_ISO.sub("<STAMP>", obj)
        obj = ISO_TIME.sub("<TIME>", obj)
        obj = DAY.sub("<DAY>", obj)
        obj = CLOCK.sub("<CLOCK>", obj)
        obj = RESUME_DAY.sub(r"\1 <DM>", obj)
        obj = STAMP.sub("<EPOCH>", obj)
        return HEX.sub("<HEX>", obj)
    return obj


# ---- sandboxes -------------------------------------------------------------------------------------------------------
def sandbox_source(source: Path | None, dest: Path) -> Path:
    if source is None or not source.is_dir():
        raise SystemExit("golden đóng băng ở baseline (ADR-0052): thư mục nguồn đã bị xoá, không còn .venv để ghi lại "
                         "golden — chỉ còn `replay`. Ghi lại cần một bản checkout chạy được: PORT_SOURCE=<thư mục>")
    files = layout.extract(source, layout.BASELINE, [".", ":(exclude)projects", ":(exclude)tests"], modes=True)
    for rel, (data, mode) in files.items():
        f = dest / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        f.chmod(mode)
    py = source / ".venv/bin/python"
    if not py.is_file():
        raise SystemExit(f"no venv at {source}/.venv (run `uv sync` there)")
    return py


def _baseline_library(source: Path | None = DEFAULT_SOURCE) -> set[str] | None:
    """library/ files of the baseline commit — character pictures included — from a source checkout, else from the
    file list of the snapshot in docs/port/ (ADR-0052); None when neither is there (the sandbox copies library/ as on
    disk). 2026-12-08: without it the migrated datasets (ADR-0042) leaked into GET /api/characters."""
    try:
        names = layout.open_source(source).all_files(layout.BASELINE)
    except (layout.SourceNotFound, subprocess.CalledProcessError):
        return None
    return {n for n in names if n.startswith("library/")}


def sandbox_target(dest: Path) -> Path:
    # what git would track; without .git (Docker `test` stage) every file outside the skipped dirs — same as secret_scan
    from secret_scan import files
    listed = [f.relative_to(ROOT).as_posix() for f in files(ROOT)]
    # library/: as on disk — character pictures are gitignored here but tracked at the source (they come from
    # `make port-layout`), and the studio reads the disk. Only the files the baseline tracks: after `make migrate`
    # (ADR-0042) the disk also holds the source's untracked datasets / LoRA runs, which the golden never saw.
    on_disk = [f.relative_to(ROOT).as_posix() for f in (ROOT / "library").rglob("*") if f.is_file()]
    tracked = _baseline_library()
    listed += [rel for rel in on_disk if tracked is None or rel in tracked]
    for rel in sorted(set(listed)):
        if rel.split("/")[0] in TARGET_DIRS and (ROOT / rel).is_file():
            f = dest / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, f)
    return Path(sys.executable)


def run(side: str, source: Path | None = DEFAULT_SOURCE, kind: str = "api", env_extra: dict | None = None) -> dict:
    if not (JOB0001 / "render_report.json").is_file():
        raise SystemExit(f"{JOB0001} missing (make port-layout)")
    source = Path(source).resolve() if source else None   # PORT_SOURCE may be relative; the run's cwd is the sandbox
    tmp =Path(tempfile.mkdtemp(prefix=f"duti-golden-{kind}-{side}-"))
    try:
        sandbox, data, home = tmp / "app", tmp / "data", tmp / "home"
        sandbox.mkdir()
        home.mkdir()
        python = sandbox_source(source, sandbox) if side == "source" else sandbox_target(sandbox)
        text = KINDS[kind][0].read_text(encoding="utf-8")
        if side == "target":
            text = layout.rewrite_text(text, python=True)
        (sandbox / "_golden_runner.py").write_text(text, encoding="utf-8")
        shutil.copy(GUARD, sandbox / "golden_guard.py")
        shutil.copy(HERE / "golden_service.py", sandbox / "golden_service.py")   # G5: a port as its own process
        out = tmp / "out.json"
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(home), "LANG": "C.UTF-8", "TZ": "UTC",
               "PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1", "STUDIO_DATA_DIR": str(data),
               "STUDIO_MUSIC_DIR": str(data / "music"), "STUDIO_ALIGN": "0", "STUDIO_LEARNINGS": str(tmp / "learn.md"),
               "LINE_CHANNEL_SECRET": "golden-channel-secret", "LINE_OWNER_USER_ID": "Uowner",
               "STUDIO_UI_TOKEN": "golden-ui-token", **(env_extra or {})}
        r = subprocess.run([str(python), str(sandbox / "_golden_runner.py"), str(sandbox), str(data), str(JOB0001),
                            str(out)], cwd=sandbox, env=env, capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            raise SystemExit(f"{side} run failed:\n{r.stderr[-4000:]}")
        result = json.loads(out.read_text(encoding="utf-8"))
        paths = {str(sandbox): "<ROOT>", str(data): "<DATA>", str(tmp): "<TMP>", str(home): "<HOME>"}
        # WSL2: messages also show a path as Windows opens it (\\wsl.localhost\<distro>\tmp\…, libs/platform)
        paths |= {real.replace("/", "\\"): mark for real, mark in paths.items()}
        return normalize(result, paths)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# Differences that follow from ADR-0016 (module names are longer / shorter here). Each one must show exactly these
# values (golden → here); anything else at that place is still a diff. Also listed in docs/port/BASELINE.md.
KNOWN = {
    # prompt of the script step embeds skills/directors/script.md: studio.tools.job → services.orchestrator.job (+9),
    # studio.tools.hookscore → services.qa.hookscore (−1), studio.tools.qa_script → services.qa.qa_script (−1)
    # (18121, 18128) at aa7dd88; the golden of 038b4f4 (ADR-0033): same +7
    # + 583 on purpose (owner 2026-12-06, no repetition): NO_REPEAT_LINE of local_agent.script_budget (270) + the line
    # "Không lặp" of skills/directors/script.md (313) — docs/port/BASELINE.md
    # + 144 (ADR-0050, 2026-12-07): the script schema embedded in the prompt has `sections[].chapter` (layout.STATIC_PATCHES)
    # + 511 (ADR-0053 K2, 2026-12-09): … and `sections[].show` (what a cartoon line names that the child should see)
    # + 177 (ADR-0053 K2b, 2026-12-09): … and `show.video` (a short clip when the motion is the point)
    # + 737 (owner 2026-12-10, job 0064): script_budget — a 3-sentence recipe, the TỰ KIỂM line, AVOID_LINE
    ".http[POST /api/lab/try].body.prompt_chars": (19028, 21187),
    # byte offset in the task log, whose first line is the argv: -m studio.platform → -m libs.platform.platform (+7)
    ".http[GET /api/tasks/1].body.next": (35, 42),
    # owner 2026-12-07: Truffle's voice chosen on Làm hoạt hình 2D → Nhân vật (layout.STATIC_OWN, docs/port/BASELINE.md)
    ".http[GET /api/anim].body.puppets[9].voice": ("Đoan Trang", "Trúc Ly"),
    # owner 2026-12-09 (SPEC): Nhân vật & phác thảo / sườn kịch bản ≤ 12000 ký tự (libs/contracts/series.OUTLINE_MAX)
    ".http[PUT /api/outline/extract?name=outline.txt].body.max": (6000, 12000),
}


# = services.creative.local_agent.NO_REPEAT_LINE (tests/harness/test_golden_api.py keeps the two equal)
NO_REPEAT_LINE = ("- MỖI section nói một ý MỚI, nối tiếp section trước: không nhắc lại chủ đề / câu hook ở các section sau, "
                  "một cụm 3 từ không dùng ở quá 2 section. Curiosity beat = chi tiết mới, đảo chiều hoặc câu hỏi cụ thể — "
                  "KHÔNG phải câu dẫn sáo “bất ngờ”, “không ngờ”, “khiến bạn…”.\n")

# Text of the code that differs from the source on purpose (each one a row of docs/port/BASELINE.md): the recorded
# golden gets the same change before the comparison.
INTENTIONAL_TEXT = [
    # owner 2026-12-01: the intake keeps the job's audience (services/catalog/channel.py prompt_block)
    ('- brief.audience và brief.tone viết theo hồ sơ kênh (cụ thể hơn nếu chủ đề cần).',
     '- brief.tone viết theo hồ sơ kênh (cụ thể hơn nếu chủ đề cần). brief.audience giữ nguyên như brief đã có (người dùng nhập, hoặc lấy từ hồ sơ kênh lúc tạo job).'),
    # owner 2026-12-06 (job 0007, no repetition): one more line in the syllable budget of the script prompt
    ('- Mọi section đều ghi subtitle_text (= narration nhưng số viết bằng chữ số, vd "40%").',
     NO_REPEAT_LINE + '- Mọi section đều ghi subtitle_text (= narration nhưng số viết bằng chữ số, vd "40%").'),
    # owner 2026-12-10: the intake keeps the topic the person entered — the # KÊNH block says so, and the runner puts it
    # back after the model's brief (services/orchestrator/runner.py BRIEF_KEPT_IF_SET); applied after the 12-01 line above
    ('brief.audience giữ nguyên như brief đã có (người dùng nhập, hoặc lấy từ hồ sơ kênh lúc tạo job).',
     'brief.audience giữ nguyên như brief đã có (người dùng nhập, hoặc lấy từ hồ sơ kênh lúc tạo job). brief.topic giữ nguyên '
     'đúng chủ đề người dùng nhập — hồ sơ kênh chỉ quyết giọng điệu và người xem, không đổi chủ đề.'),
    ('#0001 · Thức trắng 1 đêm, não mất gì?\nTiến độ 9/9', '#0001 · Đêm nay khi bạn ngủ, não bạn làm gì?\nTiến độ 9/9'),
    # owner 2026-12-10: channel doi-song renamed "Sống Khéo" → "Đời Sống", hashtag #doisong (library/channels/doi-song,
    # layout.STATIC_OWN)
    ('Sống Khéo', 'Đời Sống'),
    ('#songkheo', '#doisong'),
]


def flatten_flows(flows: dict) -> dict:
    """P-4 on an engine that runs by itself (Temporal, ADR-0022): a flow's whole sequence — LINE messages, events,
    commands run, prompts — and its jobs at the end, without the step boundaries of the threads' golden."""
    out = {}
    for f in flows["flows"]:
        if "error" in f:
            out[f["scenario"]] = {"error": f["error"]}
            continue
        steps = f["steps"]
        out[f["scenario"]] = {k: [x for s in steps for x in s[k]] for k in ("line", "events", "llm", "ran")} | \
            {"jobs": steps[-1]["jobs"]}
    return out


DUB_KINDS = {"dub_source": "Lồng tiếng truyện: tải video + tách lời (dub.sh source)",
             "dub_voices": "Lồng tiếng truyện: giọng đọc từng câu (dub.sh voices)",
             "dub_render": "Lồng tiếng truyện: render video (dub.sh render)"}


def expected_on_target(golden: dict) -> dict:
    """The source golden with module names / paths as they are here (ADR-0016), e.g. argv `-m services.media.x`."""
    text = layout.rewrite_text(json.dumps(golden, ensure_ascii=False), python=False)
    for before, after in INTENTIONAL_TEXT:               # docs/port/BASELINE.md "Khác biệt có chủ ý"
        text = text.replace(json.dumps(before, ensure_ascii=False)[1:-1], json.dumps(after, ensure_ascii=False)[1:-1])
    for rel, pairs in layout.STATIC_PATCHES.items():     # a skill patched here is embedded in the prompts it gives
        if rel.startswith("skills/"):
            for before, after in pairs:
                text = text.replace(json.dumps(before, ensure_ascii=False)[1:-1], json.dumps(after, ensure_ascii=False)[1:-1])
    out = _puppet_voice_en(_card_pipeline(_late_rules(json.loads(text))))
    for r in out.get("http", []):                        # ADR-0032 §5: config/studio.yaml anim.prompt_dir is "" here
        body = r.get("body")
        cfg = body.get("config") if isinstance(body, dict) else None
        anim = cfg.get("anim") if isinstance(cfg, dict) else None
        if isinstance(anim, dict) and "prompt_dir" in anim:
            anim["prompt_dir"] = ""
        plat = cfg.get("platforms") if isinstance(cfg, dict) else None
        if isinstance(plat, dict) and "max_s" in plat:         # ADR-0050: normal-video limits of YouTube / Facebook
            plat.setdefault("long_max_s", {"youtube": 3600, "facebook": 3600})
        tts = (cfg.get("tts") if isinstance(cfg, dict) else None) or (body.get("tts") if isinstance(body, dict) else None)
        if isinstance(tts, dict) and "syllables_per_s" in tts:  # ADR-0049: the English voice (config/studio.yaml tts.en)
            tts.setdefault("en", {"provider": "kokoro", "voice": "af_heart", "words_per_s": 2.5})
        kinds = body.get("kinds") if isinstance(body, dict) and str(r.get("req", "")).startswith("GET /api/tasks") else None
        if isinstance(kinds, dict):                           # ADR-0059: the 3 tasks of a story-dub job (lồng tiếng truyện)
            kinds.update(DUB_KINDS)
        cre = cfg.get("creative") if isinstance(cfg, dict) else None
        if isinstance(cre, dict) and "claude_api" not in cre:    # ADR-0013 keys: a save of the engine keeps them (2026-12-10)
            cre.update(_claude_api_keys())
        line = cfg.get("line") if isinstance(cfg, dict) else None
        if isinstance(line, dict) and "api_timeout_s" in line:   # owner 2026-12-07 (stream): total cap of a model still writing
            line.setdefault("model_total_timeout_s", 1800)
    return out


def _claude_api_keys() -> dict:
    """creative.claude_api_models + creative.claude_api as config/studio.yaml has them here (layout.STATIC_PATCHES,
    ADR-0013): Trạng thái → Engine & model rewrites only the engine keys of `creative:` (services/bff/api.py
    set_creative) — the source's save rewrote the whole block, and its config had no such keys."""
    import yaml
    after = next(b for a, b, *_ in layout.STATIC_PATCHES["config/studio.yaml"] if "claude_api_models:" in b)
    got = (yaml.safe_load("creative:\n" + after) or {}).get("creative") or {}
    return {k: got[k] for k in ("claude_api_models", "claude_api") if k in got}


CARD_KEYS = {"id", "topic", "view", "files_v", "via"}     # a job card (services/bff/api.py job_card)


def _card_pipeline(golden: dict) -> dict:
    """ADR-0060: every job card says its pipeline — a cartoon is a job GET /api/anim lists, any other shorts-viral."""
    cartoons = {j.get("id") for r in golden.get("http", []) if r.get("req") == "GET /api/anim" and isinstance(r.get("body"), dict)
                for j in (r["body"].get("jobs") or []) if isinstance(j, dict)}

    def walk(obj):
        if isinstance(obj, dict):
            out = {k: walk(v) for k, v in obj.items()}
            if CARD_KEYS <= out.keys() and "pipeline" not in out:
                kind = "animation" if out["id"] in cartoons else "shorts-viral"
                out = {"id": out["id"], "pipeline": kind, **{k: v for k, v in out.items() if k != "id"}}
            return out
        if isinstance(obj, list):
            return [walk(v) for v in obj]
        return obj
    return walk(golden)


def _puppet_voice_en(golden: dict) -> dict:
    """ADR-0062: GET /api/anim says each puppet's English (Kokoro) voice — puppet.json voice_en of library/ as on disk
    (the replay copies library/ from here; layout.STATIC_OWN), None where a puppet has none."""
    for r in golden.get("http", []):
        body = r.get("body")
        if str(r.get("req", "")).startswith("PUT /api/anim/puppet/") and isinstance(body, dict) and "voice" in body:
            body = {"puppets": [body]}                       # its answer says the voices too
        elif r.get("req") != "GET /api/anim":
            continue
        for p in (body.get("puppets") or []) if isinstance(body, dict) else []:
            if isinstance(p, dict) and "voice_en" not in p:
                f = ROOT / "library" / "puppets" / str(p.get("id")) / "puppet.json"
                try:
                    p["voice_en"] = json.loads(f.read_text(encoding="utf-8")).get("voice_en")
                except (OSError, ValueError):
                    p["voice_en"] = None
    return golden


def _late_rules(obj):
    """Normalising rules added after the golden was recorded, applied to it too (idempotent on normalised text)."""
    if isinstance(obj, dict):
        return {k: _late_rules(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_late_rules(v) for v in obj]
    return RESUME_DAY.sub(r"\1 <DM>", obj) if isinstance(obj, str) else obj


# Diffs of delta parts not ported yet (ADR-0033; PLAN Δ1.6a → Δ1.5 hoạt hình rối 2D, ADR-0032): the source golden of
# 038b4f4 has them, this repo not yet. The api replay leaves them aside; each pattern must still match a diff (else
# drop it — the part got ported), so nothing else can hide behind it.
PENDING_DIFFS: list[str] = []                     # Δ1.5 (4): the last one (kinds anim_*, TK-026…028) ported


def split_pending(d: list[str]) -> tuple[list[str], list[str], list[str]]:
    """(diffs left, diffs of PENDING_DIFFS, patterns that matched nothing)."""
    pats = [re.compile(p) for p in PENDING_DIFFS]
    hit = [p for p in pats if any(p.search(x) for x in d)]
    pending = [x for x in d if any(p.search(x) for p in pats)]
    return [x for x in d if x not in pending], pending, [p.pattern for p in pats if p not in hit]


def diff(a, b, where: str = "") -> list[str]:
    if type(a) is not type(b):
        return [f"{where}: {json.dumps(a, ensure_ascii=False)[:160]} ≠ {json.dumps(b, ensure_ascii=False)[:160]}"]
    if isinstance(a, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f"{where}.{k}: only in {'golden' if k in a else 'here'}")
            else:
                out += diff(a[k], b[k], f"{where}.{k}")
        return out
    if isinstance(a, list):
        out = [f"{where}: {len(a)} items ≠ {len(b)}"] if len(a) != len(b) else []
        for i, (x, y) in enumerate(zip(a, b)):
            label = x.get("req") or x.get("ln") or i if isinstance(x, dict) else i
            out += diff(x, y, f"{where}[{label}]")
        return out
    if a == b or KNOWN.get(where) == (a, b):
        return []
    return [f"{where}: {json.dumps(a, ensure_ascii=False)[:160]} ≠ {json.dumps(b, ensure_ascii=False)[:160]}"]


def summary(kind: str, g: dict) -> str:
    if kind == "api":
        return f"{len(g['http'])} calls · {len(g['line'])} LINE events · {len(g['spawned'])} commands"
    return " · ".join(f"{f['scenario']}: {len(f.get('steps', []))} steps" + (" ERROR" if "error" in f else "")
                      for f in g["flows"])


def main(argv: list[str]) -> int:
    cmd, rest = (argv[0], argv[1:]) if argv else ("", [])
    kinds = [k for k in rest if k in KINDS] or list(KINDS)
    rest = [a for a in rest if a not in KINDS]
    source = Path(rest[0]) if rest else DEFAULT_SOURCE
    bad = 0
    for kind in kinds:
        golden = KINDS[kind][1]
        if cmd == "record":
            g = run("source", source, kind)
            golden.parent.mkdir(parents=True, exist_ok=True)
            golden.write_text(json.dumps(g, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print(f"golden {kind}: {summary(kind, g)} → {golden}")
            bad += any("error" in f for f in g.get("flows", []))
        elif cmd == "stable":
            d = diff(run("source", source, kind), run("source", source, kind))
            print("\n".join(d[:60]) or f"stable {kind}: two source runs are identical after normalization")
            bad += bool(d)
        elif cmd == "replay":
            if not golden.is_file():
                raise SystemExit(f"{golden} missing: python tools/parity/golden_api.py record")
            d = diff(expected_on_target(json.loads(golden.read_text(encoding="utf-8"))), run("target", kind=kind))
            d, pending, unused = split_pending(d) if kind == "api" else (d, [], [])
            print("\n".join(d[:80]) or f"replay {kind}: identical to the golden"
                  + (f" ({len(pending)} diff(s) of delta parts not ported yet: PENDING_DIFFS)" if pending else ""))
            for p in unused:
                print(f"PENDING_DIFFS {p!r} matches no diff any more — drop it")
            bad += bool(d) or bool(unused)
        else:
            print(__doc__)
            return 2
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
