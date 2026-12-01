"""Compose profile `app` structure, external RPC supervisor, and Temporal address resolution (PLAN G6.3)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import compose_ports  # noqa: E402
from libs.common import rpc  # noqa: E402
from services.edge.supervisor import Supervisor  # noqa: E402
from services.orchestrator import temporal_worker  # noqa: E402


def _compose() -> dict:
    return yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))


def test_compose_yaml_defines_all_remote_services_and_gateway():
    doc = _compose()
    svc_cfg = yaml.safe_load((ROOT / "config" / "services.yaml").read_text(encoding="utf-8"))
    expected_remote = set(svc_cfg["remote"])
    services = doc["services"]

    assert expected_remote <= set(services)
    assert "gateway" in services
    assert "secrets" not in doc                         # ADR-0037: no host file to make first — the `init` volume
    assert {"duti-data", "duti-secrets"} <= set(doc["volumes"])
    assert "duti-library" not in doc["volumes"]          # ADR-0038: library/ is the source's own folder

    for name in (*sorted(expected_remote), "gateway"):
        s = services[name]
        assert "profiles" not in s, f"{name} must start with a plain `docker compose up`"
        assert s["read_only"] is True
        assert "/tmp" in s["tmpfs"]
        assert "duti-data:/var/lib/duti" in s["volumes"]
        # ADR-0038: one copy of the data with the native studio — the source's projects/ + library/
        assert "./projects:/var/lib/duti/projects" in s["volumes"]
        assert "./library:/app/library" in s["volumes"]
        # game voice files are made by the app and must be writable (read-only image, 2026-12-08)
        assert "./apps/game/games:/app/apps/game/games" in s["volumes"]
        # Trạng thái → Engine & model writes config/studio.yaml (500 on the read-only image copy, 2026-12-10)
        assert "./config:/app/config" in s["volumes"]
        assert s["user"] == "${DUTI_UID:-1000}:${DUTI_GID:-1000}"
        assert "duti-secrets:/run/secrets:ro" in s["volumes"]
        assert s["restart"] == "unless-stopped"
        env = s["environment"]
        assert env["DUTI_PROFILE"] == "compose"                 # ADR-0039 / 0040: the studio-machine profile
        assert env["TEMPORAL_ADDRESS"] == "temporal:7233"
        assert env["DUTI_SERVICE_TOKEN_FILE"] == "/run/secrets/service_token"
        assert env["DATABASE_URL_FILE"] == "/run/secrets/database_url"
        # what the app writes goes to the data volume, never to the read-only image
        assert env["DUTI_TOKENS_FILE"].startswith("/var/lib/duti/")
        assert env["STUDIO_LOCAL_CONFIG"].startswith("/var/lib/duti/")
        assert env["STUDIO_DATA_DIR"] == "/var/lib/duti/projects"
        assert env["STUDIO_MUSIC_DIR"] == "/app/library/music"           # where the native studio keeps it
        assert env["STUDIO_LEARNINGS"] == "/app/library/learnings.md"
        deps = s["depends_on"]
        assert deps["init"]["condition"] == "service_completed_successfully"
        assert deps["temporal"]["condition"] == "service_healthy"
        assert deps["postgres"]["condition"] == "service_healthy"
        assert "compose_health.py" in " ".join(s["healthcheck"]["test"])
        assert "DUTI_LOCAL_CLIENTS" not in env or name == "gateway"

    gw = services["gateway"]
    gw_env = gw["environment"]
    assert "DUTI_SVC_EDGE_URL" not in gw_env
    assert "DUTI_SVC_ORCHESTRATOR_URL" not in gw_env
    assert gw_env["STUDIO_LISTEN"] == "0.0.0.0"
    assert gw_env["DUTI_PUBLIC_LISTEN"] == "0.0.0.0"
    assert gw_env["DUTI_UI_APP"] == "${DUTI_UI_APP:-expo}"
    assert "gateway" in gw_env["DUTI_LOCAL_CLIENTS"].split()
    for svc in expected_remote:                          # the gateway starts once every RPC service answers /healthz
        assert gw["depends_on"][svc]["condition"] == "service_healthy"


def test_compose_init_prepares_volumes_and_infra_waits_for_it():
    services = _compose()["services"]
    init = services["init"]
    assert init["command"] == ["python", "tools/compose_init.py"]
    assert init["read_only"] is True and init["restart"] == "no" and "profiles" not in init
    assert init["user"] == "0:0"                         # chowns the volumes to DUTI_UID (root-owned volume, bug 2026-12-06)
    assert init["environment"] == {"DUTI_UID": "${DUTI_UID:-1000}", "DUTI_GID": "${DUTI_GID:-1000}"}
    # an older duti/app:local on the machine (no tools/compose_init.py) made init exit 2 — `up` always rebuilds;
    # only `init` builds it, the app services reuse that image (one build per `up`, not nine — 2026-12-07)
    assert init["pull_policy"] == "build" and init["build"]["target"] == "studio"   # ADR-0039
    for name, s in services.items():
        if s.get("image") == "duti/app:local" and name != "init":
            assert s["pull_policy"] == "never" and "build" not in s, name
            assert s["depends_on"]["init"]["condition"] == "service_completed_successfully", name
    assert "duti-secrets:/var/lib/duti-secrets" in init["volumes"]
    assert {"./projects:/var/lib/duti/projects", "./library:/app/library"} <= set(init["volumes"])
    pg = services["postgres"]
    assert pg["environment"]["POSTGRES_PASSWORD_FILE"] == "/run/secrets/postgres_password"
    assert "duti-secrets:/run/secrets:ro" in pg["volumes"]
    assert pg["depends_on"]["init"]["condition"] == "service_completed_successfully"
    assert "health" in " ".join(services["temporal"]["healthcheck"]["test"])
    assert services["check"]["profiles"] == ["check"]   # the test suite stays opt-in


def test_dockerfile_makes_the_volume_mount_points_for_the_image_user():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "install -d -o 10001 -g 10001 /var/lib/duti /var/lib/duti-secrets /var/lib/duti-library" in text


def test_build_context_leaves_out_host_builds_so_the_web_stage_stays_cached():
    ignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    for pattern in ("**/node_modules", "**/dist", "**/.expo", "projects", ".env"):
        assert pattern in ignore, pattern
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "--mount=type=cache,target=/root/.npm npm ci" in text
    assert text.count("--mount=type=cache,target=/root/.cache/uv uv sync") == 2


def test_compose_init_makes_secrets_and_state_and_leaves_shared_folders_alone(tmp_path, monkeypatch):
    import compose_init
    # the app user = whoever runs the test: as root (Docker `test` stage) uid 1000 cannot even enter /tmp/pytest-of-root
    monkeypatch.setenv("DUTI_UID", str(os.geteuid()))
    monkeypatch.setenv("DUTI_GID", str(os.getegid()))
    projects, lib = tmp_path / "projects", tmp_path / "lib"
    (projects / "0001").mkdir(parents=True)
    (projects / "0001" / "brief.json").write_text("{}")
    lib.mkdir()
    (lib / "README.md").write_text("edited by the owner")
    args = ["--secrets", str(tmp_path / "sec"), "--data", str(tmp_path / "data"),
            "--projects", str(projects), "--library", str(lib)]
    assert compose_init.main(args) == 0
    assert sorted(p.name for p in (tmp_path / "sec").iterdir()) == ["database_url", "postgres_password", "service_token"]
    assert (tmp_path / "sec" / "postgres_password").stat().st_mode & 0o777 == 0o644      # postgres (uid 70) reads it
    assert {p.name for p in (tmp_path / "data").iterdir()} == {"state"}
    assert (projects / "0001" / "brief.json").read_text() == "{}"                         # the native studio's data
    assert (lib / "README.md").read_text() == "edited by the owner"
    assert not list(projects.glob(".duti-write-check-*"))
    token = (tmp_path / "sec" / "service_token").read_text()
    assert compose_init.main(args) == 0
    assert (tmp_path / "sec" / "service_token").read_text() == token                     # made once


def test_compose_init_hands_volumes_to_the_app_user_only_as_root(tmp_path, monkeypatch):
    import compose_init
    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "a" / "b" / "f").write_text("x")
    calls = []
    monkeypatch.setattr(compose_init.os, "chown", lambda p, u, g: calls.append((Path(p).name, u, g)))
    monkeypatch.setattr(compose_init.os, "geteuid", lambda: 1000)
    compose_init.hand_over(tmp_path / "a", recursive=True)
    assert calls == []                                                   # not root: nothing to do
    monkeypatch.setattr(compose_init.os, "geteuid", lambda: 0)
    compose_init.hand_over(tmp_path / "a", recursive=False)
    assert calls == [("a", 1000, 1000)]
    calls.clear()
    compose_init.hand_over(tmp_path / "a", recursive=True)
    assert sorted(c[0] for c in calls) == ["a", "b", "f"]


def test_compose_init_app_user_comes_from_env():
    import compose_init
    assert compose_init.app_ids({}) == (1000, 1000)
    assert compose_init.app_ids({"DUTI_UID": "501", "DUTI_GID": "20"}) == (501, 20)
    assert compose_init.app_ids({"DUTI_UID": "root", "DUTI_GID": " "}) == (1000, 1000)


def test_compose_init_claims_only_a_folder_docker_just_made(tmp_path, monkeypatch):
    import compose_init
    calls = []
    monkeypatch.setattr(compose_init.os, "chown", lambda p, u, g: calls.append((Path(p).name, u, g)))
    monkeypatch.setattr(compose_init.os, "geteuid", lambda: 0)
    new = tmp_path / "projects"
    real_stat = Path.stat
    monkeypatch.setattr(Path, "stat", lambda self, **kw: type("S", (), {"st_uid": 0})() if self == new
                        else real_stat(self, **kw))
    assert compose_init.claim_if_new(new, 1000, 1000) is True              # root-owned: Docker made it
    assert calls == [("projects", 1000, 1000)]
    calls.clear()
    owned = tmp_path / "owned"
    owned.mkdir()
    assert compose_init.claim_if_new(owned, 1000, 1000) is (owned.stat().st_uid == 0)
    if owned.stat().st_uid != 0:
        assert calls == []                                                 # the host user's folder: never chowned


def test_compose_init_fetches_the_cartoon_maps_once_and_never_fails_on_them(tmp_path, monkeypatch, capsys):
    """ADR-0053 K3 (owner 2026-12-09): `docker compose up` gets the map data like ./run.sh does; no network = a warning."""
    import subprocess
    import compose_init
    monkeypatch.delenv("STUDIO_SKIP_MAPS", raising=False)
    calls = []

    def fake(argv, **kw):
        calls.append(argv[1:])
        (tmp_path / "animation" / "maps").mkdir(parents=True, exist_ok=True)
        return subprocess.CompletedProcess(argv, 0, "✅ Bản đồ đã có\n", "")
    assert compose_init.ensure_maps(tmp_path, 1000, 1000, run=fake) is True
    assert calls == [["-m", "services.media.maps", "ensure"]]
    assert "init: bản đồ ✅" in capsys.readouterr().out

    def offline(argv, **kw):
        raise subprocess.TimeoutExpired(argv, 300)
    assert compose_init.ensure_maps(tmp_path, 1000, 1000, run=offline) is False
    assert "chưa tải được bản đồ" in capsys.readouterr().out
    monkeypatch.setenv("STUDIO_SKIP_MAPS", "1")
    assert compose_init.ensure_maps(tmp_path, 1000, 1000, run=fake) is False and len(calls) == 1
    # init itself: the maps step runs last and its failure keeps exit 0
    monkeypatch.delenv("STUDIO_SKIP_MAPS")
    monkeypatch.setattr(compose_init, "ensure_maps", lambda lib, uid, gid: calls.append(["main", lib.name]) or False)
    monkeypatch.setenv("DUTI_UID", str(os.geteuid()))
    monkeypatch.setenv("DUTI_GID", str(os.getegid()))
    (tmp_path / "lib").mkdir()
    args = ["--secrets", str(tmp_path / "sec"), "--data", str(tmp_path / "data"),
            "--projects", str(tmp_path / "projects"), "--library", str(tmp_path / "lib")]
    assert compose_init.main(args) == 0 and calls[-1] == ["main", "lib"]


def test_compose_init_fails_with_a_hint_when_the_app_user_cannot_write(tmp_path, monkeypatch, capsys):
    import compose_init
    monkeypatch.setattr(compose_init, "can_write_as", lambda path, uid, gid: path.name != "projects")
    args = ["--secrets", str(tmp_path / "sec"), "--data", str(tmp_path / "data"),
            "--projects", str(tmp_path / "projects"), "--library", str(tmp_path)]
    assert compose_init.main(args) == 1
    assert "DUTI_UID=$(id -u)" in capsys.readouterr().err


def test_compose_health_uses_the_rpc_header_and_only_this_container(monkeypatch, tmp_path):
    import compose_health
    assert compose_health.HEADER == rpc.HEADER
    f = tmp_path / "tok"
    f.write_text("abc\n")
    monkeypatch.delenv("DUTI_SERVICE_TOKEN", raising=False)
    monkeypatch.setenv("DUTI_SERVICE_TOKEN_FILE", str(f))
    assert compose_health.token() == "abc"
    assert compose_health.check("http://catalog:8101/healthz") is False


def test_local_clients_reads_the_default_gateway_and_ignores_junk(tmp_path, monkeypatch):
    from libs.platform import container
    route = tmp_path / "route"
    route.write_text("Iface\tDestination\tGateway \tFlags\n"
                     "eth0\t00000000\t010012AC\t0003\n"            # 172.18.0.1, little-endian
                     "eth0\t000012AC\t00000000\t0001\n")
    assert container.default_gateway(route) == "172.18.0.1"
    assert container.parse_clients("gateway, 192.168.65.1 evil 0.0.0.0", route) == {"172.18.0.1", "192.168.65.1"}
    assert container.default_gateway(tmp_path / "missing") is None
    monkeypatch.delenv("DUTI_LOCAL_CLIENTS", raising=False)
    assert container.local_clients() == frozenset()


def test_bff_trusts_the_compose_gateway_client_only_when_told(monkeypatch):
    from services.bff import api

    class Req:
        def __init__(self, client, host="localhost:8080", headers=None):
            self.client = type("C", (), {"host": client})()
            self.headers = {"host": host, **(headers or {})}
            self.scope = {"type": "http", "server": ("172.18.0.5", 8080)}

    monkeypatch.setattr(api.ports.edge(), "public_url_on_public_port", lambda scope: False, raising=False)
    monkeypatch.delenv("DUTI_LOCAL_CLIENTS", raising=False)
    assert api.is_local(Req("172.18.0.1")) is False                       # native profile: unchanged
    monkeypatch.setenv("DUTI_LOCAL_CLIENTS", "192.168.65.1 172.18.0.1")
    assert api.is_local(Req("172.18.0.1")) is True
    assert api.is_local(Req("172.18.0.7")) is False                       # another container of the stack
    assert api.is_local(Req("172.18.0.1", host="evil.example")) is False  # Host still checked
    assert api.is_local(Req("172.18.0.1", headers={"x-forwarded-for": "1.2.3.4"})) is False


def test_lan_port_is_never_this_machine_and_closed_to_the_lan_by_default(monkeypatch):
    """ADR-0045: the gateway's LAN port 8082 serves the same app, but Docker's NAT shows a LAN phone with the trusted
    gateway address — so a request on that socket is always another machine (remote login). Published only on
    127.0.0.1 unless DUTI_LAN_BIND opens it; 8080 / 8081 stay 127.0.0.1-only."""
    from services.bff import api

    class Req:
        def __init__(self, port):
            self.client = type("C", (), {"host": "172.18.0.1"})()
            self.headers = {"host": "localhost:8080"}
            self.scope = {"type": "http", "server": ("172.18.0.5", port)}
            self.cookies = {}

    monkeypatch.setattr(api.ports.edge(), "public_url_on_public_port", lambda scope: False, raising=False)
    monkeypatch.setenv("DUTI_LOCAL_CLIENTS", "172.18.0.1")
    monkeypatch.setenv("DUTI_LAN_LISTEN_PORT", "8082")
    assert api.is_local(Req(8080)) is True
    assert api.is_local(Req(8082)) is False
    assert api.allowed(Req(8082)) is False                 # no remote login cookie → /remote/login
    monkeypatch.setenv("DUTI_LAN_LISTEN_PORT", "nope")
    assert api.is_local(Req(8082)) is True                 # a typo never opens a port, the trust is the 8080 one
    gw = _compose()["services"]["gateway"]
    assert gw["environment"]["DUTI_LAN_LISTEN_PORT"] == "8082"
    assert gw["ports"] == ["127.0.0.1:${DUTI_UI_PORT:-8080}:8080", "127.0.0.1:${DUTI_PUBLIC_PORT:-8081}:8081",
                           "${DUTI_LAN_BIND:-127.0.0.1}:${DUTI_LAN_PORT:-8082}:8082"]


def test_publish_tokens_file_follows_env(monkeypatch, tmp_path):
    from libs.platform import PROJECT_ROOT
    from services.publish import tokens
    monkeypatch.delenv("DUTI_TOKENS_FILE", raising=False)
    assert tokens.env_file() == PROJECT_ROOT / ".env"
    monkeypatch.setenv("DUTI_TOKENS_FILE", str(tmp_path / "tokens.env"))
    assert tokens.env_file() == tmp_path / "tokens.env"


def test_temporal_address_and_namespace_honor_env(monkeypatch):
    monkeypatch.delenv("TEMPORAL_ADDRESS", raising=False)
    monkeypatch.delenv("TEMPORAL_NAMESPACE", raising=False)
    monkeypatch.setenv("DUTI_TEMPORAL_PORT", "7299")
    assert temporal_worker.temporal_address() == "127.0.0.1:7299"
    assert temporal_worker.temporal_namespace() == "default"

    monkeypatch.setenv("TEMPORAL_ADDRESS", "temporal:7233")
    monkeypatch.setenv("TEMPORAL_NAMESPACE", "duti-prod")
    assert temporal_worker.temporal_address() == "temporal:7233"
    assert temporal_worker.temporal_namespace() == "duti-prod"


def test_supervisor_skips_spawning_external_compose_services(monkeypatch):
    monkeypatch.setenv("DUTI_SVC_CATALOG_URL", "http://catalog:8101")
    monkeypatch.setenv("DUTI_SERVICE_TOKEN", "tok")
    spawned = []
    checked = []

    monkeypatch.setattr("services.edge.supervisor.healthy_url", lambda url, timeout_s=1.0: checked.append(url) or True)
    sup = Supervisor(["catalog"], log=lambda j, m: None, popen=lambda *a, **k: spawned.append(a))
    try:
        assert sup.start() == []
        assert spawned == []
        assert checked == ["http://catalog:8101"]
        assert sup.children == {}
    finally:
        sup.stop()


def test_rpc_bind_host_and_hosted_port(monkeypatch):
    monkeypatch.delenv("DUTI_RPC_HOST", raising=False)
    assert rpc.bind_host() == "127.0.0.1"
    monkeypatch.setenv("DUTI_RPC_HOST", "0.0.0.0")
    assert rpc.bind_host() == "0.0.0.0"
    monkeypatch.setenv("DUTI_RPC_HOST", "evil.example")
    assert rpc.bind_host() == "127.0.0.1"

    monkeypatch.setenv("DUTI_SVC_EDGE_PORT", "8108")
    assert rpc.hosted_port("edge") == 8108
    monkeypatch.setenv("DUTI_SVC_EDGE_PORT", "99999")
    assert rpc.hosted_port("edge") is None


def test_compose_ports_app_checks_gateway_ports():
    class Res:
        def __init__(self, out, rc=0):
            self.stdout, self.returncode = out, rc

    answers = {
        "temporal": Res("127.0.0.1:7233\n"),
        "postgres": Res("127.0.0.1:15432\n"),
        "s3": Res("127.0.0.1:18333\n"),
        "gateway": Res("127.0.0.1:8080\n"),
    }
    assert compose_ports.main(run=lambda argv, **kw: answers[argv[3]], include_app=True) == 0
    answers["gateway"] = Res(":0\n")
    assert compose_ports.main(run=lambda argv, **kw: answers[argv[3]], include_app=True) == 1


def test_app_services_give_headless_chrome_enough_shared_memory():
    """ADR-0039: cartoon renders run Chrome in the container; Docker's 64 MB /dev/shm is below its 256 MB floor."""
    for name, s in _compose()["services"].items():
        if s.get("image") == "duti/app:local" and name not in ("init", "local-ai-bridge"):
            assert s.get("shm_size") == "512m", name


def test_gateway_has_a_memory_ceiling_so_a_runaway_child_never_freezes_the_vm():
    """Job 0054 (2026-12-08): an 11-minute render took > 11 GB and froze WSL2. Renders, voices, beat, AI images / music
    run under the gateway: its ceiling kills the runaway step instead. Override per machine in .env, never `deploy:`."""
    gw = _compose()["services"]["gateway"]
    assert gw["mem_limit"] == "${DUTI_GATEWAY_MEM:-10g}"
    assert "DUTI_GATEWAY_MEM=" in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()


def test_media_models_download_into_a_volume_and_the_gpu_is_one_env_line():
    """ADR-0040: voices / Whisper / Demucs install on first use into duti-models at /app/models (read-only image);
    NVIDIA = compose.gpu.yaml, turned on by COMPOSE_FILE in .env — never in the default file (no GPU = no start)."""
    doc = _compose()
    assert "duti-models" in doc["volumes"]
    for name, s in doc["services"].items():
        if s.get("image") == "duti/app:local" and name != "local-ai-bridge":
            assert "duti-models:/app/models" in s["volumes"], name
        assert "gpus" not in s and "deploy" not in s, name
    gpu = yaml.safe_load((ROOT / "compose.gpu.yaml").read_text(encoding="utf-8"))
    assert gpu["services"] == {"gateway": {"gpus": "all", "environment": {"STUDIO_GPU": "nvidia"}}}
    studio = (ROOT / "Dockerfile").read_text(encoding="utf-8").split("AS studio", 1)[1]
    assert "COPY --from=uv /uv /usr/local/bin/uv" in studio
    for env in ("UV_NO_SYNC=1", "UV_FROZEN=1", "UV_PROJECT_ENVIRONMENT=/opt/venv", "UV_CACHE_DIR=/app/models/uv-cache"):
        assert env in studio, env


def test_claude_cli_is_in_the_image_and_its_login_on_the_state_volume():
    """ADR-0039 GĐ4: Claude Code CLI locked in tools/claude-code, linked into the studio stage; the login is never in the
    image — CLAUDE_CONFIG_DIR is on the volume duti-data (/var/lib/duti) of every app container."""
    import json
    pkg = json.loads((ROOT / "tools" / "claude-code" / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "tools" / "claude-code" / "package-lock.json").read_text(encoding="utf-8"))
    version = pkg["dependencies"]["@anthropic-ai/claude-code"]
    assert version[0].isdigit()                                                     # an exact version, no range
    assert lock["packages"]["node_modules/@anthropic-ai/claude-code"]["version"] == version
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    stage = dockerfile.split("AS claude", 1)[1].split("\nFROM ", 1)[0]
    assert "COPY tools/claude-code/package.json tools/claude-code/package-lock.json ./" in stage and "npm ci" in stage
    studio = dockerfile.split("AS studio", 1)[1]
    assert "COPY --from=claude /opt/claude-code /opt/claude-code" in studio
    assert "ln -s /opt/claude-code/node_modules/.bin/claude /usr/local/bin/claude" in studio
    assert "DISABLE_AUTOUPDATER=1" in studio
    for name, s in _compose()["services"].items():
        if s.get("image") == "duti/app:local" and name not in ("init", "local-ai-bridge"):
            assert s["environment"]["CLAUDE_CONFIG_DIR"] == "/var/lib/duti/state/claude", name
            assert "duti-data:/var/lib/duti" in s["volumes"], name


def test_ace_step_builds_its_own_venv_not_the_images_read_only_one(monkeypatch):
    """ADR-0039 GĐ4: AI music clones ACE-Step (git in the image) and `uv sync`s it in models/ — the image's uv settings
    for /opt/venv must not reach it; Pythons uv downloads land on the volume, not in /tmp (HOME)."""
    from services.media import music
    for k, v in {"UV_PROJECT_ENVIRONMENT": "/opt/venv", "UV_NO_SYNC": "1", "UV_FROZEN": "1",
                 "UV_PYTHON_DOWNLOADS": "never", "VIRTUAL_ENV": "/opt/venv", "UV_CACHE_DIR": "/app/models/uv-cache"}.items():
        monkeypatch.setenv(k, v)
    env = music._clean_env()
    assert not {"UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC", "UV_FROZEN", "UV_PYTHON_DOWNLOADS", "VIRTUAL_ENV"} & set(env)
    assert env["UV_CACHE_DIR"] == "/app/models/uv-cache"                     # the shared cache on the volume stays
    studio = (ROOT / "Dockerfile").read_text(encoding="utf-8").split("AS studio", 1)[1]
    assert "UV_PYTHON_INSTALL_DIR=/app/models/uv-python" in studio
    packages = studio.split("apt-get install", 1)[1].split("rm -rf", 1)[0].split()
    assert "git" in packages


def test_compose_init_hands_the_models_volume_to_the_app_user(tmp_path, monkeypatch):
    import compose_init
    calls = []
    for d in ("p", "lib"):
        (tmp_path / d).mkdir()
    monkeypatch.setattr(compose_init, "hand_over", lambda path, recursive, uid, gid: calls.append((path.name, recursive)))
    monkeypatch.setattr(compose_init, "can_write_as", lambda *a: True)
    models = tmp_path / "models"
    models.mkdir()
    monkeypatch.setenv("DUTI_UID", "4242")
    rc = compose_init.main(["--secrets", str(tmp_path / "sec"), "--data", str(tmp_path / "data"), "--projects",
                            str(tmp_path / "p"), "--library", str(tmp_path / "lib"), "--models", str(models)])
    assert rc == 0 and ("models", True) in calls      # owner differs from 4242 → handed over, contents too


def test_docker_points_at_the_machines_local_ai_and_prompt_folder_by_default():
    """ADR-0044 (was ADR-0041's opt-in file): AI local in Docker = local-ai-agent / Ollama running on the machine, from
    compose.yaml itself (own DUTI_* names: a native .env holds 127.0.0.1); the token mount stays in compose.localai.yaml
    (a missing folder would be made as root); the WSL bridge is a profile; the PROMPT folder is mounted read-only."""
    doc = _compose()
    for name, s in doc["services"].items():
        if s.get("image") == "duti/app:local" and name not in ("init", "local-ai-bridge"):
            env = s["environment"]
            assert env["STUDIO_LOCAL_AGENT_URL"].startswith("${DUTI_LOCAL_AGENT_URL:-http://host.docker.internal:8888"), name
            assert env["STUDIO_OLLAMA_URL"].startswith("${DUTI_OLLAMA_URL:-http://host.docker.internal:11434"), name
            assert env["DUTI_BROWSE_ROOTS"] == "/mnt/host-prompt", name
            assert "host.docker.internal:host-gateway" in s["extra_hosts"], name
            assert "${DUTI_PROMPT_HOST_DIR:-./library}:/mnt/host-prompt:ro" in s["volumes"], name
            assert not any("local-ai-agent" in v for v in s["volumes"]), name
    la = yaml.safe_load((ROOT / "compose.localai.yaml").read_text(encoding="utf-8"))
    assert set(la["services"]) == {"gateway", "creative"}
    for s in la["services"].values():
        assert s["volumes"] == ["${DUTI_LOCAL_AGENT_DIR:-~/local-ai-agent}/.logs:/opt/local-ai-agent/.logs:ro"]
    bridge = doc["services"]["local-ai-bridge"]
    assert bridge["profiles"] == ["local-ai-bridge"] and bridge["network_mode"] == "host"
    assert bridge["command"] == ["python", "tools/local_ai_bridge.py"] and bridge["read_only"] is True
    assert "ports" not in bridge


def test_compose_files_follow_the_machine_and_never_override_the_owner(tmp_path):
    """ADR-0044: make compose-up adds the GPU file on an NVIDIA machine, the token file when local-ai-agent is checked
    out, the WSL bridge on native Docker Engine; COMPOSE_FILE / COMPOSE_PROFILES of .env win."""
    import compose_files as cf
    (tmp_path / "agent" / ".logs").mkdir(parents=True)
    out = {"DUTI_CLAUDE_HOST_DIR": str(tmp_path / "logged-out")}       # not the real ~/.claude of who runs the test
    agent = {"DUTI_LOCAL_AGENT_DIR": str(tmp_path / "agent"), **out}
    yes, no = (lambda: True), (lambda: False)
    assert cf.args(agent, nvidia=yes, desktop=no, platform="linux") == [
        "-f", "compose.yaml", "-f", "compose.gpu.yaml", "-f", "compose.localai.yaml", "--profile", "local-ai-bridge"]
    assert cf.args({"DUTI_LOCAL_AGENT_DIR": str(tmp_path / "none"), **out}, nvidia=no, desktop=yes, platform="linux") == ["-f", "compose.yaml"]
    assert cf.args(agent, nvidia=yes, desktop=no, platform="darwin") == [
        "-f", "compose.yaml", "-f", "compose.gpu.yaml", "-f", "compose.localai.yaml"]
    assert cf.args({**agent, "COMPOSE_FILE": "compose.yaml", "COMPOSE_PROFILES": "x"}, nvidia=yes, desktop=no, platform="linux") == []
    env = tmp_path / ".env"
    env.write_text("SECRET_TOKEN=abc\nexport COMPOSE_FILE='compose.yaml:compose.gpu.yaml'\n", encoding="utf-8")
    assert cf.env_file(env) == {"COMPOSE_FILE": "compose.yaml:compose.gpu.yaml"}   # only the keys it needs
    mk = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "$$(uv run python tools/compose_files.py) up -d --build" in mk


def test_the_machine_claude_login_is_shared_only_when_there_is_one(tmp_path):
    """ADR-0066: logged in on the machine → the same live login in gateway + creative; the container keeps its own config
    folder (no host settings / hooks), the folder is mounted read-write (token renewal), the default file has none of it."""
    import compose_files as cf
    base = {"DUTI_LOCAL_AGENT_DIR": str(tmp_path / "none"), "DUTI_CLAUDE_HOST_DIR": str(tmp_path / "claude")}
    ask = lambda env: cf.args(env, nvidia=lambda: False, desktop=lambda: True, platform="linux")     # noqa: E731
    assert ask(base) == ["-f", "compose.yaml"]
    (tmp_path / "claude").mkdir()
    assert ask(base) == ["-f", "compose.yaml"]                                   # macOS: the folder, no login file
    (tmp_path / "claude" / ".credentials.json").write_text("{}", encoding="utf-8")
    assert ask(base) == ["-f", "compose.yaml", "-f", "compose.claude.yaml"]
    assert ask({**base, "COMPOSE_FILE": "compose.yaml"}) == []
    services = yaml.safe_load((ROOT / "compose.claude.yaml").read_text(encoding="utf-8"))["services"]
    assert set(services) == {"gateway", "creative"}
    for svc in services.values():
        assert svc["environment"] == {"CLAUDE_SECURESTORAGE_CONFIG_DIR": "/mnt/host-claude"}
        assert svc["volumes"] == ["${DUTI_CLAUDE_HOST_DIR:-~/.claude}:/mnt/host-claude"]
    main = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert "host-claude" not in main and "CLAUDE_CONFIG_DIR: /var/lib/duti/state/claude" in main


def test_machine_tasks_in_the_container_report_on_the_container(monkeypatch):
    """ADR-0044: Kiểm tra runs the Python suite (no node / make check in the image), doctor says it is the container,
    wsl_check is refused with a hint; the image marks itself (DUTI_CONTAINER) and has make + ps + pytest."""
    from libs.contracts.tasks import TaskError
    from services.orchestrator import tasks as T
    monkeypatch.setenv("DUTI_CONTAINER", "1")
    assert T.KINDS["check"].build({}).argv == ["uv", "run", "pytest", "-q", "-p", "no:cacheprovider"]
    assert "trong Docker" in T.KINDS["doctor"].build({}).title
    with pytest.raises(TaskError, match="không áp dụng trong Docker"):
        T.KINDS["wsl_check"].build({})
    monkeypatch.delenv("DUTI_CONTAINER")
    assert T.KINDS["wsl_check"].build({}).argv == ["./scripts/wsl_check.sh"]
    df = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "DUTI_CONTAINER=1" in df.split("AS base", 1)[1].split("FROM", 1)[0]
    studio = df.split("AS studio", 1)[1]
    assert "make procps" in studio and "uv sync --frozen --no-install-project" in studio


def test_folder_picker_starts_at_the_machine_folder_mounted_into_docker(tmp_path, monkeypatch):
    from libs.platform.platform import browse_roots
    monkeypatch.setenv("DUTI_BROWSE_ROOTS", f"{tmp_path}:{tmp_path / 'missing'}")
    roots = browse_roots("linux")
    assert roots[0] == {"name": f"Thư mục của máy ({tmp_path.name})", "path": str(tmp_path)}
    assert [r["name"] for r in roots[1:]] == ["Thư mục home"]


def test_local_ai_bridge_listens_on_the_docker_bridge_ip_only():
    import pytest

    import local_ai_bridge as b
    assert b.check_bind("172.17.0.1") == "172.17.0.1"
    for bad in ("0.0.0.0", "127.0.0.1", "8.8.8.8", "::"):
        with pytest.raises(ValueError):
            b.check_bind(bad)
    assert b.parse_ports("8888, 11434") == [8888, 11434]
    for bad in ("", "0", "70000", "x"):
        with pytest.raises(ValueError):
            b.parse_ports(bad)
    assert b.main(["--bind", "0.0.0.0"]) == 2                          # refuses, never listens on every interface


def test_local_ai_bridge_forwards_a_connection_to_loopback():
    import asyncio

    import local_ai_bridge as b

    async def go():
        async def echo(r, w):
            w.write(b"pong:" + await r.read(4))
            await w.drain()
            w.close()
        upstream = await asyncio.start_server(echo, "127.0.0.1", 0)
        port = upstream.sockets[0].getsockname()[1]
        front = await asyncio.start_server(b._handler(port), "127.0.0.1", 0)
        r, w = await asyncio.open_connection("127.0.0.1", front.sockets[0].getsockname()[1])
        w.write(b"ping")
        await w.drain()
        data = await asyncio.wait_for(r.read(100), 5)
        w.close()
        front.close()
        upstream.close()
        return data
    assert asyncio.run(go()) == b"pong:ping"
