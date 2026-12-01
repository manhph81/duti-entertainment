"""Karaoke lyrics (services/beat/lyrics.py): YouTube subtitles (uploader-made / automatic), text ↔ timing, LRC."""
from services.beat import lyrics as L

# the automatic captions as YouTube sends them: a " " line inside each cue, words timed with <t><c>, repeated cues
SP = " "      # YouTube puts a line holding one space at the top of each cue (written out: editors strip it)
AUTO = "\n".join([
    "WEBVTT", "Kind: captions", "Language: vi", "",
    "00:00:04.584 --> 00:00:07.389 align:start position:0%", SP, "[âm nhạc]", "",
    "00:00:10.000 --> 00:00:12.000 align:start position:0%", SP,
    "mưa<00:00:10.400><c> lai</c><00:00:10.800><c> roi</c><00:00:11.300><c> [âm nhạc]</c>", "",
    "00:00:12.000 --> 00:00:12.010 align:start position:0%", "mưa lai roi", SP, "",
    "00:00:12.010 --> 00:00:15.000 align:start position:0%", "mưa lai roi",
    "rơi<00:00:12.500><c> vào</c><00:00:12.900><c> nơi</c><00:00:13.300><c> niềm</c><00:00:13.700><c> tinh</c>"
    "<00:00:14.100><c> giá</c><00:00:14.500><c> băng</c>", ""])

# uploader-made subtitles: cue 1 holds the WHOLE lyrics (as on "Mưa Đá 2.0"), then one cue per line
MANUAL = "WEBVTT\n\n00:00:10.000 --> 00:00:12.000\nMưa lại rơi\\\nRơi vào nơi niềm tin giá băng\nChorus:\nMột tình yêu\nMột tình yêu\n\n" + "".join(
    f"00:00:{12 + 2 * i:02d}.000 --> 00:00:{14 + 2 * i:02d}.000\n{t}\n\n"
    for i, t in enumerate(["Rơi vào nơi niềm tin giá băng", "Chìm đắm vô vị", "Vì người đến rồi đi", "Như lời ca", "Trong đêm suy",
                           "Niềm đau", "Rượu kề môi", "Còn lưu luyến chi"]))


def test_auto_words_keep_times_skip_noise_and_repeats():
    w = L.auto_words(AUTO)
    assert [x["w"] for x in w] == ["mưa", "lai", "roi", "rơi", "vào", "nơi", "niềm", "tinh", "giá", "băng"]
    assert w[0]["start"] == 10.0 and w[1]["start"] == 10.4 and w[3]["start"] == 12.01 and w[-1]["end"] == 15.0


def test_uploader_subtitles_timed_even_with_a_lyrics_blob():
    text, timed = L.subtitle_lyrics(MANUAL)
    assert timed and timed[0]["text"] == "Mưa lại rơi" and timed[0]["start"] == 10.0          # the blob cue: its first line
    assert [ln["text"] for ln in timed[1:3]] == ["Rơi vào nơi niềm tin giá băng", "Chìm đắm vô vị"] and len(timed) == 9
    assert [w["w"] for w in timed[2]["words"]] == ["Chìm", "đắm", "vô", "vị"]
    blob_only = "WEBVTT\n\n00:00:10.000 --> 00:00:12.000\nMưa lại rơi\nRơi vào nơi\n[Rap]\nMê cung lạc lối\nEm gieo\n"
    text, timed = L.subtitle_lyrics(blob_only)
    assert timed is None and text == ["Mưa lại rơi", "Rơi vào nơi", "Mê cung lạc lối", "Em gieo"]   # labels dropped


def test_align_matches_without_accents_and_fills_unheard_words():
    heard = L.auto_words(AUTO)
    lines, m = L.align(["Mưa lại rơi", "Rơi vào nơi niềm tin giá băng"], heard)
    assert m >= 0.9 and lines[0]["start"] == 10.0 and lines[1]["start"] == 12.01            # "lai" = "lại", "tinh"≈"tin" filled
    assert [w["w"] for w in lines[1]["words"]][-2:] == ["giá", "băng"] and lines[1]["words"][-1]["end"] == 15.0
    assert all(a["start"] <= b["start"] for a, b in zip(lines, lines[1:]))


def test_refine_gives_word_times_inside_each_line():
    _, timed = L.subtitle_lyrics(MANUAL)
    heard = L.auto_words(AUTO)
    lines, share = L.refine(timed[:2], heard)
    assert share == 1.0 and lines[0]["words"][1]["start"] == 10.4
    assert all(lines[1]["start"] <= w["start"] <= lines[1]["end"] for w in lines[1]["words"])


def test_group_and_lrc_roundtrip_keeps_word_times_of_unchanged_lines():
    g = L.group(L.auto_words(AUTO))
    assert [ln["text"] for ln in g] == ["mưa lai roi", "rơi vào nơi niềm tinh giá băng"]     # a 0.7 s pause cuts the line
    lrc = L.to_lrc(g, "Mưa Đá")
    assert lrc.startswith("[ti:Mưa Đá]\n[00:10.00]mưa lai roi\n[00:12.01]rơi vào")
    edited = lrc.replace("[00:10.00]mưa lai roi", "[00:10.50]Mưa lại rơi")
    back = L.parse_lrc(edited, g)
    assert back[0]["text"] == "Mưa lại rơi" and back[0]["start"] == 10.5 and len(back[0]["words"]) == 3     # edited: spread
    assert back[1]["words"] == g[1]["words"] and back[0]["end"] == back[1]["start"]          # unchanged: word times kept
    assert L.has_timestamps(lrc) and not L.has_timestamps("Mưa lại rơi\nRơi vào nơi")
    assert L.parse_lrc("[01:02.5]Một tình yêu\n[00:05]Mở đầu\n[xx]bad\n[00:07.00]")[0]["text"] == "Mở đầu"
    assert L.key("Uống") == L.key("uông") == "uong" and L.key("Đọng") == "dong"


def heard_of(text, t0, step=0.3, gap_every=0, gap=0.0):
    """Machine-heard words for `text` from t0 (a pause of `gap` s every `gap_every` words)."""
    out, t = [], t0
    for i, w in enumerate(L.syllables(text)):
        if gap_every and i and i % gap_every == 0:
            t += gap
        out.append({"w": w, "start": round(t, 3), "end": round(t + step, 3)})
        t += step
    return out


DESC = """CÁCH EM 1 MILIMET - PHIÊN BẢN NỮ CA SĨ GIẤU MẶT

► Bài hát: Cách Em 1 Milimet
#cachem1milimet

Lời bài hát:
[Verse 1]
Mối tình đầu hồn nhiên
thuở ấu thơ như đang tái hiện
[Chorus]
Đừng rời xa em dù trong giây phút
Hãy xích lại gần em một chút
Sợ lắm khi phải lạc nhau

► Nếu có bất kỳ vấn đề nào liên quan đến bản quyền
Follow "Beta Music Media" :
//// YouTube: https://youtube.com/@BetaMusicMedia
"""


def test_lyrics_in_the_description():
    assert L.description_lyrics(DESC) == ["Mối tình đầu hồn nhiên", "thuở ấu thơ như đang tái hiện", "Đừng rời xa em dù trong giây phút",
                                          "Hãy xích lại gần em một chút", "Sợ lắm khi phải lạc nhau"]
    assert L.description_lyrics("Một video\nhttps://x.y\nđăng ký kênh") == []
    labels = "Hay quá\n[Verse 1]\nMột hai ba\nBốn năm sáu\nBảy tám chín\nMười mười một\n► credits"
    assert L.description_lyrics(labels)[0] == "Một hai ba"                        # no "Lời bài hát:" title: from [Verse]


def test_chorus_written_once_is_found_each_time_it_is_sung():
    verse, chorus = ["Mối tình đầu hồn nhiên", "thuở ấu thơ như đang tái hiện"], ["Đừng rời xa em dù trong giây phút", "Hãy xích lại gần em một chút"]
    # the song: verse, chorus, (instrumental), chorus again — heard with mistakes ("ấu"→"âu", "tái"→"tài")
    heard = (heard_of("Mối tình đầu hồn nhiên thuở âu thơ như đang tài hiện", 30) + heard_of(" ".join(chorus), 40)
             + heard_of(" ".join(chorus), 90))
    lines, share = L.align_repeats(verse + chorus, heard)
    assert [ln["text"] for ln in lines] == verse + chorus + chorus and share >= 0.9
    assert lines[0]["start"] == 30 and lines[2]["start"] == 40 and lines[4]["start"] == 90
    assert all(a["end"] <= b["start"] for a, b in zip(lines, lines[1:]))
    one, _ = L.align(verse + chorus, heard)
    assert len(one) == 4                                                           # plain align: the chorus once


def test_weak_second_look_lines_are_not_kept():
    lyrics = ["Chẳng muốn xa anh dẫu", "Đừng rời xa dù chỉ một milimét thôi"]
    heard = heard_of(" ".join(lyrics), 10) + heard_of("đồ dây xa rồi lắm mình mến thôi ơi à", 60)   # only "xa" in common
    lines, _ = L.align_repeats(lyrics, heard)
    assert [ln["text"] for ln in lines] == lyrics


def test_sung_parts_without_lyrics_are_filled_with_heard_words():
    lyrics = ["Mối tình đầu hồn nhiên"]
    heard = heard_of("Mối tình đầu hồn nhiên", 10) + heard_of("trái tim em trở nên chán ghét bản thân vì đã", 200)
    lines, _ = L.align_repeats(lyrics, heard)
    out, added = L.fill_gaps(lines, heard)
    assert added >= 1 and out[0]["text"] == "Mối tình đầu hồn nhiên" and not out[0].get("heard")
    assert out[-1]["heard"] and out[-1]["start"] >= 200 and "chán" in " ".join(ln["text"] for ln in out[1:])


def test_lines_cut_where_the_singer_breathes():
    words = heard_of("một hai ba bốn năm sáu bảy tám chín mười mười một mười hai mười ba mười bốn", 0, step=0.3)
    breath = {round(words[5]["start"], 3), round(words[11]["start"], 3)}          # a breath before word 6 and word 12
    pause = lambda t: 1.0 if round(t, 3) in breath else 0.0                       # noqa: E731
    lines = L.group(words, pause)
    assert [len(ln["words"]) for ln in lines] == [5, 6, len(words) - 11]
    assert len(L.group(words)) <= 2                                                # no breath info: length only
    rms = [0.2] * 50 + [0.001] * 15 + [0.2] * 50                                   # silence 1.0–1.3 s
    p = L.pause_from(rms, 0.02)
    assert p(1.3) > 0.9 and p(0.5) == 0.0 and p(2.0) == 0.0
