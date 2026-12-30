---
name: test-design-techniques
description: Thiết kế test case từ Acceptance Criteria bằng 4 kỹ thuật (phân vùng tương đương, giá trị biên, bảng quyết định, chuyển trạng thái), đặt tên [AC-nn] TC-nn, lập ma trận truy vết AC → test → kết quả trong test-report.md. Dùng khi sinh test từ AC trong spec.md đã duyệt, hoặc ghi AC chưa có test. Không dùng để suy ra test từ code.
---

# Kỹ thuật thiết kế test

## Đầu vào và đầu ra

| | Nội dung |
|---|---|
| Đầu vào | AC trong `changes/<mã>/spec.md` phần A, có `Trạng thái: Đã duyệt` |
| Đầu ra | File test mới (theo mẫu test của repo, xem ARCHITECTURE.md mục 5); `changes/<mã>/test-report.md` có ma trận truy vết |

## Quy tắc

1. PHẢI thiết kế test từ AC. KHÔNG ĐƯỢC đọc code triển khai để suy ra kết quả mong đợi.
2. Tên test có mã AC và mã TC: `[AC-01] TC-02: <hành vi>`. Test không trỏ về AC nào thì bỏ. Ngôn ngữ / quy ước tên hàm test theo repo (ví dụ Python `test_<hành vi>` kèm docstring `[AC-01] TC-02`).
3. Có test phủ định cho mỗi quy tắc chặn: thêm `(phủ định)` sau mã TC.
4. Mỗi AC có ít nhất một test. AC không có test: ghi vào mục "Lỗ hổng" kèm lý do.
5. Kết quả mong đợi lấy từ AC hoặc spec.md phần B. Hai nơi đều không nêu (ví dụ mã lỗi, chữ thông báo): ghi UNKNOWN vào "Lỗ hổng", KHÔNG lấy từ code.
6. Test hỏng: ghi `Hỏng`. KHÔNG sửa test để đạt, KHÔNG sửa code nguồn.
7. Cột Kết quả lấy từ output lệnh test thật, không điền theo dự đoán.
8. AC phụ thuộc ngày giờ: chỉ giả lập thời gian hiện tại theo cách của khung test trong repo; trả lại sau mỗi test.

## Chọn kỹ thuật

| AC nói về | Kỹ thuật | Cách làm |
|---|---|---|
| Một khoảng giá trị cho cùng một kết quả | Phân vùng tương đương | Liệt kê vùng hợp lệ / không hợp lệ; một đại diện mỗi vùng; vùng không hợp lệ là test phủ định |
| Một ngưỡng (tối đa, tối thiểu, trước X ngày) | Giá trị biên | Mỗi ngưỡng: giá trị sát trong và sát ngoài; sát ngoài là phủ định |
| Nhiều điều kiện cùng quyết định kết quả | Bảng quyết định | Mỗi điều kiện Đ / S; mỗi tổ hợp một luật, một test; luật AC không nêu ghi UNKNOWN |
| Trạng thái đổi theo sự kiện | Chuyển trạng thái | Bảng trạng thái hiện tại → sự kiện → trạng thái sau; test mỗi chuyển hợp lệ; phủ định cho chuyển không hợp lệ |

Một AC có thể dùng nhiều kỹ thuật.

## Ma trận truy vết

Đúng 4 cột, mỗi AC một hàng; nhiều TC của một AC ghi chung một ô. Loại: `Dương`, `Biên`, `Phủ định`. Kết quả: `Đạt`, `Hỏng (TC-nn)`, `Chưa chạy`. Số TC và số test phủ định đếm bằng `grep -c` trên file test.

| AC | Test case | Loại | Kết quả |
|---|---|---|---|
| AC-01 | TC-01, TC-02 | Dương, Biên | Đạt |

## Mẫu test-report.md

```markdown
Trạng thái: Nháp
Người duyệt: <họ tên, vai trò>
Ngày duyệt: <DD/MM/YYYY>

# test-report: <mã>

## Nguồn AC
`spec.md` phần A, <số> AC.

## Ma trận truy vết
| AC | Test case | Loại | Kết quả |
|---|---|---|---|

## Lỗ hổng
| AC hoặc điều chưa rõ | Lý do |
|---|---|

## Kết quả chạy
Lệnh: `<lệnh test>`. Dán dòng tổng kết của output.
```
