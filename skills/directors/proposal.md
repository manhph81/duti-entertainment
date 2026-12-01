# Director: proposal → `proposal.json` (cổng duyệt)

**Mục tiêu:** người dùng chọn **1 góc** và duyệt **kế hoạch sản xuất + chi phí** trước khi tốn công viết và tạo asset.

## Cách làm

0. Đọc "BÀI HỌC TỪ SỐ LIỆU THẬT" trong prompt (hoặc `library/learnings.md`) nếu có: góc / kiểu hook đã làm người xem bỏ đi thì đổi.
   `hook` của mỗi góc được chấm bằng `services/qa/hookscore.py` và hiện điểm cạnh nút chọn trên LINE — viết hook cụ thể, có "bạn", có câu treo.
1. `concept_options`: lấy đúng 3 góc trong `research_brief.angles`. Mỗi góc gồm `id`, `title`, `hook`, `fact_ids`.
2. Trình bày bảng 3 góc: tên, hook (3 giây đầu), điểm mạnh. Nói rõ **góc nào agent đề xuất** và lý do trong 1 câu.
3. `production_plan`: theo công cụ đang có (README §7):
   - `voice`: VieNeu + giọng trong `config/studio.yaml`.
   - `visuals`: ảnh AI local (mflux + Z-Image-Turbo), số ảnh dự kiến, zoompan. Không dùng stock nếu không có key.
   - `music`: AI (ACE-Step) hay nhạc có sẵn. Mặc định theo `music.default_source`.
   - `subtitles`, `compose`: Pillow + FFmpeg, −14 LUFS.
   - `series`: open loop dẫn sang video tiếp theo.
4. `cost_estimate.line_items`: từng dòng, kèm `machine_time`. Trên M1: TTS khoảng 30s, **ảnh khoảng 5–7 phút mỗi ảnh**, render khoảng 2 phút. Chạy local thì `total_usd` = 0.
5. `approval.status` = `pending` cho tới khi người dùng chọn.

## Sau khi người dùng chọn

Ghi `selected_concept` và `approval` (`approved`, `by`, `at`, `notes`). Validate, rồi ghi checkpoint `proposal` completed với `gated=True` và `human_approved=True`.
