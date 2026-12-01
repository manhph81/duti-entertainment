# ADR-0035: Chọn thư mục PROMPT (bảng thiết kế nhân vật) từ app

> Ngày: 2026-12-06 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-06** (bổ sung ADR-0032 §5)

## Bối cảnh
- Tab *Nhân vật* (`/anim?tab=nhan-vat`) liệt kê ảnh trong thư mục PROMPT để vẽ nhân vật rối. Theo ADR-0032 §5,
  `anim.prompt_dir` trong `config/studio.yaml` để trống, còn đường dẫn của máy đặt bằng `STUDIO_PROMPT_DIR` trong `.env`.
  Muốn đổi thì phải sửa `.env` rồi khởi động lại studio.
- Màn hình báo "Chưa đặt anim.prompt_dir trong config/studio.yaml". Câu này sai từ ADR-0032, vì đúng ra là đặt
  `STUDIO_PROMPT_DIR` trong `.env`.
- Chủ studio muốn **chọn thư mục ngay trên app**.
- Ràng buộc:
  - Trình duyệt không đưa được đường dẫn thư mục của máy lên server (`showDirectoryPicker` chỉ trả handle, không trả
    path; app native cũng vậy). Vì thế phải duyệt thư mục **phía server**.
  - `prompt_dir()` (`libs/contracts/animation.py`) được đọc ở 3 tiến trình: bff, tác vụ `anim_character` của
    orchestrator, và media `puppet_make`. Nếu chỉ ghi vào `.env` thì 2 tiến trình kia không thấy giá trị mới cho tới khi
    khởi động lại.
  - Quy tắc 4.6: cấu hình theo máy nằm trong `.env` / `config/`, không nằm trong file đã commit. Quy tắc 11: thao tác
    máy là capability `ops.machine`, chỉ bật ở profile `local`.

## Quyết định
1. **File cấu hình riêng của máy `config/studio.local.yaml`** (thêm vào `.gitignore`, không vào image Docker).
   - `prompt_dir()` đọc lại mỗi lần gọi theo thứ tự: `STUDIO_PROMPT_DIR` trong env → `anim.prompt_dir` của
     `studio.local.yaml` → của `studio.yaml`.
   - Nhờ đọc lại mỗi lần, cả 3 tiến trình thấy ngay giá trị mới, không phải khởi động lại.
   - Ghi bằng một hàm chung trong `libs/platform`: khoá file, ghi file tạm rồi đổi tên. Hàm chỉ ghi khoá cho phép
     (lúc này chỉ có `anim.prompt_dir`).
2. **Ba endpoint mới trong bff**, cùng qua `guard` (chỉ local + token) và capability `ops.machine` (tắt thì 409
   `feature_disabled`):
   - `GET /api/fs/dirs?path=<thư mục>`: chỉ trả **tên thư mục con** (không trả file, không đọc nội dung) và số ảnh
     trong thư mục đang xem. Không có `path` thì trả các điểm bắt đầu: thư mục home, `/mnt/<ổ>` trên WSL, `/Volumes`
     trên macOS. Phần khác nhau giữa các nền tảng nằm trong `libs/platform`.
   - `PUT /api/anim/prompt-dir {"path": "…"}`: kiểm tra đường dẫn (tuyệt đối, tồn tại, là thư mục; đường dẫn Windows
     tự đổi sang WSL qua `local_path`), rồi ghi vào `studio.local.yaml`.
   - `DELETE /api/anim/prompt-dir`: bỏ giá trị trong `studio.local.yaml`.
   - Nếu `STUDIO_PROMPT_DIR` đang đặt trong `.env` thì env thắng. Khi đó app báo rõ chuyện này và khoá nút đổi.
3. **App, tab Nhân vật, khung Bảng thiết kế:**
   - Thêm nút *Chọn thư mục…* mở hộp duyệt: đi vào thư mục con, lên cấp trên, có ô dán đường dẫn, mỗi thư mục hiện
     số ảnh, cuối cùng bấm *Dùng thư mục này*.
   - Thêm nút *Bỏ chọn*.
   - Câu nhắc khi chưa đặt sửa thành "Chưa chọn thư mục PROMPT — bấm *Chọn thư mục…*".
   - Profile `hosted` ẩn nút (`GET /api/capabilities`).
   - Gọi API trong `src/api/`, dữ liệu qua TanStack Query (ADR-0034), có test Jest.
4. **Test:** bff (từ chối đường dẫn tương đối / không tồn tại / là file; không trả tên file; 409 khi tắt
   `ops.machine`; env thắng file local), `prompt_dir()` đọc lại sau khi ghi, ma trận capability, Jest cho hộp duyệt.
   Cập nhật `docs/COMMANDS.md`, `MAP.md`, `.env.example` (ghi chú), `docs/port/BASELINE-INVENTORY.md` (endpoint mới,
   không thuộc parity).

## Hệ quả
- **Được:** chọn thư mục bằng vài cú bấm, không sửa file, không khởi động lại.
- **Mất / rủi ro:**
  - Có thêm một API đọc **tên thư mục** của máy. Phạm vi được giới hạn: chỉ local + token, chỉ tên thư mục và số ảnh,
    không đọc file.
  - Có thêm một lớp cấu hình (`studio.local.yaml`). Thứ tự ưu tiên được ghi trong `prompt_dir()` và trong
    `docs/COMMANDS.md`.
- Endpoint mới không có ở nguồn, nên không ảnh hưởng parity P-2. Golden không đổi.

## Phương án đã cân nhắc
| Phương án | Vì sao không chọn |
|---|---|
| **A (chọn):** duyệt thư mục phía server + `studio.local.yaml` đọc lại mỗi lần | — |
| B: chỉ có ô dán đường dẫn, không duyệt | Đơn giản hơn (không cần `GET /api/fs/dirs`), nhưng người dùng phải tự gõ hoặc chép đường dẫn. Phần này vẫn có trong A, dưới dạng ô dán. |
| C: ghi `STUDIO_PROMPT_DIR` vào `.env` | Hai tiến trình kia không thấy giá trị mới khi chưa khởi động lại. Thêm một chỗ ghi `.env` ngoài publish, trái tinh thần ADR-0026 §5. |
| D: ghi thẳng vào `config/studio.yaml` | File đã commit; trái quy tắc 4.6 và ADR-0032 §5. |
