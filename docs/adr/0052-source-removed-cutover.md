# ADR-0052: Nguồn AI-film-studio đã bị xoá khỏi máy — bản chụp nguồn ở baseline nằm trong repo này, thay PLAN 7.2

> Ngày: 2026-12-08 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "Soạn đề xuất", sau khi golden lệch ở `/api/characters`) · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận (phương án A, sửa theo câu trả lời 2)**. Chủ dự án duyệt trong chat ngày 2026-12-08: "Chọn phương án A"; "Việc xoá 9,2 GB dữ liệu nguồn là cố ý"; "Dữ liệu nguồn phải ở repo này chứ không để ở repo khác"; dạng lưu: "Tarball nén trong git".
> Liên quan: PLAN 7.1, 7.2, 7.4 · SPEC P-1, P-2, P-4 · AGENTS.md quy tắc 13 · [ADR-0033](0033-rebaseline.md) (baseline `038b4f4`) · [ADR-0042](0042-migrate-source-data.md) (di trú dữ liệu)

## Bối cảnh

Ngày 2026-12-08 lúc 14:11, commit `cd5e26b` trong repo `ai-workspace` ("AI-film-studio: closed, read-only - moved to duti-entertainment") đã xoá thư mục `projects/AI-film-studio`. Chủ dự án xác nhận việc xoá là **cố ý**. Kiểm trên WSL2 cùng ngày:

| | Tình trạng |
|---|---|
| Code nguồn (838 file git theo dõi) | Không còn trên đĩa. Lịch sử git của `ai-workspace` vẫn đọc được `038b4f4:projects/AI-film-studio`, nhưng đó là **repo khác**, và chủ dự án không muốn đích phụ thuộc vào nó |
| Dữ liệu chưa track (`projects/` 9,2 GB, `.venv`, `models/`) | Đã xoá, cố ý. Bản duy nhất còn lại là bản đã di trú vào đích (PLAN 7.1 ✅ 2026-12-07 09:41, `projects/_migrate/map.json`) |
| Commit đóng nguồn `dabb058` (PLAN 7.4) | Chỉ nằm trên nhánh `fix/ec535f8-stash-pop`. `main` của `ai-workspace` đi thẳng từ `038b4f4` sang `cd5e26b` |

Trước quyết định này, ở đích:
- Golden P-2 / P-4 lệch ở `GET /api/characters`: không có danh sách `library/` của baseline, nên sandbox chép cả dataset đã di trú.
- `test_port_layout` và 3 test `needs_source` của `test_port_parity` tự skip mà không báo.
- `port-delta`, `inventory`, `port-fixtures`, `studio_guide` và `golden` (ghi lại) không chạy được.
- PLAN 7.2 "chạy song song nguồn và đích 1 tuần" không làm được, vì nguồn không còn code chạy được, không còn venv, model hay dữ liệu.

SPEC không yêu cầu "chạy song song". Đó chỉ là cách PLAN 7.2 dùng để kiểm "Không chênh lệch P-4", còn P-4 thì đo bằng golden.

## Quyết định

1. **Đóng nguồn hẳn.** Không dựng lại thư mục nguồn, không giữ bản lưu dữ liệu nào ngoài bản đã di trú.
2. **Bản chụp nguồn ở baseline nằm trong repo này, có commit vào git**, và không bao giờ đổi:
   - `docs/port/source-038b4f4.tar.gz` (15,4 MB, 448 file): cây nguồn ở `038b4f4`, **bỏ** `projects/` (dữ liệu job, PLAN §6) và ảnh nhân vật `library/characters/**/*.{png,jpg,jpeg,webp}` (có thể là người thật, ở đây vốn đã gitignore).
   - `docs/port/source-038b4f4.files.txt`: tên của cả 838 file ở baseline, kể cả phần tarball bỏ ra. Dòng 1 là `# <sha đầy đủ> ai-workspace:projects/AI-film-studio`.
   - Tạo bằng `git archive --format=tar.gz 038b4f4:projects/AI-film-studio . ':(exclude)projects' ':(exclude,glob)library/characters/**/*.png' …` trong `ai-workspace` (lần duy nhất, 2026-12-08).
3. **Công cụ port đọc bản chụp này.** Trong `tools/port/layout.py`, `open_source()` trả về `Snapshot` (tarball). Chỉ khi `PORT_SOURCE` trỏ tới một bản checkout git thì mới dùng `SourceRepo` như cũ. `layout.extract`, `port-fixtures`, `inventory`, `studio_guide`, danh sách `library/` của golden, `test_port_layout` và `test_port_parity` đều dùng chung hàm này. `Makefile`: `PORT_SOURCE` mặc định để trống.
4. **Golden đóng băng ở `038b4f4`.** `make golden` (ghi lại) dừng và báo lý do. `golden-replay` vẫn chạy. Thay đổi có chủ ý sau này tiếp tục ghi ở `golden_api.INTENTIONAL_*` / BASELINE.md.
5. **Bảng delta đóng ở `cd5e26b`.** `make port-delta` dừng và báo lý do khi không có `PORT_SOURCE`. Quy tắc 13 của AGENTS.md giữ tới khi G7 xong, kèm ghi chú rằng nguồn nay là bản chụp trong `docs/port/`.
6. **Thay PLAN 7.2** bằng: *"1 tuần dùng thật chỉ trên đích, sau khi P-4 (golden phát lại) xanh."* Mỗi sự cố ghi vào `docs/acceptance/7.2-tuan-dung-that.md`, gồm job, bước lỗi, so với nguồn ra sao (đọc code nguồn trong bản chụp). Xong khi qua 7 ngày, có ít nhất 3 video làm trọn, không còn sự cố chặn nào chưa sửa, và golden P-2 / P-4 vẫn xanh.
7. **Sửa ghi chép:** PLAN 7.4 và BASELINE.md ghi rằng `dabb058` không nằm trên `main`, và commit xoá nguồn trên `main` là `cd5e26b`.

## Hệ quả

- Repo nặng thêm khoảng 15 MB, một lần, file không bao giờ đổi. Máy mới clone về là có nguồn ở baseline, test port không còn skip.
- Không còn đọc `../ai-workspace`, đích tự đủ.
- Job mẫu `tests/golden/0001` và ảnh nhân vật **không** có trong bản chụp. Chúng chỉ còn trên máy studio, vì vốn đã gitignore. Trên máy mới, các test cần job 0001 vẫn skip như trước (CI / Docker).
- Mất khả năng so trực tiếp với một nguồn đang chạy, và không ghi lại được golden. Nếu golden thiếu một luồng, luồng mới phải ghi từ đích, kèm ADR.

## Phương án đã cân nhắc

| | Làm gì | Vì sao không chọn |
|---|---|---|
| A ban đầu | Đọc nguồn từ lịch sử git của `ai-workspace` (`038b4f4:projects/AI-film-studio`) | Chủ dự án: dữ liệu nguồn phải ở repo này, không để ở repo khác |
| A, tarball không commit | Tarball nằm trong repo nhưng gitignore | Máy mới clone về không có, test port lại skip |
| A, đủ cả job 0001 + ảnh | Tarball 248 MB | Ngược PLAN §6, và có ảnh có thể là người thật |
| B | Khôi phục bản checkout chỉ đọc bằng `git worktree`, giữ nguyên 7.2 | Phụ thuộc repo khác. Muốn chạy song song thật thì còn cần `uv sync`, model, dữ liệu, LINE riêng |
| C | Bỏ 7.2 và mọi công cụ / test cần nguồn | Mất kiểm layout / parity tĩnh, phải có ADR để bỏ test |

## Câu hỏi còn để ngỏ

- Có giữ nhánh `fix/ec535f8-stash-pop` (chứa `dabb058`) trong `ai-workspace` không? Việc này không ảnh hưởng đích, vì bản chụp đã nằm ở đây.
