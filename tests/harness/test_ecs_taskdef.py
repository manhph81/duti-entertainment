"""The ECS task definition example starts something that exists and that the load balancer can reach (ADR-0015)."""
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONTAINERS = json.loads((ROOT / "deploy/aws/ecs/taskdef.bff.example.json").read_text(encoding="utf-8"))["containerDefinitions"]


def test_the_command_is_a_module_that_can_run():
    for c in CONTAINERS:
        assert c["command"][:2] == ["python", "-m"]
        f = ROOT / (c["command"][2].replace(".", "/") + ".py")
        assert f.is_file() and '__name__ == "__main__"' in f.read_text(encoding="utf-8"), c["command"]


def test_it_listens_where_the_load_balancer_looks_and_trusts_nobody():
    for c in CONTAINERS:
        env = {e["name"]: e["value"] for e in c["environment"]}
        assert c["command"][c["command"].index("--port") + 1] == str(c["portMappings"][0]["containerPort"])
        assert env["STUDIO_LISTEN"] == "0.0.0.0"
        caps = yaml.safe_load((ROOT / "config/capabilities.yaml").read_text(encoding="utf-8"))["capabilities"]
        assert caps["auth.trust_machine"]["profiles"][env["DUTI_PROFILE"]] is False       # open to the network → everyone logs in
