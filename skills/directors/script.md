# Director: script → `script.json` (cổng duyệt)

**Mục tiêu:** lời thoại giữ người xem tới giây cuối, mọi con số đúng với nguồn.

## Cấu trúc (bước 2–3 của v1)

| Thứ tự | `kind` | Vai trò | Độ dài gợi ý |
|---|---|---|---|
| 1 | `hook` | Câu sốc hoặc tò mò ngay câu đầu, kết bằng "và đó mới là…" | ≤ 5s |
| 2 | `curiosity` | Treo thưởng, ví dụ "Sự thật số 5 có thể cứu…, xem đến cuối" | 3–4s |
| 3… | `value` | Mỗi fact là 1–2 section, mở đầu bằng "Sự thật thứ hai:", "Thứ ba:"… | 4–8s/section |
| n−1 | `open_loop` | Câu hỏi dẫn sang phần 2 / video tiếp theo | 3–4s |
| n | `cta` | Đúng `brief.goal`: comment X + follow | ≤ 4s |

## Quy tắc viết

- **Câu ngắn** (≤ 25 âm tiết), nhịp nhanh, nói như kể cho bạn thân. Không dùng thuật ngữ; nếu cần thì giải thích bằng 3–4 chữ.
- **Cứ ≤ 8 giây phải có một curiosity beat** (`curiosity_beat: true`): bất ngờ, đảo chiều, hoặc mở sang sự thật tiếp theo. Section nào dài hơn 8 giây thì tách đôi.
- **Không lặp:** mỗi section nói một ý mới, nối tiếp section trước — không nhắc lại chủ đề hay câu hook ở các section sau, một cụm 3 từ không dùng ở quá 2 section. Curiosity beat là chi tiết mới / đảo chiều / câu hỏi cụ thể, không phải câu dẫn sáo ("sẽ khiến bạn bất ngờ", "không ngờ"). QA cảnh báo `repetition`.
- **`narration`** là thứ TTS đọc, nên **số viết bằng chữ**: "không phẩy không năm phần trăm", "mười bảy đến mười chín tiếng".
- **`subtitle_text`** có cùng nội dung nhưng **số viết bằng chữ số**: "0,05%", "17 đến 19 tiếng". Đây là chữ hiện trên màn hình.
- **`on_screen_text`**: tiêu đề ngắn ≤ 40 ký tự, ví dụ "#3 Màn hình sáng → đồng hồ sinh học lùi >1 giờ".
- **`sources`**: section nào nêu số liệu thì ghi id fact (`["f01"]`). Câu chữ phải đúng phạm vi trong `caveats`: "trong một thí nghiệm", "ở chuột", "hơn 4 lần".
- **Không dùng** câu nào nằm trong `research_brief.avoid`.
- Thẻ cảm xúc của VieNeu như `[cười]`, `[thở dài]` chỉ dùng ở hook hoặc CTA, và ít thôi.
- **Mẹo hay lời khuyên** phải có câu chặn để không gây hiểu lầm, ví dụ "nhưng vẫn cần ngủ 7–9 tiếng".

## Hook: viết 5, chấm, giữ 1

1. Đọc mục "BÀI HỌC TỪ SỐ LIỆU THẬT" trong prompt (hoặc `library/learnings.md`) nếu có: kiểu hook nào đã làm người xem rời sau 3 giây thì **không** dùng lại.
2. Viết **5 hook** khác kiểu (con số gây bất ngờ · câu hỏi bỏ ngỏ · bạn nghĩ… nhưng · cảnh báo · điều ít ai biết · đặt cảnh), mỗi hook ≤ 22 âm tiết, số liệu chỉ lấy từ research.
3. Chấm:
   - **Có shell** (Claude Code, agent chat): ghi 5 hook vào file tạm (mỗi dòng một hook) rồi
     `uv run python -m services.qa.hookscore <file>` (hoặc `--hook "…"`). Điểm = 0,6 × trung bình + 0,4 × tiêu chí yếu nhất.
   - **Không chạy được lệnh** (Local-AI / model API — prompt ghi "KHÔNG có công cụ"): **vẫn ghi đủ 5 hook** vào
     `hook_options` (chỉ cần `text`); studio tự chấm (`score`, `formula`) trước khi QA. Tự chọn hook mạnh nhất theo 5 tiêu chí:
     có con số / tên cụ thể, có "bạn" trong 6 chữ đầu, để ngỏ một câu hỏi, nói người xem được / mất gì, ≤ 22 âm tiết.
4. Hook chọn được (còn đúng nguồn, đúng giọng) làm `narration` + `subtitle_text` của section `hook`. Ghi cả 5 vào
   `hook_options`: `[{"text": …, "score": …, "formula": …}]` — `text` viết như trên màn hình (chữ số: "24 tiếng").
   QA script chấm hook trên `subtitle_text` (chữ) và độ dài trên `narration` (lời đọc), cảnh báo khi hook < 50 điểm, khi thiếu
   `hook_options`, hoặc khi `hook_options` có hook cao hơn hẳn hook đang dùng.

## Cách làm

1. Viết `script.json`: `title`, `voice_direction`, `sections[]` với `id`, `kind`, `narration`, `subtitle_text`, `on_screen_text`, `curiosity_beat`, `sources`. Để `start_s`/`end_s` = 0.
2. `uv run python -m services.orchestrator.job fill <job>`: tự tính thời gian theo nhịp đọc đo được (`tts.syllables_per_s`) và ghi `duration_s`.
3. `uv run python -m services.qa.qa_script <job>`: phải ≥ 85 điểm và 0 lỗi chặn. Chưa đạt thì sửa rồi chạy lại.
4. Trình bày bảng: thời gian · đoạn · lời đọc · chữ trên màn hình, kèm điểm QA và các điểm đã tự kiểm tra. Ghi checkpoint `script` awaiting_human.
