"""Job 0063 (2026-12-10): a facts video written by qwen3:8b came back with a `cast` of puppets that do not exist
('mama', 'con'). is_dialogue() took the script for a cartoon and QA blocked it 4 times over (no such puppet,
characters talking to the viewer); 3 rewrites kept the cast. A cartoon is what the brief says, not what the model writes."""
import json
from pathlib import Path

import pytest
import yaml

from libs.common.script_timing import is_dialogue

ROOT = Path(__file__).resolve().parents[2]


def _stage(name: str, pipeline: str = "shorts-viral") -> dict:
    stages = yaml.safe_load((ROOT / "pipelines" / f"{pipeline}.yaml").read_text(encoding="utf-8"))["stages"]
    return next(s for s in stages if s["name"] == name)


def _answer(cast: list | None, who: bool = True) -> str:
    secs = [{"id": i, "kind": k, "narration": t, "subtitle_text": t, "start_s": 0, "end_s": 0,
             **({"who": "mama"} if who else {})}
            for i, k, t in (("hook", "hook", "Con ăn vạ không phải hư."), ("cta", "cta", "Follow để xem phần sau nhé."))]
    script = {"title": "t", "duration_s": 60, "sections": secs, **({"cast": cast} if cast is not None else {})}
    return f"<<<FILE script.json>>>\n{json.dumps(script, ensure_ascii=False)}\n<<<END>>>"


@pytest.fixture()
def job(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    for j, brief in (("0063", {"topic": "Con ăn vạ", "duration_s": 60, "channel": "tre-em"}),
                     ("0060", {"topic": "Hai cái túi", "duration_s": 60, "pipeline": "animation"})):
        (tmp_path / j).mkdir()
        (tmp_path / j / "brief.json").write_text(json.dumps(brief, ensure_ascii=False), encoding="utf-8")
    return tmp_path


def test_a_cast_the_model_invents_for_a_facts_video_is_dropped(job):
    from services.creative import local_agent as la
    assert la.write_outputs("0063", _stage("script"), _answer([{"puppet": "mama"}, {"puppet": "con"}])) == []
    s = json.loads((job / "0063" / "script.json").read_text(encoding="utf-8"))
    assert "cast" not in s and all("who" not in x for x in s["sections"])
    assert not is_dialogue(s, {"topic": "Con ăn vạ"})                  # QA judges it as the facts video it is
    assert [x["narration"] for x in s["sections"]] == ["Con ăn vạ không phải hư.", "Follow để xem phần sau nhé."]
    parsed, _ = la.extract_outputs("0063", _stage("script"), _answer([{"puppet": "mama"}]))   # the model lab too
    assert "cast" not in parsed["script.json"]
    la.write_outputs("0063", _stage("script"), _answer(None, who=True))   # a stray speaker without a cast: dropped too
    assert all("who" not in x for x in json.loads((job / "0063" / "script.json").read_text(encoding="utf-8"))["sections"])


def test_a_cartoon_keeps_its_cast_and_speakers(job):
    """Hoạt hình 2D (brief pipeline: animation, every real cartoon job 0008–0060): the script is left as written."""
    from services.creative import local_agent as la
    cast = [{"puppet": "frost"}, {"puppet": "niblet"}]
    assert la.write_outputs("0060", _stage("script", "animation"), _answer(cast)) == []
    s = json.loads((job / "0060" / "script.json").read_text(encoding="utf-8"))
    assert s["cast"] == cast and all(x["who"] == "mama" for x in s["sections"])


def test_a_script_without_a_cast_is_untouched(job):
    """Kiến thức có nguồn / truyện dài: no cast, nothing to drop — the answer is written byte for byte as before."""
    from services.creative import local_agent as la
    answer = _answer(None, who=False)
    la.write_outputs("0063", _stage("script"), answer)
    body = answer.split("\n", 1)[1].rsplit("\n", 1)[0]
    assert json.loads((job / "0063" / "script.json").read_text(encoding="utf-8")) == json.loads(body)
