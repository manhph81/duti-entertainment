"""Sườn kịch bản & nhân vật of a single video (ADR-0048): projects/<job>/outline.md, typed on Tạo video. The creative
prompts (local / Claude API via local_agent.build_prompt, Claude CLI / chat via runner) carry it through series.prompt_block;
a story keeps the characters the person named (checked after research)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from libs.contracts import series as contract
from services.creative import series

SKETCH = "Nhân vật:\n- Tùng (24 tuổi): shipper, thật thà.\n- Vy (22 tuổi): tiểu thư, lanh lợi.\nKết: Vy huỷ cưới."


@pytest.fixture
def jobs(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    for jid, extra in (("0001", {"mode": "story"}), ("0002", {}), ("0003", {"mode": "story"}), ("0004", {})):
        (tmp_path / jid).mkdir()
        (tmp_path / jid / "brief.json").write_text(json.dumps({"topic": "Chủ đề", **extra}), encoding="utf-8")
    for jid in ("0001", "0002", "0003"):
        (tmp_path / jid / contract.JOB_OUTLINE).write_text(SKETCH + "\n", encoding="utf-8")
    # 0003: an episode of a story series — the series has its own outline, the file is not read
    (tmp_path / "0003" / "series_episode.json").write_text(json.dumps({"mode": "story", "n": 1, "total": 3}), encoding="utf-8")
    return tmp_path


def test_clean_outline_is_shared_with_series():
    assert series.clean_outline is contract.clean_outline
    assert contract.clean_outline("  a  \r\n\n\n\nb ") == "a\n\nb"
    assert contract.clean_outline("   ") is None
    with pytest.raises(ValueError, match="12000"):
        contract.clean_outline("x" * 12001)


def test_job_outline_reads_only_a_single_video(jobs):
    assert contract.job_outline("0001") == SKETCH
    assert contract.job_outline("0003") is None            # series episode
    assert contract.job_outline("0004") is None            # none typed


def test_the_creative_prompts_carry_the_outline(jobs):
    for stage in series.OUTLINE_STAGES:
        block = series.prompt_block("0002", stage)
        assert "# SƯỜN KỊCH BẢN & NHÂN VẬT CỦA TÁC GIẢ — BÁM SÁT" in block and SKETCH in block, stage
    facts = series.prompt_block("0002", "research")
    assert "Sườn KHÔNG thay nguồn" in facts and "mỗi ý chính có fact + nguồn" in facts
    tale = series.prompt_block("0001", "script")
    assert tale.startswith("# TRUYỆN NGẮN") and "Giữ ĐÚNG tên, vai" in tale and SKETCH in tale
    assert "SƯỜN" not in series.prompt_block("0002", "package") and series.prompt_block("0002", "assets") == ""
    assert series.prompt_block("0004", "script") == ""     # no outline: as before
    assert series.job_outline_lines("0003", "script") == []   # series episode: the series outline rules


def test_a_library_character_keeps_its_look(jobs):
    (jobs / "0002" / "character.json").write_text("{}", encoding="utf-8")
    assert "ngoại hình trong ảnh theo nhân vật đó" in series.prompt_block("0002", "scene_plan")


def test_local_prompt_has_the_outline(jobs, monkeypatch):
    from services.creative import local_agent
    import yaml
    root = Path(__file__).resolve().parents[2]
    stages = yaml.safe_load((root / "pipelines" / "shorts-viral.yaml").read_text(encoding="utf-8"))["stages"]
    prompt = local_agent.build_prompt("0002", next(s for s in stages if s["name"] == "proposal"))
    assert "<<<SƯỜN>>>" in prompt and "Cả 3 góc video đều đi theo sườn" in prompt


def test_the_app_placeholders_list_their_characters_the_way_the_studio_reads_them():
    """The story placeholders of the outline box (apps/app/src/lib/series.ts, modelled on docs/prompts/story_en.md): the
    labels (Truyện gốc, Mở đầu, Manh mối cài sẵn, Cú twist, Kết…) are not taken for characters."""
    import re
    from services.creative import story
    src = (Path(__file__).resolve().parents[2] / "apps/app/src/lib/series.ts").read_text(encoding="utf-8")
    ex = dict(re.findall(r"export const (OUTLINE_EXAMPLE\w*) = `(.*?)`;", src, re.S))
    assert story.outline_names(ex["OUTLINE_EXAMPLE"]) == ["Tùng", "Vy", "Bà Phạm", "Khôi"]
    assert story.outline_names(ex["OUTLINE_EXAMPLE_STORY"]) == ["Tùng", "Vy", "Bà Phạm"]
    for k, text in ex.items():
        assert len(text) <= contract.OUTLINE_MAX, k


def test_story_research_must_keep_the_named_characters(jobs):
    rb = {"story": {"characters": [{"name": "Tùng"}, {"name": "Lan"}]}}
    (jobs / "0001" / "research_brief.json").write_text(json.dumps(rb), encoding="utf-8")
    out = series.outline_issues("0001")
    assert len(out) == 1 and "“Vy”" in out[0]
    rb["story"]["characters"][1]["name"] = "Vy"
    (jobs / "0001" / "research_brief.json").write_text(json.dumps(rb), encoding="utf-8")
    assert series.outline_issues("0001") == []
    assert series.outline_issues("0002") == []             # a knowledge video: no character check
    assert series.outline_issues("0004") == []
