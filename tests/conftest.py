import pytest

from libs.platform import MACHINE_KEYS


from services.orchestrator.port import OrchestratorAdapter as _Adapter  # noqa: E402

if not hasattr(_Adapter, "_real_engine_start"):     # once, before any fixture patches it: the real one, for
    _Adapter._real_engine_start = _Adapter.engine_start   # tests/orchestrator/test_temporal_dev.py


class FakeEngine:
    """The engine of an app a test starts: runs StudioStartWorkflow's recover once (its LINE / log lines are the real
    ones), runs no job — a test that needs jobs to move drives Runner.tick() itself, or starts a real dev server."""

    def __init__(self, runner, publish=None, recover=None):
        self.runner = runner
        self.resumed = list(recover()) if recover else []

    def stop(self) -> None:
        pass


def _fake_engine_start(self, runner, publish=None, recover=None):
    return FakeEngine(runner, publish, recover)


@pytest.fixture(autouse=True)
def _no_machine_env(monkeypatch):
    """Tests must not depend on this machine's .env (libs/platform/__init__ copies MACHINE_KEYS into os.environ)."""
    for key in MACHINE_KEYS:
        monkeypatch.delenv(key, raising=False)
    # ...nor on where they run: the Docker image sets DUTI_PROFILE=hosted + DUTI_CONTAINER=1 (Dockerfile base), which
    # turned off ai.local / ops.machine for every test of `docker build --target test`. A test of a profile sets it.
    for key in ("DUTI_PROFILE", "DUTI_CONTAINER"):
        monkeypatch.delenv(key, raising=False)
    # Temporal is the only orchestrator (ADR-0030): an app started by a test (its lifespan) would connect to the REAL
    # Temporal of this machine (:7233) and its workers would take the real jobs' activities. Its engine_start is a
    # FakeEngine here (below); a test of the engine builds its own dev server (WorkflowEnvironment.start_local).
    monkeypatch.setenv("DUTI_TEMPORAL_PORT", "1")                 # nothing reachable even if a test forgets the above
    from services.orchestrator.port import OrchestratorAdapter
    monkeypatch.setattr(OrchestratorAdapter, "engine_start", _fake_engine_start)
    # Service processes (ADR-0024): tests patch catalog / channels in THIS process, so every port stays in-process; a
    # test of the RPC starts its own child and sets the env itself. No URL / token of a gateway leaks into a test.
    monkeypatch.setenv("DUTI_SERVICES_REMOTE", "")
    # ...and no process a test starts reads this machine's .env (a notify child would hold the REAL LINE token and
    # call LINE: found in G5.2, nothing was changed on the OA). In this process read_dotenv is patched by the tests.
    monkeypatch.setenv("DUTI_DOTENV", "0")
    monkeypatch.setenv("DUTI_TRACE", "0")                        # no spans / JSON logs unless a test turns them on (ADR-0031)
    import os
    for key in [k for k in os.environ if k.startswith("DUTI_SVC_") or k in ("DUTI_SERVICE_TOKEN", "DUTI_SERVICE_SELF")]:
        monkeypatch.delenv(key)


GATEWAY_THREADS = ("runner", "agent-lane", "publish-schedule", "tasks")   # services/edge/app.py lifespan, TaskManager


CONFIG_READERS = ("libs.contracts.studio_config", "services.orchestrator.runner", "services.creative.series_plan",
                  "services.creative.stage_cli", "services.creative.claude_api")


@pytest.fixture(autouse=True)
def _no_owner_engine_choice(monkeypatch):
    """Not the engine / models the studio owner saved on Trạng thái → Engine & model (config/studio.yaml creative:
    engine, model, stages, fallback_models — 2026-12-10: saving "local · qwen3:14b" failed tests that
    expect the machine's engine). The rest of config/studio.yaml is read as it stands."""
    import sys
    from libs.contracts import studio_config
    real = studio_config.config

    def config() -> dict:
        cfg = real()
        c = dict(cfg.get("creative") or {})
        c.update(engine="", claude_model="", model="", stages={}, fallback_models=[])
        return {**cfg, "creative": c}
    for name in CONFIG_READERS:
        mod = sys.modules.get(name) if name != "libs.contracts.studio_config" else studio_config
        if mod is not None and getattr(mod, "config", None) is real:
            monkeypatch.setattr(mod, "config", config)


@pytest.fixture(autouse=True)
def _no_machine_local_config(monkeypatch, tmp_path_factory):
    """Not this machine's config/studio.local.yaml (the app's per-machine choices, ADR-0035)."""
    monkeypatch.setenv("STUDIO_LOCAL_CONFIG", str(tmp_path_factory.mktemp("localcfg") / "studio.local.yaml"))


@pytest.fixture(autouse=True)
def _no_gateway_thread_outlives_its_test():
    """A test that runs the app's lifespan (threads mode) starts the runner / agent / publish / task threads; shutdown
    only sets their stop flag. A tick still running then went on into the NEXT test — STUDIO_DATA_DIR is process-wide —
    and paused that test's series ("job đã bị xoá": not in the old runner's store). Seen as two flaky series tests of
    test_gateway.py, more often on a busy machine. Wait for them here (G5.7)."""
    import threading
    before = {t for t in threading.enumerate() if t.name in GATEWAY_THREADS}
    yield
    for t in [t for t in threading.enumerate() if t.name in GATEWAY_THREADS and t not in before]:
        t.join(timeout=15)


@pytest.fixture(autouse=True)
def _free_gpu():
    """services/orchestrator/gpu.py is process-wide: a test that ends while holding it must not block the next one."""
    from services.orchestrator import gpu
    gpu._reset_for_tests()
    yield
    gpu._reset_for_tests()


@pytest.fixture(autouse=True)
def _no_orphans(monkeypatch):
    """services/orchestrator/orphans.py reads the real `ps`: a job someone runs by hand on this machine must not change a test."""
    from services.orchestrator import orphans
    monkeypatch.setattr(orphans, "cached", lambda ttl_s=5.0: [])


@pytest.fixture(autouse=True)
def _no_public_url(monkeypatch, tmp_path_factory):
    """services/edge/public_url.py: not this machine's projects/public_url.json nor PUBLIC_URL / NGROK_DOMAIN in .env."""
    from services.edge import public_url
    f = tmp_path_factory.mktemp("public") / "public_url.json"
    monkeypatch.setattr(public_url, "_file", lambda: f)
    monkeypatch.setattr(public_url, "get_secret", lambda key: None)


@pytest.fixture(autouse=True)
def _no_link_check_network(monkeypatch):
    """services/qa/link_check.py never asks a real site in tests: every link "opens" (200) unless a test says otherwise."""
    from services.qa import link_check
    monkeypatch.setattr(link_check, "_fetch", lambda url, method, timeout: 200)
    monkeypatch.setattr(link_check, "_online", lambda: True)


@pytest.fixture(autouse=True)
def _no_commons_network(monkeypatch):
    """services/media/commons.py never asks Wikimedia in tests: a test that fetches pictures fakes both calls itself."""
    from services.media import commons

    def offline(*_a, **_k):
        raise commons.CommonsError("tests: no network")
    monkeypatch.setattr(commons, "_get_json", offline)
    monkeypatch.setattr(commons, "_get_bytes", offline)
    # nor Natural Earth: tools/compose_init.py fetches the cartoons' maps (ADR-0053 K3) — tests of it fake the call
    monkeypatch.setenv("STUDIO_SKIP_MAPS", "1")


@pytest.fixture(autouse=True)
def _no_real_learnings(monkeypatch, tmp_path_factory):
    """services/catalog/learnings.py: prompts in tests never carry this machine's library/learnings.md."""
    monkeypatch.setenv("STUDIO_LEARNINGS", str(tmp_path_factory.mktemp("learn") / "learnings.md"))


@pytest.fixture(autouse=True)
def _no_real_model_quota(monkeypatch, tmp_path):
    """services/creative/model_quota.py: a model out of day quota in one test is never skipped in the next, nor read
    from this machine's projects/_models/quota_day.json."""
    monkeypatch.setenv("STUDIO_MODEL_QUOTA", str(tmp_path / "_model_quota.json"))


@pytest.fixture(autouse=True)
def _no_whisper(monkeypatch):
    """services/media/align.py: tests never run this machine's Whisper (models/venvs/whisper) unless they fake it."""
    monkeypatch.setenv("STUDIO_ALIGN", "0")


@pytest.fixture(autouse=True)
def _no_real_channels(monkeypatch, tmp_path_factory):
    """services/catalog/channel.py: tests never read this machine's library/channels/ (no profile = nothing changes) nor its
    channel.default (config/studio.yaml): every test starts from the shipped default "main"."""
    from libs.contracts import channels as channel      # DIR / CONFIG live there since ADR-0018 (channel.py reads them live)
    monkeypatch.setattr(channel, "DIR", tmp_path_factory.mktemp("channels"))
    cfg = tmp_path_factory.mktemp("channel_cfg") / "studio.yaml"
    cfg.write_text("channel:\n  default: main\n", encoding="utf-8")
    monkeypatch.setattr(channel, "CONFIG", cfg)


@pytest.fixture(autouse=True)
def _no_real_sfx_library(monkeypatch, tmp_path_factory):
    """services/media/sfx.py: tests make / read sounds in a temp folder, never this machine's library/sfx/."""
    from services.media import sfx
    lib = tmp_path_factory.mktemp("sfx")
    monkeypatch.setattr(sfx, "LIB", lib)
    monkeypatch.setattr(sfx, "BUILTIN", lib / "_builtin")


@pytest.fixture(autouse=True)
def _no_remote_env(monkeypatch):
    """services/bff/remote.py: not this machine's STUDIO_REMOTE_PASSWORD / STUDIO_REMOTE_TEST / STUDIO_UI_ORIGINS (.env)."""
    from services.bff import remote
    monkeypatch.setattr(remote, "get_secret", lambda key: None)
    monkeypatch.delenv("STUDIO_UI_ORIGINS", raising=False)
    import libs.platform.env as env
    real = env.get_secret
    monkeypatch.setattr(env, "get_secret", lambda key: None if key == "STUDIO_UI_ORIGINS" and key not in __import__("os").environ else real(key))


@pytest.fixture
def puppet_lib(tmp_path, monkeypatch):
    """A puppet library in tmp: niblet + biscuit approved, frost a DRAFT without a voice — tests never depend on which
    characters the person has approved in library/puppets (all of them, since 2026-12-03)."""
    import json as _json
    import shutil as _sh
    from services.media import puppet as P
    lib = tmp_path / "puppets"
    for pid in ("niblet", "biscuit", "frost"):
        _sh.copytree(P.PUPPETS / pid, lib / pid)
    f = lib / "frost" / "puppet.json"
    meta = _json.loads(f.read_text(encoding="utf-8"))
    meta.update(status="draft", voice="")
    f.write_text(_json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    monkeypatch.setattr(P, "PUPPETS", lib)
    return lib
