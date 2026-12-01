"""Harness tiers 1–3 are in place and consistent (README §11, PLAN G1)."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from parity import check as parity  # noqa: E402
from parity import inventory  # noqa: E402
import secret_scan  # noqa: E402

INVENTORY = ROOT / "docs/port/BASELINE-INVENTORY.md"


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_tier_files_exist():
    for rel in ["README.md", "AGENTS.md", "CLAUDE.md", "MAP.md", "SPEC.md", "PLAN.md", "context/README.md",
                "docs/adr/README.md", "docs/adr/template.md", "docs/prompts/architecture-brief.md",
                ".env.example", ".gitattributes", ".gitignore", "Makefile", INVENTORY.relative_to(ROOT).as_posix()]:
        assert (ROOT / rel).is_file(), rel


def test_claude_md_imports_agents_md():
    assert read("CLAUDE.md").splitlines()[0] == "@AGENTS.md"


def test_readme_has_eleven_sections_with_sdlc_last():
    heads = re.findall(r"^## (\d+)\. (.+)$", read("README.md"), re.M)
    assert [int(n) for n, _ in heads] == list(range(1, 12))
    assert "SDLC" in heads[-1][1] and "4 tầng" in heads[-1][1]


def test_readme_requires_orchestrator_and_saga():
    text = read("README.md")
    assert "Orchestrator" in text and "Saga" in text


def test_every_adr_is_indexed_and_follows_template():
    index = read("docs/adr/README.md")
    adrs = sorted(p for p in (ROOT / "docs/adr").glob("[0-9][0-9][0-9][0-9]-*.md"))
    assert adrs
    for p in adrs:
        text = p.read_text(encoding="utf-8")
        assert f"]({p.name})" in index, f"{p.name} missing from docs/adr/README.md"
        assert text.startswith(f"# ADR-{p.name[:4]}: ")
        for section in ("## Bối cảnh", "## Quyết định", "## Hệ quả", "## Phương án đã cân nhắc"):
            assert section in text, f"{p.name}: {section}"
        assert "Người quyết định:" in text and "Trạng thái:" in text


def test_orchestrator_decision_is_temporal():
    assert "Temporal" in read("docs/adr/0001-orchestrator-temporal.md")
    assert "**Chấp nhận" in read("docs/adr/0001-orchestrator-temporal.md")


def test_env_example_holds_names_only():
    for line in read(".env.example").splitlines():
        if line and not line.startswith("#"):
            name, _, value = line.partition("=")
            assert re.fullmatch(r"[A-Z0-9_]+", name), line
            assert value in ("", "auto"), f"{name} has a value in .env.example"


def test_gitattributes_forces_lf():
    assert "eol=lf" in read(".gitattributes")


def test_env_is_ignored():
    assert re.search(r"^\.env$", read(".gitignore"), re.M)


def test_inventory_rows_are_unique_and_cover_every_group():
    text = INVENTORY.read_text(encoding="utf-8")
    rows = parity.rows(text)
    ids = [r["id"] for r in rows]
    total = int(re.search(r"Tổng: \*\*(\d+)\*\*", text).group(1))
    assert len(ids) == len(set(ids)) == total            # header and body agree; no magic number to bump on a delta port
    assert re.search(r"commit nguồn `([0-9a-f]{7})`", text).group(1) == inventory.baseline_rev()[:7]
    groups = {re.match(r"[A-Z]+", i).group(0) for i in ids}
    assert groups == {"EP", "TK", "UI", "CLI", "SC", "SK", "CF", "ENV", "T", "LN", "DOC"}
    assert all(r["status"] in ("⬜", "🟡", "✅") for r in rows)


def test_parity_counts_only_done_items_with_a_target(tmp_path):
    inv = tmp_path / "inv.md"
    inv.write_text("| ID | a | b | c |\n|---|---|---|---|\n"
                   "| EP-001 | `GET /x` | bff | ✅ |\n| EP-002 | `GET /y` |  | ✅ |\n| LN-001 | `a \\| b` | notify | ⬜ |\n")
    rows = parity.rows(inv.read_text())
    assert [r["item"] for r in rows][2] == "`a \\| b`"
    assert sum(parity.done(r) for r in rows) == 1
    assert parity.main([str(inv)]) == 0
    assert parity.main([str(inv), "--strict"]) == 1


def test_secret_scan_flags_without_printing_the_value(tmp_path, capsys):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    fake = "sk-ant-" + "x" * 30
    (tmp_path / "leak.txt").write_text(f"key = {fake}\n")
    (tmp_path / "db.txt").write_text("DATABASE_URL=postgres://duti:" + "p" * 12 + "@db:5432/duti\n")
    (tmp_path / "ok.env.example").write_text("LINE_CHANNEL_SECRET=\nFACEBOOK_PAGE_ID_LONG_NEXT_LINE=\n")   # empty value never reads the next line
    assert secret_scan.main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "leak.txt:1: anthropic key" in out and fake not in out
    assert "db.txt:1: password in url" in out and "p" * 12 not in out
    assert "ok.env.example" not in out


def test_repo_has_no_secrets():
    assert secret_scan.scan(ROOT) == []


# --- inventory: reads the pinned commit, prefixes from code, stable IDs (review 2026-12-01 🟡1) ---------------------

API = """from fastapi import APIRouter

def router():
    r = APIRouter(prefix="/api")

    @r.get("/jobs")
    def jobs():
        return []

    @r.post("/jobs/{job_id}/action")
    def action(job_id: str):
        return {}

    return r

def ui_router():
    r = APIRouter()

    @r.get("/ui")
    def ui():
        return ""

    return r
"""
FIXTURE = {
    "gateway/api.py": API,
    "gateway/app.py": "from fastapi import FastAPI\napp = FastAPI()\n\n@app.get('/healthz')\ndef healthz():\n    return {}\n",
    "gateway/tasks.py": '@kind("check", "Chạy test")\ndef check(): ...\n',
    "ui/js/routes.js": "export const routes = [{ path: '/dashboard', label: 'Bảng điều khiển' }];\n",
    "config/studio.yaml": "limits:\n  a: 1\n",
    ".env.example": "LINE_CHANNEL_SECRET=\n",
}


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args], cwd=repo, check=True,
                          capture_output=True, text=True).stdout.strip()


def _commit(repo: Path, files: dict[str, str]) -> str:
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "c")
    return _git(repo, "rev-parse", "HEAD")


def _endpoints(out: Path) -> list[tuple[str, str]]:
    return [(r["id"], r["item"].split("`")[1]) for r in parity.rows(out.read_text()) if r["id"].startswith("EP")]


def test_inventory_prefix_comes_from_code_and_survives_shifted_lines(tmp_path):
    repo, out = tmp_path / "src", tmp_path / "inv.md"
    repo.mkdir()
    _git(repo, "init", "-q")
    rev = _commit(repo, FIXTURE)
    assert inventory.main([str(repo), str(out), "--rev", rev]) == 0
    first = _endpoints(out)
    assert [p for _, p in first] == ["GET /api/jobs", "POST /api/jobs/{job_id}/action", "GET /ui", "GET /healthz"]
    rev2 = _commit(repo, {"gateway/api.py": "# pad\n" * 40 + API})          # the old line-range rule broke here
    assert inventory.main([str(repo), str(out), "--rev", rev2]) == 0
    assert _endpoints(out) == first


def test_inventory_reads_the_commit_not_the_working_tree(tmp_path):
    repo, out = tmp_path / "src", tmp_path / "inv.md"
    repo.mkdir()
    _git(repo, "init", "-q")
    rev = _commit(repo, FIXTURE)
    (repo / "gateway/api.py").write_text(API.replace('@r.get("/jobs")', '@r.get("/uncommitted")'))
    assert inventory.main([str(repo), str(out), "--rev", rev]) == 0
    assert "GET /api/uncommitted" not in out.read_text()


def test_inventory_keeps_ids_and_refuses_to_drop_a_done_item(tmp_path):
    repo, out = tmp_path / "src", tmp_path / "inv.md"
    repo.mkdir()
    _git(repo, "init", "-q")
    rev = _commit(repo, FIXTURE)
    assert inventory.main([str(repo), str(out), "--rev", rev]) == 0
    text = out.read_text().replace("(router `r`) |  | ⬜ |", "(router `r`) | bff | ✅ |", 1)   # EP-001 done
    out.write_text(text)
    rev2 = _commit(repo, {"gateway/api.py": API.replace('@r.get("/jobs")', '@r.get("/videos")')})
    assert inventory.main([str(repo), str(out), "--rev", rev2]) == 1                      # done item would vanish
    assert out.read_text() == text                                                        # nothing written
    assert inventory.main([str(repo), str(out), "--rev", rev2, "--allow-removed"]) == 0
    ids = dict((p, i) for i, p in _endpoints(out))
    assert ids["POST /api/jobs/{job_id}/action"] == "EP-002"                               # unchanged IDs keep theirs
    assert ids["GET /api/videos"] == "EP-005"                                              # new item: next free ID, never reused


def test_inventory_fails_loudly_on_a_bad_source(tmp_path):
    assert inventory.main([str(tmp_path), str(tmp_path / "inv.md"), "--rev", "HEAD"]) == 2
    assert not (tmp_path / "inv.md").exists()


def test_secret_scan_walks_files_when_there_is_no_git(tmp_path, capsys):
    """Docker `test` stage has no .git: the scan must still read the files, not pass on an empty list."""
    (tmp_path / "app.py").write_text("TOKEN = '" + "sk-ant-" + "y" * 30 + "'\n")
    (tmp_path / ".env").write_text("LINE_CHANNEL_SECRET=" + "z" * 32 + "\n")      # meant to hold secrets, never shipped
    (tmp_path / "projects").mkdir()
    (tmp_path / "projects" / "job.json").write_text("sk-ant-" + "w" * 30)
    names = {p.name for p in secret_scan.files(tmp_path)}
    assert names == {"app.py"}
    assert secret_scan.main([str(tmp_path)]) == 1
    assert "app.py:1: anthropic key" in capsys.readouterr().out


# --- Docker + AWS conventions (ADR-0015, AGENTS.md rule 12) --------------------------------------------------------

def test_dockerfile_stages_user_and_pinned_bases():
    text = read("Dockerfile")
    stages = re.findall(r"^FROM\s+\S+\s+AS\s+(\w+)", text, re.M)
    # ADR-0039 (claude: GĐ4) · studio_deps: the compose image without the code, so a code edit rebuilds only `studio`
    assert stages == ["uv", "web", "base", "deps", "test", "runtime", "anim", "claude", "studio_deps", "studio"]
    for arg in re.findall(r"^ARG \w+_IMAGE=(\S+)", text, re.M):
        assert "@sha256:" in arg, f"base image not pinned by digest: {arg}"
    runtime = text.split("AS runtime", 1)[1]
    assert re.search(r"^USER 10001:10001$", runtime, re.M)
    assert "tini" in runtime and not re.search(r"^COPY\s+\S*\.env", text, re.M)
    # ADR-0037: the Expo web app is built in the image (no Node on the machine) and served by the gateway at /ui/
    assert "COPY --from=web /web/dist /app/apps/app/dist" in runtime
    web = text.split("AS web", 1)[1].split("FROM ", 1)[0]
    assert "npm ci" in web and "npm run export:web" in web


def test_scripts_stay_executable():
    """The runner and the image start ./scripts/<x>.sh directly: a lost exec bit = "permission denied" in Docker."""
    import os
    import pytest
    if os.name == "nt":
        pytest.skip("no exec bit on Windows")
    lost = [p.name for p in sorted((ROOT / "scripts").glob("*.sh")) if not os.access(p, os.X_OK)]
    assert not lost, f"chmod +x {' '.join('scripts/' + n for n in lost)}"


def test_studio_stage_renders_cartoons_and_the_aws_image_stays_runtime():
    """ADR-0039 phase 1: the compose image has Node + HyperFrames (locked) + headless Chrome; ECR still pushes runtime."""
    text = read("Dockerfile")
    anim = text.split("AS anim", 1)[1].split("\nFROM ", 1)[0]
    assert "COPY tools/hyperframes/package.json tools/hyperframes/package-lock.json" in anim and "npm ci" in anim
    assert "browser ensure" in anim and "/opt/hyperframes/chrome" in anim
    studio = text.split("AS studio_deps", 1)[1]             # studio_deps (tools, no code) + studio (the code)
    assert re.search(r"^FROM base AS studio_deps$", text, re.M) and re.search(r"^FROM studio_deps AS studio$", text, re.M)
    assert "COPY --from=anim /opt/hyperframes /opt/hyperframes" in studio and "libnss3" in studio
    assert "PRODUCER_HEADLESS_SHELL_PATH=/opt/hyperframes/chrome" in studio and "DUTI_HF_DIR=/opt/hyperframes" in studio
    assert "bin/npx" in studio                                  # the runner checks npx before rendering here
    assert studio.rstrip().splitlines()[-1] == "USER 10001:10001"
    pkg = json.loads(read("tools/hyperframes/package.json"))
    assert re.fullmatch(r"\d+\.\d+\.\d+", pkg["dependencies"]["hyperframes"])   # exact version, no ^ / ~
    lock = json.loads(read("tools/hyperframes/package-lock.json"))
    assert lock["packages"]["node_modules/hyperframes"]["version"] == pkg["dependencies"]["hyperframes"]
    assert "--target runtime" in read("scripts/ecr_push.sh")
    anim_sh = read("scripts/anim.sh")
    assert 'HF_DIR="${DUTI_HF_DIR:-$ROOT/models/hyperframes}"' in anim_sh and "PRODUCER_HEADLESS_SHELL_PATH" in anim_sh
    assert "uv run --quiet python " not in anim_sh             # studio_py: uv on a machine, the image's python in Docker
    assert "studio_py()" in read("scripts/lib/paths.sh")


def test_studio_image_copies_the_code_after_every_heavy_layer():
    """`make compose-up` builds on every up: a code edit must rebuild one COPY, not apt / Node / Chrome / uv sync."""
    text = read("Dockerfile")
    tools = text.split("AS studio_deps", 1)[1].split("\nFROM ", 1)[0]
    assert "COPY . " not in tools and "COPY pyproject.toml uv.lock ./" in tools   # the dev sync sees only the lock
    assert "COPY --from=deps /opt/venv /opt/venv" in tools
    studio = text.split("FROM studio_deps AS studio\n", 1)[1]
    lines = [ln for ln in studio.splitlines() if ln and not ln.startswith("#")]
    assert not [ln for ln in lines if ln.startswith("RUN ")]                       # nothing heavy after the code
    copies = [ln for ln in lines if ln.startswith("COPY ")]
    assert copies == ["COPY --from=web /web/dist /app/apps/app/dist", "COPY . /app"]
    # the same files and entrypoint as runtime (what ECR pushes), so both images run the services alike
    runtime = text.split("AS runtime", 1)[1].split("\nFROM ", 1)[0]
    for line in copies + ['ENTRYPOINT ["/usr/bin/tini", "--"]']:
        assert line in runtime and line in studio, line


def test_dockerignore_keeps_secrets_and_job_data_out_of_images():
    lines = set(read(".dockerignore").split())
    assert {".git", "**/.git", ".env", ".env.*", "**/.env", "**/.env.*", "!.env.example", "!**/.env.example",
            "projects", "models", ".compose", ".venv"} <= lines
    order = [l for l in read(".dockerignore").split() if "env" in l and not l.startswith("..")]
    assert order.index("!**/.env.example") > order.index("**/.env.*")      # the last match wins: the example stays in


def test_dockerignore_keeps_every_file_the_tests_read():
    """The `test` stage runs this suite inside the image: nothing it reads may be dockerignored (bug 2026-12-01)."""
    ignored = {l.strip().rstrip("/") for l in read(".dockerignore").splitlines() if l.strip() and not l.startswith("#")}
    needed = set(re.findall(r'read\("([^"]+)"\)', Path(__file__).read_text()))
    needed |= {"docs/port/BASELINE-INVENTORY.md", "docs/port/BASELINE.md"}
    for rel in needed:
        top = rel.split("/")[0]
        assert top not in ignored and rel not in ignored, f"{rel} is dockerignored but read by tests"


def test_compose_volumes_mount_where_the_image_user_can_write():
    text = read("compose.yaml")
    assert "temporal-home:/home/temporal" in text and "/home/temporal/temporal.db" in text


def test_compose_ports_are_loopback_only_and_images_pinned():
    text = read("compose.yaml")
    ports = re.findall(r'^\s+- "([^"]+:\d+)"\s*$', text, re.M)
    # ADR-0045: the one exception is the gateway's LAN port — 127.0.0.1 by default too, never trusted (always login)
    lan = "${DUTI_LAN_BIND:-127.0.0.1}:${DUTI_LAN_PORT:-8082}:8082"
    assert ports.count(lan) == 1, ports
    ports.remove(lan)
    assert len(ports) == 6 and all(p.startswith("127.0.0.1:") for p in ports), ports
    assert all(re.fullmatch(r"127\.0\.0\.1:\$\{DUTI_\w+_PORT:-\d+\}:\d+", p) for p in ports), ports   # overridable
    assert ":-5432}" not in text                                     # 5432 is often taken (local-ai-agent Postgres)
    for image in re.findall(r"^\s+image:\s+(\S+)", text, re.M):
        assert "@sha256:" in image or image.startswith("duti/"), f"unpinned image {image}"
    assert "POSTGRES_PASSWORD:" not in text                       # only POSTGRES_PASSWORD_FILE (compose secret)


def test_compose_secrets_are_created_once_and_private(tmp_path):
    sys.path.insert(0, str(ROOT / "tools"))
    import compose_secrets
    assert sorted(compose_secrets.ensure(tmp_path)) == ["database_url", "postgres_password", "service_token"]
    pw = (tmp_path / ".compose/postgres_password").read_text()
    assert len(pw) >= 24 and pw in (tmp_path / ".compose/database_url").read_text()
    assert (tmp_path / ".compose/postgres_password").stat().st_mode & 0o777 == 0o600
    assert (tmp_path / ".compose/service_token").stat().st_mode & 0o777 == 0o644
    assert compose_secrets.ensure(tmp_path) == []                  # never overwritten
    assert (tmp_path / ".compose/postgres_password").read_text() == pw


def test_ecs_taskdef_example_follows_the_rules():
    import json
    task = json.loads(read("deploy/aws/ecs/taskdef.bff.example.json"))
    assert task["requiresCompatibilities"] == ["FARGATE"]
    for c in task["containerDefinitions"]:
        assert c["readonlyRootFilesystem"] is True and c["user"] == "10001:10001"
        assert c["image"].endswith(":${GIT_SHA}")                  # immutable SHA tag, never latest
        assert c["logConfiguration"]["logDriver"] == "awslogs" and c["stopTimeout"] == 120
        for env in c.get("environment", []):
            assert not re.search(r"SECRET|TOKEN|PASSWORD|_KEY$|DATABASE_URL", env["name"]), env["name"]
        assert all(s["valueFrom"].startswith("arn:aws:secretsmanager:") for s in c["secrets"])


def test_ecr_push_script_and_workflow_never_handle_static_keys():
    script = read("scripts/ecr_push.sh")
    assert script.startswith("#!/usr/bin/env bash\n") and "set -euo pipefail" in script
    assert "--password-stdin" in script and "git status --porcelain" in script
    wf = read(".github/workflows/ecr.yml")
    assert "id-token: write" in wf and "environment: ${{ inputs.environment }}" in wf
    assert "aws-access-key-id" not in wf and "workflow_dispatch" in wf


def test_compose_ports_check_catches_a_silently_unpublished_port():
    """WSL mirrored networking: docker starts postgres without its host port and `docker compose port` prints ':0'."""
    import compose_ports

    class Res:
        def __init__(self, out, rc=0):
            self.stdout, self.returncode = out, rc

    answers = {"postgres": Res(":0\n"), "s3": Res("127.0.0.1:18333\n"), "temporal": Res("127.0.0.1:7233\n")}
    assert compose_ports.main(run=lambda argv, **kw: answers[argv[3]]) == 1
    answers["postgres"] = Res("127.0.0.1:15432\n")
    assert compose_ports.main(run=lambda argv, **kw: answers[argv[3]]) == 0
