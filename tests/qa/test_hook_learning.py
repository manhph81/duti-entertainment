import json
from pathlib import Path

import pytest

from services.catalog import learnings
from services.qa import hookscore
from services.catalog import retention


def test_hookscore_ranks_concrete_hooks_over_intros():
    ranked = hookscore.rank([
        "Xin chào các bạn, hôm nay mình sẽ nói về giấc ngủ.",
        "Giấc ngủ cực kỳ quan trọng và có nhiều bí mật thần kỳ.",
        "Thức 24 tiếng, não bạn mất 10% khả năng ghi nhớ.",
        "Bạn nghĩ ngủ bù cuối tuần là đủ? Nhưng nghiên cứu nói khác.",
    ])
    assert ranked[0]["score"] >= hookscore.WARN_BELOW
    assert ranked[-1]["text"].startswith("Xin chào") and ranked[-1]["properties"]["gọn"] == 0   # greeting = 0
    assert ranked[-2]["properties"]["cụ thể"] < 20                                             # vague words
    assert hookscore.formula("Thức 24 tiếng, não bạn mất 10%.")[0] == "so-lieu"
    assert hookscore.formula("Bạn nghĩ ngủ bù là đủ? Nhưng không.")[0] == "dao-chieu"
    s = hookscore.score("Bạn nghĩ ngủ bù là đủ?")
    assert s["score"] == round(0.6 * sum(s["properties"].values()) / 5 + 0.4 * min(s["properties"].values()))


def test_learnings_newest_first_and_prompt_block(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_LEARNINGS", str(tmp_path / "learnings.md"))
    assert learnings.prompt_block("script") == ""
    learnings.add("0001", "Video A", ["Hook kiểu câu hỏi: rời sau 3 giây 50%"])
    learnings.add("0002", "Video B", ["Hook con số: rời sau 3 giây 20%"])
    es = learnings.entries()
    assert [e.split(" · ")[1] for e in es] == ["#0002", "#0001"]
    block = learnings.prompt_block("script")
    assert block.startswith("# BÀI HỌC") and block.index("#0002") < block.index("#0001")
    assert learnings.prompt_block("scene_plan") == ""                   # only proposal / script / package


def test_learnings_keep_hand_written_text(tmp_path: Path, monkeypatch):
    f = tmp_path / "learnings.md"
    monkeypatch.setenv("STUDIO_LEARNINGS", str(f))
    f.write_text("# Bài học kênh tôi\n\nGhi chú tay: kênh nói chậm, không dùng meme.\n\n"
                 "## 2026-11-01 · #0001 · Cũ\n- Hook câu hỏi rời 50%\n- (sửa tay) thêm ý của tôi\n\nCuối file: link bảng số liệu\n",
                 encoding="utf-8")
    learnings.add("0002", "Mới", ["Hook con số rời 20%"])
    text = f.read_text(encoding="utf-8")
    assert "Ghi chú tay: kênh nói chậm" in text and "(sửa tay) thêm ý của tôi" in text and "Cuối file: link bảng số liệu" in text
    assert text.index("#0002") < text.index("#0001") and text.startswith("# Bài học kênh tôi")
    assert [e.split(" · ")[1] for e in learnings.entries()] == ["#0002", "#0001"]


def _job(tmp_path: Path) -> Path:
    job = tmp_path / "0005"
    (job / "assets" / "voice").mkdir(parents=True)
    secs = [("hook", "hook", "Thức 24 tiếng, não bạn mất 10% ghi nhớ.", 4.0),
            ("v1", "value", "Sự thật thứ nhất là giấc ngủ chia thành chu kỳ.", 10.0),
            ("v2", "value", "Đoạn này dài và chuyển ý mà không báo trước gì cả.", 20.0),
            ("cta", "cta", "Comment giờ bạn đi ngủ nhé!", 5.0)]
    (job / "script.json").write_text(json.dumps({"title": "Thử", "duration_s": 40, "sections": [
        {"id": i, "kind": k, "start_s": 0, "end_s": 1, "narration": n} for i, k, n, _ in secs]}, ensure_ascii=False))
    (job / "assets" / "voice" / "timings.json").write_text(json.dumps({"sections": [
        {"section_id": i, "duration_s": d} for i, _, _, d in secs]}))
    return job


def test_retention_finds_hook_swipe_and_cliff_section(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_LEARNINGS", str(tmp_path / "learnings.md"))
    _job(tmp_path)
    # v2 runs 14.5–34.5 s: a 15-point drop at 20–22 s
    pts = retention.parse_points("0:100,3:80,10:72,20:65,22:50,40:44")
    r = retention.analyse("0005", pts, 40.0)
    assert r["lost_3s"] == 20.0 and r["hook_end_s"] == 4.0
    assert r["cliffs"][0]["section"] == "v2" and r["cliffs"][0]["drop"] >= 6
    assert "Đoạn v2" in r["verdict"]
    lines = retention.lesson_lines(r, "thử ghi chú")
    assert any("Vực giây 20 (v2)" in x for x in lines) and lines[-1] == "Ghi chú: thử ghi chú"

    bad = retention.analyse("0005", retention.parse_points("0:100,3:50,40:20"), 40.0)
    assert bad["verdict"].startswith("Hook là chỗ cần sửa")


@pytest.mark.parametrize("csv_text,first", [
    ("Video position (%),Audience retention (%)\n0,100\n50,60\n100,30\n", (0.0, 100.0)),   # % of the video
    ("Thời gian (giây),Giữ chân\n0,1.0\n20,0.6\n40,0.3\n", (0.0, 100.0)),                  # seconds + 0–1 ratios
])
def test_retention_csv_formats(tmp_path: Path, csv_text, first):
    f = tmp_path / "r.csv"
    f.write_text(csv_text, encoding="utf-8")
    pts = retention.parse_csv(f, 40.0)
    assert pts[0] == first and pts[-1][0] == pytest.approx(40.0) and pts[-1][1] == pytest.approx(30.0)


def test_retention_csv_uses_audience_retention_not_the_relative_column(tmp_path: Path):
    f = tmp_path / "r.csv"
    f.write_text("Video position (%),Relative audience retention (%),Audience retention (%)\n"
                 "0,0.9,100\n50,0.4,60\n100,0.2,30\n", encoding="utf-8")
    pts, cols = retention.read_csv(f, 40.0)
    assert cols == {"position": "Video position (%)", "retention": "Audience retention (%)"}
    assert [v for _, v in pts] == [100.0, 60.0, 30.0]


def test_retention_csv_with_only_the_relative_column_is_refused(tmp_path: Path):
    f = tmp_path / "r.csv"
    f.write_text("Video position (%),Relative audience retention (%)\n0,0.9\n100,0.2\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="TƯƠNG ĐỐI"):
        retention.read_csv(f, 40.0)


def test_script_qa_warns_on_weak_or_single_hook():
    from services.qa.qa_script import review
    secs = [{"id": "hook", "kind": "hook", "start_s": 0, "end_s": 4, "narration": "Giấc ngủ cực kỳ quan trọng.",
             "subtitle_text": "x"},
            {"id": "v", "kind": "value", "start_s": 4, "end_s": 40, "narration": "Nội dung.", "subtitle_text": "x",
             "curiosity_beat": True},
            {"id": "cta", "kind": "cta", "start_s": 40, "end_s": 44, "narration": "Follow nhé.", "subtitle_text": "x"}]
    r = review({"title": "t", "duration_s": 44, "sections": secs}, {"duration_s": 44}, {"facts": [], "avoid": []})
    rules = {i["rule"] for i in r["issues"]}
    assert {"hook_score", "hook_options"} <= rules and r["metrics"]["hook_score"] < hookscore.WARN_BELOW
    assert all(i["level"] == "WARN" for i in r["issues"] if i["rule"].startswith("hook_"))    # never blocks


def test_prompts_carry_learnings(tmp_path: Path, monkeypatch):
    from services.orchestrator.runner import stage_prompt
    monkeypatch.setenv("STUDIO_LEARNINGS", str(tmp_path / "learnings.md"))
    learnings.add("0001", "A", ["Hook câu hỏi làm rời 50% sau 3 giây"])
    p = stage_prompt("0009", {"name": "script", "skill": "skills/directors/script.md", "outputs": ["script"]}, None, None)
    assert "BÀI HỌC TỪ SỐ LIỆU THẬT" in p and "rời 50%" in p


def test_a_hook_with_a_number_is_scored_on_its_shown_words_and_spoken_length():
    """narration writes numbers as words ("hai mươi bốn tiếng"): scored on that, "bạn" falls out of the first 6 words.
    The QA scores the shown text (subtitle_text, digits) for the words and the narration for the length."""
    sec = {"kind": "hook", "narration": "Thức hai mươi bốn tiếng, não bạn mất mười phần trăm khả năng ghi nhớ.",
           "subtitle_text": "Thức 24 tiếng, não bạn mất 10% khả năng ghi nhớ."}
    shown = hookscore.section_score(sec)
    assert shown["properties"]["nói với bạn"] > hookscore.score(sec["narration"])["properties"]["nói với bạn"]
    assert shown["syllables"] == hookscore.count_syllables(sec["narration"])         # length = what the voice says
    long = {"narration": " ".join(["một"] * 30), "subtitle_text": "1 câu ngắn"}
    assert hookscore.section_score(long)["properties"]["gọn"] < 100                   # long when spoken, short on screen


def test_studio_scores_hook_options_itself(tmp_path: Path):
    """Local-AI cannot run the tool: it writes the 5 hooks, the studio fills score / formula before the script QA."""
    f = tmp_path / "script.json"
    f.write_text(json.dumps({"hook_options": [{"text": "Bạn ngủ 5 tiếng mỗi đêm? Não bạn đang mất 10% trí nhớ."},
                                              {"text": "Xin chào các bạn, hôm nay mình nói về giấc ngủ.", "score": 99},
                                              {"text": ""}]}), encoding="utf-8")
    assert hookscore.annotate_file(f)
    opts = json.loads(f.read_text(encoding="utf-8"))["hook_options"]
    assert opts[0]["score"] > opts[1]["score"] and opts[1]["score"] < 50 and opts[0]["formula"] and "score" not in opts[2]
    assert not hookscore.annotate_file(f)                                            # nothing to change the second time


def test_lessons_are_kept_per_channel(tmp_path: Path, monkeypatch):
    """docs/CHANNEL-PLAN.md P2: a job made for a channel learns into that channel's file; its prompts read the channel's
    lessons first, then the shared ones — another channel never reads them."""
    import json as _json
    from services.catalog import channel
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    for cid in ("tre-em", "tech"):
        f = channel.path(cid)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(_json.dumps({k: v for k, v in channel.TEMPLATE.items() if k != "draft"}, ensure_ascii=False), encoding="utf-8")
    for jid, cid in (("0001", "tre-em"), ("0002", "tech"), ("0003", None)):
        (tmp_path / jid).mkdir()
        (tmp_path / jid / "brief.json").write_text(_json.dumps({"topic": "t", **({"channel": cid} if cid else {})}), encoding="utf-8")
    f1 = learnings.add("0001", "Bé ngủ trưa", ["Hook kể chuyện giữ 80% sau 3 giây"])
    assert f1 == channel.path("tre-em").parent / "learnings.md"
    learnings.add("0003", "Chung", ["Tiêu đề có số kéo nhiều lượt xem"])                    # no channel → shared
    assert learnings.entries(cid="tre-em")[0].startswith("## ") and len(learnings.entries()) == 1
    kid = learnings.prompt_block("script", "0001")
    assert kid.index("[kênh tre-em]") < kid.index("[chung]") and "Hook kể chuyện" in kid and "library/channels/tre-em" in kid
    tech = learnings.prompt_block("script", "0002")
    assert "Hook kể chuyện" not in tech and "Tiêu đề có số" in tech                         # another channel's lesson: never
    assert "Hook kể chuyện" not in learnings.prompt_block("script")                          # no job: shared only
