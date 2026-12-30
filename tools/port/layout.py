"""Copy AI-film-studio code into services/ + libs/ and rewrite imports (ADR-0016, PLAN G2.1–2.2).

Deterministic: every run re-reads the baseline commit with `git archive`, so fixing the table and running again gives
the same tree. Logic is not changed; only module paths (imports, "studio.x" strings, `-m` argv, `studio/x.py` paths).

Usage: python tools/port/layout.py [<source dir>] [--commit aa7dd88] [--clean]
  <source dir>  a git checkout of AI-film-studio (default: $PORT_SOURCE; none = the baseline snapshot kept in this
                repo, docs/port/source-<BASELINE>.tar.gz — the source folder itself is gone, ADR-0052)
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
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASELINE = "038b4f4"                                       # ADR-0033: sync point (was aa7dd88)

# ---- where the source is (ADR-0052) -----------------------------------------------------------------------------------
# The source's own folder is gone (ai-workspace cd5e26b, 2026-12-08, on purpose). Its baseline lives in THIS repo:
#   docs/port/source-<BASELINE>.tar.gz    the tree at the baseline minus projects/ (job data) and the character
#                                         pictures (maybe real people) — never changes
#   docs/port/source-<BASELINE>.files.txt every file of that tree, those left out included; line 1 = `# <full sha> …`
# A git checkout of the source (PORT_SOURCE=<dir>) is still read the old way: tests and other commits (port-delta).
SNAPSHOT = ROOT / f"docs/port/source-{BASELINE}.tar.gz"
SNAPSHOT_FILES = ROOT / f"docs/port/source-{BASELINE}.files.txt"


class SourceNotFound(RuntimeError):
    pass


def _matcher(paths: list[str]):
    """git-pathspec subset the tools use: `.`, a file or folder, `:(exclude)<file or folder>`."""
    inc, exc = [], []
    for p in paths:
        if p.startswith(":(exclude)"):
            exc.append(p[len(":(exclude)"):].rstrip("/"))
        elif p.startswith(":"):
            raise ValueError(f"pathspec not supported on the snapshot: {p}")
        else:
            inc.append(p.rstrip("/"))
    under = lambda rel, specs: any(s in ("", ".") or rel == s or rel.startswith(s + "/") for s in specs)  # noqa: E731
    return lambda rel: (not inc or under(rel, inc)) and not under(rel, exc)


class Snapshot:
    """The source at the baseline, read from the tarball kept in this repo (ADR-0052)."""

    def __init__(self, tar: Path = SNAPSHOT, listing: Path = SNAPSHOT_FILES):
        if not tar.is_file() or not listing.is_file():
            raise SourceNotFound(f"thiếu bản chụp nguồn {tar.name} / {listing.name} trong docs/port/ (ADR-0052)")
        self.tar, self.listing = tar, listing
        head, *self._all = listing.read_text(encoding="utf-8").splitlines()
        self.sha = head.split()[1]

    def _check(self, commit: str) -> None:
        if len(commit) < 7 or not self.sha.startswith(commit):
            raise SourceNotFound(f"bản chụp nguồn chỉ có baseline {self.sha[:7]}, không có {commit} (ADR-0052)")

    def _members(self):
        with tarfile.open(self.tar, "r:gz") as tf:
            for m in tf.getmembers():
                if m.isfile():
                    yield m, tf

    def files(self, commit: str) -> list[str]:
        self._check(commit)
        return sorted(m.name for m, _ in self._members())

    def all_files(self, commit: str) -> list[str]:
        """Every file of the baseline tree, also those the tarball leaves out (job data, character pictures)."""
        self._check(commit)
        return list(self._all)

    def extract(self, commit: str, paths: list[str], modes: bool = False) -> dict:
        self._check(commit)
        keep, out = _matcher(paths), {}
        for m, tf in self._members():
            if keep(m.name):
                data = tf.extractfile(m).read()
                out[m.name] = (data, 0o755 if m.mode & 0o100 else 0o644) if modes else data
        return out

    def read(self, commit: str, path: str) -> bytes:
        got = self.extract(commit, [path]).get(path)
        if got is None:
            raise FileNotFoundError(f"{path} không có ở {commit}")
        return got

    def __str__(self) -> str:
        return f"{self.tar.relative_to(ROOT).as_posix()} ({self.sha[:7]})"


@dataclass(frozen=True)
class SourceRepo:
    """A git checkout of the source (PORT_SOURCE): any commit, the old way."""
    repo: Path

    def git(self, *args: str, text: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True, text=text)

    def files(self, commit: str) -> list[str]:
        return sorted(self.git("ls-tree", "-r", "--name-only", commit).stdout.split())

    all_files = files

    def extract(self, commit: str, paths: list[str], modes: bool = False) -> dict:
        tar = self.git("archive", commit, *paths, text=False).stdout
        out = {}
        with tarfile.open(fileobj=io.BytesIO(tar)) as tf:
            for m in tf.getmembers():
                if m.isfile():
                    data = tf.extractfile(m).read()
                    out[m.name] = (data, 0o755 if m.mode & 0o100 else 0o644) if modes else data   # git keeps only +x
        return out

    def read(self, commit: str, path: str) -> bytes:
        return self.git("show", f"{commit}:./{path}", text=False).stdout

    def __str__(self) -> str:
        return str(self.repo)


def open_source(spec: "Snapshot | SourceRepo | Path | str | None" = None) -> "Snapshot | SourceRepo":
    """`spec` or PORT_SOURCE = a git checkout of the source; neither = the snapshot in this repo (ADR-0052)."""
    if isinstance(spec, (Snapshot, SourceRepo)):
        return spec
    text = str(spec or os.environ.get("PORT_SOURCE") or "")
    if not text:
        return Snapshot()
    if not Path(text).is_dir():
        raise SourceNotFound(f"{text}: không có thư mục này (bỏ PORT_SOURCE để dùng bản chụp nguồn trong docs/port/)")
    return SourceRepo(Path(text).resolve())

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

# Modules born in the source AFTER the baseline (ADR-0033: a delta is ported by tools/port/delta.py, code by hand) —
# where each goes, decided by its ADR. DELTA_PENDING: not ported yet (tests/harness/test_port_layout.py lets them miss).
DELTA_TABLE: dict[str, list[str]] = {
    # ec535f8 — hoạt hình rối 2D (ADR-0032)
    "services.media": [_S + m for m in ("puppet", "puppet_kit", "viseme", "anim_edit")] + [_T + m for m in ("anim_job", "puppet_make")],
    "services.qa": [_T + "qa_animation"],
}
DELTA_PENDING: set[str] = set()                  # Δ1.5 (3): every module of the delta is ported
# Inventory rows (EP / TK / UI / CLI) of the delta not ported yet: the tests that walk the inventory (app routes, CLI
# entry points, [cap: …] tags) skip them; tests/harness/test_port_layout.py keeps the set equal to those rows with no
# Đích. An ID leaves when its row gets a Đích (PLAN Δ1.5: hoạt hình rối 2D, ADR-0032).
DELTA_PENDING_ROWS: set[str] = set()              # Δ1.5 (3): CLI-060…062 · (4): EP-108…117, TK-026…028, CLI-058/059 · (5): UI-018

MODULES: dict[str, str] = {}
for _pkg, _olds in TABLE.items():
    for _old in _olds:
        assert _old not in MODULES, _old
        MODULES[_old] = f"{_pkg}.{_old.rsplit('.', 1)[1]}"
BASELINE_MODULES = dict(MODULES)                           # the ADR-0016 table proper (modules of the baseline)
for _pkg, _olds in DELTA_TABLE.items():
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
TEXT_PATHS =["run.sh", "scripts", "docs/COMMANDS.md", ".claude", "skills", "pipelines",
             # Δ1.6b: the puppet contract + example art are embedded in the puppet_make prompt (ADR-0016 names)
             "library/puppets", "library/animation", "docs/ANIMATION-PLAN.md"]
TEXT_SUFFIXES = {".py", ".sh", ".md", ".yaml", ".yml", ".json", ".txt", ".js", ".svg", ""}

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
# Test files born after the baseline (as DELTA_TABLE): ec535f8, ADR-0032
DELTA_TEST_GROUPS: dict[str, list[str]] = {
    "orchestrator": ["anim_runner"], "qa": ["qa_animation"], "media": ["anim_job", "puppet", "puppet_make", "viseme"],
}
TEST_DIR = {f"test_{t}.py": group for groups in (TEST_GROUPS, DELTA_TEST_GROUPS) for group, names in groups.items()
            for t in names}
assert len(TEST_DIR) == sum(map(len, TEST_GROUPS.values())) + sum(map(len, DELTA_TEST_GROUPS.values()))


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


def extract(source: "Snapshot | SourceRepo | Path | str | None", commit: str, paths: list[str],
            modes: bool = False) -> dict:
    """Files of the baseline commit under `paths` → {rel: bytes} (or {rel: (bytes, mode)} with modes=True).
    `source` None = the snapshot in this repo (ADR-0052)."""
    return open_source(source).extract(commit, paths, modes)


# Changes made ON PURPOSE to a static file of the baseline, after the module rewrite (each `before` found exactly once).
# Every one is a row of docs/port/BASELINE.md "Khác biệt có chủ ý" with its decision.
# (before, after, "delta"): a patch for text born after the baseline (ADR-0033) — applied where it is, skipped where the
# text is not there yet (the baseline's bytes); found more than once is still an error.
STATIC_PATCHES: dict[str, list[tuple[str, ...]]] = {
    # ADR-0053 K5 (2026-12-09): a channel made for children — YouTube selfDeclaredMadeForKids true (COPPA)
    "schemas/channel.schema.json": [
        ('    "draft": {"type": "boolean", "description": "true = sample content not reviewed yet: the profile is NOT applied to any job"}\n',
         '    "draft": {"type": "boolean", "description": "true = sample content not reviewed yet: the profile is NOT applied to any job"},\n'
         '    "made_for_kids": {"type": "boolean",\n'
         '                      "description": "Dành cho trẻ em (ADR-0053 K5): YouTube nhận selfDeclaredMadeForKids true — tắt bình luận, '
         'quảng cáo cá nhân hoá; caption không kêu gọi bình luận. Chỉ chủ kênh bật trên app (mặc định false)"}\n'),
    ],
    # ADR-0053 K6 (2026-12-09): a cartoon series of each kind — a lesson course is N lessons in a row
    "schemas/series.schema.json": [
        ('            "facts",\n            "story"\n          ],\n          "description": "facts = kiến thức có nguồn (research chung); story = truyện hư cấu nhiều tập (story_bible.json). Missing = facts"\n        },\n',
         '            "facts",\n            "story",\n            "lesson",\n            "values"\n          ],\n'
         '          "description": "facts = kiến thức có nguồn (research chung); story = truyện hư cấu nhiều tập (story_bible.json). Missing = facts. '
         'Hoạt hình cho bé (ADR-0053 K6): lesson = giáo trình N bài nối nhau, values = đạo đức & an toàn (research chung có nguồn)"\n        },\n'
         '        "lesson_kind": {"enum": ["letters", "numbers", "math", "recognize", null],\n'
         '                        "description": "mode lesson: chữ cái · chữ số / đếm · cộng trừ nhân chia · nhận biết"},\n'),
        ('          "beats": {\n',
         '          "lesson": {\n'
         '            "type": "object",\n'
         '            "description": "lesson mode (ADR-0053 K6): what this lesson teaches — the next lesson goes on from it",\n'
         '            "required": ["goal", "items"],\n'
         '            "additionalProperties": false,\n'
         '            "properties": {\n'
         '              "goal": {"type": "string", "minLength": 3, "maxLength": 300},\n'
         '              "items": {"type": "array", "minItems": 1, "maxItems": 12, "items": {"type": "string", "minLength": 1, "maxLength": 40}}\n'
         '            }\n'
         '          },\n'
         '          "beats": {\n'),
    ],
    "schemas/publish.schema.json": [
        ('          "ai_label": {"type": "boolean"},\n',
         '          "ai_label": {"type": "boolean"},\n'
         '          "made_for_kids": {"type": "boolean", "description": "youtube: đã khai Dành cho trẻ em (kênh made_for_kids, ADR-0053 K5)"},\n'),
    ],
    # Duti Paint moved to apps/game (ADR-0007, STATIC_MOVED — owner 2026-12-07): scripts / deploys read it there
    'scripts/game_deploy.sh': [
        ('# Đưa game Duti Paint (ui/duti_pain.html + giọng đọc AI)',
         '# Đưa game Duti Paint (apps/game/duti_pain.html + giọng đọc AI)'),
        ('VOICE="$ROOT/ui/games/duti_pain/voice"',
         'VOICE="$ROOT/apps/game/games/duti_pain/voice"'),
        ('[ -f "$ROOT/ui/duti_pain.html" ] || { echo "Không thấy ui/duti_pain.html" >&2; exit 1; }',
         '[ -f "$ROOT/apps/game/duti_pain.html" ] || { echo "Không thấy apps/game/duti_pain.html" >&2; exit 1; }'),
        ('cp "$ROOT/ui/duti_pain.html" "$OUT/index.html"',
         'cp "$ROOT/apps/game/duti_pain.html" "$OUT/index.html"'),
    ],
    'scripts/game_voice.sh': [
        ('# Giọng đọc cho game Duti Paint (ui/duti_pain.html)',
         '# Giọng đọc cho game Duti Paint (apps/game/duti_pain.html)'),
        ('# Kết quả: ui/games/duti_pain/voice/*.mp3',
         '# Kết quả: apps/game/games/duti_pain/voice/*.mp3'),
        ('# Câu đọc sai: ghi cách đọc vào ui/games/duti_pain/voice/say.json',
         '# Câu đọc sai: ghi cách đọc vào apps/game/games/duti_pain/voice/say.json'),
        # Duti Paint voice (2026-12-08): English words of the game read by Kokoro (ADR-0049)
        ('(VieNeu, giọng tts.voice) — macOS + WSL2.\n',
         '(VieNeu, giọng tts.voice; từ tiếng Anh:\n# Kokoro, giọng tts.en.voice) — macOS + WSL2.\n'),
        ('uv run --with "$VIENEU_PKG" --with soundfile python -m services.media.game_voice "$@"\n',
         '# Kokoro (ADR-0049): the English words of the game ("Apple", "Two ducks") — VieNeu reads them with Vietnamese sounds.\n'
         'uv run --with "$VIENEU_PKG" --with "$KOKORO_PKG" --with "$KOKORO_SPACY" --with soundfile python -m services.media.game_voice "$@"\n'),
    ],
    'scripts/ui_deploy.sh': [
        ('cp -R "$ROOT/ui" "$OUT/ui"\n',
         'cp -R "$ROOT/ui" "$OUT/ui"\ncp -R "$ROOT/apps/game/." "$OUT/ui/"   # game Duti Paint (apps/game, ADR-0007): vẫn ở /ui/duti_pain.html\n'),
    ],
    'deploy/vercel-ui/build.sh': [
        ('cp -R "$SRC" public/ui\n',
         'cp -R "$SRC" public/ui\n# game Duti Paint (apps/game, ADR-0007): vẫn ở /ui/duti_pain.html (CLI: ui_deploy.sh đã chép vào ui/)\n[ -d ../../apps/game ] && cp -R ../../apps/game/. public/ui/\n'),
    ],
    'vercel.json': [
        ('    { "src": "ui/**", "use": "@vercel/static" }\n',
         '    { "src": "ui/**", "use": "@vercel/static" },\n    { "src": "apps/game/**", "use": "@vercel/static" }\n'),
        ('    { "src": "/ui/", "dest": "/ui/index.html" },\n',
         '    { "src": "/ui/", "dest": "/ui/index.html" },\n    { "src": "/ui/(duti_pain\\\\.html|games/.+)", "dest": "/apps/game/$1" },\n'),
    ],
    '.vercelignore': [
        ('!/ui\n',
         '!/ui\n!/apps\n/apps/*\n!/apps/game\n'),
    ],
    # ADR-0049 (2026-12-07): an English job is read by Kokoro-82M — `tts --provider` picks the packages to load
    'scripts/assets.sh': [
        ('if want tts; then\n'
         '  step "1/4 Giọng đọc (VieNeu) — vài phút"\n'
         '  if [ -n "$VOICE" ]; then\n'
         '    run_step tts uv run --with "$VIENEU_PKG" --with soundfile python -m services.media.tts "$JOB" $FORCE --voice "$VOICE"\n'
         '  else\n'
         '    run_step tts uv run --with "$VIENEU_PKG" --with soundfile python -m services.media.tts "$JOB" $FORCE\n',
         'if want tts; then\n'
         '  # Video tiếng Anh (ADR-0049): Kokoro-82M đọc — hỏi engine trước khi nạp gói nào\n'
         '  TTS_PROVIDER="$(uv run python -m services.media.tts "$JOB" --provider 2>/dev/null | tail -n 1)" || TTS_PROVIDER=""\n'
         '  TTS_WITH=(--with "$VIENEU_PKG"); TTS_NAME="VieNeu"\n'
         '  if [ "$TTS_PROVIDER" = kokoro ]; then TTS_WITH=(--with "$KOKORO_PKG" --with "$KOKORO_SPACY"); TTS_NAME="Kokoro, tiếng Anh"; fi\n'
         '  step "1/4 Giọng đọc ($TTS_NAME) — vài phút"\n'
         '  if [ -n "$VOICE" ]; then\n'
         '    run_step tts uv run "${TTS_WITH[@]}" --with soundfile python -m services.media.tts "$JOB" $FORCE --voice "$VOICE"\n'
         '  else\n'
         '    run_step tts uv run "${TTS_WITH[@]}" --with soundfile python -m services.media.tts "$JOB" $FORCE\n'),
    ],
    # ADR-0043 (owner 2026-12-07): a single video can be a short fiction story — brief.mode, optional (old briefs = facts)
    "pipelines/shorts-viral.yaml": [
        ('    review: ["≥ 5 fact, mỗi fact có URL nguồn đã mở được", "caveats ghi rõ phạm vi", "≥ 3 góc khác nhau", "có danh sách avoid"]\n',
         '    review: ["≥ 5 fact, mỗi fact có URL nguồn đã mở được", "caveats ghi rõ phạm vi", "≥ 3 góc khác nhau", "có danh sách avoid"]\n    # Truyện ngắn hư cấu, video lẻ (brief.mode story, ADR-0043): research viết bối cảnh truyện — không fact, không nguồn\n    story:\n      skill: skills/directors/story_single.md\n      review: ["research_brief.story đủ: logline, ≥ 2 nhân vật có look tiếng Anh, 4–7 beats, ending", "facts trống, không nguồn", "3 cách kể có hook"]\n'),
    ],
    "schemas/animation.schema.json": [
        # ADR-0053 K1 (2026-12-09): character size, scene transitions
        ('    "height": {"type": "integer", "minimum": 240, "maximum": 3840},\n    "scenes": {',
         '    "height": {"type": "integer", "minimum": 240, "maximum": 3840},\n    "char_height": {"type": "number", "minimum": 0.1, "maximum": 0.5,\n                    "description": "a character\'s height as a part of the frame\'s height (ADR-0053: 0.24 when absent)"},\n    "scenes": {'),
        ('          "min_duration_s": {"type": "number", "minimum": 0, "maximum": 600},\n          "characters": {',
         '          "min_duration_s": {"type": "number", "minimum": 0, "maximum": 600},\n          "transition": {"enum": ["fade", "slide", "zoom", "wipe", "cut"],\n                         "description": "how this scene comes in over the one before (ADR-0053; fade when absent; the first scene has none)"},\n          "transition_s": {"type": "number", "minimum": 0.2, "maximum": 1.5, "description": "length of the transition (0.5 when absent)"},\n          "characters": {'),
        # ADR-0053 K2 (2026-12-09): note cards (a line of big text, no picture), the picture's licence
        ('            "items": {"type": "object", "required": ["image"], "additionalProperties": false,\n'
         '                      "properties": {"image": {"type": "string", "minLength": 1, "maxLength": 300},\n',
         '            "items": {"type": "object", "additionalProperties": false,\n'
         '                      "if": {"required": ["kind"], "properties": {"kind": {"const": "note"}}},\n'
         '                      "then": {"required": ["text"]}, "else": {"required": ["image"]},\n'
         '                      "properties": {"kind": {"enum": ["photo", "note"], "description": "photo (default): a real picture · note: a line of big text (ADR-0053)"},\n'
         '                                     "text": {"type": "string", "minLength": 1, "maxLength": 80, "description": "note: \\"Nước mưa + đá vôi → tan dần\\""},\n'
         '                                     "license": {"type": "string", "maxLength": 40},\n'
         '                                     "image": {"type": "string", "minLength": 1, "maxLength": 300},\n'),
        # ADR-0053 K2b (2026-12-09): a card plays a short muted clip over its picture (the clip's last frame)
        ('                                     "image": {"type": "string", "minLength": 1, "maxLength": 300},\n',
         '                                     "image": {"type": "string", "minLength": 1, "maxLength": 300},\n'
         '                                     "video": {"type": "string", "pattern": "\\\\.mp4$", "maxLength": 300,\n'
         '                                               "description": "K2b: a clip of ≤ 6 s, muted, played in the card from `at`; `image` = its last frame"},\n'),
        # ADR-0053 K3 (2026-12-09): the map background (background "map" + this block, services/media/maps.py)
        ('(0.5 when absent)"},\n          "characters": {',
         '(0.5 when absent)"},\n'
         '          "map": {"type": "object", "required": ["places"], "additionalProperties": false,\n'
         '                  "description": "with background \\"map\\" (ADR-0053): zooms from the whole map to the places, pins drop, the route draws",\n'
         '                  "properties": {"from": {"enum": ["vn", "world"], "description": "vn (default): Việt Nam + Biển Đông · world"},\n'
         '                                 "places": {"type": "array", "minItems": 1, "maxItems": 4, "items": {\n'
         '                                   "type": "object", "required": ["name", "lat", "lon"], "additionalProperties": false,\n'
         '                                   "properties": {"name": {"type": "string", "minLength": 1, "maxLength": 30},\n'
         '                                                  "lat": {"type": "number", "minimum": -90, "maximum": 90},\n'
         '                                                  "lon": {"type": "number", "minimum": -180, "maximum": 180},\n'
         '                                                  "country": {"type": "string", "pattern": "^[A-Z]{3}$",\n'
         '                                                              "description": "ISO 3166 alpha-3 of the place (QA: the pin must fall in it)"},\n'
         '                                                  "area_km": {"type": "number", "minimum": 30, "maximum": 2500,\n'
         '                                                              "description": "a region, not a point (\\"Tây Nhật Bản\\"): its centre + this radius, shown as a patch"}}}},\n'
         '                                 "route": {"type": "boolean", "description": "a line drawn from place to place, in order"},\n'
         '                                 "at": {"type": "number", "minimum": 0, "maximum": 30, "description": "seconds into the scene the zoom starts"},\n'
         '                                 "zoom_s": {"type": "number", "minimum": 0.6, "maximum": 3}}},\n'
         '          "characters": {'),
    ],
    "schemas/script.schema.json": [
        # ADR-0049 / ADR-0050 (2026-12-07): English story video · long story (chapters, same_image_as, long_max_s)
        ('          "action": {\n            "enum": ["bounce", "hop", "shake", "nod", "lean", "tremble"],\n            "description": "animation: a body move at the start of the line"\n          }\n',
         '          "action": {\n            "enum": ["bounce", "hop", "shake", "nod", "lean", "tremble"],\n            "description": "animation: a body move at the start of the line"\n          },\n          "chapter": {\n            "type": "integer",\n            "minimum": 1,\n            "description": "long story (ADR-0050): the chapter of research_brief.story.chapters this section tells"\n          }\n'),
        # ADR-0053 K2 (2026-12-09): `show` = what a cartoon line names that the child should see (a real picture)
        ('            "description": "long story (ADR-0050): the chapter of research_brief.story.chapters this section tells"\n          }\n',
         '            "description": "long story (ADR-0050): the chapter of research_brief.story.chapters this section tells"\n          },\n'
         '          "show": {\n            "type": "object",\n            "required": ["subject", "query"],\n            "additionalProperties": false,\n'
         '            "description": "animation (ADR-0053): what this line names that the child should see — a real picture is fetched (services/media/commons.py)",\n'
         '            "properties": {\n'
         '              "subject": {"type": "string", "minLength": 1, "maxLength": 60, "description": "Vietnamese name on the card (\\"Chim trĩ\\")"},\n'
         '              "query": {"type": "string", "minLength": 1, "maxLength": 120, "description": "words to search Wikimedia Commons (English / Latin: \\"Phasianus colchicus male\\")"}\n'
         '            }\n          }\n'),
        # ADR-0053 K2b (2026-12-09): a short muted clip instead of a picture when the motion matters
        ('              "query": {"type": "string", "minLength": 1, "maxLength": 120, "description": "words to search Wikimedia Commons (English / Latin: \\"Phasianus colchicus male\\")"}\n',
         '              "query": {"type": "string", "minLength": 1, "maxLength": 120, "description": "words to search Wikimedia Commons (English / Latin: \\"Phasianus colchicus male\\")"},\n'
         '              "video": {"type": "boolean", "description": "K2b: the motion is the point (a bird taking off, a cheetah running) — a clip of ≤ 6 s, muted; a picture when Commons has no free clip"}\n'),
    ],
    "schemas/scene_plan.schema.json": [
        # ADR-0049 / ADR-0050 (2026-12-07): English story video · long story (chapters, same_image_as, long_max_s)
        ('          "highlight_words": {"type": "array", "items": {"type": "string"}}\n',
         '          "highlight_words": {"type": "array", "items": {"type": "string"}},\n          "same_image_as": {"type": "string", "pattern": "^s[0-9]{2,3}$",\n                            "description": "long story (ADR-0050): show the picture of this earlier ai_image scene again (other motion), no new AI picture"}\n'),
        # ADR-0050 (2026-12-08): a 12-minute story needs > 100 scenes (job 0054: ~111) — scene ids s00–s999
        ('"id": {"type": "string", "pattern": "^s[0-9]{2}$"},', '"id": {"type": "string", "pattern": "^s[0-9]{2,3}$"},'),
    ],
    "schemas/research_brief.schema.json": [
        # ADR-0049 / ADR-0050 (2026-12-07): English story video · long story (chapters, same_image_as, long_max_s)
        ('        "beats": {"type": "array", "minItems": 1, "items": {"type": "string"}, "description": "what happens in this episode, in order"},\n',
         '        "beats": {"type": "array", "minItems": 1, "items": {"type": "string"}, "description": "what happens in this episode, in order"},\n        "chapters": {"type": "array", "minItems": 3, "maxItems": 6, "description": "long single story > 180 s (ADR-0050): beats grouped in chapters",\n                     "items": {"type": "object", "required": ["title", "beats", "question"], "additionalProperties": false,\n                               "properties": {"title": {"type": "string", "minLength": 1}, "beats": {"type": "array", "minItems": 1, "items": {"type": "string"}},\n                                              "question": {"type": "string", "description": "the small question left at the end of the chapter, answered in the next; empty in the last"}}}},\n'),
        # ADR-0053 K4 (2026-12-09): a cartoon lesson (letters, numbers, sums, things to recognize) has a plan, no facts
        ('    "gaps": {"type": "array", "items": {"type": "string"}},\n',
         '    "gaps": {"type": "array", "items": {"type": "string"}},\n'
         '    "lesson": {\n'
         '      "type": "object",\n'
         '      "description": "Cartoon lesson for young children (brief.mode lesson, ADR-0053 K4): what is taught, in order — no facts needed",\n'
         '      "required": ["kind", "goal", "items", "steps"],\n'
         '      "additionalProperties": false,\n'
         '      "properties": {\n'
         '        "kind": {"enum": ["letters", "numbers", "math", "recognize"]},\n'
         '        "goal": {"type": "string", "minLength": 3, "description": "what the child can do after the video"},\n'
         '        "items": {"type": "array", "minItems": 1, "maxItems": 12, "items": {"type": "string", "minLength": 1, "maxLength": 40},\n'
         '                  "description": "the letters / numbers / sums / things taught (\\"A\\", \\"3 + 2 = 5\\", \\"con voi\\")"},\n'
         '        "steps": {"type": "array", "minItems": 3, "items": {"type": "string"}, "description": "show → say together → ask → answer → praise…"},\n'
         '        "questions": {"type": "array", "items": {"type": "string"}, "description": "what the characters ask the child (a pause to answer after each)"}\n'
         '      }\n'
         '    },\n'),
        ('  "if": {"required": ["story"]},\n',
         '  "if": {"anyOf": [{"required": ["story"]}, {"required": ["lesson"]}]},\n'),
    ],
    "schemas/brief.schema.json": [
        ('    "aspect": {"enum": ["9:16", "16:9"], "description": "animation: video format (default 9:16)"}\n  }\n}',
         '    "aspect": {"enum": ["9:16", "16:9"], "description": "animation: video format (default 9:16)"},\n    "mode": {"enum": ["facts", "story"], "description": "facts = kiến thức có nguồn (default) · story = truyện ngắn hư cấu, video lẻ (ADR-0043)"}\n  }\n}'),
        # ADR-0050 (2026-12-07): a single 📖 story may run up to 720 s; every other brief stays ≤ 180 s
        ('    "duration_s": {"type": "integer", "minimum": 15, "maximum": 180},\n',
         '    "duration_s": {"type": "integer", "minimum": 15, "maximum": 720,\n                   "description": "15–180 s; a single 📖 story (mode story) up to 720 s (ADR-0050)"},\n'),
        ('video lẻ (ADR-0043)"}\n  }\n}',
         'video lẻ (ADR-0043)"}\n  },\n  "if": {"required": ["mode"], "properties": {"mode": {"const": "story"}}},\n  "else": {"properties": {"duration_s": {"maximum": 180}}}\n}'),
        # ADR-0053 K4 (2026-12-09): a cartoon for children is one of 4 kinds; lesson / values are cartoons only
        ('    "mode": {"enum": ["facts", "story"], "description": "facts = kiến thức có nguồn (default) · story = truyện ngắn hư cấu, video lẻ (ADR-0043)"}\n  },\n',
         '    "mode": {"enum": ["facts", "story", "lesson", "values"],\n'
         '             "description": "facts = kiến thức có nguồn (default) · story = truyện ngắn hư cấu, video lẻ (ADR-0043) · hoạt hình (ADR-0053 K4): story = kể chuyện cho bé, lesson = dạy học, values = đạo đức & an toàn"},\n'
         '    "lesson_kind": {"enum": ["letters", "numbers", "math", "recognize"],\n'
         '                    "description": "mode lesson: chữ cái · chữ số / đếm · cộng trừ nhân chia · nhận biết (con vật, xe cộ, đồ vật, màu, hình)"}\n'
         '  },\n'
         '  "allOf": [\n'
         '    {"if": {"required": ["mode"], "properties": {"mode": {"enum": ["lesson", "values"]}}},\n'
         '     "then": {"required": ["pipeline"], "properties": {"pipeline": {"const": "animation"}}}},\n'
         '    {"if": {"required": ["mode"], "properties": {"mode": {"const": "lesson"}}}, "then": {"required": ["lesson_kind"]},\n'
         '     "else": {"not": {"required": ["lesson_kind"]}}}\n'
         '  ],\n'),
    ],
    # ADR-0032 §5: the source wrote one machine's Windows path (rule 4.1 / 4.6) — the machine's value goes in .env
    "config/studio.yaml": [
        # ADR-0049 / ADR-0050 (2026-12-07): English story video · long story (chapters, same_image_as, long_max_s)
        ('  syllables_per_s: 4.75\n',
         '  syllables_per_s: 4.75\n  # Video tiếng Anh (ADR-0049): giọng Kokoro-82M trên máy (./scripts/tts_en.sh install). words_per_s đo lại ở spike\n  # (docs/spikes/en-tts.md) — dùng cho ngân sách lời của prompt + QA độ dài của script tiếng Anh.\n  en:\n    provider: kokoro\n    voice: af_heart\n    words_per_s: 2.5\n'),
        ('  max_s: {tiktok: 600, reels: 90, shorts: 180}   # TikTok 10 phút · Facebook Reels 90 giây · YouTube Shorts 3 phút\n',
         '  max_s: {tiktok: 600, reels: 90, shorts: 180}   # TikTok 10 phút · Facebook Reels 90 giây · YouTube Shorts 3 phút\n  # Video thường (truyện dài > 180 s, ADR-0050): YouTube / Facebook đăng dạng video thường, không phải Shorts / Reels\n  long_max_s: {youtube: 3600, facebook: 3600}\n'),
        ('  prompt_dir: "C:/Users/Administrator/Documents/AI/PROMPT"   # bảng thiết kế nhân vật; đường dẫn Windows tự đổi sang WSL · STUDIO_PROMPT_DIR trong .env ghi đè\n',
         '  prompt_dir: ""                  # bảng thiết kế nhân vật: đặt STUDIO_PROMPT_DIR trong .env của máy (ADR-0032)\n',
         "delta"),
        # owner 2026-12-07 (series S11, "Cách 2: stream"): api_timeout_s = silence limit, model_total_timeout_s = cap
        ('  api_timeout_s: 300            # model API (api:<account>:<model>) chưa trả lời sau 5 phút = đang kẹt quota / quá tải → chuyển model dự phòng (local_timeout_s chỉ cho Ollama)\n',
         '  api_timeout_s: 300            # model API (api:<account>:<model>) IM LẶNG 5 phút (không trả thêm chữ nào) = đang kẹt quota / quá tải → chuyển model dự phòng (local_timeout_s chỉ cho Ollama); gateway local-ai-agent bản cũ (không stream): là trần tổng\n  model_total_timeout_s: 1800   # model còn đang trả lời (stream) thì chờ tới trần này mới cắt\n'),
        # ADR-0013 / PLAN G8.6 (2026-12-07): Claude API — model aliases + prices, budget defaults
        ('  fallback_models: []   # model dự phòng (local-ai), thử lần lượt khi model lỗi 503 / quá tải / hết quota\n',
         '  fallback_models: []   # model dự phòng (local-ai), thử lần lượt khi model lỗi 503 / quá tải / hết quota\n  # Engine claude qua Claude API (ADR-0013, PLAN G8.6): chỉ khi chủ studio bật trên app (Trạng thái → Engine & model) và máy\n  # không có Claude CLI (không tự chuyển CLI → API trả tiền); key ANTHROPIC_API_KEY chỉ trong .env / secret store.\n  claude_api_models:   # bí danh (claude_model: opus | sonnet | haiku) → model id + giá USD / 1 triệu token; nâng model = sửa ở đây\n    opus: {id: claude-opus-5-5, input_usd_per_mtok: 4.0, output_usd_per_mtok: 20.0}\n    sonnet: {id: claude-sonnet-5-5, input_usd_per_mtok: 2.0, output_usd_per_mtok: 10.0}\n    haiku: {id: claude-haiku-5-5, input_usd_per_mtok: 0.1, output_usd_per_mtok: 0.5}\n  claude_api:\n    default_model: opus           # claude_model trống\n    daily_budget_usd: 2           # trần mặc định — chủ studio đặt lại trên app (projects/_owner/claude_api.json)\n    monthly_budget_usd: 20\n    max_tokens: 32000             # trần chữ trả lời mỗi lần gọi (stream)\n    estimate_output_tokens: 12000 # ước tính trước khi gọi: số token trả lời giả định, so với trần còn lại\n    effort: high                  # low | medium | high | xhigh | max\n    web_search_max_uses: 8        # chỉ bước research\n    web_search_usd_per_call: 0.01\n    refusal_fallback: true        # model từ chối (refusal) → API tự chạy lại bằng model dự phòng, tính giá dưới\n    fallback_usd_per_mtok: {input: 5.0, output: 25.0}\n'),
    ],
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
    'docs/COMMANDS.md': [  # ADR-0035 (thư mục PROMPT trên app) · ADR-0036 (tự đăng chọn lúc tạo), 2026-12-06
        # job 0056 (2026-12-09): a cartoon render that fails its length QA offers the same fixes as a story video
        ('- **QA trượt vì khung đen / mất tiếng / định dạng:** bảng job (và LINE "cách sửa") có nút **Chấp nhận rủi ro**; gợi ý chỉ ra cảnh cần làm lại ảnh / giọng.\n',
         '- **QA trượt vì khung đen / mất tiếng / định dạng:** bảng job (và LINE "cách sửa") có nút **Chấp nhận rủi ro**; gợi ý chỉ ra cảnh cần làm lại ảnh / giọng.\n- **Video dài / ngắn quá so với brief** (truyện và hoạt hình rối): ba nút **Chấp nhận rủi ro** · **Đọc nhanh ×…** (atempo, 0 token) · **Viết lại kịch bản**.\n  Hoạt hình: chấp nhận = mở bước Render; đọc nhanh = chạy lại Giọng nhân vật (không đọc TTS lại, chỉ đo + khớp miệng) → dựng → render.\n'),
        # ADR-0049 (2026-12-07): English voice spike — Kokoro install natively and in the compose stack
        ('./scripts/tts_test.sh vieneu --voice "Hải Đăng" --text-file cau.txt   # đọc câu của bạn\n',
         './scripts/tts_test.sh vieneu --voice "Hải Đăng" --text-file cau.txt   # đọc câu của bạn\n'
         './scripts/tts_en.sh install                        # giọng tiếng Anh Kokoro-82M (ADR-0049): tải gói + model ~330 MB (người dùng chạy)\n'
         './scripts/tts_en.sh spike                          # đo 3 giọng Kokoro + VieNeu đọc tiếng Anh → projects/_tts_en/ (docs/spikes/en-tts.md)\n'
         'docker compose exec gateway ./scripts/tts_en.sh install   # trong stack compose: vào volume duti-models (cần image mới có espeak-ng)\n'),
        ('Cột bảng thiết kế liệt kê ảnh trong thư mục PROMPT (`anim.prompt_dir`);',
         'Cột bảng thiết kế liệt kê ảnh trong thư mục PROMPT — chọn ngay trên app: **📁 Chọn thư mục** (duyệt thư mục trên máy: thư mục nhà, ổ C: ở WSL / ổ ngoài ở macOS; mỗi thư mục ghi số ảnh) → *Dùng thư mục này*, *Bỏ chọn* để về giá trị của config; lưu ở `config/studio.local.yaml` của máy (gitignore). Thứ tự: `STUDIO_PROMPT_DIR` trong `.env` (khi có thì app chỉ hiện, không đổi được) > chọn trên app > `anim.prompt_dir` của `config/studio.yaml`. Chỉ có ở profile `local` (`ops.machine`, ADR-0035);'),
        ('# A2: bảng thiết kế (thư mục PROMPT, config anim.prompt_dir) → nhân vật rối nháp\n',
         '# A2: bảng thiết kế (thư mục PROMPT: chọn trên app tab Nhân vật, hoặc STUDIO_PROMPT_DIR / anim.prompt_dir — ADR-0035) → nhân vật rối nháp\n'),
        ('   **Dừng tự đăng**, **Huỷ các lịch chưa phát**.\n',
         '   **Dừng tự đăng**, **Huỷ các lịch chưa phát**.\n5. **Tự đăng chọn lúc tạo (ADR-0036):** form *Tạo video* / *Tạo hoạt hình* có ô **📤 Tự đăng lên kênh khi xong** — chọn\n   nền tảng, quyền xem YouTube, đăng ngay hoặc hẹn giờ. Video xong → báo LINE; mở trang video (hoặc *Xem + sửa* tập hoạt\n   hình) → khung **📤 Tự đăng** → xem video rồi bấm **Duyệt & đăng**: trong ≤ 30 giây studio kiểm tra như hộp Đăng bài\n   (checklist coi như đã đồng ý) rồi đăng, caption số 1. Không đạt → khung ghi lý do, mở Đăng bài xử lý tay. *Tắt tự đăng*\n   bất cứ lúc nào trước khi đăng. Video ngang 16:9 bị chặn ở bước kiểm tra (chỉ nhận 1080×1920). Form *Tạo series* (và series\n   hoạt hình) có ô **Tự đăng các tập** = đúng cài đặt *Lịch đăng* ở mục 4, bật ngay sau khi tạo series (không cần duyệt từng tập).\n'),
        # owner 2026-12-07 (series S11, "Cách 2: stream"): api_timeout_s = silence limit, model_total_timeout_s = cap
        ('| `line.api_timeout_s` | `300` | Model API (`api:<tài khoản>:<model>`) chưa trả lời sau từng này giây = đang kẹt hạn mức / quá tải → chuyển sang model dự phòng (`local_timeout_s` chỉ dành cho Ollama trên máy) |\n',
         '| `line.api_timeout_s` | `300` | Model API (`api:<tài khoản>:<model>`) **im lặng** từng này giây (không trả thêm chữ nào, kể cả lúc chờ chữ đầu tiên) = đang kẹt hạn mức / quá tải → chuyển sang model dự phòng. Model còn đang trả lời thì không bị cắt (gateway local-ai-agent trả stream); gateway bản cũ: là trần tổng (`local_timeout_s` chỉ dành cho Ollama trên máy) |\n| `line.model_total_timeout_s` | `1800` | Trần tổng cho 1 lần gọi model qua gateway khi model vẫn đang trả lời (stream) |\n'),
        # PLAN G8.4 (ADR-0011, 2026-12-07): TOTP for the remote login (optional on the machine, required on hosting)
        ('   Đăng xuất: `POST /remote/logout`. Không bao giờ dùng mật khẩu này ở nơi khác; cổng 8081 (LINE) không có UI.\n',
         '   Đăng xuất: `POST /remote/logout`. Không bao giờ dùng mật khẩu này ở nơi khác; cổng 8081 (LINE) không có UI.\n'
         '4. **Mã TOTP (tuỳ chọn ở máy, bắt buộc ở bản hosting — PLAN G8.4):** `uv run python -m services.bff.remote totp-new` in\n'
         '   `STUDIO_REMOTE_TOTP=…` + link `otpauth://` → quét / dán vào app xác thực, thêm dòng đó vào `.env` (hosting: secret store) rồi\n'
         '   chạy lại. Từ đó đăng nhập cần thêm mã 6 số; mỗi mã dùng 1 lần. Bản hosting: thêm `STUDIO_SESSION_KEY` (≥ 32 ký tự) để phiên\n'
         '   không mất khi khởi động lại. Chi tiết: `docs/SECURITY.md` §4.\n'),
        # Duti Paint moved to apps/game (STATIC_MOVED, owner 2026-12-07)
        ('chạy `ui/duti_pain.html` trong sandbox',
         'chạy `apps/game/duti_pain.html` (địa chỉ vẫn `/ui/duti_pain.html`) trong sandbox'),
        ('- **Kết quả:** `ui/games/duti_pain/voice/*.mp3`',
         '- **Kết quả:** `apps/game/games/duti_pain/voice/*.mp3`'),
        ('ghi vào `ui/games/duti_pain/voice/say.json`',
         'ghi vào `apps/game/games/duti_pain/voice/say.json`'),
        # PLAN U5 (ADR-0010 §4): the Expo app on Vercel, 2026-12-07
        ('5. Địa chỉ tunnel 8080 đổi → chạy lại bước 3 với `--backend` mới.\n',
         '5. Địa chỉ tunnel 8080 đổi → chạy lại bước 3 với `--backend` mới.\n\n**App Duti mới (Expo) trên Vercel** — thay `ui_deploy.sh` từ PLAN U5 (ADR-0010 §4), cùng bước 1, 2, 4, 5 như trên:\n`make app-web` (dựng `apps/app/dist`) rồi `./scripts/app_deploy.sh --backend https://xxxx-8080.asse.devtunnels.ms --preview`\n(hoặc `--prod`; không tham số = chỉ dựng `dist/studio-app/` bằng `tools/app_vercel.py`). Mỗi trang của app một rewrite\n(`/ui/videos/<id>` → trang `videos/[id]` dựng sẵn), game Duti Paint ở `/ui/duti_pain.html` (sandbox), `/api` + `/remote` qua\ncùng proxy `deploy/vercel-ui/api/proxy.js`.\n'),
        # ADR-0051 (2026-12-08): MCP server of the studio for agents — section 15
        ('\n## Đổi mặc định: `config/studio.yaml`\n',
         '\n'
         '## 15. MCP cho agent: `services/bff/mcp` ([ADR-0051](adr/0051-studio-mcp-server.md))\n'
         '\n'
         'Agent (Claude Code, Codex…) đọc job / stage tiếp theo / trace / QA của studio qua MCP thay vì đọc thẳng `projects/`.\n'
         'Server chạy **stdio** (agent tự bật tiến trình), chỉ gọi `/api` của gateway đang chạy trên máy này. Studio phải bật trước:\n'
         '`./run.sh` hoặc `docker compose up`.\n'
         '\n'
         '```bash\n'
         'make setup                                                    # cài cả group agent (gói mcp) — lần đầu\n'
         'uv run --group agent python -m services.bff.mcp               # chạy tay để thử: chờ client MCP trên stdin (Ctrl+C thoát)\n'
         'DUTI_MCP_WRITE=1 uv run --group agent python -m services.bff.mcp   # + nhóm ghi\n'
         'DUTI_MCP_API=http://127.0.0.1:8090 uv run --group agent python -m services.bff.mcp   # gateway ở cổng khác (chỉ địa chỉ trên máy này)\n'
         '```\n'
         '\n'
         '- **Claude Code** (chạy trong repo, macOS hoặc trong WSL): `.mcp.json` ở gốc repo đã khai báo server `duti-studio`. Mở Claude Code\n'
         '  trong thư mục repo, chấp nhận server khi được hỏi, rồi xem bằng `/mcp`.\n'
         '- **Claude Code chạy trên Windows, repo trong WSL**: lệnh `uv` của `.mcp.json` không chạy được từ Windows. Thêm server riêng cho\n'
         '  máy này (không commit), từ thư mục repo:\n'
         '  `claude mcp add --scope local duti-studio -- wsl -d ubuntu --cd /home/<bạn>/projects/duti-entertainment -- bash -lc "uv run --group agent python -m services.bff.mcp"`\n'
         '  (`bash -lc` để có `uv` trong PATH của WSL).\n'
         '- **Codex** (`~/.codex/config.toml`, theo máy):\n'
         '  ```toml\n'
         '  [mcp_servers.duti-studio]\n'
         '  command = "uv"\n'
         '  args = ["run", "--group", "agent", "python", "-m", "services.bff.mcp"]\n'
         '  cwd = "/đường/dẫn/tới/duti-entertainment"\n'
         '  ```\n'
         '- **Bật nhóm ghi** cho riêng máy / phiên: thêm `"env": {"DUTI_MCP_WRITE": "1"}` vào server trong cấu hình của client\n'
         '  (không sửa `.mcp.json` đã commit).\n'
         '\n'
         '| Nhóm | Tool | Gọi |\n'
         '|---|---|---|\n'
         '| Đọc (luôn bật) | `studio_status` · `jobs_list` · `job_get` · `job_artifact` · `job_next` · `job_trace` · `script_qa` | `GET /api/status`, `/capabilities`, `/jobs`, `/jobs/{id}`, `/jobs/{id}/file/…` (chỉ artifact chữ trong danh sách), `/jobs/{id}/trace` |\n'
         '| Ghi (`DUTI_MCP_WRITE=1`) | `job_create` · `job_feedback` · `job_pause` · `job_resume` · `job_cancel` · `stage_run` | `POST /api/jobs` (không tự duyệt / tự đăng), `/jobs/{id}/action` (chỉ góp ý, dừng, chạy tiếp, huỷ), `/tasks` (chỉ `stage_run`, không `--auto`) |\n'
         '\n'
         '**Không có trong MCP:** duyệt, chọn góc, sửa bước, đăng bài, bật tự duyệt / tự đăng, xoá job, cài đặt, render / ảnh /\n'
         'train / cài model (lệnh lâu: `job_next` trả lệnh để người dùng chạy). Mọi request của MCP mang header\n'
         '`X-Studio-Client: mcp`: gọi route khác → 403 `[agent_forbidden]`; capability `agent.mcp` tắt (bản hosting) → 409\n'
         '`[feature_disabled]`. Việc agent làm ghi event `agent` (`AgentActed`, `by: agent`), xem ở *Sự kiện* của job.\n'
         '\n'
         '**Dấu hiệu chạy được:** trong Claude Code, `/mcp` hiện `duti-studio` ✔ với 7 tool (13 khi bật nhóm ghi); hỏi "job 0001\n'
         'đang ở bước nào" → agent gọi `job_next`. Studio tắt → tool trả "Studio chưa bật ở http://127.0.0.1:8080".\n'
         '\n'
         '## Đổi mặc định: `config/studio.yaml`\n'),
        # Duti Paint voice (2026-12-08): letters read by their sound, English words by Kokoro (ADR-0049)
        ('sẵn bằng VieNeu (giọng `tts.voice`, đọc được cả từ tiếng Anh như "Apple"); câu chưa có giọng AI thì dùng giọng của trình\n'
         'duyệt (trên Windows / WSL thường không có giọng Việt chuẩn).\n',
         'sẵn bằng VieNeu (giọng `tts.voice`); câu chưa có giọng AI thì dùng giọng của trình duyệt (trên Windows / WSL thường không\n'
         'có giọng Việt chuẩn). Chữ cái đứng riêng đọc theo **âm** như cô dạy lớp 1 ("B" → "bờ", "K" → "ca", "Y" → "i dài" — bảng\n'
         '`LETTER_SOUND` trong `services/media/game_voice.py`); từ tiếng Anh ("Apple", "Two ducks") đọc bằng giọng tiếng Anh\n'
         'Kokoro (`tts.en`, ADR-0049) rồi ghép với phần tiếng Việt trong cùng một file.\n'),
        ('- **Câu đọc sai** (vd muốn "B" đọc là "bê"): ghi vào `apps/game/games/duti_pain/voice/say.json`\n'
         '  `{"Chữ B! Bé hãy đọc theo cô: B!": "Chữ bê! Bé hãy đọc theo cô: bê!"}` rồi chạy lại — chỉ câu đó được đọc lại.\n',
         '- **Câu vẫn đọc sai** (vd muốn "B" đọc là "bê"): ghi vào `apps/game/games/duti_pain/voice/say.json`\n'
         '  `{"Chữ B! Bé hãy đọc theo cô: B!": "Chữ bê! Bé hãy đọc theo cô: bê!"}` rồi chạy lại — chỉ câu đó được đọc lại, VieNeu\n'
         '  đọc đúng chữ đã ghi (không đổi chữ cái, không tách tiếng Anh).\n'),
        # ADR-0053 K2 (2026-12-09): real pictures for a cartoon's cards
        ('uv run python -m services.qa.qa_animation <job>   # phân cảnh animation.json\n',
         'uv run python -m services.media.commons <job> [--force]   # ảnh thật cho `show` của kịch bản (Wikimedia Commons, CC0 / PD / CC BY / CC BY-SA) → media/illustrations/ + illustrations.json (ADR-0053; runner tự chạy trước bước Phân cảnh)\n'
         'uv run python -m services.media.maps ensure | status | fetch-build   # bản đồ Natural Earth (~3 MB) → library/animation/maps/vn.json + world.json cho phông "map" (ADR-0053 K3; ./run.sh và docker compose up (init) tự chạy ensure; STUDIO_SKIP_MAPS=1 bỏ qua; luôn có Hoàng Sa, Trường Sa của Việt Nam + Biển Đông)\n'
         'uv run python -m services.qa.qa_animation <job>   # phân cảnh animation.json (mỗi ảnh đã tải phải có thẻ, đúng tác giả + giấy phép; ghim bản đồ đúng nước)\n'),
    ],
    'docs/PUBLISH-PLAN.md': [  # ADR-0035 (thư mục PROMPT trên app) · ADR-0036 (tự đăng chọn lúc tạo), 2026-12-06
        ('\n## 8. Các bước làm\n',
         '\n## 7b. Tự đăng chọn lúc tạo video ([ADR-0036](adr/0036-auto-publish-on-create.md), 2026-12-06)\n\n- Form tạo video / hoạt hình: `POST /api/jobs` nhận `publish_auto: {platforms, privacy?, at?}` → `projects/<job>/publish_auto.json`\n  (schema `publish_auto`, `enabled_by: human`, `source: app`). LINE / agent không bật được.\n- Gateway (cùng nhịp PB7 / PB8, `services/orchestrator/auto_publish.py`): job chưa xong → chờ; xong mà bản cuối chưa được người\n  duyệt → `awaiting_approval` + báo LINE 1 lần; người bấm **Duyệt & đăng** (`POST /api/jobs/{id}/publish-auto/approve`) → preflight\n  (`confirmed=True`) → tác vụ `publish` với đúng tham số của hộp Đăng bài → `started`; preflight chặn → `blocked` + báo LINE.\n- API: `GET` / `PUT` / `DELETE /api/jobs/{id}/publish-auto`, `POST …/approve` (409 khi job chưa xong). App: ô trong form tạo,\n  khung *Tự đăng* ở trang video và trang *Xem + sửa* tập hoạt hình.\n- Series: ô *Tự đăng các tập* ở form tạo gọi `PUT /api/series/{sid}/publish` (mục 7) ngay sau khi tạo — không đổi PB8.\n\n## 8. Các bước làm\n'),
        # ADR-0053 K5 (2026-12-09): a channel for children declares it to YouTube
        ('`selfDeclaredMadeForKids=false`',
         '`selfDeclaredMadeForKids=false` (kênh có cờ `made_for_kids` gửi `true` — ADR-0053 K5)'),
    ],
    "skills/directors/animation_plan.md": [(  # owner 2026-12-06: 3–4 characters in 9:16 → puppet.arrange (two rows)
        '  - 3 nhân vật: 0.2 / 0.5 / 0.8, kèm `"scale": 0.82`.\n',
        '  - 3 nhân vật: 0.2 / 0.5 / 0.8, kèm `"scale": 0.82`.\n  - 3–4 nhân vật: chỉ cần ghi `x` theo thứ tự trái → phải. Đầu các nhân vật che nhau thì studio tự xếp hai hàng (hàng trước hai bên, hàng sau cao hơn, đứng giữa) để mặt ai cũng thấy.\n'),
        # ADR-0053 K1 (2026-12-09): smaller characters, 3–5 scenes, scene transitions, cards stay until the scene changes
        ('  - 3 nhân vật: 0.2 / 0.5 / 0.8, kèm `"scale": 0.82`.\n',
         '  - 3 nhân vật: 0.2 / 0.5 / 0.8 (cỡ mặc định đã nhỏ — không cần `scale`).\n'),
        ('## Vị trí và chuyển động\n\n',
         '## Vị trí và chuyển động\n\n- **Cỡ:** nhân vật đứng ở 1/3 dưới khung (~24 % chiều cao, [ADR-0053](../../docs/adr/0053-kids-animation.md)); nửa trên dành cho thẻ ảnh / bản đồ. Chỉ đặt `scale` khi một nhân vật cần to hơn (vd 1.3 khi cảnh không có thẻ và chỉ 1 nhân vật).\n'),
        ('Video 60 s thường có 2–3 cảnh, mỗi cảnh 4–10 câu.',
         'Video 60 s có **3–5 cảnh**, mỗi cảnh 3–8 câu — không để cả video một cảnh (ADR-0053): đổi phông, hoặc giữ phông mà đổi thẻ minh hoạ theo ý.'),
        ('- Tối đa 4 nhân vật một cảnh.',
         '- **Chuyển cảnh** (từ cảnh thứ 2): `"transition"` = `fade` (mặc định) · `slide` (đổi chỗ, đi tới nơi khác) · `zoom` (phóng vào chi tiết) · `wipe` · `cut` (chỉ khi cố ý giật mình). `"transition_s"` 0.2–1.5 (mặc định 0.5). Cảnh mới hiện đè lên cảnh cũ; giọng đọc không bị dời.\n- Tối đa 4 nhân vật một cảnh.'),
        ('- Chưa có ảnh thì **không** thêm thẻ.',
         '- Thẻ ở tới hết cảnh, chuyển cảnh mang nó đi; chỉ ghi `until` khi muốn cất thẻ sớm.\n- Chưa có ảnh thì **không** thêm thẻ.'),
        # ADR-0053 K2 (2026-12-09): the pictures fetched for the script's `show` must be on cards; note cards
        ('## Thẻ ảnh thật (không bắt buộc)\n',
         '## Thẻ minh hoạ ([ADR-0053](../../docs/adr/0053-kids-animation.md): ảnh đã tải là bắt buộc)\n'),
        ('- Chưa có ảnh thì **không** thêm thẻ. A8 sẽ lấy ảnh Wikimedia Commons có giấy phép.\n',
         '- **Ảnh thật đã tải:** trước khi viết, chạy `uv run python -m services.media.commons <job>` (runner tự chạy khi dùng model). '
         'Công cụ đọc `show` của script, tải ảnh Wikimedia Commons giấy phép tự do (CC0 / PD / CC BY / CC BY-SA) vào '
         '`media/illustrations/` và ghi `illustrations.json`. **Mỗi ảnh trong `items` = 1 thẻ** ở cảnh chứa section đó: chép '
         'nguyên `image` (= `file`), `caption`, `credit`, `source_url`, `license`; `at` gần lúc câu đó được nói. QA chặn khi thiếu '
         'hoặc ghi sai tác giả / giấy phép.\n'
         '- **Thẻ chữ** `{"kind": "note", "text": "Nước mưa + đá vôi → tan dần", "at": …}`: một dòng chữ to (≤ 80 ký tự) cho '
         'công thức, con số, từ khoá — không cần nguồn. Dùng cho thứ trong `missing` (Commons không có ảnh tự do) hoặc ý cần nhấn.\n'
         '- Một lúc chỉ 1 thẻ trên màn: thẻ sau đến thì ghi `until` cho thẻ trước (hoặc đặt ở cảnh khác).\n'
         '- Không có ảnh và không cần nhấn thì **không** thêm thẻ.\n'),
        # ADR-0053 K2b (2026-12-09): a clip card
        ('- Không có ảnh và không cần nhấn thì **không** thêm thẻ.\n',
         '- Không có ảnh và không cần nhấn thì **không** thêm thẻ.\n'
         '- **Thẻ phim** (K2b): mục của `illustrations.json` có `video` (đoạn ≤ 6 s, tắt tiếng) → chép thêm `video` vào thẻ; '
         '`image` là khung cuối của đoạn phim (thẻ dừng ở khung đó khi phim hết). Phim chạy từ `at`: đặt `at` đúng lúc câu đó '
         'được nói, để thẻ ở ≥ `video_s` giây.\n'),
        # ADR-0053 K3 (2026-12-09): the map background
        ('đồng tuyết cho chuyện mùa đông).\n',
         'đồng tuyết cho chuyện mùa đông).\n'
         '- **Phông bản đồ** (ADR-0053): câu nhắc tới **nơi chốn** (tỉnh, hang, núi, nước, đường đi của con vật) → một cảnh '
         '`"background": "map"` kèm `"map": {"from": "vn", "places": [{"name": "Quảng Bình", "lat": 17.47, "lon": 106.62, '
         '"country": "VNM"}], "route": false, "at": 0.3}`. Bản đồ zoom từ cả nước vào nơi đó, ghim rơi xuống, `route: true` vẽ '
         'đường nối các nơi theo thứ tự (đường di cư, đường đi). Nơi ở nước ngoài → `"from": "world"`. 1–4 nơi, `name` ≤ 30 ký tự, '
         '`country` mã ISO 3 chữ (QA chặn khi ghim rơi sai nước — ghi toạ độ thật, không đoán). Nói về **một vùng** chứ không '
         'phải một điểm ("phía Tây Nhật Bản", "miền Trung", "rừng Amazon") → tâm vùng + `"area_km"` (bán kính, 30–2500 km): '
         'vùng được tô đỏ nhạt, ví dụ `{"name": "Tây Nhật Bản", "lat": 34.6, "lon": 133.0, "country": "JPN", "area_km": 330}` '
         'với `"from": "world"`. Bản đồ luôn có Hoàng Sa, Trường Sa '
         '(Việt Nam) và Biển Đông; không tự vẽ thêm đường biên / tên vùng nào.\n'),
    ],
    "skills/directors/animation_script.md": [(  # ADR-0053 K2 (2026-12-09): `show` = what the child should see
        '| `sources`, `on_screen_text` | Như script.md (không cần `curiosity_beat`) |\n',
        '| `sources`, `on_screen_text` | Như script.md (không cần `curiosity_beat`) |\n'
        '| `show` *(câu nhắc tới lần đầu)* | Thứ bé cần **nhìn thấy**: con vật, đồ vật, địa danh, hiện tượng. `{"subject": "Chim trĩ", '
        '"query": "Phasianus colchicus male"}` — `subject` tiếng Việt, có trong lời câu này (chữ trên thẻ); `query` tiếng Anh / '
        'tên khoa học để tìm ảnh thật trên Wikimedia Commons. Mỗi thứ 1 lần, ở câu nhắc tới nó đầu tiên |\n'),
        ('   - `sections[]` theo bảng trên; để `start_s` / `end_s` = 0.\n',
         '   - `sections[]` theo bảng trên; để `start_s` / `end_s` = 0.\n'
         '   - **Giải mã: ghi `show`** cho mọi con vật / đồ vật / địa danh được nói tới (ADR-0053) — bé chưa từng thấy chim trĩ thì '
         'không hình dung được qua lời. Thường 2–5 thứ một video.\n'),
        # ADR-0053 K2b (2026-12-09): a short clip when the motion is the point
        ('không hình dung được qua lời. Thường 2–5 thứ một video.\n',
         'không hình dung được qua lời. Thường 2–5 thứ một video.\n'
         '   - **Chuyển động mới là điều cần xem** (chim cất cánh, báo săn chạy, tắc kè đổi màu, núi lửa phun) → thêm '
         '`"video": true` vào `show`: bé xem 1 đoạn phim ≤ 6 s, tắt tiếng (Commons không có phim tự do thì tự dùng ảnh). '
         'Tối đa 2 đoạn phim một video; con vật / đồ vật đứng yên thì để ảnh.\n')],
    "pipelines/animation.yaml": [(  # ADR-0053 K2 (2026-12-09): real pictures before the scene plan
        '    command: "uv run python -m services.qa.qa_animation {job}"\n',
        '    command: "uv run python -m services.media.commons {job} && uv run python -m services.qa.qa_animation {job}"\n'),
        ('      - "Mọi con số phải nằm trong research_brief; không dùng câu trong avoid"\n',
         '      - "Mọi con số phải nằm trong research_brief; không dùng câu trong avoid"\n'
         '      - "`show` {subject, query} ở câu nhắc tới lần đầu một con vật / đồ vật / địa danh: bé được xem ảnh thật (ADR-0053)"\n'),
        ('"thẻ ảnh (nếu có) ghi nguồn http(s)"]',
         '"thẻ ảnh (nếu có) ghi nguồn http(s)", "mỗi ảnh của illustrations.json có thẻ ở đúng cảnh, đúng tác giả + giấy phép"]'),
        # ADR-0053 K4 (2026-12-09): a cartoon for children — the stages of brief.mode story / lesson / values
        ('    review: ["≥ 5 fact, mỗi fact có URL nguồn đã mở được", "caveats ghi rõ phạm vi", "≥ 3 góc khác nhau", "có danh sách avoid"]\n',
         '    review: ["≥ 5 fact, mỗi fact có URL nguồn đã mở được", "caveats ghi rõ phạm vi", "≥ 3 góc khác nhau", "có danh sách avoid"]\n'
         '    # Hoạt hình cho trẻ em theo brief.mode (ADR-0053 K4, libs/contracts/kids.py): skill_extra ưu tiên hơn skill chung\n'
         '    story:\n'
         '      skill_extra: skills/directors/kids_story.md\n'
         '      review: ["research_brief.story: logline, nhân vật = dàn rối trong cast, 4–7 beats, ending có ý nghĩa nhẹ nhàng",\n'
         '               "facts trống, không nguồn", "≥ 3 cách kể", "không doạ, không bạo lực"]\n'
         '    lesson:\n'
         '      skill_extra: skills/directors/kids_lesson.md\n'
         '      review: ["research_brief.lesson: kind = brief.lesson_kind, goal, items vừa sức, ≥ 3 steps, questions",\n'
         '               "phép tính đúng", "≥ 3 cách dạy"]\n'
         '    values:\n'
         '      skill_extra: skills/directors/kids_values.md\n'
         '      review: ["≥ 3 quy tắc từ nguồn chính thống, URL đã mở được", "≥ 3 tình huống khác nhau", "không cảnh đáng sợ"]\n'),
        ('    review: ["3 concept khác nhau thật", "mỗi concept có vai cho từng nhân vật", "chỉ dùng nhân vật / phông có thật"]\n',
         '    review: ["3 concept khác nhau thật", "mỗi concept có vai cho từng nhân vật", "chỉ dùng nhân vật / phông có thật"]\n'
         '    story:\n'
         '      rules:\n'
         '        - "Mỗi concept: nhân vật chính (trong brief.cast), chuyện gì xảy ra, truyện kết thế nào (ý nghĩa nhẹ nhàng), phông dự kiến"\n'
         '        - "Chi phí: model sáng tạo; TTS + HyperFrames chạy trên máy = 0"\n'
         '    lesson:\n'
         '      rules:\n'
         '        - "Mỗi concept: ai dạy, ai học cùng bé, trò chơi / tình huống để dạy research_brief.lesson.items, phông dự kiến"\n'
         '        - "Chi phí: model sáng tạo; TTS + HyperFrames chạy trên máy = 0"\n'
         '    values:\n'
         '      rules:\n'
         '        - "Mỗi concept: tình huống, hậu quả nhẹ (không đáng sợ), cách làm đúng, ai nhắc quy tắc, phông dự kiến"\n'
         '        - "Chi phí: model sáng tạo; TTS + HyperFrames chạy trên máy = 0"\n'),
        ('    review: ["qa_script ≥ 85 và 0 lỗi chặn (gồm kiểm tra hội thoại: nhân vật / biểu cảm / tư thế có thật)"]\n',
         '    review: ["qa_script ≥ 85 và 0 lỗi chặn (gồm kiểm tra hội thoại: nhân vật / biểu cảm / tư thế có thật)"]\n'
         '    story:\n'
         '      skill_extra: skills/directors/kids_story.md\n'
         '      rules:\n'
         '        - "HỘI THOẠI: mỗi section là 1 câu của 1 nhân vật (`who` trong `cast`), có `emotion`, `pose`, có thể có `action`"\n'
         '        - "Kể đúng research_brief.story.beats theo thứ tự; nhân vật nói với nhau, không nói với người xem, không kêu gọi bình luận / theo dõi"\n'
         '        - "Từ dễ cho bé 3–8 tuổi, câu ngắn (1–2 câu con); không doạ, không bạo lực, không chê bai ngoại hình"\n'
         '        - "Câu cuối (kind cta): truyện kết, ý nghĩa nhẹ nhàng lộ ra qua lời nhân vật, không giảng dài"\n'
         '        - "Truyện hư cấu: không số liệu, sources để trống"\n'
         '        - "narration viết số bằng chữ (cho TTS); subtitle_text viết số bằng chữ số"\n'
         '        - "Thời lượng ước tính trong ±10% so với brief (đã tính cả lúc vào / ra cảnh, khoảng 1,3 s mỗi cảnh)"\n'
         '    lesson:\n'
         '      skill_extra: skills/directors/kids_lesson.md\n'
         '      rules:\n'
         '        - "HỘI THOẠI: mỗi section là 1 câu của 1 nhân vật (`who` trong `cast`), có `emotion`, `pose`, có thể có `action`"\n'
         '        - "Nhân vật ĐƯỢC nói với bé và hỏi bé; câu sau câu hỏi bắt đầu bằng lời đáp / khen"\n'
         '        - "Dạy đúng research_brief.lesson.items theo thứ tự, mỗi item nói ≥ 2 lần; chữ / số / phép tính ghi vào on_screen_text"\n'
         '        - "Phép tính phải đúng; nhận biết con vật / xe cộ / đồ vật: `show` ở câu nhắc tới lần đầu"\n'
         '        - "Không kêu gọi bình luận / theo dõi / đăng ký (video cho trẻ em)"\n'
         '        - "narration viết số bằng chữ (cho TTS); subtitle_text viết số bằng chữ số"\n'
         '        - "Thời lượng ước tính trong ±10% so với brief (đã tính cả lúc vào / ra cảnh, khoảng 1,3 s mỗi cảnh)"\n'
         '    values:\n'
         '      skill_extra: skills/directors/kids_values.md\n'
         '      rules:\n'
         '        - "HỘI THOẠI: mỗi section là 1 câu của 1 nhân vật (`who` trong `cast`), có `emotion`, `pose`, có thể có `action`"\n'
         '        - "Tình huống → hậu quả nhẹ (không đáng sợ) → cách làm đúng; quy tắc lấy từ research_brief.facts, có sources"\n'
         '        - "Câu cuối (kind cta) nhắc lại quy tắc, nói với bé, ngắn và dễ nhớ; các câu khác nhân vật nói với nhau"\n'
         '        - "Không kêu gọi bình luận / theo dõi / đăng ký (video cho trẻ em); không dùng câu trong avoid"\n'
         '        - "narration viết số bằng chữ (cho TTS); subtitle_text viết số bằng chữ số"\n'
         '        - "Thời lượng ước tính trong ±10% so với brief (đã tính cả lúc vào / ra cảnh, khoảng 1,3 s mỗi cảnh)"\n'),
        ('"mỗi ảnh của illustrations.json có thẻ ở đúng cảnh, đúng tác giả + giấy phép"]\n',
         '"mỗi ảnh của illustrations.json có thẻ ở đúng cảnh, đúng tác giả + giấy phép"]\n'
         '    lesson:\n'
         '      skill_extra: skills/directors/kids_lesson.md\n'
         '      rules:\n'
         '        - "Mỗi on_screen_text của script → 1 thẻ chữ (kind note) ở cảnh chứa câu đó"\n'
         '        - "Câu hỏi bé: pause_after 1,5–2 s để bé kịp trả lời"\n')],
    "skills/directors/script.md": [(  # owner 2026-12-06 (job 0007): no topic / teaser said again in every section
        "- **`narration`** là thứ TTS đọc,",
        "- **Không lặp:** mỗi section nói một ý mới, nối tiếp section trước — không nhắc lại chủ đề hay câu hook ở các section sau, "
        "một cụm 3 từ không dùng ở quá 2 section. Curiosity beat là chi tiết mới / đảo chiều / câu hỏi cụ thể, không phải câu dẫn "
        "sáo (\"sẽ khiến bạn bất ngờ\", \"không ngờ\"). QA cảnh báo `repetition`.\n"
        "- **`narration`** là thứ TTS đọc,")],
    "skills/directors/story_script.md": [(  # owner 2026-12-07: story craft of docs/prompts/story_en.md for series / story videos (SPEC nhật ký)
        '- **Câu ngắn** (≤ 25 âm tiết), động từ mạnh, ít tính từ.',
        '- **3 giây đầu quyết định:** `hook` là một sự việc cụ thể đang xảy ra (biến cố, đối đầu, phát hiện, câu thoại gây sốc)\n  khiến người xem phải biết chuyện gì tiếp theo. Không mở bằng câu sáo ("Bạn sẽ không tin…", "Câu chuyện có thật khiến…").\n- **Cảm xúc qua hành động + thoại:** nhân vật khựng lại, giật mình, nói lắp, câu thoại ngắn — thay vì người dẫn kể "anh ấy rất sốc".\n- **Mỗi section đẩy truyện đi tới**, căng thẳng tăng dần; bỏ mô tả thừa và chi tiết lặp.\n- **Manh mối của twist:** beats có manh mối cài sẵn thì kể rõ chi tiết đó (thoáng qua, không giải thích) để lúc twist lộ\n  người xem nhớ lại.\n- **Câu ngắn** (≤ 25 âm tiết), động từ mạnh, ít tính từ.')],
    "skills/directors/scene_plan.md": [(  # owner 2026-12-07: story craft of docs/prompts/story_en.md for series / story videos (SPEC nhật ký)
        'cùng một buổi / một nơi thì cùng trang phục (khối SERIES trong prompt).\n',
        'cùng một buổi / một nơi thì cùng trang phục (khối SERIES trong prompt).\n  Truyện (series hoặc video lẻ): mỗi cảnh là **một khoảnh khắc cụ thể có trong kịch bản**, ưu tiên khoảnh khắc cảm xúc (đối đầu, phát hiện, phản ứng) — mặt người thật, biểu cảm tự nhiên (không cường điệu), tư thế và bối cảnh thật, ánh sáng điện ảnh có bóng tự nhiên; cảnh đầu là khoảnh khắc của hook. Không vẽ poster phim hay cảnh kịch tính ngẫu nhiên.\n'),
        # ADR-0050 (2026-12-08): a 12-minute story needs > 100 scenes (job 0054: ~111) — scene ids s00–s999
        ("## Mỗi cảnh (`scenes[]`, id `s01`…)\n", "## Mỗi cảnh (`scenes[]`, id `s01`…; truyện dài quá 99 cảnh: tiếp `s100`, `s101`…)\n")],
    "ui/js/components/job/ScenePlanEditor.js": [  # ADR-0050 (2026-12-08): scene ids s00–s999 (long story > 100 scenes)
        ('required pattern="s[0-9]{2}" title="s01, s02…"', 'required pattern="s[0-9]{2,3}" title="s01, s02… (truyện dài: s100…)"')],
    "skills/directors/package.md": [
        # job 0056 (2026-12-09): the studio writes the credit line of the real pictures (ADR-0053 K2), not the model
        ('| `## Mô tả YouTube` | bạn | 2–3 câu tóm tắt video + 1 câu "Video có dùng giọng đọc / hình ảnh do AI tạo." + 1 dòng `Hashtags: …` (10 hashtag) |\n',
         '| `## Mô tả YouTube` | bạn | 2–3 câu tóm tắt video + 1 câu "Video có dùng giọng đọc / hình ảnh do AI tạo." + 1 dòng `Hashtags: …` (10 hashtag). Video có ảnh thật Wikimedia Commons (`illustrations.json`): studio tự chèn dòng `Nguồn ảnh (Wikimedia Commons): …` trước dòng Hashtags — đừng tự viết |\n'),
        (  # owner 2026-12-07: story craft of docs/prompts/story_en.md for series / story videos (SPEC nhật ký)
        '- **Số liệu:** chỉ dùng số của các fact video đã dẫn',
        '- **Truyện hư cấu:** caption gợi tò mò bằng tình huống / xung đột có trong video, **không lộ twist hay kết**, không giật tít\n  sai sự thật. Trong 5 CTA có 1 câu hỏi thảo luận thật về truyện (vd "Nếu là Vy, bạn có tha thứ cho mẹ không?").\n- **Số liệu:** chỉ dùng số của các fact video đã dẫn'),
        # job 0068 (chủ dự án 2026-12-28): a song is captioned from its lyrics (ADR-0065)
        ('- **Truyện hư cấu:** caption gợi', '- **Video nhạc chạy lời (`music-lyric`):** không có `script.json`; viết theo **lời bài hát** (`assets/voice/words.json`) — đúng\n  câu chuyện và cảm xúc của bài, không bẻ sang chủ đề của kênh, không đoán tên ca sĩ.\n- **Truyện hư cấu:** caption gợi')],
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
        "\n# ---------- 6. Chỉ kiểm tra ----------\n"),
        # ADR-0053 K3 (owner 2026-12-09): the cartoons' map data is fetched at start like the other libraries
        ("\n# ---------- 5c. Temporal CLI",
         "\n# ---------- 5b2. Bản đồ cho phông \"map\" của hoạt hình (ADR-0053 K3; ~3 MB, 1 lần; lỗi → cảnh báo) ----------\n"
         'step "Bản đồ hoạt hình (Natural Earth)"\n'
         'if [ "${STUDIO_SKIP_MAPS:-0}" = 1 ]; then\n'
         '  warn "Bỏ qua (STUDIO_SKIP_MAPS=1) — cảnh bản đồ chờ tới khi có"\n'
         "elif uv run python -m services.media.maps status >/dev/null 2>&1; then\n"
         '  ok "Đã có (library/animation/maps/)"\n'
         "elif uv run python -m services.media.maps ensure >/dev/null 2>&1; then\n"
         '  ok "Đã tải + dựng library/animation/maps/vn.json, world.json"\n'
         "else\n"
         '  warn "Tải bản đồ chưa xong (mạng?) — studio vẫn chạy, cảnh bản đồ chờ tới khi có. Thử lại: uv run python -m services.media.maps ensure"\n'
         "fi\n"
         "\n# ---------- 5c. Temporal CLI")],
}

# owner 2026-12-09 (SPEC nhật ký): a story pasted as prose keeps its characters (who does / says what by name), and
# suicide / self-harm is told only by implication (libs/common/sensitive.py) — platforms limit or take down the video
STATIC_PATCHES['schemas/series.schema.json'] = [*STATIC_PATCHES['schemas/series.schema.json'], (
    '      "maxLength": 6000,\n      "description": "what the person wrote:',
    '      "maxLength": 12000,\n      "description": "what the person wrote:')]   # = libs/contracts/series.OUTLINE_MAX
STATIC_PATCHES['skills/directors/story_script.md'] = [*STATIC_PATCHES['skills/directors/story_script.md'], ('  ("Anh… anh là bạn trai em thật hả?"). Một giọng TTS đọc tất cả: ghi rõ ai nói ("Vy thì thầm: …").\n- **Đúng nhân vật:** tên, vai, tính cách như `characters`. Không thêm nhân vật chính mới.\n',
    '  ("Anh… anh là bạn trai em thật hả?"). Một giọng TTS đọc tất cả: ghi rõ ai nói ("Vy thì thầm: …").\n- **Đúng nhân vật:** tên, vai, tính cách như `characters`. Không thêm nhân vật chính mới. Ai làm / ai nói luôn rõ tên,\n  đúng như beats — "anh / cô / hắn" chỉ khi ngay trước đó đã nêu tên người đó; không đổi người làm / người nói.\n- **Tự tử / tự hại chỉ kể ẩn ý** (kể cả khi beats / phác thảo viết thẳng — nền tảng giới hạn hoặc gỡ video): giữ sự\n  việc, kể bằng điều còn lại (căn phòng trống, lá thư, tin "đã ra đi") và người ở lại; không nói "tự tử / tự sát /\n  kết liễu đời mình", không tả cách làm, không cảnh thi thể. QA chặn khi `narration`, `subtitle_text`, `on_screen_text`\n  hoặc `title` nói thẳng.\n')]
STATIC_PATCHES['pipelines/shorts-viral.yaml'] = [*STATIC_PATCHES['pipelines/shorts-viral.yaml'], ('        - "open_loop kể đúng cliffhanger của kế hoạch; không kể diễn biến của tập sau"\n',
    '        - "open_loop kể đúng cliffhanger của kế hoạch; không kể diễn biến của tập sau"\n        - "Ai làm / ai nói luôn rõ tên, đúng như beats; không gán việc / câu thoại của nhân vật này cho nhân vật khác"\n        - "Tự tử / tự hại chỉ kể ẩn ý (lá thư, căn phòng trống, người ở lại): không nói thẳng, không tả cách làm (QA chặn)"\n')]
# … docs: Nhân vật & phác thảo ≤ 12000 ký tự
STATIC_PATCHES['docs/COMMANDS.md'] = [*STATIC_PATCHES.get('docs/COMMANDS.md', []),
    ('**Nhân vật & phác thảo** (tuỳ chọn, ≤ 6000 ký tự', '**Nhân vật & phác thảo** (tuỳ chọn, ≤ 12000 ký tự')]
STATIC_PATCHES['docs/SERIES-PLAN.md'] = [*STATIC_PATCHES.get('docs/SERIES-PLAN.md', []),
    ('\n**Nhân vật & phác thảo (2026-11-24):** `series.json → outline` (≤ 6000 ký tự, form tạo series + khung *Nhân vật & phác thảo của bạn*\n',
     '\n**Nhân vật & phác thảo (2026-11-24):** `series.json → outline` (≤ 12000 ký tự, form tạo series + khung *Nhân vật & phác thảo của bạn*\n')]
# … the outline of the old ui/ (≤ 12000, chars + reading time)
STATIC_PATCHES['ui/js/components/series/SeriesParts.js'] = [*STATIC_PATCHES.get('ui/js/components/series/SeriesParts.js', []),
    ('\n// Nhân vật & phác thảo (series.outline, ≤ 6000 chars): what the person already has — the plan follows it. Typed, or\n',
     '\n// Nhân vật & phác thảo (series.outline, ≤ 12000 chars): what the person already has — the plan follows it. Typed, or\n'),
    ('// file button inside would focus the textarea.\nexport const OUTLINE_MAX = 6000;\n',
     "// file button inside would focus the textarea.\nexport const OUTLINE_MAX = 12000;   // owner 2026-12-09 (SPEC; was 6000)\n// n / 12000 ký tự · ≈ syllables · how long the voice reads it (tts.syllables_per_s 4.75 — = apps/app readingEstimate)\nexport function outlineCount(text) {\n  const n = (text.match(/[\\p{L}\\p{N}]+/gu) || []).length;\n  const s = n / 4.75;\n  const time = s < 60 ? `${Math.max(1, Math.round(s))} giây` : `${(Math.round(s / 6) / 10).toString().replace('.', ',')} phút`;\n  return `${text.length}/${OUTLINE_MAX} ký tự` + (n ? ` · ≈ ${n} âm tiết · đọc ≈ ${time}` : '');\n}\n"),
    ('          <input type="file" accept=".txt,.md,.docx,text/plain,text/markdown,application/vnd.openxmlformats-officedocument.wordprocessingml.document" data-outline-file class="hidden"></label>\n        <span data-outline-count>${value.length}/${OUTLINE_MAX} ký tự</span>\n',
     '          <input type="file" accept=".txt,.md,.docx,text/plain,text/markdown,application/vnd.openxmlformats-officedocument.wordprocessingml.document" data-outline-file class="hidden"></label>\n        <span data-outline-count>${outlineCount(value)}</span>\n')]
STATIC_PATCHES['ui/js/views/SeriesView.js'] = [*STATIC_PATCHES.get('ui/js/views/SeriesView.js', []),
    ('import {\n  ChatPlanBox, ChatRunBox, ChatWarning, MODE_LABEL, OUTLINE_MAX, OutlineBox, PlanEditor, modeSwitchable, ResearchPool, SeriesForm, SeriesHeader, SeriesListPage, StoryBible, Timeline, blankEpisode, estimateLine, lockedCount, readPlan,\n',
     'import {\n  ChatPlanBox, ChatRunBox, ChatWarning, MODE_LABEL, OUTLINE_MAX, OutlineBox, outlineCount, PlanEditor, modeSwitchable, ResearchPool, SeriesForm, SeriesHeader, SeriesListPage, StoryBible, Timeline, blankEpisode, estimateLine, lockedCount, readPlan,\n'),
    ("      const c = ta.closest('[data-outline]').querySelector('[data-outline-count]');\n      if (c) c.textContent = `${ta.value.length}/${OUTLINE_MAX} ký tự`;\n",
     "      const c = ta.closest('[data-outline]').querySelector('[data-outline-count]');\n      if (c) c.textContent = outlineCount(ta.value);\n"),
    ("        ta.focus();\n        ctx.toast(text.length > OUTLINE_MAX ? `Đã đọc ${r.name}: ${text.length} ký tự — tối đa ${OUTLINE_MAX}, rút gọn trước khi lưu.`\n          : `Đã đọc ${r.name} (${r.chars} ký tự) — xem lại rồi lưu.`, { type: text.length > OUTLINE_MAX ? 'warn' : 'success', ms: 6000 });\n",
     "        ta.focus();\n        const heard = outlineCount(text).split(' · ').slice(1).join(' · ');\n        ctx.toast(text.length > OUTLINE_MAX ? `Đã đọc ${r.name}: ${text.length} ký tự (${heard}) — tối đa ${OUTLINE_MAX}, rút gọn trước khi lưu.`\n          : `Đã đọc ${r.name}: nhận ${r.chars} ký tự (${heard}) — xem lại rồi lưu.`, { type: text.length > OUTLINE_MAX ? 'warn' : 'success', ms: 8000 });\n")]
# ADR-0056 (owner 2026-12-09): a long story scores short sentences by share (per 20 sentences)
STATIC_PATCHES['skills/meta/reviewer.md'] = [*STATIC_PATCHES.get('skills/meta/reviewer.md', []),
    ('| Câu ngắn (≤ 25 âm tiết/câu) | 10 | — |\n',
     '| Câu ngắn (≤ 25 âm tiết/câu; mỗi câu dài −3 · truyện dài > 180 s: −3 trên mỗi 20 câu, theo tỉ lệ — ADR-0056) | 10 | — |\n')]
# ADR-0059 (owner 2026-12-09): a third pipeline, story-dub — the steps the runner runs itself are declared in the yaml
# (`tool:`), the cartoon's too (was the table ANIM_TOOLS / ANIM_NATIVE in services/orchestrator/runner.py)
STATIC_PATCHES['pipelines/animation.yaml'] = [*STATIC_PATCHES['pipelines/animation.yaml'],
    ('    command: "./scripts/anim.sh voices {job}"\n',
     '    command: "./scripts/anim.sh voices {job}"\n'
     '    tool:                           # the runner runs it itself, no model (ADR-0059: read here, not a table in runner.py)\n'
     '      argv: ["./scripts/anim.sh", "voices"]\n'
     '      gpu: true                     # VieNeu\n'
     '      native: {task: anim_voices, program: uv, made: voices}\n'
     '      artifacts: {voice: assets/voice/timings.json}\n'),
    ('    command: "uv run python -m services.media.anim_job compose {job}"\n',
     '    command: "uv run python -m services.media.anim_job compose {job}"\n'
     '    tool:\n'
     '      argv: ["uv", "run", "python", "-m", "services.media.anim_job", "compose"]\n'
     '      artifacts: {page: build/anim/index.html}\n'),
    ('    command: "./scripts/anim.sh job-render {job}"\n',
     '    command: "./scripts/anim.sh job-render {job}"\n'
     '    tool:\n'
     '      argv: ["./scripts/anim.sh", "job-render"]\n'
     '      native: {task: anim_render, program: npx, made: video}\n'
     '      video: true                   # render_report.json: QA of the video, then the gate\n')]
STATIC_PATCHES['schemas/brief.schema.json'] = [*STATIC_PATCHES['schemas/brief.schema.json'],
    ('    "pipeline": {"enum": ["shorts-viral", "animation"], "description": "pipelines/<name>.yaml (default shorts-viral)"},\n',
     '    "pipeline": {"enum": ["shorts-viral", "animation", "story-dub"], "description": "pipelines/<name>.yaml (default shorts-viral) · story-dub = lồng tiếng truyện lên video YouTube (ADR-0059)"},\n'),
    ('    "aspect": {"enum": ["9:16", "16:9"], "description": "animation: video format (default 9:16)"},\n',
     '    "aspect": {"enum": ["9:16", "16:9"], "description": "animation, story-dub: video format (default 9:16)"},\n'),
    ('nhận biết (con vật, xe cộ, đồ vật, màu, hình)"}\n  },\n',
     'nhận biết (con vật, xe cộ, đồ vật, màu, hình)"},\n'
     '    "dub": {\n'
     '      "type": "object", "additionalProperties": false, "required": ["licence"],\n'
     '      "description": "story-dub (ADR-0059): the video the story is read over — a YouTube video (video_id) or a Tách beat song with its video (beat_id)",\n'
     '      "properties": {\n'
     '        "video_id": {"type": "string", "pattern": "^[A-Za-z0-9_-]{11}$"},\n'
     '        "beat_id": {"type": "string", "pattern": "^[A-Za-z0-9_-]{1,40}$"},\n'
     '        "start_s": {"type": "number", "minimum": 0, "description": "skip the video\'s first seconds (logo, greeting)"},\n'
     '        "end_s": {"type": "number", "exclusiveMinimum": 0, "description": "use the video only up to here"},\n'
     '        "fit_mode": {"enum": ["blur", "crop"], "description": "another frame than aspect: blur = the video in the middle on a blurred copy of itself (default) · crop = fill the frame"},\n'
     '        "music_db": {"type": "number", "minimum": -24, "maximum": 0, "description": "the separated sound (no voice) under the narration, default −12"},\n'
     '        "subtitles": {"type": "boolean", "description": "karaoke subtitles burnt in (default true); subs.srt is always made"},\n'
     '        "licence": {"enum": ["mine", "licensed", "private"], "description": "the video is mine / licensed to me / for private use only (private: never posted)"}\n'
     '      },\n'
     '      "oneOf": [{"required": ["video_id"]}, {"required": ["beat_id"]}]\n'
     '    }\n'
     '  },\n'),
    ('     "else": {"not": {"required": ["lesson_kind"]}}}\n  ],\n'
     '  "if": {"required": ["mode"], "properties": {"mode": {"const": "story"}}},\n',
     '     "else": {"not": {"required": ["lesson_kind"]}}},\n'
     '    {"if": {"required": ["pipeline"], "properties": {"pipeline": {"const": "story-dub"}}},\n'
     '     "then": {"required": ["dub"], "not": {"required": ["mode"]}}, "else": {"not": {"required": ["dub"]}}}\n'
     '  ],\n'
     '  "if": {"anyOf": [{"required": ["mode"], "properties": {"mode": {"const": "story"}}},\n'
     '                   {"required": ["pipeline"], "properties": {"pipeline": {"const": "story-dub"}}}]},\n')]


# Static files of the baseline rewritten here as a whole, on the owner's request (too large for STATIC_PATCHES): the
# parity test skips them; `make port-delta` already reports them "diverged" (port by hand). Each one is a row of
# docs/port/BASELINE.md "Khác biệt có chủ ý".
STATIC_OWN: dict[str, str] = {
    "ui/duti_pain.html": "game: tô sáng tạo / theo mẫu, tô khi kéo từ ngoài vào, khung tranh (chủ dự án, 2026-12-06)",
    "scripts/anim.sh": "HyperFrames from DUTI_HF_DIR / locked tools/hyperframes, Chrome from PRODUCER_HEADLESS_SHELL_PATH, "
                       "studio_py without uv — renders in Docker (ADR-0039, 2026-12-07); voices of an English cartoon with Kokoro "
                       "(ADR-0062, 2026-12-10)",
    "scripts/lib/env.sh": "studio_env_check skips uv sync where UV_NO_SYNC=1 (Docker image, /opt/venv read-only — ADR-0040, 2026-12-07); "
                          "KOKORO_PKG / KOKORO_SPACY for the English voice (ADR-0049, 2026-12-07); "
                          "VieNeu pinned: VIENEU_VERSION 3.9.2 (chủ dự án, 2026-12-28)",
    "scripts/lib/paths.sh": "studio_py: uv run python, or the image's python where uv is missing (ADR-0039, 2026-12-07)",
    "skills/directors/series_story.md": "rewritten with the story craft of docs/prompts/story_en.md (twist → ending → clue → opening, hook kinds, pacing), a JSON example and a self-check (chủ dự án, 2026-12-07)",
    "docs/ANIMATION-PLAN.md": "the 2D animation plan goes on here: A9 replaced, steps K1–K6 of ADR-0053 (chủ dự án, 2026-12-09)",
    "library/puppets/truffle/puppet.json": "voice Trúc Ly instead of Đoan Trang, chosen on Làm hoạt hình 2D → Nhân vật "
                                           "(studio data the app edits — chủ dự án, 2026-12-07); voice_en af_heart (ADR-0062, 2026-12-10)",
    "library/channels/doi-song/channel.json": "name \"Đời Sống\" instead of \"Sống Khéo\", hashtag #doisong (studio data the "
                                              "app edits — chủ dự án, 2026-12-10)",
    "library/puppets/bandit/puppet.json":"voice_en am_puck: its English (Kokoro) voice (ADR-0062, chủ dự án 2026-12-10)",
    "library/puppets/biscuit/puppet.json": "voice_en af_bella: its English (Kokoro) voice (ADR-0062, chủ dự án 2026-12-10)",
    "library/puppets/clop/puppet.json": "voice_en am_michael: its English (Kokoro) voice (ADR-0062, chủ dự án 2026-12-10)",
    "library/puppets/cloud/puppet.json": "voice_en af_sky: its English (Kokoro) voice (ADR-0062, chủ dự án 2026-12-10)",
    "library/puppets/frost/puppet.json": "voice_en bf_emma: its English (Kokoro) voice (ADR-0062, chủ dự án 2026-12-10)",
    "library/puppets/niblet/puppet.json": "voice_en af_nova: its English (Kokoro) voice (ADR-0062, chủ dự án 2026-12-10)",
    "library/puppets/noodle/puppet.json": "voice_en am_eric: its English (Kokoro) voice (ADR-0062, chủ dự án 2026-12-10)",
    "library/puppets/ringo/puppet.json": "voice_en bm_george: its English (Kokoro) voice (ADR-0062, chủ dự án 2026-12-10)",
    "library/puppets/summit/puppet.json": "voice_en af_sarah: its English (Kokoro) voice (ADR-0062, chủ dự án 2026-12-10)",
    "library/puppets/zip/puppet.json": "voice_en am_liam: its English (Kokoro) voice (ADR-0062, chủ dự án 2026-12-10)",
}


# Static files of the baseline that live elsewhere here (ADR-0007 layout), same URL for the user: source path → path
# here. The parity test, `make port-delta` and `make port-layout` compare / write them at the new place. Each one is a
# row of docs/port/BASELINE.md "Khác biệt có chủ ý".
STATIC_MOVED: dict[str, str] = {
    # Duti Paint out of the old ui/ (deleted at PLAN U5) into apps/game/, still served at /ui/duti_pain.html (owner 2026-12-07)
    "ui/duti_pain.html": "apps/game/duti_pain.html",
}


def static_dest(rel: str) -> str:
    """Where a static file of the baseline lives in this repo (STATIC_MOVED, else the same path)."""
    return STATIC_MOVED.get(rel, rel)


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
    for before, after, *delta in STATIC_PATCHES.get(rel, []):
        if delta and text.count(before) == 0:              # a delta patch, its text not there yet (ADR-0033)
            continue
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


def fixtures(source: "Snapshot | SourceRepo | Path | str | None", commit: str) -> int:
    """Only what git does not keep here: job 0001 → tests/golden/0001, the gitignored files of library/ (character
    pictures). Safe at any time: never touches services/ libs/ tests/*.py (changed since G3). Returns files written."""
    n = 0
    for rel, data in extract(source, commit, ["projects/0001"]).items():
        write("tests/golden/" + rel[len("projects/"):], data)
        n += 1
    for rel, (data, mode) in extract(source, commit, ["library"], modes=True).items():
        if not (ROOT / rel).exists():
            write(rel, data, mode)
            n += 1
    return n


def main(argv: list[str]) -> int:
    if "--fixtures" in argv:
        rest = [a for a in argv if not a.startswith("--")]
        try:
            source = open_source(rest[0] if rest else None)
        except SourceNotFound as exc:
            print(f"source not found: {exc}")
            return 1
        n = fixtures(source, BASELINE)
        print(f"fixtures: {n} file(s) → tests/golden/0001 + library/ (missing files only) from {source}")
        if isinstance(source, Snapshot):
            print("  the snapshot has no job 0001 and no character pictures (ADR-0052): they exist only on machines "
                  "that ran this before the source was removed")
        return 0
    if (ROOT / "libs/contracts/checkpoints.py").is_file() and "--i-know-g3-is-lost" not in argv:
        print("refused: services/ and libs/ changed since G3 (ADR-0018); regenerating from the baseline would undo it.\n"
              "Only the fixtures (job 0001, character pictures): make port-fixtures")
        return 1
    args = [a for a in argv if not a.startswith("--")]
    commit = argv[argv.index("--commit") + 1] if "--commit" in argv else BASELINE
    args = [a for a in args if a != commit]
    try:
        source = open_source(args[0] if args else None)
    except SourceNotFound as exc:
        print(f"source not found: {exc}")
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
        write(static_dest(rel), new, mode)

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
# ADR-0059 D7 (owner 2026-12-09): docs/COMMANDS.md mục 16 — Lồng tiếng truyện (scripts/dub.sh)
STATIC_PATCHES['docs/COMMANDS.md'] = [*STATIC_PATCHES.get('docs/COMMANDS.md', []),
    ('## Đổi mặc định: `config/studio.yaml`\n',
     '## 16. Lồng tiếng truyện: `scripts/dub.sh` ([ADR-0059](adr/0059-story-dub-on-youtube-video.md), [STORY-DUB-PLAN.md](STORY-DUB-PLAN.md))\n\nĐọc **nguyên văn** một truyện viết sẵn bằng giọng AI, lồng lên một video YouTube đã bỏ lời, có phụ đề karaoke. Job có\nduyệt + đăng như video lẻ; nguồn *chỉ dùng riêng* không bao giờ được đăng.\n\n```bash\n# 1. Tạo job (hoặc app → Lồng tiếng truyện; hoặc tab Tách beat → nút Lồng tiếng truyện trên bài có video)\nuv run python -m services.orchestrator.job new "Người vợ bị phụ bạc" --pipeline story-dub \\\n    --story docs/prompts/story.md --link "https://youtu.be/<id>" --licence mine [--aspect 16:9] [--fit crop] [--start 5 --end 300] \\\n    [--music-kind library [--music-track "<bài trong library/music>"]] [--language en]\n# 2. Từng bước (runner tự chạy khi studio bật; chạy tay khi cần)\n./scripts/dub.sh source 0007 [--model demucs_ft]   # tải video + tách lời (Tách beat) → assets/source/  · lần đầu: tải model\n./scripts/dub.sh lines 0007 [--force]              # story.md → script.json (chia câu ≤ 45 âm tiết, số đọc thành chữ)\n./scripts/dub.sh voices 0007 [--force]             # giọng đọc từng câu (giọng của job: voice.json / Kho giọng)\n./scripts/dub.sh align 0007                        # Whisper: thời điểm từng chữ (chưa cài → ước lượng)\n./scripts/dub.sh render 0007                       # lặp / cắt video, khung, karaoke, trộn → final.mp4 + render_report.json\n./scripts/dub.sh all 0007                          # voices → align → render (sau khi đã duyệt source + lines)\n```\n\n| Bước | Cổng | Ghi gì | Thời gian máy (truyện ≈ 9 phút) |\n|---|---|---|---|\n| `source` | **người nghe** tiếng đã tách / phần đã bỏ (còn lời → *Tách lại* bằng model khác) | `source.json`, `assets/source/video.mp4`, `bed.wav`, `removed.mp3` | tải + Demucs: 2–6 phút (GPU), lâu hơn trên CPU |\n| `lines` | **người đọc** bảng câu, sửa chữ đọc (cột *narration*) | `script.json`, `lines.json` | < 1 s |\n| `voices` | — | `assets/voice/<câu>.wav`, `timings.json` | VieNeu CUDA ≈ 5–10 phút; CPU ≈ 2× thời lượng |\n| `align` | — | `assets/voice/words.json` | Whisper ≈ 1–3 phút |\n| `render` | **Duyệt & đăng** bản cuối | `final.mp4`, `render_report.json`, `build/dub/subs.ass`, `subs.srt` | mã hoá 1080p ≈ 3–8 phút |\n\n- **Video ngắn hơn lời đọc** → lặp: đuôi mỗi vòng mờ dần vào đầu vòng sau (0,5 s); QA ghi số vòng, cảnh báo khi > 3.\n  **Dài hơn** → cắt đúng độ dài lời + 2 s, mờ dần 1,5 s cuối. `--start` / `--end` bỏ đoạn đầu / cuối video.\n- **Khung**: `brief.aspect` 9:16 (mặc định) / 16:9; video khác khung → `blur` (phông mờ, mặc định) hoặc `crop` (cắt giữa).\n- **Nhạc nền** ([ADR-0061](adr/0061-story-dub-library-music.md)): *tiếng của video* (mặc định — đã bỏ lời) hoặc *nhạc thư\n  viện* (`--music-kind library`, một bài của `library/music/`; trống = bài ít job dùng nhất). Nhạc thư viện: tiếng gốc\n  của video bỏ hẳn, bước `source` chỉ tải video (không tách lời, không cần GPU); bài ngắn hơn lời đọc → lặp, nối mờ 2 s;\n  checklist trước đăng hỏi tác giả / giấy phép của bài. Cả hai ở `music_db` (mặc định −12 dB), tự nhỏ đi khi có lời\n  đọc; cả bài −14 LUFS.\n- **Đổi nhạc nền sau khi tạo**: app → trang job → bước *Render video* → *Đổi nhạc nền* (`PUT /api/jobs/<job>/dub/music`):\n  chỉ render làm lại, giọng giữ nguyên; quay về *tiếng của video* khi nguồn chưa tách → bước `source` làm lại (tách + nghe duyệt).\n- **Truyện tiếng Anh** ([ADR-0062](adr/0062-english-cartoon-and-story-dub.md)): app → *Ngôn ngữ của truyện* = English\n  (hoặc `--language en`) — đọc nguyên văn bằng giọng Kokoro (cài như video tiếng Anh: `./scripts/tts_en.sh install`),\n  chia câu ≤ 30 **từ**, số đọc bằng tiếng Anh (`2026` → two thousand twenty-six), karaoke + Whisper theo từng từ, caption\n  tiếng Anh. Hoạt hình 2D tiếng Anh: mỗi nhân vật cần *Giọng tiếng Anh* (Kokoro) ở Hoạt hình 2D → Nhân vật.\n- **Phụ đề karaoke** cần ffmpeg có libass (`make doctor` → dòng `libass`). Thiếu → video không có phụ đề và QA báo đỏ.\n- Sửa chữ đọc: app → trang job → bước *Chia câu*, hoặc `PUT /api/jobs/<job>/steps/lines` — chỉ câu đổi được đọc lại.\n- Tác vụ nền trên app: `dub_source` (GPU), `dub_voices` (GPU), `dub_render`.\n\n**Dấu hiệu chạy được:** `render` in `✅ final.mp4 · … phút · -14.x LUFS · QA đạt`; `ffprobe final.mp4` = khung đã chọn,\n30 fps, H.264 / AAC.\n\n## Đổi mặc định: `config/studio.yaml`\n')]
# ADR-0061 (owner 2026-12-09): story-dub music = the video's sound or a library track
STATIC_PATCHES['schemas/brief.schema.json'] = [*STATIC_PATCHES['schemas/brief.schema.json'],
    ('        "music_db": {"type": "number", "minimum": -24, "maximum": 0, "description": "the separated sound (no voice) under the narration, default −12"},\n',
     '        "music_db": {"type": "number", "minimum": -24, "maximum": 0, "description": "the music under the narration (the video\'s separated sound or the library track), default −12"},\n        "music": {"enum": ["video", "library"], "description": "ADR-0061: video = the video\'s own sound without its voice (default) · library = a track of library/music/, the video\'s sound dropped (no separation)"},\n        "music_track": {"type": "string", "pattern": "^[\\\\w .()-]{1,120}\\\\.(wav|mp3|m4a|flac|ogg)$", "description": "music library: the file in library/music/ (none = the track other jobs used least)"},\n'),
    ('      "oneOf": [{"required": ["video_id"]}, {"required": ["beat_id"]}]\n    }',
     '      "oneOf": [{"required": ["video_id"]}, {"required": ["beat_id"]}],\n      "dependentSchemas": {"music_track": {"required": ["music"], "properties": {"music": {"const": "library"}}}}\n    }')]
STATIC_PATCHES['schemas/puppet.schema.json'] = [*STATIC_PATCHES.get('schemas/puppet.schema.json', []),   # ADR-0062
    ('    "voice": {\n      "type": "string",\n      "maxLength": 40,\n      "description": "suggested VieNeu voice"\n    },\n',
     '    "voice": {\n      "type": "string",\n      "maxLength": 40,\n      "description": "suggested VieNeu voice"\n    },\n    "voice_en": {\n      "type": "string",\n      "pattern": "^[ab][fm]_[a-z]{2,20}$",\n      "description": "Kokoro voice for an English cartoon (ADR-0062), e.g. af_heart, am_michael, bf_emma"\n    },\n')]
# ADR-0065 (music-lyric) · ADR-0068 (Facebook Reel, link url): declared 2026-12-30, the files already had them
STATIC_PATCHES['schemas/beat.schema.json'] = [*STATIC_PATCHES.get('schemas/beat.schema.json', []),
    ('            "youtube"\n',
     '            "youtube",\n            "facebook"\n'),
    ('        },\n        "url": {\n',
     '        },\n        "source_id": {\n          "type": "string",\n          "pattern": "^\\\\d{5,30}$"\n        },\n        "url": {\n'),
    ('          "pattern": "^https://www\\\\.youtube\\\\.com/watch\\\\?v=[A-Za-z0-9_-]{11}$"\n',
     '          "pattern": "^https://(www\\\\.youtube\\\\.com/watch\\\\?v=[A-Za-z0-9_-]{11}|www\\\\.facebook\\\\.com/reel/\\\\d{5,30})$"\n')]
STATIC_PATCHES['schemas/brief.schema.json'] = [*STATIC_PATCHES.get('schemas/brief.schema.json', []),
    ('    "pipeline": {"enum": ["shorts-viral", "animation", "story-dub"], "description": "pipelines/<name>.yaml (default shorts-viral) · story-dub = lồng tiếng truyện lên video YouTube (ADR-0059)"},\n',
     '    "pipeline": {"enum": ["shorts-viral", "animation", "story-dub", "music-lyric"], "description": "pipelines/<name>.yaml (default shorts-viral) · story-dub = lồng tiếng truyện (ADR-0059) · music-lyric = lồng nhạc + chạy lyric (ADR-0065)"},\n'),
    ('    "aspect": {"enum": ["9:16", "16:9"], "description": "animation, story-dub: video format (default 9:16)"},\n',
     '    "aspect": {"enum": ["9:16", "16:9"], "description": "animation, story-dub, music-lyric: video format (default 9:16)"},\n'),
    ('        "video_id": {"type": "string", "pattern": "^[A-Za-z0-9_-]{11}$"},\n        "beat_id": {"type": "string", "pattern": "^[A-Za-z0-9_-]{1,40}$"},\n',
     '        "video_id": {"type": "string", "pattern": "^[A-Za-z0-9_-]{11}$"},\n        "url": {"type": "string", "pattern": "^https://"},\n        "beat_id": {"type": "string", "pattern": "^[A-Za-z0-9_-]{1,40}$"},\n'),
    ('      "oneOf": [{"required": ["video_id"]}, {"required": ["beat_id"]}],\n',
     '      "oneOf": [{"required": ["video_id"]}, {"required": ["url"]}, {"required": ["beat_id"]}],\n'),
    ('      "dependentSchemas": {"music_track": {"required": ["music"], "properties": {"music": {"const": "library"}}}}\n    }\n',
     '      "dependentSchemas": {"music_track": {"required": ["music"], "properties": {"music": {"const": "library"}}}}\n    },\n    "music_lyric": {\n      "type": "object", "additionalProperties": false, "required": ["bg_kind", "licence", "audio_kind", "lyric_style"],\n      "description": "music-lyric (ADR-0065): background video or single image + music track + lyric display preset",\n      "properties": {\n        "bg_kind": {"enum": ["youtube", "beat", "upload_video", "upload_image"]},\n        "video_id": {"type": "string", "pattern": "^[A-Za-z0-9_-]{11}$"},\n        "url": {"type": "string", "pattern": "^https://"},\n        "beat_id": {"type": "string", "pattern": "^[A-Za-z0-9_-]{1,40}$"},\n        "bg_file": {"type": "string", "minLength": 1, "maxLength": 140},\n        "audio_kind": {"enum": ["video", "library", "upload"]},\n        "music_track": {"type": "string", "pattern": "^[\\\\w .()-]{1,120}\\\\.(wav|mp3|m4a|flac|ogg)$"},\n        "audio_file": {"type": "string", "pattern": "^[\\\\w .()-]{1,120}\\\\.(wav|mp3|m4a|flac|ogg|mp4|mov|webm)$"},\n        "lyric_style": {"enum": ["typewriter_left", "karaoke_amber", "scroll_3line", "pop_center", "minimal_box"]},\n        "lyric_pos": {"enum": ["auto", "top", "middle", "bottom"]},\n        "strip_accents": {"type": "boolean"},\n        "overlay_dim": {"type": "number", "minimum": 0, "maximum": 0.7},\n        "ken_burns": {"type": "boolean"},\n        "fit_mode": {"enum": ["blur", "crop"]},\n        "music_db": {"type": "number", "minimum": -24, "maximum": 0},\n        "start_s": {"type": "number", "minimum": 0},\n        "end_s": {"type": "number", "exclusiveMinimum": 0},\n        "licence": {"enum": ["mine", "licensed", "private"]}\n      }\n    }\n'),
    ('     "then": {"required": ["dub"], "not": {"required": ["mode"]}}, "else": {"not": {"required": ["dub"]}}}\n',
     '     "then": {"required": ["dub"], "not": {"required": ["mode"]}}, "else": {"not": {"required": ["dub"]}}},\n    {"if": {"required": ["pipeline"], "properties": {"pipeline": {"const": "music-lyric"}}},\n     "then": {"required": ["music_lyric"], "not": {"required": ["mode"]}}, "else": {"not": {"required": ["music_lyric"]}}}\n'),
    ('                   {"required": ["pipeline"], "properties": {"pipeline": {"const": "story-dub"}}}]},\n',
     '                   {"required": ["pipeline"], "properties": {"pipeline": {"enum": ["story-dub", "music-lyric"]}}}]},\n')]
