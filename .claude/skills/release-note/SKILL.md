---
name: release-note
description: Soạn release note và runbook phát hành cho một hoặc nhiều gói thay đổi đã qua review — thay đổi theo góc nhìn người dùng, migration (upgrade / downgrade, thứ tự), cấu hình / biến môi trường mới, bước kiểm sau phát hành, cách rollback. Dùng ở bước phát hành (bước 8). Không dùng khi review.md chưa "Đã duyệt".
argument-hint: "<mã gói> [mã gói …] [--date YYYY-MM-DD]"
---

# Release note và runbook

## Đầu vào

1. Các gói `changes/<mã>/`: `spec.md` (A, B), `review.md` PHẢI `Trạng thái: Đã duyệt`, kết luận `Đạt` (mục 4; file cũ chưa có mục này thì xét mục 3: không còn 🔴 chưa xử lý); gói nào chưa thì dừng và báo.
2. `plan.md` (migration, runbook), `test-report.md`, ADR liên quan.
3. Danh sách commit / MR của mỗi repo (người cung cấp hoặc `git log --oneline <từ>..<tới>`).

## Quy tắc

- Mỗi dòng thay đổi trỏ về mã gói và AC. Không ghi thay đổi không có trong gói.
- Bản cho khách: chỉ nói hành vi người dùng thấy; không ghi tên file, hàm, bảng, dữ liệu nội bộ, chi phí, đường dẫn máy.
- Runbook: lệnh chính xác, thứ tự giữa các repo (DB → API → FE → app), điểm dừng kiểm tra, cách rollback từng bước. Lệnh trên môi trường thật do người chạy.
- Thiếu thông tin (giờ phát hành, người chạy): để `<…>` và liệt kê.

## Đầu ra

Một gói: `changes/<mã>/release-note.md` (file `/approve` tìm ở bước 8). Nhiều gói phát hành cùng đợt: `release-note-<YYYY-MM-DD>.md` ở thư mục tài liệu (cạnh `harness.md`), và `release-note.md` của từng gói ghi một dòng trỏ tới file đó. Nội dung:

```
Trạng thái: Nháp
Người duyệt: <PM>
Ngày duyệt: <DD/MM/YYYY>

# Release <YYYY-MM-DD>

## 1. Thay đổi (cho người dùng)
| Gói | Thay đổi | AC |
## 2. Ảnh hưởng / lưu ý vận hành
## 3. Runbook phát hành
| Bước | Repo / môi trường | Lệnh / thao tác | Kiểm tra sau bước | Rollback |
## 4. Migration
| Revision | Mô tả | upgrade | downgrade | Thời gian dự kiến |
## 5. Cấu hình / biến môi trường mới (chỉ tên, không giá trị)
## 6. Kiểm tra sau phát hành (smoke test)
## 7. Điều còn mở
```
