# Skill: Lồng nhạc + chạy lyric (`music-lyric`, ADR-0065)

Pipeline `music-lyric` tạo video nhạc có lời chạy trên nền video hoặc 1 ảnh tĩnh:
1. `source`: tải video/audio từ YouTube hoặc Tách beat, hoặc đọc file nền/nhạc đã upload vào `assets/source/`.
2. `align`: đọc file `.lrc`/`.srt` nếu có, hoặc tách vocal tạm + chạy Whisper trên file nhạc để tạo `assets/voice/words.json` (khớp với `lyrics.txt` qua `services.beat.lyrics.align`). Câu Whisper tự bịa ở đoạn không lời ("Hãy subscribe cho kênh…") bị bỏ và ghi vào log.
3. `render`: dựng nền (video lặp/cắt hoặc ảnh tĩnh + zoom nhẹ + phủ tối), chuẩn hoá âm thanh `-14 LUFS`, và đốt phụ đề ASS theo `brief.music_lyric.lyric_style`.
4. `package`: viết caption + checklist nguồn nhạc/nền.
