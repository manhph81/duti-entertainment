# Director: Lồng tiếng truyện (pipeline `story-dub`, ADR-0059)

Job đọc **nguyên văn** một truyện viết sẵn (`projects/<job>/story.md`) bằng giọng AI đã chọn, lồng lên một video YouTube đã bỏ lời. Không model nào viết lại truyện; model chỉ viết caption ở bước `package`.

Mọi bước trừ `package` là **công cụ** (khối `tool:` trong `pipelines/story-dub.yaml`): runner tự chạy, agent không ghi file thay cho công cụ.

| Bước | Công cụ | Agent kiểm gì | Người làm gì |
|---|---|---|---|
| `source` | `./scripts/dub.sh source <job>` — tải video + tách lời bằng Tách beat (Demucs), chép vào `assets/source/` | `source.json` hợp lệ, `video.mp4` + `bed.wav` cùng thời lượng | **Duyệt**: nghe tiếng đã tách / phần đã bỏ; còn lời → đổi model tách rồi làm lại bước |
| `lines` | `uv run python -m services.media.dub lines <job>` — chia câu → `script.json` | mọi câu của `story.md` có mặt đúng thứ tự, section ≤ 45 âm tiết | **Duyệt**: đọc cách chia câu, sửa chữ đọc (số, tên riêng) |
| `voices` | `./scripts/dub.sh voices <job>` — TTS từng section bằng giọng của job | mỗi section có wav, `timings.json` | chạy tay khi runner không chạy được ở đây (quy tắc 3) |
| `align` | `uv run python -m services.media.dub align <job>` — Whisper | `words.json`; thiếu Whisper → ước theo âm tiết | — |
| `render` | `./scripts/dub.sh render <job>` — lặp / cắt video, khung `brief.aspect`, phụ đề karaoke, trộn −14 LUFS | `render_report.passed`, xem `qa/sheet.jpg` | chạy tay khi cần; bản cuối: **Duyệt & đăng** |
| `package` | model, skill `package.md` | caption theo truyện, không lộ kết; ghi nguồn video + nhãn giọng AI | — |

Luật:
- Không sửa `story.md` để "hay hơn". Sửa chữ đọc (vd số → chữ) chỉ ở `script.json` `narration`, `subtitle_text` giữ chữ gốc.
- Video có `brief.dub.licence = private` (chỉ dùng riêng) **không được đăng** — không đề xuất đăng, không bật tự đăng.
- Render, tải model, tách lời là lệnh chạy lâu: đưa lệnh cho người dùng chạy khi làm tay (AGENTS.md quy tắc 3).
