"""PLAN G3.5 acceptance (P-3, ADR-0005 / ADR-0021): job 0001 made by AI-film-studio opens here unchanged — through
the ArtifactStore, every artifact valid against its schema (also in its releases), read by the read models.
tests/golden/0001 is the job folder copied from the baseline (make port-fixtures); read in place, never written."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "tests/golden"
pytestmark = pytest.mark.skipif(not (GOLDEN / "0001" / "brief.json").is_file(),
                                reason="tests/golden/0001 missing — run make port-fixtures")

SCHEMA_OF = {"brief.json": "brief", "research_brief.json": "research_brief", "proposal.json": "proposal",
             "script.json": "script", "scene_plan.json": "scene_plan", "asset_manifest.json": "asset_manifest",
             "edit_decisions.json": "edit_decisions", "render_report.json": "render_report"}


@pytest.fixture
def st(monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(GOLDEN))
    from libs.platform import artifacts
    return artifacts.store()


def _with_schema(st):
    for rel in st.list("0001"):
        name = rel.rsplit("/", 1)[-1]
        if rel.startswith("versions/"):              # an older version of a stage's output, not the job's artifacts
            continue
        if name in SCHEMA_OF:
            yield rel, SCHEMA_OF[name]
        elif re.fullmatch(r"checkpoint_[a-z_]+\.json", name):
            yield rel, "checkpoint"


def test_every_artifact_of_0001_is_valid(st):
    seen = {}
    for rel, schema in _with_schema(st):
        st.read_json("0001", rel, schema=schema)    # raises ArtifactInvalid
        seen.setdefault(schema, []).append(rel)
    assert set(SCHEMA_OF.values()) | {"checkpoint"} <= set(seen)
    assert len(seen["checkpoint"]) >= 9 and any(r.startswith("releases/v3/") for rs in seen.values() for r in rs)


def test_the_read_models_read_0001(st):
    from libs.contracts import checkpoints, pipeline, releases, versions
    s = pipeline.summary("0001")
    assert (s["done"], s["total"], s["final"], s["topic"]) == (9, 9, True, "Thức trắng 1 đêm, não mất gì?")
    assert checkpoints.resume_point("0001", checkpoints.ORDER) is None
    assert all(checkpoints.read("0001", stage)["status"] == "completed" for stage in checkpoints.ORDER)
    r = releases.info("0001")
    assert (r["current"], [x["v"] for x in r["releases"]], r["draft"], r["corrupt"]) == (3, [1, 2, 3], None, False)
    assert [len(versions.list_versions("0001", x)) for x in ("script", "scene_plan", "package")] == [1, 1, 2]
    assert pipeline.stage_artifact("0001", "script")["duration_s"] > 0
