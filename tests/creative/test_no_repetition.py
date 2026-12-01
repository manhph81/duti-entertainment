"""Job 0007 (owner 2026-12-06): the length fit rewrote every section alone — each one said the topic again and ended on
"…khiến bạn bất ngờ". Now each rewrite sees the section before / after and the phrases said too often; QA warns."""

import json
import re
from pathlib import Path

from tests.libs.test_repetition import JOB_0007


def _job(tmp_path: Path, monkeypatch, narrations: list[str]) -> Path:
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    j = tmp_path / "0007"
    j.mkdir()
    (j / "brief.json").write_text(json.dumps({"topic": "Bé 3 tuổi dậm chân", "audience": "bố mẹ", "duration_s": 60},
                                             ensure_ascii=False), encoding="utf-8")
    kinds = ["hook", "curiosity"] + ["value"] * (len(narrations) - 4) + ["open_loop", "cta"]
    secs = [{"id": f"sec_{i + 1:02d}", "kind": k, "narration": t} for i, (k, t) in enumerate(zip(kinds, narrations))]
    (j / "script.json").write_text(json.dumps({"title": "t", "duration_s": 60, "sections": secs}, ensure_ascii=False), encoding="utf-8")
    return j


def test_each_rewrite_sees_its_neighbours_and_the_repeats(tmp_path: Path, monkeypatch):
    from services.creative import local_agent as la
    long = [t + " Thêm vài chữ cho dài hơn một chút nữa để quá ngân sách của đoạn này nhé bạn ơi." for t in JOB_0007]
    j = _job(tmp_path, monkeypatch, long)
    prompts = []

    def model(prompt, _t):
        prompts.append(prompt)
        a, b = map(int, re.search(r"TỔNG (\d+)–(\d+) từ", prompt).groups())
        k = (a + b) // 2
        return True, "NARRATION: " + " ".join(["ý"] * k) + "\nSUBTITLE: " + " ".join(["ý"] * k)
    la.fit_script("0007", model, 60, rounds=1)
    assert len(prompts) == 9
    hook, third, last = prompts[0], prompts[2], prompts[-1]
    assert "Đây là đoạn 1/9" in hook and "Đoạn trước:" not in hook and "giữ ý gây sốc/tò mò" in hook
    second = json.loads((j / "script.json").read_text(encoding="utf-8"))["sections"][1]["narration"]
    assert "Đây là đoạn 3/9" in third and "Đoạn trước: " + second in third      # section 2 as it was just rewritten
    assert "Đoạn sau: " + long[3] in third
    assert "KHÔNG nhắc lại chủ đề" in third and "giữ ý chính của đoạn" in third
    said = next(ln for ln in hook.splitlines() if "KHÔNG dùng lại" in ln).split(": ", 1)[1].split(" | ")
    filler = "thêm vài chữ cho dài hơn một chút nữa để quá ngân sách của đoạn này nhé bạn ơi"
    assert said and all(p in filler for p in said)                         # the sentence every section ends on
    assert "KHÔNG dùng câu dẫn sáo" in third and "Câu cuối phải gây tò mò hoặc bất ngờ" not in third
    assert "Câu cuối" not in last                                             # the CTA: no beat asked
    assert json.loads((j / "script.json").read_text(encoding="utf-8"))["sections"][2]["curiosity_beat"] is True


def test_qa_warns_on_job_0007():
    from services.qa.qa_script import review
    secs = [{"id": f"sec_{i + 1:02d}", "kind": k, "narration": t, "subtitle_text": t, "curiosity_beat": True,
             "start_s": i * 6.6, "end_s": i * 6.6 + 6.4}
            for i, (k, t) in enumerate(zip(["hook", "curiosity"] + ["value"] * 5 + ["open_loop", "cta"], JOB_0007))]
    r = review({"title": "t", "duration_s": 59.8, "sections": secs}, {"duration_s": 60, "topic": "x"}, None, min_score=0)
    rep = [i["message"] for i in r["issues"] if i["rule"] == "repetition"]
    assert any("“con ba tuổi” lặp ở 3/9 section" in m for m in rep)
    assert any(m.startswith("5 section dùng câu dẫn sáo") for m in rep)
    assert all(i["level"] == "WARN" for i in r["issues"] if i["rule"] == "repetition")
