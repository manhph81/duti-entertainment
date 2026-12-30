---
name: approve
description: Ghi quyết định duyệt (Đã duyệt / Cần sửa) của người duyệt vào khối trạng thái của file bàn giao và vào sổ approval-log.md, cho mọi dự án dựng bằng /harness. Dùng khi người gõ /approve <file | mã>, ví dụ "/approve docs/changes/T-01/plan.md" hoặc "/approve T-01".
disable-model-invocation: true
argument-hint: <file bàn giao | mã việc> [Đã duyệt | Cần sửa]
---

# /approve — ghi quyết định duyệt

Chỉ **người** gõ lệnh này. Agent không tự gọi, không tự điền tên người duyệt, không tự chọn "Đã duyệt".

## Bước 1 — Tìm harness và sổ duyệt

Từ thư mục hiện tại đi ngược lên tới gốc repo / thư mục harness:
- **Quy trình**: file `harness.md` gần nhất (thường `docs/harness.md` hoặc `<thư mục tài liệu>/harness.md`). Nếu `CLAUDE.md` / `CLAUDE.local.md` chỉ tới thư mục harness ngoài repo thì dùng đó.
- **Sổ duyệt**: `approval-log.md` cùng thư mục với `harness.md` (hoặc đường dẫn harness.md ghi ở §3.2).
- Không tìm thấy → dừng, gợi ý chạy `/harness .` trước.

Nếu `harness.md` có bảng 8 bước (§3) gán file riêng của dự án cho từng bước (ví dụ `Q&A.md` thay `intent.md`), dùng bảng đó. Mặc định:

| Bước | File | Người duyệt (vai trò) |
|---|---|---|
| 1 Tài liệu khách hàng | `changes/<mã>/customer/README.md` hoặc `customer-README.md` | BA / BrSE |
| 2 Bảng câu hỏi làm rõ | `intent.md` | BA / BrSE |
| 3 User Story, AC (G1) | `spec.md` **phần A** | BA / BrSE, PM |
| 4 Thiết kế, API contract (G2) | `spec.md` **phần B** (+ ADR) | Tech Lead |
| 5 Code theo slice | `plan.md` | Developer (rủi ro cao: Tech Lead) |
| 6 Test | `test-report.md` | Tester / QA |
| 7 Hồ sơ review | `review.md` | Code owner (khác người viết code) |
| 8 Release note | `release-note.md` | PM |

## Bước 2 — Xác định file

- `$ARGUMENTS` là đường dẫn file → dùng file đó (với `spec.md`, hỏi phần A hay B nếu chưa nói, hoặc nhận `spec.md#A` / `spec.md#B`).
- Là mã việc → tìm thư mục của mã (`changes/<mã>/`, `handoff/<mã>*/`, …), liệt kê các file đang `Nháp` và hỏi chọn file.
- Trống → liệt kê mọi file bàn giao đang `Nháp` trong harness và hỏi chọn.
- Không thấy file → dừng và báo.

## Bước 3 — Đọc khối trạng thái

```
Trạng thái: Nháp | Cần sửa | Đã duyệt
Người duyệt: <họ tên, vai trò>
Ngày duyệt: <DD/MM/YYYY>
```

- Không có khối → báo, đề nghị thêm khối `Nháp` ở đầu file (hoặc đầu phần A / B) trước.
- Giá trị khác 3 giá trị trên (vd "Chờ duyệt", "Draft") → coi là `Nháp`, báo người và sửa về `Nháp` khi ghi.
- Chỉ duyệt file đang `Nháp`. `Cần sửa` phải sửa xong và chuyển về `Nháp` trước. `Đã duyệt` mà duyệt lại → hỏi lý do, ghi vào ghi chú.

## Bước 4 — Kiểm điều kiện trước cổng (chỉ báo, người quyết)

- Bước 1: mỗi ý trỏ về đúng đoạn gốc; có mục "đoạn đáng ngờ".
- Bước 2: câu gửi khách đã qua bộ lọc Q&A của `harness.md` (§11.1 nếu có): không hỏi điều tài liệu khách đã trả lời hoặc điều đội tự thiết kế, câu cùng quyết định đã gộp; đề xuất ghi rõ là đề xuất, không viết điều đoán thành sự thật; khi duyệt để sang bước 3: câu chặn spec đã có câu trả lời của khách, có ngày.
- Bước 3: mọi AC có ID, dạng Given / When / Then, trỏ nguồn.
- Bước 4: thay đổi API contract / DB nêu cũ → mới; có ADR cho quyết định mới.
- Bước 5: plan.md đủ 4 mục (file thay đổi, thứ tự, rủi ro, bằng chứng); việc rủi ro cao (migration, quyền, API dùng chung) cần vai Tech Lead.
- Bước 6: có output test và ma trận AC → test case → kết quả; không tăng lỗi so với baseline.
- Bước 7: review.md đủ 3 phần; người duyệt khác người / agent viết code; `git diff --stat` khớp plan.md (chạy nếu repo ở gần).
- Bước 8: khớp các review.md đã duyệt; migration có rollback.

**Bộ kiểm của dự án** (chỉ khi cạnh `harness.md` có `tools/check_all.py`): chạy `python3 -I <thư mục harness>/tools/check_all.py`; duyệt G1, G2, G3 của một gói thì thêm `--gate <mã>`; duyệt tài liệu gửi khách thì thêm `--send`. In dòng tổng và các dòng LỖI. KHÔNG ĐẠT vẫn duyệt được nếu người muốn, nhưng phải có lý do, ghi ở cột Ghi chú: `check_all KHÔNG ĐẠT: <lý do>`. Dự án không có script này thì bỏ qua đoạn này.

Bước trước chưa `Đã duyệt` (ví dụ duyệt plan.md khi spec phần B còn `Nháp`) → cảnh báo.

## Bước 5 — Hỏi người

Một câu, đủ 3 ý: quyết định (`Đã duyệt` / `Cần sửa`, lấy từ `$ARGUMENTS` nếu có), họ tên + vai trò, ghi chú (**bắt buộc** khi `Cần sửa`: sửa gì). Ngày = hôm nay, `DD/MM/YYYY`. Không đoán thay người.

## Bước 6 — Ghi

- Sửa 3 dòng khối trạng thái của file (đúng phần A / B nếu là spec).
- Thêm 1 dòng cuối bảng trong sổ duyệt:
  `| <DD/MM/YYYY> | <mã> | <bước> | <đường dẫn file, tương đối từ thư mục chứa sổ> | <quyết định> | <họ tên, vai trò> | <ghi chú> |`
- Không sửa gì khác.

## Bước 7 — Báo lại

File đã sửa, dòng đã thêm, cảnh báo còn lại. Đưa lệnh commit để người tự chạy (agent không commit), một khối `bash`:

```bash
cd <gốc repo chứa sổ duyệt> && git add "<file>" "<sổ duyệt>" && git commit -m "[approve] <mã> bước <n>: <quyết định>"
```
