# ADR-0055: Ước tính độ dài hoạt hình cộng 0,3 s mỗi câu thoại; giọng mới cắt im lặng ở hai đầu câu

> Ngày: 2026-12-09 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt 2026-12-09** ("Có, cộng 0,3 s", trong chat)

## Bối cảnh

Video hoạt hình thường dài hơn ước tính 10–20 %:
- 0056 lần đầu ra 77,25 s và 0057 ra 73,88 s; cả hai trượt bước kiểm tra độ dài của QA render và phải sửa tay.
- 0058 (67,2 s) và 0059 (68,6 s) chỉ qua sát trần 69 s.

Đo 77 câu thoại của 0056–0059 (VieNeu, `projects/<job>/assets/voice/*.wav`):

| Đo được | Giá trị |
|---|---|
| Im lặng ở hai đầu mỗi file giọng (−40 dB) | ~0,08 s trước + ~0,17 s sau |
| Tốc độ đọc thật (đã bỏ im lặng hai đầu) | 4,44 âm tiết/giây (`tts.syllables_per_s` = 4,75) |
| Hồi quy độ dài câu | ≈ 0,199 s × số âm tiết + 0,30 s |

Ước tính (`libs/common/script_timing`) chỉ tính số âm tiết ÷ 4,75, cộng khoảng nghỉ giữa các câu và phần vào/ra cảnh
(`scene_overhead`). Mỗi câu thoại thật dài hơn thế khoảng 0,3 s (lấy hơi, kéo dài tiếng cuối; câu càng ngắn càng rõ).
19 câu dư khoảng 6 s mà bước chấm kịch bản không thấy, cộng thêm khoảng 4–5 s im lặng ở hai đầu các file giọng.

Không đổi `tts.syllables_per_s` được, vì hai lý do:
- `config/studio.yaml` phải giữ đúng bản baseline (parity tĩnh, golden `GET /api/config`).
- Video một người dẫn chuyện đọc liền một mạch, khớp với 4,75 (đo ở P0).

## Quyết định

1. **Cắt im lặng.** `services/media/anim_job.trim_edges`: mỗi câu thoại vừa đọc (sau bước đọc chậm cho bé, nếu có) được
   cắt im lặng dưới −45 dB ở hai đầu, chỉ giữ lại 0,05 s trước và 0,10 s sau. File giọng đã có không bị đụng tới;
   mã băm câu thoại giữ nguyên, nên không câu nào bị đọc lại vì thay đổi này.
2. **Ước tính cộng 0,3 s mỗi câu.** `libs/common/script_timing.cartoon_overhead(n)` = `scene_overhead(n)` +
   `LINE_EXTRA_S` (0,3) × n. Chỉ áp cho hoạt hình, ở ba chỗ:
   - `job fill` (`services/orchestrator/job.compute_fill`): `duration_s` của kịch bản là độ dài bước QA kịch bản chấm;
   - ngân sách âm tiết trong prompt kịch bản hội thoại (`services/creative/local_agent.dialogue_budget`);
   - gợi ý sửa kịch bản (`script_hints`) và phần viết lại theo từng câu.
   `scene_overhead` giữ nguyên. Video người dẫn chuyện không đổi.
3. **Test nguồn đổi một phép kiểm tra (quy tắc 13).** `tests/qa/test_qa_animation.py::test_a_cartoon_is_as_long_as_its_scenes`
   giữ tên và giữ các phép kiểm tra `SCENE_IN_OUT_S` / `scene_overhead`. Riêng phép kiểm tra độ dài kịch bản hoạt hình
   đổi từ "= video thường + `scene_overhead(12)`" sang "+ `cartoon_overhead(12)`".

## Hệ quả

- Kịch bản hoạt hình 60 s có khoảng 19 câu nên ít hơn khoảng 27 âm tiết (5,7 s × 4,75). QA kịch bản báo "dài quá"
  ngay trước khi render, thay vì để QA render bắt sau khi đã tốn giọng đọc và render.
- Video cho bé (đọc chậm, ADR-0053 K4) cũng cộng 0,3 s mỗi câu, không nhân theo tempo.
- Nếu sau này đổi giọng TTS, đo lại theo cách ở Bối cảnh và chỉnh `LINE_EXTRA_S` (cần ADR mới).

## Phương án đã cân nhắc

| Phương án | Vì sao không chọn |
|---|---|
| Chỉ cắt im lặng | Thử trên bản sao giọng của 0056–0059: mỗi video chỉ rút được 0,7–1,5 s, trong khi phần dư khoảng 9 s |
| Hạ `tts.syllables_per_s` xuống 4,4 | `config/studio.yaml` phải giữ đúng bản baseline; video người dẫn chuyện đang khớp với 4,75 thì sẽ bị ước tính sai |
| Tăng tốc giọng sau khi đọc (`voice_speed`) | Sửa sau khi đã đọc giọng; nghe vội, nhất là với video cho bé |
| **Cộng 0,3 s mỗi câu cho hoạt hình (chọn)** | Bước chấm kịch bản bắt được độ dài thật, chỉ ảnh hưởng hoạt hình |
