# ADR-0057: Truyện dài — giữ chương đã viết qua lần tạm dừng, chỉnh độ dài mỗi chương 1 lần gọi

> Ngày: 2026-12-09 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt 2026-12-09** ("Duyệt ADR-0057", trong chat)
> Liên quan: [ADR-0050](0050-long-story-video.md) (truyện dài, viết từng chương), [ADR-0029](0029-fit-script-over-rpc.md) (fit_start / fit_next / fit_take qua port), [ADR-0013](0013-claude-on-hosting.md) §6 (trần ngân sách)

## Bối cảnh

Job 0061 là truyện dài 📖 600 s, có 6 chương và 55 section. Khi chạy, job gặp 3 vấn đề:

1. **Chỉnh độ dài quá lâu.** Bước này gọi model 1 lần cho mỗi section, nên 55 section mất khoảng 1 giờ.
2. **Mất phần đã chỉnh.** Model báo hết quota (429) ở giữa vòng chỉnh. Nguồn chỉ ghi `script.json` khi một vòng chỉnh xong, nên các section đã chỉnh trong vòng đó bị mất.
3. **Viết lại từ đầu sau khi tạm dừng.** Người dùng bấm "Tiếp tục" với model khác. Studio viết lại cả 6 chương, mất khoảng 20 phút, dù prompt của từng chương không đổi.

Lần đó job dừng được chỉ là nhờ may. QA không đạt, và lần gọi model kế tiếp để viết lại cả kịch bản cũng gặp 429.

## Quyết định

Mọi thay đổi dưới đây **chỉ áp dụng cho truyện dài** (`chapters.count(job) > 0`). Video ngắn, series và hoạt hình vẫn chạy như nguồn.

1. **Chỉnh độ dài mỗi chương 1 lần gọi.**
   - Điều kiện: mọi section có `chapter` dạng số nguyên và kịch bản không phải hoạt hình (không có `cast`).
   - Prompt cho model xem cả chương hiện tại để các đoạn nối mạch với nhau.
   - Model trả về 2 dòng `[id] NARRATION:` / `[id] SUBTITLE:` cho mỗi section.
   - Quy tắc giữ bản viết lại vẫn như khi viết từng section: bản mới phải gần độ dài cần hơn bản cũ và không vượt trần.
   - Section bị thiếu hoặc quá dài được hỏi lại **1 lần**, gộp cùng các section khác của chương đó.
2. **Cache chương trong bước script** (file `line/script_chapters.json`):
   - **Phần đã viết của từng chương**, khoá theo sha256 của prompt chương (giữ tối đa 24 mục). Prompt giống hệt nghĩa là cùng research, proposal, góp ý, lỗi QA và các chương trước. Khi đó studio lấy bản đã có, không gọi model. Prompt khác thì gọi model như cũ.
   - **Lần thử đang làm** (`attempt`): góp ý và lỗi QA của lần thử đó. Khi chạy tiếp, studio làm tiếp đúng lần thử bị dừng, không quay về lần thử đầu. Phần này chỉ dùng lại khi góp ý vẫn giống cũ.
   - **Tiến độ chỉnh độ dài** (`fit`): bản kịch bản sau mỗi section được giữ, gắn với bản ghép của các chương đó. Khi chạy tiếp, nếu mọi chương đều có trong cache thì studio trả lại đúng bản này.
     - Studio không bao giờ tin `script.json` trên đĩa cho việc này, vì kịch bản khác cũng có thể có các id `c1-01…` giống hệt.
     - `script.json` vẫn chỉ được ghi khi hết một vòng chỉnh, như nguồn.
   - Cache bị xoá khi bước script xong: QA đạt, hoặc đã bỏ cuộc vì QA không đạt.
3. **Dừng job khi bước chỉnh độ dài gặp hết quota / key bị từ chối / hết ngân sách.**
   - Truyện dài: job tạm dừng, với cùng lý do và cùng tin nhắn như lúc viết kịch bản (`model_quota`, `model_auth`, `claude_auth`, `budget_exceeded`).
   - Video ngắn: bước chỉnh độ dài chỉ ngừng lại và QA chấm bản hiện có, như nguồn. Nếu dừng job, lúc chạy tiếp studio sẽ phải viết lại cả kịch bản.

## Hệ quả

- Bước chỉnh độ dài của truyện 55 section giảm từ khoảng 55 lần gọi xuống khoảng 6–12 lần.
- Chạy tiếp sau khi hết quota không mất chương nào đã viết, cũng không mất section nào đã chỉnh.
- Đây là khác biệt có chủ đích so với nguồn, nhưng chỉ ở đường truyện dài (ADR-0050 vốn đã là phần mới so với nguồn). Video ngắn giữ nguyên hành vi của nguồn: `script.json` chỉ được ghi khi hết vòng chỉnh, không có cache, không dừng job.
- Port `creative` có thêm 5 hàm: `chapters_cached`, `chapters_keep`, `chapters_forget`, `chapters_attempt`, `chapters_resumed_issues`.
- Test nằm trong `tests/creative/test_chapters.py`.

## Phương án đã cân nhắc

- **Ghi `script.json` sau mỗi section được giữ.** Đây là bản đầu tiên của thay đổi này, đã bị loại. Lý do:
  - Đổi hành vi của video ngắn so với nguồn.
  - Để lại trên đĩa một kịch bản chỉnh dở mà UI và người sửa tay đều nhìn thấy.
  - Lúc chạy tiếp, studio phải tin `script.json` chỉ dựa vào id của section.
- **Dừng job ở mọi video khi bước chỉnh độ dài hết quota.** Bị loại. Video ngắn không có cache chương, nên lúc chạy tiếp sẽ viết lại cả kịch bản. Như vậy mất bản đã viết, trong khi bản đó có thể đã đạt QA.
- **Lưu lỗi QA trong store của orchestrator.** Không chọn. Cache chương đã gắn với đúng bước này và đã bị xoá đúng lúc. Thêm một chỗ lưu thứ hai sẽ phải xoá ở thêm một chỗ nữa.
