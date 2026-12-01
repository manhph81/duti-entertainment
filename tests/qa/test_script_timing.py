from services.qa import script_timing as st


def test_count_syllables_ignores_tags_and_punctuation():
    assert st.count_syllables("[cười] Thức tới hai giờ sáng, não bạn chậm!") == 8


def test_assign_timings_and_length_check():
    secs = [
        {"kind": "hook", "narration": "một hai ba bốn năm"},
        {"kind": "value", "narration": "sáu bảy tám chín mười", "curiosity_beat": True},
    ]
    total = st.assign_timings(secs, rate=5.0, gap_s=0.0)
    assert (secs[0]["start_s"], secs[0]["end_s"], secs[1]["end_s"]) == (0.0, 1.0, 2.0)
    assert total == 2.0
    assert st.check_length(total, 2.0)[0]
    assert not st.check_length(3.0, 2.0)[0]
    assert st.curiosity_gaps(secs) == [1.0]


def test_speaking_rate_from_config():
    assert st.speaking_rate() > 0
