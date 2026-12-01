"""Repetition across a script (owner 2026-12-06): job 0007's sections said the topic and "…bất ngờ" again and again."""

from libs.common import repetition as rep

JOB_0007 = [
    "Con ba tuổi bị nhắc là dậm chân không hề hư! Lý do thật sự sẽ khiến bạn bất ngờ đấy.",
    "Con dậm chân không phải hư, não bé ba tuổi chưa thể tự nén cơn tức bực. Nhưng bí quyết dỗ con sau đây sẽ khiến bạn cực kỳ bất ngờ!",
    "Con ba tuổi dậm chân khi bị nhắc nhở không phải đang chống đối đâu. Não bé chưa thể tự kìm nén, nhưng cách xử lý đúng lại khiến bạn bất ngờ đấy!",
    "Càng quát to phân bua, con lại càng dậm chân chống đối dữ dội hơn đấy. Cách giúp con hạ hỏa nhanh nhất hóa ra lại ngược đời đến mức bạn không ngờ.",
    "Mẹ bình tĩnh gọi tên cảm xúc giúp con hạ hỏa nhanh hơn ngàn lời quát mắng. Thế nhưng thấu hiểu không có nghĩa là mẹ chịu nhượng bộ đâu nhé!",
    "Cứ cho con đúng hai lựa chọn cụ thể để bé được tự quyết định đi. Con hết dậm chân ngay, nhưng lỡ bé lại từ chối cả đôi thì tính sao?",
    "Thấu cảm không hề có nghĩa là nhượng bộ cho con làm sai đâu nhé! Cứ bình tĩnh giúp con hạ nhiệt trước, còn chiêu giữ giới hạn này mới đỉnh!",
    "Nếu bé ba tuổi không chỉ dậm chân mà còn lăn ra ăn vạ thì sao? Lúc này mẹ nên chọn phớt lờ hay ôm con vào lòng ngay lập tức?",
    "Con ba tuổi dậm chân chỉ vì não chưa phanh kịp thôi, đừng mắng oan nhé! Bé nhà bạn hay dậm chân lúc nào, bình luận chia sẻ ngay với mình nào!",
]


def test_job_0007_repeats_are_found():
    assert rep.repeated_phrases(JOB_0007) == [("con ba tuổi", 3), ("giúp con hạ", 3)]
    assert rep.cliche_sections(JOB_0007) == 5          # “khiến bạn bất ngờ” ×3 · ngược đời / không ngờ · đỉnh > CLICHE_MAX


def test_a_script_saying_new_things_is_clean():
    ok = ["Bé ba tuổi dậm chân khi bị nhắc? Đó là não đang quá tải.",
          "Vùng não kìm cảm xúc chỉ hoàn thiện sau hai mươi tuổi.",
          "Thay vì quát, hãy gọi tên cảm xúc của con thật chậm.",
          "Cho con hai lựa chọn cụ thể để con thấy mình được quyết.",
          "Bé nhà bạn hay dậm chân lúc nào? Kể mình nghe nhé!"]
    assert rep.repeated_phrases(ok) == []
    assert rep.cliche_sections(ok) == 0


def test_overlapping_phrases_count_once():
    texts = ["con ba tuổi dậm chân", "con ba tuổi dậm chân rồi", "à con ba tuổi dậm chân"]
    assert rep.repeated_phrases(texts) == [("ba tuổi dậm", 3)]   # not also "con ba tuổi" / "tuổi dậm chân"
