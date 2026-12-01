"""services/qa/link_check.py — source links of a research must open; where they don't, the studio recommends redoing the
research (job 0023, series S07: a model-made research with `nature.com/causality-3` → 404)."""

import json
import socket
import urllib.error
from pathlib import Path

import pytest

from services.notify import line_api
from services.notify.commands import Command
from services.orchestrator.runner import ClaudeResult, Runner
from services.orchestrator.store import Store
from services.orchestrator import checkpoint, fixes
from services.qa import link_check
from services.creative import series

REAL = "https://pubmed.ncbi.nlm.nih.gov/15939837/"
GONE = "https://www.nature.com/causality-3"
BLOCKED = "https://www.nih.gov/child-cognition-3"
NOHOST = "https://no-such-host.invalid/x"


def fake_web(calls: list | None = None):
    """REAL opens · GONE is 404 · BLOCKED refuses scripts (403) · NOHOST does not resolve."""
    def fetch(url, method, timeout):
        if calls is not None:
            calls.append((url, method))
        if url == NOHOST:
            raise urllib.error.URLError(socket.gaierror(socket.EAI_NONAME, "Name or service not known"))   # -2 Linux · 8 macOS
        return {GONE: 404, BLOCKED: 403}.get(url, 200)
    return fetch


def _fact(fid: str, url: str) -> dict:
    status = {GONE: "NOT_FOUND", BLOCKED: "ACCESS_RESTRICTED"}.get(url, "VERIFIED")
    return {"id": fid, "claim_vi": f"fact {fid}", "source": {"citation": "x", "url": url, "status": status},
            "evidence": "review", "caveats": "-"}


@pytest.fixture
def data(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    return tmp_path


def test_a_link_is_dead_only_when_the_page_or_host_is_not_there(data):
    fetch = fake_web()
    assert link_check.check_one(REAL, fetch)["state"] == "ok"
    assert link_check.check_one(GONE, fetch) == {"state": "dead", "code": 404, "note": "trang không tồn tại (404)"}
    assert link_check.check_one(BLOCKED, fetch)["state"] == "unknown"          # 403: a site that refuses scripts
    assert link_check.check_one(NOHOST, fetch)["state"] == "dead"
    assert link_check.check_one("ftp://x/y", fetch)["state"] == "dead"
    assert link_check.check_one(REAL, lambda u, m, t: 410)["state"] == "dead"

    def slow(url, method, timeout):
        raise TimeoutError("timed out")
    assert link_check.check_one(REAL, slow)["state"] == "unknown"              # a timeout is never "dead"
    calls = []
    link_check.check_one(BLOCKED, fake_web(calls))
    assert calls == [(BLOCKED, "HEAD"), (BLOCKED, "GET")]                       # HEAD refused → one GET


def test_an_offline_machine_marks_nothing_dead(data, monkeypatch):
    monkeypatch.setattr(link_check, "_online", lambda: False)
    got = link_check.check([NOHOST], fake_web())
    assert got[NOHOST]["state"] == "unknown" and "không có mạng" in got[NOHOST]["note"]


def test_results_are_cached_except_unknown(data):
    calls = []
    link_check.check([REAL, GONE, BLOCKED], fake_web(calls))
    calls.clear()
    got = link_check.check([REAL, GONE, BLOCKED], fake_web(calls))
    assert [c[0] for c in calls] == [BLOCKED, BLOCKED]                           # ok / dead from the cache
    assert got[GONE]["state"] == "dead" and got[REAL]["state"] == "ok"


def test_research_issues_block_dead_links_and_warn_unknown(data, monkeypatch):
    monkeypatch.setattr(link_check, "_fetch", fake_web())
    issues, warns = link_check.research_issues({"facts": [_fact("f01", REAL), _fact("f02", GONE), _fact("f03", BLOCKED)]})
    assert len(issues) == 1 and "f02" in issues[0] and GONE in issues[0] and "không tự dựng URL" in issues[0]
    assert len(warns) == 1 and "f03" in warns[0]


def test_disabled_check_finds_nothing(data, monkeypatch):
    monkeypatch.setattr(link_check, "settings", lambda: {**link_check.DEFAULTS, "enabled": False})
    assert link_check.check([GONE], fake_web()) == {}


def test_series_plan_with_a_made_up_link_does_not_pass(data, monkeypatch):
    monkeypatch.setattr(link_check, "_fetch", fake_web())
    facts = [_fact(f"f{i:02d}", REAL) for i in range(1, 7)]
    facts[3] = _fact("f04", GONE)
    plan = {"title": "T", "hashtag": "#tenseries", "research": {"topic": "t", "researched_at": "2026-11-25", "facts": facts, "avoid": []},
            "episodes": [{"n": 1, "title": "Tập một hay", "question": "Vì sao ngủ trưa giúp nhớ bài?", "angle": "thí nghiệm",
                          "fact_ids": ["f01", "f02", "f03"], "open_loop": "Vậy ngủ đêm giúp nhớ bài ra sao?"},
                         {"n": 2, "title": "Tập hai hay", "question": "Ngủ đêm giúp nhớ bài ra sao?", "angle": "mẹo",
                          "fact_ids": ["f04", "f05", "f06"], "recap": "Ngủ trưa giúp nhớ.", "open_loop": ""}]}
    assert series.review(plan, 2)["passed"]                                     # the plain QA does not open links
    qa = series.checked_review(plan, 2)
    assert not qa["passed"] and any(GONE in i for i in qa["issues"])
    plan["research"]["facts"][3] = _fact("f04", BLOCKED)
    qa = series.checked_review(plan, 2)
    assert qa["passed"] and qa["source_warnings"] and any(BLOCKED in w for w in qa["warnings"])


def _failed_script(job: Path, dead: bool, block_rule: str | None = "avoid") -> None:
    (job / "qa").mkdir(parents=True)
    issues = [{"level": "BLOCK", "rule": block_rule, "message": "Giống câu cần tránh: “x”"}] if block_rule else []
    (job / "qa" / "script_review.json").write_text(json.dumps({"passed": False, "issues": issues}), encoding="utf-8")
    research = {"topic": "t", "researched_at": "2026-11-25", "facts": [_fact("f01", REAL), _fact("f02", GONE if dead else REAL)],
                "angles": [], "avoid": []}
    (job / "research_brief.json").write_text(json.dumps(research), encoding="utf-8")
    link_check.save(job.name, research, fake_web())


def test_a_dead_source_link_recommends_redoing_the_research(data):
    _failed_script(data / "0023", dead=True)
    opts = fixes.options("0023", "script", "qa_failed")
    assert [o["id"] for o in opts] == ["redo_research", "retry_script"] and opts[0]["recommended"]
    assert "1 link nguồn không mở được (f02)" in opts[0]["effect"] and "Link nguồn chết vẫn còn" in opts[1]["effect"]
    assert GONE in fixes.research_note("0023")
    _failed_script(data / "0024", dead=False, block_rule="numbers")             # links fine, research QA rule → rewrite first
    opts = fixes.options("0024", "script", "qa_failed")
    assert [o["id"] for o in opts] == ["retry_script", "redo_research"] and opts[0]["recommended"]
    for jid, rule in (("0025", "hook"), ("0026", "avoid")):                     # the writing itself: only rewrite (job 0023)
        _failed_script(data / jid, dead=False, block_rule=rule)
        opts = fixes.options(jid, "script", "qa_failed")
        assert [o["id"] for o in opts] == ["retry_script"] and opts[0]["recommended"]
    _failed_script(data / "0027", dead=False, block_rule=None)                  # nothing blocking: no fix to offer
    assert fixes.options("0027", "script", "qa_failed") == []
    assert fixes.options("0023", "script", "tool_error") == []


def test_runner_redoes_the_research_the_person_picked(data):
    job = data / "0023"
    _failed_script(job, dead=True)
    (job / "brief.json").write_text(json.dumps({"topic": "Trẻ 3 tuổi", "audience": "Gen Z", "duration_s": 60, "platforms": ["tiktok"], "goal": "follow"}),
                                    encoding="utf-8")
    checkpoint.write("0023", "intake", "completed", artifacts={"brief": "brief.json"})
    checkpoint.write("0023", "research", "completed", artifacts={})
    store = Store(data / "studio.db")
    store.add("0023", "U1")
    store.update("0023", state="failed", stage="script", reason="qa_failed")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)
    reply = r.handle(Command("fix", job="0023", args={"fix": "redo_research"}), "U1")
    assert "làm lại từ bước Research" in reply
    row = store.get("0023")
    assert (row["state"], row["stage"]) == ("queued", "research") and GONE in row["feedback"]
    assert checkpoint.read("0023", "research") is None and checkpoint.read("0023", "intake")["status"] == "completed"


def test_chat_agent_research_with_a_dead_link_goes_back_to_the_agent(data, monkeypatch):
    monkeypatch.setattr(link_check, "_fetch", fake_web())
    job = data / "0030"
    job.mkdir()
    research = {"topic": "t", "researched_at": "2026-11-25", "facts": [_fact("f01", REAL), _fact("f02", GONE)], "angles": [], "avoid": []}
    (job / "research_brief.json").write_text(json.dumps(research), encoding="utf-8")
    store = Store(data / "studio.db")
    store.add("0030", "U1")
    store.update("0030", state="waiting_agent", stage="research")
    checkpoint.write("0030", "research", "completed", artifacts={})
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)
    r._pickup_agent_work()
    row = store.get("0030")
    assert row["state"] == "waiting_agent" and row["stage"] == "research" and GONE in (row["feedback"] or "")
    assert checkpoint.read("0030", "research") is None
    assert json.loads((job / "qa" / "research_links.json").read_text())["results"][1]["state"] == "dead"


def test_a_temporary_dns_failure_is_not_a_dead_link(data):
    """EAI_AGAIN ("temporary failure in name resolution", busy / flaky DNS) says nothing about the page: unknown, and
    not cached — only "no such name" is dead."""
    def flaky(url, method, timeout):
        raise urllib.error.URLError(socket.gaierror(socket.EAI_AGAIN, "Temporary failure in name resolution"))
    r = link_check.check([REAL], fetch=flaky)[REAL]
    assert r["state"] == "unknown"
    assert link_check.check([REAL], fetch=fake_web())[REAL]["state"] == "ok"          # not cached: asked again


def test_links_to_this_machine_or_the_lan_are_never_fetched(data, monkeypatch):
    """The URL comes from a model: a link to 127.0.0.1 / the LAN / the cloud metadata address is not a public source
    and is never requested (SSRF) — literal IPs, names resolving to such an address, and redirects to them."""
    calls = []
    for url in ("http://127.0.0.1:8080/healthz", "http://192.168.1.1/admin", "http://169.254.169.254/latest/meta-data",
                "http://[::1]:8081/healthz", "http://localhost/x", "http://10.0.0.5/"):
        r = link_check.check_one(url, fetch=fake_web(calls))
        assert r["state"] == "dead" and "nội bộ" in r["note"], url
    assert calls == []
    monkeypatch.setattr(link_check.socket, "getaddrinfo", lambda host, *a, **k: [(2, 1, 6, "", ("10.1.2.3", 80))])
    with pytest.raises(link_check.InternalAddress):
        link_check._guard("https://intranet.example/doc")                       # a public-looking name → a LAN address
    with pytest.raises(link_check.InternalAddress):
        link_check._CheckedRedirect().redirect_request(None, None, 302, "Found", {}, "http://192.168.0.10/")
    guarded = lambda u, m, t: (link_check._guard(u), 200)[1]                         # noqa: E731 — what _fetch does first
    assert link_check.check_one("https://intranet.example/doc", fetch=guarded)["state"] == "dead"


def test_a_person_waiting_gets_an_answer_in_time(data, monkeypatch):
    """POST /series/{sid}/plan/answer checks links while the person waits: what is not answered within budget_s is
    unknown (a warning, not cached), never a hang and never a block."""
    import threading
    gate = threading.Event()

    def slow(url, method, timeout):
        if url == BLOCKED:
            gate.wait(3)
        return 200
    import time
    t0 = time.monotonic()
    got = link_check.check([REAL, BLOCKED], fetch=slow, budget_s=0.3)
    gate.set()
    assert time.monotonic() - t0 < 2 and got[REAL]["state"] == "ok" and got[BLOCKED]["state"] == "unknown"
    assert "kịp" in got[BLOCKED]["note"]
