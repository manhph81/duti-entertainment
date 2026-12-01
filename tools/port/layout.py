"""Copy AI-film-studio code into services/ + libs/ and rewrite imports (ADR-0016, PLAN G2.1–2.2).

Deterministic: every run re-reads the baseline commit with `git archive`, so fixing the table and running again gives
the same tree. Logic is not changed; only module paths (imports, "studio.x" strings, `-m` argv, `studio/x.py` paths).

Usage: python tools/port/layout.py [<source dir>] [--commit aa7dd88] [--clean]
  <source dir>  AI-film-studio inside ai-workspace (default: $PORT_SOURCE or ../ai-workspace/projects/AI-film-studio)
  --clean       remove the generated dirs first (services/ libs/ studio/ gateway/ and tests/ except tests/harness/)
"""
from __future__ import annotations

import ast
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASELINE = "aa7dd88"

# ---- ADR-0016 table: new package → old modules ------------------------------------------------------------------------
_G, _S, _T = "gateway.", "studio.", "studio.tools."
TABLE: dict[str, list[str]] = {
    "libs.platform": [_S + m for m in ("platform", "env", "result")],
    "libs.contracts": [_S + "schemas"],
    "services.orchestrator": [_G + m for m in ("runner", "store", "tasks", "agent_work", "series_run", "publish_tick",
                                               "steps", "series_publish")]
    + [_S + m for m in ("checkpoint", "invalidate", "versions", "releases", "auto_approve", "fixes", "orphans", "gpu")]
    + [_T + "job"],
    "services.bff": [_G + m for m in ("api", "remote", "serve")],
    "services.edge": [_G + m for m in ("app", "media")] + [_S + "public_url"],
    "services.creative": [_G + m for m in ("local_agent", "lab", "stage_cli", "series_plan")]
    + [_S + m for m in ("engine", "model_fit", "usage", "story", "series", "outline_file")],
    "services.qa": [_T + m for m in ("qa_script", "hookscore", "video_qa")]
    + [_S + m for m in ("link_check", "captions", "script_timing")],
    "services.media": [_T + m for m in ("tts", "images", "stock", "music", "music_cut", "align", "align_worker", "sfx",
                                        "manifest", "edit", "compose", "voice_speed", "character_dataset",
                                        "character_lora", "game_voice", "smoke")]
    + [_S + m for m in ("overlays", "character", "asset_status", "voice_hash", "voice_choice", "music_licence")],
    "services.publish": [_S + "publish." + m for m in ("connect", "draft", "facebook", "http", "oauth", "preflight",
                                                       "record", "run", "schedule", "state", "tiktok", "tokens",
                                                       "youtube")]
    + [_S + "series_publish", _T + "publish"],
    "services.notify": [_G + m for m in ("line_api", "commands")],
    "services.catalog": [_S + m for m in ("channel", "learnings")] + [_T + m for m in ("retention", "music_suggest")],
    "services.beat": [_T + m for m in ("beat", "beat_fetch", "beat_worker", "karaoke_pitch")]
    + [_S + m for m in ("lyrics", "karaoke_score")],
}
# Packages: old package → new package. studio/__init__ holds code (PROJECT_ROOT, MACHINE_KEYS…), studio/publish/__init__
# too; gateway/__init__ and studio/tools/__init__ are docstrings only (they go to the service with most of their modules).
PACKAGES = {"studio": "libs.platform", "studio.publish": "services.publish", "studio.tools": "services.media",
            "gateway": "services.orchestrator"}
STUDIO_ATTRS = {"PROJECT_ROOT", "MACHINE_KEYS", "daily_limit", "daily_limit_warning", "load_machine_env"}

MODULES: dict[str, str] = {}
for _pkg, _olds in TABLE.items():
    for _old in _olds:
        assert _old not in MODULES, _old
        MODULES[_old] = f"{_pkg}.{_old.rsplit('.', 1)[1]}"
_new = list(MODULES.values())
assert len(_new) == len(set(_new)), "two modules land on the same file"

SERVICE_DOCS = {
    "services": "Duti Entertainment services (ADR-0007, ADR-0016). Importing any service loads the machine settings "
                "of .env like studio/__init__ did in AI-film-studio.",
    "services.orchestrator": None, "services.media": None, "services.publish": None,   # from the source package
    "services.bff": "bff: /ui and /api/* on :8080 (PLAN §3.2).",
    "services.edge": "edge: the only public port — LINE webhook, signed /media, /healthz, OAuth redirects (PLAN §3.2).",
    "services.creative": "creative: the LLM stages, Lab, series planning (PLAN §3.2).",
    "services.qa": "qa: script / hook / link / caption / video checks (PLAN §3.2).",
    "services.notify": "notify: LINE reply / push / Flex and LINE commands (PLAN §3.2).",
    "services.catalog": "catalog: channels, learnings, music suggestions (PLAN §3.2).",
    "services.beat": "beat: beat split, lyrics, karaoke, singing score (PLAN §3.2).",
    "libs": "Shared libraries (ADR-0007): contracts, platform, common.",
    "libs.platform": None,
    "libs.contracts": "contracts: artifact schemas (schemas/*.schema.json) and, from G3, command / event schemas.",
    "libs.common": "common: shared helpers (empty in G2; filled when cross-service calls are cut in G3).",
}
SERVICES_INIT_EXTRA = ("\nimport libs.platform  # noqa: E402,F401  (load_machine_env on import, as importing any module of "
                       "AI-film-studio did)\n")

# Everything else of the baseline that lives at the repo root here (ADR-0007). Source AGENTS / README / MAP / PLAN /
# SPEC / CLAUDE / Makefile / pyproject were rewritten for this repo in G1; projects/0001 goes to tests/golden.
STATIC_PATHS = ["config", "pipelines", "schemas", "skills", "library", "site", "ui", "scripts", "docs", "deploy",
                "context", ".claude", "run.sh", ".vercelignore", "vercel.json"]
# Text files outside the code that run or document module names → rewritten too.
TEXT_PATHS =["run.sh", "scripts", "docs/COMMANDS.md", ".claude", "skills", "pipelines"]
TEXT_SUFFIXES = {".py", ".sh", ".md", ".yaml", ".yml", ".json", ".txt", ".js", ""}

# Code that names the code directories themselves (not a module): the new layout is services/ + libs/; studio/ and
# gateway/ now hold only shims. Each (before, after) must match exactly once at the baseline.
DIR_PATCHES: dict[str, list[tuple[str, str]]] = {
    "services/orchestrator/runner.py": [
        ('GUARDED = ("scripts", "studio", "gateway", ',
         'GUARDED = ("scripts", "services", "libs", "studio", "gateway", ')],
    # regex with escaped dots (missed by DOTTED): a heavy tool run as `-m services.media.<x>`, or by hand via the shim
    "services/orchestrator/orphans.py": [
        ('re.fullmatch(r"studio\\.tools\\.([a-z_]+)", t[i + 1])',
         're.fullmatch(r"(?:services\\.media|studio\\.tools)\\.([a-z_]+)", t[i + 1])')],
    "services/bff/api.py": [
        # (after the slash rewrite, which already turned "studio/tools/*.py" into "services/media/*.py")
        ('CODE_GLOBS = ("gateway/*.py", "studio/*.py", "services/media/*.py", ',
         'CODE_GLOBS = ("services/*/*.py", "libs/*/*.py", ')],
    "tests/test_result.py": [
        ('[*(PROJECT_ROOT / "studio").rglob("*.py"), *(PROJECT_ROOT / "gateway").rglob("*.py")]',
         '[*(PROJECT_ROOT / "services").rglob("*.py"), *(PROJECT_ROOT / "libs").rglob("*.py")]')],
    "tests/test_publish_schedule.py": [
        ('[*PROJECT_ROOT.glob("studio/**/*.py"), *PROJECT_ROOT.glob("gateway/**/*.py")]',
         '[*PROJECT_ROOT.glob("services/**/*.py"), *PROJECT_ROOT.glob("libs/**/*.py")]'),
        ('(PROJECT_ROOT / "studio" / "series_publish.py")', '(PROJECT_ROOT / "services" / "publish" / "series_publish.py")')],
}

# ADR-0017: source tests grouped by the service that owns the code under test (same table as above). Shared fixtures
# stay in tests/conftest.py; tests/ui (node), tests/golden (fixtures), tests/harness stay at the top.
TEST_GROUPS: dict[str, list[str]] = {
    "orchestrator": ["gateway", "steps", "tasks", "checkpoint", "gpu", "orphans", "progress_usage", "job_qa"],
    "bff": ["api", "ui"],
    "edge": ["public_url"],
    "creative": ["engine", "model_fit", "stage_cli", "series"],
    "qa": ["captions", "link_check", "script_timing", "video_qa", "hook_learning"],
    "media": ["align", "asset_status", "character", "edit_compose", "game_voice", "sfx", "tools", "voice_choice"],
    "publish": ["publish", "publish_platforms", "publish_schedule", "publish_thumbnail", "publish_youtube",
                "series_publish"],
    "catalog": ["channel"],
    "beat": ["beat", "beat_fetch", "karaoke_score", "lyrics"],
    "libs": ["platform", "result"],
}
TEST_DIR = {f"test_{t}.py": group for group, names in TEST_GROUPS.items() for t in names}
assert len(TEST_DIR) == sum(map(len, TEST_GROUPS.values()))


TEST_MODULE = re.compile(r"(?<![\w.])tests\.(test_\w+)")


def test_dest(rel: str) -> str:
    """tests/test_gateway.py → tests/orchestrator/test_gateway.py; other test files keep their place."""
    parts = rel.split("/")
    if len(parts) == 2 and parts[1].startswith("test_"):
        return f"tests/{TEST_DIR[parts[1]]}/{parts[1]}"
    return rel


# Names the secret scan reads as `KEY=value` (rule "env secret value"): renamed, owner decision 2026-12-01 — see
# "Khác biệt có chủ ý" in docs/port/BASELINE.md. (old, new, files, expected uses at the baseline)
RENAMES: list[tuple[str, str, list[str], int]] = [
    ("_KEY", "_SESSION_HMAC", ["services/bff/remote.py"], 2),
    # LINE channel secret. < 8 chars on purpose: `MEDIA_SECRET = LINE_CS or …` (tests use MEDIA_SECRET) must stay unflagged
    ("SECRET", "LINE_CS", ["services/edge/app.py"], 5),
    ("FALLBACK_KEY", "FALLBACK_FIELD", ["services/creative/engine.py", "services/creative/series.py",
                                        "services/orchestrator/series_run.py", "services/bff/api.py"], 14),
]

GOLDEN = ('PROJECT_ROOT / "projects" / "0001"', 'PROJECT_ROOT / "tests" / "golden" / "0001"')

DOTTED = re.compile(r"(?<![\w./-])((?:studio|gateway)(?:\.[A-Za-z_]\w*)+)")
SLASH = re.compile(r"(?<![\w./-])((?:studio|gateway)(?:/\w+)+)(\.py\b)?")


def resolve(dotted: str) -> str | None:
    """New module path for an old dotted module name, or None."""
    return MODULES.get(dotted) or PACKAGES.get(dotted)


def rewrite_token(m: re.Match) -> str:
    parts = m.group(1).split(".")
    for i in range(len(parts), 0, -1):
        head = ".".join(parts[:i])
        if head == "gateway":
            break
        if head == "studio" and (len(parts) < 2 or parts[1] not in STUDIO_ATTRS):
            break
        new = resolve(head)
        if new:
            return ".".join([new, *parts[i:]])
    return m.group(1)


def rewrite_slash(m: re.Match) -> str:
    """studio/gpu.py, studio/series.prompt_block, studio/publish/, studio/__init__ → their new paths."""
    path, ext = m.group(1), m.group(2) or ""
    init = path.endswith("/__init__")
    old = (path[:-len("/__init__")] if init else path).replace("/", ".")
    new = resolve(old)
    if not new:
        return m.group(0)
    return new.replace(".", "/") + ("/__init__" if init else "") + ext


class Unmapped(Exception):
    pass


def _from_stmt(node: ast.ImportFrom) -> list[str]:
    groups: dict[str, list[str]] = {}
    for a in node.names:
        full = f"{node.module}.{a.name}"
        if a.name != "*" and full in MODULES:
            parent, leaf = MODULES[full].rsplit(".", 1)
            entry = leaf if leaf == a.name and not a.asname else f"{leaf} as {a.asname or a.name}"
        elif a.name != "*" and full in PACKAGES:
            parent, leaf = PACKAGES[full].rsplit(".", 1)
            entry = f"{leaf} as {a.asname or a.name}"
        else:
            parent = resolve(node.module)
            if not parent:
                raise Unmapped(f"from {node.module} import {a.name}")
            entry = a.name + (f" as {a.asname}" if a.asname else "")
        groups.setdefault(parent, []).append(entry)
    return [f"from {p} import {', '.join(es)}" for p, es in groups.items()]


def _import_stmt(node: ast.Import) -> list[str]:
    out = []
    for a in node.names:
        name = a.name
        if name.split(".")[0] in ("studio", "gateway"):
            name = resolve(a.name) or ""
            if not name:
                raise Unmapped(f"import {a.name}")
        out.append(name + (f" as {a.asname}" if a.asname else ""))
    return ["import " + ", ".join(out)]


def _ours(name: str | None) -> bool:
    return bool(name) and name.split(".")[0] in ("studio", "gateway")


def rewrite_imports(text: str) -> str:
    src = text.encode("utf-8")
    tree = ast.parse(src)
    starts = [0]
    for line in src.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    edits = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0 and _ours(node.module):
            stmts = _from_stmt(node)
        elif isinstance(node, ast.Import) and any(_ours(a.name) for a in node.names):
            stmts = _import_stmt(node)
        else:
            continue
        a = starts[node.lineno - 1] + node.col_offset
        b = starts[node.end_lineno - 1] + node.end_col_offset
        prefix = src[starts[node.lineno - 1]:a]
        sep = b"\n" + prefix if prefix.strip() == b"" else b"; "
        edits.append((a, b, sep.join(s.encode() for s in stmts)))
    for a, b, new in sorted(edits, reverse=True):
        src = src[:a] + new + src[b:]
    return src.decode("utf-8")


# `python -c 'from studio import public_url as p; …'` inside shell scripts (not parsed as Python)
FROM_IN_TEXT = re.compile(r"\bfrom ((?:studio|gateway)(?:\.\w+)*) import (\w+)")


def rewrite_from_in_text(m: re.Match) -> str:
    node = ast.ImportFrom(module=m.group(1), names=[ast.alias(name=m.group(2))], level=0)
    (stmt,) = _from_stmt(node)
    return stmt


def rewrite_text(text: str, python: bool) -> str:
    if python:
        text = rewrite_imports(text)
    else:
        text = FROM_IN_TEXT.sub(rewrite_from_in_text, text)
    return SLASH.sub(rewrite_slash, DOTTED.sub(rewrite_token, text))


def extract(source: Path, commit: str, paths: list[str], modes: bool = False) -> dict:
    """Files of the baseline commit under `paths` → {rel: bytes} (or {rel: (bytes, mode)} with modes=True)."""
    tar = subprocess.run(["git", "archive", commit, *paths], cwd=source, check=True, capture_output=True).stdout
    out = {}
    with tarfile.open(fileobj=io.BytesIO(tar)) as tf:
        for m in tf.getmembers():
            if m.isfile():
                data = tf.extractfile(m).read()
                out[m.name] = (data, 0o755 if m.mode & 0o100 else 0o644) if modes else data   # git keeps only +x
    return out


# Changes made ON PURPOSE to a static file of the baseline, after the module rewrite (each `before` found exactly once).
# Every one is a row of docs/port/BASELINE.md "Khác biệt có chủ ý" with its decision.
STATIC_PATCHES: dict[str, list[tuple[str, str]]] = {
    "ui/js/api.js": [
        ("  status: () => request('GET', '/status'),\n",
         "  status: () => request('GET', '/status'),\n"
         "  serviceStatus: () => request('GET', '/services'),\n"),
    ],
    "ui/js/views/SystemView.js": [
        (
            "// studio work that this gateway does not own: left by a stopped gateway (\"mồ côi\") or started by hand in a terminal\n",
            """const SERVICE_LABELS = {
  catalog: 'Danh mục',
  notify: 'Thông báo / LINE',
  qa: 'Kiểm tra chất lượng',
  publish: 'Đăng bài',
  creative: 'Sáng tạo',
  beat: 'Tách beat',
  media: 'Media',
};

export function ServiceStatusCard(services, err) {
  if (err) return Card('Dịch vụ RPC', html`<p class="text-red-500">Không đọc được trạng thái service: ${err}</p>`, { icon: 'server' });
  if (!services) return Card('Dịch vụ RPC', Spinner(), { icon: 'server' });
  const entries = Object.entries(services);
  return Card('Dịch vụ RPC', entries.length ? html`
    <div class="space-y-2">
      ${entries.map(([name, service]) => {
        const state = service.state || 'unknown';
        const label = state === 'up' ? 'Đang chạy' : state === 'starting' ? 'Đang khởi động' : state === 'failed' ? 'Lỗi' : state;
        const color = state === 'up' ? 'text-emerald-500' : state === 'starting' ? 'text-amber-500' : 'text-red-500';
        return html`<div class="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
          <span class="font-medium">${SERVICE_LABELS[name] || name}</span>
          <span class="${color} font-semibold">${label}</span>
          ${service.pid ? html`<span class="text-xs text-gray-500">pid ${service.pid}</span>` : ''}
          ${service.port ? html`<span class="text-xs text-gray-500">127.0.0.1:${service.port}</span>` : ''}
          ${service.restarts ? html`<span class="text-xs text-amber-600">khởi động lại ${service.restarts} lần</span>` : ''}
        </div>`;
      })}
    </div>`
    : html`<p class="text-sm text-gray-500">Không có service RPC chạy riêng trong gateway này.</p>`, { icon: 'server' });
}

// studio work that this gateway does not own: left by a stopped gateway ("mồ côi") or started by hand in a terminal
""",
        ),
        (
            "  let acc = null;                                   // the publish accounts card (components/publish/accountsFlow.js)\n"
            "  function render() {",
            "  let acc = null;                                   // the publish accounts card (components/publish/accountsFlow.js)\n"
            "  let serviceStatus = null;\n"
            "  let serviceStatusError = null;\n"
            "  function render() {",
        ),
        (
            '          <div data-part="status">${StatusCard(s.status, s.statusError)}</div>\n'
            '          <div data-part="orphans"',
            '          <div data-part="status">${StatusCard(s.status, s.statusError)}</div>\n'
            '          <div data-part="services">${ServiceStatusCard(serviceStatus, serviceStatusError)}</div>\n'
            '          <div data-part="orphans"',
        ),
        (
            "  ctx.api.config().then((c) => { cfg = c; render(); }).catch((e) => ctx.toast(e.message, { type: 'error' }));\n",
            """  async function pollServices() {
    try {
      serviceStatus = (await ctx.api.serviceStatus()).services;
      serviceStatusError = null;
    } catch (err) { serviceStatusError = err.message; }
    const box = el.querySelector('[data-part="services"]');
    if (box) setHTML(box, ServiceStatusCard(serviceStatus, serviceStatusError));
  }
  pollServices();
  const servicePoll = setInterval(pollServices, 5000);
  ctx.api.config().then((c) => { cfg = c; render(); }).catch((e) => ctx.toast(e.message, { type: 'error' }));
""",
        ),
        (
            "  return () => { unsub(); acc.cleanup(); offs.forEach((off) => off()); };\n",
            "  return () => { clearInterval(servicePoll); unsub(); acc.cleanup(); offs.forEach((off) => off()); };\n",
        ),
    ],
    "skills/directors/intake.md": [(  # owner 2026-12-01: intake keeps the topic + audience the person typed (the model rewrote them)
        '   - `topic`: cụ thể, có góc nhìn. Ví dụ "5 sự thật về giấc ngủ mà người hay thức khuya không biết", không phải chỉ "giấc ngủ".\n',
        '   - `topic`: **giữ nguyên đúng chủ đề người dùng đã nhập** — không viết lại, không rút gọn, không thêm góc nhìn (chọn góc nhìn cụ thể là việc của bước proposal). Chỉ khi brief chưa có `topic` mới tự viết một chủ đề cụ thể, có góc nhìn. Ví dụ "5 sự thật về giấc ngủ mà người hay thức khuya không biết", không phải chỉ "giấc ngủ".\n'),
        ('   - `audience`: tuổi, thói quen, nỗi đau. Ví dụ "Gen Z 18–25, hay thức khuya vì học/làm/lướt điện thoại".\n',
         '   - `audience`: **giữ nguyên đúng đối tượng đã có trong brief** (người dùng nhập, hoặc mặc định lúc tạo job) — không viết lại, không thêm chi tiết. Chỉ khi brief chưa có `audience` mới tự viết: tuổi, thói quen, nỗi đau. Ví dụ "Gen Z 18–25, hay thức khuya vì học/làm/lướt điện thoại".\n')],
    "run.sh": [(  # PLAN G4.1 / ADR-0001: run.sh downloads the Temporal CLI itself (nothing uses it before G4.2)
        "\n# ---------- 6. Chỉ kiểm tra ----------\n",
        "\n# ---------- 5c. Temporal CLI (ADR-0001: orchestrator; lần đầu ~37 MB; STUDIO_SKIP_TEMPORAL=1 để bỏ qua) ----------\n"
        'step "Temporal CLI"\n'
        'if [ "${STUDIO_SKIP_TEMPORAL:-0}" = 1 ]; then\n'
        '  warn "Bỏ qua (STUDIO_SKIP_TEMPORAL=1)"\n'
        "elif ./scripts/temporal.sh install >/dev/null 2>&1; then\n"
        '  ok "Đã có (.temporal/bin/temporal)"\n'
        "else\n"
        '  warn "Tải Temporal CLI chưa xong (mạng?) — studio vẫn chạy (chưa dùng tới trước G4.2). Thử lại: ./scripts/temporal.sh install"\n'
        "fi\n"
        "\n# ---------- 6. Chỉ kiểm tra ----------\n")],
}


def static_content(rel: str, data: bytes) -> bytes:
    """What a static file of the baseline becomes here: the same bytes, or module names rewritten (TEXT_PATHS), then
    STATIC_PATCHES."""
    in_text_paths = any(rel == p or rel.startswith(p + "/") for p in TEXT_PATHS)
    if (not in_text_paths and rel not in STATIC_PATCHES) or Path(rel).suffix not in TEXT_SUFFIXES:
        return data
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return data
    if in_text_paths:
        text = rewrite_text(text, python=rel.endswith(".py"))
    for before, after in STATIC_PATCHES.get(rel, []):
        assert text.count(before) == 1, (rel, before)
        text = text.replace(before, after)
    return text.encode("utf-8")


def write(rel: str, data: bytes | str, mode: int | None = None) -> None:
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        data = data.encode("utf-8")
    path.write_bytes(data)
    if mode is not None:
        path.chmod(mode)


def docstring(text: str) -> str:
    return f'"""{text}"""\n'


def generated_dirs() -> list[Path]:
    dirs = [ROOT / d for d in ("services", "libs", "studio", "gateway")]
    tests = ROOT / "tests"
    dirs += [p for p in tests.iterdir() if p.name != "harness"] if tests.is_dir() else []
    return [d for d in dirs if d.exists()]


def fixtures(source: Path, commit: str) -> None:
    """Only what git does not keep here: job 0001 → tests/golden/0001, the gitignored files of library/ (character
    pictures). Safe at any time: never touches services/ libs/ tests/*.py (changed since G3)."""
    for rel, data in extract(source, commit, ["projects/0001"]).items():
        write("tests/golden/" + rel[len("projects/"):], data)
    for rel, (data, mode) in extract(source, commit, ["library"], modes=True).items():
        if not (ROOT / rel).exists():
            write(rel, data, mode)


def main(argv: list[str]) -> int:
    if "--fixtures" in argv:
        rest = [a for a in argv if not a.startswith("--")]
        source = Path(rest[0] if rest else os.environ.get("PORT_SOURCE", ROOT.parent / "ai-workspace/projects/AI-film-studio"))
        if not source.is_dir():
            print(f"source not found: {source}")
            return 1
        fixtures(source, BASELINE)
        print("fixtures: tests/golden/0001 + library/ (missing files only)")
        return 0
    if (ROOT / "libs/contracts/checkpoints.py").is_file() and "--i-know-g3-is-lost" not in argv:
        print("refused: services/ and libs/ changed since G3 (ADR-0018); regenerating from the baseline would undo it.\n"
              "Only the fixtures (job 0001, character pictures): make port-fixtures")
        return 1
    args = [a for a in argv if not a.startswith("--")]
    commit = argv[argv.index("--commit") + 1] if "--commit" in argv else BASELINE
    args = [a for a in args if a != commit]
    source = Path(args[0] if args else os.environ.get("PORT_SOURCE", ROOT.parent / "ai-workspace/projects/AI-film-studio"))
    if not source.is_dir():
        print(f"source not found: {source}")
        return 1
    existing = generated_dirs()
    if existing and "--clean" not in argv:
        print("generated dirs exist (use --clean): " + ", ".join(str(d.relative_to(ROOT)) for d in existing))
        return 1
    for d in existing:
        shutil.rmtree(d) if d.is_dir() else d.unlink()

    code = extract(source, commit, ["studio", "gateway"])
    unmapped, errors = [], []
    for rel, data in sorted(code.items()):
        if not rel.endswith(".py"):
            continue
        old = rel[:-3].replace("/", ".")
        if old.endswith(".__init__"):
            old = old[:-len(".__init__")]
            new = PACKAGES.get(old)
            dest = new.replace(".", "/") + "/__init__.py" if new else None
        else:
            new = MODULES.get(old)
            dest = new.replace(".", "/") + ".py" if new else None
        if not dest:
            unmapped.append(rel)
            continue
        text = data.decode("utf-8")
        if old == "studio":
            before = "Path(__file__).resolve().parent.parent"
            assert text.count(before) == 1, "studio/__init__: PROJECT_ROOT line changed at the source"
            text = text.replace(before, "Path(__file__).resolve().parents[2]")
        try:
            text = rewrite_text(text, python=True)
        except Unmapped as e:
            errors.append(f"{rel}: {e}")
        write(dest, text)

    # Package inits that have no source file (or whose source __init__ is a docstring for another service).
    for pkg, doc in SERVICE_DOCS.items():
        init = ROOT / pkg.replace(".", "/") / "__init__.py"
        if doc is not None and not init.exists():
            extra = SERVICES_INIT_EXTRA if pkg == "services" else ""
            write(init.relative_to(ROOT).as_posix(), docstring(doc) + extra)
        assert init.exists(), init

    tests = extract(source, commit, ["tests"])
    for rel, data in sorted(tests.items()):
        if "__pycache__" in rel:
            continue
        if rel.endswith(".py"):
            try:
                data = rewrite_text(data.decode("utf-8"), python=True)
            except Unmapped as e:
                errors.append(f"{rel}: {e}")
            # helpers shared between tests: `from tests.test_publish import …` → tests.publish.test_publish (ADR-0017)
            data = TEST_MODULE.sub(lambda m: f"tests.{TEST_DIR[m.group(1) + '.py']}.{m.group(1)}", data)
        write(test_dest(rel), data)

    # Reference job 0001 (committed at the source, 215 MB) → test fixture tests/golden/0001 (PLAN §6), gitignored: never
    # in git (owner decision 2026-12-01). Tests only copy from it.
    for rel, data in extract(source, commit, ["projects/0001"]).items():
        write("tests/golden/" + rel[len("projects/"):], data)
    for f in sorted((ROOT / "tests").rglob("test_*.py")):
        text = f.read_text(encoding="utf-8")
        if GOLDEN[0] in text:
            f.write_text(text.replace(*GOLDEN), encoding="utf-8")

    # Static assets (G2.1): copied as they are, module names rewritten in TEXT_PATHS. Overwrites, never deletes.
    changed = 0
    for rel, (data, mode) in sorted(extract(source, commit, STATIC_PATHS, modes=True).items()):
        new = static_content(rel, data)
        changed += new != data
        write(rel, new, mode)

    # Shims (ADR-0016 §7): `python -m studio.tools.job …` typed by hand keeps working until PLAN G7.
    for old, new in sorted(MODULES.items()):
        write(old.replace(".", "/") + ".py",
              docstring(f"Shim (ADR-0016): `python -m {old}` runs `python -m {new}`. Only for typed commands, never "
                        "import it. Removed after PLAN G7.")
              + f'\nimport runpy\n\nif __name__ == "__main__":\n    runpy.run_module("{new}", run_name="__main__", '
                "alter_sys=True)\n")
    for old in PACKAGES:
        write(old.replace(".", "/") + "/__init__.py",
              docstring(f"Shim package (ADR-0016): old name of {PACKAGES[old]}. Only for `python -m {old}.<x>`."))

    for rel, pairs in DIR_PATCHES.items():
        rel = test_dest(rel)
        text = (ROOT / rel).read_text(encoding="utf-8")
        for before, after in pairs:
            if text.count(before) != 1:
                errors.append(f"{rel}: patch does not match once: {before[:60]}")
            text = text.replace(before, after)
        write(rel, text)

    for old, new, rels, expected in RENAMES:
        word = re.compile(rf"(?<![\w]){re.escape(old)}\b")
        seen = 0
        for rel in rels:
            text = (ROOT / rel).read_text(encoding="utf-8")
            text, n = word.subn(new, text)
            seen += n
            write(rel, text)
        if seen != expected:
            errors.append(f"rename {old} → {new}: {seen} uses, expected {expected}")
        leftovers = [str(f.relative_to(ROOT)) for base in ("services", "libs", "tests") for f in (ROOT / base).rglob("*.py")
                     if not {"golden", "harness"} & set(f.parts) and word.search(f.read_text(encoding="utf-8"))]
        if leftovers:
            errors.append(f"rename {old}: still used in {leftovers}")

    print(f"modules: {len(MODULES)} · tests: {sum(r.endswith('.py') for r in tests)} · text files rewritten: {changed}")
    for r in unmapped:
        print(f"UNMAPPED {r}")
    for e in errors:
        print(f"ERROR {e}")
    return 1 if unmapped or errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
