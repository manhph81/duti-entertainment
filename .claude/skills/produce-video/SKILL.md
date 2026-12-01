---
name: produce-video
description: Làm một video Shorts/Reels/TikTok tiếng Việt từ chủ đề đến final.mp4 theo pipeline shorts-viral (research có nguồn → script → scene plan → asset → render → caption). Dùng khi người dùng gõ /produce-video, "làm video về …", "tiếp tục job 0002", hoặc hỏi job đang ở bước nào.
---

# Produce video

1. **Đọc** `skills/meta/executive-producer.md` và `skills/meta/reviewer.md`.
2. **Job mới** ("làm video về X cho Y"):
   ```bash
   ./scripts/new_job.sh "<chủ đề>" ["đối tượng"] [giây]
   ```
   Lệnh này in ra số job. Sau đó làm theo `skills/directors/intake.md`.

   **Job có sẵn** ("tiếp tục 0002"): bỏ qua bước tạo job.
3. **Lặp** cho tới khi xong:
   ```bash
   ./scripts/job.sh next <job>
   ```
   Đọc director skill mà lệnh in ra, rồi làm stage đó:
   - Stage `by: agent`: agent tự làm.
   - Stage `by: user`: đưa lệnh cho người dùng rồi **dừng chờ**.
   - Stage có cổng duyệt: trình bày rồi **dừng chờ duyệt**.
4. **Xem tiến độ:** `./scripts/job.sh [<job>]`.

## Quy tắc

- Chỉ người dùng được mở cổng duyệt.
- Bước chạy lâu (assets, render) do người dùng chạy.
- Mọi con số chỉ lấy từ `research_brief.json`.
- Không viết script tạm ngoài repo. Thiếu tính năng thì sửa `studio/`, kèm test.
