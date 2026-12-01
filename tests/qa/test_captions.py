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
