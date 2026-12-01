"""QA as its own process (ADR-0024 §7, PLAN G5.3): the same calls in-process and over RPC give the same answers —
script review, hook scores, captions (which ask catalog for the channel rule), source links (tuples back), and the two
that write the job's files (hook annotations, link results) leave the same files."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

from libs.common import rpc
from libs.contracts import channels as chan_contract
from libs.contracts.ports.qa import QaPort
from services.edge.supervisor import Supervisor
from services.qa.port import QaAdapter
from test_captions import GOOD, _job  # noqa: E402  (tests/qa/test_captions.py: the job of the caption tests)

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX processes (macOS / WSL2)")
CHILD = Path(__file__).with_name("qa_child.py")


@pytest.fixture
def world(tmp_path, monkeypatch):
    j = _job(tmp_path, monkeypatch)
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})
    sup = Supervisor(["qa"], log=lambda job, msg: None,
                     command=lambda name, port: [sys.executable, str(CHILD), "--port", str(port),
                                                 "--channels", str(chan_contract.DIR), "--config", str(chan_contract.CONFIG)])
    assert sup.start() == []
    yield j, rpc.remote_adapter("qa", QaPort)
    sup.stop()


def _outcome(fn, *a, **kw):
    try:
        return "ok", fn(*a, **kw)
    except Exception as exc:                                 # the same class + text on both sides
        return type(exc).__name__, str(exc)


def test_qa_contract_in_process_and_over_rpc_are_the_same(world):
    j, remote = world
    local = QaAdapter()
    script = json.loads((j / "script.json").read_text(encoding="utf-8"))
    brief = json.loads((j / "brief.json").read_text(encoding="utf-8"))
    research = json.loads((j / "research_brief.json").read_text(encoding="utf-8"))
    results = [{"fact": "f02", "url": "https://x.org/a", "state": "ok", "note": "200"},
               {"fact": "f03", "url": "https://x.org/b", "state": "dead", "note": "404"},
               {"fact": "f05", "url": "https://x.org/c", "state": "unknown", "note": "timeout"}]
    calls = [
        ("script_review", (script, brief, research), {}),
        ("script_review", (script, brief, None), {"min_score": 99}),
        ("hook_score", ("Chỉ 24 giờ thức, não mất 10% ghi nhớ.",), {}),
        ("hook_score", ("Bạn có biết?",), {"spoken": "Bạn có biết không?", "story": True}),
        ("hook_section_score", (script["sections"][0],), {}),
        ("caption_brief", ("0042",), {}),
        ("captions_review", ("0042", GOOD), {}),
        ("captions_review", ("0042",), {}),
        ("links_issues_from", (results,), {}),
        ("links_research_issues", (research,), {}),
        ("links_dead", ("0042",), {}),
        ("captions_review", ("9999", GOOD), {}),                       # no such job: the same error both sides
    ]
    for name, a, kw in calls:
        want = _outcome(getattr(local, name), *a, **kw)
        assert _outcome(getattr(remote, name), *a, **kw) == want, name
    assert isinstance(remote.links_issues_from(results), tuple)


def test_what_qa_writes_is_the_same_from_the_service(world):
    j, remote = world
    local = QaAdapter()
    research = json.loads((j / "research_brief.json").read_text(encoding="utf-8"))
    a, b = j / "a.json", j / "b.json"
    shutil.copy(j / "script.json", a)
    shutil.copy(j / "script.json", b)
    assert local.hook_annotate_file(a) == remote.hook_annotate_file(b)
    assert a.read_text(encoding="utf-8") == b.read_text(encoding="utf-8")
    saved_local = local.links_save("0042", research)
    written = sorted(p.name for p in j.rglob("*") if p.is_file())
    assert remote.links_save("0042", research) == saved_local
    assert sorted(p.name for p in j.rglob("*") if p.is_file()) == written
    assert remote.links_dead("0042") == local.links_dead("0042")


def test_a_function_argument_never_crosses_rpc(world):
    _, remote = world
    with pytest.raises(TypeError, match="RPC cannot send function"):
        remote.links_research_issues({"facts": []}, fetch=lambda u, m, t: 200)
