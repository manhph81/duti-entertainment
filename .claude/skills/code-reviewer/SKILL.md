---
name: code-reviewer
description: Review một gói thay đổi, diff, nhánh hoặc PR / MR bằng cách giao cho agent code-reviewer (ngữ cảnh riêng, tách khỏi phiên viết code), rồi kiểm lại phát hiện và ghi review.md của gói. Dùng khi người gõ /code-reviewer, "review PR", "review nhánh", "review gói …", "review lại round N", "spec review".
argument-hint: "[mã gói | URL PR / MR | #số PR | !số MR | nhánh | path | (trống = diff hiện tại)] [--base <nhánh>] [--spec <thư mục>] [--prev <báo cáo cũ>] [--pr-des <file>] [--lang vi|ja|en] [--out <file>]"
---

# /code-reviewer: giao review cho agent `code-reviewer`

Phiên này **không tự review**. Phương pháp review nằm trong agent `.claude/agents/code-reviewer.md`; việc ở đây là giao đúng đầu vào, kiểm lại kết quả, ghi hồ sơ.

## 1. Xác định đầu vào

- Đối số là mã gói → tìm `changes/<mã>/` (vị trí thư mục tài liệu: `CLAUDE.local.md`, `CLAUDE.md`). Là PR / MR / nhánh / path, hoặc trống → vẫn tìm gói khớp với nhánh; khớp nhiều gói thì hỏi. Không có gói: review theo đối số, bỏ bước 4.
- Lấy trạng thái đang review: thư mục repo, nhánh, `git rev-parse HEAD`, `git status --short` (có thay đổi chưa commit hay không).
- Gói chạm nhiều repo → mỗi repo một lần gọi agent, chạy song song.

## 2. Gọi agent

Dùng tool Agent với `subagent_type: "code-reviewer"`. Prompt chỉ gồm:

```
Repo: <đường dẫn tuyệt đối> · Nhánh: <tên> · HEAD: <sha> · Thay đổi chưa commit: có / không
Mã gói: <mã hoặc "không có"> · Thư mục gói: <đường dẫn tuyệt đối hoặc "không có">
Đối số của người dùng (chép nguyên văn): <$ARGUMENTS>
```

- Không đưa nhận định của phiên này về code (vd "chỗ này chắc ổn", "tập trung vào X" khi người dùng không nói): agent phải đọc độc lập.
- Không có agent `code-reviewer` → dừng, báo thiếu file `.claude/agents/code-reviewer.md` (chép từ mẫu harness, mở lại phiên). **Không** tự review thay.
- Agent dừng để hỏi (vd thiếu PR_DES, thiếu tài liệu) → chuyển nguyên câu hỏi và đường dẫn file cho người dùng; có trả lời thì giao tiếp kèm câu trả lời.

## 3. Kiểm lại kết quả

- File báo cáo có thật ở đường dẫn agent trả về.
- Mở `file:dòng` của **mọi** 🔴 / 🟡 và xác nhận bằng chứng đúng. Mục nào không đúng: không xoá, không sửa file báo cáo; nêu riêng ở mục 5 kèm lý do.
- Báo cáo ghi "đã chạy" mà cần chắc: tự chạy lại lệnh ngắn đó và so kết quả. Không kết luận agent chưa chạy chỉ vì phiên này không thấy lệnh trong danh sách tool.
- Không sửa code trong lệnh này.

## 4. Ghi `changes/<mã>/review.md` (chỉ khi có gói)

Ở mục 3 của file, chỉ ghi: đường dẫn từng file báo cáo, số 🔴 / 🟡 / Nhẹ / 🟢 và verdict, tiêu đề 🔴 / 🟡 chép nguyên văn, cách xử lý từng mục (chưa quyết thì ghi `chờ quyết`). Không chép mô tả lỗi. File đang `Đã duyệt` → hỏi trước khi sửa. Không tự ghi `Đã duyệt`.

## 5. Trả lời người dùng

Chuyển nguyên khung tóm tắt của agent (đường dẫn báo cáo, số lượng và verdict, vấn đề chính, Test / CI, chưa kiểm được). Thêm: mục nào kiểm lại không đúng; việc tiếp theo (sửa 🔴 rồi `/code-reviewer <mã> --prev <báo cáo>`, hoặc người duyệt gõ `/approve <review.md>`).
