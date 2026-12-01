"""Job 0064 (2026-12-10, qwen3:8b): the script came out 50 s for 60 s and every "rewrite this section to 30–36" came back
10–22 syllables (all skipped); and a true line ("Rút tiền mặt từ thẻ tín dụng … phí 3–4%") shared 5 words with the
avoid myth → 8 whole scripts rewritten. The prompts now say how to reach the length and how the avoid check works."""
import json
from pathlib import Path

import pytest

from services.creative import local_agent

W = lambda n: " ".join(["từ"] * n)      # noqa: E731


def test_the_script_budget_gives_a_recipe_a_self_check_and_the_avoid_rule():
    facts = local_agent.script_budget({"duration_s": 60})
    assert "ĐÚNG 3 câu" in facts and "câu 2 giải thích bằng ví dụ đời thường" in facts
    assert "TỰ KIỂM trước khi trả lời" in facts and "dưới 247" in facts
    assert "KHÔNG chép 5 từ liên tiếp nào của một câu avoid" in facts
    story = local_agent.script_budget({"duration_s": 60}, story=True)
    assert "TỰ KIỂM" not in story and "câu avoid" not in story                       # fiction: no facts, no avoid list
    en = local_agent.script_budget({"duration_s": 60, "language": "en"})
    assert "ĐÚNG 2 câu" in en and "TỰ KIỂM" in en
    cartoon = local_agent.dialogue_budget({"duration_s": 60, "pipeline": "animation"})
    assert "KHÔNG chép 5 từ liên tiếp nào của một câu avoid" in cartoon


def test_a_short_section_is_grown_not_rewritten():
    research = {"facts": [{"id": "f01", "claim_vi": "phí 3–4%", "caveats": ""}], "avoid": [{"claim": "rút tiền miễn phí", "reason": "sai"}]}
    sec = {"id": "v1", "kind": "value", "narration": W(18), "sources": ["f01"]}
    p = local_agent._rewrite_prompt({"topic": "t"}, research, sec, 28, 36, True)
    assert "mới có 18 từ" in p and "GIỮ NGUYÊN các câu đang có" in p and "TỔNG 28–36 từ" in p
    assert "KHÔNG dùng các ý sau: rút tiền miễn phí — đây là các câu SAI" in p
    long = local_agent._rewrite_prompt({"topic": "t"}, research, {**sec, "narration": W(50)}, 28, 36, True)
    assert "RÚT GỌN" in long and "GIỮ NGUYÊN" not in long


@pytest.fixture
def job(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    j = tmp_path / "0002"
    j.mkdir()
    (j / "brief.json").write_text(json.dumps({"topic": "Thẻ", "audience": "Gen Z", "duration_s": 60}), encoding="utf-8")
    (j / "research_brief.json").write_text(json.dumps({"facts": [{"id": "f01", "claim_vi": "c", "caveats": ""}]}), encoding="utf-8")
    secs = [{"id": "hook", "kind": "hook", "narration": W(16)}] + \
           [{"id": f"v{i}", "kind": "value", "narration": W(14), "sources": ["f01"]} for i in range(1, 7)] + \
           [{"id": "ol", "kind": "open_loop", "narration": W(14)}, {"id": "cta", "kind": "cta", "narration": W(10)}]
    (j / "script.json").write_text(json.dumps({"title": "t", "duration_s": 1, "sections": secs}), encoding="utf-8")
    return j


def test_still_too_short_gets_one_more_try_then_is_skipped(job):
    st = local_agent.fit_next("0002", local_agent.fit_start("0002"))
    first = st["prompt"]
    assert "GIỮ NGUYÊN" in first
    st = local_agent.fit_take("0002", st, True, f"NARRATION: {W(12)}\nSUBTITLE: {W(12)}")      # shorter: one more try
    assert st["attempt"] == 1 and "VẪN QUÁ NGẮN" in st["note"]
    st = local_agent.fit_next("0002", st)
    assert "Bản bạn vừa viết chỉ có 12 từ" in st["prompt"]
    st = local_agent.fit_take("0002", st, True, f"NARRATION: {W(12)}\nSUBTITLE: {W(12)}")      # again: skipped, next section
    assert st["attempt"] == 0 and st["item"] == 1 and any("bỏ qua bản viết lại" in m for m in st["say"])


def test_a_retry_after_an_avoid_hit_says_keep_the_idea_change_the_words(job):
    spec = {"name": "script", "skill": "skills/directors/script.md", "inputs": ["brief", "research_brief"], "outputs": ["script"]}
    hit = "Giống câu cần tránh: “Rút tiền mặt thẻ tín dụng tại ATM miễn phí” (…) — kịch bản có cụm “rút tiền mặt thẻ tín”: bỏ / đổi ý đó"
    assert "GIỮ ý đúng (theo fact) nhưng đổi cách nói" in local_agent.build_prompt("0002", spec, qa_issues=[hit])
    assert "GIỮ ý đúng (theo fact)" not in local_agent.build_prompt("0002", spec, qa_issues=["Thời lượng ước tính 50.0s"])
