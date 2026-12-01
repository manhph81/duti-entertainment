"""Compose profile `app` structure, external RPC supervisor, and Temporal address resolution (PLAN G6.3)."""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import compose_ports  # noqa: E402
from libs.common import rpc  # noqa: E402
from services.edge.supervisor import Supervisor  # noqa: E402
from services.orchestrator import temporal_worker  # noqa: E402


def test_compose_yaml_defines_all_remote_services_and_gateway():
    doc = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))
    svc_cfg = yaml.safe_load((ROOT / "config" / "services.yaml").read_text(encoding="utf-8"))
    expected_remote = set(svc_cfg["remote"])
    services = doc["services"]

    assert expected_remote <= set(services)
    assert "gateway" in services
    assert "service_token" in doc["secrets"]
    assert "duti-data" in doc["volumes"]

    for name in (*sorted(expected_remote), "gateway"):
        s = services[name]
        assert s["profiles"] == ["app"]
        assert s["read_only"] is True
        assert "/tmp" in s["tmpfs"]
        assert "duti-data:/var/lib/duti" in s["volumes"]
        assert "service_token" in s["secrets"]
        assert "database_url" in s["secrets"]
        env = s["environment"]
        assert env["DUTI_PROFILE"] == "hosted"
        assert env["TEMPORAL_ADDRESS"] == "temporal:7233"
        assert env["DUTI_SERVICE_TOKEN_FILE"] == "/run/secrets/service_token"

    gw_env = services["gateway"]["environment"]
    assert "DUTI_SVC_EDGE_URL" not in gw_env
    assert "DUTI_SVC_ORCHESTRATOR_URL" not in gw_env
    assert gw_env["STUDIO_LISTEN"] == "0.0.0.0"
    assert gw_env["DUTI_PUBLIC_LISTEN"] == "0.0.0.0"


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
