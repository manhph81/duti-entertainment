"""services/qa/captions.py — bước Caption: model viết phần sáng tạo, studio điền dữ kiện (C1) và chấm QA (C3); prompt (C2)."""

import json
import re

from services.creative import local_agent
from services.qa import captions

GOOD = """## Tiêu đề
Thức trắng 1 đêm: não bạn mất gì?

## TikTok
1. 24h không ngủ → não mất 10% ghi nhớ 🧠
2. Tập trung giảm xuống còn 30% sau 24h 😵
3. Quên luôn chìa khoá để đâu? 🔑
4. 1 đêm thức tăng 20% nguy cơ mắc lỗi 📉
5. WHO khuyến nghị ngủ 7-9 tiếng 🌙
Hashtags: #thuctrang #giacngu #thieungu #trinho #taptrung #suckhoe #naobo #lamviec #genz #kienthuc

## Facebook Reels
1. Thức trắng 24 giờ, não mất 10% khả năng ghi nhớ. Tag đứa bạn hay cày đêm nhé!
2. Sau 24 giờ thức, tập trung chỉ còn 30%. Tag người cần đọc cái này!
3. Một đêm thức tăng 20% nguy cơ mắc lỗi công việc. Tag đồng nghiệp đi!
4. Sáng tạo giảm 50% sau 24 giờ thiếu ngủ. Tag bạn làm content!
5. WHO khuyến nghị ngủ 7-9 tiếng. Tag người hay thức khuya!
Hashtags: #thucdem #giacngu #ngudu #trinho #sangtao #congviec #suckhoe #meo #genz #kienthuc

## YouTube Shorts
1. Thức trắng 24h: não mất 10% ghi nhớ #Shorts
2. Tập trung chỉ còn 30% sau 1 đêm #Shorts
3. 1 đêm thức: tăng 20% nguy cơ lỗi #Shorts
4. Sáng tạo giảm 50% khi thiếu ngủ #Shorts
5. Ngủ 7-9 tiếng để não khoẻ #Shorts

## Mô tả YouTube
Một đêm thức trắng làm não mất gì? Video tóm tắt 5 số liệu từ WHO (2023) và Sleep Journal (2019). Video có dùng giọng đọc / hình ảnh do AI tạo.
Hashtags: #shorts #giacngu #thieungu #trinho #taptrung #sangtao #suckhoe #naobo #genz #kienthuc

## 5 CTA kéo comment
1. Comment “cứu” để xem phần tiếp!
2. Bạn từng thức trắng mấy đêm? Kể nghe!
3. Tag người hay cày đêm nhất!
4. Follow để không lỡ phần sau!
5. Ngủ bù có cứu được não không? Comment “cứu” để xem phần 2!
"""


def _w(f, data):
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _job(tmp_path, monkeypatch, music="ai"):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    j = tmp_path / "0042"
    _w(j / "brief.json", {"topic": "Thức trắng 1 đêm, não mất gì?", "audience": "Gen Z", "duration_s": 60})
    who = {"citation": "WHO (2023)", "url": "https://www.who.int/sleep"}
    _w(j / "research_brief.json", {"facts": [
        {"id": "f01", "claim_vi": "Theo WHO, người lớn cần 7-9 giờ ngủ", "source": who},
        {"id": "f02", "claim_vi": "Thức trắng 24 giờ làm giảm khả năng tập trung xuống 30%", "source": {"citation": "Sleep Journal (2019)", "url": "https://x.org/a"}},
        {"id": "f03", "claim_vi": "Thiếu ngủ 24 giờ khiến não mất 10% khả năng ghi nhớ", "source": {"citation": "Nature (2020)", "url": "https://x.org/b"}},
        {"id": "f04", "claim_vi": "Thức trắng 1 đêm làm tăng 20% nguy cơ mắc lỗi công việc", "source": who},
        {"id": "f05", "claim_vi": "Sáng tạo giảm 50% sau 24 giờ thiếu ngủ", "source": {"citation": "NIH (2022)", "url": "https://x.org/c"}},
        {"id": "f09", "claim_vi": "Không dùng trong video", "source": {"citation": "X", "url": "https://x.org/z"}}]})
    _w(j / "script.json", {"sections": [
        {"id": "hook", "kind": "hook", "narration": "Chỉ 24 giờ thức, não mất 10% ghi nhớ.", "sources": ["f03"]},
        {"id": "v1", "kind": "value", "narration": "Tập trung giảm xuống 30%. Quên luôn chìa khoá.", "sources": ["f02"]},
        {"id": "v2", "kind": "value", "narration": "Tăng 20% nguy cơ mắc lỗi.", "sources": ["f04"]},
        {"id": "v3", "kind": "value", "narration": "Sáng tạo giảm 50%.", "sources": ["f05", "f03"]},
        {"id": "v4", "kind": "value", "narration": "WHO khuyên ngủ 7 đến 9 tiếng.", "sources": ["f01"]},
        {"id": "open_loop", "kind": "open_loop", "narration": "Liệu ngủ bù có cứu được não không? Phần hai sẽ trả lời.", "sources": []},
        {"id": "cta", "kind": "cta", "narration": "Comment cứu để xem phần tiếp.", "sources": []}]})
    _w(j / "scene_plan.json", {"scenes": [{"id": "s01", "visual_type": "ai_image"}, {"id": "s02", "visual_type": "text_card"}]})
    _w(j / "assets" / "voice" / "timings.json", {"provider": "vieneu", "voice": "Trúc Ly", "sections": []})
    _w(j / "character.json", {"name": "An", "description": "An, a woman"})
    if music == "ai":
        _w(j / "assets" / "music" / "music.json", {"tool": "ACE-Step 1.5 turbo", "duration_s": 58})
    elif music == "file":
        _w(j / "assets" / "music" / "music.json", {"tool": "file", "duration_s": 58})
        _w(j / "assets" / "music" / "choice.json", {"source": "file", "name": "Chill Night.mp3"})
    _w(j / "render_report.json", {"duration_s": 61.2, "width": 1080, "height": 1920, "integrated_lufs": -14.2, "passed": True})
    return j


def test_parse_both_heading_styles():
    p = captions.parse("**Tiêu đề và thông số**\n- Độ dài: 1s\n\n**TikTok**\n1. a\n### 5 CTA kéo comment\n1. b\n**Mô tả**\nx")
    assert p == {"stats": "- Độ dài: 1s", "tiktok": "1. a", "cta": "1. b", "description": "x"}
    assert captions.parse(GOOD)["title"] == "Thức trắng 1 đêm: não bạn mất gì?"


def test_finalize_writes_the_facts_itself(tmp_path, monkeypatch):
    j = _job(tmp_path, monkeypatch)
    _w(j / "captions.md", "## Thông số\n- Độ dài: 99s (bịa)\n## Checklist trước khi đăng\n- lấy từ assets/music/music.json\n" + GOOD
       + "\n## Nguồn nghiên cứu\n- nguồn bịa: https://fake.example\n")
    md = captions.finalize("0042")
    assert md == (j / "captions.md").read_text(encoding="utf-8")
    assert "99s" not in md and "61.2s · 1080×1920 · -14.2 LUFS" in md and "fake.example" not in md
    assert "giọng đọc (vieneu · Trúc Ly), 1 ảnh minh hoạ (Z-Image), nhân vật An" in md and "nhạc nền (ACE-Step 1.5 turbo)" in md
    assert "assets/music/music.json" not in md and "không cần giấy phép" in md
    assert "Kiểm chứng nguồn: f01, f04 dùng chung một link" in md                 # same WHO page for 2 numbers
    src = captions.parse(md)["sources"].splitlines()
    assert [s.split(" — ")[0] for s in src][:2] == ["- Thiếu ngủ 24 giờ khiến não mất 10% khả năng ghi nhớ",
                                                    "- Thức trắng 24 giờ làm giảm khả năng tập trung xuống 30%"]
    assert len(src) == 5 and "Không dùng trong video" not in md                   # only facts the script cites, in order
    assert [ln[3:] for ln in md.splitlines() if ln.startswith("## ")] == [captions.LABEL[k] for k in captions.ORDER]
    assert captions.review("0042")["passed"], captions.review("0042")


def test_the_real_pictures_of_a_cartoon_are_credited_where_it_is_posted(tmp_path, monkeypatch):
    """Job 0056 (2026-12-09): two Wikimedia Commons pictures (CC BY-SA) in the video, and nothing in captions.md said who
    made them. The studio writes their credit line in the YouTube description (once, however often it finalizes),
    the checklist asks for it on TikTok / Facebook, and “CC BY-SA 4.0” is no number the QA questions."""
    j = _job(tmp_path, monkeypatch)
    _w(j / "illustrations.json", {"source": "wikimedia_commons", "items": [
        {"section": "l01", "file": "media/illustrations/l01.jpg", "author": "Gordon Leggett", "license": "CC BY-SA 4.0",
         "credit": "Ảnh: Gordon Leggett · CC BY-SA 4.0 · Wikimedia Commons", "source_url": "https://commons.wikimedia.org/wiki/File:A.jpg"},
        {"section": "l14", "file": "media/illustrations/l14.jpg", "author": "Ken FUNAKOSHI", "license": "CC BY-SA 2.0",
         "credit": "Ảnh: Ken FUNAKOSHI · CC BY-SA 2.0 · Wikimedia Commons", "source_url": "https://commons.wikimedia.org/wiki/File:B.jpg"}],
        "missing": []})
    _w(j / "captions.md", GOOD)
    captions.finalize("0042")
    md = captions.finalize("0042")                                     # again: the line is not added twice
    desc = captions.parse(md)["description"].splitlines()
    line = (f"{captions.CREDIT_PREFIX}Gordon Leggett · CC BY-SA 4.0 · https://commons.wikimedia.org/wiki/File:A.jpg; "
            "Ken FUNAKOSHI · CC BY-SA 2.0 · https://commons.wikimedia.org/wiki/File:B.jpg")
    assert desc.count(line) == 1 and desc.index(line) == len(desc) - 2 and desc[-1].startswith("Hashtags:")
    assert "Ghi nguồn ảnh thật trong video" in captions.checklist_block("0042")
    assert captions.review("0042")["passed"], captions.review("0042")
    (j / "illustrations.json").unlink()                                # no real picture: no line, no checklist item
    assert captions.CREDIT_PREFIX not in captions.finalize("0042") and "Ghi nguồn ảnh" not in captions.checklist_block("0042")


def test_music_from_the_library_leaves_the_licence_to_fill(tmp_path, monkeypatch):
    _job(tmp_path, monkeypatch, music="file")
    block = captions.checklist_block("0042")
    assert "nhạc có sẵn “Chill Night.mp3” — điền tác giả: ______ · giấy phép: ______" in block and "nhạc nền (" not in block


def test_review_catches_what_went_wrong_in_job_0001(tmp_path, monkeypatch):
    _job(tmp_path, monkeypatch)
    bad = (GOOD.replace("## Tiêu đề\nThức trắng 1 đêm: não bạn mất gì?\n", "")
           .replace("Tập trung giảm xuống còn 30% sau 24h", "Tập trung giảm 30% sau 24h")
           .replace("1 đêm thức tăng 20% nguy cơ mắc lỗi", "20% lỗi công việc sau 1 đêm")
           .replace("WHO khuyến nghị ngủ 7-9 tiếng 🌙", "WHO yêu cầu ngủ 7-9 tiếng, 45% Gen Z thức đêm 🌙")
           .replace("#thieungu #trinho #taptrung", "#ngud #trinho #giấcngủ"))
    issues = captions.review("0042", bad)["issues"]
    text = "\n".join(issues)
    assert "Thiếu mục “Tiêu đề”" in text
    assert "giảm XUỐNG còn 30%" in text and "NGUY CƠ tăng 20%" in text and "khuyến nghị" in text
    assert "Số không có trong video / research: 45" in text
    assert "#ngud không đọc được" in text and "#giấcngủ có dấu" in text
    dup = GOOD.replace("#thuctrang #giacngu #thieungu", "#thuctrang #giacngu #giacngu")
    assert "TikTok: cần 10 hashtag khác nhau, đang có 9 (trùng lặp)" in captions.review("0042", dup)["issues"]


def test_review_counts_titles_and_tags(tmp_path, monkeypatch):
    _job(tmp_path, monkeypatch)
    long_title = "1. " + "Thức trắng một đêm dài thật dài làm não mất rất nhiều thứ quá" + " #Shorts"
    md = GOOD.replace("1. Thức trắng 24h: não mất 10% ghi nhớ #Shorts", long_title).replace("5. Ngủ 7-9 tiếng để não khoẻ #Shorts\n", "")
    text = "\n".join(captions.review("0042", md)["issues"])
    assert "YouTube Shorts: cần đúng 5 dòng" in text and "Tiêu đề YouTube dài" in text
    no_tags = GOOD.replace("Hashtags: #shorts #giacngu #thieungu #trinho #taptrung #sangtao #suckhoe #naobo #genz #kienthuc", "")
    assert any("YouTube Shorts: thiếu dòng “Hashtags" in i for i in captions.review("0042", no_tags)["issues"])
    same = GOOD.replace("#thucdem #giacngu #ngudu #trinho #sangtao #congviec #suckhoe #meo #genz #kienthuc",
                        "#thuctrang #giacngu #thieungu #trinho #taptrung #suckhoe #naobo #lamviec #genz #kienthuc")
    assert "TikTok và Facebook Reels dùng y hệt một bộ hashtag" in captions.review("0042", same)["warnings"]
    no_loop = GOOD.replace("5. Ngủ bù có cứu được não không? Comment “cứu” để xem phần 2!", "5. Comment ngay nhé!")
    assert any("CTA chưa nhắc chủ đề phần sau" in w for w in captions.review("0042", no_loop)["warnings"])


def test_hashtag_reading():
    assert all(captions._readable(t) for t in ("thuctrang", "giacngu", "suckhoe", "kienthuc", "genz", "nghiengcuu", "taptrung"))
    assert not any(captions._readable(t) for t in ("ngud", "xyzq", "brr"))
    assert captions._readable("giaimatuoilen3") and captions._readable("top5meo") and not captions._readable("2026")
    assert captions._readable("bimatthegioidongvat") and not captions._readable("bimatthgioidongvat")


def test_prompt_gives_the_video_and_skips_a_stale_caption(tmp_path, monkeypatch):
    import os
    j = _job(tmp_path, monkeypatch)
    _w(j / "captions.md", "## TikTok\n1. CAPTION CŨ của kịch bản trước\n")
    old = j.stat().st_mtime - 100
    os.utime(j / "captions.md", (old, old))                                        # written before the script changed
    spec = {"name": "package", "skill": "skills/directors/package.md", "inputs": ["render_report", "script", "research_brief"],
            "outputs": ["captions"]}
    prompt = local_agent.build_prompt("0042", spec)
    assert "CAPTION — VIẾT GÌ" in prompt and "## 5 CTA kéo comment" in prompt
    assert "#bimatthegioidongvat" in prompt and "#bimatthgioidongvat" in prompt and "#alpaca" in prompt
    assert "- Thức trắng 24 giờ làm giảm khả năng tập trung xuống 30%" in prompt and "Liệu ngủ bù có cứu được não không?" in prompt
    assert "CAPTION CŨ" not in prompt                                             # would only be copied again
    assert "CAPTION CŨ" not in local_agent.build_prompt("0042", spec, feedback="ngắn hơn")   # stale even with feedback
    assert "CAPTION CŨ" in local_agent.build_prompt("0042", spec, qa_issues=["Thiếu mục “Tiêu đề”"])   # fixing this run's file
    os.utime(j / "captions.md", None)
    assert "CAPTION CŨ" in local_agent.build_prompt("0042", spec, feedback="ngắn hơn")       # same script: improve it


def test_hashtag_one_letter_off_a_word_of_the_video(tmp_path, monkeypatch):
    """job 0001 v3: #tructrang (thức trắng) and #trinhoc (trí nhớ) — readable syllables, but typos of the video's words."""
    _job(tmp_path, monkeypatch)
    md = GOOD.replace("#thuctrang #giacngu #thieungu", "#tructrang #giacngu #thieungu")
    assert "Hashtag #tructrang gần giống “thuctrang” trong video — gõ nhầm? Viết #thuctrang hoặc hashtag khác" in captions.review("0042", md)["issues"]
    assert captions._edit1("tructrang", "thuctrang") and captions._edit1("trinhoc", "trinho") and captions._edit1("giacng", "giacngu")
    assert not captions._edit1("naobo", "bonao") and not captions._edit1("giacngu", "giacngu")
    assert not any("gần giống" in i for i in captions.review("0042", GOOD)["issues"])   # real words, generic tags: fine


def test_hashtag_accepts_a_proper_name_from_the_video_topic(tmp_path, monkeypatch):
    j = _job(tmp_path, monkeypatch)
    brief = json.loads((j / "brief.json").read_text(encoding="utf-8"))
    brief["topic"] = "Alpaca và thế giới động vật"
    _w(j / "brief.json", brief)
    md = GOOD.replace("#genz #kienthuc", "#alpaca #kienthuc", 1)
    assert not any("Hashtag #alpaca" in i for i in captions.review("0042", md)["issues"])


def test_hashtag_rejects_a_misspelling_of_a_video_phrase(tmp_path, monkeypatch):
    j = _job(tmp_path, monkeypatch)
    brief = json.loads((j / "brief.json").read_text(encoding="utf-8"))
    brief["topic"] = "Bí mật thế giới động vật"
    _w(j / "brief.json", brief)
    md = GOOD.replace("#genz #kienthuc", "#bimatthgioidongvat #kienthuc", 1)
    assert any("Hashtag #bimatthgioidongvat không đọc được" in i for i in captions.review("0042", md)["issues"])


def test_series_title_numbers_are_allowed(tmp_path, monkeypatch):
    """Review r2 🟡R5: "Phần 6/8:" is required by series.caption_issues — the number check must not refuse 6 and 8."""
    j = _job(tmp_path, monkeypatch)
    _w(j / "series_episode.json", {"series": "S01", "n": 6, "total": 8, "title": "Giấc ngủ", "hashtag": None,
                                   "episode": {}, "prev": None, "next": None})
    md = GOOD.replace("## Tiêu đề\nThức trắng 1 đêm", "## Tiêu đề\nPhần 6/8: Thức trắng 1 đêm", 1)
    issues = "\n".join(captions.review("0042", md)["issues"])
    assert "Số không có trong video" not in issues and "Phần 6/8" not in issues


def test_series_hashtag_is_never_a_typo_and_the_last_episode_has_no_next_part(tmp_path, monkeypatch):
    """Job 0029 (last episode of S08): the narration said “năm Chặng Lớn Lên”, so the required #5changlonlen was refused
    as one letter off “changlonlen”; and the CTA was asked to name a next part that does not exist."""
    j = _job(tmp_path, monkeypatch)
    sc = json.loads((j / "script.json").read_text(encoding="utf-8"))
    sc["sections"][-1]["narration"] = "Follow để xem trọn bộ năm Chặng Lớn Lên nhé."
    _w(j / "script.json", sc)
    _w(j / "series_episode.json", {"series": "S08", "n": 5, "total": 5, "title": "5 Chặng Lớn Lên", "hashtag": "#5changlonlen",
                                   "episode": {}, "prev": None, "next": None})
    md = GOOD.replace("## Tiêu đề\nThức trắng 1 đêm", "## Tiêu đề\nPhần 5/5: Thức trắng 1 đêm", 1)
    md = re.sub(r"(Hashtags: )#\w+", r"\1#5changlonlen", md)               # the series tag on every Hashtags line
    qa = captions.review("0042", md)
    assert not any("5changlonlen" in i for i in qa["issues"]), qa["issues"]
    assert not any("CTA chưa nhắc chủ đề phần sau" in w for w in qa["warnings"])
    assert "Hashtag #changlonlem gần giống" in " ".join(captions.review("0042", md.replace("#5changlonlen", "#changlonlem", 1))["issues"])


def test_english_story_caption_needs_the_english_fiction_line_and_english_hashtags(tmp_path, monkeypatch):
    """ADR-0049 §5: an English 📖 story — the description says EN_FICTION_LINE (not the Vietnamese sentence); English
    hashtags are not read as Vietnamese syllables; the prompt asks for English words under the same headings."""
    j = _job(tmp_path, monkeypatch)
    md = GOOD.replace("#genz #kienthuc", "#plottwist #kienthuc", 1)
    assert any("#plottwist không đọc được" in i for i in captions.review("0042", md)["issues"])   # a Vietnamese video
    brief = json.loads((j / "brief.json").read_text(encoding="utf-8"))
    _w(j / "brief.json", {**brief, "language": "en", "mode": "story"})
    issues = captions.review("0042", md)["issues"]
    assert not any("plottwist" in i for i in issues)
    assert any(captions.EN_FICTION_LINE in i for i in issues)
    fixed = md.replace("## Mô tả YouTube\n", "## Mô tả YouTube\n" + captions.EN_FICTION_LINE + " ")
    assert not any(captions.EN_FICTION_LINE in i for i in captions.review("0042", fixed)["issues"])
    prompt = captions.caption_brief("0042")
    assert "VIDEO TIẾNG ANH" in prompt and captions.EN_FICTION_LINE in prompt
    _w(j / "brief.json", brief)                                                     # Vietnamese: no English line asked
    assert "VIDEO TIẾNG ANH" not in captions.caption_brief("0042")


def test_a_channel_for_children_asks_for_no_comments(tmp_path, monkeypatch):
    """ADR-0053 K5 (2026-12-09): YouTube turns comments off on a video for children — the captions of a channel marked
    Dành cho trẻ em never ask for one (the model is told so); every other channel is checked as before."""
    from libs.contracts import channels
    _job(tmp_path, monkeypatch)
    assert not any("trẻ em" in i for i in captions.review("0042", GOOD)["issues"])
    assert "KÊNH DÀNH CHO TRẺ EM" not in captions.caption_brief("0042")
    kids = {"name": "Bé học vui", "audience": "Bố mẹ có con 3–8 tuổi", "voice": {"tone": "ấm áp"}, "made_for_kids": True}
    monkeypatch.setattr(channels, "for_job", lambda job: kids)
    bad = [i for i in captions.review("0042", GOOD)["issues"] if "trẻ em" in i]
    assert len(bad) == 1 and "comment" in bad[0]
    assert "KÊNH DÀNH CHO TRẺ EM" in captions.caption_brief("0042")
    calm = GOOD.replace("Comment “cứu” để xem phần tiếp!", "Theo dõi kênh để xem phần tiếp!").replace(
        "Comment “cứu” để xem phần 2!", "Xem phần 2 cùng bé nhé!")
    assert not any("trẻ em" in i for i in captions.review("0042", calm)["issues"])


def test_a_long_story_shows_the_caption_model_its_start_and_end_only(tmp_path, monkeypatch):
    """Job 0062 (11 min, 146 lines): the whole narration + script.json (57.8K chars) overflowed qwen3's 8K-token context —
    the instructions were cut off and the model wrote hashtags as titles 4 times. Now: start + end of the narration, and
    no raw script.json when it is long."""
    from libs.contracts import pipeline as jobcli
    secs = [{"id": f"p{i:03d}", "kind": "value", "start_s": i, "end_s": i + 1,
             "narration": f"Câu thứ {i} của truyện dài, cô ấy vẫn chờ anh về mỗi tối."} for i in range(300)]
    rows = captions.narration_lines(secs)
    assert sum(len(r) + 1 for r in rows) <= captions.NARRATION_MAX + 200
    assert rows[0].startswith("- [p000]") and rows[-1].startswith("- [p299]")
    gap = next(r for r in rows if "lược" in r)
    assert f"lược {300 - len(rows) + 1} đoạn" in gap and "không lộ kết" in gap
    assert captions.narration_lines(secs[:5]) == [f"- [{s['id']}] {s['narration']}" for s in secs[:5]]   # short: all
    _job(tmp_path, monkeypatch)
    j = tmp_path / "0042"
    _w(j / "script.json", {"title": "t", "duration_s": 600, "sections": secs})
    p = local_agent.build_prompt("0042", next(s for s in jobcli.pipeline()["stages"] if s["name"] == "package"))
    assert "[p000]" in p and "[p299]" in p and "[p150]" not in p
    assert "# INPUT: script.json — không dán nguyên" in p and len(p) < 20000


def test_a_song_is_captioned_from_its_lyrics_by_both_engines(tmp_path, monkeypatch):
    """Job 0068 (music-lyric, no script.json): a break-up song on a parenting channel got captions about a mother and her
    child — the caption step never saw the lyrics. Both prompts (local model · Claude) carry them now."""
    from services.orchestrator import runner
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    j = tmp_path / "0001"
    _w(j / "brief.json", {"topic": "Hai lần lỡ hẹn", "audience": "Mẹ có con 2–5 tuổi", "duration_s": 180, "language": "vi",
                          "pipeline": "music-lyric", "music_lyric": {}})
    _w(j / "assets" / "voice" / "words.json", {"source": "human", "lines": [
        {"start": 1, "end": 2, "text": "Yêu em bằng những điều anh chưa làm được", "words": []},
        {"start": 3, "end": 4, "text": "Nợ em 365 ngày thương", "words": []}]})
    stage = {"name": "package", "outputs": ["captions"], "inputs": ["render_report"], "skill": "skills/directors/package.md"}
    brief = captions.caption_brief("0001")
    for prompt in (brief, local_agent.build_prompt("0001", stage, None, None), runner.stage_prompt("0001", stage, None, None)):
        assert "# LỜI BÀI HÁT" in prompt and "Yêu em bằng những điều anh chưa làm được" in prompt
        assert "KHÔNG bẻ bài hát sang chủ đề của kênh" in prompt
    assert "LỜI THOẠI VIDEO" not in brief and "theo script.json hiện tại" not in runner.stage_prompt("0001", stage, None, None)
    issues = " ".join(captions.review("0001", "## TikTok\n1. Nợ em 365 ngày thương\n2. Còn 777 ngày")["issues"])
    assert "777" in issues and "365" not in issues                                # a number sung in the song is the video's
    assert "nhungdieuanh" in captions._phrases("0001")
    # every other video: as before
    _w(j / "brief.json", {"topic": "Ngủ", "duration_s": 60, "language": "vi"})
    assert "# LỜI THOẠI VIDEO" in captions.caption_brief("0001") and "LỜI BÀI HÁT" not in captions.caption_brief("0001")
    assert "theo script.json hiện tại" in runner.stage_prompt("0001", stage, None, None)
