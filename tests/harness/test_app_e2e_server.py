"""tools/app_e2e_server.py (SPEC P-8 web E2E): the real gateway, never this machine's data, .env, LINE or Temporal."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import app_e2e_server as e2e  # noqa: E402


def test_everything_it_writes_or_reads_per_machine_is_in_the_temp_folder(tmp_path):
    env = e2e.environment(tmp_path)
    for key in ("STUDIO_DATA_DIR", "STUDIO_MUSIC_DIR", "STUDIO_LEARNINGS", "DUTI_TOKENS_FILE"):
        assert Path(env[key]).is_relative_to(tmp_path), key
    assert env["DUTI_DOTENV"] == "0" and env["DUTI_UI_APP"] == "expo" and env["DUTI_SERVICES_REMOTE"] == ""
    assert not env["LINE_CHANNEL_ACCESS_TOKEN"] and not env["LINE_OWNER_USER_ID"]      # nothing reaches LINE
    assert env["STUDIO_OLLAMA_URL"] == env["STUDIO_LOCAL_AGENT_URL"] == e2e.CLOSED
    assert e2e.StubEngine().resumed == []                                                  # no Temporal, no job runs


def test_it_refuses_to_start_without_the_web_export(tmp_path, monkeypatch):
    monkeypatch.setattr(e2e, "DIST", tmp_path / "dist")
    with pytest.raises(SystemExit, match="make app-web"):
        e2e.main(["--port", "1"])


@pytest.mark.skipif(not (e2e.JOB0001 / "render_report.json").is_file(), reason="needs tests/golden/0001")
def test_the_sample_job_is_copied_without_its_build_folder(tmp_path):
    e2e.seed(tmp_path / "projects")
    job = tmp_path / "projects" / "0001"
    assert (job / "render_report.json").is_file() and not (job / "build").exists() and not (job / "history").exists()
