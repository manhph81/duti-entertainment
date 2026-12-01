# Director: intake → `brief.json`

**Mục tiêu:** chuyển yêu cầu của người dùng thành một brief rõ ràng, đủ để làm tiếp mọi stage sau.

## Cách làm

1. Tạo job: `./scripts/new_job.sh "<chủ đề>" ["đối tượng"] [giây]`. Lệnh này tạo `projects/<id>/brief.json` bản nháp và in ra `<id>`. Nếu bỏ trống đối tượng thì dùng `jobs.default_audience` trong config. Lệnh đầy đủ tương đương: `uv run python -m services.orchestrator.job new "<chủ đề>" --audience "<đối tượng>" --duration 60`.
2. Hoàn thiện `brief.json` (schema `brief`):
   - `topic`: **giữ nguyên đúng chủ đề người dùng đã nhập** — không viết lại, không rút gọn, không thêm góc nhìn (chọn góc nhìn cụ thể là việc của bước proposal). Chỉ khi brief chưa có `topic` mới tự viết một chủ đề cụ thể, có góc nhìn. Ví dụ "5 sự thật về giấc ngủ mà người hay thức khuya không biết", không phải chỉ "giấc ngủ".
   - `audience`: **giữ nguyên đúng đối tượng đã có trong brief** (người dùng nhập, hoặc mặc định lúc tạo job) — không viết lại, không thêm chi tiết. Chỉ khi brief chưa có `audience` mới tự viết: tuổi, thói quen, nỗi đau. Ví dụ "Gen Z 18–25, hay thức khuya vì học/làm/lướt điện thoại".
   - `goal`: người xem phải **làm gì** ở cuối video (comment X, follow để xem phần Y).
   - `tone`: 1 dòng, kèm những điều không được làm (ví dụ: không hù dọa, không giảng giải).
   - `constraints`: số liệu phải có nguồn, không đưa lời khuyên y tế, giọng đọc dùng `tts.voice` trong config.
   - `platforms`: mặc định cả `tiktok`, `reels`, `shorts`.
3. Nếu người dùng chưa nói đối tượng hoặc mục tiêu: **hỏi đúng 1 câu**, gợi ý sẵn 2–3 lựa chọn.

## Xong khi

Validate được (`uv run python -m libs.contracts.schemas brief projects/<id>/brief.json`) và đã ghi checkpoint `intake` completed.

## Nguồn gốc v1

Bước 1 của v1: "60 giây, giữ chân 3 giây đầu, tò mò liên tục, CTA comment/follow, 3 nền tảng, đối tượng [..]".
