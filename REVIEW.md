# REVIEW — duti-entertainment

Đầu vào: diff (`git diff <base>...HEAD`), `spec.md` (A, B), `plan.md` đã duyệt, `ARCHITECTURE.md`, `.claude/rules/`.
Mỗi phát hiện ghi: mức (Chặn / Nên sửa / Gợi ý), `file:dòng`, vì sao sai, tình huống làm hỏng (đầu vào → kết quả sai), cách sửa đề xuất.
Không chắc thì ghi "Cần xác minh", không khẳng định.

## Lượt 1 — Lỗi

- Silent-wrong: trả thành công nhưng dữ liệu / số sai; lọc thiếu điều kiện; đếm trùng.
- Trường hợp biên: rỗng, NULL, 0 bản ghi, chia cho 0, khoảng ngày đảo, múi giờ, ngưỡng, dữ liệu lớn.
- Xử lý lỗi: nuốt lỗi im lặng, mã lỗi sai, thiếu rollback.
- Hồi quy: hàm / bảng / API dùng chung bị đổi hành vi → liệt kê nơi gọi khác.
- Báo cáo QA / render ghi số có sẵn thay vì đo → mức **Chặn** (mẫu đúng: `services/media/dub_render.py:487`).
- Workflow có IO, giờ hệ thống, random; activity không chạy lại được; đổi workflow mà không có `workflow.patched` → mức **Chặn**.
- GPU: `claim` mà không nhả ở mọi nhánh; stage đổi mà không invalidate các bước sau.
- Service import service khác, hoặc truy cập thẳng thư mục job thay vì `artifacts.store()`.
- macOS và WSL2: đường dẫn cứng, cờ riêng BSD / GNU, `shell=True`, bash 4 trở lên, file `.sh` mới thiếu quyền thực thi.
- Vòng lặp render (`apps/app`): prop mảng / object tạo mới mỗi render truyền vào component đồng bộ prop → state bằng `useEffect` → mức **Chặn**; test mock hết component chung thì không bắt được.
- Layout (`apps/app`, rule `.claude/rules/fe-layout.md`): màn không có `ScrollView` chuẩn; con co giãn thiếu `min-w-0`; nội dung rộng không có khung cuộn ngang riêng; loading che cả màn khi chạy ngầm; mã màu mới; thiếu cặp `dark:`. Diff đổi giao diện mà `test-report.md` chưa có mục "Kiểm trên trình duyệt" (đủ bề rộng, sáng / tối, trang không cuộn ngang) → mức **Chặn**.

## Lượt 2 — Bảo mật và phân quyền

- Xác thực trên **mọi** endpoint được route (kể cả method kế thừa từ lớp cha).
- Phân quyền: không có role. Mọi route `/api` có `dependencies=g`, trừ `/session` và `/devices/claim`. Cổng 8081 chỉ phục vụ webhook LINE và media.
- Con người quyết: không ghi `human_approved=true` cho lần tự duyệt; không có đường nào tự đăng bài khi người chưa xác nhận → vi phạm là mức **Chặn**.
- Tính năng gắn máy hoặc model local: có capability và chặn đủ 5 lớp; không viết `if profile == …`.
- Clean-room: không chép code, prompt, schema của OpenMontage.
- SQL có tham số (không ghép chuỗi); kiểm đầu vào; upload / CSV giới hạn kích thước, kiểu.
- Không log / commit secret; không thêm thư viện ngoài plan.md.

## Lượt 3 — Khớp SPEC, plan.md và chuẩn code

- Mọi file trong diff có trong plan.md; không làm thêm ngoài phạm vi. Đổi yêu cầu có dòng trong `SPEC.md`, quyết định mới có ADR trong `docs/adr/`.
- `MAP.md`, `docs/COMMANDS.md`, `apps/app/COVERAGE.md` cập nhật khi thêm file, lệnh, màn.
- API contract khớp `spec.md` phần B; tương thích ngược (không đổi field / kiểu / mã lỗi đang có).
- Test: mỗi AC có test; test cũ không bị sửa để đạt; test mới đỏ trước khi sửa, xanh sau khi sửa.
- SOLID, tái sử dụng: viết lại thứ đã có helper / hook / component; khối code chép–dán (> ~10 dòng);
  đổi hành vi helper dùng chung; một hàm / resource / page ôm cả truy vấn + tính toán + hiển thị.
- App: phần tử lấy từ `src/components/`; màn không gọi `useQuery` hay `src/api` trực tiếp; dữ liệu server không chép vào store.
- Theo convention trong `.claude/rules/` và mẫu gần nhất của cùng module; tên rõ nghĩa; không code chết.

## Mức rủi ro (quyết định ai review thêm)

| Mức | Khi diff chạm | Review |
| --- | --- | --- |
| Cao | `services/orchestrator`, guard và phiên của bff, `services/publish`, `libs/contracts`, `schemas/`, bí mật, `Dockerfile`, `compose*.yaml`, `deploy/` | Chủ dự án đọc diff kỹ |
| Trung bình | API mới, màn mới | Reviewer |
| Thấp | Hiển thị, nhãn | Reviewer |

## Kết luận (ghi vào review.md)

`Đạt` / `Cần sửa` (liệt kê phát hiện mức Chặn) · Số phát hiện theo mức · Điều cần xác minh.
