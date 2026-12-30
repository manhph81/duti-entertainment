---
name: dev-code-senior
description: Viết code một slice theo plan.md đã duyệt, đạt chuẩn senior engineer (đúng spec, an toàn, chịu tải, SOLID, dùng lại helper / hook / component, có bằng chứng), theo ARCHITECTURE.md và .claude/rules của repo; chạy Quality Gate và tự review diff trước khi báo xong. Dùng khi bắt đầu code một gói thay đổi đã duyệt plan. Không dùng khi plan.md chưa "Đã duyệt", hoặc việc chỉ là đọc / phân tích / review.
argument-hint: "<mã gói thay đổi> [slice]"
---

# Viết code chuẩn senior

Mục tiêu: người review chỉ còn phải tập trung vào nghiệp vụ và thiết kế; mọi thứ khác đã đạt và có bằng chứng.

## Đầu vào

1. Mã gói. Thư mục gói: `<thư mục tài liệu>/changes/<mã>/` (vị trí ở CLAUDE.md mục 1 / CLAUDE.local.md).
2. `plan.md` PHẢI có `Trạng thái: Đã duyệt`. Không có thì dừng và báo.
3. `spec.md` phần A (AC) và phần B (thiết kế, API contract); ADR liên quan.
4. `ARCHITECTURE.md` của repo (mẫu, helper dùng chung, bẫy), `.claude/rules/`, `REVIEW.md`.

## Các bước

1. **Hiểu trước khi sửa.** Đọc AC của slice, phần B, ADR. Giao subagent `codebase-researcher`: chỗ sửa, test liên quan, **mọi nơi gọi** hàm / bảng / API sắp đổi, và helper / hook / component có thể dùng lại. Có sẵn thì dùng lại, không viết bản thứ hai. Hành vi sắp đổi: viết characterization test trước (đạt với code cũ).
2. **Code từng slice** theo bảng chuẩn dưới. Mỗi slice một commit (người commit). Chỗ chưa rõ, mâu thuẫn, hoặc có nhiều cách với đánh đổi khác nhau: dừng, nêu phương án + đề xuất, hỏi người; không tự quyết.
3. **Chạy Quality Gate** `bash .claude/scripts/quality-gate.sh` tới khi đạt. Sửa lỗi: test mới đỏ đúng vì lỗi trước, xanh sau khi sửa.
   Slice đổi giao diện FE: thêm **kiểm trên trình duyệt** theo `.claude/rules/fe-layout.md` (bề rộng, ngôn ngữ, có / không dữ liệu / lỗi, trang không cuộn ngang); không tự bật được dev server thì đưa lệnh cho người và để mục đó ⬜, không báo slice xong.
4. **Tự review diff** theo bảng chuẩn và `REVIEW.md`; ghi vào mục "Tự review" của `review.md` nháp. Chưa đạt thì ghi rõ, không che.

## Bảng chuẩn (bắt buộc)

| Nhóm | Chuẩn |
| --- | --- |
| Đúng yêu cầu | Mỗi thay đổi truy được về AC / plan.md; không làm thêm ngoài phạm vi; mọi file trong `git diff --stat` có trong plan.md |
| Contract | Không đổi field / kiểu / mã lỗi của API đang có; thêm field là thêm mới, có mặc định; tương thích ngược |
| Phạm vi dữ liệu, quyền | Mọi API có xác thực; mọi query lọc tenant / chủ sở hữu và bản ghi còn hiệu lực; quyền theo ARCHITECTURE.md mục 2 (chuẩn chung: kiểm ở server) |
| Dữ liệu, hiệu năng | Tổng hợp bằng DB (GROUP BY, JOIN), không tải hết rồi lặp; không N+1; phân trang server; index cho cột lọc; đo với dữ liệu lớn khi spec có mốc thời gian |
| Trường hợp biên | NULL, rỗng, 0 bản ghi, chia 0, khoảng ngày đảo, múi giờ, ngưỡng; không nuốt lỗi im lặng |
| Migration | Idempotent, có downgrade, chạy lại không lỗi, không khoá bảng lâu; migration dữ liệu tách riêng; ghi runbook |
| Bảo mật | Không ghép chuỗi SQL; kiểm đầu vào; không log / commit secret; không thêm thư viện ngoài plan.md |
| Xử lý lỗi, log | Theo mẫu của repo (ARCHITECTURE.md mục 2), mã lỗi đúng, log có ngữ cảnh |
| SOLID, tái sử dụng | Một trách nhiệm mỗi hàm / component; tính toán tách hàm thuần test được không cần DB / UI; phụ thuộc qua tham số (không đọc biến toàn cục bên trong hàm tính); dùng lại trước, viết mới sau; dùng ≥ 2 chỗ thì tách dùng chung + test riêng; **không đổi hành vi helper dùng chung** (chỉ thêm hàm / tham số tuỳ chọn có mặc định); không chép–dán > ~10 dòng |
| FE: component, state | Phần tử giao diện lấy từ component dùng chung; thiếu biến thể thì thêm prop tuỳ chọn, không chép bản riêng; màn tách `Page` (hiển thị) / `use-request` (state, handler) / `services` (API); chỉ state xuyên màn vào store (Redux Toolkit); alert / loading qua slice chung (`.claude/rules/fe-*.md`) |
| Chất lượng code | Diff nhỏ nhất đủ đạt AC; theo mẫu gần nhất của cùng module; tên theo convention; không code chết, không refactor ngoài phạm vi; comment giải thích vì sao; không tắt lint / type check |
| Test | Test từ AC (dương, phủ định, biên); test hồi quy cho lỗi; không sửa test cũ để đạt; test độc lập |
| Bằng chứng | Output Quality Gate thật, danh sách file đối chiếu plan.md, rủi ro còn lại |

## Đầu ra (đúng khung)

1. Tóm tắt ≤ 5 dòng.
2. File đã sửa; khớp plan.md: có / không (nêu file lệch).
3. Helper / hook / component: dùng lại cái nào (`file:dòng`); tạo mới cái nào (vị trí, nơi dùng, test).
4. Output Quality Gate (dòng tổng kết của từng bước).
   Slice đổi giao diện FE: kết quả kiểm trên trình duyệt (hoặc ⬜ + lệnh cho người chạy).
5. Bảng tự review: nhóm → Đạt / Chưa đạt + lý do.
6. Rủi ro còn lại, điều UNKNOWN, câu hỏi cho người.
