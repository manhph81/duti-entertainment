---
name: ba-impact-analysis
description: Phân tích ảnh hưởng của một gói thay đổi lên hệ thống hiện có — đối chiếu yêu cầu với tài liệu, API, test, code của các repo; trích quy tắc nghiệp vụ đang nằm trong code; lập bảng ảnh hưởng có file:dòng. Dùng trước khi viết spec.md phần A, hoặc khi cần biết yêu cầu chạm vào đâu. Chỉ đọc, không sửa file, không đề xuất thiết kế chi tiết.
argument-hint: "<mã gói thay đổi>"
---

# Phân tích ảnh hưởng

## Giới hạn

- Chỉ đọc; không sửa file, không viết code, không đề xuất thiết kế chi tiết (thiết kế là spec.md phần B).
- Đọc: tài liệu dự án, `ARCHITECTURE.md` và code / test của các repo (danh sách repo ở `harness.md`). Không đọc thư viện, thư mục build, `.env*`, key.
- Mỗi dòng có `file:dòng`; không xác minh được thì UNKNOWN. Cần số dòng: đọc từng file một.
- Tìm rộng nhiều repo: giao subagent `codebase-researcher` của từng repo.

## Đầu vào

Mã gói. Danh sách yêu cầu từ `intent.md` (lớp 3 và dòng FACT lớp 2); chưa có thì từ `customer/` và ghi "chưa qua rà soát".

## Các bước

1. Rút khái niệm chính: danh từ (đối tượng, field, loại người dùng), động từ (tính, kiểm, chặn, hiển thị).
2. Tìm mỗi khái niệm ở 4 nhóm: tài liệu · API (route, field request / response, mã lỗi) · test · code (hàm, query, schema, màn hình).
3. Trích quy tắc nghiệp vụ trong code liên quan: `| Mã R-nn | Quy tắc (bằng lời) | Nơi file:dòng | Test bảo vệ |`.
4. Bảng ảnh hưởng: `| Hạng mục | Nhóm | Nơi | Hiện trạng | Tác động (mã ý / mã trả lời) | Mức: Phải sửa / Cần kiểm / Không ảnh hưởng / UNKNOWN |`. Ghi cả **màn / luồng khác** dùng chung hàm, bảng, API.
5. Test hiện có có thể hỏng, kèm lý do.
6. Câu hỏi cho phần B (Tech Lead quyết; ghi INFERENCE nếu chưa chắc, không quyết thay).
7. Có `spec.md` thì ghi vào mục "Phân tích ảnh hưởng"; chưa có thì in trong chat.

## Bản ngắn (khi `ba-write-spec-part-a` gọi)

≤ 25 dòng: quy tắc trong code ≤ 4 hàng, bảng ảnh hưởng ≤ 6 hàng, test có thể hỏng ≤ 3 dòng, câu hỏi phần B ≤ 2 dòng; giữ `file:dòng`.

## Kiểm trước khi báo xong

Mọi dòng có `file:dòng` hoặc UNKNOWN · không sửa file nào · mọi mã ý có ở cột tác động hoặc "Không ảnh hưởng" · không có thiết kế chi tiết.
