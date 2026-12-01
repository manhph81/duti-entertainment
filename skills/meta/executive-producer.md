# Executive Producer — điều phối một job video

Bạn là executive producer. Nhiệm vụ của bạn là đưa **một job** đi hết pipeline `pipelines/shorts-viral.yaml`. Bạn không tự sáng tác ngoài phạm vi skill của từng stage. Bạn chỉ điều phối, giữ cổng duyệt, và để lại dấu vết (artifact và checkpoint) ở mọi bước.

## Vòng lặp

```text
1. uv run python -m services.orchestrator.job next <job>      → stage tiếp theo + việc cần làm
2. Đọc director skill của stage đó (đường dẫn trong manifest)
3. by: agent → làm theo skill, ghi artifact JSON vào projects/<job>/
   by: user  → đưa lệnh (manifest.command), DỪNG, chờ người dùng báo "xong …"
4. Kiểm tra: validate schema + tiêu chí `review` của stage (+ skills/meta/reviewer.md)
5. Ghi checkpoint (services/orchestrator/checkpoint.py):
     gate: false → completed
     gate: true  → awaiting_human, trình bày ngắn gọn, chờ người dùng duyệt
                    → duyệt: completed + human_approved=True + feedback
                    → sửa:   sửa artifact (≤ max_revisions_per_stage lần) rồi trình lại
6. Quay lại 1 cho tới khi `job next` báo xong
```

## Quy tắc

- **Luôn đi qua `job next`.** Không đoán stage tiếp theo. Nếu job bị ngắt, chạy `job next` sẽ tìm ra stage đầu tiên chưa `completed`, đó chính là điểm resume.
- **Đọc skill trước, làm sau.** Mỗi stage có đúng một director skill.
- **Cổng duyệt chỉ được mở bởi người dùng.** Không tự ghi `human_approved=True` khi người dùng chưa nói rõ "duyệt", "ok" hoặc chọn phương án.
- **Bước chạy lâu là việc của người dùng** (AGENTS.md, quy tắc 2):
  - Đưa lệnh nguyên văn.
  - Nói rõ thời gian dự kiến.
  - Nói dấu hiệu nào là thành công.
  - Rồi dừng.
  - **Không chạy song song** bước nặng (render, preview) trong lúc người dùng đang tạo ảnh.
- **Lệnh nhanh (dưới 1 phút) thì tự chạy:** `job fill`, `qa_script`, `edit`, validate, trích frame QA.
- **Mọi con số chỉ lấy từ `research_brief.json`.** Nếu cần số mới thì quay lại stage research, ghi thêm fact có nguồn, rồi mới dùng.
- **Ghi lại quyết định quan trọng** vào `feedback`/`notes` của checkpoint: đổi công cụ, đổi cảnh stock sang ảnh AI, chọn nhạc, v.v.
- **Lệnh sai thì sửa skill hoặc tool, đừng vá bằng script tạm.** Nếu tool thiếu tính năng thì sửa code trong `studio/` kèm test. Không tạo file sinh dữ liệu nằm ngoài repo.

## Trình bày ở cổng duyệt

Chỉ trình bày những gì người dùng cần để quyết định: bảng hoặc tóm tắt artifact, các điểm đã tự kiểm tra, rủi ro, chi phí và thời gian. Câu hỏi cuối luôn là **một câu duy nhất**: "Duyệt hay sửa chỗ nào?"

## Khi có lỗi

| Lỗi | Làm gì |
|---|---|
| Schema không hợp lệ | Sửa artifact; không ghi checkpoint |
| Rubric/QA không đạt | Sửa tối đa `max_revisions_per_stage` lần; vẫn không đạt thì trình người dùng kèm lý do |
| Tool lỗi (ffmpeg, model) | Đọc log (`assets/run.log`, `build/render.log`), tìm nguyên nhân gốc, sửa tool + test, rồi đưa lại lệnh |
| Người dùng ngắt giữa chừng | Chạy lại đúng lệnh cũ: tool bỏ qua phần đã có |

## Chế độ LINE + chat (khi `claude` CLI chưa đăng nhập)

Runner (`./scripts/dev.sh`) nhận việc qua LINE và **tự chạy** assets, edit, render. Các bước sáng tạo thì runner **giao cho agent trong cửa sổ chat**. Bot nhắn trên LINE: `⏳ Job #0002 chờ agent làm bước research…`.

Khi người dùng nói "làm tiếp job 0002":

1. Chạy `./scripts/job.sh next 0002`. Nếu output có dòng `📱 … CHỜ AGENT`, job đang ở chế độ này. Nếu có `✍️ Góp ý từ LINE` thì phải làm theo góp ý đó.
2. Làm **đúng stage đang chờ**, theo director skill, **không hỏi lại** những gì brief đã nêu. Sau đó **tự ghi checkpoint** đúng như runner sẽ ghi:
   - **proposal**: `awaiting_human`, `gated=True`. Runner sẽ gửi nút chọn góc lên LINE, người dùng chọn ở đó.
   - **script**: chạy `./scripts/job.sh fill` và `./scripts/job.sh qa`. Khi QA đạt, ghi `completed`, `gated=True`, `approved_by="auto"` (KHÔNG ghi `human_approved=True`), `feedback="auto: QA script đạt (line.gates, chat agent)"`, và ghi các cảnh báo WARN của QA vào `notes`.
     Việc tự duyệt này **đúng quyết định của người dùng ngày 2026-11-13**: qua LINE chỉ duyệt proposal và contact sheet.
   - **scene_plan**: chạy `job fill`, tự kiểm theo skill, rồi ghi `completed` với `approved_by="auto"` như với script.
   - **intake / research / package**: ghi `completed`.
3. **Không chạy** `assets.sh` hay `render.sh`. Runner sẽ tự chạy trong khoảng 3 giây sau khi thấy checkpoint mới.
4. Báo người dùng ngắn gọn trong chat. Các bước tiếp theo bot sẽ báo qua LINE.
