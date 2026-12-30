# Giao việc: <mã> — <tên việc>

<!-- Mẫu 6 thành phần (harness §5.1). Đây là bản giao việc, không có khối trạng thái. -->

| Thành phần | Nội dung |
|---|---|
| **Mục tiêu** (làm xong thì được gì?) | Đạt AC: AC-… (spec.md phần A) |
| **Phạm vi** (được sửa gì, không được sửa gì?) | Được: … Không được: … |
| **Ngữ cảnh** (đọc file, tài liệu nào?) | spec.md mục …; ADR-…; file code: …; test mẫu: … (nêu đích danh, không cho tự đọc cả repo) |
| **Ràng buộc** (giới hạn, khi nào dừng?) | Điều kiện dừng: nếu yêu cầu mâu thuẫn với code / test / spec, cần đổi schema DB / API dùng chung ngoài plan, hoặc phải sửa test cũ mới đạt → dừng, nêu mâu thuẫn và hỏi. Lệnh > 2 phút: đưa cho người chạy |
| **Cách kiểm chứng** (lệnh / tiêu chí nào chứng minh xong?) | Lệnh: … → output … ; AC-… đạt |
| **Đầu ra** (giao lại gì, ở đâu?) | Diff theo slice, test mới, `plan.md`, `test-report.md`, tóm tắt ≤ 5 dòng |
